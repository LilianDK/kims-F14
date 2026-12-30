"""Bewertung der Vertrauenswürdigkeit nach VDE SPEC 90012 V1.0 (en), Entwurf vom 25.04.2022, mit dem VCIO-Modell.

Werte (Values) > Kriterien (Criteria) > Indikatoren (Indicators), je Indikator eine Stufe von A (am besten) bis G.
Die Kurztexte sind eigene Formulierungen. Was eine Stufe verlangt (Observable), steht in der Spezifikation selbst (SOURCE).

Zusammenfassen nach Abschnitt 5 der Spezifikation:
  1. Positiver Anker auf A: Kriterium A. Negative Anker sind in den Tabellen der Spezifikation nirgends markiert.
  2. Sonst Durchschnitt der Punkte (A=0 … G=6) aller anwendbaren Indikatoren, aufgerundet.
  3. Der Wert ist der ebenso gebildete Durchschnitt seiner Kriterien, alle gleich gewichtet.
Eigene Festlegung: Solange ein anwendbarer Indikator fehlt, bleibt das Ergebnis leer statt geschätzt.
"""
import math

LEVELS = "ABCDEFG"
NOT_APPLICABLE = "-"
MAX_NOTE = 2000
SOURCE = {"title": "VDE SPEC 90012 V1.0 (en)", "url": "https://vde.com/resource/blob/2337818/a24b13db01773747e6b7bba4ce20ea60/"
          "vcio-based-description-of-systems-for-ai-trustworthiness-characterisationvde-spec-90012-v1-0--en--data.pdf"}

HIC, HITL, HOTL = ("Entfällt, wenn {}.".format(x) for x in (
    "kein Mensch die Steuerung hat (Human in Command)", "kein Mensch in jede Entscheidung eingebunden ist (Human in the Loop)",
    "kein Mensch den Betrieb überwacht (Human on the Loop)"))
SKIP = "Kann entfallen, wenn nicht anwendbar."

# (Kürzel, Wert, [(Kürzel, Kriterium, [(Kürzel, Indikator, Hinweis zum Entfallen)])])
_MODEL = [
    ("T", "Transparenz", [
        ("T1", "Dokumentation der Datensätze", [
            ("T1.1", "Herkunft der Daten ist dokumentiert", ""), ("T1.2", "Eigenschaften der Datensätze sind untersucht und dokumentiert", "")]),
        ("T2", "Dokumentation der Funktionsweise", [
            ("T2.1", "Eigenschaften des KI-Systems sind dokumentiert", ""), ("T2.2", "Eigenschaften der KI-Anwendung sind dokumentiert", "")]),
        ("T3", "Verständlichkeit", [
            ("T3.1", "Für den Zweck wurde ein möglichst verständliches Modell gewählt", ""),
            ("T3.2", "Ergebnisse lassen sich erklären, und das ist dokumentiert", ""),
            ("T3.3", "Die Oberfläche informiert Nutzende über Ergebnis und Funktionsweise", ""),
            ("T3.4", "Betroffene bekommen Ergebnisse erklärt", "")]),
        ("T4", "Zugänglichkeit", [
            ("T4.1", "Zugang zu KI-System und Anwendung", ""), ("T4.2", "Zugang zu den Datensätzen", ""),
            ("T4.3", "Zugang zur Dokumentation von System und Daten", ""), ("T4.4", "Einsicht, welche Merkmale als Eingabe dienen", "")])]),
    ("A", "Verantwortlichkeit", [
        ("A1", "Prozesse im Lebenszyklus", [
            ("A1.1", "Erhebung und Verwaltung der Daten wird protokolliert", ""), ("A1.2", "Entwicklung und Training werden protokolliert", ""),
            ("A1.3", "Zusammensetzung des Systems ist nachvollziehbar", ""), ("A1.4", "Lernende Systeme werden im Betrieb überwacht", "")]),
        ("A2", "Haftung der Organisation", [
            ("A2.1", "Es gibt einen festgelegten Weg für Rückmeldungen", ""), ("A2.2", "Der Rückmeldeweg ist leicht erreichbar", "")]),
        ("A3", "Menschliche Aufsicht", [
            ("A3.1", "Nötige Fachkenntnis der Nutzenden ist festgelegt", HIC), ("A3.2", "Aufwand, das System zu verstehen und zu bedienen", HIC),
            ("A3.3", "Schutz vor ungewollter Beeinflussung menschlicher Entscheidungen", HITL),
            ("A3.4", "Übernahme durch einen Menschen ist vorgesehen und getestet", HITL),
            ("A3.5", "Entscheidungsparameter sind einsehbar und nachträglich änderbar", HOTL)])]),
    ("P", "Privatsphäre", [
        ("P1", "Verarbeitung von Daten", [("P1.1", "Die Organisation hält die DSGVO ein", "")]),
        ("P2", "Schutz personenbezogener Daten", [
            ("P2.1", "Grad der Anonymität der Daten", ""), ("P2.2", "Personenbezogene Daten lassen sich nicht aus dem KI-System gewinnen", ""),
            ("P2.3", "Schutz vor Angriffen, die auf die Daten schließen lassen", "")]),
        ("P3", "Einwilligung und Einfluss der Betroffenen", [
            ("P3.1", "Die Datenschutz-Folgenabschätzung ist Teil der Einwilligung", ""),
            ("P3.2", "Betroffene können die Folgenabschätzung einsehen", SKIP), ("P3.3", "Betroffene können ihre Daten einsehen und berichtigen", SKIP),
            ("P3.4", "Die Einwilligung ist auf unterschwellige Beeinflussung geprüft", SKIP)])]),
    ("F", "Fairness", [
        ("F1", "Fairness in der Entwicklung", [
            ("F1.1", "Alle Betroffenen sind berücksichtigt", ""), ("F1.2", "Zielgruppen sind festgelegt und begründet", ""),
            ("F1.3", "Benachteiligte Gruppen und ihre Risiken sind ermittelt", ""), ("F1.4", "Es gibt eine verbindliche Definition von Fairness", ""),
            ("F1.5", "Fairness wird gemessen", ""), ("F1.6", "Daten sind auf schädliche Verzerrungen untersucht", ""),
            ("F1.7", "Zielkonflikte bei der Fairness sind benannt und begründet", "")]),
        ("F2", "Arbeits- und Lieferkettenbedingungen", [
            ("F2.1", "Arbeitsbedingungen externer Kräfte beim Kennzeichnen der Daten sind geprüft", "Entfällt, wenn niemand Externes beteiligt ist."),
            ("F2.2", "Lieferkette wird auf Arbeitsbedingungen und Rechtsverstöße überwacht", "")]),
        ("F3", "Ökologisch nachhaltige Entwicklung", [
            ("F3.1", "Anteil erneuerbarer Energie in den Rechenzentren", ""), ("F3.2", "Bericht zum Energieverbrauch des Trainings", ""),
            ("F3.3", "Umgang mit Elektroschrott", "")])]),
    ("R", "Zuverlässigkeit", [
        ("R1", "Robustheit durch Entwurf", [
            ("R1.1", "Einsatzbereich und Verwendungszweck sind festgelegt und dokumentiert", ""),
            ("R1.2", "Qualität und Menge der Daten passen zum Zweck", ""), ("R1.3", "Die Qualität der Entwicklung ist gesichert", ""),
            ("R1.4", "Robust gegen veränderte Umgebung und Ausreißer", ""), ("R1.5", "Risiken sind bewertet und Schäden eingestuft", ""),
            ("R1.6", "Schutz vor Angriffen über den ganzen Lebenszyklus", ""),
            ("R1.7", "Dauer von Sicherheitsupdates ist bekannt gegeben", ""), ("R1.8", "Technische Dokumentation und angewandte Normen liegen vor", "")]),
        ("R2", "Robustheit im Betrieb", [
            ("R2.1", "Betrieb hält Änderungen im Einsatzbereich stand", ""), ("R2.2", "Es gibt eine Strategie für Ausfälle", "")])]),
]
MODEL = [{"id": v, "title": vt, "criteria": [{"id": c, "title": ct, "indicators": [{"id": i, "title": it, "skip": s} for i, it, s in indicators]}
                                             for c, ct, indicators in criteria]} for v, vt, criteria in _MODEL]
POSITIVE_ANCHORS = {"P2.1"}
INDICATORS = {i["id"]: i for v in MODEL for c in v["criteria"] for i in c["indicators"]}


def clean(ratings: dict) -> dict:
    """{"T1.1": {"level": "B", "note": "…"}}, leere Einträge fallen weg. Ungültiges führt zu ValueError."""
    result = {}
    for key, rating in ratings.items():
        if key not in INDICATORS:
            raise ValueError(f"Den Indikator {key} gibt es nicht.")
        level, note = rating.get("level", ""), rating.get("note", "").strip()
        if level not in ("", NOT_APPLICABLE, *LEVELS):
            raise ValueError(f"Ungültige Stufe bei {key}.")
        if level == NOT_APPLICABLE and not INDICATORS[key]["skip"]:
            raise ValueError(f"{key} darf nach der Spezifikation nicht entfallen.")
        if len(note) > MAX_NOTE:
            raise ValueError(f"Der Nachweis bei {key} ist zu lang (höchstens {MAX_NOTE} Zeichen).")
        if level or note:
            result[key] = {"level": level, "note": note}
    return result


def _average(levels: list[str]) -> str:
    return LEVELS[math.ceil(sum(map(LEVELS.index, levels)) / len(levels))]


def _criterion(criterion: dict, ratings: dict) -> dict:
    levels = {i["id"]: ratings.get(i["id"], {}).get("level", "") for i in criterion["indicators"]}
    used = {k: v for k, v in levels.items() if v != NOT_APPLICABLE}
    if not used:
        level = NOT_APPLICABLE
    elif any(used.get(k) == "A" for k in POSITIVE_ANCHORS):
        level = "A"
    else:
        level = _average(list(used.values())) if all(used.values()) else ""
    return {"level": level, "done": sum(bool(v) for v in levels.values()), "total": len(levels)}


def summary(ratings: dict) -> dict:
    """{"values": {"T": {level, done, total}}, "criteria": {"T1": …}, "done", "total"}. level "" = nicht vollständig bewertet."""
    criteria = {c["id"]: _criterion(c, ratings) for v in MODEL for c in v["criteria"]}
    values = {}
    for v in MODEL:
        parts = [criteria[c["id"]] for c in v["criteria"]]
        used = [p["level"] for p in parts if p["level"] != NOT_APPLICABLE]
        level = NOT_APPLICABLE if not used else _average(used) if all(used) else ""
        values[v["id"]] = {"level": level, "done": sum(p["done"] for p in parts), "total": sum(p["total"] for p in parts)}
    return {"values": values, "criteria": criteria, "done": sum(v["done"] for v in values.values()), "total": len(INDICATORS)}
