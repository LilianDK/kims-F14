"""Frei geschriebene Texte auf Deutsch und Englisch, in beide Richtungen. Die Regeln und die Anweisung an das Modell stehen in bilingual.py, in allen Anwendungen gleich.

Gespeichert bleibt in jedem Feld genau das, was ein Mensch zuletzt geschrieben hat, in seiner Sprache. Seine Übersetzung steht in der Tabelle translations, gefunden wird
sie über den Text selbst. Wer einen Text ändert, macht damit seine Sprache zur Quelle, und die andere Fassung entsteht neu. Eine Übersetzung löst nie eine weitere aus.
Weil sie das Feld nicht anfasst, bleiben Prüfvermerk, Stand und Verlauf unberührt, und ein wiederhergestellter Text bringt seine frühere Übersetzung gleich mit.

Übersetzt wird an drei Stellen: collect() merkt sich beim Speichern jeden neuen Text, der Worker lässt ihn im Hintergrund vom eigenen Sprachmodell übersetzen, und Reply
gibt jede Antwort in der Sprache der Anfrage aus. Incoming ersetzt umgekehrt eine unverändert zurückgeschickte Übersetzung wieder durch ihr Original.
Jede Übersetzung steht mit Quelle, Ergebnis, Richtung, Modell und Fassung der Anweisung im Änderungsprotokoll, weil dort jede Tabelle erfasst wird.
"""
import asyncio
import hashlib
import json
from pathlib import Path

from fastapi.responses import JSONResponse

import bilingual
import datasets
import lang
import llm
import schema
import settings
import sources
import store
import trail

TABLE = """
    CREATE TABLE IF NOT EXISTS translations (
        id TEXT PRIMARY KEY, system_id TEXT REFERENCES systems (id) ON DELETE CASCADE, place TEXT NOT NULL, source TEXT NOT NULL CHECK (source IN ('de', 'en')), de TEXT NOT NULL, en TEXT NOT NULL,
        state TEXT NOT NULL, hash TEXT NOT NULL, model TEXT NOT NULL, prompt_version TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS translations_system ON translations (system_id);
    CREATE INDEX IF NOT EXISTS translations_hash ON translations (hash);
"""
STATES = {bilingual.PENDING: "Übersetzung ausstehend", bilingual.TRANSLATED: "übersetzt"}
SEED = json.loads((Path(__file__).parent / "seed" / "texts.en.json").read_text(encoding="utf-8"))        # englische Fassung der mitgelieferten Texte
NAMES = {"name", "version", "docsi", "dataset_name", "location"}                                       # Namen, Adressen und Nummern werden nicht übersetzt
MOST = 300              # so viele Angaben zur Herkunft gehen höchstens mit einer Antwort mit

# Sprache: übersetzte Fassung und die Originale dazu, und Texte, deren Übersetzung noch fehlt
SHOWN: dict[str, dict[str, str]] = {"de": {}, "en": {}}
BACK: dict[str, dict[str, list[str]]] = {"de": {}, "en": {}}
WAITING: dict[str, set[str]] = {"de": set(), "en": set()}


# ---------- Wo Menschen frei schreiben ----------
def _entries(data: dict, key: str, label: str):
    return [(f"{label} › {name}", e.get(key, "")) for name, e in data.items() if isinstance(e, dict)]


def _of_row(table: str, row) -> list[tuple[str, str]]:
    """Stelle und Text je frei geschriebener Angabe einer Zeile"""
    data = json.loads(row["data"]) if "data" in row.keys() else {}
    if table == "systems":
        found = [(f"Factsheet › {f['label']}", data.get(f["key"], "")) for f in schema.ALL_FIELDS if f["type"] in ("long", "text") and f["key"] not in NAMES]
        return found + [(f"Factsheet › {f['label']}", t["result"]) for f in schema.ALL_FIELDS if f["type"] == "tests" for t in schema.tests(data.get(f["key"], "")).values()]
    if table == "chapters":
        return [(f"Kapitel der Dokumentation › {row['chapter']}", row["text"])]
    if table in ("datasets", "sources"):
        title, fields = ("Datensatz", datasets.FIELDS) if table == "datasets" else ("Eintrag im Datenkatalog", [f for f in sources.FIELDS if f["type"] in ("long", "text")])
        return [(f"{title} › {f['label']}", data.get(f["key"], "")) for f in fields if f["key"] not in NAMES and f["key"] != "dk_attributes"]
    if table == "measures":
        return [("Maßnahme › Titel", data["title"]), ("Maßnahme › Beschreibung", data["description"])]
    if table in ("risk_checks", "assessments"):
        return _entries(data, "note", "Risikoprüfung" if table == "risk_checks" else "Bewertung nach VDE SPEC 90012")
    if table == "slides":
        return _entries(data, "text", "Folie")
    if table == "model_fields":
        return [("Feld im Datenmodell › Erklärung", data.get("hint", ""))]
    title, columns = PLAIN[table]
    return [(f"{title} › {label}", row[column]) for column, label in columns]


PLAIN = {"requirement_checks": ("Stand einer Vorgabe", [("note", "Nachweis")]), "additional_risks": ("Additional Risk", [("title", "Titel"), ("text", "Beschreibung")]),
         "materials": ("Marketing Material", [("title", "Titel"), ("alt", "Beschreibung")]), "vuln_cleared": ("Lücke: nicht betroffen", [("reason", "Begründung")]), "sboms": ("SBOM", [("note", "Hinweis")])}
TABLES = {"systems", "chapters", "datasets", "sources", "measures", "risk_checks", "assessments", "slides", "model_fields", *PLAIN}


# ---------- Beim Speichern ----------
def _id(system_id: str | None, text: str) -> str:
    return hashlib.sha256(f"{system_id or ''}\0{text}".encode()).hexdigest()[:32]


def _keep(db, table: str, row, language: str, user: str) -> None:
    system_id = trail.system_of(table, dict(row)) or None
    if system_id and table != "systems" and not db.execute("SELECT 1 FROM systems WHERE id = ?", (system_id,)).fetchone():
        system_id = None            # gilt für die ganze Organisation
    for place, text in _of_row(table, row):
        if " " not in text.strip() or not bilingual.needs_translation(text) or db.execute("SELECT 1 FROM translations WHERE id = ?", (_id(system_id, text),)).fetchone():
            continue
        entry = bilingual.changed(None, "", text, language, user)
        done = db.execute("SELECT source, de, en, state, model, prompt_version FROM translations WHERE hash = ? AND state = ? LIMIT 1", (entry["hash"], bilingual.TRANSLATED)).fetchone()
        if done and done[done["source"]] == text:              # derselbe Text steht schon woanders
            entry |= dict(done)
        elif language == "de" and text in SEED:
            entry |= {"en": SEED[text], "state": bilingual.TRANSLATED, "model": "Claude", "prompt_version": "mitgeliefert"}
        db.execute("INSERT INTO translations (id, system_id, place, source, de, en, state, hash, model, prompt_version, user, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (_id(system_id, text), system_id, place, *(entry[k] for k in ("source", "de", "en", "state", "hash", "model", "prompt_version", "user", "at"))))


def collect(db) -> list[str]:
    """Neue Texte der berührten Zeilen aufnehmen, in derselben Transaktion wie die Änderung. Was KIMS selbst mitbringt, ist deutsch."""
    who = trail.actor()
    language = "de" if who.source in (trail.UPDATE, trail.BASELINE, trail.AUTO) else lang.current()
    known = trail.tables(db)
    for r in db.execute("SELECT object, key FROM touched ORDER BY rowid").fetchall():
        if r["object"] in TABLES:
            if row := db.execute(f'SELECT * FROM "{r["object"]}" WHERE {" AND ".join(f"{k} = ?" for k in known[r["object"]])}', json.loads(r["key"])).fetchone():
                _keep(db, r["object"], row, language, who.user)
    # Kennungen der Übersetzungen, die sich in dieser Transaktion geändert haben
    return [json.loads(r["key"])[0] for r in db.execute("SELECT key FROM touched WHERE object = 'translations'")]


# ---------- Im Speicher, für schnelle Antworten ----------
def _remember(row) -> None:
    source, target = row["source"], bilingual.OTHER[row["source"]]
    text, other = row[source], row[target]
    if row["state"] == bilingual.TRANSLATED:
        WAITING[target].discard(text)
        SHOWN[target][text] = other
        if other != text and text not in (originals := BACK[target].setdefault(other, [])):
            originals.append(text)
    elif text not in SHOWN[target]:
        WAITING[target].add(text)


def load(db, ids: list[str] | None = None) -> None:
    """Ohne ids alles neu lesen, sonst nur diese Übersetzungen nachtragen"""
    rows = [db.execute("SELECT * FROM translations WHERE id = ?", (i,)).fetchone() for i in ids or []]
    if ids is None or None in rows:                 # eine ist weg, dann stimmt vielleicht auch der Weg zurück nicht mehr
        for found in (*SHOWN.values(), *BACK.values(), *WAITING.values()):
            found.clear()
        rows = db.execute("SELECT * FROM translations")
    for row in rows:
        _remember(row)


def saved(db, ids: list[str]) -> None:
    if ids:
        load(db, ids)
        worker.wake()


store.extras.append((collect, saved))


def adopt() -> None:
    """Texte aufnehmen, die noch keine Übersetzung haben, einmal je Version: den Bestand aus der Zeit davor und was ein Update neu mitbringt"""
    with store.writing() as db:
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"texts:{(Path(__file__).parent / 'VERSION').read_text().strip()}",)).rowcount:
            for row in db.execute("SELECT id, de FROM translations WHERE state = ? AND source = 'de'", (bilingual.PENDING,)).fetchall():
                if row["de"] in SEED:
                    db.execute("UPDATE translations SET en = ?, state = ?, model = 'Claude', prompt_version = 'mitgeliefert' WHERE id = ?", (SEED[row["de"]], bilingual.TRANSLATED, row["id"]))
            for table in sorted(TABLES):
                for row in db.execute(f'SELECT * FROM "{table}"').fetchall():
                    _keep(db, table, row, "de", row["user"] if "user" in row.keys() else row["updated_by"] if "updated_by" in row.keys() else "")
    with store.reading() as db:
        load(db)


# ---------- Ausgeben und annehmen ----------
def _walk(value, change, key: str = ""):
    if isinstance(value, str):
        if key == "tests" and value.startswith("{"):        # Ergebnisse der Tests stehen als JSON in einem Feld
            try:
                return json.dumps(_walk(json.loads(value), change), ensure_ascii=False)
            except ValueError:
                return value
        return change(value, key)
    if isinstance(value, dict):
        return {k: _walk(v, change, k) for k, v in value.items()}
    return [_walk(v, change, key) for v in value] if isinstance(value, (list, tuple)) else value


def show(value, language: str = ""):
    """Alle frei geschriebenen Texte darin in der Sprache der Anfrage oder in der gewünschten"""
    known = SHOWN[language or lang.current()]
    return _walk(value, lambda text, _: known.get(text, text)) if known else value


def supplied(value):
    """Mitgelieferte Beschreibungen im Datenkatalog. Sie stehen nicht in der Datenbank, niemand kann sie ändern, deshalb gibt es für sie keinen Weg zurück."""
    def change(text, key):
        kind, _, rest = text.partition(". ") if key == "text" else ("", "", "")         # "Tabelle. Beschreibung"
        return f"{lang.word(kind)}. {SEED[rest]}" if rest in SEED else SEED.get(text, text) if key in ("text", "meaning") else text
    return _walk(value, change) if lang.current() == "en" else value


def _about(texts: dict[str, str], language: str, system_id: str) -> dict:
    """Herkunft der gezeigten Texte, die ein Mensch in der anderen Sprache geschrieben hat. texts: Original und gezeigte Fassung"""
    result = {}
    with store.reading() as db:
        for text, shown in list(texts.items())[:MOST]:
            row = db.execute("SELECT * FROM translations WHERE hash = ? AND (system_id IS NULL OR system_id = ?) ORDER BY system_id IS NULL LIMIT 1", (bilingual.fingerprint(text), system_id)).fetchone()
            if row and row["source"] != language:
                result[shown] = {**{k: row[k] for k in ("source", "state", "model", "prompt_version", "user", "at")}, "original": text}
    return result


class Reply(JSONResponse):
    """Antwort in der Sprache der Anfrage. Einzelne Einträge bringen unter texts mit, welche ihrer Texte übersetzt sind oder noch auf ihre Übersetzung warten."""
    def render(self, content) -> bytes:
        language = lang.current()
        known, waiting = SHOWN[language], WAITING[language]
        if known or waiting:
            found: dict[str, str] = {}

            def change(text, _):
                if text in known or text in waiting:
                    found[text] = known.get(text, text)
                    return found[text]
                return text
            single = isinstance(content, dict) and ("values" in content or "sources" in content)
            content = _walk(content, change)
            if single and found:
                content["texts"] = _about(found, language, str(content.get("id", "")))
        return super().render(content)


def original(text: str, key: str, system_id: str = "") -> str:
    """Zu einer unverändert zurückgeschickten Übersetzung ihr Original. Haben zwei Texte dieselbe Übersetzung, zählt der, der schon in diesem Feld steht."""
    found = BACK[lang.current()].get(text, [])
    if len(found) > 1 and system_id:
        with store.reading() as db:
            row = db.execute("SELECT data FROM systems WHERE id = ?", (system_id,)).fetchone()
            stored = json.loads(row["data"]).get(key) if row else None
            if stored in found:
                return stored
    return found[0] if found else text


class Incoming:
    """Zwischen Anfrage und Schnittstelle: Was jemand nur gelesen und mitgeschickt hat, bleibt beim Speichern unverändert."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers") or [])
        if scope["type"] != "http" or scope["method"] not in ("PUT", "POST") or "/sboms/" in scope["path"] or "/materials/" in scope["path"].removesuffix("/about") and not scope["path"].endswith("/about") or not headers.get(b"content-type", b"").startswith(b"application/json") or not BACK[lang.current()]:
            return await self.app(scope, receive, send)
        body, more = bytearray(), True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body += message.get("body", b"")
            more = message.get("more_body", False)
        parts = scope["path"].split("/")
        system_id = parts[3] if parts[1:3] == ["api", "systems"] and len(parts) > 3 else ""
        try:
            content = json.dumps(_walk(json.loads(body), lambda text, key: original(text, key, system_id)), ensure_ascii=False).encode()
        except (ValueError, RecursionError):
            content = bytes(body)           # die Schnittstelle meldet den Fehler
        waiting = [{"type": "http.request", "body": content, "more_body": False}]

        async def replay():
            return waiting.pop() if waiting else await receive()
        length = [(k, v) for k, v in scope["headers"] if k != b"content-length"] + [(b"content-length", str(len(content)).encode())]
        return await self.app({**scope, "headers": length}, replay, send)


# ---------- Übersetzen im Hintergrund ----------
class _Store:
    def pending(self):
        with store.reading() as db:
            rows = db.execute("SELECT * FROM translations WHERE state = ? ORDER BY at", (bilingual.PENDING,)).fetchall()
        return [(r["id"], dict(r)) for r in rows]

    def finish(self, place: str, entry: dict) -> bool:
        with trail.acting(trail.Actor("KIMS", trail.TRANSLATION)), store.writing() as db:
            return db.execute("UPDATE translations SET de = ?, en = ?, state = ?, model = ?, prompt_version = ?, at = ? WHERE id = ? AND hash = ?",
                              (*(entry[k] for k in ("de", "en", "state", "model", "prompt_version", "at")), place, entry["hash"])).rowcount == 1


def _ask(prompt: str) -> str | None:
    if not settings.get("llm_url"):
        return None
    try:
        return asyncio.run(llm.complete("You are a professional translator.", prompt, plain=True))
    except llm.LLMError as exc:
        bilingual.log.warning("translation: %s", exc)
        return None


class _Worker(bilingual.Worker):
    def run_once(self) -> int:
        return super().run_once() if settings.get("llm_url") else 0         # ohne Sprachmodell gibt es nichts zu holen, und bei vielen Anwendungen warten Hunderttausende


worker = _Worker(_Store(), _ask, lambda: settings.get("llm_model"))


def state() -> dict:
    """Für die Verwaltung: wie viele Texte übersetzt sind und wie viele warten"""
    with store.reading() as db:
        count = dict(db.execute("SELECT state, COUNT(*) FROM translations GROUP BY state").fetchall())
        last = db.execute("SELECT MAX(at) FROM translations WHERE state = ? AND prompt_version != 'mitgeliefert'", (bilingual.TRANSLATED,)).fetchone()[0]
    return {"translated": count.get(bilingual.TRANSLATED, 0), "pending": count.get(bilingual.PENDING, 0), "refused": len(worker.refused), "last": last or "", "ready": bool(settings.get("llm_url"))}
