"""Zweiseiter im Marketing Material: zwei Seiten A4 über eine KI-Anwendung, als PDF und ODT, auf Deutsch und Englisch.

build() stellt aus der Anwendung zusammen, was auf den Seiten steht. Vorschau, PDF und ODT nehmen alle dasselbe. Die Texte selbst und ihre Herkunft stehen in slide.py.
Was offen ist, fehlt auf den Seiten und steht nur in KIMS als offen.
"""
import io
import zipfile

from fpdf import FPDF
from PIL import Image

import schema
import slide
from lang import tr, word
from pdf import GREY, KHAKI, LINE, NAVY, add_fonts
from slidefile import _NS, _XML, _clean, _hex

INK, WHITE = (26, 33, 54), (255, 255, 255)
FACTS = ["risk", "pii", "security_class", "hosting", "certification"]
STATE = ["version", "lifecycle", "go_live"]
ODT = "application/vnd.oasis.opendocument.text"


# ---------- Was darauf steht ----------
def build(system: dict, foot: str) -> dict:
    """system: Sicht der Rolle auf die Anwendung, Texte schon in der gewünschten Sprache"""
    own = {p["key"]: p for p in (*system["marketing"]["slide"]["parts"], *system["marketing"]["slide"]["leaflet"])}
    values, fields = system["values"], {f["key"]: f for f in schema.FIELDS}
    titles = {"complication": tr("Das Problem", "The problem"), "solution": tr("Die Lösung", "The solution"), "status": tr("Stand", "Status")}

    def title(key):
        return titles.get(key) or word(slide.BY_KEY[key]["title"])

    def part(key):
        p = own.get(key)
        return {"key": key, "title": title(key), "text": p["text"], "origin": p["origin"], "items": [t.strip() for t in p["text"].split("\n") if t.strip()]} if p and p["text"] else None

    def facts(keys):
        rows = [[word(fields[k]["label"]), word(schema.shown(fields[k], values))] for k in keys if k in fields and values.get(k)]
        return [r for r in rows if r[1] and len(r[1]) <= 120]
    trust = facts(FACTS)
    if values.get("risk") and trust and not system["reviewed"]:       # die Risikostufe steht vorn
        trust[0][1] += tr(" (Einschätzung, noch nicht geprüft)", " (assessment, not checked yet)")
    images = [m for m in system["marketing"]["materials"] if m["kind"] == "image"][:2]
    if own.get("solution"):         # auf der Folie ist mehr Platz als in einer Spalte
        own["solution"] = {**own["solution"], "text": slide.shorten(own["solution"]["text"], 45)}
    page = {k: part(k) for k in ("message", "audience", "complication", "solution", "benefit", "steps", "example", "roles", "status", "contact")}
    return {"name": values["name"], "parts": {k: p for k, p in page.items() if p}, "images": [{"id": m["id"], "title": word(m["title"]), "alt": m["alt"]} for m in images],
            "trust": {"title": tr("Daten und Vertrauen", "Data and trust"), "rows": trust}, "state": {"title": titles["status"], "rows": facts(STATE)}, "foot": foot,
            "ai": [title(k) for k, p in page.items() if p and own[k]["origin"] == "ki"], "open": [k for k, p in page.items() if k in own and not p]}


def _mark(page: dict) -> str:
    return tr("Mit KI entworfen, noch nicht bestätigt: ", "Drafted with AI, not confirmed yet: ") + ", ".join(page["ai"]) if page["ai"] else ""


# ---------- PDF ----------
LEFT, WIDE, BOTTOM = 18, 174, 279


class _Paper(FPDF):
    def __init__(self, page: dict, size: float):
        super().__init__(format="A4")
        add_fonts(self)
        self.page_, self.size = page, size
        self.set_auto_page_break(False)
        self.set_margin(0)
        self.c_margin = 0
        self.set_title(page["name"])
        self.set_lang(tr("de-DE", "en-GB"))
        self.set_creator("KIMS-F14")

    def write_(self, x, y, w, text, size=None, color=INK, display=False, dry=False) -> float:
        """Text setzen, gibt die Höhe zurück"""
        size = size or self.size
        self.set_font("Marcellus" if display else "DejaVu", "", size)
        self.set_text_color(*color)
        self.set_xy(x, y)
        return self.multi_cell(w, size * 0.3528 * (1.25 if display else 1.45), text, align="L", dry_run=dry, output="HEIGHT")

    def rule(self, x, y, w):
        self.set_fill_color(*KHAKI)
        self.rect(x, y, w, 0.35, "F")

    def block(self, x, y, w, title, text, dry=False) -> float:
        """Khakilinie, Überschrift, Text"""
        if not dry:
            self.rule(x, y, w)
        high = self.write_(x, y + 3, w, title, self.size * 1.45, NAVY, True, dry)
        return high + 5 + self.write_(x, y + high + 5, w, text, dry=dry)

    def table_(self, x, y, w, title, rows, dry=False) -> float:
        if not dry:
            self.rule(x, y, w)
        at = y + 5 + self.write_(x, y + 3, w, title, self.size * 1.45, NAVY, True, dry)
        for label, value in rows:
            high = max(self.write_(x, at, w * 0.42, label, color=GREY, dry=dry), self.write_(x + w * 0.45, at, w * 0.55, value, dry=dry))
            at += high + 2
            if not dry:
                self.set_draw_color(*LINE)
                self.line(x, at - 1, x + w, at - 1)
        return at - y

    def foot_(self):
        mark = _mark(self.page_)
        self.write_(LEFT, 283, WIDE - 12, " · ".join(filter(None, [self.page_["foot"], mark])), 6.5, GREY)
        self.write_(LEFT + WIDE - 8, 283, 8, f"{self.page_no()} / 2", 6.5, GREY)


def _columns(pdf: _Paper, y: float, parts: list[dict], dry=False) -> float:
    if not parts:
        return 0
    gap = 8
    w = (WIDE - gap * (len(parts) - 1)) / len(parts)
    return max(pdf.block(LEFT + n * (w + gap), y, w, p["title"], p["text"], dry) for n, p in enumerate(parts)) + 7


def _band(pdf: _Paper, y: float, part: dict, dry=False) -> float:
    """Nutzen als dunkelblaues Band"""
    items, gap, pad = part["items"], 8, 7
    w = (WIDE - 2 * pad - gap * (len(items) - 1)) / len(items)
    head = pdf.write_(LEFT + pad, y + pad, WIDE, part["title"], pdf.size * 1.45, WHITE, True, True)
    high = max(pdf.write_(LEFT, y, w, t, dry=True) for t in items) + head + 2 * pad + 3
    if not dry:
        pdf.set_fill_color(*NAVY)
        pdf.rect(LEFT, y, WIDE, high, "F")
        pdf.write_(LEFT + pad, y + pad, WIDE - 2 * pad, part["title"], pdf.size * 1.45, WHITE, True)
        for n, t in enumerate(items):
            pdf.write_(LEFT + pad + n * (w + gap), y + pad + head + 3, w, t, color=WHITE)
    return high + 7


def _picture(pdf: _Paper, x: float, y: float, w: float, h: float, image: tuple | None) -> tuple[float, float]:
    """Bild in seinem Seitenverhältnis, mit feinem Rahmen. Gibt Breite und Höhe zurück."""
    if not image or h < 30:
        return 0, 0
    content, alt, (wide, high) = image
    scale = min(w / wide, h / high)
    pdf.image(io.BytesIO(content), x, y, wide * scale, high * scale, alt_text=alt)
    pdf.set_draw_color(*LINE)
    pdf.rect(x, y, wide * scale, high * scale)
    return wide * scale, high * scale


def _steps(pdf: _Paper, y: float, part: dict, dry=False) -> float:
    items, gap = part["items"], 8
    w = (WIDE - gap * (len(items) - 1)) / len(items)
    head = pdf.write_(LEFT, y, WIDE, part["title"], pdf.size * 1.9, NAVY, True, dry)
    high = 0
    for n, t in enumerate(items):
        x, top = LEFT + n * (w + gap), y + head + 4
        if not dry:
            pdf.rule(x, top, w)
        number = pdf.write_(x, top + 3, w, str(n + 1), 24, KHAKI, True, dry)
        high = max(high, number + 5 + pdf.write_(x, top + number + 5, w, t, dry=dry))
    return head + high + 12


def _rows(page: dict) -> list[list[tuple]]:
    """Unterer Teil von Seite 2: je Zeile höchstens zwei Hälften aus Text und Tabelle"""
    parts = page["parts"]
    cells = [(parts.get("example"), None), (parts.get("roles"), None), (parts.get("status"), page["state"]), (parts.get("contact"), None), (None, page["trust"])]
    cells = [(part, table if table and table["rows"] else None) for part, table in cells if part or table and table["rows"]]
    return [cells[n:n + 2] for n in range(0, len(cells), 2)]


def _halves(pdf: _Paper, y: float, page: dict, dry=False) -> float:
    start = y
    for row in _rows(page):
        w = (WIDE - 8) / 2 if len(row) == 2 else WIDE
        y += max(_side(pdf, LEFT + n * (w + 8), y, w, part, table, dry) for n, (part, table) in enumerate(row)) + 7
    return y - start


def _side(pdf: _Paper, x: float, y: float, w: float, part: dict | None, table: dict | None, dry=False) -> float:
    """Text, Tabelle oder Text mit den Angaben der Tabelle darunter"""
    if not part:
        return pdf.table_(x, y, w, table["title"], table["rows"], dry)
    high = pdf.block(x, y, w, part["title"], part["text"], dry)
    for label, value in table["rows"] if table else ():
        high += 1.5 + pdf.write_(x, y + high + 1.5, w, f"{label}: {value}", color=GREY, dry=dry)
    return high


def _draw(page: dict, images: list, size: float, least: float) -> tuple[_Paper, bool, list[float]]:
    """Beide Seiten. Das Bild bekommt jeweils die Höhe, die der Text übrig lässt, mindestens least."""
    pdf, parts, shown = _Paper(page, size), page["parts"], []
    # Seite 1
    pdf.add_page()
    y = 20 + pdf.write_(LEFT, 20, WIDE, page["name"], 30, NAVY, True) + 3
    if "message" in parts:
        y += pdf.write_(LEFT, y, WIDE, parts["message"]["text"], 14, INK, True) + 6
    columns = [parts[k] for k in ("audience", "complication", "solution") if k in parts]
    room = BOTTOM - y - _columns(pdf, y, columns, True) - (_band(pdf, y, parts["benefit"], True) if "benefit" in parts else 0)
    fits = room >= (least if images else 0)
    y += _picture_row(pdf, y, room, images[:1], shown)
    y += _columns(pdf, y, columns)
    if "benefit" in parts:
        _band(pdf, y, parts["benefit"])
    pdf.foot_()
    # Seite 2
    pdf.add_page()
    y = 20
    if "steps" in parts:
        y += _steps(pdf, y, parts["steps"])
    room = BOTTOM - y - _halves(pdf, y, page, True)
    fits = fits and room >= (least if len(images) > 1 else 0)
    y += _picture_row(pdf, y, room, images[1:2], shown)
    _halves(pdf, y, page)
    pdf.foot_()
    return pdf, fits, shown


def _picture_row(pdf: _Paper, y: float, room: float, image: list, shown: list[float]) -> float:
    """Bild über die ganze Breite. Bleibt danach viel Platz, kommt es mit in den Abstand, damit die Seite nicht unten leer ist."""
    if not image:
        return 0
    _, high = _picture(pdf, LEFT, y, WIDE, room - 7, image[0])
    shown.append(high)
    return high + 7 + min(room - high - 7, 8) if high else 0


def _fitting(page: dict, images: list) -> tuple[_Paper, float, list[float]]:
    """Größte Schrift, mit der es bei zwei Seiten bleibt und die Bilder lesbar groß sind"""
    for size, least in [(n, 95) for n in (11, 10.5, 10, 9.5, 9)] + [(n, 40) for n in (9, 8.5, 8, 7.5)]:
        pdf, fits, shown = _draw(page, images, size, least)
        if fits:
            break
    return pdf, size, shown


def _picture_data(content: bytes, alt: str) -> tuple | None:
    """Als JPEG, weil nicht jedes Programm WebP öffnet"""
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.thumbnail((1600, 1600))
            out = io.BytesIO()
            image.convert("RGB").save(out, "JPEG", quality=88)
            return out.getvalue(), alt, image.size
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def pdf(page: dict, contents: list[bytes]) -> bytes:
    return bytes(_fitting(page, _images(page, contents))[0].output())


def _images(page: dict, contents: list[bytes]) -> list:
    return [i for i in (_picture_data(c, m["alt"] or m["title"]) for c, m in zip(contents, page["images"])) if i]


# ---------- ODT ----------
def _p(style: str, text: str) -> str:
    return "".join(f'<text:p text:style-name="{style}">{_clean(t)}</text:p>' for t in text.split("\n"))


def _h(text: str, style: str = "H2", level: int = 2) -> str:
    return f'<text:h text:style-name="{style}" text:outline-level="{level}">{_clean(text)}</text:h>'


def _table(name: str, cells: list[str], style: str = "cell") -> str:
    """Eine Zeile, Spalten gleich breit"""
    if not cells:
        return ""
    return (f'<table:table table:name="{name}" table:style-name="table"><table:table-column table:style-name="col{len(cells)}" table:number-columns-repeated="{len(cells)}"/><table:table-row>'
            + "".join(f'<table:table-cell table:style-name="{style}{"" if n < len(cells) - 1 else "last"}" office:value-type="string">{c}</table:table-cell>' for n, c in enumerate(cells)) + "</table:table-row></table:table>" + _p("gap", ""))


def _frame(n: int, image: tuple, wide: float, high: float) -> str:
    return (f'<text:p text:style-name="picture"><draw:frame draw:name="{tr("Bild", "Image")} {n + 1}" draw:style-name="image" text:anchor-type="as-char" svg:width="{wide / 10:.2f}cm" svg:height="{high / 10:.2f}cm">'
            f'<draw:image xlink:href="Pictures/{n}.jpg" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/><svg:title>{_clean(image[1])}</svg:title></draw:frame></text:p>')


def odt(page: dict, contents: list[bytes]) -> bytes:
    images = _images(page, contents)
    _, size, shown = _fitting(page, images)
    parts, size = page["parts"], size - 0.5             # etwas Luft, weil andere Programme anders umbrechen
    body = [_h(page["name"], "H1", 1), _p("message", parts["message"]["text"]) if "message" in parts else ""]
    pictures = [_frame(n, images[n], images[n][2][0] * (high - 6) / images[n][2][1], high - 6) if high else "" for n, high in enumerate(shown)] + ["", ""]
    body.append(pictures[0])
    body.append(_table("Text", [_h(parts[k]["title"]) + _p("body", parts[k]["text"]) for k in ("audience", "complication", "solution") if k in parts], "ruled"))
    if "benefit" in parts:
        items = parts["benefit"]["items"]
        body.append(_table("Nutzen", [(_h(parts["benefit"]["title"], "H2white") if n == 0 else _p("H2white", " ")) + _p("white", t) for n, t in enumerate(items)], "navy"))
    if "steps" in parts:
        body += [_h(parts["steps"]["title"], "H2page"), _table("Schritte", [_p("number", str(n + 1)) + _p("body", t) for n, t in enumerate(parts["steps"]["items"])], "ruled")]
    else:
        body.append(_p("break", ""))
    body.append(pictures[1])
    for n, row in enumerate(_rows(page)):
        body.append(_table(f"Text{n + 2}", [_h(part["title"] if part else table["title"]) + (_p("body", part["text"]) if part else "")
                                            + "".join(_p("fact", f"{label}: {value}") for label, value in (table["rows"] if table else ())) for part, table in row], "ruled"))
    return _odt_file("".join(body), " · ".join(filter(None, [page["foot"], _mark(page)])), size, images)


def _odt_file(body: str, foot: str, size: float, images: list) -> bytes:
    country = f'fo:language="{tr("de", "en")}" fo:country="{tr("DE", "GB")}"'

    def style(name, size_, color, more="", display=False, text=""):
        font = "'Marcellus', 'Liberation Serif', serif" if display else "'Liberation Sans', Arial, sans-serif"
        return f'<style:style style:name="{name}" style:family="paragraph"><style:paragraph-properties {more}/><style:text-properties fo:font-family="{font}" fo:font-size="{size_}pt" fo:color="{_hex(color)}" {country} {text}/></style:style>'

    def cell(name, more, last):
        side = "0cm" if last else "0.5cm"
        return f'<style:style style:name="{name}{"last" if last else ""}" style:family="table-cell"><style:table-cell-properties fo:border="none" {more.replace("SIDE", side)}/></style:style>'
    names = _NS + ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:xlink="http://www.w3.org/1999/xlink"'
    space = 'fo:margin-top="0cm" fo:margin-bottom="{}cm" fo:line-height="{}%"'.format
    styles = "".join([
        style("H1", 28, NAVY, space(0.2, 100), True), style("message", 13, INK, space(0.4, 115), True), style("H2", size * 1.4, NAVY, space(0.15, 105), True), style("H2white", size * 1.4, WHITE, space(0.15, 105), True),
        style("H2page", size * 1.8, NAVY, space(0.3, 105) + ' fo:break-before="page"', True), style("break", 2, INK, 'fo:break-before="page"'), style("number", 22, KHAKI, space(0.1, 100), True), style("body", size, INK, space(0.1, 120)),
        style("white", size, WHITE, space(0.1, 120)), style("fact", size, GREY, space(0.1, 120)), style("gap", 7, INK, space(0, 100)), style("picture", 4, INK, space(0.4, 100)),
        *(f'<style:style style:name="col{n}" style:family="table-column"><style:table-column-properties style:column-width="{17.4 / n:.2f}cm"/></style:style>' for n in range(1, 6)),
        '<style:style style:name="table" style:family="table"><style:table-properties style:width="17.4cm" table:align="left"/></style:style>',
        *(cell("ruled", f'fo:border-top="1pt solid {_hex(KHAKI)}" fo:padding-top="0.2cm" fo:padding-right="SIDE" fo:padding-left="0cm" fo:padding-bottom="0cm"', last) for last in (False, True)),
        *(cell("navy", f'fo:background-color="{_hex(NAVY)}" fo:padding="0.4cm"', last) for last in (False, True)),
        '<style:style style:name="image" style:family="graphic"><style:graphic-properties style:vertical-pos="top" style:vertical-rel="baseline" ' + f'fo:border="0.5pt solid {_hex(LINE)}"/></style:style>'])
    content = f'{_XML}<office:document-content {names} office:version="1.3"><office:automatic-styles>{styles}</office:automatic-styles><office:body><office:text>{body}</office:text></office:body></office:document-content>'
    layout = f"""{_XML}<office:document-styles {names} office:version="1.3"><office:automatic-styles>
<style:page-layout style:name="A4"><style:page-layout-properties fo:page-width="21cm" fo:page-height="29.7cm" fo:margin-top="1.8cm" fo:margin-bottom="0.9cm" fo:margin-left="1.8cm" fo:margin-right="1.8cm" style:print-orientation="portrait"/>
<style:footer-style><style:header-footer-properties fo:min-height="0.6cm" fo:margin-top="0.2cm"/></style:footer-style></style:page-layout>{style("foot", 6.5, GREY)}</office:automatic-styles>
<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="A4"><style:footer>{_p("foot", foot)}</style:footer></style:master-page></office:master-styles></office:document-styles>"""
    files = [("content.xml", "text/xml", content), ("styles.xml", "text/xml", layout), *((f"Pictures/{n}.jpg", "image/jpeg", i[0]) for n, i in enumerate(images))]
    entries = "".join(f'<manifest:file-entry manifest:full-path="{path}" manifest:media-type="{type_}"/>' for path, type_ in [("/", ODT), *((p, t) for p, t, _ in files)])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("mimetype", ODT, zipfile.ZIP_STORED)          # muss vorn und unkomprimiert stehen
        for path, _, data in files:
            file.writestr(path, data)
        file.writestr("META-INF/manifest.xml", f'{_XML}<manifest:manifest {_NS} manifest:version="1.3">{entries}</manifest:manifest>')
    return out.getvalue()
