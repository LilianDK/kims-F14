"""Anleitung aus app/docs als PDF: Überschriften, Absätze, Listen, Tabellen und Codeblöcke. Mehr Markdown kommt dort nicht vor."""
import re
from pathlib import Path

from package import VERSION
from pdf import GREY, NAVY, SOFT, Sheet

DOCS = Path(__file__).parent / "docs"


def _inline(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\*\*|`", "", text).replace("&lt;", "<").replace("&gt;", ">").replace("- [ ] ", "")


def _code(pdf: Sheet, lines: list[str]) -> None:
    pdf.set_font("DejaVu", "", 7)
    pdf.set_text_color(0, 0, 0)
    pdf.set_fill_color(*SOFT)
    pdf.multi_cell(0, 4, "\n".join(lines).replace("  ", "\u00a0\u00a0"), align="L", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def document(name: str, lang: str) -> bytes:
    lines = (DOCS / (f"{name}.de.md" if lang == "de" else f"{name}.md")).read_text(encoding="utf-8").split("\n")
    pdf = Sheet(lines[0].lstrip("# "), f"KIMS-F14 {VERSION}")
    pdf.set_lang("de-DE" if lang == "de" else "en-GB")
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith("```"):
            start = i
            while not lines[i].startswith("```"):
                i += 1
            _code(pdf, lines[start:i])
            i += 1
        elif line.startswith("|"):
            rows = [line]
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            cells = [[_inline(c.strip()) for c in r.strip("|").split("|")] for r in rows if not re.fullmatch(r"[|\s:-]+", r)]
            longest = [max(8, *(min(60, len(r[c])) for r in cells)) for c in range(len(cells[0]))]
            pdf.grid(cells, tuple(longest))
        elif line.startswith("# "):
            pdf.text_(line[2:], 20, True, NAVY, 2)
        elif line.startswith("## "):
            pdf.head(_inline(line[3:]))
        elif line.startswith("### "):
            if pdf.will_page_break(25):
                pdf.add_page()
            pdf.text_(_inline(line[4:]), 10, True, NAVY, 1)
        elif line.startswith("> "):
            pdf.text_(_inline(line[2:]), 9, color=GREY)
        elif line.strip():
            box = line.startswith("- [ ] ")
            text = _inline(line)
            pdf.text_(f"\u25a1 {text}" if box else f"\u2022 {text[2:]}" if text.startswith("- ") else text)
    return bytes(pdf.output())
