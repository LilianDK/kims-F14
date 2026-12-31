"""Datenkatalog: alle Daten, die KI-Anwendungen nutzen, an einer Stelle und über alle Anwendungen hinweg.

Ein Eintrag beschreibt einen Datenbestand (Betriebs-, Test-, Validierungs- oder Trainingsdaten) und nennt die Anwendungen, die ihn nutzen.
Hier stehen nur Angaben und der Ablageort, nie die Daten selbst. Bis auf den Namen kommen alle Felder aus dem Datenmodell (model.py).
Die Datensätze der einzelnen Anwendungen (datasets.py) zeigt die Ansicht mit, sie werden weiter dort gepflegt.
"""
import json
import uuid

import datasets
import schema

NAME = schema._field("name", None, "Name", "", "Zum Beispiel: Kundenanfragen aus dem Ticketsystem", required=True)
GROUPS = ["Inhalt", "Herkunft", "Schutz", "Qualität"]
SYSTEMS = "systems"         # Recht für die Zuordnung zu Anwendungen
FIELDS, LIMITS = [], {}

TABLES = """
    CREATE TABLE IF NOT EXISTS sources (
        number INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL,
        user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS source_systems (
        source_id TEXT NOT NULL REFERENCES sources (id) ON DELETE CASCADE, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE,
        PRIMARY KEY (source_id, system_id));
    CREATE TABLE IF NOT EXISTS source_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL, at TEXT NOT NULL, user TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS source_systems_system ON source_systems (system_id);
    CREATE INDEX IF NOT EXISTS source_log_source ON source_log (source_id);
"""


def load(own: list[dict]) -> None:
    global FIELDS, LIMITS
    FIELDS = [{**NAME, "group": GROUPS[0]}, *(schema.own_field(f) for f in own if not f["retired"])]
    LIMITS = {f["key"]: schema.limit(f) for f in FIELDS} | {"dk_location": 2000}


load([])


def clean(values: dict, before: dict | None = None) -> dict:
    """before: bisheriger Eintrag. Werte stillgelegter Felder daraus bleiben erhalten."""
    parked = {k: v for k, v in (before or {}).items() if k not in LIMITS}
    values = {k: v for k, v in values.items() if k not in parked}
    if unknown := values.keys() - LIMITS.keys():
        raise ValueError(f"Unbekannte Felder: {', '.join(sorted(unknown))}")
    result = {f["key"]: schema.clean_value(f, values.get(f["key"], ""), LIMITS[f["key"]]) for f in FIELDS}
    datasets.check_location(result.get("dk_location", ""))
    return {**parked, **result}


def all_sources(db) -> list[dict]:
    used: dict[str, list[str]] = {}
    for r in db.execute("SELECT source_id, system_id FROM source_systems JOIN systems ON systems.id = system_id ORDER BY systems.number"):
        used.setdefault(r["source_id"], []).append(r["system_id"])
    history: dict[str, list[dict]] = {}
    for r in db.execute("SELECT source_id, at, user, action, detail FROM source_log ORDER BY id DESC"):
        history.setdefault(r["source_id"], []).append({k: r[k] for k in ("at", "user", "action", "detail")})
    return [{"id": r["id"], "number": f"DK-{r['number']:03d}", "revision": r["revision"], "changed_at": r["at"], "systems": used.get(r["id"], []),
             "values": {k: json.loads(r["data"]).get(k, "") for k in LIMITS}, "history": history.get(r["id"], [])}
            for r in db.execute("SELECT * FROM sources ORDER BY number")]


def insert(db, values: dict, user: str, now: str) -> str:
    source_id = uuid.uuid4().hex
    db.execute("INSERT INTO sources (id, revision, data, user, at) VALUES (?, 1, ?, ?, ?)", (source_id, json.dumps(values, ensure_ascii=False), user, now))
    return source_id


def link(db, source_id: str, systems: list[str]) -> None:
    db.execute("DELETE FROM source_systems WHERE source_id = ?", (source_id,))
    db.executemany("INSERT INTO source_systems VALUES (?, ?)", [(source_id, s) for s in dict.fromkeys(systems)])


def log(db, source_id: str, user: str, now: str, action: str, detail: str = "") -> None:
    db.execute("INSERT INTO source_log (source_id, at, user, action, detail) VALUES (?, ?, ?, ?, ?)", (source_id, now, user, action, detail))
