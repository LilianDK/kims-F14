"""Auszug einer KI-Anwendung als PDF: Factsheet, Prüfung nach Art. 3 Nr. 1, Datensätze, Risiken und Bestandteile in Kurzform.

Bekommt wie export.py nur, was access.view() für die Rolle übrig lässt. Die ganze Dokumentation steht im Markdown-Export.
"""
from collections import Counter
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

import assist
import criteria
import export
import risks
import sbom
import schema
import vcio
import vulns
from datasets import ROLES
from lang import tr, word, written

FONTS = Path(__file__).parent / "fonts"
NAVY, GREY, LINE, SOFT, KHAKI = (38, 60, 114), (83, 91, 102), (203, 210, 211), (240, 243, 243), (165, 117, 31)
LEVELS = {"niedrig": ((230, 234, 235), (26, 33, 54)), "mittel": ((188, 198, 210), (26, 33, 54)), "hoch": ((139, 156, 194), (26, 33, 54)), "sehr-hoch": (NAVY, (255, 255, 255))}      # wie --level-1 bis 4 in theme.css


def add_fonts(pdf: FPDF) -> None:
    pdf.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.add_font("Marcellus", "", FONTS / "Marcellus-Regular.ttf")       # nur für Überschriften
    pdf.set_fallback_fonts(["DejaVu"], exact_match=False)                 # für Zeichen, die Marcellus fehlen


class Sheet(FPDF):
    def __init__(self, title: str, foot: str):
        super().__init__(format="A4")
        self.foot = written(foot)
        add_fonts(self)
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, 18)
        self.set_title(written(title))
        self.set_lang(tr("de-DE", "en-GB"))
        self.set_creator("KIMS-F14")
        self.add_page()

    def footer(self):
        self.set_y(-13)
        self.set_font("DejaVu", "", 7)
        self.set_text_color(*GREY)
        self.cell(0, 5, self.foot)
        self.set_x(16)
        self.cell(0, 5, tr(f"Seite {self.page_no()} von {{nb}}", f"Page {self.page_no()} of {{nb}}"), align="R")

    def text_(self, text: str, size: float = 9, bold: bool = False, color=(0, 0, 0), after: float = 1.5):
        if bold and size >= 12:
            self.set_font("Marcellus", "", size * 1.25)
        else:
            self.set_font("DejaVu", "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.52, written(text), align="L", new_x="LMARGIN", new_y="NEXT")
        self.ln(after)

    def head(self, text: str, need: float = 30):
        """Überschrift, nie allein am Ende einer Seite"""
        if self.will_page_break(need):
            self.add_page()
        self.ln(3)
        self.text_(text, 12, True, NAVY, 0.5)
        self.set_draw_color(*KHAKI)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)

    def grid(self, rows: list[list], widths: tuple, header: bool = True, first_bold: bool = False):
        self.set_font("DejaVu", "", 8)
        self.set_text_color(0, 0, 0)
        self.set_draw_color(*LINE)
        self.set_fill_color(255, 255, 255)
        with self.table(col_widths=widths, text_align="LEFT", line_height=4.2, padding=1.2, first_row_as_headings=header, borders_layout="HORIZONTAL_LINES",
                        headings_style=FontFace(emphasis="BOLD", color=NAVY, fill_color=SOFT)) as table:
            for n, row in enumerate(rows):
                line = table.row()
                for c, value in enumerate(row):
                    text, style = value if isinstance(value, tuple) else (value, None)
                    line.cell(written(text) or " ", style=style or (FontFace(emphasis="BOLD") if first_bold and c == 0 and (n or not header) else None))
        self.ln(2)


def _matrix(pdf: Sheet, checks: dict, pair: tuple[str, str], starts: list[int], title: str, x: float, y: float) -> None:
    """5 mal 5 Felder, in jedem die Kennungen der Risiken. Die Stufe steht als Wort dabei, nicht nur als Farbe."""
    size, high = 15.2, 11
    pdf.set_xy(x, y)
    pdf.set_font("DejaVu", "B", 8)
    pdf.set_text_color(*NAVY)
    pdf.cell(80, 5, word(title))
    names = dict(risks.LEVELS)
    for row, likelihood in enumerate(range(5, 0, -1)):
        pdf.set_text_color(*GREY)
        pdf.set_font("DejaVu", "", 7)
        pdf.set_xy(x, y + 6 + row * high)
        pdf.cell(5, high, str(likelihood), align="C")
        for impact in range(1, 6):
            level = risks.level(likelihood * impact, starts)
            fill, ink = LEVELS[level]
            left, top = x + 5 + (impact - 1) * size, y + 6 + row * high
            pdf.set_fill_color(*fill)
            pdf.set_draw_color(255, 255, 255)
            pdf.rect(left, top, size, high, "DF")
            pdf.set_text_color(*ink)
            pdf.set_font("DejaVu", "", 5)
            pdf.set_xy(left, top + high - 3.4)
            pdf.cell(size, 3, word(names[level]), align="C")
            hits = [i for i, c in checks.items() if (c.get(pair[0]), c.get(pair[1])) == (likelihood, impact)]
            if hits:
                pdf.set_font("DejaVu", "B", 6)
                pdf.set_xy(left, top + 0.8)
                text = hits if len(hits) <= 2 else [hits[0], tr(f"+ {len(hits) - 1} weitere", f"+ {len(hits) - 1} more")]
                pdf.multi_cell(size, 3, "\n".join(text), align="C")
    pdf.set_text_color(*GREY)
    pdf.set_font("DejaVu", "", 7)
    for impact in range(1, 6):
        pdf.set_xy(x + 5 + (impact - 1) * size, y + 6 + 5 * high)
        pdf.cell(size, 4, str(impact), align="C")
    pdf.set_xy(x, y + 10 + 5 * high)
    pdf.cell(80, 4, tr("senkrecht Wahrscheinlichkeit, waagerecht Auswirkung", "vertical: likelihood, horizontal: impact"))


def _factsheet(pdf: Sheet, user, system: dict) -> None:
    values = system["values"]

    def row(f):
        return [f["label"], "\n".join(filter(None, [schema.shown(f, values), assist.mark(system, f["key"])]))]
    fields = [f for f in schema.FIELDS if f["key"] in user.fields()]
    by_key = {f["key"]: f for f in fields}
    for section in schema.sections(by_key):
        rows = [row(by_key[k]) for keys in section["items"] for k in keys if by_key[k]["type"] != "tests" and k != "name"]      # der Name steht oben
        if rows:
            pdf.head(section["title"])
            pdf.grid(rows, (30, 70), header=False, first_bold=True)
    for f in (f for f in fields if f["type"] == "tests"):
        done, names = schema.tests(values[f["key"]]), {o["id"]: o["label"] for o in f["options"]}
        pdf.head(f["label"])
        if done:
            pdf.grid([["Teststufe", "Stand", "Zuletzt", "Ergebnis"], *[[names[k], schema.TEST_STATES[t["state"]], schema.german(t["date"]) if t["date"] else "", "\n".join(filter(None, [t["result"], "über die Schnittstelle" if t.get("origin") else "von Hand"]))] for k, t in done.items()]], (24, 18, 14, 44))
        else:
            pdf.text_("Noch keine Tests eingetragen.", color=GREY)


def _criteria(pdf: Sheet, user, system: dict) -> None:
    keys, values = user.fields(), system["values"]
    asked = [c for c in criteria.CRITERIA if c["id"] in keys]
    if not asked:
        return
    pdf.head("KI-System nach Art. 3 Nr. 1 KI-Verordnung")
    if system["criteria"]["conclusion"]:
        pdf.text_(system["criteria"]["conclusion"])
    words = {"ki": "KI-generiert", "mensch": "Human Control"}
    pdf.grid([["Tatbestand", "Ergebnis", "Begründung"], *[[c["title"], dict(criteria.STATES).get(values[c["id"]], export.OPEN), "\n".join(filter(None, [
        (values[f"{c['id']}_reason"] or export.OPEN) if f"{c['id']}_reason" in keys else export.NO_ACCESS, words.get(system["criteria"]["origins"].get(c["id"], {}).get("origin"), "")]))]
        for c in asked]], (24, 16, 60))


def _datasets(pdf: Sheet, user, system: dict) -> None:
    keys = [(k, label) for k, label in [("dataset_name", "Name"), ("dataset_description.summary", "Zusammenfassung"), ("version", "Version"), ("dataset_collection.PII", "Personenbezogene Daten")]
            if k in user.dataset_fields()]
    if not keys:
        return
    pdf.head("Datensätze")
    if not system["datasets"]:
        pdf.text_(f"Testdatensatz: {schema.missing(system['values'])}", color=GREY)
        return
    pdf.grid([["Nr.", "Art", *[label for _, label in keys]], *[[d["number"], ROLES[d["role"]], *[d["values"][k] or export.OPEN for k, _ in keys]] for d in system["datasets"]]],
             (12, 20, *[17] * len(keys)))


def _evidence(pdf: Sheet, user, system: dict) -> None:
    """Dokumentation der Datensätze aus docsi data und hochgeladene Berichte"""
    if user.reads("dataset.dataset_name"):
        pdf.head("Datensatz-Dokumentation aus docsi data")
        pdf.text_(word(export.datasetdocs.STATES[system["dataset_docs"]["state"]]), color=GREY)
        if found := system["dataset_docs_list"]:
            pdf.grid([["Name", "Art", "Datenprofil", "Analyse", "Umgang mit Daten"], *[[d["name"], ROLES[d["role"]], f"{d['profile_filled']} von {d['profile_total']}", *["ja" if d[k] else "nein" for k in ("analysis", "data_handling")]] for d in found]], (34, 22, 16, 12, 16))
    if system["reports"]:
        pdf.head("Berichte")
        pdf.grid([["Kapitel", "Name", "Am"], *[[r["chapter"], r["name"], schema.german(r["at"][:10])] for r in system["reports"]]], (12, 68, 20))


def _risks(pdf: Sheet, user, system: dict, setup: dict) -> None:
    if not user.reads("area.risks"):
        return
    applies, entries, starts = system["risks"]["applies"], system["risk_check"]["entries"], setup["starts"]["from"]
    pdf.head("Risiken", 95 if applies else 30)
    pdf.text_(f"{system['risks']['done']} von {system['risks']['total']} Risiken aus dem Katalog geprüft, {len(applies)} treffen zu.")
    if not applies:
        return
    checks = {i: entries[i] for i in applies}
    top = pdf.get_y()
    _matrix(pdf, checks, risks.BEFORE, starts, "Vor den Maßnahmen", 16, top)
    _matrix(pdf, checks, risks.AFTER, starts, "Nach den Maßnahmen", 107, top)
    pdf.set_xy(16, top + 72)
    titles, names = {r["id"]: r["title"] for c in setup["catalog"] for r in c["risks"]}, dict(risks.LEVELS)

    def rated(check, pair):
        value = risks.score(check, pair)
        return f"{names[risks.level(value, starts)]} ({value})" if value else "nicht bewertet"
    pdf.grid([["Risiko", "Vorher", "Maßnahmen", "Nachher"], *[[f"{i} {titles[i]}" + (f"\n{c['note']}" if c["note"] else ""), rated(c, risks.BEFORE), export.against(system, i) or export.OPEN, rated(c, risks.AFTER)]
                                                                for i, c in checks.items()]], (36, 14, 36, 14))


def _parts(pdf: Sheet, user, system: dict, found: list[dict] | None, cleared: int) -> None:
    if not user.reads("area.sbom"):
        return
    pdf.head("Bestandteile (SBOM)")
    if not system["sboms"]:
        pdf.text_(f"SBOM: {word(schema.missing(system['values']))}", color=GREY)
        return
    kinds = [k for k in sbom.KINDS if any(k in b["kinds"] for b in system["sboms"])]
    pdf.text_(f"{system['packages']} verschiedene Pakete aus {len(system['sboms'])} SBOMs: {', '.join(sbom.KINDS[k] for k in kinds)}.")
    if found is not None:
        count, hot = Counter(f["severity"] for f in found), [f["id"] for f in found if f["exploited"]]
        pdf.text_("Bekannte Sicherheitslücken nach Schwere: " + (", ".join(f"{vulns.SEVERITIES[s]} {count[s]}" for s in vulns.SEVERITIES if count[s]) or "keine gefunden") + "."
                  + (f" Davon bereits ausgenutzt: {', '.join(hot)}." if hot else "") + (f" Mit Begründung als nicht betroffen gekennzeichnet: {cleared}." if cleared else "") + " Nicht alles ist prüfbar, Einzelheiten stehen in KIMS unter „Pakete“.")


def _trust(pdf: Sheet, user, system: dict) -> None:
    if not user.reads("area.vcio"):
        return
    pdf.head(f"Bewertung nach {vcio.SOURCE['title']}")
    pdf.text_(f"{system['vcio']['done']} von {system['vcio']['total']} Indikatoren bearbeitet.")
    if system["vcio"]["done"]:
        pdf.grid([["Wert", "Stufe"], *[[v["title"], export._level(system["vcio"]["values"][v["id"]]["level"])] for v in vcio.MODEL]], (70, 30))


def excerpt(system: dict, user, setup: dict, found: list[dict] | None, cleared: int, app_version: str) -> bytes:
    values, now = system["values"], datetime.now().astimezone()
    pdf = Sheet(f"{system['number']} {values['name']}", f"KIMS-F14 {app_version} · {system['number']} {values['name'][:60]} · Auszug vom {now:%d.%m.%Y, %H:%M} Uhr")
    pdf.text_(f"{system['number']} · Auszug aus dem KI-Managementsystem", 9, color=GREY, after=0.5)
    pdf.text_(values["name"], 20, True, NAVY, 1)
    state = export._review(system)
    draft = " " + word("Die Angaben hat noch niemand als geprüft gekennzeichnet.") if not system["reviewed"] else ""
    pdf.text_(f"Stand: {state}, zuletzt geändert am {datetime.fromisoformat(system['changed_at']).astimezone():%d.%m.%Y}.{draft}", bold=bool(draft), after=1)
    _factsheet(pdf, user, system)
    _criteria(pdf, user, system)
    _datasets(pdf, user, system)
    _evidence(pdf, user, system)
    _risks(pdf, user, system, setup)
    _parts(pdf, user, system, found, cleared)
    _trust(pdf, user, system)
    pdf.ln(2)
    pdf.text_(f"Abgerufen von {user.name}, Rolle {user.role}. Der Auszug enthält nur, was diese Rolle lesen darf. Risikostufen sind eine Orientierung und keine Rechtsberatung.", 7, color=GREY)
    return bytes(pdf.output())
