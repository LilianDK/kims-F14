"""Risikokatalog in drei Gruppen und Bewertung für die Risikomatrix.

"Macro Risks" sind 21 Risiken in 6 Kategorien aus dem OSF-Wiki (Projekt jrxyn), "MITRE Risks" ist noch leer. Beide stehen fest in
_CATALOG. Kennung, Kategorie und Titel stammen aus dem Wiki. Der dortige Text ist auf ein Forschungswerkzeug zugeschnitten und steht
nicht hier, die deutsche Fassung ist ein eigener, ungeprüfter Vorschlag. "Additional Risks" pflegt die Verwaltung, sie liegen in der Datenbank.

Zu jedem zutreffenden Risiko gehören Wahrscheinlichkeit und Auswirkung von 1 bis 5, beide Werte nach den Maßnahmen und die Ursachen
(causes.py). Die Maßnahmen selbst sind eigene Einträge (measures.py).
Wahrscheinlichkeit mal Auswirkung ergibt die Stufe. Sie hat nichts mit der Risikostufe nach KI-Verordnung zu tun.
"""
import json
import re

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
FIXED = [{"group": group["id"], "title": category, "risks": [{"id": i, "title": t, "text": text, "retired": False} for i, t, text in entries]}
         for group in GROUPS for category, entries in _CATALOG[group["id"]]]

# ---------- Bewertung ----------
LIKELIHOOD = ["sehr unwahrscheinlich", "unwahrscheinlich", "möglich", "wahrscheinlich", "sehr wahrscheinlich"]
IMPACT = ["unbedeutend", "gering", "mittel", "hoch", "sehr hoch"]
LEVELS = [("niedrig", "Niedrig"), ("mittel", "Mittel"), ("hoch", "Hoch"), ("sehr-hoch", "Sehr hoch")]
DEFAULT_FROM = [5, 10, 15]                          # ab diesem Wert mittel, hoch, sehr hoch. Vorschlag, in der Verwaltung änderbar
BEFORE, AFTER = ("likelihood", "impact"), ("likelihood_after", "impact_after")
RATING = (*BEFORE, *AFTER)


def score(check: dict, pair: tuple[str, str]) -> int | None:
    """Wahrscheinlichkeit mal Auswirkung, ohne beide Angaben None statt geschätzt"""
    a, b = (check.get(k) for k in pair)
    return a * b if a and b else None


def level(value: int, starts: list[int]) -> str:
    return LEVELS[sum(value >= start for start in starts)][0]


def clean(checks: dict, known: set[str], causes: set[str] = frozenset()) -> dict:
    """{"LR-01": {"state": "ja", "note": "…", "likelihood": 4, …}}, leere Einträge fallen weg. Ungültiges führt zu ValueError.
    Bewertet wird nur, was zutrifft. causes: Verweise, die bei dieser Anwendung als Ursache möglich sind."""
    result = {}
    for key, check in checks.items():
        if key not in known:
            raise ValueError(f"Das Risiko {key} gibt es nicht oder nicht mehr.")
        state, note, linked = check.get("state", ""), check.get("note", "").strip(), list(dict.fromkeys(check.get("causes") or []))
        if state and state not in STATES:
            raise ValueError(f"Ungültige Angabe bei {key}.")
        if len(note) > MAX_NOTE:
            raise ValueError(f"Der Text bei {key} ist zu lang (höchstens {MAX_NOTE} Zeichen).")
        if set(linked) - causes:
            raise ValueError(f"Unbekannte Ursache bei {key}. Möglich sind Modelle und Pakete aus der SBOM, Datensätze und Einträge im Datenkatalog dieser Anwendung.")
        rating = {k: check.get(k) or 0 for k in RATING}
        if any(v not in range(6) for v in rating.values()):
            raise ValueError(f"Bewertung bei {key} bitte von 1 bis 5.")
        entry = {"state": state, "note": note}
        if state == "ja":
            entry |= {k: v for k, v in {**rating, "causes": linked}.items() if v}
        if state or entry["note"]:
            result[key] = entry
    return result


def describe(check: dict) -> str:
    """Kurzform für den Verlauf"""
    values = [score(check, pair) for pair in (BEFORE, AFTER)]
    return (check.get("state") or "offen") + (f" (Wert {values[0]})" if values[0] else "") + (f" (nach Maßnahme {values[1]})" if values[1] else "")


def summary(checks: dict, catalog: list[dict]) -> dict:
    everything = [r for c in catalog for r in c["risks"]]
    active = {r["id"] for r in everything if not r["retired"]}
    applies = [r["id"] for r in everything if checks.get(r["id"], {}).get("state") == "ja"]
    return {"applies": applies, "ratings": {i: {k: checks[i][k] for k in RATING if checks[i].get(k)} for i in applies},
            "done": sum(bool(c["state"]) for k, c in checks.items() if k in active), "total": len(active)}


# ---------- Additional Risks und Schwellen, gepflegt in der Verwaltung ----------
TABLES = """
    CREATE TABLE IF NOT EXISTS additional_risks (
        number INTEGER PRIMARY KEY AUTOINCREMENT, revision INTEGER NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
        source TEXT NOT NULL, retired INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS risk_levels (id INTEGER PRIMARY KEY CHECK (id = 1), revision INTEGER NOT NULL, starts TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS catalog_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user TEXT NOT NULL, detail TEXT NOT NULL);
"""
TEXTS = {"title": ("Titel", 200), "category": ("Kategorie", 100), "text": ("Beschreibung", 2000), "source": ("Quelle", 500)}


def additional(db) -> list[dict]:
    return [{"id": f"AR-{r['number']:02d}", **{k: r[k] for k in ("revision", *TEXTS)}, "retired": bool(r["retired"])}
            for r in db.execute("SELECT * FROM additional_risks ORDER BY category COLLATE NOCASE, number")]


def catalog(db) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in additional(db):
        groups.setdefault(r["category"], []).append(r)
    return FIXED + [{"group": "additional", "title": title, "risks": entries} for title, entries in groups.items()]


def starts(db) -> dict:
    row = db.execute("SELECT * FROM risk_levels").fetchone()
    return {"revision": row["revision"], "from": json.loads(row["starts"])} if row else {"revision": 0, "from": DEFAULT_FROM}


def clean_risk(values: dict) -> dict:
    result = {k: values[k].strip() for k in TEXTS}
    for key, (label, limit) in TEXTS.items():
        if key != "source" and not result[key]:
            raise ValueError(f"Bitte „{label}“ ausfüllen.")
        if len(result[key]) > limit:
            raise ValueError(f"„{label}“ ist zu lang (höchstens {limit} Zeichen).")
    return result


def clean_starts(values: list[int]) -> list[int]:
    if len(values) != 3 or not 1 < values[0] < values[1] < values[2] <= 25:
        raise ValueError("Die drei Schwellen müssen aufsteigen und zwischen 2 und 25 liegen.")
    return values


def number(risk_id: str) -> int:
    """Nur Additional Risks lassen sich ändern, sonst 0"""
    match = re.fullmatch(r"AR-(\d+)", risk_id)
    return int(match[1]) if match else 0
