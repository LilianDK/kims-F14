"""Schnittstellen des Chats. Alle lesen nur, ändern kann der Chat nichts."""
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

import access
import chat
import export
import graph
import model
import ontology
import settings
from access import Access
from lang import tr, word
from models import Answered, Question
from web import LoggedIn, excel

api = APIRouter()


def _may_chat(user: LoggedIn) -> Access:
    user.need(access.CHAT)
    return user


Asking = Annotated[Access, Depends(_may_chat)]


@api.post("/api/chat")
async def ask(body: Question, user: Asking, later: BackgroundTasks):
    """Frage verstehen und Fakten holen. Der Text dazu kommt mit dem zweiten Aufruf, die Tabelle steht so schon vorher da."""
    if not body.query and not body.question.strip():
        raise HTTPException(400, tr("Bitte eine Frage eingeben.", "Please enter a question."))
    later.add_task(chat.refresh)
    return await chat.answer(user, body.question.strip(), body.query, body.earlier)


@api.post("/api/chat/text")
async def write_text(body: Answered, user: Asking):
    return await chat.write(user, body.question.strip(), body.query)


@api.post("/api/chat/table")
async def export_table(body: Answered, user: Asking):
    user.need(access.EXPORT)
    return excel(export.table(await graph.run(user, body.query)), "antwort")


# ---------- Seite „Wissensgraph“ ----------
def _shown() -> list[dict]:
    """Einstellungen, mit denen Suche, Graph und Antworten gerade laufen. Adressen und Schlüssel stehen nur in der Verwaltung."""
    words = {"flag": lambda s, v: word("ja" if v else "nein"), "choice": lambda s, v: settings.options(s["key"])[v], "multi": lambda s, v: ", ".join(map(word, v)) or tr("keine", "none"), "words": lambda s, v: f"{len(v.split())} {tr('Wörter', 'words')}"}
    return [{"key": s["key"], "group": s["group"], "label": settings.label(s["key"]), "value": str(words.get(s["kind"], lambda s, v: str(v).replace(".", tr(",", ".")) if s["kind"] == "number" else v)(s, settings.get(s["key"])))}
            for s in settings.SPECS.values() if s["kind"] not in ("url", "secret")]


@api.get("/api/graph")
def get_graph(user: Asking):
    """Alles, was die Seite über den Graphen und seine Abfragen erklärt"""
    objects = model.entities([])
    return {"objects": [{**{k: o[k] for k in ("id", "airo", "column", "row")}, "title": tr(o["title"], ontology.ENGLISH[o["id"]][0]), "text": tr(o["text"], ontology.ENGLISH[o["id"]][1]), "size": len(o["attributes"])} for o in objects["objects"]], "relations": [{**r, "label": tr(r["label"], ontology.LABELS[r["label"]])} for r in objects["relations"]],
            "graph": graph.overview(user), "settings": _shown(), "services": {k: bool(settings.get(f"{k}_url")) for k in ("llm", "embed", "rerank")},
            "queries": [{"id": art, "title": title, "text": text, "way": way, "example": example, "query": {"art": art, **query}, "allowed": graph.may(user, art)} for art in graph.ABOUT for title, text, way, example, query in [graph.about(art)]]}


@api.get("/api/graph/nodes")
def find_nodes(user: Asking, q: Annotated[str, Query(max_length=200)] = ""):
    return graph.search_nodes(user, q)


@api.get("/api/graph/node")
def get_node(user: Asking, node: Annotated[str, Query(max_length=500)]):
    return graph.neighbours(user, node)
