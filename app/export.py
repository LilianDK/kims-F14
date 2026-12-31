"""Exporte: die Liste als Excel-Datei, eine Anwendung mit ihrer Dokumentation als Markdown-Datei.

Beide bekommen Anwendungen, die access.view() schon auf die Rechte der Rolle gekürzt hat. Was fehlt, fehlt auch im Export.
"""
import io
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import assist
import criteria
import measures
import model
import risks
import sbom
import schema
import sources as catalog
import standards as rules
import vcio
import vulns
import datasetdocs
from datasets import FIELDS as DATASET_FIELDS, ROLES
from lang import tr, word, written

OPEN, NO_ACCESS = "offen", "kein Zugriff"
DATASET_LABELS = {f["key"]: f["label"] if f["number"] is None else f"{f['number']} {f['key']}" for f in DATASET_FIELDS}


def _review(system: dict) -> str:
    if system["reviewed"] and "reviewed_by" not in system:
        return "geprüft"
    return f"geprüft von {system['reviewed_by']} am {system['reviewed_at'][:10]}" if system["reviewed"] else "Entwurf"


def _sheet(ws, title: str, rows: list[list[str]], wide: set[int], stored: tuple = ()) -> None:
    """stored: Spalten mit gespeicherten Werten als Nachweis, die bleiben auch auf Englisch im Wortlaut"""
    ws.title = written(title)[:31]
    look = None         # Aussehen aller Zellen unter der Überschrift. Eines für alle, sonst rechnet openpyxl für jede Zelle dasselbe
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c)
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value if c in stored and r > 1 else written(value))
            cell.data_type = "s"  # immer Text: Eingaben mit "=" am Anfang werden nie zur Formel
            if r == 1 or not look:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                look = cell._style if r > 1 else None
            else:
                cell._style = look
    for c, cell in enumerate(ws[1], start=1):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="263C72")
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


def against(system: dict, risk_id: str) -> str:
    """Maßnahmen gegen ein Risiko in einer Zeile"""
    return "; ".join(measures.short(m) for m in measures.open_for(system["measures"], risk_id))


def causes(system: dict, risk_id: str) -> str:
    return ", ".join(system["risk_check"]["causes"][r] for r in system["risk_check"]["entries"][risk_id].get("causes", []))


def _readable(user) -> tuple[list[dict], dict[str, str]]:
    keys = user.fields()
    return [f for f in schema.FIELDS if f["key"] in keys], {k: label for k, label in DATASET_LABELS.items() if k in user.dataset_fields()}


def _fields(user) -> list[list[str]]:
    """Alle Felder der beiden Blätter mit ihrer eindeutigen ID, soweit die Rolle sie lesen darf"""
    allowed = {"system": {f["label"] for f in schema.FIELDS if user.reads(f"field.{f['key']}")}, "dataset": {f["label"] for f in DATASET_FIELDS if user.reads(f"dataset.{f['key']}")},
               "source": {f["label"] for f in catalog.FIELDS if user.reads(f"source.{f['key']}")}}
    return [["ID", "Objekt", "Feld", "Art", "Angaben"], *[[a["id"], o["title"], a["label"], a["type"], a["note"]]
            for o in model.entities([f for f in schema.FIELDS if "id" in f])["objects"] if o["id"] in allowed for a in o["attributes"] if a["label"] in allowed[o["id"]]]]


def dataset_doc(d: dict) -> str:
    """Eine Zeile je Datensatz aus docsi data"""
    return f"{ROLES[d['role']]} {d['name']}: Datenprofil {d['profile_filled']} von {d['profile_total']}, Analyse {'vorhanden' if d['analysis'] else 'fehlt'}, Umgang mit Daten {'beschrieben' if d['data_handling'] else 'nicht beschrieben'}"


def workbook(systems: list[dict], user, setup: dict) -> bytes:
    wb = Workbook()
    fields, labels = _readable(user)
    has_sbom, tests, docs = user.reads("area.sbom"), bool(labels), user.reads("dataset.dataset_name")
    rows = [["Nr.", *map(schema.title, fields), *["Testdatensätze"] * tests, *["Datensatz-Dokumentation"] * docs, *["Pakete (SBOM)"] * has_sbom, "Status"]]
    rows += [[s["number"], *[schema.shown(f, s["values"]) for f in fields], *([str(s["test_datasets"] or schema.missing(s["values"]))] if tests else []), *([datasetdocs.STATES[s["dataset_docs"]["state"]]] if docs else []),
              *([str(s["packages"] or schema.missing(s["values"]))] if has_sbom else []), _review(s)] for s in systems]
    _sheet(wb.active, "KI-Anwendungen", rows, {c for c, f in enumerate(fields, start=2) if f["long"]})
    _sheet(wb.create_sheet(), "Felder", _fields(user), {4, 5})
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
    marked = [[s["number"], s["values"]["name"], f["label"], note] for s in systems for f in fields if (note := assist.mark(s, f["key"]))]
    if marked:
        _sheet(wb.create_sheet(), "Herkunft der Texte", [["Nr.", "KI-Anwendung", "Feld", "Herkunft"], *marked], {3})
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
        rows = [["Nr.", "KI-Anwendung", "Risiko", "Titel", "Wahrscheinlichkeit", "Auswirkung", "Wert", "Stufe", "Begründung", "Ursachen", "Maßnahmen",
                 "Wahrscheinlichkeit danach", "Auswirkung danach", "Wert danach", "Stufe danach"]]
        titles = {r["id"]: r["title"] for c in setup["catalog"] for r in c["risks"]}
        rows += [[s["number"], s["values"]["name"], i, titles[i], *_rating(check, risks.BEFORE, setup["starts"]["from"]), check["note"] or OPEN, causes(s, i) or OPEN, against(s, i) or OPEN,
                  *_rating(check, risks.AFTER, setup["starts"]["from"])] for s in systems for i in s["risks"]["applies"] for check in [s["risk_check"]["entries"][i]]]
        _sheet(wb.create_sheet(), "Risikomatrix", rows, {4, 9, 10, 11})
        requirements = user.reads("area.standards")
        rows = [["Nr.", "Maßnahme", "Beschreibung", "KI-Anwendung", "Risiken", *["Vorgaben"] * requirements, "Verantwortlich", "Fällig am", "Stand", "Überfällig"]]
        rows += [[m["number"], m["title"], m["description"], f"{s['number']} {s['values']['name']}", ", ".join(m["risks"]), *[", ".join(m["requirements"])] * requirements, m["responsible"] or OPEN,
                  schema.german(m["due"]) if m["due"] else OPEN, measures.STATES[m["state"]], "ja" if measures.overdue(m) else "nein"] for s in systems for m in s["measures"]]
        _sheet(wb.create_sheet(), "Maßnahmen", rows, {2, 3, 5})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _about(s: dict) -> list[str]:
    fields = {f["key"]: f for f in schema.FIELDS}
    return [s["number"], s["values"]["name"], *[schema.shown(fields[k], s["values"]) if k in s["values"] and k in fields else NO_ACCESS for k in ("version", "family", "department")]]


ABOUT = ["Nr.", "KI-Anwendung", "Version der Anwendung", "Anwendungsgruppe", "Abteilungen"]


def sources(found: dict, models: list[dict], systems: list[dict], user) -> bytes:
    """Datenkatalog: Einträge und die Datensätze der einzelnen Anwendungen"""
    wb, names = Workbook(), {s["id"]: f"{s['number']} {s['values']['name']}" for s in systems}
    fields, labels = [f for f in catalog.FIELDS if user.reads(f"source.{f['key']}")], _readable(user)[1]
    linked = user.reads(f"source.{catalog.SYSTEMS}")
    rows = [[s["number"], *[schema.shown(f, s["values"]) for f in fields], *(["\n".join(names[i] for i in s["systems"] if i in names) or OPEN] if linked else [])] for s in found["sources"]]
    _sheet(wb.active, "Datenkatalog", [["Nr.", *[f["label"] for f in fields], *["KI-Anwendungen"] * linked], *rows], {c for c, f in enumerate(fields, start=2) if f["long"]} | {len(fields) + 2})
    if labels:
        rows = [[d["number"], names.get(d["system"], ""), ROLES[d["role"]], *[d["values"][k] or OPEN for k in labels]] for d in found["datasets"]]
        _sheet(wb.create_sheet(), "Datensätze der Anwendungen", [["Nr.", "KI-Anwendung", "Art", *labels.values()], *rows], {2})
    rows = [[m["name"], o["title"], a["id"], a["label"], a["type"], a["meaning"] or OPEN, a["note"], a["kind"] or OPEN, a["filled"] or OPEN, ", ".join(map(word, a["used"])), "ja (Vorschlag)" if a["pii"] else ""] for m in models for o in m["objects"] for a in o["attributes"]]
    rows += [[m["name"], OPEN, *[""] * 9] for m in models if not m["objects"]]
    _sheet(wb.create_sheet(), "Alle Attribute", [["KI-Anwendung", "Objekt", "ID", "Attribut", "Art", "Bedeutung", "Angaben", "Fachlich oder technisch", "Befüllt durch", "Verwendet für", "PII"], *rows], {6, 7, 9, 10})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def standards(data: dict, system_id: str, systems: list[dict]) -> bytes:
    """Stand aller Vorgaben für eine Anwendung oder die Organisation, zugleich Vorlage für die Erklärung zur Anwendbarkeit (ISO 27001, 6.1.3 d)"""
    wb = Workbook()
    mine = [s for s in systems if s["id"] == system_id]
    area, high, entries = "app" if system_id else "org", rules.protection(mine or systems), data["checks"].get(system_id, {})
    labels = {r["id"]: r["label"] for r in data["requirements"]}
    for standard, about in rules.STANDARDS.items():
        rows = [[r["label"], r["group"], r["part"], r["title"], r["text"], "erhöht" if r["raised"] else "normal", ", ".join(r["objects"]), "ja" if rules.applies(r, area, high) else "nein",
                 rules.STATES.get(c.get("state"), OPEN), c.get("note", ""), c.get("at", "")[:10], ", ".join(labels[i].removeprefix("iso:") for i in r["links"] if i in labels)]
                for r in data["requirements"] if r["standard"] == standard for c in [entries.get(r["id"], {})]]
        _sheet(wb.active if standard == rules.GSPP else wb.create_sheet(), about["title"].replace("/", " ").replace(":", " "),
               [["Nr.", "Thema", "Teil", "Titel", "Anforderung", "Niveau", "Zielobjekte", "Vorschlag: einschlägig", "Stand", "Nachweis oder Begründung", "Zuletzt geändert", "Entspricht"], *rows], {4, 5, 10})
    name = f"{mine[0]['number']} {mine[0]['values']['name']}" if mine else "Organisation"
    _sheet(wb.create_sheet(), "Quellen", [["Angabe", "Inhalt"], ["Geltungsbereich", name], ["Stand Grundschutz++", data["feed"]["version"] or "noch nicht geladen"],
                                          *[[a["title"], f"{a['note']} {a['source']}"] for a in rules.STANDARDS.values()],
                                          ["Hinweis", "Der Text aus Grundschutz++ in dieser Datei steht weiter unter CC BY-SA 4.0. Der Stand ist eine Selbsteinschätzung, kein Audit."]], {2})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def vulnerabilities(view: dict, systems: list[dict]) -> bytes:
    """Sicherheitslücken mit den betroffenen Anwendungen. Was sich nicht prüfen ließ und wie alt die Daten sind, steht dabei."""
    wb, by_id = Workbook(), {s["id"]: s for s in systems}
    rows = [[f["id"], vulns.SEVERITIES[f["severity"]], "" if f["score"] is None else f"{f['score']:.1f}".replace(".", ","), tr(f"ja, seit {f['exploited']['since']}", f"yes, since {f['exploited']['since']}") if f["exploited"] else "nein",
             h["name"], sbom.KINDS[h["kind"]], h["version"], h["fixed"] or "keine Behebung bekannt", *_about(by_id[i]), f["summary"], f["published"], ", ".join(f["sources"]), ", ".join(a["id"] for a in f["cert"])]
            for f in view["findings"] for h in f["hits"] for i in h["systems"] if i in by_id]
    _sheet(wb.active, "Sicherheitslücken", [["Lücke", "Schwere", "CVSS", "Wird ausgenutzt (CISA)", "Paket", "Art", "Eingesetzte Version", "Behoben ab", *ABOUT, "Beschreibung", "Veröffentlicht", "Quelle", "CERT-Bund"], *rows], {5, 14})
    _sheet(wb.create_sheet(), "Nicht betroffen", [["Lücke", "Schwere", "Wird ausgenutzt (CISA)", "Paket", "Art", "Geprüfte Version", *ABOUT, "Begründung", "Gekennzeichnet von", "Am"],
                                                  *[[m["vuln"], vulns.SEVERITIES[m["severity"]], "ja" if m["exploited"] else "nein", m["name"], sbom.KINDS[m["kind"]], m["version"], *_about(by_id[m["system_id"]]),
                                                     m["reason"], m["user"], m["at"][:16].replace("T", " ")] for m in view["cleared"] if m["system_id"] in by_id]], {4, 7 + len(ABOUT)})
    unknown = [[*_about(s), f"SBOM {word(schema.missing(s['values']))}", "alle"] if not s["packages"] else [*_about(s), reason, str(count)]
               for s in systems for reason, count in (view["unchecked"].get(s["id"], {}) if s["packages"] else {"": 0}).items()]
    _sheet(wb.create_sheet(), "Nicht prüfbar", [[*ABOUT, "Grund", "Einträge"], *unknown], {6})
    _sheet(wb.create_sheet(), "CERT-Bund nach Namen", [[*ABOUT, "Hinweis", "Titel", "Schwere", "Aktualisiert", "Adresse"],
                                                       *[[*_about(s), a["id"], a["title"], vulns.SEVERITIES[a["severity"]], a["updated"], a["url"]] for s in systems for a in view["notices"].get(s["id"], [])]], {7})
    _sheet(wb.create_sheet(), "Stand der Daten", [["Liste", "Stand der Daten", "Zuletzt geladen", "Fehler beim letzten Versuch"],
                                                  *[[f["label"], f["data_at"][:16].replace("T", " "), f["checked_at"][:16].replace("T", " ") or "noch nie", f["error"]] for f in view["feeds"]]], {4})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def impact(packages: list[dict], systems: list[dict], apps: list[str] | None) -> bytes:
    """Welche Anwendung nutzt welches Paket in welcher Version. Anwendungen ohne SBOM stehen auf einem eigenen Blatt: über sie ist nichts bekannt."""
    wb, by_id = Workbook(), {s["id"]: s for s in systems if apps is None or s["id"] in apps}
    rows = [[p["name"], sbom.KINDS[p["kind"]], version or "ohne Angabe", p["license"] or "ohne Angabe", *_about(by_id[i])]
            for p in packages for version, ids in p["versions"].items() for i in ids if i in by_id]
    _sheet(wb.active, "Auswirkung", [["Paket", "Art", "Version", "Lizenz", *ABOUT], *rows], {1, 9})
    _sheet(wb.create_sheet(), "Nicht prüfbar", [[*ABOUT, "Grund"], *[[*_about(s), f"SBOM {word(schema.missing(s['values']))}"] for s in by_id.values() if not s["packages"]]], {5, 6})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def table(result) -> bytes:
    """Antwort des Chats (graph.Result) mit ihren Grenzen"""
    wb = Workbook()
    _sheet(wb.active, "Antwort", [result.columns or ["Ergebnis"], *[r["cells"] for r in result.rows]], set(range(2, 20)))
    _sheet(wb.create_sheet(), "Grundlage", [["Angabe", "Inhalt"], ["Verstanden als", result.understood], ["Ergebnis", result.summary], *[["Hinweis", n] for n in result.notes]], {2})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def markdown(system: dict, user, setup: dict) -> str:
    values = system["values"]
    fields, labels = _readable(user)
    parts = [f"# {values['name']}", f"{system['number']} · Factsheet: {_review(system)}", "## [A] Factsheet"]
    for f in fields:
        note = assist.mark(system, f["key"])
        parts += [f"### {schema.title(f)}", schema.shown(f, values) + (f"\n\n[{note}]" if note else "")]
    if labels:
        parts.append("## Datensätze")
        for d in system["datasets"]:
            parts += [f"### {ROLES[d['role']]} {d['number']}", "\n".join(f"- {label}: {d['values'][k] or OPEN}" for k, label in labels.items())]
        if not system["datasets"]:
            parts.append(f"Testdatensatz: {schema.missing(values)}")
    if user.reads("dataset.dataset_name"):
        parts += ["## Datensatz-Dokumentation aus docsi data", "\n".join(f"- {dataset_doc(d)}{f', {d['report_url'] or d['url']}' if d['report_url'] or d['url'] else ''}" for d in system["dataset_docs_list"]) or datasetdocs.STATES["fehlt"]]
    if system["reports"]:
        parts += ["## Berichte", "\n".join(f"- {r['chapter']}: {r['name']}, {r['at'][:10]}" for r in system["reports"])]
    if user.reads("area.risks"):
        parts.append("## Risiken aus dem Katalog")
        parts += [f"### {c['title']}\n\n" + "\n".join(f"- {r['id']} {r['title']}: {_check(system['risk_check']['entries'].get(r['id']))}" for r in c["risks"])
                  for c in setup["catalog"]]
        for i in system["risks"]["applies"]:
            check = system["risk_check"]["entries"][i]
            before, after = (_rating(check, pair, setup["starts"]["from"]) for pair in (risks.BEFORE, risks.AFTER))
            parts.append(f"### Bewertung {i}\n\n- Wahrscheinlichkeit: {before[0]}\n- Auswirkung: {before[1]}\n- Stufe: {before[3]}\n- Ursachen: {causes(system, i) or OPEN}\n- Maßnahmen: {against(system, i) or OPEN}\n- Stufe nach den Maßnahmen: {after[3]}")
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
    return "\n".join(map(_line, "\n\n".join(parts).split("\n"))) + "\n"


def _line(line: str) -> str:
    """Zeile der Markdown-Datei in der gewählten Sprache: Überschrift, Aufzählung oder „Angabe: Wert“"""
    start, text = re.fullmatch(r"(#+ (?:\[[A-Z]\d?\] )?|- (?:[A-Z]{1,3}-?[\d.]+ )?|\[)?(.*)", line, re.S).groups()
    if (english := written(text)) == text and ": " in text:
        label, value = text.split(": ", 1)
        english = f"{word(label)}: {written(value)}"
    return f"{start or ''}{english}"
