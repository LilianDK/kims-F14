"""Die Folie als Datei: ODP (OpenDocument, zum Beispiel für LibreOffice Impress oder Collabora) und PDF. Woher jeder Teil kommt, steht in den Notizen der ODP."""
import io
import math
import re
import zipfile
from xml.sax.saxutils import escape

from fpdf import FPDF

import slide
from pdf import FONTS, GREY, LINE, NAVY, SOFT

WIDTH, HEIGHT, EDGE, GAP = 28.0, 15.75, 1.4, 0.6        # Zentimeter, 16:9
TOP, BOX = 3.3, 10.8                                    # Kästen: Abstand von oben und Höhe
COLUMN = (WIDTH - 2 * EDGE - 2 * GAP) / 3
POINT = 0.0353                                          # Zentimeter
OPEN = "Noch offen"
_NS = " ".join(f'xmlns:{k}="urn:oasis:names:tc:opendocument:xmlns:{v}"' for k, v in
               {"office": "office:1.0", "style": "style:1.0", "text": "text:1.0", "draw": "drawing:1.0", "fo": "xsl-fo-compatible:1.0", "svg": "svg-compatible:1.0", "presentation": "presentation:1.0", "manifest": "manifest:1.0"}.items())
_XML = '<?xml version="1.0" encoding="UTF-8"?>\n'
_TYPE = "application/vnd.oasis.opendocument.presentation"


def _size(parts: list[dict], wide: float) -> float:
    """Größte Schrift in Punkt, mit der alle Texte in ihren Kasten passen. wide: mittlere Breite eines Zeichens im Verhältnis zur Schriftgröße"""
    def high(text, size):
        most = (COLUMN - 0.8) / (size * POINT * wide)
        return sum(math.ceil(max(len(line), 1) / most) for line in text.split("\n")) * size * POINT * 1.35 + 0.2 * text.count("\n")
    return next((size for size in (16, 15, 14, 13, 12, 11, 10, 9) if all(high(p["text"], size) <= BOX - 2.6 for p in parts)), 8)


def _left(n: int) -> float:
    return EDGE + n * (COLUMN + GAP)


def _hex(color: tuple) -> str:
    return "#" + "".join(f"{c:02x}" for c in color)


def _clean(text: str) -> str:
    return escape(re.sub(r"[^\t\n\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text))


def _notes(parts: list[dict]) -> list[str]:
    return ["Woher die Texte kommen:", *(slide.lineage(p) for p in parts)]


def _text_style(name: str, size: float, color: tuple, bold: bool = False) -> str:
    weight = ' fo:font-weight="bold"' if bold else ""
    return (f'<style:style style:name="{name}" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.2cm" fo:line-height="115%"/>'
            f'<style:text-properties fo:font-family="\'Liberation Sans\', Arial, sans-serif" fo:font-size="{size}pt" fo:color="{_hex(color)}" fo:language="de" fo:country="DE"{weight}/></style:style>')


def _frame(x: float, y: float, w: float, h: float, style: str, text: str, about: str = "") -> str:
    lines = "".join(f'<text:p text:style-name="{style}">{_clean(line)}</text:p>' for line in text.split("\n"))
    return (f'<draw:frame draw:style-name="plain" draw:layer="layout" svg:x="{x:.2f}cm" svg:y="{y:.2f}cm" svg:width="{w:.2f}cm" svg:height="{h:.2f}cm"{about}>'
            f"<draw:text-box>{lines}</draw:text-box></draw:frame>")


def odp(name: str, foot: str, parts: list[dict]) -> bytes:
    styles, body = [_text_style("title", 26, NAVY, True), _text_style("head", 16, NAVY, True), _text_style("small", 9, GREY), _text_style("notes", 12, (0, 0, 0))], []
    size = _size(parts, 0.5)
    for n, p in enumerate(parts):
        x, text = _left(n), p["text"] or OPEN
        styles.append(_text_style(f"body{n}", size, (17, 24, 39) if p["text"] else GREY))
        body.append(f'<draw:rect draw:style-name="box" draw:layer="layout" svg:x="{x:.2f}cm" svg:y="{TOP}cm" svg:width="{COLUMN:.2f}cm" svg:height="{BOX}cm"/>')
        body.append(_frame(x + 0.4, TOP + 0.3, COLUMN - 0.8, 1, "head", p["title"]))
        body.append(_frame(x + 0.4, TOP + 1.5, COLUMN - 0.8, BOX - 2.4, f"body{n}", text))
        if slide.mark(p):
            body.append(_frame(x + 0.4, TOP + BOX - 0.8, COLUMN - 0.8, 0.6, "small", slide.mark(p)))
    content = f"""{_XML}<office:document-content {_NS} office:version="1.3"><office:automatic-styles>
<style:style style:name="page" style:family="drawing-page"><style:drawing-page-properties draw:fill="solid" draw:fill-color="#ffffff" presentation:display-footer="false" presentation:display-page-number="false" presentation:display-date-time="false"/></style:style>
<style:style style:name="box" style:family="graphic"><style:graphic-properties draw:fill="solid" draw:fill-color="{_hex(SOFT)}" draw:stroke="solid" svg:stroke-width="0.03cm" svg:stroke-color="{_hex(LINE)}"/></style:style>
<style:style style:name="plain" style:family="graphic"><style:graphic-properties draw:fill="none" draw:stroke="none" draw:auto-grow-height="false" fo:wrap-option="wrap" fo:padding-left="0cm" fo:padding-right="0cm" fo:padding-top="0cm" fo:padding-bottom="0cm" draw:textarea-vertical-align="top"/></style:style>
{''.join(styles)}</office:automatic-styles><office:body><office:presentation>
<draw:page draw:name="{_clean(name).replace('"', '&quot;')}" draw:style-name="page" draw:master-page-name="KIMS">
{_frame(EDGE, 1.3, WIDTH - 2 * EDGE, 1.6, "title", name)}
{''.join(body)}
{_frame(EDGE, HEIGHT - 1.2, WIDTH - 2 * EDGE, 0.6, "small", foot)}
<presentation:notes draw:style-name="page"><draw:page-thumbnail draw:layer="layout" svg:x="3cm" svg:y="2cm" svg:width="15cm" svg:height="8.44cm" draw:page-number="1" presentation:class="page"/>
{_frame(2, 12, 17, 13, "notes", chr(10).join(_notes(parts)), ' presentation:class="notes"')}</presentation:notes>
</draw:page></office:presentation></office:body></office:document-content>"""
    layout = f"""{_XML}<office:document-styles {_NS} office:version="1.3"><office:automatic-styles>
<style:page-layout style:name="wide"><style:page-layout-properties fo:page-width="{WIDTH}cm" fo:page-height="{HEIGHT}cm" fo:margin-top="0cm" fo:margin-bottom="0cm" fo:margin-left="0cm" fo:margin-right="0cm" style:print-orientation="landscape"/></style:page-layout>
<style:page-layout style:name="paper"><style:page-layout-properties fo:page-width="21cm" fo:page-height="29.7cm" style:print-orientation="portrait"/></style:page-layout>
</office:automatic-styles><office:master-styles><draw:layer-set><draw:layer draw:name="layout"/></draw:layer-set>
<style:master-page style:name="KIMS" style:page-layout-name="wide"><presentation:notes style:page-layout-name="paper"/></style:master-page></office:master-styles></office:document-styles>"""
    entries = "".join(f'<manifest:file-entry manifest:full-path="{path}" manifest:media-type="{type_}"/>' for path, type_ in (("/", _TYPE), ("content.xml", "text/xml"), ("styles.xml", "text/xml")))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("mimetype", _TYPE, zipfile.ZIP_STORED)        # muss vorn und unkomprimiert stehen
        file.writestr("content.xml", content)
        file.writestr("styles.xml", layout)
        file.writestr("META-INF/manifest.xml", f'{_XML}<manifest:manifest {_NS} manifest:version="1.3">{entries}</manifest:manifest>')
    return out.getvalue()


def pdf(name: str, foot: str, parts: list[dict]) -> bytes:
    page = FPDF(orientation="L", unit="cm", format=(HEIGHT, WIDTH))
    page.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
    page.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
    page.set_auto_page_break(False)
    page.set_margin(0)
    page.c_margin = 0
    page.set_title(name)
    page.set_lang("de-DE")
    page.set_creator("KIMS-F14")
    page.add_page()

    def write(x, y, w, text, size, color=GREY, bold=False):
        page.set_font("DejaVu", "B" if bold else "", size)
        page.set_text_color(*color)
        page.set_xy(x, y)
        page.multi_cell(w, size * POINT * 1.35, text, align="L")
    write(EDGE, 1.3, WIDTH - 2 * EDGE, name, 24, NAVY, True)
    page.set_fill_color(*SOFT)
    page.set_draw_color(*LINE)
    page.set_line_width(0.03)
    size = _size(parts, 0.56)
    for n, p in enumerate(parts):
        x, text = _left(n), p["text"] or OPEN
        page.rect(x, TOP, COLUMN, BOX, "DF")
        write(x + 0.4, TOP + 0.4, COLUMN - 0.8, p["title"], 15, NAVY, True)
        write(x + 0.4, TOP + 1.5, COLUMN - 0.8, text, size, (17, 24, 39) if p["text"] else GREY)     # DejaVu läuft breiter als Liberation Sans
        if slide.mark(p):
            write(x + 0.4, TOP + BOX - 0.7, COLUMN - 0.8, slide.mark(p), 8)
    write(EDGE, HEIGHT - 1.1, WIDTH - 2 * EDGE, foot, 8)
    return bytes(page.output())
