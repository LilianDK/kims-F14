"""Datenmodell: Felder, die Admins in der Verwaltung pflegen, und die Beschreibung aller Objekte.

Die Felder des Factsheets aus dem OSF-Wiki stehen fest in schema.py, an ihnen hängen Regeln. Alle weiteren Felder stehen in der Tabelle
model_fields. Formular, Übersicht, Filter, Suche, Rechte und Exporte leiten sich aus schema.FIELDS ab, dort laufen beide zusammen.
Ein Feld gibt es also genau dann, wenn es hier definiert ist.
"""
import json
import re
from pathlib import Path

import criteria
import datasets
import lineage
import materials
import measures
import ontology
import risks
import schema
import slide
import sources
import standards
import store
import texts
import trail
import vulns

TABLE = """
    CREATE TABLE IF NOT EXISTS model_fields (
        key TEXT PRIMARY KEY, position INTEGER NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS field_ids (number INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL);
"""
# Eindeutige ID je Feld (F-001). Die mitgelieferten stehen in dieser Datei und sind überall gleich. Eigene Felder zählt die Tabelle field_ids
# ab OWN_FROM weiter. Eine ID bleibt beim Umbenennen bestehen und wird nie ein zweites Mal vergeben, auch nicht nach dem Löschen.
FIXED_IDS = json.loads((Path(__file__).parent / "seed" / "field_ids.json").read_text(encoding="utf-8"))
OWN_FROM = 500
TYPES = {"text": "Text, eine Zeile", "long": "Text, mehrere Zeilen", "choice": "Auswahl, ein Wert", "multi": "Auswahl, mehrere Werte", "tests": "Liste mit Stand, Datum und Ergebnis", "flag": "Ja oder Nein", "date": "Datum", "number": "Zahl"}
MAX_LABEL, MAX_HINT, MAX_OPTION, MAX_OPTIONS = 60, 500, 60, 200


def _values(*labels: str, names: tuple = ()) -> list[dict]:
    return [{"id": f"w{n}", "label": label, "name": names[n - 1] if names else "", "retired": False} for n, label in enumerate(labels, start=1)]


def _start(key: str, label: str, type_: str, group: str, hint: str = "", options: list | None = None, filter_: bool = False, optional: bool = False, object_: str = "system") -> dict:
    return {"object": object_, "key": key, "label": label, "type": type_, "hint": hint, "group": group, "column": True, "filter": filter_, "optional": optional, "retired": False,
            "options": options or []}


# Zwei Phasen der Norm braucht hier niemand. Die Kennungen der übrigen bleiben, damit sie in jeder Datenbank gleich sind.
PHASES, OLD_PHASES, NO_PHASES = "In Anlehnung an ISO/IEC 22989:2022, Kapitel 6", "Phasen nach ISO/IEC 22989:2022, Kapitel 6", {"w6": "Kontinuierliche Validierung", "w7": "Neubewertung"}
# Erste Felder auf diesem Weg. Jedes wird genau einmal angelegt, danach zählt nur die Datenbank.
START = [
    _start("department", "Abteilung", "multi", "Allgemein", "Alle Abteilungen, die mit der Anwendung arbeiten. Kürzel pflegt ein Admin in der Verwaltung unter „Datenmodell“.", filter_=True),
    _start("family", "Anwendungsgruppe", "choice", "Allgemein", "Fasst Anwendungen zusammen, die zusammengehören", options=_values("F14", "ARC"), filter_=True, optional=True),
    _start("lifecycle", "KI-Lebenszyklus", "choice", "Allgemein", PHASES, filter_=True, options=[o for o in _values(
        "Konzeption", "Entwurf und Entwicklung", "Verifizierung und Validierung", "Bereitstellung", "Betrieb und Überwachung", "Kontinuierliche Validierung",
        "Neubewertung", "Außerbetriebnahme", names=("Inception", "Design and development", "Verification and validation", "Deployment",
                                                   "Operation and monitoring", "Continuous validation", "Re-evaluation", "Retirement")) if o["id"] not in NO_PHASES]),
    _start("pii", "PII möglich", "flag", "Konzeption", "Verarbeitet die Anwendung möglicherweise personenbezogene Daten, auch in Eingaben oder Protokollen? "
           "Einzelheiten zu Test- und Trainingsdaten stehen beim jeweiligen Datensatz.", filter_=True),
    _start("security_class", "Informationssicherheitsklasse", "choice", "Konzeption", options=_values("Öffentlich", "Intern", "Vertraulich", "Streng vertraulich"), filter_=True),
    _start("hosting", "Hosting", "choice", "Umsetzung", options=_values("Eigenes Rechenzentrum", "Private Cloud", "Public Cloud", "SaaS beim Hersteller"), filter_=True),
    _start("tests", "Tests", "tests", "Umsetzung", "Teststufen im Entwicklungslebenszyklus, je Stufe Stand, letzte Durchführung und Ergebnis in zwei Sätzen", options=_values(
        "Unit-Test", "Integrationstest", "Systemtest", "User Acceptance Test", "Pilot", names=(
            "Einzelne Bausteine für sich", "Zusammenspiel der Bausteine und mit anderen Systemen", "Die ganze Anwendung gegen ihre Anforderungen",
            "Abnahme durch die späteren Anwender:innen", "Einsatz mit einer kleinen Gruppe im echten Betrieb"))),
    _start("go_live", "Go-live", "date", "Umsetzung", "Geplanter oder tatsächlicher Start", optional=True),
    _start("end_of_life", "End of Life", "date", "Umsetzung", "Geplantes oder tatsächliches Ende", optional=True),
    *(_start(f"protection_{k}", f"Schutzbedarf {goal}", "choice", "Konzeption", "Nach BSI: Wie schwer wäre der Schaden bei einer Verletzung? Davon hängt ab, welche erhöhten Anforderungen im Vorgabenkatalog gelten.",
             options=_values("normal", "hoch", "sehr hoch")) for k, (_, goal) in standards.GOALS.items()),
    *(_start(*args, object_="source", **more) for args, more in [
        (("dk_description", "Beschreibung", "long", "Inhalt", "Was enthält der Datenbestand?"), {}),
        (("dk_usage", "Verwendung", "multi", "Inhalt"), {"options": _values("Betriebsdaten", "Testdaten", "Validierungsdaten", "Trainingsdaten"), "filter_": True}),
        (("dk_attributes", "Attribute", "long", "Inhalt", "Eine Zeile je Attribut, zum Beispiel: Kundennummer, Zahl, eindeutige Nummer im CRM"), {}),
        # Die übrigen Attribute des Datenprofils (datasets.PROFILE). Name, Beschreibung, Attribute, Herkunft, PII und Nutzungsrechte stehen oben und unten
        (("dk_languages", "Sprachen", "text", "Inhalt", "Zum Beispiel: Deutsch, Englisch. Nr. 3 im Datenprofil"), {}),
        (("dk_instances", "Anzahl der Einträge", "text", "Inhalt", "Nr. 4 im Datenprofil"), {}),
        (("dk_splits", "Aufteilung", "long", "Inhalt", "Wie sind Trainings-, Validierungs- und Testdaten getrennt? Nr. 6 im Datenprofil"), {}),
        (("dk_modality", "Art der Daten", "text", "Inhalt", "Zum Beispiel: Text, Bild, Ton. Nr. 15 im Datenprofil"), {}),
        (("dk_decision", "Konzept der Auswahl", "long", "Herkunft", "Wie und warum wurden genau diese Daten ausgewählt? Nr. 7 im Datenprofil"), {}),
        (("dk_annotation", "Annotation und Aufbereitung", "long", "Herkunft", "Wer hat was gekennzeichnet, bereinigt oder umbenannt? Nr. 9 im Datenprofil"), {}),
        (("dk_crawling", "Data Crawling", "text", "Herkunft", "Ja oder nein, mit kurzer Erläuterung. Nr. 16 im Datenprofil"), {}),
        (("dk_synthetic", "Synthetische Daten", "text", "Herkunft", "Ja oder nein, mit kurzer Erläuterung. Nr. 17 im Datenprofil"), {}),
        (("dk_gpai", "Mit GPAI-Modell erzeugt", "text", "Herkunft", "Welches Modell mit allgemeinem Verwendungszweck, wofür? Nr. 18 im Datenprofil"), {}),
        (("dk_pii_handling", "Personenbezogene Daten", "long", "Schutz", "Sind welche enthalten und wie wurde damit umgegangen? Hier keine Personen nennen. Nr. 10 im Datenprofil"), {}),
        (("dk_social_impact", "Gesellschaftliche Auswirkungen", "long", "Schutz", "Zum Beispiel auf Grundrechte. Nr. 11 im Datenprofil"), {}),
        (("dk_bias", "Mögliche Verzerrungen", "long", "Qualität", "Nr. 12 im Datenprofil"), {}),
        (("dk_limitations", "Einschränkungen", "long", "Qualität", "Nr. 13 im Datenprofil"), {}),
        (("dk_version", "Version oder Stand", "text", "Inhalt"), {}),
        (("dk_origin", "Herkunft", "long", "Herkunft", "Aus welchem System oder von wem stammen die Daten?"), {}),
        (("dk_location", "Ablageort", "text", "Herkunft", "Adresse oder Pfad, zum Beispiel s3://bucket/pfad. Keine Zugangsdaten eintragen."), {}),
        (("dk_department", "Verantwortliche Abteilung", "multi", "Herkunft"), {"filter_": True}),
        (("dk_owner", "Verantwortliche Person", "text", "Herkunft"), {}),
        (("dk_pii", "PII enthalten", "flag", "Schutz", "Sind personenbezogene Daten enthalten?"), {"filter_": True}),
        (("dk_security", "Informationssicherheitsklasse", "choice", "Schutz"), {"filter_": True}),
        (("dk_legal", "Rechtsgrundlage", "long", "Schutz", "Bei personenbezogenen Daten, zum Beispiel Einwilligung oder Vertrag"), {}),
        (("dk_rights", "Nutzungsrechte und Lizenz", "long", "Schutz", "Darf die Organisation die Daten für KI nutzen, und wofür?"), {}),
        (("dk_retention", "Aufbewahrung und Löschung", "text", "Schutz", "Zum Beispiel: Löschung nach 24 Monaten"), {}),
        (("dk_quality", "Datenqualität", "long", "Qualität", "Vollständigkeit, Aktualität, bekannte Fehler und Verzerrungen"), {}),
    ]),
]
# Früher mitgelieferte Felder, die es nicht mehr gibt. Vorhandene Datenbanken legen sie einmal still, die Werte bleiben gespeichert.
WITHDRAWN = ("status",)
OBJECTS = {"system": "KI-Anwendung", "source": "Datenkatalog"}        # Objekte, die eigene Felder haben können
GROUPS = {"system": schema.GROUPS, "source": sources.GROUPS}
# Diese Felder haben keine eigenen Werte, sondern die eines Feldes der KI-Anwendung. So heißt eine Abteilung überall gleich.
SHARED = {"dk_department": "department", "dk_security": "security_class"}


META = ("key", "revision", "id", "shared")       # steht nicht in den gespeicherten Angaben eines Feldes


# ---------- Speichern ----------
def all_fields(db, object_: str = "system") -> list[dict]:
    found = every_field(db)
    return [f for f in found if f["object"] == object_]


def every_field(db) -> list[dict]:
    fields = _stored(db)
    options = {f["key"]: f["options"] for f in fields}
    return [{**f, "options": options.get(SHARED[f["key"]], []), "shared": SHARED[f["key"]]} if f["key"] in SHARED else f for f in fields]


def _stored(db) -> list[dict]:
    numbers = {r["key"]: r["number"] for r in db.execute("SELECT MAX(number) AS number, key FROM field_ids GROUP BY key")}
    fields = [{"key": r["key"], "revision": r["revision"], "object": "system", **json.loads(r["data"])} for r in db.execute("SELECT * FROM model_fields ORDER BY position")]
    return [{**f, "id": field_id(FIXED_IDS.get(f"{f['object']}.{f['key']}") or numbers.get(f["key"], 0))} for f in fields]


def insert(db, field: dict) -> None:
    data = {k: v for k, v in field.items() if k not in META}
    db.execute("INSERT INTO model_fields VALUES (?, (SELECT COALESCE(MAX(position), 0) + 1 FROM model_fields), 1, ?)", (field["key"], json.dumps(data, ensure_ascii=False)))
    _number(db, field["key"], field["object"])


def _number(db, key: str, object_: str) -> None:
    if f"{object_}.{key}" not in FIXED_IDS:
        db.execute("INSERT INTO field_ids VALUES ((SELECT MAX(?, COALESCE((SELECT seq + 1 FROM sqlite_sequence WHERE name = 'field_ids'), 0))), ?)", (OWN_FROM, key))


def field_id(number: int) -> str:
    return f"F-{number:03d}"


def start(db) -> None:
    for field in START:
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"field:{field['key']}",)).rowcount:
            insert(db, field)
    _withdraw(db)
    numbered = {r["key"] for r in db.execute("SELECT key FROM field_ids")}
    for field in _stored(db):        # Felder von vor der Einführung der IDs
        if field["key"] not in numbered:
            _number(db, field["key"], field["object"])


def _withdraw(db) -> None:
    """Nur beim ersten Start: Wer ein solches Feld oder einen Wert danach in der Verwaltung wieder aktiviert, behält es."""
    for key in WITHDRAWN:
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"withdrawn:{key}",)).rowcount == 0:
            continue
        row = db.execute("SELECT data FROM model_fields WHERE key = ?", (key,)).fetchone()
        if row and not (data := json.loads(row["data"]))["retired"]:
            _update(db, key, {**data, "retired": True}, f"Feld „{data['label']}“ geändert: stillgelegt")
    row = db.execute("SELECT data FROM model_fields WHERE key = 'lifecycle'").fetchone()
    if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('withdrawn:lifecycle')").rowcount == 0 or not row:
        return
    data = json.loads(row["data"])
    gone = [o["label"] for o in data["options"] if NO_PHASES.get(o["id"]) == o["label"] and not o["retired"]]      # umbenannte Werte gehören der Verwaltung
    if gone:
        options = [{**o, "retired": o["retired"] or o["label"] in gone} for o in data["options"]]
        _update(db, "lifecycle", {**data, "options": options, "hint": PHASES if data["hint"] == OLD_PHASES else data["hint"]}, f"Feld „{data['label']}“ geändert: stillgelegte Werte: {', '.join(gone)}")


def _update(db, key: str, data: dict, detail: str) -> None:
    db.execute("UPDATE model_fields SET data = ?, revision = revision + 1 WHERE key = ?", (json.dumps(data, ensure_ascii=False), key))
    store.log_catalog(db, "Update", detail)


def new_key(label: str, taken: set[str]) -> str:
    plain = label.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    base = "x_" + (re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:40] or "feld")
    return next(k for k in (base, *(f"{base}_{n}" for n in range(2, 1000))) if k not in taken)


def _options(sent: list[dict]) -> list[dict]:
    if len(sent) > MAX_OPTIONS:
        raise ValueError(f"Höchstens {MAX_OPTIONS} Werte je Auswahl.")
    taken, result = {o["id"] for o in sent if o["id"]}, []
    for o in sent:
        label, name = o["label"].strip(), o["name"].strip()
        if not label or len(label) > MAX_OPTION or len(name) > 200:
            raise ValueError(f"Jeder Wert braucht eine Bezeichnung mit höchstens {MAX_OPTION} Zeichen.")
        if o["id"] and not re.fullmatch(r"w\d{1,6}", o["id"]):
            raise ValueError("Unbekannter Wert.")
        option_id = o["id"] or next(f"w{n}" for n in range(1, 100_000) if f"w{n}" not in taken)
        taken.add(option_id)
        result.append({"id": option_id, "label": label, "name": name, "retired": o["retired"]})
    if len({o["label"].casefold() for o in result}) != len(result) or len({o["id"] for o in result}) != len(result):
        raise ValueError("Jeden Wert bitte nur einmal eintragen.")
    return result


def clean(sent: dict, others: set[str]) -> dict:
    """Definition eines Feldes prüfen. others: Bezeichnungen aller anderen Felder."""
    label, hint = " ".join(sent["label"].split()), sent["hint"].strip()
    if not label or len(label) > MAX_LABEL or "," in label:
        raise ValueError(f"Die Bezeichnung braucht 1 bis {MAX_LABEL} Zeichen, ohne Komma.")
    if label.casefold() in {o.casefold() for o in others}:
        raise ValueError("Ein Feld mit dieser Bezeichnung gibt es schon.")
    if len(hint) > MAX_HINT:
        raise ValueError(f"Die Erklärung ist zu lang (höchstens {MAX_HINT} Zeichen).")
    if sent["object"] not in OBJECTS or sent["type"] not in TYPES or sent["group"] not in GROUPS[sent["object"]] or (sent["type"] == "tests" and sent["object"] != "system"):
        raise ValueError("Unbekannte Art oder Gruppe.")
    choice = sent["type"] in ("choice", "multi", "flag")
    return {"object": sent["object"], "label": label, "type": sent["type"], "hint": hint, "group": sent["group"], "column": sent["column"], "filter": sent["filter"] and choice,
            "optional": sent["optional"], "retired": sent["retired"], "options": _options(sent["options"]) if sent["type"] in schema.LISTS else []}


# ---------- Beschreibung aller Objekte ----------
def _kind(field: dict) -> str:
    return {"choice": "Auswahl", "multi": "Auswahl, mehrere Werte", "tests": "Liste mit Stand, Datum und Ergebnis", "flag": "Ja oder Nein", "date": "Datum", "number": "Zahl", "long": "langer Text"}.get(field["type"], "Text")


def _attributes(*rows: tuple) -> list[dict]:
    return [{"label": r[0], "type": r[1], "note": r[2] if len(r) > 2 else "", "key": r[3] if len(r) > 3 else ""} for r in rows]


_WHO = [("Von", "Person"), ("Am", "Zeitpunkt")]


def entities(own: list[dict]) -> dict:
    """Alle Objekte mit Attributen und Beziehungen. Spalte und Zeile geben den Platz im Bild an."""
    added = {f["key"] for f in own} | {f["key"] for f in sources.FIELDS if f["own"]}

    def note(f):
        parts = ["Pflicht"] if f["required"] else []
        parts.append("in der Verwaltung definiert" if f["key"] in added else f"Nr. {schema.WIKI[f['key']]} im OSF-Wiki" if f["number"] else "Ergänzung von KIMS")
        if f["options"]:
            parts.append("Werte: " + ", ".join(o["label"] for o in f["options"] if not o.get("retired")))
        return ". ".join(parts)
    profile = [(f["label"], "langer Text" if f["long"] else "Text", f"Datenprofil Nr. {f['number']}" if f["number"] else "Ergänzung von KIMS") for f in datasets.FIELDS]
    objects = [
        ("system", "KI-Anwendung", 2, 0, "Factsheet einer KI-Anwendung oder eines eingekauften Systems. Hier kommen neue Felder dazu.",
         [("Nr.", "Kennung", "vergibt KIMS"), *[(f["label"], _kind(f), note(f), f["key"] if f["key"] in added else "") for f in schema.FIELDS], ("Geprüft von und am", "Person, Zeitpunkt"), ("Geändert von und am", "Person, Zeitpunkt")]),
        ("choice", "Auswahlwert", 1, 0, "Werte der Auswahlfelder, zum Beispiel Abteilungskürzel. Pflege in der Verwaltung.",
         [("Feld", "Verweis"), ("Kürzel oder Wert", "Text"), ("Langer Name", "Text"), ("Stillgelegt", "Ja oder Nein")]),
        ("criterion", "Merkmal nach Art. 3 Nr. 1", 1, 1, "Prüfung, ob es ein KI-System ist. Sieben feste Merkmale: " + ", ".join(c["title"] for c in criteria.CRITERIA) + ".",
         [("Merkmal", "fest"), ("Ergebnis", "Auswahl"), ("Begründung", "langer Text"), ("Herkunft", "Auswahl", "KI-generiert oder Human Control"), ("Modell", "Text"), *_WHO]),
        ("chapter", "Kapitel der Dokumentation", 1, 2, "Kapitel " + ", ".join(c["id"] for c in schema.CHAPTERS) + ". Jedes Speichern ergibt eine neue Version.",
         [("Kapitel", "fest"), ("Version", "Zahl"), ("Text", "langer Text"), *_WHO]),
        ("person", "Person", 1, 3, "Kommt aus dem Portal. Die Zuordnung zu Anwendungen zählt für Rollen, die nur zugeordnete sehen.",
         [("Name", "Text", "wie im Portal"), ("Rolle", "Verweis"), ("Zugeordnete Anwendungen", "Verweise")]),
        ("audit", "Eintrag im Verlauf", 1, 4, "Wer hat wann was geändert. Bleibt auch nach dem Löschen der Anwendung.", [*_WHO, ("Aktion", "Text"), ("Einzelheit", "Text")]),
        ("trail", "Eintrag im Änderungsprotokoll", 0, 5, "Jede Änderung an jedem Eintrag als neue Version, in der Log-Datenbank. Lässt sich nur ergänzen, nicht ändern oder löschen.",
         [("Nr.", "Kennung", "vergibt KIMS"), *_WHO, ("Quelle", "Auswahl", ", ".join(trail.SOURCES)), ("Anfrage", "Text"), ("Gehört zu", "Verweis"), ("Version", "Zahl"), ("Aktion", "Auswahl", "angelegt, geändert, gelöscht, Lücke"), ("Stand", "langer Text"), ("Prüfsumme", "Text")]),
        ("prompt", "Prompt", 0, 1, "Anweisungen für die KI, für Prüfungen und für die Hilfe beim Ausfüllen. Je Merkmal und Feld eigene Versionen.", [("Version", "Zahl"), ("Text", "langer Text"), *_WHO]),
        ("setting", "Einstellung", 0, 0, "Eigener Wert für Sprachmodell, Textsuche, Graph, Chat oder Protokoll. Ohne Eintrag gilt der Standard. API-Schlüssel stehen nie hier.",
         [("Einstellung", "fest"), ("Wert", "Text"), ("Stand", "Zahl"), *_WHO]),
        ("question", "Frage an den Chat", 0, 2, "Protokoll für Admins. Einträge verfallen nach der eingestellten Frist.",
         [("Schritt", "fest", "Frage oder Text"), ("Abfrage", "fest", "Art aus dem festen Katalog"), ("Wortlaut", "Text", "nur wenn eingeschaltet"), ("Weg", "Text"), ("Dauer", "Zahl"), ("Treffer", "Zahl"), ("Stand der Einstellungen", "Zahl"), ("Versionen der Prompts", "Text"), *_WHO]),
        ("role", "Rolle", 0, 3, "Rechte je Feld, Ansicht und Aktion.", [("Name", "Text"), ("Geltungsbereich", "Auswahl", "alle Anwendungen oder nur zugeordnete"), ("Rechte", "je Feld", "kein Zugriff, lesen, bearbeiten")]),
        ("dataset", "Datensatz", 3, 0, "Testdatensatz oder dazu gehörender Validierungs- oder Trainingsdatensatz. Hier stehen nur Angaben, keine Daten.",
         [("Nr.", "Kennung", "vergibt KIMS"), ("Art", "Auswahl", ", ".join(datasets.ROLES.values())), ("Gehört zu Testdatensatz", "Verweis"), *profile]),
        ("dataset_doc", "Datensatz-Dokumentation", 4, 0, "Was docsi data über die Dokumentation eines Datensatzes meldet. Gehört zur technischen Dokumentation, ändern lässt sie sich nur dort.",
         [("Kennung in docsi data", "Text"), ("Name", "Text"), ("Art", "Auswahl", ", ".join(datasets.ROLES.values())), ("Version", "Text"), ("Ausgefüllte Angaben", "Zahl"), ("Angaben im Datenprofil", "Zahl"), ("Analyse", "Ja oder Nein"),
          ("Umgang mit Daten", "Ja oder Nein"), ("Adresse", "Text"), ("Bericht", "Text"), ("Geändert am", "Zeitpunkt"), ("Am", "Zeitpunkt")]),
        ("report", "Bericht", 0, 4, "Hochgeladener Bericht zu Evaluation oder Performance.", [("Kapitel", "fest", "E oder Z"), ("Name", "Text"), ("Datei", "Datei"), ("Größe", "Zahl"), *_WHO]),
        ("source", "Eintrag im Datenkatalog", 3, 1, "Datenbestand, den eine oder mehrere KI-Anwendungen nutzen. Hier stehen nur Angaben, keine Daten. Auch hier kannst du Felder ergänzen.",
         [("Nr.", "Kennung", "vergibt KIMS"), *[(f["label"], _kind(f), note(f), f["key"] if f["key"] in added else "") for f in sources.FIELDS], ("Genutzt von", "Verweise", "KI-Anwendungen"), *_WHO]),
        ("sbom", "SBOM", 3, 2, "Hochgeladene Stückliste, eine Anwendung kann mehrere haben.", [("Name", "Text"), ("Format", "Text"), ("Erstellt", "Zeitpunkt"), ("Hinweis", "Text"), *_WHO]),
        ("check", "Risikoprüfung", 3, 3, "Ob ein Risiko zutrifft und wie es bewertet ist.",
         [("Trifft zu", "Auswahl", ", ".join(risks.STATES.values())), ("Begründung", "Text"), ("Wahrscheinlichkeit", "1 bis 5"), ("Auswirkung", "1 bis 5"), ("Ursachen", "Verweise", "Modelle und Pakete aus der SBOM, Datensätze, Einträge im Datenkatalog"),
          ("Wahrscheinlichkeit nach der Maßnahme", "1 bis 5"), ("Auswirkung nach der Maßnahme", "1 bis 5"), *_WHO]),
        ("measure", "Maßnahme", 3, 4, "Was gegen Risiken getan wird. Eine Maßnahme kann mehrere Risiken einer Anwendung mindern und Vorgaben erfüllen.",
         [("Nr.", "Kennung", "vergibt KIMS"), ("Maßnahme", "Text", "Pflicht"), ("Beschreibung", "langer Text"), ("Verantwortlich", "Text"), ("Fällig am", "Datum"), ("Stand", "Auswahl", ", ".join(measures.STATES.values())),
          ("Risiken", "Verweise"), ("Vorgaben", "Verweise"), *_WHO]),
        ("assessment", "Bewertung VDE SPEC 90012", 3, 6, "Stufe je Indikator, Grundlage des Management-Reports.", [("Indikator", "fest"), ("Stufe", "A bis G"), ("Notiz", "Text"), *_WHO]),
        ("requirement_check", "Stand einer Vorgabe", 3, 5, "Ob eine Anforderung erfüllt ist, je KI-Anwendung oder für die ganze Organisation.",
         [("Stand", "Auswahl", ", ".join(standards.STATES.values())), ("Nachweis", "Text", "Pflicht bei „nicht anwendbar“"), *_WHO]),
        ("requirement", "Vorgabe", 4, 5, "Anforderung aus Grundschutz++ (geladen vom BSI) oder ISO/IEC 27001. Steht fest.",
         [("Nr.", "Kennung"), ("Standard", "fest", ", ".join(s["title"] for s in standards.STANDARDS.values())), ("Thema", "Text"), ("Titel", "Text"), ("Anforderung", "langer Text"), ("Hinweise", "langer Text"),
          ("Sicherheitsniveau", "Auswahl", "normal, erhöht"), ("Zielobjekte", "Text"), ("Entspricht", "Verweise", "Anhang A der ISO 27001 und Grundschutz++, nach der Zuordnung des BSI")]),
        ("slide", "Folie", 1, 5, "Ein Teil der Folie oder des Zweiseiters im Marketing Material: " + ", ".join(p["title"] for p in slide.BY_KEY.values()) + ". Ohne eigenen Text folgt er dem Factsheet.",
         [("Teil", "fest"), ("Text", "langer Text"), ("Herkunft", "Auswahl", ", ".join(slide.WORDS.values())), ("Modell", "Text"), *_WHO]),
        ("material", "Material", 1, 6, "Bild, Datei oder Link im Marketing Material. Bilder stehen auch neben dem Factsheet.",
         [("Art", "Auswahl", ", ".join(materials.KINDS.values())), ("Titel", "Text", "Pflicht"), ("Beschreibung", "Text", "bei Bildern für Vorleseprogramme"), ("Datei", "Datei"), ("Größe", "Zahl"), ("Adresse", "Text", "nur bei Links"), *_WHO]),
        ("translation", "Übersetzung", 0, 6, "Fassung eines frei geschriebenen Textes in der anderen Sprache, Deutsch und Englisch sind gleichberechtigt. Der Text selbst bleibt in seinem Feld, wie ihn ein Mensch geschrieben hat.",
         [("Stelle", "Text", "Feld, in dem der Text zuerst stand"), ("Quelle", "Auswahl", "Deutsch, Englisch"), ("Deutsch", "langer Text"), ("Englisch", "langer Text"), ("Stand", "Auswahl", ", ".join(texts.STATES.values())),
          ("Prüfsumme", "Text"), ("Modell", "Text"), ("Fassung der Anweisung", "Text"), *_WHO]),
        ("component", "Paket", 4, 2, "Bestandteil aus einer SBOM. Gleiche Pakete verbinden Anwendungen im Paketgraph.", [("Art", "fest", "zum Beispiel Python, KI-Modell, Debian"), ("Name", "Text"), ("Version", "Text"), ("Lizenz", "Text")]),
        ("vulnerability", "Sicherheitslücke", 5, 2, "Bekannte Lücke in einem Paket, aus OSV.dev, NVD und CISA oder von Hand erfasst. Der Abgleich läuft nur in KIMS.",
         [("Kennung", "Text", "meist CVE-Nummer"), ("Schwere", "Auswahl", ", ".join(vulns.SEVERITIES.values())), ("CVSS", "Zahl"), ("Wird ausgenutzt", "Ja oder Nein", "nach der Liste der CISA"), ("Betroffen ab", "Text"),
          ("Behoben ab", "Text"), ("Beschreibung", "langer Text"), ("Quelle", "Text")]),
        ("risk", "Risiko im Katalog", 4, 3, "Macro Risks stehen fest, Additional Risks pflegt die Verwaltung.",
         [("ID", "Kennung"), ("Gruppe", "fest"), ("Kategorie", "Text"), ("Titel", "Text"), ("Beschreibung", "langer Text"), ("Quelle", "Text"), ("Stillgelegt", "Ja oder Nein")]),
    ]
    keys = {"system": {f["label"]: f["key"] for f in schema.FIELDS}, "dataset": {f["label"]: f["key"] for f in datasets.FIELDS}, "source": {f["label"]: f["key"] for f in sources.FIELDS}}
    own_ids = {f["key"]: f["id"] for f in (*own, *sources.FIELDS) if "id" in f}

    def numbered(object_id, attributes):
        for a in attributes:
            key = keys.get(object_id, {}).get(a["label"], a["label"])
            a["id"] = own_ids[key] if object_id in OBJECTS and key in own_ids else field_id(FIXED_IDS[f"{object_id}.{key}"])
            a["name"] = key
        return attributes
    return {"objects": [{"id": i, "title": title, "column": x, "row": y, "text": text, "airo": ontology.CLASSES.get(i, ""), "attributes": numbered(i, _attributes(*rows))} for i, title, x, y, text, rows in objects],
            "relations": [r | {"label_en": ontology.LABELS[r["label"]]} for r in ontology.relations()]}


# Attribute, die nach ihrer Bedeutung Namen von Personen enthalten. Vorschlag für den Datenkatalog, nicht geprüft. In freien Texten können Namen trotzdem stehen.
_NAMES = {("person", "Name"), ("question", "Wortlaut"), ("source", "Verantwortliche Person"), ("measure", "Verantwortlich")}


_MEANINGS = json.loads((Path(__file__).parent / "seed" / "meanings.json").read_text(encoding="utf-8"))      # Schlüssel wie in field_ids.json, für Attribute ohne Hinweis im Feld


def catalogue(own: list[dict], hidden: dict[str, set[str]]) -> list[dict]:
    """Objekte und Attribute von KIMS für den Datenkatalog, immer aus dem Datenmodell. hidden: Bezeichnungen je Objekt, die die Person nicht lesen darf"""
    meaning = {(name, f["label"]): f.get("hint", "") for name, found in [("system", schema.FIELDS), ("dataset", datasets.FIELDS), ("source", sources.FIELDS)] for f in found}
    return [{"id": o["id"], "title": o["title"], "text": o["text"],
             "attributes": [{**{k: a[k] for k in ("id", "label", "type", "note")}, "key": a["name"], "meaning": meaning.get((o["id"], a["label"]), "") or _MEANINGS.get(f"{o['id']}.{a['name']}", ""),
                             "kind": lineage.own_kind(o["id"], a["type"], a["name"]), "filled": lineage.filled(o["id"], a["name"], a["type"]), "used": lineage.used(o["id"], a["name"]), "pii": "Person" in a["type"].split(", ") or (o["id"], a["label"]) in _NAMES}
                            for a in o["attributes"] if a["label"] not in hidden.get(o["id"], ())]} for o in entities(own)["objects"]]
