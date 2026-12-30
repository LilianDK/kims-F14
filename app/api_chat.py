"""Schnittstellen des Chats. Alle lesen nur, ändern kann der Chat nichts."""
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

import access
import chat
import export
import graph
from access import Access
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
        raise HTTPException(400, "Bitte eine Frage eingeben.")
    later.add_task(chat.refresh)
    return await chat.answer(user, body.question.strip(), body.query, body.earlier)


@api.post("/api/chat/text")
async def write_text(body: Answered, user: Asking):
    return await chat.write(user, body.question.strip(), body.query)


@api.post("/api/chat/table")
async def export_table(body: Answered, user: Asking):
    user.need(access.EXPORT)
    return excel(export.table(await graph.run(user, body.query)), "antwort")
