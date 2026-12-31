"""Schnittstellen der Verwaltung: Prompt, Rollen und Rechte, Datenmodell und Risikokatalog"""
import hashlib
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends

import access
import catalogs
import chatlog
import connections
import fields
import model
import package
import pdf_roles
import settings
import store
import texts
from access import Access
from lang import tr
from models import ChapterText, FieldUpdate, NewField, NewRisk, NewRole, Person, RiskLevels, RiskUpdate, RoleUpdate, Settings
from web import Admin, LoggedIn, download

api = APIRouter()


# ---------- Prompt ----------
@api.get("/api/prompt")
def get_prompt(user: LoggedIn):
    user.need("admin.prompt")
    return catalogs.prompt_view()


@api.put("/api/prompt/{key}")
def put_prompt(key: str, body: ChapterText, user: LoggedIn):
    user.need("admin.prompt")
    return catalogs.save_prompt(key, body.version, body.text, user.name)


# ---------- KI, Textsuche, Graph und Chat ----------
def _ai_editor(user: LoggedIn) -> Access:
    user.need("admin.ai")
    return user


AiEditor = Annotated[Access, Depends(_ai_editor)]


@api.get("/api/settings")
def get_settings(_user: AiEditor):
    return {**settings.view(), "texts": texts.state()}


@api.put("/api/settings")
def put_settings(body: Settings, user: AiEditor):
    settings.save(body.revision, body.values, user.name)
    texts.worker.refused.clear()        # ein anderes Modell darf es noch einmal versuchen
    texts.worker.wake()
    return {**settings.view(), "texts": texts.state()}


@api.post("/api/settings/test/{service}")
async def test_connection(service: Literal["llm", "embed", "rerank"], _user: AiEditor):
    """Kleiner Probeaufruf mit den gespeicherten Einstellungen, ohne Inhalte aus dem Inventar"""
    return await connections.test(service)


@api.get("/api/chat/log")
def get_chat_log(_user: Admin):
    return chatlog.view()


# ---------- Rollen und Rechte ----------
@api.get("/api/access")
def get_access(_user: Admin):
    return access.overview()


@api.post("/api/access/roles", status_code=201)
def add_role(body: NewRole, user: Admin):
    return access.add_role(body.name, body.copy_from, user.name)


@api.put("/api/access/roles/{role_id}")
def put_role(role_id: str, body: RoleUpdate, user: Admin):
    return access.save_role(role_id, body.revision, body.name, body.scope, body.rights, user.name)


@api.delete("/api/access/roles/{role_id}")
def delete_role(role_id: str, user: Admin):
    return access.delete_role(role_id, user.name)


@api.put("/api/access/people")
def put_person(body: Person, user: Admin):
    return access.save_person(body.name, body.role_id, body.systems, user.name)


@api.get("/api/access/roles.pdf")
def export_roles(user: Admin, people: bool = False, changes: bool = True):
    """Dokumentation der Rollen und Rechte. Die Namen der Personen stehen nur auf Wunsch darin."""
    content = pdf_roles.document(access.overview(), people, changes)
    package.note(user.name, "roles", "mit Personen" if people else "ohne Personen", 0, 1, hashlib.sha256(content).hexdigest())
    return download(content, "application/pdf", f"{tr('kims-rollen-und-rechte', 'kims-roles-and-rights')}_{datetime.now():%Y%m%d}.pdf")


@api.delete("/api/access/people/{name}")
def delete_person(name: str, user: Admin):
    return access.delete_person(name, user.name)


# ---------- Datenmodell ----------
def _model() -> dict:
    own = fields.every_field()
    return {**model.entities([f for f in own if f["object"] == "system"]), "fields": own, "types": model.TYPES, "groups": model.GROUPS, "own_objects": model.OBJECTS, "like": access.LIKE,
            "roles": [{"id": r["id"], "name": r["name"], "start": r["rights"].get(f"field.{access.LIKE}", "")} for r in access.overview()["roles"] if r["id"] != access.ADMIN],
            "log": store.catalog_log("Feld ")}


@api.get("/api/model")
def get_model(_user: Admin):
    return _model()


@api.post("/api/model/fields", status_code=201)
def add_field(body: NewField, user: Admin):
    fields.save("", 0, {**body.model_dump(), "retired": False}, user.name, lambda db, key: access.grant(db, f"{'field' if body.object == 'system' else body.object}.{key}", body.rights, user.name))
    access.refresh()
    return _model()


@api.put("/api/model/fields/{key}")
def put_field(key: str, body: FieldUpdate, user: Admin):
    fields.save(key, body.revision, body.model_dump(), user.name, None)
    access.refresh()
    return _model()


@api.delete("/api/model/fields/{key}")
def delete_field(key: str, revision: int, user: Admin):
    fields.delete(key, revision, user.name, access.revoke)
    access.refresh()
    return _model()


# ---------- Risikokatalog ----------
def _catalog_editor(user: LoggedIn) -> Access:
    user.need("admin.catalog")
    return user


CatalogEditor = Annotated[Access, Depends(_catalog_editor)]


@api.get("/api/risks")
def get_risks(_user: CatalogEditor):
    return {**catalogs.risk_setup(), "log": store.catalog_log()}


@api.post("/api/risks", status_code=201)
def add_risk(body: NewRisk, user: CatalogEditor):
    catalogs.save_risk("", 0, body.model_dump(), False, user.name)
    return get_risks(user)


@api.put("/api/risks/{risk_id}")
def put_risk(risk_id: str, body: RiskUpdate, user: CatalogEditor):
    catalogs.save_risk(risk_id, body.revision, body.model_dump(), body.retired, user.name)
    return get_risks(user)


@api.delete("/api/risks/{risk_id}")
def delete_risk(risk_id: str, user: CatalogEditor):
    catalogs.delete_risk(risk_id, user.name)
    return get_risks(user)


@api.put("/api/risk-levels")
def put_risk_levels(body: RiskLevels, user: CatalogEditor):
    catalogs.save_risk_levels(body.revision, body.starts, user.name)
    return get_risks(user)
