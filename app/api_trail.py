"""Schnittstellen des Änderungsprotokolls"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

import access
import history
from access import Access
from models import KeepUpdate
from web import Admin, LoggedIn, excel

api = APIRouter(default_response_class=JSONResponse)        # das Protokoll zeigt immer, was gespeichert ist, nie eine Übersetzung


def _filters(system: str = "", object: str = "", key: str = "", source: str = "", op: str = "", user: str = "", since: str = "", until: str = "", batch: str = "", q: Annotated[str, Query(max_length=200)] = "", before: int = 0) -> dict:
    return {"system": system, "object": object, "key": key, "source": source, "op": op, "user": user, "since": since, "until": until, "batch": batch, "q": q, "before": before}


def _reader(user: LoggedIn) -> Access:
    user.need(access.TRAIL)
    return user


Filters, Reader = Annotated[dict, Depends(_filters)], Annotated[Access, Depends(_reader)]


@api.get("/api/trail")
def get_trail(_user: Reader, f: Filters):
    return history.page(f)


@api.get("/api/trail/check")
def check_trail(_user: Reader):
    return history.verify()


@api.get("/api/trail/export.xlsx")
def export_trail(user: Reader, f: Filters):
    user.need(access.EXPORT)
    return excel(history.workbook(f), "aenderungsprotokoll")


@api.get("/api/trail/export.jsonl")
def export_raw(user: Reader, f: Filters):
    user.need(access.EXPORT)
    return StreamingResponse(history.raw(f), media_type="application/x-ndjson", headers={"Content-Disposition": 'attachment; filename="aenderungsprotokoll.jsonl"'})


@api.put("/api/trail/settings")
def put_keep(body: KeepUpdate, user: Admin):
    return history.save_keep(body.revision, body.keep, user.name)


@api.get("/api/trail/{seq}")
def get_state(seq: int, _user: Reader):
    return history.whole(seq)


@api.post("/api/trail/{seq}/restore")
def restore(seq: int, user: Admin):
    return history.restore(seq, user.name)
