"""Risikokatalog in drei Gruppen: Je KI-Anwendung wird geprüft, welche Risiken zutreffen.

"Macro Risks" sind die 21 Risiken in 6 Kategorien aus dem OSF-Wiki (Seite gx842). "MITRE Risks" und "Additional Risks" sind
angelegt und noch leer. Neue Risiken kommen in _CATALOG unter ihre Gruppe, jede Kennung gibt es nur einmal.

Kennung, Kategorie und Titel stammen aus dem Wiki. Der dortige Text ist auf ein Forschungswerkzeug zugeschnitten und steht nicht
hier, die deutsche Fassung ist ein eigener, ungeprüfter Vorschlag für beliebige KI-Anwendungen.
"""
MAX_NOTE = 2000
STATES = {"ja": "trifft zu", "nein": "trifft nicht zu"}
GROUPS = [{"id": "macro", "title": "Macro Risks", "source": {"title": "OSF-Projekt jrxyn, Risikoliste", "url": ""}},
          {"id": "mitre", "title": "MITRE Risks", "source": None},
          {"id": "additional", "title": "Additional Risks", "source": None}]

# Gruppe: (Kategorie, [(Kennung, Titel, Vorschlag für eine allgemeine Fassung)])
_CATALOG = {"macro": [
    ("Legal and Regulatory AI Risks", [
        ("LR-01", "Accountability for interpretations",
         "Fließt ein KI-Ergebnis in eine Entscheidung oder Veröffentlichung ein, ist unklar, wer für Fehler verantwortlich ist: Nutzende, Betreiber oder Modellanbieter."),
        ("LR-02", "Copyright & licensing",
         "Verarbeitete Inhalte können geschützt sein. Die Übergabe an ein KI-Modell wirft Fragen zu Rechten und Weiterverwendung auf."),
        ("LR-03", "Data protection (GDPR)",
         "Eingaben können personenbezogene oder besonders schützenswerte Daten enthalten. Bei Modellen von Dritten kommen Pflichten zu Rechtsgrundlage und Übermittlung in andere Länder hinzu."),
        ("LR-04", "Research-ethics / IRB compliance",
         "Die Nutzung muss zu internen Freigaben und Ethikvorgaben passen und zu Regeln, die sich noch ändern, zum Beispiel den Transparenzpflichten der KI-Verordnung."),
    ]),
    ("Economic AI Risks", [
        ("EC-01", "Displacement of coding labor",
         "Die Automatisierung kann Aufgaben ersetzen und den Bedarf an Beschäftigten senken, die sie bisher erledigen."),
        ("EC-02", "Cost & vendor dependency",
         "Bezahlte KI-Dienste verursachen laufende Kosten und Abhängigkeit vom Anbieter. Ändern sich Preis oder Zugang, lassen sich frühere Ergebnisse womöglich nicht mehr nachstellen."),
        ("EC-03", "Uneven access",
         "Wer mehr Mittel hat, gewinnt durch KI einen Vorsprung. Unterschiede zwischen Teams oder Organisationen wachsen."),
    ]),
    ("Social AI Risks", [
        ("SO-01", "Acceptance gap in academia",
         "Fachleute, Kundschaft oder Prüfende misstrauen Ergebnissen, die mit KI entstanden sind, oder lehnen sie ab."),
        ("SO-02", "Methodological divide",
         "In der Organisation entstehen Lager: Die einen arbeiten mit KI, die anderen halten das für unzulässig."),
        ("SO-03", "Deskilling",
         "Wer sich zu sehr auf die KI verlässt, verlernt mit der Zeit eigene fachliche Fähigkeiten."),
    ]),
    ("Ethical AI Risks", [
        ("ET-01", "Statistical / representational bias",
         "Das Modell kann Inhalte zu bestimmten Gruppen, Kulturen oder Zusammenhängen systematisch falsch behandeln und so Diskriminierung in die Ergebnisse tragen."),
        ("ET-02", "Lacking human qualities in value judgement",
         "Das Modell urteilt selbstsicher, obwohl ihm Lebenserfahrung, kulturelles Verständnis und Selbstreflexion fehlen."),
        ("ET-03", "Consent & dignity",
         "Daten über Menschen, besonders über schutzbedürftige, werden ausgewertet, ohne dass sie davon wissen."),
        ("ET-04", "False objectivity",
         "KI-Ergebnisse wirken verlässlicher und neutraler, als sie sind."),
    ]),
    ("Information, Communication AI Risks", [
        ("IC-01", "Persuasive but unfounded justifications",
         "Begründungen der KI klingen überzeugend, können aber nachträglich konstruiert sein und Nutzende unbemerkt lenken."),
        ("IC-02", "Codebook framing effects",
         "Vorgaben wie Prompts, Kategorien oder Vorlagen bestimmen, was das Modell findet, und können ein erwünschtes Ergebnis erzeugen."),
        ("IC-03", "Propagation of misinterpretation",
         "Fehlerhafte Ergebnisse werden weiterverwendet und gelten irgendwann als gesichertes Wissen."),
    ]),
    ("Technology, Data, and Analytical AI Risks", [
        ("TD-01", "Data deficiency / quality",
         "Schlechte oder mehrdeutige Eingaben und Lücken in den Trainingsdaten führen zu unzuverlässigen oder erfundenen Ergebnissen."),
        ("TD-02", "Reproducibility instability",
         "Dieselbe Eingabe kann zu verschiedenen Ergebnissen führen, weil das Modell nicht deterministisch arbeitet oder unbemerkt aktualisiert wird."),
        ("TD-03", "Unforeseen behavior",
         "Das Modell erfindet Angaben, die in der Eingabe nicht stehen, oder deutet zu viel hinein."),
        ("TD-04", "Opacity",
         "Trotz mitgelieferter Erklärung lässt sich kaum prüfen, warum ein bestimmtes Ergebnis entstanden ist."),
    ]),
], "mitre": [], "additional": []}
CATALOG = [{"group": group["id"], "title": category, "risks": [{"id": i, "title": t, "text": text} for i, t, text in entries]}
           for group in GROUPS for category, entries in _CATALOG[group["id"]]]
RISKS = {r["id"]: r for c in CATALOG for r in c["risks"]}


def clean(checks: dict) -> dict:
    """{"LR-01": {"state": "ja", "note": "…"}}, leere Einträge fallen weg. Ungültiges führt zu ValueError."""
    result = {}
    for key, check in checks.items():
        if key not in RISKS:
            raise ValueError(f"Das Risiko {key} gibt es nicht.")
        state, note = check.get("state", ""), check.get("note", "").strip()
        if state and state not in STATES:
            raise ValueError(f"Ungültige Angabe bei {key}.")
        if len(note) > MAX_NOTE:
            raise ValueError(f"Die Begründung bei {key} ist zu lang (höchstens {MAX_NOTE} Zeichen).")
        if state or note:
            result[key] = {"state": state, "note": note}
    return result


def summary(checks: dict) -> dict:
    return {"applies": [k for k in RISKS if checks.get(k, {}).get("state") == "ja"],
            "done": sum(bool(c["state"]) for c in checks.values()), "total": len(RISKS)}
