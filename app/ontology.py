"""Ontologie: wie die Objekte des Datenmodells zusammenhängen, jede Beziehung mit Namen und Richtung.

Die Namen in CLASSES und in der letzten Spalte von RELATIONS stammen aus AIRO, der AI Risk Ontology (https://w3id.org/airo). Sie stehen nur da,
wo die Bedeutung passt. graph.py baut daraus den Graphen, den der Chat abfragt.
"""
CLASSES = {"system": "AISystem", "component": "AIComponent", "dataset": "Data", "source": "Data", "check": "Risk", "measure": "RiskControl", "vulnerability": "Vulnerability", "chapter": "Documentation"}

# von, nach, Anzahl bei von, Anzahl bei nach, Name der Beziehung, Name in AIRO
RELATIONS = [
    ("choice", "system", "0..1", "n", "ordnet ein", ""),
    ("criterion", "system", "7", "1", "prüft", ""),
    ("chapter", "system", "n", "1", "dokumentiert", ""),
    ("person", "system", "n", "n", "ist zugeordnet zu", ""),
    ("audit", "system", "n", "1", "protokolliert", ""),
    ("trail", "system", "n", "1", "hält jede Änderung fest an", ""),
    ("prompt", "criterion", "1", "n", "gibt die Anweisung für", ""),
    ("role", "person", "1", "n", "gibt Rechte an", ""),
    ("system", "dataset", "1", "n", "wird getestet oder trainiert mit", ""),
    ("system", "source", "n", "n", "nutzt", ""),
    ("system", "sbom", "1", "n", "ist beschrieben durch", ""),
    ("system", "check", "1", "n", "hat Risiko", "hasRisk"),
    ("system", "measure", "1", "n", "setzt um", "hasRiskControl"),
    ("system", "slide", "1", "1", "wird vorgestellt durch", ""),
    ("system", "material", "1", "n", "ist gezeigt in", ""),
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
