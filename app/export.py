"""Exporte: die Liste als Excel-Datei, eine Anwendung mit ihrer Dokumentation als Markdown-Datei.

Beide bekommen Anwendungen, die access.view() schon auf die Rechte der Rolle gekürzt hat. Was fehlt, fehlt auch im Export.
"""
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import criteria
import risks
import schema
import vcio
from datasets import FIELDS as DATASET_FIELDS, ROLES

OPEN, NO_ACCESS = "offen", "kein Zugriff"
DATASET_LABELS = {f["key"]: f["label"] if f["number"] is None else f"{f['number']} {f['key']}" for f in DATASET_FIELDS}


def _review(system: dict) -> str:
    if system["reviewed"] and "reviewed_by" not in system:
        return "geprüft"
    return f"geprüft von {system['reviewed_by']} am {system['reviewed_at'][:10]}" if system["reviewed"] else "Entwurf"


def _sheet(ws, title: str, rows: list[list[str]], wide: set[int]) -> None:
    ws.title = title
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c)
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"  # immer Text: Eingaben mit "=" am Anfang werden nie zur Formel
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for c, cell in enumerate(ws[1], start=1):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0A2A5C")
        ws.column_dimensions[get_column_letter(c)].width = 50 if c in wide else 20
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions


def _level(level: str) -> str:
    return {"": "nicht bewertet", vcio.NOT_APPLICABLE: "entfällt"}.get(level, level)


def _check(check: dict | None) -> str:
    return (risks.STATES.get(check["state"], OPEN) + (f" ({check['note']})" if check["note"] else "")) if check else OPEN


def _rating(check: dict, pair: tuple[str, str], starts: list[int]) -> list[str]:
    """Wahrscheinlichkeit, Auswirkung, Wert und Stufe"""
    value = risks.score(check, pair)
    words = [f"{check[k]} {scale[check[k] - 1]}" if check.get(k) else OPEN for k, scale in zip(pair, (risks.LIKELIHOOD, risks.IMPACT))]
    return [*words, str(value or OPEN), dict(risks.LEVELS)[risks.level(value, starts)] if value else "nicht bewertet"]


def _readable(user) -> tuple[list[dict], dict[str, str]]:
    keys = user.fields()
    return [f for f in schema.FIELDS if f["key"] in keys], {k: label for k, label in DATASET_LABELS.items() if k in user.dataset_fields()}


def workbook(systems: list[dict], user, setup: dict) -> bytes:
    wb = Workbook()
    fields, labels = _readable(user)
    sbom, tests = user.reads("area.sbom"), bool(labels)
    rows = [["Nr.", *map(schema.title, fields), *["Testdatensätze"] * tests, *["Pakete (SBOM)"] * sbom, "Status"]]
    rows += [[s["number"], *[schema.shown(f, s["values"]) for f in fields], *([str(s["test_datasets"] or schema.missing(s["values"]))] if tests else []),
              *([str(s["packages"] or schema.missing(s["values"]))] if sbom else []), _review(s)] for s in systems]
    _sheet(wb.active, "KI-Anwendungen", rows, {c for c, f in enumerate(fields, start=2) if f["long"]})
    if tests:
        linked = [(s, d) for s in systems for d in s["datasets"]]
        numbers = {d["id"]: d["number"] for _, d in linked}
        rows = [["Nr.", "KI-Anwendung", "Art", "Gehört zu Testdatensatz", *labels.values()]]
        rows += [[d["number"], f"{s['number']} {s['values']['name']}", ROLES[d["role"]], numbers.get(d["test_id"], ""), *[d["values"][key] or OPEN for key in labels]] for s, d in linked]
        _sheet(wb.create_sheet(), "Datensätze", rows, {5 + i for i, f in enumerate(f for f in DATASET_FIELDS if f["key"] in labels) if f["long"]})
    keys = user.fields()
    asked = [c for c in criteria.CRITERIA if c["id"] in keys]
    if asked:
        rows = [["Nr.", "KI-Anwendung", "Ergebnis", "Merkmal", "Wortlaut Art. 3 Nr. 1", "Pflicht", "Prüfung", "Begründung", "Herkunft"]]
        rows += [[s["number"], s["values"]["name"], {"ja": "KI-System", "nein": "kein KI-System", None: NO_ACCESS}.get(s["values"].get("eu_ai"), OPEN), c["title"], c["wording"],
                  "ja" if c["required"] else "nein", dict(criteria.STATES).get(s["values"][c["id"]], OPEN),
                  (s["values"][f"{c['id']}_reason"] or OPEN) if f"{c['id']}_reason" in keys else NO_ACCESS,
                  {"ki": "KI-generiert", "mensch": "Human Control"}.get(s["criteria"]["origins"].get(c["id"], {}).get("origin"), "")]
                 for s in systems for c in asked]
        _sheet(wb.create_sheet(), "Art. 3 Nr. 1 KI-VO", rows, {5, 8})
    if user.reads("area.vcio"):
        parts = [(v["id"], v["title"], "values") for v in vcio.MODEL] + [(c["id"], c["title"], "criteria") for v in vcio.MODEL for c in v["criteria"]]
        rows = [["Nr.", "KI-Anwendung", "Indikatoren bearbeitet", *[f"{key} {label}" for key, label, _ in parts]]]
        rows += [[s["number"], s["values"]["name"], f"{s['vcio']['done']} von {s['vcio']['total']}",
                  *[_level(s["vcio"][group][key]["level"]) for key, _, group in parts]] for s in systems]
        _sheet(wb.create_sheet(), "VDE SPEC 90012", rows, set())
    if user.reads("area.risks"):
        rows = [["Nr.", "Risiko", "Kategorie", "Beschreibung (Vorschlag)", *[f"{s['number']} {s['values']['name']}" for s in systems]]]
        rows += [[r["id"], r["title"], c["title"], r["text"], *[_check(s["risk_check"]["entries"].get(r["id"])) for s in systems]]
                 for c in setup["catalog"] for r in c["risks"]]
        _sheet(wb.create_sheet(), "Risiken", rows, {4})
        rows = [["Nr.", "KI-Anwendung", "Risiko", "Titel", "Wahrscheinlichkeit", "Auswirkung", "Wert", "Stufe", "Begründung", "Maßnahme",
                 "Wahrscheinlichkeit danach", "Auswirkung danach", "Wert danach", "Stufe danach"]]
        titles = {r["id"]: r["title"] for c in setup["catalog"] for r in c["risks"]}
        rows += [[s["number"], s["values"]["name"], i, titles[i], *_rating(check, risks.BEFORE, setup["starts"]["from"]), check["note"] or OPEN, check.get("measure") or OPEN,
                  *_rating(check, risks.AFTER, setup["starts"]["from"])] for s in systems for i in s["risks"]["applies"] for check in [s["risk_check"]["entries"][i]]]
        _sheet(wb.create_sheet(), "Risikomatrix", rows, {4, 9, 10})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def markdown(system: dict, user, setup: dict) -> str:
    values = system["values"]
    fields, labels = _readable(user)
    parts = [f"# {values['name']}", f"{system['number']} · Factsheet: {_review(system)}", "## [A] Factsheet"]
    for f in fields:
        parts += [f"### {schema.title(f)}", schema.shown(f, values)]
    if labels:
        parts.append("## Datensätze")
        for d in system["datasets"]:
            parts += [f"### {ROLES[d['role']]} {d['number']}", "\n".join(f"- {label}: {d['values'][k] or OPEN}" for k, label in labels.items())]
        if not system["datasets"]:
            parts.append(f"Testdatensatz: {schema.missing(values)}")
    if user.reads("area.risks"):
        parts.append("## Risiken aus dem Katalog")
        parts += [f"### {c['title']}\n\n" + "\n".join(f"- {r['id']} {r['title']}: {_check(system['risk_check']['entries'].get(r['id']))}" for r in c["risks"])
                  for c in setup["catalog"]]
        for i in system["risks"]["applies"]:
            check = system["risk_check"]["entries"][i]
            before, after = (_rating(check, pair, setup["starts"]["from"]) for pair in (risks.BEFORE, risks.AFTER))
            parts.append(f"### Bewertung {i}\n\n- Wahrscheinlichkeit: {before[0]}\n- Auswirkung: {before[1]}\n- Stufe: {before[3]}\n- Maßnahme: {check.get('measure') or OPEN}\n- Stufe nach der Maßnahme: {after[3]}")
    if user.reads("area.vcio"):
        parts.append(f"## Bewertung nach {vcio.SOURCE['title']}")
        for v in vcio.MODEL:
            parts += [f"### {v['title']}: {_level(system['vcio']['values'][v['id']]['level'])}", "\n".join(
                f"- {i['id']} {i['title']}: {_level(r['level'])}{' (' + r['note'] + ')' if r['note'] else ''}"
                for c in v["criteria"] for i in c["indicators"] for r in [system["assessment"]["entries"].get(i["id"], {"level": "", "note": ""})])]
    for c in schema.CHAPTERS:
        if not user.reads(f"chapter.{c['id']}"):
            continue
        text = system["documentation"].get(c["id"], {}).get("text", "")
        if c["id"] == "A1":
            text = "\n\n".join(filter(None, [system["criteria"]["report"], text]))
        parts += [f"## [{c['id']}] {c['title']}", text or OPEN]
    return "\n\n".join(parts) + "\n"
