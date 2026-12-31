"""Lineage für den Datenkatalog: woher ein Attribut von KIMS seinen Wert bekommt und wo er weiterverwendet wird. Dazu, ob ein Attribut fachlich oder technisch ist.

Für andere Anwendungen ist die Herkunft nicht bekannt, dort bleibt sie leer und erscheint als offen.
Die Art (fachlich oder technisch) ist ein Vorschlag nach einfachen Regeln. Wer den Datenkatalog pflegt, ändert sie von Hand, das steht dann in attribute_kinds.
"""
import re

import assist
import criteria
import slide

BUSINESS, TECHNICAL = "fachlich", "technisch"
KINDS = {BUSINESS: "Inhalt, der für die Arbeit mit der Anwendung etwas bedeutet, zum Beispiel Titel oder Risikostufe", TECHNICAL: "Braucht das Programm für sich selbst, zum Beispiel Kennung, Zeitstempel oder Prüfsumme"}
TABLE = "CREATE TABLE IF NOT EXISTS attribute_kinds (id TEXT PRIMARY KEY, kind TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);"

# ---------- Woher ----------
_SAVED, _NUMBERED = "KIMS beim Speichern", "KIMS beim Anlegen"
_OBJECTS = {
    "system": "Eingabe im Factsheet", "choice": "Verwaltung, Datenmodell", "chapter": "Eingabe in der Dokumentation", "person": "Anmeldung im Portal", "audit": "KIMS bei jeder Änderung", "trail": "KIMS bei jeder Änderung", "prompt": "Mitgeliefert, änderbar in der Verwaltung", "setting": "Verwaltung, KI und Suche", "question": "KIMS bei jeder Frage an den Chat",
    "role": "Verwaltung, Rollen und Rechte", "dataset": "Eingabe im Datenprofil", "source": "Eingabe im Datenkatalog", "sbom": "Hochgeladene SBOM-Datei", "component": "Hochgeladene SBOM-Datei", "check": "Eingabe bei den Risiken",
    "measure": "Eingabe bei den Maßnahmen", "assessment": "Eingabe in der Bewertung", "requirement_check": "Eingabe bei den Vorgaben", "requirement": "Grundschutz++ vom BSI, Anhang A der ISO 27001 mitgeliefert",
    "vulnerability": "OSV.dev, NVD und CISA, oder von Hand erfasst", "risk": "Mitgeliefert, Additional Risks aus der Verwaltung", "criterion": "KI-Vorschlag oder Eingabe in Kapitel A1", "slide": "Factsheet, KI-Vorschlag oder Eingabe",
    "material": "Eingabe im Marketing Material", "dataset_doc": "Schnittstelle zu docsi data", "report": "Hochgeladene Datei", "translation": "Eigenes Sprachmodell, sobald jemand einen Text speichert"}
_FILLED = {
    ("system", "eu_ai"): "Berechnet aus den Merkmalen nach Art. 3 Nr. 1", ("system", "tests"): "Eingabe im Factsheet oder Schnittstelle zur Evaluation", ("criterion", "Herkunft"): _SAVED, ("criterion", "Merkmal"): "Mitgeliefert (KI-Verordnung)",
    ("person", "Rolle"): "Verwaltung, Personen", ("person", "Zugeordnete Anwendungen"): "Verwaltung, Personen", ("vulnerability", "Wird ausgenutzt"): "Liste der CISA", ("material", "Datei"): "Hochgeladene Datei", ("material", "Größe"): _SAVED, ("report", "Größe"): _SAVED, ("report", "Kapitel"): "Auswahl beim Hochladen", ("dataset_doc", "Version"): "Schnittstelle zu docsi data",
    ("slide", "Herkunft"): _SAVED, ("translation", "Stelle"): _SAVED, ("translation", "Quelle"): _SAVED, ("translation", "Stand"): _SAVED, ("translation", "Prüfsumme"): _SAVED, ("chapter", "Kapitel"): "Mitgeliefert (OSF-Vorlage)", ("dataset", "Gehört zu Testdatensatz"): _NUMBERED, ("assessment", "Indikator"): "Mitgeliefert (VDE SPEC 90012)"}
# ---------- Wohin ----------
_USED = {
    ("system", "eu_ai"): ["Kennzahlen", "Risikostufe"], ("system", "exclusion"): ["Kennzahlen"], ("system", "risk"): ["Kennzahlen", "Management-Report"], ("system", "stakeholder"): ["KI-Vorschlag Fehlanwendung"],
    ("dataset", "dataset_name"): ["Datenkatalog", "Ursachen von Risiken"], ("source", "name"): ["Ursachen von Risiken"], ("source", "dk_pii"): ["Hinweis im Factsheet"], ("source", "dk_security"): ["Hinweis im Factsheet"],
    ("dataset_doc", "Ausgefüllte Angaben"): ["Management-Report"], ("dataset_doc", "Angaben im Datenprofil"): ["Management-Report"], ("dataset_doc", "Analyse"): ["Management-Report"],
    ("component", "Name"): ["Paketgraph", "Abgleich mit Sicherheitslücken"], ("component", "Version"): ["Abgleich mit Sicherheitslücken"], ("check", "Wahrscheinlichkeit"): ["Risikomatrix"], ("check", "Auswirkung"): ["Risikomatrix"],
    ("assessment", "Stufe"): ["Management-Report"], ("criterion", "Ergebnis"): ["KI-System nach Art. 3 Nr. 1"], ("material", "Datei"): ["Bilder neben dem Factsheet"], ("role", "Rechte"): ["Was jemand sehen und ändern darf"],
    **{("system", f"protection_{k}"): ["Vorschlag, welche Vorgaben gelten"] for k in ("c", "i", "a")}}


def filled(object_id: str, key: str, type_: str) -> str:
    """Woher der Wert kommt. key: Schlüssel des Feldes, bei festen Attributen die Bezeichnung"""
    if found := _FILLED.get((object_id, key)):
        return found
    if type_ == "Kennung" and object_id not in ("risk", "requirement"):
        return _NUMBERED
    if type_ == "Person, Zeitpunkt" or key in ("Am", "Version") and object_id not in ("component",) or key in ("Von", "Modell"):
        return _SAVED
    return _OBJECTS.get(object_id, "") + (" oder KI-Vorschlag" if object_id == "system" and key in {k for keys in assist.FIELDS.values() for k in keys} else "")


def used(object_id: str, key: str) -> list[str]:
    found = list(_USED.get((object_id, key), []))
    if object_id == "system":
        found += [f"Folie: {p['title']}" for p in slide.PARTS if key in p["auto"]]
        found += [f"Zweiseiter: {p['title']}" for p in slide.LEAFLET if key in p["auto"]]
        found += [f"KI-Vorschlag für Folie: {p['title']}" for p in slide.PARTS if key in p["basis"] and key not in p["auto"]]
        found += [f"KI-Vorschlag für Zweiseiter: {p['title']}" for p in slide.LEAFLET if key in p["basis"] and key not in p["auto"]]
        found += ["KI-Vorschlag für Merkmale, Risikostufe und Fehlanwendung"] if key in criteria.INPUTS else []
    return found


# ---------- Fachlich oder technisch ----------
_OWN_TECHNICAL = {"audit", "trail", "prompt", "setting", "question", "role", "sbom", "component", "translation"}
_TECH = re.compile(r"(^|_)(id|ids|_id|uuid|rev|revision|hash|sha|token|tokens|tls|url|key|ref|chunks?|position|created|updated|uploaded|at|by|path|file|filename|ext|error|host|port|dir|index|width|height|scale|size|sort|slot|prefix|regex|anchor|failed|password|configured|reachable|available|prompt|provider|base64|mode|as|y)$")
_TECH_NAMES = {"active", "admin", "stored_as", "in_table", "whisper_model", "llm", "llm_model", "model", "llm_context", "rerank", "embed", "embedding_weight", "top", "bottom", "left", "right", "gap", "columns", "column", "layout", "tint", "accent", "align",
               "landscape", "overlap", "progress", "lanes", "options", "settings", "custom", "preset", "format", "hops", "rerank_model", "min_certainty", "min_share", "history_turns", "commits", "branch", "n", "count", "data", "tree", "parent", "lang", "rows", "tables", "field", "old", "before", "after", "show", "search", "unread", "part_filter", "docsi", "seen", "reranked", "review_failed", "slug"}
_BUSINESS = {"name", "title", "text", "topic", "description", "note", "notes", "quote", "question", "answer", "summary", "situation", "complication", "solution", "deadline", "volume_eur", "client", "customer", "project", "projects", "organisation", "department",
             "risk", "risks", "reason", "reasoning", "clause", "clauses", "contract", "location", "city", "country", "phase", "status", "participants", "decision", "meaning", "definition", "definitions", "term", "terms", "role", "email", "phone", "nationality", "employer", "qualification",
             "thesis", "certificate", "certificates", "publisher", "authors", "author", "education", "languages", "objection", "interpretation", "explanation", "evidence", "categories", "category", "topics", "meeting", "meetings", "contact", "contacts", "date", "meeting_date", "start",
             "measure", "measures", "findings", "problem", "problems", "issue", "vote", "votes", "about", "subtitle", "value", "confidential", "classification", "verdict", "questions", "comments", "sentence", "passages", "document", "documents", "source", "sources", "book", "books", "who", "places", "content", "details", "legal", "creator", "language", "since", "valid_until", "released_on",
             "history", "suggestion", "texts", "section", "sections", "link", "links", "sharepoint", "profile", "image", "logo", "concept", "concepts", "account", "audience", "warning", "warnings", "news", "task", "report"}
_TECH_TYPES = {"BLOB", "Zeitpunkt", "Slug", "bytes"}
_BUSINESS_TYPES = {"Mehrzeilig", "Monat", "Name"}


def own_kind(object_id: str, type_: str, key: str) -> str:
    if object_id in _OWN_TECHNICAL or type_ in ("Kennung", "Verweis", "Verweise", "Zeitpunkt", "Person, Zeitpunkt") or key in ("Von", "Am", "Version", "Modell", "Größe"):
        return TECHNICAL
    return BUSINESS


def kind(label: str, type_: str) -> str:
    """Vorschlag nach Name und Typ im Quellcode, leer wenn die Regeln nichts Sicheres sagen"""
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", label).lower()
    if type_ in _TECH_TYPES or snake in _TECH_NAMES or _TECH.search(snake):
        return TECHNICAL
    if type_ in _BUSINESS_TYPES or snake in _BUSINESS or re.search(r"[äöüß]", snake) or snake in _GERMAN:
        return BUSINESS
    return ""


# Deutsche Bezeichnungen in firefly und hornet, die Felder in deren Formularen sind
_GERMAN = {"kunde", "von", "bis", "laufend", "beschreibung", "herausforderungen", "loesung", "sonstiges", "abteilung", "kritis", "themen", "klassifizierung", "volumen_wert", "volumen_einheit", "volumen_pt", "volumen_eur", "refnr", "hoch", "mittel", "niedrig",
           "vorname", "nachname", "telefon"}


def chosen(db) -> dict[str, str]:
    return {r["id"]: r["kind"] for r in db.execute("SELECT id, kind FROM attribute_kinds")}
