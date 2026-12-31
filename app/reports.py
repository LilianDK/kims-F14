"""Berichte zu Evaluation und Performance als Datei. So gibt es Nachweise, bis die Anwendung docsi eval sie selbst liefert.

Die Dateien liegen wie das Marketing Material in der Datenbank, damit eine Sicherung alles enthält. Lesen und ändern darf sie, wer das Kapitel lesen und ändern darf.
"""
import uuid

import materials
import store

CHAPTERS = ("E", "Z")
TYPES = {k: v for k, v in materials.TYPES.items() if k in ("pdf", "docx", "odt", "xlsx", "ods")}
MAX_ITEMS = 50
TABLE = """
    CREATE TABLE IF NOT EXISTS reports (
        id TEXT PRIMARY KEY, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE, chapter TEXT NOT NULL, name TEXT NOT NULL,
        type TEXT NOT NULL, size INTEGER NOT NULL, content BLOB NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS reports_system ON reports (system_id);
"""
FIELDS = "id, chapter, name, size, user, at"


def of_system(db, system_id: str) -> list[dict]:
    """Neueste zuerst"""
    return [dict(r) for r in db.execute(f"SELECT {FIELDS} FROM reports WHERE system_id = ? ORDER BY at DESC, name", (system_id,))]


def by_system(db) -> dict[str, list[dict]]:
    """Wie of_system(), für alle Anwendungen auf einmal"""
    return store.grouped(db.execute(f"SELECT system_id, {FIELDS} FROM reports ORDER BY at DESC, name"), lambda r: {k: r[k] for k in FIELDS.split(", ")})


def chapters(db) -> dict[str, set[str]]:
    """Kapitel mit mindestens einem Bericht, je Anwendung"""
    found: dict[str, set[str]] = {}
    for r in db.execute("SELECT DISTINCT system_id, chapter FROM reports"):
        found.setdefault(r["system_id"], set()).add(r["chapter"])
    return found


def find(db, system_id: str, report_id: str) -> dict:
    row = db.execute("SELECT * FROM reports WHERE id = ? AND system_id = ?", (report_id, system_id)).fetchone()
    if not row:
        raise store.NotFound("Diesen Bericht gibt es nicht mehr.")
    return dict(row)


def insert(db, system_id: str, chapter: str, name: str, content: bytes, user: str, at: str) -> str:
    """Zurück kommt der Name, unter dem der Bericht steht"""
    if chapter not in CHAPTERS:
        raise ValueError("Berichte gehören zu Evaluation oder Performance.")
    name = " ".join(name.split())[:200]
    if name.rpartition(".")[2].lower() not in TYPES:
        raise ValueError(f"Diese Art von Datei geht nicht. Möglich sind: {', '.join(TYPES)}.")
    _, type_ = materials.check_file(name, content)
    if db.execute("SELECT COUNT(*) FROM reports WHERE system_id = ?", (system_id,)).fetchone()[0] >= MAX_ITEMS:
        raise ValueError(f"Mehr als {MAX_ITEMS} Berichte je Anwendung gehen nicht.")
    db.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (uuid.uuid4().hex, system_id, chapter, name, type_, len(content), content, user, at))
    return name
