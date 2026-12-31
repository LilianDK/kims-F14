"""Zugang zur SQLite-Datei im Datenordner, Protokoll und Fehler für die Oberfläche.

Änderung und Protokolleintrag landen in derselben Transaktion, auch der im Änderungsprotokoll (trail.py).
"""
import logging
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

import config
import trail

extras: list[tuple] = []        # (vor dem Protokoll, nach dem Speichern) für Tabellen, die sich aus anderen ergeben, siehe texts.py
lock = Lock()  # Lesen, Ändern und Schreiben gehören zusammen (die App läuft mit genau einem Prozess)


class Invalid(ValueError):
    """Text ist für die Oberfläche, ebenso bei den beiden anderen."""


class NotFound(LookupError):
    pass


class Conflict(Exception):
    pass


class Unlogged(Exception):
    """Log-Datenbank nicht beschreibbar, die Änderung ist deshalb nicht gespeichert."""
    def __init__(self):
        super().__init__("Nicht gespeichert, weil sich das Änderungsprotokoll nicht schreiben lässt. Bitte dem Betrieb melden.")


@contextmanager
def checked():
    """Fehler beim Prüfen einer Eingabe als Meldung an die Oberfläche geben"""
    try:
        yield
    except ValueError as exc:
        raise Invalid(str(exc)) from None


_saved = 0                      # wie oft diese App gespeichert hat
_quiet: tuple = (None, None)    # Stand der Datei nach einem Speichern ohne Folgen und der Stand, der dafür weiter gilt


def stamp() -> tuple:
    """Kennung für den Stand der Datenbank. Gleich heißt: Seitdem hat niemand gespeichert, auch keine andere Datei wurde eingespielt.
    Wer etwas im Speicher behält, fragt sie vor dem Lesen ab. Behalten wird immer der ungekürzte Bestand, die Rechte der Person kommen danach."""
    now_, (after, valid) = (*_file(), _saved), _quiet
    return valid if now_ == after else now_


def _file() -> tuple:
    path = Path(config.DATA_DIR) / "kims.db"
    if not path.exists():
        return str(path), 0, 0, 0
    about = path.stat()
    return str(path), about.st_ino, about.st_mtime_ns, about.st_size


class Kept:
    """Ergebnis eines teuren Lesens, bis jemand speichert. Zurück kommt immer dasselbe Objekt, also nur lesen, nie ändern."""
    def __init__(self, make, most: int = 1):
        self.make, self.most, self.found, self.lock = make, most, {}, Lock()

    def __call__(self, key=None, *args):
        with self.lock:             # fragen mehrere gleichzeitig, rechnet nur der Erste
            now_ = stamp()
            self.found = {k: v for k, v in self.found.items() if v[0] == now_}
            if key not in self.found:
                while len(self.found) >= self.most:
                    del self.found[next(iter(self.found))]
                self.found[key] = (now_, self.make(*args))
            return self.found[key][1]


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(Path(config.DATA_DIR) / "kims.db", timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def reading():
    with closing(connect()) as db:
        yield db


@contextmanager
def _needs_log():
    try:
        yield
    except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
        logging.getLogger("uvicorn.error").error("Änderungsprotokoll nicht beschreibbar: %s", exc)
        raise Unlogged() from exc


@contextmanager
def writing(after=None, quiet: bool = False):
    """Eine Transaktion unter der Sperre. Bei einem Fehler bleibt alles, wie es war. after(db) läuft nach dem Speichern, noch unter der Sperre.
    quiet: ändert nur Mitschriften wie das Protokoll des Chats, die in keinem Kept stehen. Was im Speicher liegt, gilt dann weiter."""
    global _saved, _quiet
    with lock, closing(connect()) as db:
        valid = stamp()
        with _needs_log():
            watched = trail.watch(db)
        with db:
            yield db
            if watched:
                results = [(saved, collect(db)) for collect, saved in extras]
                with _needs_log():
                    trail.seal(db)
        try:
            for saved, result in results if watched else ():
                saved(db, result)
            if after:
                after(db)
        finally:
            if quiet:
                _quiet = ((*_file(), _saved), valid)
            else:
                _saved += 1             # erst jetzt stimmt auch, was die App daneben im Speicher hält, zum Beispiel Übersetzungen


@contextmanager
def logged():
    """Lesen mit angehängter Log-Datenbank"""
    with closing(connect()) as db:
        trail.attach(db)
        yield db


def grouped(rows, make) -> dict[str, list]:
    """Zeilen je KI-Anwendung, in der Reihenfolge der Abfrage. make: baut aus der Zeile den Eintrag"""
    result: dict[str, list] = {}
    for r in rows:
        result.setdefault(r["system_id"], []).append(make(r))
    return result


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
