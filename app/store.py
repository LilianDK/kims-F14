"""Zugang zur SQLite-Datei im Datenordner, Protokoll und Fehler für die Oberfläche.

Änderung und Protokolleintrag landen in derselben Transaktion.
"""
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

import config

lock = Lock()  # Lesen, Ändern und Schreiben gehören zusammen (die App läuft mit genau einem Prozess)


class Invalid(ValueError):
    """Text ist für die Oberfläche, ebenso bei den beiden anderen."""


class NotFound(LookupError):
    pass


class Conflict(Exception):
    pass


@contextmanager
def checked():
    """Fehler beim Prüfen einer Eingabe als Meldung an die Oberfläche geben"""
    try:
        yield
    except ValueError as exc:
        raise Invalid(str(exc)) from None


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(Path(config.DATA_DIR) / "kims.db")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def reading():
    with closing(connect()) as db:
        yield db


@contextmanager
def writing():
    """Eine Transaktion unter der Sperre. Bei einem Fehler bleibt alles, wie es war."""
    with lock, closing(connect()) as db, db:
        yield db


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(db, system_id: str, user: str, action: str, detail: str = "") -> None:
    db.execute("INSERT INTO audit (system_id, at, user, action, detail) VALUES (?, ?, ?, ?, ?)",
               (system_id, now(), user, action, detail))


def log_catalog(db, user: str, detail: str) -> None:
    db.execute("INSERT INTO catalog_log (at, user, detail) VALUES (?, ?, ?)", (now(), user, detail))


def catalog_log(prefix: str = "") -> list[dict]:
    """Protokoll des Risikokatalogs, mit prefix „Feld “ das des Datenmodells"""
    with reading() as db:
        test = "detail LIKE 'Feld „%'" if prefix else "detail NOT LIKE 'Feld „%' AND detail NOT LIKE 'Lücke %' AND detail NOT LIKE 'Einstellung „%'"
        return [dict(r) for r in db.execute(f"SELECT at, user, detail FROM catalog_log WHERE {test} ORDER BY id DESC LIMIT 200")]
