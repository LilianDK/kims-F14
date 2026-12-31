"""Schnittstellen zum Marketing Material: Folie, Bilder, Dateien und Links"""
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

import access
import inventory
import lang
import leaflet
import marketing
import materials
import schema
import slide
import slidefile
import texts
from access import Access
from lang import tr
from models import MaterialUpdate, NewLink, Revision, SlideUpdate, Suggest
from web import LoggedIn, download

api = APIRouter()
SLIDES = {"odp": (slidefile.odp, "application/vnd.oasis.opendocument.presentation"), "pdf": (slidefile.pdf, "application/pdf")}
LEAFLETS = {"odt": (leaflet.odt, leaflet.ODT), "pdf": (leaflet.pdf, "application/pdf")}
Language = Literal["", "de", "en"]


def _editor(system_id: str, user: LoggedIn) -> Access:
    """Vor dem Lesen der Datei prüfen"""
    user.enter(system_id)
    user.need("area.marketing")
    return user


def _reader(system_id: str, user: LoggedIn) -> Access:
    user.enter(system_id)
    user.need_read("area.marketing")
    return user


Editor, Reader = Annotated[Access, Depends(_editor)], Annotated[Access, Depends(_reader)]


def _need_basis(user: Access, keys) -> None:
    """Einen Teil der Folie ändert oder erzeugt nur, wer die Felder dahinter lesen darf"""
    for key in keys:
        for f in slide.BY_KEY.get(key, {"basis": []})["basis"]:
            if f"field.{f}" in access.BY_ID:
                user.need_read(f"field.{f}")


async def _body(request: Request) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > materials.MAX_FILE:
            raise HTTPException(413, f"Die Datei ist zu groß (höchstens {materials.MAX_FILE // 1024 // 1024} MB).")
    return bytes(content)


# ---------- Bilder, Dateien, Links ----------
@api.put("/api/systems/{system_id}/materials/{name}", status_code=201)
def add_material(system_id: str, name: str, user: Editor, content: Annotated[bytes, Depends(_body)]):
    return access.view(user, marketing.add_file(system_id, name, content, user.name))


@api.post("/api/systems/{system_id}/links", status_code=201)
def add_link(system_id: str, body: NewLink, user: Editor):
    return access.view(user, marketing.add_link(system_id, body.title, body.url, user.name))


@api.put("/api/systems/{system_id}/materials/{material_id}/about")
def change_material(system_id: str, material_id: str, body: MaterialUpdate, user: Editor):
    return access.view(user, marketing.change(system_id, material_id, body.title, body.alt, body.first, user.name))


@api.delete("/api/systems/{system_id}/materials/{material_id}")
def delete_material(system_id: str, material_id: str, user: Editor):
    return access.view(user, marketing.remove(system_id, material_id, user.name))


@api.get("/api/systems/{system_id}/materials/{material_id}/content")
def get_material(system_id: str, material_id: str, user: Reader):
    """Bilder zeigt der Browser an, alles andere lädt er nur herunter"""
    found = marketing.content(system_id, material_id)
    kept = {"Cache-Control": "private, max-age=3600"}
    if found["kind"] == "image":
        return Response(found["content"], media_type=found["type"], headers=kept)
    stem, _, ending = found["name"].rpartition(".")
    return download(found["content"], found["type"], f"{_plain(stem)}.{_plain(ending)}")


# ---------- Folie ----------
def _foot(system: dict) -> str:
    day = system["changed_at"][:10]
    return tr(f"{system['number']}, Stand {schema.german(day)}, erstellt mit KIMS-F14", f"{system['number']}, as of {day}, created with KIMS-F14")


def _plain(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-.") or "datei"


@api.put("/api/systems/{system_id}/slide")
def put_slide(system_id: str, body: SlideUpdate, user: Editor):
    _need_basis(user, body.texts)
    return access.view(user, marketing.save_slide(system_id, body.revision, body.texts, body.ai, user.name))


@api.post("/api/systems/{system_id}/slide/{part}/suggest")
async def suggest_part(system_id: str, part: str, body: Suggest, user: Editor):
    user.need("action.generate")
    _need_basis(user, [part])
    return await marketing.suggest(system_id, part, body.notes, user.name)


@api.post("/api/systems/{system_id}/slide/{part}/confirm")
def confirm_part(system_id: str, part: str, body: Revision, user: Editor):
    user.need("action.confirm")
    _need_basis(user, [part])
    return access.view(user, marketing.confirm_part(system_id, body.revision, part, user.name))


# ---------- Vorschau und Dateien, je Sprache ----------
def _shown(system_id: str, user: Access, language: str) -> tuple[dict, list[str]]:
    """Die Anwendung in der gewünschten Sprache, ohne Angabe in der Sprache der Anfrage. Dazu die Teile, deren Übersetzung noch aussteht. Gilt nur für diesen Aufruf."""
    lang.use(language or lang.current())
    system = access.view(user, inventory.get(system_id))
    waiting, values = texts.WAITING[lang.current()], system["values"]
    parts = (*system["marketing"]["slide"]["parts"], *system["marketing"]["slide"]["leaflet"])
    pending = [p["key"] for p in parts if p["text"] in waiting or p["origin"] == "factsheet" and any(values.get(s["key"]) in waiting for s in p["sources"] if s["used"])]
    return texts.show(system), pending


def _file(kinds: dict, kind: str, system: dict, title: str, *what) -> Response:
    make, type_ = kinds[kind]
    return download(make(*what), type_, f"{system['number']}_{_plain(system['values']['name'])}_{title}_{lang.current()}.{kind}")


def _known(kinds: dict, kind: str) -> None:
    if kind not in kinds:
        raise HTTPException(404, "Diese Art von Datei gibt es nicht.")


@api.get("/api/systems/{system_id}/marketing")
def preview(system_id: str, user: Reader, language: Annotated[Language, Query(alias="lang")] = ""):
    """Folie und Zweiseiter so, wie sie in den Dateien stehen"""
    system, pending = _shown(system_id, user, language)
    slide_ = [{"title": lang.word(p["title"]), "text": p["text"], "origin": p["origin"]} for p in system["marketing"]["slide"]["parts"]]
    return JSONResponse({"lang": lang.current(), "name": system["values"]["name"], "slide": slide_, "leaflet": leaflet.build(system, _foot(system)), "pending": pending})


@api.get("/api/systems/{system_id}/slide.{kind}")
def export_slide(system_id: str, kind: str, user: Reader, language: Annotated[Language, Query(alias="lang")] = ""):
    """Marketing Material ist zum Weitergeben da: Wer den Reiter sieht, darf es herunterladen, auch ohne das Exportrecht."""
    _known(SLIDES, kind)
    system, _ = _shown(system_id, user, language)
    return _file(SLIDES, kind, system, tr("Folie", "slide"), system["values"]["name"], _foot(system), system["marketing"]["slide"]["parts"])


@api.get("/api/systems/{system_id}/leaflet.{kind}")
def export_leaflet(system_id: str, kind: str, user: Reader, language: Annotated[Language, Query(alias="lang")] = ""):
    _known(LEAFLETS, kind)
    system, _ = _shown(system_id, user, language)
    page = leaflet.build(system, _foot(system))
    return _file(LEAFLETS, kind, system, tr("Zweiseiter", "leaflet"), page, [marketing.content(system_id, i["id"])["content"] for i in page["images"]])
