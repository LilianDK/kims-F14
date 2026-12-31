"""Maßnahmen gegen Risiken als eigene Einträge: was getan wird, wer verantwortlich ist und bis wann.

Eine Maßnahme gehört zu einer KI-Anwendung und kann mehrere ihrer Risiken mindern und dazu Vorgaben erfüllen. Wie wahrscheinlich und
schwer ein Risiko danach noch ist, steht weiter bei der Risikoprüfung, denn dort zählen alle Maßnahmen zusammen.
"""
import json
import re
import uuid
from datetime import date

import store

STATES = {"offen": "offen", "arbeit": "in Arbeit", "umgesetzt": "umgesetzt", "verworfen": "verworfen"}
DROPPED = "verworfen"
DONE = ("umgesetzt", DROPPED)
TEXTS = {"title": ("Maßnahme", 200), "description": ("Beschreibung", 2000), "responsible": ("Verantwortlich", 200)}
SAVED = ("Maßnahme angelegt", "Maßnahme geändert", "Maßnahme gelöscht")
LABELS = {**{k: label for k, (label, _) in TEXTS.items()}, "due": "Fällig am", "state": "Stand", "risks": "Risiken", "requirements": "Vorgaben"}

TABLES = """
    CREATE TABLE IF NOT EXISTS measures (
        number INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE,
        revision INTEGER NOT NULL, data TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS measures_system ON measures (system_id);
"""


def clean(sent: dict, before: dict, risks: set[str], requirements: set[str]) -> dict:
    """risks und requirements: bekannte Kennungen. Was schon verknüpft war, darf bleiben, auch wenn es das nicht mehr gibt."""
    values = {"title": "", "description": "", "responsible": "", "due": "", "state": "offen", "risks": [], "requirements": [], **before, **sent}
    result = {k: values[k].strip() for k in TEXTS}
    if not result["title"]:
        raise ValueError("Bitte eintragen, was getan werden soll.")
    for key, (label, limit) in TEXTS.items():
        if len(result[key]) > limit:
            raise ValueError(f"„{label}“ ist zu lang (höchstens {limit} Zeichen).")
    due = values["due"].strip()
    try:
        if due and (not re.fullmatch(r"\d{4}-\d\d-\d\d", due) or not date.fromisoformat(due)):
            raise ValueError
    except ValueError:
        raise ValueError("Das Fälligkeitsdatum ist ungültig.") from None
    if values["state"] not in STATES:
        raise ValueError("Unbekannter Stand der Maßnahme.")
    links = {k: list(dict.fromkeys(values[k])) for k in ("risks", "requirements")}
    for key, known in (("risks", risks), ("requirements", requirements)):
        if unknown := set(links[key]) - known - set(before.get(key, [])):
            raise ValueError(f"Unbekannt: {', '.join(sorted(unknown))}.")
    if not any(links.values()):
        raise ValueError("Bitte mindestens ein Risiko auswählen, gegen das die Maßnahme wirkt.")
    return {**result, "due": due, "state": values["state"], **links}


def _view(row) -> dict:
    return {"id": row["id"], "number": f"M-{row['number']:03d}", "system": row["system_id"], "revision": row["revision"], **json.loads(row["data"]), "user": row["user"], "at": row["at"]}


def of_system(db, system_id: str) -> list[dict]:
    return [_view(r) for r in db.execute("SELECT * FROM measures WHERE system_id = ? ORDER BY number", (system_id,))]


def by_system(db) -> dict[str, list[dict]]:
    """Wie of_system(), für alle Anwendungen auf einmal"""
    return store.grouped(db.execute("SELECT * FROM measures ORDER BY number"), _view)


def find(db, system_id: str, measure_id: str) -> dict:
    row = db.execute("SELECT * FROM measures WHERE id = ? AND system_id = ?", (measure_id, system_id)).fetchone()
    if not row:
        raise store.NotFound("Diese Maßnahme gibt es nicht.")
    return _view(row)


def insert(db, system_id: str, values: dict, user: str) -> dict:
    measure_id = uuid.uuid4().hex
    db.execute("INSERT INTO measures (id, system_id, revision, data, user, at) VALUES (?, ?, 1, ?, ?, ?)", (measure_id, system_id, json.dumps(values, ensure_ascii=False), user, store.now()))
    return find(db, system_id, measure_id)


def open_for(measures: list[dict], risk_id: str) -> list[dict]:
    """Maßnahmen gegen ein Risiko. Verworfene zählen nicht."""
    return [m for m in measures if risk_id in m["risks"] and m["state"] != DROPPED]


def overdue(measure: dict, today: str = "") -> bool:
    return bool(measure["due"]) and measure["state"] not in DONE and measure["due"] < (today or date.today().isoformat())


def short(measure: dict) -> str:
    """Für Auszüge, wo nur eine Zeile Platz hat"""
    due = f"bis {measure['due'][8:]}.{measure['due'][5:7]}.{measure['due'][:4]}" if measure["due"] else ""
    return f"{measure['number']} {measure['title']} ({', '.join(filter(None, [STATES[measure['state']], measure['responsible'], due]))})"


def adopt(db) -> None:
    """Ältere Datenbank: Die Maßnahme war ein Textfeld der Risikoprüfung. Jeder Text wird genau ein Eintrag, gleiche Texte einer Anwendung einer
    zusammen. Verantwortlich, Termin und Stand waren nie erfasst und bleiben offen."""
    for row in db.execute("SELECT system_id, data, user FROM risk_checks").fetchall():
        checks, texts = json.loads(row["data"]), {}
        for risk_id, check in checks.items():
            if text := check.pop("measure", ""):
                texts.setdefault(text, []).append(risk_id)
        for text, risk_ids in texts.items():
            first = " ".join(text.split())
            title = first if len(first) <= 200 else first[:199].rsplit(" ", 1)[0] + "…"
            made = insert(db, row["system_id"], {"title": title, "description": "" if title == text else text, "responsible": "", "due": "", "state": "offen", "risks": risk_ids, "requirements": []}, row["user"])
            store.log(db, row["system_id"], "KIMS", SAVED[0], f"{made['number']} {title}, bisher Text bei {', '.join(risk_ids)}")
        if texts:
            db.execute("UPDATE risk_checks SET data = ?, revision = revision + 1 WHERE system_id = ?", (json.dumps(checks, ensure_ascii=False), row["system_id"]))
