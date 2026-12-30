"""Datenmodell: das "AI system factsheet" mit 12 Feldern, eigene Felder aus der Verwaltung (model.py) und die Kapitel der Dokumentation.

Beides folgt dem OSF-Wiki von Lilian (Projekt jrxyn, Seiten [A] bis [Z]). Oberfläche, Prüfung und Export lesen nur
diese Datei: load() fügt die eigenen Felder in FIELDS ein. `original` ist die Bezeichnung im Wiki. Leere Felder gelten als offen.
"""
import json
import re
from datetime import date

import criteria

RISK_LEVELS = [("verboten", "Verboten (Art. 5)"), ("hoch", "Hochrisiko"), ("begrenzt", "Begrenzt (Transparenz, Art. 50)"),
               ("minimal", "Minimal")]
YES_NO = [("nein", "Nein"), ("ja", "Ja")]


MAX_WORDS = 150        # je Zweckfeld
# Gruppen der Spalten in der Übersicht
GROUPS = ["Allgemein", "Konzeption", "Entwicklung", "Umsetzung"]


def _field(key, number, label, original, hint="", options=None, long=False, required=False, default="", column=None, assist="", words=0):
    """column: (Gruppe, kurze Überschrift) für Felder, die in der Übersicht stehen. assist: Art der KI-Hilfe (assist.KINDS). words: höchstens so viele Wörter, 0 = ohne Grenze"""
    return {"type": "choice" if options else "long" if long else "text", "group": column[0] if column else "", "short": column[1] if column else label, "column": bool(column),
            "filter": False, "optional": False, "assist": assist, "words": words, "own": False, "key": key, "number": number, "label": label, "original": original, "hint": hint, "long": long, "required": required, "default": default,
            "options": [{"id": i, "label": text} for i, text in options] if options else None}


# Bereichsausschlüsse nach Art. 2 KI-Verordnung, Stand mit den Änderungen durch die Verordnung (EU) 2026/1744.
# Art. 2 Abs. 2 (Produkte nach Anhang I Abschnitt B) fehlt, weil dort einzelne Vorschriften weiter gelten.
EXCLUSIONS = [
    ("keiner", "Kein Ausschluss"),
    ("militaer", "Militär, Verteidigung oder nationale Sicherheit (Abs. 3)"),
    ("drittstaat", "Behörde eines Drittstaats oder internationale Organisation, Strafverfolgung und Justiz (Abs. 4)"),
    ("forschung", "Nur wissenschaftliche Forschung und Entwicklung (Abs. 6)"),
    ("entwicklung", "Forschung, Test oder Entwicklung vor der Inbetriebnahme (Abs. 8)"),
    ("privat", "Rein private Nutzung durch natürliche Personen (Abs. 10)"),
    ("opensource", "Freie und quelloffene Lizenz (Abs. 12)"),
]

SOURCING = [("eigen", "Eigenentwicklung"), ("eingekauft", "Eingekauft")]
TEST_STATES = {"geplant": "geplant", "bestanden": "bestanden", "nicht": "nicht bestanden", "entfaellt": "nicht relevant"}
LISTS = ("choice", "multi", "tests")      # Arten mit pflegbaren Werten
MAX_RESULT = 600       # Ergebnis eines Tests, gedacht für zwei Sätze
NOT_SUPPLIED = "vom Anbieter nicht bereitgestellt"

# Felder mit Nummer: Factsheet aus dem OSF-Wiki. Felder ohne Nummer: Ergänzungen für Zählweise, docsi und Quelle.
# Die Reihenfolge folgt SECTIONS. WIKI nennt die Nummer im Wiki, dort ist sie anders.
# Sicherheitsbauteil und Risikostufe bestehen aus Auswahl und Begründung und teilen sich eine Nummer
WIKI = {"name": 1, "domain": 6, "goal": 7, "capability": 8, "provider": 2, "version": 3, "misuse": 10, "safety": 4, "safety_reason": 4, "risk": 5, "risk_reason": 5, "stakeholder": 9, "states": 11, "certification": 12}
CORE = [
    _field("name", 1, "Name der KI-Anwendung", "Name of the AI resource", required=True),
    _field("domain", 4, "Zweck: Anwendungsbereich", "Intended purpose — application domain", "Wo, für wen und in welchem Zusammenhang?", long=True, assist="text", words=MAX_WORDS),
    _field("goal", 5, "Zweck: Ziel", "Intended purpose — goal", "Was soll erreicht werden?", long=True, assist="text", words=MAX_WORDS),
    _field("capability", 6, "Zweck: Fähigkeit", "Intended purpose — capability", "Was geht hinein, was kommt heraus?", long=True, assist="text", words=MAX_WORDS),
    _field("sourcing", None, "Herkunft", "", "Bei eingekauften Systemen ist der Hersteller Anbieter und die eigene Organisation in der Regel Betreiber (Art. 3 Nr. 4).", options=SOURCING, column=("Konzeption", "Herkunft")),
    _field("provider", 2, "Anbieter", "Provider name", "Wer entwickelt oder vertreibt die Anwendung (Art. 3 Nr. 3)?", long=True),
    _field("version", 3, "Version", "Version", column=("Entwicklung", "Version")),
    _field("misuse", 7, "Vorhersehbare Fehlanwendung", "Foreseeable misuse", "Verwendung außerhalb des Zwecks, mit der zu rechnen ist (Art. 3 Nr. 13).", long=True, assist="list"),
    _field("eu_ai", None, "KI-System nach KI-Verordnung", "Regulation (EU) 2024/1689, Art. 3(1)",
           "Ergibt sich aus den Merkmalen nach Art. 3 Nr. 1.", options=YES_NO, column=("Konzeption", "KI-VO")),
    _field("iso", None, "KI-System nach ISO/IEC 22989", "ISO/IEC 22989:2022, 3.1.4",
           "Technisches System, das für von Menschen gesetzte Ziele Ausgaben wie Inhalte, Vorhersagen, Empfehlungen oder Entscheidungen erzeugt. "
           "Anders als die KI-Verordnung verlangt die Definition keine Autonomie und kein Ableiten.", options=YES_NO, default="ja", column=("Konzeption", "ISO 22989")),
    _field("iso_reason", None, "Begründung ISO/IEC 22989", "", long=True),
    _field("exclusion", None, "Bereichsausschluss (Art. 2)", "Regulation (EU) 2024/1689, Art. 2",
           "Abs. 3 gilt nur bei ausschließlicher Verwendung für diese Zwecke. Abs. 4 verlangt angemessene Garantien für die Grundrechte. "
           "Abs. 8 gilt nicht für Tests unter Realbedingungen. Abs. 12 gilt nicht bei Hochrisiko, Art. 5 und Art. 50.", options=EXCLUSIONS, column=("Konzeption", "Bereichsausschluss")),
    _field("exclusion_reason", None, "Begründung Bereichsausschluss", "", long=True),
    _field("safety", 9, "Sicherheitsbauteil", "Safety component (yes/no)", "Art. 3 Nr. 14 der KI-Verordnung", options=YES_NO, column=("Konzeption", "Sicherheitsbauteil")),
    _field("safety_reason", 9, "Begründung Sicherheitsbauteil", "Safety component (yes/no)", long=True),
    _field("risk", 10, "Risikostufe", "EU AI Act risk level", "Nur für KI-Systeme im Anwendungsbereich der KI-Verordnung, sonst leer lassen.", options=RISK_LEVELS, assist="risk", column=("Konzeption", "Risikostufe")),
    _field("risk_reason", 10, "Begründung Risikostufe", "EU AI Act risk level", long=True),
    _field("stakeholder", 8, "Beteiligte und Betroffene", "Stakeholder", long=True),
    _field("states", 11, "Eingesetzt in EU-Staaten", "Deployed EU Member States (list)", "Zum Beispiel: Deutschland, Österreich"),
    _field("certification", 12, "Zertifizierung", "Certification information", long=True, column=("Umsetzung", "Zertifizierung")),
    _field("docsi", None, "Dokumentation in docsi", "",
           "Adresse des Buchs aus der Adresszeile kopieren. docsi öffnet das zuletzt gewählte Projekt, dort muss das Buch liegen.", column=("Entwicklung", "docsi")),
    _field("source", None, "Grundlage der Angaben", "", "Zum Beispiel Repository, Gespräch, Dokument", long=True),
]
# Merkmale nach Art. 3 Nr. 1, stehen im Factsheet aufklappbar unter eu_ai. In Liste und Excel-Hauptblatt steht nur das Ergebnis
CRITERIA_FIELDS = [f for c in criteria.CRITERIA for f in (
    _field(c["id"], None, c["title"], c["wording"], options=criteria.STATES),
    _field(f"{c['id']}_reason", None, f"Begründung {c['title']}", c["wording"], long=True))]
# Zählweisen der Statistik: gezählt wird, wer in jedem genannten Feld einen der Werte hat ("" = offen). Weitere einfach ergänzen.
COUNTINGS = [
    {"id": "alle", "label": "Alle Anwendungen", "where": {}},
    {"id": "ki-vo", "label": "KI-Systeme nach KI-Verordnung", "where": {"eu_ai": ["ja"], "exclusion": ["keiner", ""]}},
    {"id": "iso", "label": "KI-Systeme nach ISO/IEC 22989", "where": {"iso": ["ja"]}},
]
FIELDS, ALL_FIELDS, LIMITS = [], [], {}
# Aufbau des Factsheets: fünf Abschnitte mit höchstens fünf Angaben. Eine Angabe kann aus mehreren Feldern bestehen, zum Beispiel Ergebnis und Begründung.
# Felder, die hier fehlen, stehen unter „Weitere Angaben“, so geht keines verloren.
SECTIONS = [
    ("steckbrief", "Steckbrief", [["name"], ["department", "family"], ["sourcing", "provider"], ["version", "docsi", "source"], ["status"]]),
    ("zweck", "Zweck", [["domain"], ["goal"], ["capability"], ["misuse"], ["stakeholder"]]),
    ("einstufung", "Einstufung", [["eu_ai"], ["exclusion", "exclusion_reason"], ["safety", "safety_reason"], ["risk", "risk_reason"], ["iso", "iso_reason"]]),
    ("schutz", "Daten und Schutz", [["pii"], ["security_class"], ["protection_c", "protection_i", "protection_a"], ["hosting"]]),
    ("betrieb", "Betrieb", [["lifecycle"], ["tests"], ["go_live", "end_of_life"], ["states"], ["certification"]]),
]
_ORDER = [k for _, _, items in SECTIONS for keys in items for k in keys]


def own_field(f: dict) -> dict:
    """Feld aus der Verwaltung in der Form der festen Felder"""
    return {**_field(f["key"], None, f["label"], "", f["hint"], long=f["type"] == "long"), **{k: f[k] for k in ("type", "group", "column", "filter", "optional")},
            "options": f["options"] if f["type"] in LISTS else [{"id": i, "label": label} for i, label in YES_NO] if f["type"] == "flag" else None, "short": f["label"], "own": True, "id": f.get("id", "")}


def limit(f: dict) -> int:
    return 200_000 if f["type"] in ("multi", "tests") else 10000 if f["long"] else 200


def load(own: list[dict]) -> None:
    """Eigene Felder aus der Verwaltung einfügen, die Reihenfolge folgt den Abschnitten. Stillgelegte fehlen überall, ihre Werte bleiben gespeichert."""
    global FIELDS, ALL_FIELDS, LIMITS
    FIELDS = sorted([*CORE, *(own_field(f) for f in own if not f["retired"])], key=lambda f: _ORDER.index(f["key"]) if f["key"] in _ORDER else len(_ORDER))
    ALL_FIELDS = FIELDS + CRITERIA_FIELDS
    LIMITS = {f["key"]: limit(f) for f in ALL_FIELDS} | {"docsi": 2000}


load([])

# D: Lösungsdesign. Den Buchstaben C gibt es im Wiki nicht.
CHAPTERS = [
    {"id": i, "group": group, "title": title, "original": original} for i, group, title, original in [
        ("A1", "KI-System", "Ist es ein KI-System?", "AI system identification"),
        ("A2", "KI-System", "Risikostufe nach EU AI Act", "EU AI Act risk level"),
        ("A3", "KI-System", "Risiken", "AI system risks"),
        ("A4", "KI-System", "GitHub-Repository", "AI system Github repository"),
        ("A5", "KI-System", "Einschränkung der Nutzung", "Intended use restriction"),
        ("B1", "Daten", "Umgang mit Daten", "Data handling documentation"),
        ("B2", "Daten", "Explorative Datenanalyse", "Explorative Data Analysis"),
        ("D1", "Lösungsdesign", "Prompts", "Prompts (GenAI instructions)"),
        ("D2", "Lösungsdesign", "Beschreibung der Ausgaben", "Output description"),
        ("D3", "Lösungsdesign", "Guardrails", "Guardrails"),
        ("D4", "Lösungsdesign", "Parameter und Konfiguration", "Parametrization and configuration"),
        ("E", "Bewertung", "Evaluation", "Evaluation"),
        ("Z", "Bewertung", "Performance", "Performance"),
    ]
]
# Vorlagen für leere Kapitel, aus dem OSF-Wiki übertragen. A1 füllt sich aus der Prüfung im Factsheet (criteria.report).
# Kapitel ohne Eintrag haben noch keine Vorlage.
TEMPLATES = {
    "A2": """Risikostufe:

Begründung:

Nutzungen, die zu einer höheren Risikostufe führen würden:
- """,
    "A3": """Die Risiken aus dem Katalog stehen im Abschnitt „Risiken“. Hier nur Risiken ergänzen, die im Katalog fehlen.

| Risiko-ID | Kategorie | Risiko |
|---|---|---|
| R1 |  |  |""",
    "A5": """Zulässige Nutzung:

Verbotene Nutzungen:

Bereiche außerhalb des Einsatzzwecks:

Folgen einer abweichenden Nutzung:

Pflichten der Nutzenden:""",
}
for _chapter in CHAPTERS:
    _chapter["template"] = TEMPLATES.get(_chapter["id"], "")
CHAPTER_IDS = {c["id"] for c in CHAPTERS}


def _date(field: dict, value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError(f"„{field['label']}“ braucht ein gültiges Datum.") from None


def tests(value: str) -> dict:
    """Tests einer Anwendung: {"w1": {"state": "bestanden", "date": "2026-12-30", "result": "…"}}"""
    return json.loads(value) if value else {}


INTERFACE = "schnittstelle"       # Herkunft eines Testergebnisses, ohne Angabe von Hand


def by_hand(value: str, before: str) -> str:
    """Eingaben aus dem Formular: Die Herkunft bestimmt der Server. Was unverändert ist, behält seine, alles andere ist von Hand."""
    try:
        sent, old = tests(value), tests(before)
        result = {k: {x: v[x] for x in ("state", "date", "result") if x in v} for k, v in sent.items()}
        for k, v in result.items():
            if old.get(k, {}).get("origin") and {**v, "result": v.get("result", "").strip(), "origin": old[k]["origin"]} == old[k]:
                v["origin"] = old[k]["origin"]
        return json.dumps(result, ensure_ascii=False)
    except (ValueError, AttributeError, TypeError):
        return value            # den Fehler meldet clean()


def _tests(field: dict, value: str) -> str:
    """Nur bekannte Testarten mit Ergebnis, in der Reihenfolge der Liste"""
    try:
        sent = {k: (v.get("state", ""), v.get("date", ""), v.get("result", "")) for k, v in tests(value).items()}
    except (ValueError, AttributeError):
        raise ValueError(f"„{field['label']}“ hat nicht das verlangte Format.") from None
    if sent.keys() - {o["id"] for o in field["options"]} or any(t[0] not in ("", *TEST_STATES) or not all(isinstance(x, str) for x in t) for t in sent.values()):
        raise ValueError(f"Ungültiger Wert für „{field['label']}“.")
    if any((day or text.strip()) and not state for state, day, text in sent.values()):
        raise ValueError(f"„{field['label']}“: Zu Datum und Ergebnis bitte auch den Stand wählen.")
    if any(len(t[2]) > MAX_RESULT for t in sent.values()):
        raise ValueError(f"„{field['label']}“: Ein Ergebnis hat höchstens {MAX_RESULT} Zeichen.")
    result = {o["id"]: {"state": sent[o["id"]][0], "date": _date(field, sent[o["id"]][1]) if sent[o["id"]][1] else "", "result": sent[o["id"]][2].strip(),
                        **({"origin": INTERFACE} if tests(value)[o["id"]].get("origin") == INTERFACE else {})} for o in field["options"] if sent.get(o["id"], ("",))[0]}
    return json.dumps(result, ensure_ascii=False) if result else ""


def _plain(field: dict, value: str) -> str:
    """Datum als JJJJ-MM-TT, Zahl mit Punkt. So lassen sich beide sortieren."""
    if field["type"] == "tests":
        return _tests(field, value)
    if field["type"] == "multi":
        sent = {v for v in value.split(",") if v}
        if sent - {o["id"] for o in field["options"]}:
            raise ValueError(f"Ungültiger Wert für „{field['label']}“.")
        return ",".join(o["id"] for o in field["options"] if o["id"] in sent)
    if field["type"] == "date" and value:
        return _date(field, value)
    if field["type"] == "number" and value:
        if not re.fullmatch(r"-?\d{1,15}([.,]\d{1,6})?", value):
            raise ValueError(f"„{field['label']}“ braucht eine Zahl, zum Beispiel 1200 oder 3,5.")
        return value.replace(",", ".")
    return value


def clean_value(f: dict, value: str, limit_: int) -> str:
    value = value.strip()
    if f["required"] and not value:
        raise ValueError(f"Bitte „{f['label']}“ ausfüllen.")
    if len(value) > limit_:
        raise ValueError(f"„{f['label']}“ ist zu lang (höchstens {limit_} Zeichen).")
    if value and f["options"] is not None and f["type"] not in ("multi", "tests") and value not in {o["id"] for o in f["options"]}:
        raise ValueError(f"Ungültiger Wert für „{f['label']}“.")
    return _plain(f, value)


def sections(readable) -> list[dict]:
    """Abschnitte mit den Angaben, von denen die Person etwas lesen darf. readable: Kennungen der lesbaren Felder"""
    found = [{"id": i, "title": title, "items": [kept for keys in items if (kept := [k for k in keys if k in readable])]} for i, title, items in SECTIONS]
    rest = [[f["key"]] for f in FIELDS if f["key"] in readable and f["key"] not in _ORDER]
    return [s for s in [*found, {"id": "weitere", "title": "Weitere Angaben", "items": rest}] if s["items"]]


def words(text: str) -> int:
    return len(text.split())


def check_words(values: dict, before: dict) -> None:
    """Grenze für Zweckfelder. Längere Texte von früher bleiben gültig, bis jemand sie ändert."""
    for f in FIELDS:
        text = values.get(f["key"], "")
        if f["words"] and text != before.get(f["key"], "") and words(text) > f["words"]:
            raise ValueError(f"„{f['label']}“ hat {words(text)} Wörter, möglich sind höchstens {f['words']}.")


def clean(values: dict) -> dict:
    """Vollständiger Datensatz: jedes Feld als Text, Unbekanntes und Ungültiges führt zu ValueError.
    eu_ai wird immer aus den Merkmalen berechnet, ein mitgeschickter Wert zählt nicht."""
    unknown = values.keys() - LIMITS.keys()
    if unknown:
        raise ValueError(f"Unbekannte Felder: {', '.join(sorted(unknown))}")
    result = {}
    for f in ALL_FIELDS:
        value = values.get(f["key"], "")
        result[f["key"]] = clean_value(f, value, LIMITS[f["key"]])
        # Nur Webadressen oder Pfade auf derselben Domain, sonst ließe sich über den Link Code ausführen (javascript:)
        if f["key"] == "docsi" and value.strip() and not re.match(r"https?://[^\s/]|/(?![/\\])", value.strip()):
            raise ValueError(f"„{f['label']}“ muss mit https://, http:// oder / beginnen.")
    if result.get("go_live") and result.get("end_of_life") and result["end_of_life"] < result["go_live"]:
        raise ValueError("Das End of Life liegt vor dem Go-live.")
    result["eu_ai"] = criteria.result(result)
    if result["risk"] and not has_risk(result):
        raise ValueError("Eine Risikostufe gibt es nur für KI-Systeme im Anwendungsbereich der KI-Verordnung. Bitte „Risikostufe“ auf offen stellen.")
    return result


def has_risk(values: dict) -> bool:
    """Ohne KI-System oder bei einem Bereichsausschluss entfällt die Risikostufe."""
    return values.get("eu_ai") != "nein" and values.get("exclusion", "") in ("", "keiner")


def _not_applicable(key: str, values: dict) -> bool:
    if key.startswith("exclusion"):
        return values.get("eu_ai") == "nein"
    return key in ("risk", "risk_reason") and not has_risk(values)


def missing(values: dict) -> str:
    """Text für fehlende SBOM und Testdaten: Bei eingekauften Systemen ist das kein eigenes Versäumnis."""
    return NOT_SUPPLIED if values.get("sourcing") == "eingekauft" else "fehlt"


def german(day: str) -> str:
    return f"{day[8:]}.{day[5:7]}.{day[:4]}"


def shown(field: dict, values: dict) -> str:
    """Wert so, wie ihn Menschen lesen: bei Auswahlfeldern die Bezeichnung, bei leeren Feldern "offen" oder "entfällt"."""
    value = values[field["key"]]
    if field["type"] == "date" and value:
        value = german(value)
    if field["type"] == "number":
        value = value.replace(".", ",")
    if field["type"] == "tests":
        names = {o["id"]: o["label"] for o in field["options"]}
        value = "; ".join(f"{names[k]}: {TEST_STATES[t['state']]}{f' ({german(t["date"])})' if t['date'] else ''}{'. ' + t['result'] if t['result'] else ''}{' [über die Schnittstelle]' if t.get('origin') else ''}" for k, t in tests(value).items())
    elif field["type"] == "multi":
        value = ", ".join(o["label"] for o in field["options"] if o["id"] in value.split(","))
    elif field["options"] is not None:
        value = next((o["label"] for o in field["options"] if o["id"] == value), "")
    return value or ("entfällt" if _not_applicable(field["key"], values) else "–" if field["optional"] else "offen")


def title(field: dict) -> str:
    return f"{field['number']}. {field['label']}" if field["number"] else field["label"]


def open_fields(values: dict) -> list[str]:
    return [f["key"] for f in FIELDS if f["key"] not in ("docsi", "source") and shown(f, values) == "offen"]
