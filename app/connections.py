"""Probeaufrufe an Sprachmodell, Embeddings und Reranker für die Verwaltung, ohne Inhalte aus dem Inventar"""
import time

import llm
import settings
from lang import tr

NAMES = {"llm": ("Das Sprachmodell", "The language model"), "embed": ("Das Embedding-Modell", "The embedding model"), "rerank": ("Der Reranker", "The reranker")}


async def _call(service: str) -> bool:
    if service == "llm":
        return bool((await llm.complete("Du antwortest nur mit einem JSON-Objekt.", 'Antworte mit {"ok": true}', 200)).strip())
    url, key, model = (settings.get(f"{service}_{part}") for part in ("url", "api_key", "model"))
    if service == "embed":
        return bool((await llm.post(url, "/embeddings", {"model": model, "input": ["Probe"]}, key))["data"][0]["embedding"])
    return "relevance_score" in (await llm.post(url, "/rerank", {"model": model, "query": "Probe", "documents": ["Probe", "Test"]}, key))["results"][0]


async def test(service: str) -> dict:
    if not settings.get(f"{service}_url"):
        return {"ok": False, "text": tr("Es ist keine Adresse gespeichert.", "No address is saved.")}
    start = time.monotonic()
    try:
        good = await _call(service)
    except llm.LLMError as exc:
        return {"ok": False, "text": str(exc)}
    except (KeyError, IndexError, TypeError):
        good = False
    seconds = f"{time.monotonic() - start:.1f}".replace(".", tr(",", "."))
    return {"ok": good, "text": f"{tr(*NAMES[service])} {tr('antwortet, Dauer', 'answers, duration')} {seconds} s." if good else llm.unreadable()}
