"""Textsuche über die Texte, die eine Person sehen darf, für Fragen, die sich nicht zählen lassen.

Die Wortsuche läuft immer, mit einem Index im Speicher (SQLite FTS5), der bleibt, bis sich die Texte ändern. Mit einem Embedding-Modell kommt eine Suche nach der Bedeutung dazu:
Jeder Textabschnitt bekommt einmal einen Vektor, abgelegt unter der Prüfsumme seines Textes. Geänderte Texte bekommen so von selbst einen neuen.
Mit einem Reranker sortiert ein drittes Modell die besten Treffer. Fällt eines davon aus, bleibt die Wortsuche.
"""
import asyncio
import hashlib
import logging
import re
import sqlite3
from array import array
from math import sqrt
from threading import Lock

import settings
from lang import tr
import llm
import store

logger = logging.getLogger("uvicorn.error")
BATCH = 32
TABLE = "\n    CREATE TABLE IF NOT EXISTS embeddings (hash TEXT NOT NULL, model TEXT NOT NULL, vector BLOB NOT NULL, PRIMARY KEY (hash, model));\n"


def split(text: str) -> list[str]:
    """Abschnitte an Leerzeilen, bis sie eine Länge haben, die sich noch als Beleg lesen lässt"""
    result, size = [], settings.get("search_size")
    for block in re.split(r"\n\s*\n", text.strip()):
        while len(block) > size:
            cut = max(block.rfind(end, 0, size) for end in (". ", "\n", " ")) + 1 or size
            result.append(block[:cut].strip())
            block = block[cut:]
        if result and len(result[-1]) + len(block) < size:
            result[-1] = f"{result[-1]}\n{block}".strip()
        elif block.strip():
            result.append(block.strip())
    return result


def _terms(question: str) -> list[str]:
    """Wichtige Wörter, lange ohne Endung: „Löschfristen“ findet auch „Löschfrist“"""
    stop = set(settings.get("search_stop").casefold().split())
    words = [w for w in re.findall(r"[\w-]{3,}", question.casefold()) if w not in stop]
    return list(dict.fromkeys(w[:-2] if len(w) > 6 else w for w in words))[:20]


_lock, _index = Lock(), (None, None)        # der letzte Index und die Liste, zu der er gehört


def _indexed(passages: list[dict]) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE VIRTUAL TABLE t USING fts5 (place, body, tokenize = 'trigram')")
    db.executemany("INSERT INTO t (rowid, place, body) VALUES (?, ?, ?)", ((n, p["where"], p["text"]) for n, p in enumerate(passages)))
    return db


def by_words(question: str, passages: list[dict]) -> list[int]:
    terms = _terms(question)
    if not terms or not passages:
        return []
    global _index
    with _lock:
        if _index[0] is not passages:
            if _index[1]:
                _index[1].close()
            _index = (passages, _indexed(passages))
        db = _index[1]
        match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
        return [r[0] for r in db.execute("SELECT rowid FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?", (match, settings.get("search_candidates")))]


# ---------- Suche nach der Bedeutung ----------
def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _unit(vector: list[float]) -> array:
    length = sqrt(sum(x * x for x in vector)) or 1.0
    return array("f", (x / length for x in vector))


async def embed(texts: list[str]) -> list[array]:
    answer = await llm.post(settings.get("embed_url"), "/embeddings", {"model": settings.get("embed_model"), "input": texts}, settings.get("embed_api_key"))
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
        known = {r["hash"]: r["vector"] for r in db.execute("SELECT hash, vector FROM embeddings WHERE model = ?", (settings.get("embed_model"),))}
    if not known:
        return []
    wanted = (await embed([question]))[0]

    def closest():
        scores = [(sum(a * b for a, b in zip(wanted, array("f", vector))), n) for n, p in enumerate(passages) if (vector := known.get(_hash(p["text"])))]
        return [n for score, n in sorted(scores, reverse=True)[:settings.get("search_candidates")] if score >= settings.get("search_close")]
    return await asyncio.to_thread(closest)


_running = False


async def refresh(passages: list[dict]) -> None:
    """Fehlende Vektoren nachholen und die von geänderten Texten entfernen. passages sind hier alle Texte, nicht nur die einer Person."""
    global _running
    if not settings.get("embed_url") or _running:
        return
    _running = True
    try:
        texts = {_hash(p["text"]): p["text"] for p in passages}
        with store.writing(quiet=True) as db:
            known = {r["hash"] for r in db.execute("SELECT hash FROM embeddings WHERE model = ?", (settings.get("embed_model"),))}
            db.executemany("DELETE FROM embeddings WHERE hash = ?", [(h,) for h in known - texts.keys()])
            db.execute("DELETE FROM embeddings WHERE model != ?", (settings.get("embed_model"),))
        missing = [h for h in texts if h not in known]
        for start in range(0, len(missing), BATCH):
            part = missing[start:start + BATCH]
            vectors = await embed([texts[h] for h in part])
            with store.writing(quiet=True) as db:
                db.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)", [(h, settings.get("embed_model"), v.tobytes()) for h, v in zip(part, vectors)])
    except llm.LLMError as exc:
        logger.warning("Embeddings: %s", exc)
    finally:
        _running = False


async def _reranked(question: str, passages: list[dict]) -> list[dict]:
    answer = await llm.post(settings.get("rerank_url"), "/rerank", {"model": settings.get("rerank_model"), "query": question, "documents": [p["text"] for p in passages]}, settings.get("rerank_api_key"))
    try:
        order = sorted(answer["results"], key=lambda r: -r["relevance_score"])
        return [passages[r["index"]] for r in order]
    except (KeyError, TypeError, IndexError):
        raise llm.LLMError("Der Reranker antwortet nicht im erwarteten Format.") from None


async def search(question: str, passages: list[dict], steps: list[str] | None = None) -> list[dict]:
    """Beste Abschnitte. Mehrere Verfahren zählen nach Rang zusammen (Reciprocal Rank Fusion), ihre Werte sind nicht vergleichbar.
    steps bekommt je Verfahren einen Satz, damit sich eine Antwort nachvollziehen lässt."""
    steps = [] if steps is None else steps
    ranked = [await asyncio.to_thread(by_words, question, passages)]
    steps.append(tr(f"Wortsuche in {len(passages)} Abschnitten: {len(ranked[0])} Treffer", f"Word search in {len(passages)} passages: {len(ranked[0])} matches"))
    if settings.get("embed_url"):
        try:
            ranked.append(await by_meaning(question, passages))
            steps.append(tr(f"Bedeutungssuche mit {settings.get('embed_model')}: {len(ranked[1])} Treffer", f"Semantic search with {settings.get('embed_model')}: {len(ranked[1])} matches"))
        except llm.LLMError as exc:
            logger.warning("Suche nach Bedeutung: %s", exc)
            steps.append(f"{tr('Bedeutungssuche ausgefallen', 'Semantic search failed')}: {exc}")
    points: dict[int, float] = {}
    for order in ranked:
        for rank, n in enumerate(order):
            points[n] = points.get(n, 0) + 1 / (settings.get("search_fusion") + rank)
    found = [passages[n] for n in sorted(points, key=lambda n: -points[n])]
    if settings.get("rerank_url") and len(found) > 1:
        try:
            found = await _reranked(question, found[:settings.get("search_candidates")])
            steps.append(f"{tr('Neu sortiert mit', 'Reranked with')} {settings.get('rerank_model')}")
        except llm.LLMError as exc:
            logger.warning("Reranker: %s", exc)
            steps.append(f"{tr('Reranker ausgefallen', 'Reranker failed')}: {exc}")
    return found[:settings.get("search_found")]
