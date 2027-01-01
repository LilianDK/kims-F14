"""Englische Oberfläche: Alles, was als fester Text beim Menschen ankommt, hat eine englische Fassung, und Gespeichertes bleibt deutsch"""
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import main
from openpyxl import load_workbook

APP = Path(main.__file__).parent      # im fertigen Image liegt die App nicht neben den Tests
GERMAN = re.compile(r"[äöüßÄÖÜ„]|\b(und|oder|der|die|das|nicht|ist|für|mit|von|ein|eine|kein|keine|auf|nur|noch|wird|sind|aus|bei|nach|ohne|offen|alle|Datei|Bild|Zweck|Herkunft|Anwendung|Paket|Pakete|Modell|Risiken)\b")
EN = {"Cookie": "kims_lang=en"}


class _Page(HTMLParser):
    """Sichtbare Texte und beschreibende Attribute der Seite, so zerlegt, wie der Browser Textknoten bildet"""
    def __init__(self):
        super().__init__()
        self.found, self.skip, self.own = [], 0, []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if tag not in ("input", "br", "meta", "link", "img", "hr", "path", "rect", "circle"):
            self.own.append("data-en" in attrs)
        self.found += [v for k in ("placeholder", "aria-label", "title", "alt") if (v := attrs.get(k)) and f"data-en-{k}" not in attrs]

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        if self.own:
            self.own.pop()

    def handle_data(self, data):
        if data.strip() and not self.skip and not any(self.own):
            self.found.append(" ".join(data.split()))


def _german(texts) -> list[str]:
    import lang
    lang.use("en")
    try:
        return sorted({t for t in texts if GERMAN.search(lang.word(t))})
    finally:
        lang.use("de")


def _strings(data, skip=()):
    if isinstance(data, dict):
        for k, v in data.items():
            if k not in skip:
                yield from _strings(v, skip)
    elif isinstance(data, list):
        for v in data:
            yield from _strings(v, skip)
    elif isinstance(data, str):
        yield data


def test_dictionary_is_sound():
    words = json.loads((APP / "static" / "en.json").read_text(encoding="utf-8"))
    assert [de for de, en in words.items() if de.count("{}") != en.count("{}")] == []
    assert [de for de, en in words.items() if not en.strip()] == []
    assert [en for en in words.values() if "—" in en] == []


def test_whole_page_has_english():
    page = _Page()
    page.feed((APP / "static" / "index.html").read_text(encoding="utf-8"))
    assert len(page.found) > 300
    assert _german(page.found) == []


def test_catalogues_have_english(client):
    schema = client.get("/api/schema").json()
    model = client.get("/api/model").json()
    access = client.get("/api/access").json()
    # chat: Beispielfragen stehen im Browser als Paar. query, where, items: Kennungen. original: Wortlaut der Quelle
    assert _german(_strings({k: v for k, v in schema.items() if k != "chat"}, {"query", "where", "items", "original", "id", "key", "text_de"})) == []
    assert _german(_strings({k: model[k] for k in ("objects", "types", "fields")}, {"id", "key"})) == []
    assert _german(_strings(access["resources"])) == []


def test_word(client):
    import lang
    lang.use("en")
    try:
        assert lang.word("Zweck: Ziel") == "Purpose: goal"
        assert lang.word("Datensätze (20)") == "Data sets (20)"
        assert lang.word(": Zweck: Ziel") == ": Purpose: goal"
        assert lang.word("Ergänzung von KIMS. Werte: Begrenzt (Transparenz, Art. 50), Minimal") == "Added by KIMS. Values: Limited (transparency, Art. 50), Minimal"
        assert lang.word("Neues Feld „Status“: Architect lesen, Auditor kein Zugriff") == "New field “Status”: Architect read, Auditor no access"
        assert lang.word("Frei geschriebener Text einer Person") == "Frei geschriebener Text einer Person"
        assert lang.written("offen\n31.12.2026") == "open\n2026-12-31"
    finally:
        lang.use("de")
    assert lang.word("Zweck: Ziel") == "Zweck: Ziel" and lang.written("31.12.2026") == "31.12.2026"


def test_api_stays_german(client):
    """Feste Texte übersetzt erst die Oberfläche, sonst könnte ein englischer Text einen gespeicherten überschreiben"""
    english, german = ([{k: v for k, v in f.items() if k != "hint"} for f in client.get("/api/schema", headers=h).json()["fields"]] for h in (EN, {}))       # Erklärungen eigener Felder schreiben Menschen
    assert english == german
    system = client.get("/api/systems").json()[0]
    fixed = [f["key"] for f in german if f["options"] or f["type"] in ("date", "number", "flag")]
    english, german = (client.get(f"/api/systems/{system['id']}", headers=h).json()["values"] for h in (EN, {}))
    assert [english[k] for k in fixed] == [german[k] for k in fixed] and english["goal"] != german["goal"]


def test_files_follow_the_language(client):
    system = client.get("/api/systems").json()[0]
    book = client.get("/api/export", headers=EN)
    assert "ai-applications_" in book.headers["content-disposition"]
    sheets = load_workbook(io.BytesIO(book.content))
    assert sheets.sheetnames[0] == "AI applications" and sheets.active["B1"].value.endswith("Name of the AI application")
    assert load_workbook(io.BytesIO(client.get("/api/export").content)).sheetnames[0] == "KI-Anwendungen"
    text = client.get(f"/api/systems/{system['id']}/export", headers=EN).text
    assert "## Risks from the catalogue" in text and "Accountability for interpretations: open" in text
    for path in (f"systems/{system['id']}/pdf", f"systems/{system['id']}/slide.pdf", "access/roles.pdf"):
        assert client.get(f"/api/{path}", headers=EN).content.startswith(b"%PDF")
    assert client.get("/api/release-notes", headers=EN).json()["markdown"] != client.get("/api/release-notes").json()["markdown"]


def test_log_keeps_stored_values(client):
    """Alte und neue Werte sind ein Nachweis und stehen auch in der englischen Datei im Wortlaut"""
    rows = list(load_workbook(io.BytesIO(client.get("/api/trail/export.xlsx", headers=EN).content)).active.iter_rows(values_only=True))
    assert rows[0][:3] == ("Entry no.", "Time (UTC)", "Person")
    german = list(load_workbook(io.BytesIO(client.get("/api/trail/export.xlsx").content)).active.iter_rows(values_only=True))
    assert {r[14]: r[12:14] for r in rows[1:]}.items() <= {r[14]: r[12:14] for r in german[1:]}.items()
