"""Chat über das Inventar: Das Sprachmodell versteht die Frage und formuliert die Antwort, die Fakten kommen aus dem Graphen.

1. Das Modell übersetzt die Frage in eine Abfrage aus dem festen Katalog (graph.QUERIES). Es sieht dafür nur die Frage und die Namen der
   Felder, die die Person lesen darf. Die Abfrage wird geprüft, SQL schreibt das Modell nie.
2. Der Server führt sie mit den Rechten der Person aus. Tabelle, Quellen und Zahlen stehen damit fest.
3. Das Modell formuliert aus nummerierten Fakten einen kurzen Text. Fehlt ein Beleg oder steht eine Zahl darin, die in keinem Fakt vorkommt,
   erscheint der Text nicht, nur die Tabelle.
Ohne Sprachmodell versteht rules.py die Frage nach festen Regeln, Schritt 3 entfällt dann. Grenzwerte stehen in settings.py, Prompts in chatprompts.py,
beides ist in der Verwaltung änderbar. Gespräche werden nicht gespeichert, was ins Protokoll kommt, regelt chatlog.py.
"""
import asyncio
import json
import logging
import re
import time

import access
import chatlog
import chatprompts
import graph
import llm
import prompts
import rules
import schema
import settings
import store
import textsearch
from lang import tr, word
from models import Earlier, Query

logger = logging.getLogger("uvicorn.error")
WORDS = {w: str(n) for text in ("zwei drei vier fünf sechs sieben acht neun zehn elf zwölf", "two three four five six seven eight nine ten eleven twelve") for n, w in enumerate(text.split(), start=2)}


def _fields(user: access.Access) -> str:
    lines = [f"- {f['key']}: {f['label']}{tr('', f' = {word(f["label"])}')}" + (f" (Werte: {'; '.join(o['label'] + (f', {o['name']}' if o.get('name') else '') for o in f['options'][:40])})" if f["options"] else "")
             for f in schema.FIELDS if user.reads(f"field.{f['key']}")]
    return "\n".join([*lines, *[f"- {key}: {label} (Werte: ja; nein)" for key, label, right, _ in graph.EXTRA if user.reads(right)]])


def _prompt(key: str, fields: str = "") -> tuple[str, tuple]:
    """Ganzer Prompt mit den Texten aus der Verwaltung und dazu, welche Versionen es sind"""
    with store.reading() as db:
        common, own = prompts.current(db, "chat"), prompts.current(db, key)
    return prompts.assemble(common["text"], own["text"], chatprompts.fixed(key, fields)), (f"gemeinsamer Teil {common['version']}, eigener Teil {own['version']}", f"common part {common['version']}, own part {own['version']}")


def _json(answer: str) -> dict:
    """JSON aus der Antwort, auch wenn das Modell Text oder ``` darum herum schreibt"""
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Es fehlt ein JSON-Objekt.")
    return json.loads(answer[start:end + 1])


def _read(answer: str) -> Query:
    def tidy(value):             # null heißt bei Modellen „keine Angabe“, auch innerhalb der Filter
        return {k: tidy(v) for k, v in value.items() if v is not None} if isinstance(value, dict) else [tidy(v) for v in value] if isinstance(value, list) else value
    return Query.model_validate(tidy(_json(answer)))


def _grounded(q: Query, question: str) -> Query:
    """Einschränkungen streichen, die das Modell dazuerfindet und die eine Antwort fälschlich leer machen: Hochrisiko nach KI-Verordnung statt hoher Stufe,
    und ein Stand bei überfälligen Maßnahmen."""
    text = question.casefold()
    if q.art == "risiken" and not re.search(r"hochrisiko|high-risk|ki-verordnung|ai act|risikostufe|risk level", text):
        q = q.model_copy(update={"filter": [f for f in q.filter if f.feld != "risk"]})
    if q.art == "massnahmen" and q.ueberfaellig and not re.search(r"offen|arbeit|open|progress", text):
        q = q.model_copy(update={"stand": "", "filter": [f for f in q.filter if f.feld != "stand"]})
    return q


async def understand(user: access.Access, question: str, earlier: list[Earlier]) -> tuple[Query, graph.Result, tuple, tuple]:
    """Frage in eine Abfrage übersetzen und ausführen, dazu der Weg und die Versionen der Prompts. Nach einem Fehler bekommt das Modell ihn gesagt, am Ende sucht KIMS im Text."""
    system, versions = _prompt("chat_plan", _fields(user))
    known = earlier[-settings.get("chat_earlier"):] if settings.get("chat_earlier") else []
    ask = "".join(f"Frühere Frage: {e.question}\nVerstanden als: {e.understood}\n\n" for e in known) + f"Frage: {question}"
    way = (f"Sprachmodell {settings.get('llm_model')}", f"language model {settings.get('llm_model')}")
    for _ in range(settings.get("chat_tries")):
        answer = await llm.complete(system, ask, settings.get("chat_length"))
        try:
            query = _grounded(_read(answer), question)
            return query, await graph.run(user, query), way, versions
        except ValueError as exc:         # auch store.Invalid und Prüffehler von pydantic
            ask += f"\n\nDeine letzte Antwort war nicht brauchbar: {str(exc)[:500]}\nBitte noch einmal, nur das JSON-Objekt."
    query = Query(art="suche", thema=question[:500])
    return query, await graph.run(user, query), (f"{way[0]}, ohne brauchbare Abfrage, deshalb Textsuche", f"{way[1]}, no usable query, therefore text search"), versions


async def by_rules(user: access.Access, question: str, reason: str) -> tuple[Query, graph.Result, tuple, tuple]:
    query = rules.understand(await asyncio.to_thread(graph.of, user), question)
    try:
        result = await graph.run(user, query)
    except store.Invalid:
        query = Query(art="suche", thema=question[:500])
        result = await graph.run(user, query)
    result.notes.append(f"{reason} " + tr("KIMS hat die Frage nach festen Regeln verstanden. Prüfe bitte bei „So verstanden“, ob das passt.", "KIMS understood the question by fixed rules. Please check under “Understood as” whether that fits."))
    return query, result, ("feste Regeln", "fixed rules"), ("", "")


def _how(way: tuple, versions: tuple, start: float) -> dict:
    """Weg zur Antwort. way und prompts stehen als Paar deutsch und englisch, das Protokoll bleibt deutsch."""
    return {"way": way, "prompts": versions, "seconds": round(time.monotonic() - start, 1), "settings": settings.current_revision()}


def _view(query: Query, r: graph.Result, user: access.Access, how: dict) -> dict:
    most = settings.get("chat_rows")
    more = [tr(f"Gezeigt sind die ersten {most} von {len(r.rows)} Zeilen.", f"Showing the first {most} of {len(r.rows)} rows.")] if len(r.rows) > most else []
    return {"query": query.model_dump(), "understood": r.understood, "summary": r.summary, "columns": r.columns, "rows": r.rows[:most], "notes": [*r.notes, *more], "choices": r.choices, "focus": r.focus,
            "facts": facts(r)[0] if r.rows else [], "next": _next(query, r, user), "how": {**how, "way": tr(*how["way"]), "prompts": tr(*how["prompts"]), "steps": r.steps, "node": r.node}}


async def answer(user: access.Access, question: str, query: Query | None, earlier: list[Earlier]) -> dict:
    start, writes = time.monotonic(), bool(settings.get("llm_url"))
    if query:
        result, way, versions = await graph.run(user, query), ("fertige Abfrage", "ready-made query"), ("", "")
    elif writes:
        try:
            query, result, way, versions = await understand(user, question, earlier)
        except llm.LLMError as exc:
            query, result, way, versions = await by_rules(user, question, str(exc))
            writes = False
    else:
        query, result, way, versions = await by_rules(user, question, tr("Es ist kein Sprachmodell eingerichtet.", "No language model is set up."))
    how = _how(way, versions, start)
    logger.info("Chat: %s in %.1f s", query.art, how["seconds"])
    chatlog.add(user.name, chatlog.QUESTION, query.art, question, how, len(result.rows))
    return {**_view(query, result, user, how), "writes": writes and bool(result.rows)}


# ---------- Text aus Fakten ----------
def facts(r: graph.Result) -> tuple[list[str], int]:
    """Nummerierte Fakten für das Modell und zum Nachlesen: zuerst das Ergebnis, dann Grenzen, dann die Zeilen. Dazu die Zahl der Zeilen darin."""
    found = [r.summary, *r.notes]
    head, size = len(found), sum(map(len, found))
    for row in r.rows[:settings.get("chat_facts")]:
        line = "; ".join(f"{c}: {v}" for c, v in zip(r.columns, row["cells"]))[:settings.get("chat_fact_length")]
        size += len(line)
        if size > settings.get("chat_material"):
            break
        found.append(line)
    count = len(found) - head
    if count < len(r.rows):
        found.insert(1, tr(f"Die folgenden Zeilen sind nur die ersten {count} von {len(r.rows)}.", f"The following rows are only the first {count} of {len(r.rows)}."))
    return found, count


def _numbers(text: str) -> set[str]:
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:[.,:-]\d+)*", text)} | {WORDS[w] for w in re.findall(r"\w+", text.casefold()) if w in WORDS}


def checked(answer: str, known: list[str]) -> list[dict]:
    """Sätze mit ihren Belegen. Leer, wenn etwas nicht belegt ist: Jeder Satz braucht einen Fakt, und jede Zahl darin muss in einem seiner Fakten
    stehen. Ob ein Satz den Fakt richtig wiedergibt, lässt sich so nicht prüfen, deshalb steht die Tabelle immer daneben."""
    try:
        sentences = [(s["text"].strip(), sorted({int(n) for n in s["fakten"]})) for s in _json(answer)["saetze"]]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []
    for text, cited in sentences:
        if not text or not cited or not all(1 <= n <= len(known) for n in cited):
            return []
        allowed = set().union(*(_numbers(known[n - 1]) for n in cited))
        if not _numbers(text) <= allowed | {part.lstrip("0") for n in allowed for part in re.split(r"[.,:-]", n)}:
            return []
    return [{"text": text, "facts": cited} for text, cited in sentences]


async def write(user: access.Access, question: str, query: Query) -> dict:
    """Die Abfrage läuft noch einmal mit den Rechten der Person, vom Browser kommen keine Fakten."""
    start, result = time.monotonic(), await graph.run(user, query)
    if not result.rows:
        return {"sentences": [], "refused": False}
    known, _ = facts(result)
    material = "\n".join(f"[{n}] {' '.join(f.split())}" for n, f in enumerate(known, start=1))
    system, versions = _prompt("chat_answer")
    sentences = checked(await llm.complete(system, f"Frage: {question or result.understood}\n\nFakten:\n{material}", settings.get("chat_length")), known)
    logger.info("Chat: Text %s", "belegt" if sentences else "verworfen")
    chatlog.add(user.name, chatlog.TEXT, query.art, question, _how((f"Sprachmodell {settings.get('llm_model')}, Text {'belegt' if sentences else 'verworfen'}", ""), versions, start), len(sentences))
    return {"sentences": sentences, "refused": not sentences, "facts": known}


# ---------- Vorschläge ----------
def _next(q: Query, r: graph.Result, user: access.Access) -> list[dict]:
    """Passende Anschlussfragen, fest vorgegeben und ohne Sprachmodell"""
    if r.choices or not r.rows:
        return []
    risk, flaw = user.reads("area.risks"), user.reads("area.vulns") and user.reads("area.sbom")
    offers = {"steckbrief": [(tr("Risiken dieser Anwendung", "Risks of this application"), {"art": "risiken", "thema": q.thema}, risk), (tr("Ihre Sicherheitslücken", "Its vulnerabilities"), {"art": "luecken", "thema": q.thema}, flaw), (tr("Was fehlt dort noch?", "What is still missing there?"), {"art": "fehlt", "thema": q.thema}, True)],
              "auswirkung": [(tr("Risiken mit dieser Ursache", "Risks from this source"), {"art": "ursachen", "thema": q.thema}, risk and bool(r.focus.get("package"))), (tr("Bekannte Lücken darin", "Known vulnerabilities in it"), {"art": "luecken", "thema": q.thema}, flaw and bool(r.focus.get("package")))],
              "risiken": [(tr("Nur unbehandelte", "Only unmitigated"), {**q.model_dump(), "unbehandelt": True}, not q.unbehandelt), (tr("Gemeinsame Ursachen", "Shared sources"), {"art": "ursachen"}, True), (tr("Maßnahmen dazu", "Related measures"), {"art": "massnahmen", "thema": q.thema}, True)],
              "massnahmen": [(tr("Nur überfällige", "Only overdue"), {**q.model_dump(), "ueberfaellig": True}, not q.ueberfaellig), (tr("Risiken ohne Maßnahme", "Risks without a measure"), {"art": "risiken", "unbehandelt": True}, True)],
              "luecken": [(tr("Nur bereits ausgenutzte", "Only already exploited"), {**q.model_dump(), "stufe": "ausgenutzt"}, q.stufe != "ausgenutzt")],
              "ursachen": [(tr("Risiken ohne Maßnahme", "Risks without a measure"), {"art": "risiken", "unbehandelt": True}, True)]}
    return [{"label": label, "query": Query.model_validate(query).model_dump()} for label, query, allowed in offers.get(q.art, []) if allowed][:3]


def examples(user: access.Access) -> list[dict]:
    """Beispielfragen, die diese Rolle auch beantwortet bekommt, mit fertiger Abfrage. Sie gehen deshalb auch ohne Sprachmodell."""
    return [{"label": graph.about(art)[3], "query": Query(art=art, **graph.about(art)[4]).model_dump()} for art in graph.ABOUT
            if graph.may(user, art) and art not in ("steckbrief", "suche") and (art != "auswirkung" or user.reads("area.sbom")) and (art != "liste" or user.reads("field.lifecycle"))]


async def refresh() -> None:
    """Im Hintergrund nach einer Frage: Vektoren für neue und geänderte Texte holen, über alle Anwendungen"""
    if settings.get("embed_url"):
        everything = await asyncio.to_thread(graph.of, access.Access("KIMS", access.ADMIN, "Admin", {}))
        await textsearch.refresh(graph.passages(everything))
