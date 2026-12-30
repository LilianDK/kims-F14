"""Exporte: die Liste als Excel-Datei, eine Anwendung mit ihrer Dokumentation als Markdown-Datei."""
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

OPEN = "offen"
DATASET_LABELS = {f["key"]: f["label"] if f["number"] is None else f"{f['number']} {f['key']}" for f in DATASET_FIELDS}


def _review(system: dict) -> str:
    return f"geprüft von {system['reviewed_by']} am {system['reviewed_at'][:10]}" if system["reviewed_by"] else "Entwurf"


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


def workbook(systems: list[dict], linked: list[tuple[dict, dict]], checks: dict[str, dict]) -> bytes:
    wb = Workbook()
    rows = [["Nr.", *map(schema.title, schema.FIELDS), "Testdatensätze", "Pakete (SBOM)", "Status"]]
    rows += [[s["number"], *[schema.shown(f, s["values"]) for f in schema.FIELDS], str(s["test_datasets"] or schema.missing(s["values"])), str(s["packages"] or schema.missing(s["values"])), _review(s)]
             for s in systems]
    _sheet(wb.active, "KI-Anwendungen", rows, {c for c, f in enumerate(schema.FIELDS, start=2) if f["long"]})
    numbers = {d["id"]: d["number"] for _, d in linked}
    rows = [["Nr.", "KI-Anwendung", "Art", "Gehört zu Testdatensatz", *DATASET_LABELS.values()]]
    rows += [[d["number"], f"{s['number']} {s['values']['name']}", ROLES[d["role"]], numbers.get(d["test_id"], ""),
              *[d["values"][key] or OPEN for key in DATASET_LABELS]] for s, d in linked]
    _sheet(wb.create_sheet(), "Datensätze", rows, {5 + i for i, f in enumerate(DATASET_FIELDS) if f["long"]})
    rows = [["Nr.", "KI-Anwendung", "Ergebnis", "Merkmal", "Wortlaut Art. 3 Nr. 1", "Pflicht", "Prüfung", "Begründung", "Herkunft"]]
    rows += [[s["number"], s["values"]["name"], {"ja": "KI-System", "nein": "kein KI-System"}.get(s["values"]["eu_ai"], OPEN), c["title"], c["wording"],
              "ja" if c["required"] else "nein", dict(criteria.STATES).get(s["values"][c["id"]], OPEN), s["values"][f"{c['id']}_reason"] or OPEN,
              {"ki": "KI-generiert", "mensch": "Human Control"}.get(s["criteria"]["origins"].get(c["id"], {}).get("origin"), "")]
             for s in systems for c in criteria.CRITERIA]
    _sheet(wb.create_sheet(), "Art. 3 Nr. 1 KI-VO", rows, {5, 8})
    parts = [(v["id"], v["title"], "values") for v in vcio.MODEL] + [(c["id"], c["title"], "criteria") for v in vcio.MODEL for c in v["criteria"]]
    rows = [["Nr.", "KI-Anwendung", "Indikatoren bearbeitet", *[f"{key} {label}" for key, label, _ in parts]]]
    rows += [[s["number"], s["values"]["name"], f"{s['vcio']['done']} von {s['vcio']['total']}",
              *[_level(s["vcio"][group][key]["level"]) for key, _, group in parts]] for s in systems]
    _sheet(wb.create_sheet(), "VDE SPEC 90012", rows, set())
    rows = [["Nr.", "Risiko", "Kategorie", "Beschreibung (Vorschlag)", *[f"{s['number']} {s['values']['name']}" for s in systems]]]
    rows += [[r["id"], r["title"], c["title"], r["text"], *[_check(checks.get(s["id"], {}).get(r["id"])) for s in systems]]
             for c in risks.CATALOG for r in c["risks"]]
    _sheet(wb.create_sheet(), "Risiken", rows, {4, 5})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def markdown(system: dict) -> str:
    values = system["values"]
    parts = [f"# {values['name']}", f"{system['number']} · Factsheet: {_review(system)}", "## [A] Factsheet"]
    for f in schema.FIELDS:
        parts += [f"### {schema.title(f)}", schema.shown(f, values)]
    parts.append("## Datensätze")
    for d in system["datasets"]:
        parts += [f"### {ROLES[d['role']]} {d['number']}", "\n".join(f"- {label}: {d['values'][k] or OPEN}" for k, label in DATASET_LABELS.items())]
    if not system["datasets"]:
        parts.append(f"Testdatensatz: {schema.missing(values)}")
    parts.append("## Risiken aus dem Katalog")
    parts += [f"### {c['title']}\n\n" + "\n".join(f"- {r['id']} {r['title']}: {_check(system['risk_check']['entries'].get(r['id']))}" for r in c["risks"])
              for c in risks.CATALOG]
    parts.append(f"## Bewertung nach {vcio.SOURCE['title']}")
    for v in vcio.MODEL:
        parts += [f"### {v['title']}: {_level(system['vcio']['values'][v['id']]['level'])}", "\n".join(
            f"- {i['id']} {i['title']}: {_level(r['level'])}{' (' + r['note'] + ')' if r['note'] else ''}"
            for c in v["criteria"] for i in c["indicators"] for r in [system["assessment"]["entries"].get(i["id"], {"level": "", "note": ""})])]
    for c in schema.CHAPTERS:
        text = system["documentation"].get(c["id"], {}).get("text", "")
        if c["id"] == "A1":
            text = "\n\n".join(filter(None, [system["criteria"]["report"], text]))
        parts += [f"## [{c['id']}] {c['title']}", text or OPEN]
    return "\n\n".join(parts) + "\n"
