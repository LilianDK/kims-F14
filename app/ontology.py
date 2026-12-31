"""Ontologie: wie die Objekte des Datenmodells zusammenhängen, jede Beziehung mit Namen und Richtung.

Die Namen in CLASSES und in der letzten Spalte von RELATIONS stammen aus AIRO, der AI Risk Ontology (https://w3id.org/airo). Sie stehen nur da,
wo die Bedeutung passt. graph.py baut daraus den Graphen, den der Chat abfragt.
"""
CLASSES = {"system": "AISystem", "component": "AIComponent", "dataset": "Data", "source": "Data", "check": "Risk", "measure": "RiskControl", "vulnerability": "Vulnerability", "chapter": "Documentation", "dataset_doc": "Documentation", "report": "Documentation"}

# von, nach, Anzahl bei von, Anzahl bei nach, Name der Beziehung, Name in AIRO
RELATIONS = [
    ("choice", "system", "0..1", "n", "ordnet ein", ""),
    ("criterion", "system", "7", "1", "prüft", ""),
    ("chapter", "system", "n", "1", "dokumentiert", ""),
    ("person", "system", "n", "n", "ist zugeordnet zu", ""),
    ("audit", "system", "n", "1", "protokolliert", ""),
    ("trail", "system", "n", "1", "hält jede Änderung fest an", ""),
    ("prompt", "criterion", "1", "n", "gibt die Anweisung für", ""),
    ("prompt", "question", "n", "n", "steuert", ""),
    ("setting", "question", "n", "n", "steuert", ""),
    ("person", "question", "1", "n", "stellt", ""),
    ("role", "person", "1", "n", "gibt Rechte an", ""),
    ("system", "dataset", "1", "n", "wird getestet oder trainiert mit", ""),
    ("dataset_doc", "system", "n", "1", "dokumentiert", ""),
    ("report", "system", "n", "1", "dokumentiert", ""),
    ("system", "source", "n", "n", "nutzt", ""),
    ("system", "sbom", "1", "n", "ist beschrieben durch", ""),
    ("system", "check", "1", "n", "hat Risiko", "hasRisk"),
    ("system", "measure", "1", "n", "setzt um", "hasRiskControl"),
    ("system", "slide", "1", "1", "wird vorgestellt durch", ""),
    ("system", "material", "1", "n", "ist gezeigt in", ""),
    ("translation", "system", "n", "1", "übersetzt Texte von", ""),
    ("system", "requirement_check", "1", "n", "wird geprüft gegen", ""),
    ("system", "assessment", "1", "1", "ist bewertet durch", ""),
    ("sbom", "component", "1", "n", "enthält", "hasComponent"),
    ("component", "vulnerability", "n", "n", "hat Sicherheitslücke", "hasVulnerability"),
    ("check", "risk", "n", "1", "bewertet", ""),
    ("measure", "check", "n", "n", "mindert", "mitigatesRiskConcept"),
    ("measure", "requirement", "n", "n", "erfüllt", ""),
    ("requirement_check", "requirement", "n", "1", "belegt", ""),
    ("component", "check", "n", "n", "ist Ursache von", "isRiskSourceFor"),
    ("dataset", "check", "n", "n", "ist Ursache von", "isRiskSourceFor"),
    ("source", "check", "n", "n", "ist Ursache von", "isRiskSourceFor"),
]


def relations() -> list[dict]:
    return [dict(zip(("from", "to", "from_count", "to_count", "label", "airo"), r)) for r in RELATIONS]


# Englische Bezeichnungen: Beziehungen, dann je Objekt Titel und Beschreibung
LABELS = {"ordnet ein": "classifies", "prüft": "checks", "dokumentiert": "documents", "ist zugeordnet zu": "is assigned to", "protokolliert": "records", "gibt die Anweisung für": "gives the instruction for", "gibt Rechte an": "grants rights to",
          "hält jede Änderung fest an": "records every change to", "steuert": "controls", "stellt": "asks", "wird getestet oder trainiert mit": "is tested or trained with", "nutzt": "uses", "ist beschrieben durch": "is described by", "hat Risiko": "has risk", "setzt um": "implements",
          "wird vorgestellt durch": "is presented by", "ist gezeigt in": "is shown in", "übersetzt Texte von": "translates texts of", "wird geprüft gegen": "is checked against", "ist bewertet durch": "is rated by", "enthält": "contains", "hat Sicherheitslücke": "has vulnerability",
          "bewertet": "rates", "mindert": "mitigates", "erfüllt": "fulfils", "belegt": "gives evidence for", "ist Ursache von": "is a source of"}
ENGLISH = {
    "system": ("AI application", "Factsheet of an AI application or a purchased system. New fields are added here."),
    "choice": ("Selection value", "Values of the selection fields, for example department codes. Maintained in the administration."),
    "criterion": ("Element of Article 3(1)", "Check whether it is an AI system. Seven fixed elements."),
    "chapter": ("Documentation chapter", "Every save creates a new version."),
    "person": ("Person", "Comes from the portal. The assignment to applications matters for roles that only see assigned ones."),
    "audit": ("History entry", "Who changed what when. Remains after the application is deleted."),
    "trail": ("Change log entry", "Every change to every entry as a new version, in the log database. Can only be extended, not changed or deleted."),
    "prompt": ("Prompt", "Instructions for the AI, for checks, for help with filling in and for the chat. Every part has its own versions."),
    "setting": ("Setting", "Your own value for language model, text search, graph, chat or log. Without an entry the default applies. API keys are never stored here."),
    "question": ("Question to the chat", "Log for admins. Entries expire after the set period."),
    "role": ("Role", "Rights per field, view and action."),
    "dataset": ("Dataset", "Test dataset or the validation or training dataset belonging to it. Only information about it, no data."),
    "dataset_doc": ("Dataset documentation", "What docsi data reports about the documentation of a dataset. Part of the technical documentation, can only be changed there."),
    "report": ("Report", "Uploaded report on evaluation or performance."),
    "source": ("Data catalogue entry", "Data used by one or more AI applications. Only information about it, no data."),
    "sbom": ("SBOM", "Uploaded bill of materials, an application can have several."),
    "check": ("Risk check", "Whether a risk applies and how it is rated."),
    "measure": ("Measure", "What is done against risks. A measure can mitigate several risks of an application and fulfil requirements."),
    "assessment": ("VDE SPEC 90012 rating", "Level per indicator, basis of the management report."),
    "requirement_check": ("Requirement state", "Whether a requirement is met, per AI application or for the whole organisation."),
    "requirement": ("Requirement", "Requirement from Grundschutz++ (loaded from the BSI) or ISO/IEC 27001. Fixed."),
    "slide": ("Slide", "A part of the slide in the marketing material. Without its own text it follows the factsheet."),
    "material": ("Material", "Image, file or link in the marketing material."),
    "translation": ("Translation", "Version of a freely written text in the other language, German and English have equal rank. The text itself stays in its field as a person wrote it."),
    "component": ("Package", "Component from an SBOM. Equal packages connect applications in the package graph."),
    "vulnerability": ("Vulnerability", "Known vulnerability in a package, from OSV.dev, NVD and CISA or entered manually. The matching runs only inside KIMS."),
    "risk": ("Risk in the catalogue", "Macro risks are fixed, additional risks are maintained in the administration.")}
