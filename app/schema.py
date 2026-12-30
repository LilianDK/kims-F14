"""Datenmodell: das "AI system factsheet" mit 12 Feldern und die Kapitel der Dokumentation.

Beides folgt dem OSF-Wiki von Lilian (Projekt jrxyn, Seiten [A] bis [Z]). Oberfläche, Prüfung und Export lesen nur
diese Datei. `original` ist die Bezeichnung im Wiki. Leere Felder gelten als offen.
"""
import re

import criteria

RISK_LEVELS = [("verboten", "Verboten (Art. 5)"), ("hoch", "Hochrisiko"), ("begrenzt", "Begrenzt (Transparenz, Art. 50)"),
               ("minimal", "Minimal")]
YES_NO = [("nein", "Nein"), ("ja", "Ja")]


def _field(key, number, label, original, hint="", options=None, long=False, required=False, default=""):
    return {"key": key, "number": number, "label": label, "original": original, "hint": hint, "long": long, "required": required, "default": default,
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
NOT_SUPPLIED = "vom Anbieter nicht bereitgestellt"

# Felder mit Nummer: Factsheet aus dem OSF-Wiki. Felder ohne Nummer: Ergänzungen für Zählweise, docsi und Quelle.
# Feld 4 und 5 bestehen aus Auswahl und Begründung und teilen sich eine Nummer
FIELDS = [
    _field("name", 1, "Name der KI-Anwendung", "Name of the AI resource", required=True),
    _field("sourcing", None, "Herkunft", "", "Bei eingekauften Systemen ist der Hersteller Anbieter und die eigene Organisation in der Regel Betreiber (Art. 3 Nr. 4).", options=SOURCING),
    _field("provider", 2, "Anbieter", "Provider name", "Wer entwickelt oder vertreibt die Anwendung (Art. 3 Nr. 3)?", long=True),
    _field("version", 3, "Version", "Version"),
    _field("safety", 4, "Sicherheitsbauteil", "Safety component (yes/no)", "Art. 3 Nr. 14 der KI-Verordnung", options=YES_NO),
    _field("safety_reason", 4, "Begründung Sicherheitsbauteil", "Safety component (yes/no)", long=True),
    _field("eu_ai", None, "KI-System nach KI-Verordnung", "Regulation (EU) 2024/1689, Art. 3(1)",
           "Ergibt sich aus den Merkmalen nach Art. 3 Nr. 1.", options=YES_NO),
    _field("exclusion", None, "Bereichsausschluss (Art. 2)", "Regulation (EU) 2024/1689, Art. 2",
           "Abs. 3 gilt nur bei ausschließlicher Verwendung für diese Zwecke. Abs. 4 verlangt angemessene Garantien für die Grundrechte. "
           "Abs. 8 gilt nicht für Tests unter Realbedingungen. Abs. 12 gilt nicht bei Hochrisiko, Art. 5 und Art. 50.", options=EXCLUSIONS),
    _field("exclusion_reason", None, "Begründung Bereichsausschluss", "", long=True),
    _field("iso", None, "KI-System nach ISO/IEC 22989", "ISO/IEC 22989:2022, 3.1.4",
           "Technisches System, das für von Menschen gesetzte Ziele Ausgaben wie Inhalte, Vorhersagen, Empfehlungen oder Entscheidungen erzeugt. "
           "Anders als die KI-Verordnung verlangt die Definition keine Autonomie und kein Ableiten.", options=YES_NO, default="ja"),
    _field("iso_reason", None, "Begründung ISO/IEC 22989", "", long=True),
    _field("risk", 5, "Risikostufe", "EU AI Act risk level", "Nur für KI-Systeme im Anwendungsbereich der KI-Verordnung, sonst leer lassen.", options=RISK_LEVELS),
    _field("risk_reason", 5, "Begründung Risikostufe", "EU AI Act risk level", long=True),
    _field("domain", 6, "Zweck: Anwendungsbereich", "Intended purpose — application domain", long=True),
    _field("goal", 7, "Zweck: Ziel", "Intended purpose — goal", long=True),
    _field("capability", 8, "Zweck: Fähigkeit", "Intended purpose — capability", "Was geht hinein, was kommt heraus?", long=True),
    _field("stakeholder", 9, "Beteiligte und Betroffene", "Stakeholder", long=True),
    _field("misuse", 10, "Vorhersehbare Fehlanwendung", "Foreseeable misuse", long=True),
    _field("states", 11, "Eingesetzt in EU-Staaten", "Deployed EU Member States (list)", "Zum Beispiel: Deutschland, Österreich"),
    _field("certification", 12, "Zertifizierung", "Certification information", long=True),
    _field("docsi", None, "Dokumentation in docsi", "",
           "Adresse des Buchs aus der Adresszeile kopieren. docsi öffnet das zuletzt gewählte Projekt, dort muss das Buch liegen."),
    _field("source", None, "Grundlage der Angaben", "", "Zum Beispiel Repository, Gespräch, Dokument", long=True),
]
# Merkmale nach Art. 3 Nr. 1, stehen im Factsheet aufklappbar unter eu_ai. In Liste und Excel-Hauptblatt steht nur das Ergebnis
CRITERIA_FIELDS = [f for c in criteria.CRITERIA for f in (
    _field(c["id"], None, c["title"], c["wording"], options=criteria.STATES),
    _field(f"{c['id']}_reason", None, f"Begründung {c['title']}", c["wording"], long=True))]
ALL_FIELDS = FIELDS + CRITERIA_FIELDS
# Zählweisen der Statistik: gezählt wird, wer in jedem genannten Feld einen der Werte hat ("" = offen). Weitere einfach ergänzen.
COUNTINGS = [
    {"id": "alle", "label": "Alle Anwendungen", "where": {}},
    {"id": "ki-vo", "label": "KI-Systeme nach KI-Verordnung", "where": {"eu_ai": ["ja"], "exclusion": ["keiner", ""]}},
    {"id": "iso", "label": "KI-Systeme nach ISO/IEC 22989", "where": {"iso": ["ja"]}},
]
LIMITS = {f["key"]: 10000 if f["long"] else 200 for f in ALL_FIELDS}
LIMITS["docsi"] = 2000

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


def clean(values: dict) -> dict:
    """Vollständiger Datensatz: jedes Feld als Text, Unbekanntes und Ungültiges führt zu ValueError.
    eu_ai wird immer aus den Merkmalen berechnet, ein mitgeschickter Wert zählt nicht."""
    unknown = values.keys() - LIMITS.keys()
    if unknown:
        raise ValueError(f"Unbekannte Felder: {', '.join(sorted(unknown))}")
    result = {}
    for f in ALL_FIELDS:
        value = values.get(f["key"], "").strip()
        if f["required"] and not value:
            raise ValueError(f"Bitte „{f['label']}“ ausfüllen.")
        if len(value) > LIMITS[f["key"]]:
            raise ValueError(f"„{f['label']}“ ist zu lang (höchstens {LIMITS[f['key']]} Zeichen).")
        # Nur Webadressen oder Pfade auf derselben Domain, sonst ließe sich über den Link Code ausführen (javascript:)
        if f["key"] == "docsi" and value and not re.match(r"https?://[^\s/]|/(?![/\\])", value):
            raise ValueError(f"„{f['label']}“ muss mit https://, http:// oder / beginnen.")
        if value and f["options"] and value not in {o["id"] for o in f["options"]}:
            raise ValueError(f"Ungültiger Wert für „{f['label']}“.")
        result[f["key"]] = value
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


def shown(field: dict, values: dict) -> str:
    """Wert so, wie ihn Menschen lesen: bei Auswahlfeldern die Bezeichnung, bei leeren Feldern "offen" oder "entfällt"."""
    value = values[field["key"]]
    if field["options"]:
        value = next((o["label"] for o in field["options"] if o["id"] == value), "")
    return value or ("entfällt" if _not_applicable(field["key"], values) else "offen")


def title(field: dict) -> str:
    return f"{field['number']}. {field['label']}" if field["number"] else field["label"]


def open_fields(values: dict) -> list[str]:
    return [f["key"] for f in FIELDS if f["key"] not in ("docsi", "source") and shown(f, values) == "offen"]
