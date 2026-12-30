"""Prompt für die Prüfung der Merkmale nach Art. 3 Nr. 1, von Admins änderbar. Jedes Speichern ergibt eine neue Version."""
import config
import criteria

MAX_PROMPT = 20_000
TABLE = """
    CREATE TABLE IF NOT EXISTS prompts (version INTEGER PRIMARY KEY, text TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
"""


def current(db) -> dict:
    """Version 0 ist der mitgelieferte Standard."""
    row = db.execute("SELECT * FROM prompts ORDER BY version DESC LIMIT 1").fetchone()
    return dict(row) if row else {"version": 0, "text": criteria.DEFAULT_PROMPT, "user": "", "at": ""}


def save(db, version: int, text: str, user: str, at: str) -> None:
    text = text.strip()
    if not text:
        raise ValueError("Der Prompt darf nicht leer sein.")
    if len(text) > MAX_PROMPT:
        raise ValueError(f"Der Prompt ist zu lang (höchstens {MAX_PROMPT} Zeichen).")
    if text != current(db)["text"]:
        db.execute("INSERT INTO prompts VALUES (?, ?, ?, ?)", (version, text, user, at))


def view(db) -> dict:
    return {**current(db), "default": criteria.DEFAULT_PROMPT, "fixed": criteria.format_rule(criteria.IDS),
            "model": config.LLM_MODEL, "address": config.LLM_BASE_URL,
            "versions": [dict(r) for r in db.execute("SELECT * FROM prompts ORDER BY version DESC")]}
