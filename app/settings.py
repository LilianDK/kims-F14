"""Einstellungen für Sprachmodell, Textsuche, Graph und Chat, in der Verwaltung änderbar und ab der nächsten Frage gültig.

Ohne Eintrag in der Datenbank gilt der Wert aus der Umgebung (config.py) oder der mitgelieferte Standard. Zurücksetzen entfernt den eigenen Wert.
API-Schlüssel stehen nie in der Datenbank und verlassen den Server nicht: Sie kommen aus der Umgebung oder liegen in einer eigenen Datei im Datenordner.
Ein Schlüssel gehört zu der Adresse, für die er gesetzt wurde. Mit einer neuen Adresse geht er nicht mit, sonst könnte ihn jemand an einen fremden Server leiten.
"""
import json
import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

import config
import risks
import settings_en
import store
from lang import tr

TABLE = "\n    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT, user TEXT NOT NULL, at TEXT NOT NULL, revision INTEGER NOT NULL);\n"
GROUPS = [("llm", "Sprachmodell", "Versteht die Fragen, formuliert Antworten, hilft beim Ausfüllen und übersetzt Eingaben zwischen Deutsch und Englisch. Was KIMS dafür schickt, sind Inhalte aus dem Inventar. Trage deshalb nur einen Server ein, dem ihr diese Daten anvertraut."),
          ("search", "Textsuche", "Sucht in Kapiteln, Begründungen und Notizen, wenn sich eine Frage nicht zählen lässt. Wörter findet KIMS immer selbst, die beiden Modelle sind freiwillig."),
          ("graph", "Graph", "Was der Graph zu einem Treffer an Zusammenhang mitgibt und wie er Namen auflöst."),
          ("chat", "Antworten", "Wie viel das Sprachmodell zu lesen bekommt und wie lang es antworten darf. Fest bleibt: Jeder Satz braucht einen Beleg, und jede Zahl muss darin vorkommen."),
          ("log", "Protokoll der Fragen", "Wer wann welche Art von Frage gestellt hat, mit Modell und Stand der Einstellungen. Sehen können es nur Admins.")]
RELATIONS = {"gehört zu": "gehört zu (Abteilung)", "hat Risiko": "hat Risiko", "setzt um": "setzt um (Maßnahme)", "enthält": "enthält (nur KI-Modelle)", "nutzt": "nutzt (Datensatz, Datenkatalog)", "mindert": "mindert (Maßnahme gegen Risiko)",
             "ist Ursache von": "ist Ursache von (Risiko)", "wird geprüft gegen": "wird geprüft gegen (Vorgabe)"}
STOP = ("aber alle als also auch auf aus bei das dass dem den der des die dies diese dieser durch ein eine einem einen einer eines für gibt haben hat hier ich ihr ihre ist kann kein keine man mehr mit nach nicht noch "
        "oder ohne sein seine sich sie sind steht über und uns unser unsere vom von vor war was welche welchem welchen welcher welches wenn wer werden wie wir wird wo worden wurde wurden zum zur zwischen the and")
LOG = {"aus": "nichts protokollieren", "ohne": "ohne Wortlaut der Frage", "mit": "mit Wortlaut der Frage"}


def _spec(key, group, label, kind, default="", env="", hint="", least=None, most=None, options=None, max_length=300):
    """env: Name in config.py, dessen Wert ohne eigenen Eintrag gilt"""
    return {"key": key, "group": group, "label": label, "kind": kind, "default": default, "env": env, "hint": hint, "least": least, "most": most, "options": options, "max_length": max_length}


SPECS = {s["key"]: s for s in [
    _spec("llm_url", "llm", "Adresse", "url", env="LLM_BASE_URL", hint="OpenAI-kompatibler Server mit /v1 am Ende. Leer: Der Chat arbeitet nach festen Regeln, die KI-Knöpfe sind gesperrt."),
    _spec("llm_model", "llm", "Modell", "text", env="LLM_MODEL", hint="Name, wie ihn der Server kennt."),
    _spec("llm_api_key", "llm", "API-Schlüssel", "secret", env="LLM_API_KEY", hint="Nur, wenn der Server einen verlangt."),
    _spec("llm_temperature", "llm", "Temperatur", "number", 0.0, hint="0 antwortet am gleichmäßigsten. Höhere Werte formulieren freier und machen mehr Fehler. Gilt für alle KI-Texte.", least=0, most=1),
    _spec("llm_timeout", "llm", "Wartezeit in Sekunden", "int", env="LLM_TIMEOUT", hint="Danach bricht KIMS die Anfrage ab. Gilt auch für Embeddings und Reranker.", least=5, most=1800),
    _spec("llm_json", "llm", "JSON-Modus", "flag", env="LLM_JSON_MODE", hint="Ausschalten, wenn der Server response_format nicht kennt."),
    _spec("embed_url", "search", "Embeddings: Adresse", "url", env="EMBED_BASE_URL", hint="Findet Texte nach ihrer Bedeutung. Leer: Suche nur nach Wörtern."),
    _spec("embed_model", "search", "Embeddings: Modell", "text", env="EMBED_MODEL", hint="Nach einem Wechsel berechnet KIMS alle Vektoren neu."),
    _spec("embed_api_key", "search", "Embeddings: API-Schlüssel", "secret", env="EMBED_API_KEY"),
    _spec("rerank_url", "search", "Reranker: Adresse", "url", env="RERANK_BASE_URL", hint="Sortiert die besten Treffer neu. Leer: ohne."),
    _spec("rerank_model", "search", "Reranker: Modell", "text", env="RERANK_MODEL"),
    _spec("rerank_api_key", "search", "Reranker: API-Schlüssel", "secret", env="RERANK_API_KEY"),
    _spec("search_found", "search", "Treffer je Antwort", "int", 8, least=1, most=50),
    _spec("search_candidates", "search", "Treffer je Verfahren vor dem Zusammenführen", "int", 30, hint="So viele Abschnitte liefern Wortsuche und Bedeutungssuche, so viele liest der Reranker.", least=1, most=200),
    _spec("search_close", "search", "Mindestähnlichkeit", "number", 0.45, hint="Schwelle der Bedeutungssuche von 0 bis 1. Höher: weniger, aber passendere Treffer.", least=0, most=1),
    _spec("search_fusion", "search", "Ausgleich beim Zusammenführen", "int", 60, hint="Konstante der Reciprocal Rank Fusion. Kleiner: Die ersten Plätze zählen stärker.", least=1, most=1000),
    _spec("search_size", "search", "Zeichen je Abschnitt", "int", 900, hint="Texte werden in Abschnitte dieser Länge zerlegt.", least=200, most=4000),
    _spec("search_stop", "search", "Wörter, die nicht zählen", "words", STOP, hint="Durch Leerzeichen getrennt.", max_length=5000),
    _spec("graph_depth", "graph", "Suchtiefe", "int", 1, hint="Wie viele Schritte KIMS von einem Texttreffer aus durch den Graphen geht. 0: kein Zusammenhang, 1: direkte Nachbarn.", least=0, most=3),
    _spec("graph_context", "graph", "Nachbarn je Treffer", "int", 8, hint="Höchstens so viele Beziehungen kommen zu jedem Texttreffer dazu.", least=0, most=40),
    _spec("graph_relations", "graph", "Beziehungen im Zusammenhang", "multi", ["gehört zu", "hat Risiko", "setzt um", "enthält", "nutzt", "mindert"], options=RELATIONS),
    _spec("graph_high", "graph", "Risiko braucht eine Maßnahme ab", "choice", "hoch", hint="Ab dieser Stufe gilt ein Risiko ohne Maßnahme als unbehandelt.", options=dict(risks.LEVELS)),
    _spec("graph_choices", "graph", "Auswahl bei mehrdeutigen Namen", "int", 8, hint="So viele Einträge bietet KIMS zur Auswahl an.", least=2, most=30),
    _spec("graph_similar", "graph", "Ähnlichkeit bei Tippfehlern", "number", 0.75, hint="Ab diesem Wert von 0 bis 1 schlägt KIMS einen ähnlich geschriebenen Namen vor.", least=0.3, most=1),
    _spec("graph_neighbours", "graph", "Nachbarn je Beziehung im Bild", "int", 8, least=3, most=20),
    _spec("chat_tries", "chat", "Versuche, eine Frage zu verstehen", "int", 2, hint="Danach sucht KIMS mit den Wörtern der Frage im Text.", least=1, most=4),
    _spec("chat_earlier", "chat", "Frühere Fragen im Gespräch", "int", 3, hint="So viele bekommt das Modell mit, damit „und welche davon“ funktioniert.", least=0, most=4),
    _spec("chat_facts", "chat", "Fakten je Antwort", "int", 40, least=1, most=200),
    _spec("chat_fact_length", "chat", "Zeichen je Fakt", "int", 1200, least=100, most=10_000),
    _spec("chat_material", "chat", "Zeichen für alle Fakten", "int", 14_000, hint="Muss in das Kontextfenster des Modells passen.", least=1000, most=200_000),
    _spec("chat_length", "chat", "Höchstlänge einer Antwort in Tokens", "int", 1500, least=200, most=20_000),
    _spec("chat_rows", "chat", "Zeilen der Tabelle im Chat", "int", 200, hint="Der Download als Excel enthält immer alle.", least=10, most=2000),
    _spec("chat_log", "log", "Was wird festgehalten?", "choice", "ohne", hint="Fragen können Namen von Personen enthalten. Den Wortlaut nur einschalten, wenn das mit Datenschutz und Betriebsrat geklärt ist.", options=LOG),
    _spec("chat_log_days", "log", "Löschen nach Tagen", "int", 90, least=1, most=3650)]}
PAIRS = {"llm_url": "llm_api_key", "embed_url": "embed_api_key", "rerank_url": "rerank_api_key"}      # Adresse und der Schlüssel dazu
MAX_KEY = 4000
_WRITE = "INSERT INTO settings VALUES (?, ?, ?, ?, 1) ON CONFLICT (key) DO UPDATE SET value = excluded.value, user = excluded.user, at = excluded.at, revision = revision + 1"
_own: dict[str, object] = {}
_keys: dict[str, dict] = {}         # Schlüssel und die Adresse, für die er gilt


def label(key: str) -> str:
    return tr(SPECS[key]["label"], settings_en.ITEMS[key][0])


def options(key: str) -> dict[str, str]:
    return {i: tr(text, settings_en.OPTIONS[i]) for i, text in (SPECS[key]["options"] or {}).items()}


def _file() -> Path:
    return Path(config.DATA_DIR) / "ki_schluessel.json"


def load(db) -> None:
    global _own, _keys
    _own = {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT key, value FROM settings WHERE value IS NOT NULL") if r["key"] in SPECS}
    try:
        found = json.loads(_file().read_text(encoding="utf-8")) if _file().exists() else {}
        _keys = {k: {"key": v["key"], "url": v["url"]} for k, v in found.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):       # lieber ohne Schlüssel starten als gar nicht
        logging.getLogger("uvicorn.error").warning("%s ist nicht lesbar, bitte die API-Schlüssel neu eintragen.", _file())
        _keys = {}


def _standard(key: str):
    s = SPECS[key]
    return getattr(config, s["env"]) if s["env"] else s["default"]


def get(key: str):
    """Wert, der gerade gilt"""
    s = SPECS[key]
    if s["kind"] != "secret":
        return _own.get(key, _standard(key))
    url = next(u for u, k in PAIRS.items() if k == key)
    if key in _keys and _keys[key]["url"] == get(url):
        return _keys[key]["key"]
    return _standard(key) if get(url) == _standard(url) else ""


def _checked(s: dict, value):
    """Wert in der Form, in der er gespeichert wird. Fehler sind Texte für die Oberfläche."""
    name, kind = f"„{label(s['key'])}“", s["kind"]
    if kind == "flag":
        if not isinstance(value, bool):
            raise store.Invalid(f"{name} {tr('kennt nur ja und nein', 'only knows yes and no')}.")
        return value
    if kind in ("int", "number"):
        if isinstance(value, bool) or not isinstance(value, int | float) or kind == "int" and value != int(value):
            raise store.Invalid(f"{name} {tr('braucht eine ganze Zahl', 'needs a whole number') if kind == 'int' else tr('braucht eine Zahl', 'needs a number')}.")
        if not s["least"] <= value <= s["most"]:
            raise store.Invalid(tr(f"{name} muss zwischen {s['least']} und {s['most']} liegen.", f"{name} must be between {s['least']} and {s['most']}."))
        return int(value) if kind == "int" else float(value)
    if kind == "multi":
        if not isinstance(value, list) or not all(isinstance(v, str) and v in s["options"] for v in value):
            raise store.Invalid(f"{name} {tr('enthält einen unbekannten Wert', 'contains an unknown value')}.")
        return [v for v in s["options"] if v in value]
    if not isinstance(value, str):
        raise store.Invalid(f"{name} {tr('braucht einen Text', 'needs a text')}.")
    text = " ".join(value.split())
    if kind == "choice" and text not in s["options"]:
        raise store.Invalid(f"{name} {tr('kennt diesen Wert nicht', 'does not know this value')}.")
    if len(text) > (MAX_KEY if kind == "secret" else s["max_length"]):
        raise store.Invalid(f"{name} {tr('ist zu lang', 'is too long')}.")
    if kind == "secret" and (not text.isascii() or " " in text):
        raise store.Invalid(f"{name} {tr('enthält Zeichen, die in einem Schlüssel nicht vorkommen', 'contains characters that do not occur in a key')}.")
    if kind == "text" and not text:
        raise store.Invalid(f"{name} {tr('darf nicht leer sein', 'must not be empty')}.")
    if kind == "url" and text:
        try:
            parts = urlsplit(text)
            good = parts.scheme in ("http", "https") and parts.hostname and not parts.username and not parts.password and not parts.query and not parts.fragment and parts.port != 0
        except ValueError:
            good = False
        if not good:
            raise store.Invalid(f"{name} {tr('braucht eine Adresse wie http://server:8000/v1, ohne Zugangsdaten', 'needs an address like http://server:8000/v1, without credentials')}.")
        return text.rstrip("/")
    return text


def _word(s: dict, value) -> str:
    """Wert fürs Protokoll"""
    if s["kind"] == "flag":
        return "ja" if value else "nein"
    if s["kind"] == "multi":
        return ", ".join(value) or "keine"
    if s["kind"] == "choice":
        return s["options"][value]
    text = str(value)
    return (f"{text[:80]}…" if len(text) > 80 else text) or "leer"


def revision(db) -> int:
    """Stand aller Einstellungen. Jede Zeile zählt ihre Änderungen, die Summe steigt deshalb auch beim Wiederherstellen."""
    return db.execute("SELECT COALESCE(SUM(revision), 0) FROM settings").fetchone()[0]


def current_revision() -> int:
    with store.reading() as db:
        return revision(db)


def _write_keys(keys: dict[str, dict]) -> None:
    """Erst eine neue Datei, die nur dieses Konto lesen darf, dann umbenennen"""
    new = _file().with_suffix(".neu")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(keys, f)
    new.replace(_file())


def save(seen: int, values: dict, user: str) -> None:
    """values: neue Werte, None setzt auf den Standard zurück"""
    unknown = values.keys() - SPECS.keys()
    if unknown:
        raise store.Invalid(tr("Diese Einstellung gibt es nicht.", "This setting does not exist."))
    values = {k: None if v is None or SPECS[k]["kind"] == "secret" and v == "" else _checked(SPECS[k], v) for k, v in values.items()}
    with store.writing() as db:
        if revision(db) != seen:
            raise store.Conflict(tr("Jemand hat die Einstellungen inzwischen geändert. Bitte die Seite neu laden.", "Someone has changed the settings in the meantime. Please reload the page."))
        before, keys = {k: get(k) for k in SPECS}, dict(_keys)
        for key, value in values.items():
            s = SPECS[key]
            if s["kind"] == "secret":
                if value is None:
                    keys.pop(key, None)
                else:
                    url = next(u for u, k in PAIRS.items() if k == key)
                    keys[key] = {"key": value, "url": before[url] if url not in values else _standard(url) if values[url] is None else values[url]}
                if keys.get(key) != _keys.get(key):
                    store.log_catalog(db, user, f"Einstellung „{s['label']}“: {'entfernt' if value is None else 'gesetzt'}")
                    db.execute(_WRITE, (key, None, user, store.now()))
                continue
            if value == _own.get(key):
                continue
            after = _standard(key) if value is None else value
            db.execute(_WRITE, (key, None if value is None else json.dumps(value, ensure_ascii=False), user, store.now()))
            store.log_catalog(db, user, f"Einstellung „{s['label']}“: {_word(s, before[key])} → {_word(s, after)}{' (Standard)' if value is None else ''}")
            if key in PAIRS and after != before[key] and values.get(PAIRS[key]) is None and keys.pop(PAIRS[key], None):
                store.log_catalog(db, user, f"Einstellung „{SPECS[PAIRS[key]]['label']}“: entfernt, weil sich die Adresse geändert hat")
        if keys != _keys:
            _write_keys(keys)
        load(db)


def view() -> dict:
    def one(s):
        own = s["key"] in (_keys if s["kind"] == "secret" else _own)
        shown = {k: s[k] for k in ("key", "kind", "least", "most", "max_length")} | {"label": label(s["key"]), "hint": tr(s["hint"], settings_en.ITEMS[s["key"]][1])}
        shown |= {"options": [{"id": i, "label": text} for i, text in options(s["key"]).items()], "own": own}
        if s["kind"] == "secret":
            return {**shown, "set": bool(get(s["key"]))}
        return {**shown, "value": get(s["key"]), "standard": _standard(s["key"])}
    with store.reading() as db:
        log = [dict(r) for r in db.execute("SELECT at, user, detail FROM catalog_log WHERE detail LIKE 'Einstellung „%' ORDER BY id DESC LIMIT 200")]
    return {"revision": current_revision(), "groups": [{"id": i, "title": tr(t, settings_en.GROUPS[i][0]), "text": tr(x, settings_en.GROUPS[i][1]), "items": [one(s) for s in SPECS.values() if s["group"] == i]} for i, t, x in GROUPS], "log": log}
