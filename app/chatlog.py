"""Protokoll der Fragen an den Chat: wer wann welche Art von Frage gestellt hat, mit Modell und Stand der Einstellungen.

Der Wortlaut kommt nur hinein, wenn ein Admin das einschaltet, denn Fragen können Namen von Personen enthalten. Einträge verfallen nach einer einstellbaren Frist.
"""
from datetime import datetime, timedelta, timezone

import settings
import store

TABLE = """
    CREATE TABLE IF NOT EXISTS chat_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user TEXT NOT NULL, step TEXT NOT NULL, art TEXT NOT NULL, question TEXT NOT NULL, way TEXT NOT NULL,
        seconds REAL NOT NULL, hits INTEGER NOT NULL, settings INTEGER NOT NULL, prompts TEXT NOT NULL);
"""
QUESTION, TEXT = "Frage", "Text"
SHOWN = 300


def expire(db) -> None:
    db.execute("DELETE FROM chat_log WHERE at < ?", ((datetime.now(timezone.utc) - timedelta(days=settings.get("chat_log_days"))).isoformat(timespec="seconds"),))


def add(user: str, step: str, art: str, question: str, how: dict, hits: int) -> None:
    mode = settings.get("chat_log")
    with store.writing(quiet=True) as db:
        expire(db)
        if mode != "aus":
            db.execute("INSERT INTO chat_log (at, user, step, art, question, way, seconds, hits, settings, prompts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (store.now(), user, step, art, question if mode == "mit" else "", how["way"][0], how["seconds"], hits, how["settings"], how["prompts"][0]))


def view() -> dict:
    with store.writing(quiet=True) as db:
        expire(db)
        rows = [dict(r) for r in db.execute("SELECT * FROM chat_log ORDER BY id DESC LIMIT ?", (SHOWN,))]
        return {"rows": rows, "total": db.execute("SELECT COUNT(*) FROM chat_log").fetchone()[0]}
