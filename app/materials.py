"""Marketing Material einer KI-Anwendung: Bilder für das Karussell, Dateien und Links. Die Inhalte liegen in der Datenbank, damit eine Sicherung alles enthält."""
import re
import uuid

import store

KINDS = {"image": "Bild", "file": "Datei", "link": "Link"}
MAX_ITEMS, MAX_IMAGE, MAX_FILE, MAX_TITLE, MAX_ALT = 40, 8 * 1024 * 1024, 25 * 1024 * 1024, 120, 500
ZIP = b"PK\x03\x04"
# Endung: (Art, Medientyp, Anfang der Datei). Die Endung allein genügt nicht
TYPES = {
    "png": ("image", "image/png", b"\x89PNG\r\n\x1a\n"), "jpg": ("image", "image/jpeg", b"\xff\xd8\xff"), "jpeg": ("image", "image/jpeg", b"\xff\xd8\xff"), "webp": ("image", "image/webp", b"RIFF"),
    "pdf": ("file", "application/pdf", b"%PDF-"),
    "odp": ("file", "application/vnd.oasis.opendocument.presentation", ZIP), "odt": ("file", "application/vnd.oasis.opendocument.text", ZIP), "ods": ("file", "application/vnd.oasis.opendocument.spreadsheet", ZIP),
    "pptx": ("file", "application/vnd.openxmlformats-officedocument.presentationml.presentation", ZIP),
    "docx": ("file", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ZIP), "xlsx": ("file", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ZIP),
}
TABLE = """
    CREATE TABLE IF NOT EXISTS materials (
        id TEXT PRIMARY KEY, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE, position INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('image', 'file', 'link')),
        title TEXT NOT NULL, alt TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, url TEXT NOT NULL, content BLOB, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS materials_system ON materials (system_id);
"""


FIELDS = "id, kind, title, alt, name, size, url, user, at"


def of_system(db, system_id: str) -> list[dict]:
    return [dict(r) for r in db.execute(f"SELECT {FIELDS} FROM materials WHERE system_id = ? ORDER BY position", (system_id,))]


def by_system(db) -> dict[str, list[dict]]:
    """Wie of_system(), für alle Anwendungen auf einmal"""
    return store.grouped(db.execute(f"SELECT system_id, {FIELDS} FROM materials ORDER BY position"), lambda r: {k: r[k] for k in FIELDS.split(", ")})


def find(db, system_id: str, material_id: str) -> dict | None:
    row = db.execute("SELECT * FROM materials WHERE id = ? AND system_id = ?", (material_id, system_id)).fetchone()
    return dict(row) if row else None


def clean_text(title: str, alt: str = "") -> tuple[str, str]:
    title, alt = " ".join(title.split()), " ".join(alt.split())
    if not title or len(title) > MAX_TITLE or len(alt) > MAX_ALT:
        raise ValueError(f"Der Titel braucht 1 bis {MAX_TITLE} Zeichen, die Beschreibung höchstens {MAX_ALT}.")
    return title, alt


def check_url(url: str) -> str:
    url = url.strip()
    if len(url) > 2000 or not re.match(r"https?://[^\s/@]+(/|$|\?|#)", url):
        raise ValueError("Der Link muss mit https:// oder http:// beginnen und darf keine Zugangsdaten enthalten.")
    return url


def check_file(name: str, content: bytes) -> tuple[str, str]:
    kind, type_, start = TYPES.get(name.rpartition(".")[2].lower(), ("", "", b""))
    if not kind:
        raise ValueError(f"Diese Art von Datei geht nicht. Möglich sind: {', '.join(TYPES)}.")
    if not content.startswith(start) or (type_ == "image/webp" and content[8:12] != b"WEBP"):
        raise ValueError(f"Der Inhalt von „{name}“ passt nicht zur Endung.")
    if len(content) > (most := MAX_IMAGE if kind == "image" else MAX_FILE):
        raise ValueError(f"„{name}“ ist zu groß (höchstens {most // 1024 // 1024} MB).")
    return kind, type_


def insert(db, system_id: str, kind: str, title: str, user: str, at: str, alt: str = "", name: str = "", type_: str = "", url: str = "", content: bytes | None = None) -> None:
    count = db.execute("SELECT COUNT(*), COALESCE(MAX(position), 0) FROM materials WHERE system_id = ?", (system_id,)).fetchone()
    if count[0] >= MAX_ITEMS:
        raise ValueError(f"Mehr als {MAX_ITEMS} Einträge je Anwendung gehen nicht.")
    db.execute("INSERT INTO materials VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (uuid.uuid4().hex, system_id, count[1] + 1, kind, title, alt, name, type_, len(content or b""), url, content, user, at))
