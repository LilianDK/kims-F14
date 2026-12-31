"""Datensätze der KI-Systeme: Testdatensätze und die dazu gehörenden Validierungs- und Trainingsdatensätze.

Ein KI-System hat mindestens einen Testdatensatz (fehlt er, zeigt die Liste das an, Speichern geht trotzdem).
Zu jedem Testdatensatz gehören höchstens ein Validierungs- und ein Trainingsdatensatz, verknüpft über test_id.
Hier stehen nur Angaben und der Verweis auf den Ablageort, nicht die Daten selbst.
"""
import json
import re
import uuid

import store

# Datenprofil mit 18 Attributen (Vorlage von Lilian), gilt für jeden Datensatz. Die Kennungen sind unverändert, sie sind auch der
# Inhalt der späteren Schnittstelle zum Datenmanagement. (Kennung, Bezeichnung, Ausfüllhilfe, lang)
PROFILE = [{"key": key, "number": n, "label": label, "hint": hint, "long": long} for n, (key, label, hint, long) in enumerate([
    ("dataset_name", "Name", "", False),
    ("dataset_description.summary", "Zusammenfassung", "Was enthält der Datensatz und wofür ist er da?", True),
    ("dataset_description.languages", "Sprachen", "Zum Beispiel: Deutsch, Englisch", False),
    ("dataset_structure.instances", "Anzahl der Einträge", "", False),
    ("dataset_structure.fields", "Felder", "Aufbau eines Eintrags. Bei unstrukturierten Daten: nicht zutreffend, mit Grund", True),
    ("dataset_structure.splits", "Aufteilung", "Wie sind Trainings-, Validierungs- und Testdaten getrennt?", True),
    ("dataset_collection.conceptional_decision", "Konzept der Auswahl", "Wie und warum wurden genau diese Daten ausgewählt?", True),
    ("dataset_collection.source", "Herkunft", "Woher stammen die Daten und wann wurden sie erhoben?", True),
    ("dataset_collection.annotation", "Annotation und Aufbereitung", "Wer hat was gekennzeichnet, bereinigt oder umbenannt?", True),
    ("dataset_collection.PII", "Personenbezogene Daten", "Sind welche enthalten und wie wurde damit umgegangen? Hier keine Personen nennen", True),
    ("conditions_usage.social_impact", "Gesellschaftliche Auswirkungen", "Zum Beispiel auf Grundrechte", True),
    ("conditions_usage.bias", "Mögliche Verzerrungen", "", True),
    ("conditions_usage.limitations", "Einschränkungen", "", True),
    ("further_information.licensing_information", "Lizenz und Rechte", "Einwilligung, Urheberrecht, Weitergabe", True),
    ("modality", "Art der Daten", "Zum Beispiel: Text, Bild, Ton", False),
    ("data_crawling.flag", "Data Crawling", "Ja oder nein, mit kurzer Erläuterung", False),
    ("synthetic_data.flag", "Synthetische Daten", "Ja oder nein, mit kurzer Erläuterung", False),
    ("synthetic_data.GPAI_usage", "Mit GPAI-Modell erzeugt", "Welches Modell mit allgemeinem Verwendungszweck, wofür?", False),
], start=1)]
# Zusätzliche Angaben von KIMS, nicht Teil des Profils
EXTRA = [{"key": "version", "number": None, "label": "Version oder Prüfsumme", "hint": "", "long": False},
         {"key": "location", "number": None, "label": "Ablageort", "hint": "Adresse oder Pfad, zum Beispiel s3://bucket/pfad. Keine Zugangsdaten eintragen.", "long": False}]
FIELDS = EXTRA + PROFILE
LIMITS = {f["key"]: 10000 if f["long"] else 500 for f in FIELDS} | {"location": 2000}
OLD_KEYS = {"name": "dataset_name", "description": "dataset_description.summary"}   # Namen aus dem ersten Stand der App
ROLES = {"test": "Testdatensatz", "validation": "Validierungsdatensatz", "training": "Trainingsdatensatz"}

TABLE = """
    CREATE TABLE IF NOT EXISTS datasets (
        number INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
        system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('test', 'validation', 'training')),
        test_id TEXT REFERENCES datasets (id) ON DELETE CASCADE,
        revision INTEGER NOT NULL, data TEXT NOT NULL,
        CHECK ((role = 'test') = (test_id IS NULL)), UNIQUE (test_id, role));
    CREATE INDEX IF NOT EXISTS datasets_system ON datasets (system_id);
"""


def _renamed(values: dict) -> dict:
    return {OLD_KEYS.get(key, key): value for key, value in values.items()}


def clean(values: dict) -> dict:
    values = _renamed(values)
    unknown = values.keys() - LIMITS.keys()
    if unknown:
        raise ValueError(f"Unbekannte Felder: {', '.join(sorted(unknown))}")
    result = {key: values.get(key, "").strip() for key in LIMITS}
    if not result["dataset_name"]:
        raise ValueError("Bitte einen Namen für den Datensatz eintragen.")
    for key, limit in LIMITS.items():
        if len(result[key]) > limit:
            raise ValueError(f"Eine Angabe ist zu lang (höchstens {limit} Zeichen).")
    check_location(result["location"])
    return result


def check_location(location: str) -> None:
    """Adressen mit Passwort oder zeitlich begrenzter Freigabe (S3) wären ein Zugang zu den Daten"""
    if re.search(r"://[^/\s]*:[^/\s]*@|X-Amz-Signature=|X-Amz-Credential=|AWSAccessKeyId=", location, re.IGNORECASE):
        raise ValueError("Der Ablageort enthält Zugangsdaten. Bitte nur die Adresse ohne Passwort oder Signatur eintragen.")


def view(row) -> dict:
    values = {**dict.fromkeys(LIMITS, ""), **_renamed(json.loads(row["data"]))}
    return {"id": row["id"], "filled": sum(bool(values[f["key"]]) for f in PROFILE), "number": number(row), "role": row["role"], "test_id": row["test_id"],
            "revision": row["revision"], "values": values}


def number(row) -> str:
    return f"DS-{row['number']:03d}"


def of_system(db, system_id: str) -> list[dict]:
    """Testdatensätze, jeder direkt gefolgt von seinem Validierungs- und Trainingsdatensatz."""
    return _paired([view(r) for r in db.execute("SELECT * FROM datasets WHERE system_id = ? ORDER BY number", (system_id,))])


def by_system(db) -> dict[str, list[dict]]:
    """Wie of_system(), für alle Anwendungen auf einmal"""
    return {i: _paired(found) for i, found in store.grouped(db.execute("SELECT * FROM datasets ORDER BY number"), view).items()}


def _paired(rows: list[dict]) -> list[dict]:
    order = list(ROLES)
    return [r for test in rows if test["role"] == "test"
            for r in sorted((x for x in rows if test["id"] in (x["id"], x["test_id"])), key=lambda x: order.index(x["role"]))]


def test_counts(db) -> dict[str, int]:
    return dict(db.execute("SELECT system_id, COUNT(*) FROM datasets WHERE role = 'test' GROUP BY system_id").fetchall())


def insert(db, system_id: str, role: str, test_id: str | None, values: dict) -> dict:
    dataset_id = uuid.uuid4().hex
    db.execute("INSERT INTO datasets (id, system_id, role, test_id, revision, data) VALUES (?, ?, ?, ?, 1, ?)",
               (dataset_id, system_id, role, test_id, json.dumps(values, ensure_ascii=False)))
    return find(db, system_id, dataset_id)


def find(db, system_id: str, dataset_id: str) -> dict | None:
    row = db.execute("SELECT * FROM datasets WHERE id = ? AND system_id = ?", (dataset_id, system_id)).fetchone()
    return view(row) if row else None
