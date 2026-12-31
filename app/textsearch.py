"""Textsuche über die Texte, die eine Person sehen darf, für Fragen, die sich nicht zählen lassen.

Die Wortsuche läuft immer, mit einem Index im Speicher je Anfrage (SQLite FTS5). Mit EMBED_BASE_URL kommt eine Suche nach der Bedeutung dazu:
Jeder Textabschnitt bekommt einmal einen Vektor, abgelegt unter der Prüfsumme seines Textes. Geänderte Texte bekommen so von selbst einen neuen.
Mit RERANK_BASE_URL sortiert ein drittes Modell die besten Treffer. Fällt eines davon aus, bleibt die Wortsuche.
"""
import asyncio
import hashlib
import logging
import re
import sqlite3
from array import array
from contextlib import closing
from math import sqrt

import config
import llm
import store

logger = logging.getLogger("uvicorn.error")
SIZE, FOUND, CANDIDATES = 900, 8, 30        # Zeichen je Abschnitt, Treffer je Antwort, Treffer je Verfahren vor dem Zusammenführen
BATCH = 32
CLOSE = 0.45                                # ab dieser Ähnlichkeit zählt ein Treffer der Vektorsuche
TABLE = "\n    CREATE TABLE IF NOT EXISTS embeddings (hash TEXT NOT NULL, model TEXT NOT NULL, vector BLOB NOT NULL, PRIMARY KEY (hash, model));\n"
_STOP = set("aber alle als also auch auf aus bei das dass dem den der des die dies diese dieser durch ein eine einem einen einer eines für gibt haben hat hier ich ihr ihre ist kann kein keine man mehr mit nach nicht noch "
            "oder ohne sein seine sich sie sind steht über und uns unser unsere vom von vor war was welche welchem welchen welcher welches wenn wer werden wie wir wird wo worden wurde wurden zum zur zwischen the and".split())


def split(text: str) -> list[str]:
    """Abschnitte an Leerzeilen, bis sie eine Länge haben, die sich noch als Beleg lesen lässt"""
    result = []
    for block in re.split(r"\n\s*\n", text.strip()):
        while len(block) > SIZE:
            cut = max(block.rfind(end, 0, SIZE) for end in (". ", "\n", " ")) + 1 or SIZE
            result.append(block[:cut].strip())
            block = block[cut:]
        if result and len(result[-1]) + len(block) < SIZE:
            result[-1] = f"{result[-1]}\n{block}".strip()
        elif block.strip():
            result.append(block.strip())
    return result


def _terms(question: str) -> list[str]:
    """Wichtige Wörter, lange ohne Endung: „Löschfristen“ findet auch „Löschfrist“"""
    words = [w for w in re.findall(r"[\w-]{3,}", question.casefold()) if w not in _STOP]
    return list(dict.fromkeys(w[:-2] if len(w) > 6 else w for w in words))[:20]


def by_words(question: str, passages: list[dict]) -> list[int]:
    terms = _terms(question)
    if not terms or not passages:
        return []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE t USING fts5 (place, body, tokenize = 'trigram')")
        db.executemany("INSERT INTO t (rowid, place, body) VALUES (?, ?, ?)", ((n, p["where"], p["text"]) for n, p in enumerate(passages)))
        match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
        return [r[0] for r in db.execute("SELECT rowid FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?", (match, CANDIDATES))]


# ---------- Suche nach der Bedeutung ----------
def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _unit(vector: list[float]) -> array:
    length = sqrt(sum(x * x for x in vector)) or 1.0
    return array("f", (x / length for x in vector))


async def embed(texts: list[str]) -> list[array]:
    answer = await llm.post(config.EMBED_BASE_URL, "/embeddings", {"model": config.EMBED_MODEL, "input": texts}, config.EMBED_API_KEY)
    try:
        vectors = [_unit(d["embedding"]) for d in sorted(answer["data"], key=lambda d: d["index"])]
    except (KeyError, TypeError, ValueError):
        raise llm.LLMError("Der Server für Embeddings antwortet nicht im erwarteten Format.") from None
    if len(vectors) != len(texts):
        raise llm.LLMError("Der Server für Embeddings hat nicht alle Texte beantwortet.")
    return vectors


async def by_meaning(question: str, passages: list[dict]) -> list[int]:
    """Nur Abschnitte, die schon einen Vektor haben. Die übrigen holt refresh() im Hintergrund."""
    with store.reading() as db:
        known = {r["hash"]: r["vector"] for r in db.execute("SELECT hash, vector FROM embeddings WHERE model = ?", (config.EMBED_MODEL,))}
    if not known:
        return []
    wanted = (await embed([question]))[0]

    def closest():
        scores = [(sum(a * b for a, b in zip(wanted, array("f", vector))), n) for n, p in enumerate(passages) if (vector := known.get(_hash(p["text"])))]
        return [n for score, n in sorted(scores, reverse=True)[:CANDIDATES] if score >= CLOSE]
    return await asyncio.to_thread(closest)


_running = False


async def refresh(passages: list[dict]) -> None:
    """Fehlende Vektoren nachholen und die von geänderten Texten entfernen. passages sind hier alle Texte, nicht nur die einer Person."""
    global _running
    if not config.EMBED_BASE_URL or _running:
        return
    _running = True
    try:
        texts = {_hash(p["text"]): p["text"] for p in passages}
        with store.writing() as db:
            known = {r["hash"] for r in db.execute("SELECT hash FROM embeddings WHERE model = ?", (config.EMBED_MODEL,))}
            db.executemany("DELETE FROM embeddings WHERE hash = ?", [(h,) for h in known - texts.keys()])
            db.execute("DELETE FROM embeddings WHERE model != ?", (config.EMBED_MODEL,))
        missing = [h for h in texts if h not in known]
        for start in range(0, len(missing), BATCH):
            part = missing[start:start + BATCH]
            vectors = await embed([texts[h] for h in part])
            with store.writing() as db:
                db.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)", [(h, config.EMBED_MODEL, v.tobytes()) for h, v in zip(part, vectors)])
    except llm.LLMError as exc:
        logger.warning("Embeddings: %s", exc)
    finally:
        _running = False


async def _reranked(question: str, passages: list[dict]) -> list[dict]:
    answer = await llm.post(config.RERANK_BASE_URL, "/rerank", {"model": config.RERANK_MODEL, "query": question, "documents": [p["text"] for p in passages]}, config.RERANK_API_KEY)
    try:
        order = sorted(answer["results"], key=lambda r: -r["relevance_score"])
        return [passages[r["index"]] for r in order]
    except (KeyError, TypeError, IndexError):
        raise llm.LLMError("Der Reranker antwortet nicht im erwarteten Format.") from None


async def search(question: str, passages: list[dict]) -> list[dict]:
    """Beste Abschnitte. Mehrere Verfahren zählen nach Rang zusammen (Reciprocal Rank Fusion), ihre Werte sind nicht vergleichbar."""
    ranked = [await asyncio.to_thread(by_words, question, passages)]
    if config.EMBED_BASE_URL:
        try:
            ranked.append(await by_meaning(question, passages))
        except llm.LLMError as exc:
            logger.warning("Suche nach Bedeutung: %s", exc)
    points: dict[int, float] = {}
    for order in ranked:
        for rank, n in enumerate(order):
            points[n] = points.get(n, 0) + 1 / (60 + rank)
    found = [passages[n] for n in sorted(points, key=lambda n: -points[n])]
    if config.RERANK_BASE_URL and len(found) > 1:
        try:
            found = await _reranked(question, found[:CANDIDATES])
        except llm.LLMError as exc:
            logger.warning("Reranker: %s", exc)
    return found[:FOUND]
