"""Prompts für Prüfungen mit KI, in der Verwaltung änderbar. Jedes Speichern ergibt eine neue Version.

Eine Prüfung hat einen gemeinsamen Teil und je Frage einen eigenen. Zusammen mit einem festen Antwortformat ergeben sie den Prompt für einen Aufruf.
Eine weitere Prüfung (zum Beispiel Bereichsausschluss) kommt als Eintrag in CHECKS dazu.
"""
import hashlib

import assist
import chatprompts
import settings
import criteria
import lang
import slide

MAX_PROMPT = 20_000
CHECKS = [{"id": "art3", "title": "KI-System nach Art. 3 Nr. 1 KI-Verordnung", "common": criteria.COMMON_PROMPT, "format": criteria.format_rule,
           "parts": [{"key": c["id"], "title": c["title"], "text": criteria.PROMPTS[c["id"]]} for c in criteria.CRITERIA]},
          {"id": "assist", "title": "KI-Hilfe im Factsheet", "common": assist.COMMON_PROMPT, "format": lambda keys: assist.fixed(keys[0]),
           "parts": [{"key": key, "title": title, "text": assist.PROMPTS[key]} for key, title in
                     [("domain", "Zweck: Anwendungsbereich"), ("goal", "Zweck: Ziel"), ("capability", "Zweck: Fähigkeit"), ("misuse", "Vorhersehbare Fehlanwendung"), ("risk", "Risikostufe")]]},
          {"id": "slide", "title": "Folie im Marketing Material", "common": slide.COMMON_PROMPT, "format": lambda keys: slide.answer_format(),
           "parts": [{"key": p["key"], "title": p["title"], "text": slide.PROMPTS[p["key"]]} for p in slide.PARTS]},
          {"id": "leaflet", "title": "Zweiseiter im Marketing Material", "common": slide.LEAFLET_PROMPT, "format": lambda keys: slide.answer_format(slide.BY_KEY[keys[0]]),
           "parts": [{"key": p["key"], "title": p["title"], "text": slide.PROMPTS[p["key"]]} for p in slide.LEAFLET if p["basis"]]},
          {"id": "chat", "title": "Chat zum Inventar", "common": chatprompts.COMMON, "format": lambda keys: chatprompts.fixed(keys[0]),
           "parts": [{"key": key, "title": title, "text": text} for key, title, text in chatprompts.PARTS]}]
DEFAULTS = {key: text for check in CHECKS for key, text in [(check["id"], check["common"]), *((p["key"], p["text"]) for p in check["parts"])]}
OLD_DEFAULT = "93c3c94fc5ec57793a034f568a69f6403bd12f2ec02bb200d21513685c89190f"          # bis 0.13 gab es einen Prompt für alle Merkmale, das ist die Prüfsumme des mitgelieferten
TABLE = """
    CREATE TABLE IF NOT EXISTS prompts (version INTEGER PRIMARY KEY, text TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS prompt_texts (
        key TEXT NOT NULL, version INTEGER NOT NULL, text TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (key, version));
"""


def adopt(db, at: str) -> None:
    """Früheren gemeinsamen Prompt mit allen Versionen in den gemeinsamen Teil übernehmen, einmalig. Eigene Änderungen gelten dort weiter."""
    if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('prompt-je-merkmal')").rowcount == 0:
        return
    old = db.execute("SELECT * FROM prompts ORDER BY version").fetchall()
    for r in old:
        db.execute("INSERT INTO prompt_texts VALUES ('art3', ?, ?, ?, ?)", tuple(r))
    if old and hashlib.sha256(old[-1]["text"].encode()).hexdigest() == OLD_DEFAULT:
        db.execute("INSERT INTO prompt_texts VALUES ('art3', ?, ?, 'Update', ?)", (old[-1]["version"] + 1, criteria.COMMON_PROMPT, at))


def current(db, key: str) -> dict:
    """Version 0 ist der mitgelieferte Standard."""
    row = db.execute("SELECT version, text, user, at FROM prompt_texts WHERE key = ? ORDER BY version DESC LIMIT 1", (key,)).fetchone()
    return dict(row) if row else {"version": 0, "text": DEFAULTS[key], "user": "", "at": ""}


def save(db, key: str, version: int, text: str, user: str, at: str) -> None:
    text = text.strip()
    if not text:
        raise ValueError("Der Prompt darf nicht leer sein.")
    if len(text) > MAX_PROMPT:
        raise ValueError(f"Der Prompt ist zu lang (höchstens {MAX_PROMPT} Zeichen).")
    if text != current(db, key)["text"]:
        db.execute("INSERT INTO prompt_texts VALUES (?, ?, ?, ?, ?)", (key, version, text, user, at))


def assemble(common: str, own: str, fixed: str) -> str:
    return f"{common}\n\n{own}\n\n{fixed}" + lang.tr("", "\n\nSchreibe alle freien Texte auf Englisch. Schlüssel und vorgegebene Werte bleiben genau so, wie sie oben stehen.")


def view(db) -> dict:
    def part(key, title):
        return {"key": key, "title": title, **current(db, key), "default": DEFAULTS[key],
                "versions": [dict(r) for r in db.execute("SELECT version, text, user, at FROM prompt_texts WHERE key = ? ORDER BY version DESC", (key,))]}
    return {"model": settings.get("llm_model"), "address": settings.get("llm_url"),
            "checks": [{"title": c["title"], "common": part(c["id"], "Gemeinsamer Teil"), "parts": [{**part(p["key"], p["title"]), "fixed": c["format"]([p["key"]])} for p in c["parts"]]} for c in CHECKS]}
