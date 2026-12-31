"""Sprache der Oberfläche, je Anfrage aus dem Cookie. Texte stehen als Paar an Ort und Stelle: tr("Risiken", "Risks")."""
from contextvars import ContextVar

COOKIE, LANGUAGES = "kims_lang", ("de", "en")
_now: ContextVar[str] = ContextVar("lang", default="de")


def use(value: str | None) -> None:
    _now.set(value if value in LANGUAGES else "de")


def current() -> str:
    return _now.get()


def tr(de: str, en: str) -> str:
    return en if _now.get() == "en" else de


# Feste Bezeichnungen, die in mehreren Modulen stehen, zum Beispiel Stände und Stufen. Eigene Werte aus der Verwaltung bleiben, wie sie sind.
WORDS = {
    "KI-Anwendung": "AI application", "KI-Anwendungen": "AI applications", "Abteilung": "Department", "Sicherheitslücke": "Vulnerability", "Datenkatalog": "Data catalogue", "Datensatz": "Dataset", "Maßnahme": "Measure", "Risiko": "Risk",
    "Paket": "Package", "Vorgabe": "Requirement", "SBOM vorhanden": "SBOM available", "Testdatensatz vorhanden": "Test dataset available", "Factsheet geprüft": "Factsheet reviewed",
    "KI-Modell": "AI model", "Container-Image": "Container image", "Betriebssystem": "Operating system", "Sonstiges": "Other",
    "gehört zu": "belongs to", "nutzt": "uses", "enthält": "contains", "hat Sicherheitslücke": "has vulnerability", "setzt um": "implements", "mindert": "mitigates", "hat Risiko": "has risk", "ist Ursache von": "is a source of", "wird geprüft gegen": "is checked against",
    "offen": "open", "in Arbeit": "in progress", "umgesetzt": "done", "verworfen": "rejected", "erfüllt": "met", "teilweise erfüllt": "partly met", "nicht erfüllt": "not met", "nicht anwendbar": "not applicable",
    "kritisch": "critical", "hoch": "high", "mittel": "medium", "gering": "low", "ohne Angabe": "not stated", "Niedrig": "Low", "Mittel": "Medium", "Hoch": "High", "Sehr hoch": "Very high", "ausgenutzt": "exploited",
    "fehlt": "missing", "vom Anbieter nicht bereitgestellt": "not provided by the vendor", "entfällt": "not applicable", "Ja": "Yes", "Nein": "No", "ja": "yes", "nein": "no",
    "Name der KI-Anwendung": "Name of the AI application", "Herkunft": "Origin", "Eigenentwicklung": "Developed in-house", "Eingekauft": "Purchased", "Anbieter": "Provider", "Version": "Version", "Dokumentation in docsi": "Documentation in docsi",
    "Grundlage der Angaben": "Source of the information", "Zweck: Anwendungsbereich": "Purpose: domain", "Zweck: Ziel": "Purpose: goal", "Zweck: Fähigkeit": "Purpose: capability", "Vorhersehbare Fehlanwendung": "Foreseeable misuse",
    "Beteiligte und Betroffene": "Stakeholders and affected persons", "KI-System nach KI-Verordnung": "AI system under the AI Act", "Bereichsausschluss (Art. 2)": "Exclusion from scope (Art. 2)", "Begründung Bereichsausschluss": "Reason for the exclusion",
    "Sicherheitsbauteil": "Safety component", "Begründung Sicherheitsbauteil": "Reason for the safety component", "Risikostufe": "Risk level", "Verboten (Art. 5)": "Prohibited (Art. 5)", "Hochrisiko": "High-risk", "Begrenzt (Transparenz, Art. 50)": "Limited (transparency, Art. 50)", "Minimal": "Minimal",
    "Begründung Risikostufe": "Reason for the risk level", "KI-System nach ISO/IEC 22989": "AI system under ISO/IEC 22989", "Begründung ISO/IEC 22989": "Reason for ISO/IEC 22989", "Eingesetzt in EU-Staaten": "Deployed in EU member states", "Zertifizierung": "Certification", "Status": "Status"}


def word(de: str) -> str:
    """Feste Bezeichnung in der Sprache der Anfrage, Unbekanntes unverändert"""
    return WORDS.get(de, de) if _now.get() == "en" else de
