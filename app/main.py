"""KIMS-F14 · Inventar und Dokumentation der KI-Anwendungen.

Aufbau:
  schema.py     Datenmodell: 12 Felder des Factsheets und Kapitel der Dokumentation
  model.py      Eigene Felder aus der Verwaltung und Beschreibung aller Objekte
  inventory.py  Speichern in SQLite, mit Versionen und Protokoll
  seed/         Anwendungen, die beim ersten Start angelegt werden
  datasets.py   Test-, Validierungs- und Trainingsdatensätze der KI-Systeme
  sources.py    Datenkatalog über alle KI-Anwendungen
  standards.py  Vorgabenkatalog: Grundschutz++ und ISO 27001
  standardfeed.py  Grundschutz++ beim BSI laden
  sbom.py       SBOMs lesen und Pakete über alle KI-Anwendungen vergleichen
  versions.py   Versionen je Paketart vergleichen
  vulns.py      Abgleich der SBOMs mit bekannten Sicherheitslücken
  vulnfeeds.py  Listen dafür herunterladen: OSV.dev, NVD, CISA
  vcio.py       Bewertung nach VDE SPEC 90012, Grundlage des Management-Reports
  criteria.py   Prüfung der Merkmale nach Art. 3 Nr. 1 KI-Verordnung
  llm.py        Aufruf des On-Prem-LLM
  prompts.py    Prompt dafür, von Admins änderbar
  risks.py      Risikokatalog mit den Gruppen Macro, MITRE und Additional Risks
  portal.py     Anmeldung aus app-portal
  access.py     Rollen und Rechte bis auf Feldebene
  export.py     Excel- und Markdown-Export
  pdf.py        Auszug einer Anwendung als PDF
  static/       Oberfläche (Aussehen: static/css/theme.css)
"""
import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import access
import config
import criteria
import datasets
import export
import inventory
import llm
import model
import pdf
import risks
import sbom
import schema
import sources
import standardfeed
import standards
import vcio
import vulnfeeds
import vulns
from access import Access, current_access
from portal import current_user
from models import Assessment, ChapterText, DatasetUpdate, FieldUpdate, FindingChoice, Generate, NewDataset, NewField, NewRisk, NewRole, NewSource, NewSystem, NewVulnerability, PackageChoice, Person, Revision, RiskChecks, RiskLevels, RiskUpdate, RoleChoice, RoleUpdate, SourceUpdate, StandardChecks, SystemUpdate, TestResults

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSP = "default-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    inventory.init()
    access.refresh()
    access.init()
    if config.VULN_UPDATE:
        vulnfeeds.start()
    if config.STANDARDS_UPDATE:
        standardfeed.start()
    yield
    standardfeed.stop()
    vulnfeeds.stop()


# Ohne /docs und /openapi.json: Die Schnittstellen sind nur für die eigene Oberfläche gedacht
app = FastAPI(title="KIMS-F14", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.add_middleware(GZipMiddleware, minimum_size=2000)   # die Paketliste hat mehrere Tausend Einträge


@app.middleware("http")
async def guard(request: Request, call_next):
    """Schreibzugriffe von fremden Seiten abweisen, Sicherheits-Header setzen, kein veralteter Stand im Browser."""
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        response = JSONResponse({"detail": "Verboten"}, 403)
    else:
        response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


STATUS = {inventory.Invalid: 400, inventory.NotFound: 404, inventory.Conflict: 409, llm.LLMError: 502}


async def inventory_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, STATUS[type(exc)])


for error in STATUS:
    app.add_exception_handler(error, inventory_error)

LoggedIn = Annotated[Access, Depends(current_access)]


def _admin(user: LoggedIn) -> Access:
    if not user.is_admin:
        raise HTTPException(403, "Das darf nur ein Admin.")
    return user


Admin = Annotated[Access, Depends(_admin)]


# ---------- Status ----------
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/info")
def info():
    """Ohne Anmeldung erreichbar: nur, was die Seite für Kopfzeile und Portal-Link braucht."""
    return {"version": VERSION, "portal_url": config.PORTAL_PUBLIC_URL}


@app.get("/api/me")
def me(user: LoggedIn):
    if not user.is_admin:
        access.remember(user.name)
    with_roles = [{"id": r["id"], "name": r["name"]} for r in access.overview()["roles"]] if config.LOCAL_USER else []
    return {"name": user.name, "admin": user.is_admin, "role": user.role, "role_id": user.role_id, "scope": user.scope, "local_roles": with_roles,
            "rights": {k: user.level(k) for k in access.BY_ID}, "build": BUILD}


@app.post("/api/local-role")
def choose_local_role(body: RoleChoice, _user: LoggedIn, response: Response):
    """Rolle zum Ausprobieren, nur auf dem eigenen Rechner (LOCAL_USER). Im Betrieb gibt es diesen Weg nicht."""
    if not config.LOCAL_USER:
        raise HTTPException(404, "Das gibt es nur auf dem eigenen Rechner.")
    if body.role_id not in {r["id"] for r in access.overview()["roles"]}:
        raise HTTPException(400, "Diese Rolle gibt es nicht.")
    response.set_cookie(access.LOCAL_COOKIE, body.role_id, httponly=True, samesite="strict")
    return {}


@app.get("/api/release-notes")
def release_notes(_user: LoggedIn):
    return {"version": VERSION, "markdown": (HERE / "RELEASE_NOTES.md").read_text(encoding="utf-8")}


@app.get("/api/schema")
def get_schema(user: LoggedIn):
    def allowed(items, prefix, key="key"):
        return [{**x, "editable": user.edits(f"{prefix}.{x[key]}")} for x in items if user.reads(f"{prefix}.{x[key]}")]
    may = user.reads("area.risks") or user.reads("admin.catalog")
    setup = inventory.risk_setup() if may else {"catalog": [], "starts": {"revision": 0, "from": []}}
    return {"fields": allowed(schema.FIELDS, "field"), "groups": schema.GROUPS, "test_states": schema.TEST_STATES, "max_result": schema.MAX_RESULT, "limits": {**sources.LIMITS, **schema.LIMITS}, "source_fields": allowed(sources.FIELDS, "source"), "source_groups": sources.GROUPS, "chapters": allowed(schema.CHAPTERS, "chapter", "id"),
            "countings": [c for c in schema.COUNTINGS if all(user.reads(f"field.{k}") for k in c["where"])], "not_supplied": schema.NOT_SUPPLIED,
            "criteria": criteria.CRITERIA, "criteria_fields": allowed(schema.CRITERIA_FIELDS, "field"), "ai": bool(config.LLM_BASE_URL),
            "package_kinds": sbom.KINDS, "severities": vulns.SEVERITIES, "dataset_fields": allowed(datasets.FIELDS, "dataset"), "dataset_limits": datasets.LIMITS,
            "vcio": {"model": vcio.MODEL if user.reads("area.vcio") else [], "source": vcio.SOURCE},
            "risks": {**setup, "states": risks.STATES, "groups": risks.GROUPS if may else [], "levels": [{"id": i, "label": label} for i, label in risks.LEVELS],
                      "likelihood": risks.LIKELIHOOD, "impact": risks.IMPACT}}


# ---------- Inventar ----------
def _editable(user: Access, prefix: str, values: dict, but: tuple = ()) -> None:
    """Jedes mitgeschickte Feld braucht das Recht, es zu bearbeiten. Unveränderte Werte sind keine Ausnahme, sonst ließen sich gesperrte erraten."""
    user.need(*[f"{prefix}.{k}" for k in values if k not in but and f"{prefix}.{k}" in access.BY_ID])


@app.get("/api/systems")
def list_systems(user: LoggedIn):
    return [access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])]


@app.post("/api/systems", status_code=201)
def create_system(body: NewSystem, user: LoggedIn):
    user.need("action.create")
    _editable(user, "field", body.values, ("name", "eu_ai"))
    system = inventory.create(body.values, user.name)
    access.join(system["id"], user.name)
    return access.view(user, system)


@app.get("/api/systems/{system_id}")
def get_system(system_id: str, user: LoggedIn):
    user.enter(system_id)
    return access.view(user, inventory.get(system_id))


@app.put("/api/systems/{system_id}")
def update_system(system_id: str, body: SystemUpdate, user: LoggedIn):
    """Nicht mitgeschickte Felder bleiben, wie sie sind."""
    user.enter(system_id)
    values = {k: v for k, v in body.values.items() if k != "eu_ai"}      # ergibt sich immer aus den Merkmalen
    _editable(user, "field", values)
    if not values:
        raise HTTPException(403, f"Die Rolle „{user.role}“ darf hier nichts ändern.")
    return access.view(user, inventory.update(system_id, body.revision, values, user.name))


@app.post("/api/systems/{system_id}/review")
def review_system(system_id: str, body: Revision, user: LoggedIn):
    user.enter(system_id)
    user.need("action.review")
    return access.view(user, inventory.review(system_id, body.revision, user.name))


@app.delete("/api/systems/{system_id}")
def delete_system(system_id: str, user: LoggedIn):
    user.enter(system_id)
    user.need("action.delete")
    inventory.delete(system_id, user.name)
    return {}


@app.post("/api/systems/{system_id}/criteria")
async def generate_criteria(system_id: str, body: Generate, user: LoggedIn):
    user.enter(system_id)
    ids = criteria.IDS if body.criteria is None else [i for i in body.criteria if i in criteria.IDS]
    user.need("action.generate", *[f"field.{i}{part}" for i in ids for part in ("", "_reason")])
    for key in criteria.INPUTS:         # die KI bekommt nur, was die Person selbst lesen darf
        user.need_read(f"field.{key}")
    return access.view(user, await inventory.generate_criteria(system_id, body.revision, body.criteria, user.name))


@app.post("/api/systems/{system_id}/criteria/{criterion}/confirm")
def confirm_criterion(system_id: str, criterion: str, body: Revision, user: LoggedIn):
    user.enter(system_id)
    user.need("action.confirm")
    if criterion in criteria.IDS:
        user.need(f"field.{criterion}", f"field.{criterion}_reason")
    return access.view(user, inventory.confirm_criterion(system_id, body.revision, criterion, user.name))


# ---------- Verwaltung ----------
@app.get("/api/prompt")
def get_prompt(user: LoggedIn):
    user.need("admin.prompt")
    return inventory.prompt_view()


@app.put("/api/prompt")
def put_prompt(body: ChapterText, user: LoggedIn):
    user.need("admin.prompt")
    return inventory.save_prompt(body.version, body.text, user.name)


# ---------- Rollen und Rechte ----------
@app.get("/api/access")
def get_access(_user: Admin):
    return access.overview()


@app.post("/api/access/roles", status_code=201)
def add_role(body: NewRole, user: Admin):
    return access.add_role(body.name, body.copy_from, user.name)


@app.put("/api/access/roles/{role_id}")
def put_role(role_id: str, body: RoleUpdate, user: Admin):
    return access.save_role(role_id, body.revision, body.name, body.scope, body.rights, user.name)


@app.delete("/api/access/roles/{role_id}")
def delete_role(role_id: str, user: Admin):
    return access.delete_role(role_id, user.name)


@app.put("/api/access/people")
def put_person(body: Person, user: Admin):
    return access.save_person(body.name, body.role_id, body.systems, user.name)


@app.delete("/api/access/people/{name}")
def delete_person(name: str, user: Admin):
    return access.delete_person(name, user.name)


# ---------- Dokumentation ----------
# ---------- Risikokatalog ----------
# ---------- Datenmodell ----------
def _model() -> dict:
    own = inventory.own_fields()
    return {**model.entities([f for f in own if f["object"] == "system"]), "fields": own, "types": model.TYPES, "groups": model.GROUPS, "own_objects": model.OBJECTS, "like": access.LIKE,
            "roles": [{"id": r["id"], "name": r["name"], "start": r["rights"].get(f"field.{access.LIKE}", "")} for r in access.overview()["roles"] if r["id"] != access.ADMIN],
            "log": inventory.catalog_log("Feld ")}


@app.get("/api/model")
def get_model(_user: Admin):
    return _model()


@app.post("/api/model/fields", status_code=201)
def add_field(body: NewField, user: Admin):
    inventory.save_field("", 0, {**body.model_dump(), "retired": False}, user.name, lambda db, key: access.grant(db, f"{'field' if body.object == 'system' else body.object}.{key}", body.rights, user.name))
    access.refresh()
    return _model()


@app.put("/api/model/fields/{key}")
def put_field(key: str, body: FieldUpdate, user: Admin):
    inventory.save_field(key, body.revision, body.model_dump(), user.name, None)
    access.refresh()
    return _model()


@app.delete("/api/model/fields/{key}")
def delete_field(key: str, revision: int, user: Admin):
    inventory.delete_field(key, revision, user.name, access.revoke)
    access.refresh()
    return _model()


def _catalog_editor(user: LoggedIn) -> Access:
    user.need("admin.catalog")
    return user


CatalogEditor = Annotated[Access, Depends(_catalog_editor)]


@app.get("/api/risks")
def get_risks(_user: CatalogEditor):
    return {**inventory.risk_setup(), "log": inventory.catalog_log()}


@app.post("/api/risks", status_code=201)
def add_risk(body: NewRisk, user: CatalogEditor):
    inventory.save_risk("", 0, body.model_dump(), False, user.name)
    return get_risks(user)


@app.put("/api/risks/{risk_id}")
def put_risk(risk_id: str, body: RiskUpdate, user: CatalogEditor):
    inventory.save_risk(risk_id, body.revision, body.model_dump(), body.retired, user.name)
    return get_risks(user)


@app.delete("/api/risks/{risk_id}")
def delete_risk(risk_id: str, user: CatalogEditor):
    inventory.delete_risk(risk_id, user.name)
    return get_risks(user)


@app.put("/api/risk-levels")
def put_risk_levels(body: RiskLevels, user: CatalogEditor):
    inventory.save_risk_levels(body.revision, body.starts, user.name)
    return get_risks(user)


@app.put("/api/systems/{system_id}/chapters/{chapter}")
def put_chapter(system_id: str, chapter: str, body: ChapterText, user: LoggedIn):
    user.enter(system_id)
    if chapter in schema.CHAPTER_IDS:
        user.need(f"chapter.{chapter}")
    return access.view(user, inventory.save_chapter(system_id, chapter, body.version, body.text, user.name))


@app.get("/api/systems/{system_id}/chapters/{chapter}/versions")
def get_chapter_versions(system_id: str, chapter: str, user: LoggedIn):
    user.enter(system_id)
    if chapter in schema.CHAPTER_IDS:
        user.need_read(f"chapter.{chapter}")
    return inventory.chapter_versions(system_id, chapter)


# ---------- Datensätze ----------
@app.post("/api/systems/{system_id}/datasets", status_code=201)
def add_dataset(system_id: str, body: NewDataset, user: LoggedIn):
    user.enter(system_id)
    user.need("dataset.dataset_name")
    _editable(user, "dataset", body.values)
    return access.view(user, inventory.add_dataset(system_id, body.role, body.test_id, body.values, user.name))


@app.put("/api/systems/{system_id}/datasets/{dataset_id}")
def update_dataset(system_id: str, dataset_id: str, body: DatasetUpdate, user: LoggedIn):
    user.enter(system_id)
    if not body.values or not any(user.edits(f"dataset.{k}") for k in datasets.LIMITS):
        user.need("dataset.dataset_name")
    _editable(user, "dataset", body.values)
    return access.view(user, inventory.update_dataset(system_id, dataset_id, body.revision, body.values, user.name))


@app.delete("/api/systems/{system_id}/datasets/{dataset_id}")
def delete_dataset(system_id: str, dataset_id: str, user: LoggedIn):
    user.enter(system_id)
    user.need("dataset.dataset_name")
    return access.view(user, inventory.delete_dataset(system_id, dataset_id, user.name))


# ---------- Datenkatalog ----------
def _sources(user: Access) -> dict:
    user.need_read("source.name")
    keys = user.dataset_fields()
    datasets_ = [{"system": s["id"], **d} for s in inventory.list_all() if user.covers(s["id"]) for d in access.view(user, inventory.get(s["id"]))["datasets"]] if "dataset_name" in keys else []
    return {"sources": access.source_list(user, inventory.all_sources()), "datasets": datasets_}


def _linked(user: Access, sent: list[str] | None, source_id: str = "") -> list[str] | None:
    """Zuordnung zu Anwendungen. Wer nur eigene Anwendungen sieht, ändert auch nur deren Zuordnung und braucht mindestens eine davon."""
    if sent is None and source_id:
        return None
    if sent:
        user.need(f"source.{sources.SYSTEMS}")
    if not all(user.covers(i) for i in sent or []):
        raise HTTPException(404, "Diese KI-Anwendung gibt es nicht.")
    if user.scope != "all" and not sent:
        raise HTTPException(400, "Bitte mindestens eine eigene KI-Anwendung auswählen, sonst wäre der Eintrag für dich nicht mehr sichtbar.")
    kept = [i for s in inventory.all_sources() if s["id"] == source_id for i in s["systems"] if not user.covers(i)]
    return [*(sent or []), *kept]


def _enter_source(user: Access, source_id: str) -> None:
    if source_id not in {s["id"] for s in access.source_list(user, inventory.all_sources())}:
        raise HTTPException(404, "Diesen Eintrag im Datenkatalog gibt es nicht.")


@app.get("/api/sources")
def list_sources(user: LoggedIn):
    return _sources(user)


@app.post("/api/sources", status_code=201)
def add_source(body: NewSource, user: LoggedIn):
    user.need("source.name")
    _editable(user, "source", body.values)
    return {"id": inventory.save_source("", 0, body.values, _linked(user, body.systems), user.name), **_sources(user)}


@app.put("/api/sources/{source_id}")
def put_source(source_id: str, body: SourceUpdate, user: LoggedIn):
    if not body.values and body.systems is None or not user.reads("source.name"):
        user.need("source.name")
    _editable(user, "source", body.values)
    if body.systems is not None:
        user.need(f"source.{sources.SYSTEMS}")
    _enter_source(user, source_id)
    return {"id": inventory.save_source(source_id, body.revision, body.values, _linked(user, body.systems, source_id), user.name), **_sources(user)}


@app.delete("/api/sources/{source_id}")
def delete_source(source_id: str, user: LoggedIn):
    user.need("source.name")
    _enter_source(user, source_id)
    if any(not user.covers(i) for s in inventory.all_sources() if s["id"] == source_id for i in s["systems"]):
        raise HTTPException(409, "Auch andere KI-Anwendungen nutzen diesen Eintrag. Bitte nur die eigene Zuordnung entfernen.")
    inventory.delete_source(source_id, user.name)
    return _sources(user)


@app.get("/api/sources/export")
def export_sources(user: LoggedIn):
    user.need(access.EXPORT)
    found = _sources(user)
    systems = [access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])]
    return _download(export.sources(found, systems, user), XLSX, f"datenkatalog_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


# ---------- Vorgaben ----------
def _enter_scope(user: Access, system_id: str) -> None:
    if system_id != standards.ORG:
        user.enter(system_id)


@app.get("/api/standards")
def get_standards(user: LoggedIn):
    user.need_read("area.standards")
    data = inventory.standards_view()
    who = user.reads("area.history")
    checks = {s: {i: c if who else {**c, "user": ""} for i, c in entries.items()} for s, entries in data["checks"].items() if s == standards.ORG or user.covers(s)}
    return {**data, "checks": checks, "feed": {k: v for k, v in data["feed"].items() if k != "links"}, "standards": standards.STANDARDS, "states": standards.STATES, "goals": {k: label for k, (_, label) in standards.GOALS.items()},
            "high": standards.HIGH, "max_note": standards.MAX_NOTE, "auto": config.STANDARDS_UPDATE, "org_editable": user.edits("area.standards") and user.scope == "all", **standardfeed.state}


@app.get("/api/standards/guidance/{requirement_id}")
def get_guidance(requirement_id: str, user: LoggedIn):
    user.need_read("area.standards")
    return {"text": inventory.guidance(requirement_id)}


@app.put("/api/standards/checks")
def put_standard_checks(body: StandardChecks, user: LoggedIn):
    user.need("area.standards")
    _enter_scope(user, body.system)
    if body.system == standards.ORG and user.scope != "all":
        raise HTTPException(403, "Den Stand der Organisation ändern nur Rollen, die alle Anwendungen sehen.")
    return inventory.save_checks(body.system, [i.model_dump() for i in body.items], user.name)


@app.post("/api/standards/refresh")
def refresh_standards(user: LoggedIn):
    user.need("area.standards")
    if not config.STANDARDS_UPDATE:
        raise HTTPException(409, "Das Laden ist abgeschaltet (STANDARDS_UPDATE).")
    standardfeed.refresh()
    return {}


@app.get("/api/standards/export")
def export_standards(user: LoggedIn, system: str = standards.ORG):
    user.need(access.EXPORT)
    user.need_read("area.standards")
    _enter_scope(user, system)
    systems = [access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])]
    return _download(export.standards(inventory.standards_view(), system, systems), XLSX, f"vorgaben_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


# ---------- SBOMs und Pakete ----------
def _sbom_editor(system_id: str, user: LoggedIn) -> Access:
    """Vor dem Lesen der Datei prüfen"""
    user.enter(system_id)
    user.need("area.sbom")
    return user


async def _body(request: Request) -> bytes:
    """Datei lesen und abbrechen, sobald sie zu groß wird."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > sbom.MAX_BYTES:
            raise HTTPException(413, f"Die Datei ist zu groß (höchstens {sbom.MAX_BYTES // 1024 // 1024} MB).")
    return bytes(content)


@app.put("/api/systems/{system_id}/sboms/{name}")
def put_sbom(system_id: str, name: str, user: Annotated[Access, Depends(_sbom_editor)], content: Annotated[bytes, Depends(_body)]):
    system = inventory.add_sbom(system_id, name, content, user.name)
    vulnfeeds.look()
    return access.view(user, system)


@app.delete("/api/systems/{system_id}/sboms/{sbom_id}")
def delete_sbom(system_id: str, sbom_id: str, user: Annotated[Access, Depends(_sbom_editor)]):
    return access.view(user, inventory.delete_sbom(system_id, sbom_id, user.name))


@app.get("/api/packages")
def list_packages(user: LoggedIn):
    user.need_read("area.sbom")
    return access.packages(user, inventory.packages())


@app.post("/api/packages/export")
def export_packages(body: PackageChoice, user: LoggedIn):
    """Auswirkung als Tabelle: je Paket, Version und Anwendung eine Zeile, mit Gruppe und Abteilungen"""
    user.need(access.EXPORT)
    user.need_read("area.sbom")
    chosen = {tuple(p) for p in body.packages}
    found = [p for p in access.packages(user, inventory.packages()) if (p["kind"], p["name"]) in chosen]
    systems = [access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])]
    return _download(export.impact(found, systems, body.apps), XLSX, f"auswirkung_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


# ---------- Sicherheitslücken ----------
def _vulns(user: Access, edit: bool = False) -> None:
    user.need_read("area.sbom")
    user.need("area.vulns") if edit else user.need_read("area.vulns")


def _vuln_view(user: Access) -> dict:
    data = inventory.vulnerabilities()
    return {**access.vulnerabilities(user, data["result"]), "feeds": data["feeds"], "manual": data["manual"] if user.edits("area.vulns") else [], "auto": config.VULN_UPDATE, **vulnfeeds.state}


@app.get("/api/vulnerabilities")
def list_vulnerabilities(user: LoggedIn):
    _vulns(user)
    return _vuln_view(user)


@app.post("/api/vulnerabilities/refresh")
def refresh_vulnerabilities(user: LoggedIn):
    _vulns(user, edit=True)
    if not config.VULN_UPDATE:
        raise HTTPException(409, "Das Laden der Listen ist abgeschaltet (VULN_UPDATE).")
    vulnfeeds.refresh()
    return {}


@app.post("/api/vulnerabilities/manual", status_code=201)
def add_vulnerability(body: NewVulnerability, user: LoggedIn):
    _vulns(user, edit=True)
    inventory.add_vulnerability(body.model_dump(), user.name)
    return _vuln_view(user)


@app.delete("/api/vulnerabilities/manual/{entry_id}")
def delete_vulnerability(entry_id: str, user: LoggedIn):
    _vulns(user, edit=True)
    inventory.delete_vulnerability(entry_id, user.name)
    return _vuln_view(user)


@app.post("/api/vulnerabilities/export")
def export_vulnerabilities(body: FindingChoice, user: LoggedIn):
    """Eine Zeile je Lücke, Paket, Version und Anwendung"""
    user.need(access.EXPORT)
    _vulns(user)
    view, wanted = _vuln_view(user), set(body.ids)
    systems = [access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])]
    return _download(export.vulnerabilities({**view, "findings": [f for f in view["findings"] if f["id"] in wanted]}, systems), XLSX, f"sicherheitsluecken_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


# ---------- Bewertung ----------
@app.put("/api/systems/{system_id}/assessment")
def put_assessment(system_id: str, body: Assessment, user: LoggedIn):
    user.enter(system_id)
    user.need("area.vcio")
    return access.view(user, inventory.assess(system_id, body.revision, {k: r.model_dump() for k, r in body.ratings.items()}, user.name))


@app.put("/api/systems/{system_id}/risks")
def put_risks(system_id: str, body: RiskChecks, user: LoggedIn):
    user.enter(system_id)
    user.need("area.risks")
    return access.view(user, inventory.check_risks(system_id, body.revision, {k: c.model_dump() for k, c in body.checks.items()}, user.name))


# ---------- Schnittstelle zur Evaluation ----------
async def _evaluator(request: Request) -> Access | None:
    """Ein Programm meldet sich mit „Authorization: Bearer …“ an (None), sonst zählt das Recht der angemeldeten Person."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        user = current_access(request, await current_user(request))
        user.need("interface.evaluation")
        return user
    if len(config.EVALUATION_TOKEN) < config.MIN_TOKEN:
        raise HTTPException(503, f"Die Schnittstelle ist nicht eingerichtet (EVALUATION_TOKEN mit mindestens {config.MIN_TOKEN} Zeichen).")
    if not hmac.compare_digest(token.strip().encode(), config.EVALUATION_TOKEN.encode()):
        raise HTTPException(401, "Der Schlüssel stimmt nicht.")
    return None


@app.put("/api/interface/evaluation/{system}/tests")
def put_test_results(system: str, body: TestResults, user: Annotated[Access | None, Depends(_evaluator)]):
    """system: Nr. (KI-002), Kennung oder Name der KI-Anwendung"""
    if user:
        user.enter(next((s["id"] for s in inventory.list_all() if system.casefold() in (s["id"], s["number"].casefold(), s["values"]["name"].casefold())), ""))
    return inventory.take_tests(system, [t.model_dump() for t in body.tests], user.name if user else "Evaluation (Schnittstelle)")


# ---------- Export ----------
def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/export")
def export_list(user: LoggedIn):
    user.need(access.EXPORT)
    systems = [access.view(user, inventory.get(s["id"])) for s in inventory.list_all() if user.covers(s["id"])]
    return _download(export.workbook(systems, user, inventory.risk_setup()), XLSX,
                     f"ki-anwendungen_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


def _export_view(system_id: str, user: Access) -> tuple[dict, str]:
    user.enter(system_id)
    user.need(access.EXPORT)
    system = access.view(user, inventory.get(system_id))
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", system["values"]["name"]).strip("-.") or "anwendung"
    return system, f"{system['number']}_{name}"


@app.get("/api/systems/{system_id}/export")
def export_system(system_id: str, user: LoggedIn):
    system, name = _export_view(system_id, user)
    return _download(export.markdown(system, user, inventory.risk_setup()).encode(), "text/markdown; charset=utf-8", f"{name}.md")


@app.get("/api/systems/{system_id}/pdf")
def export_pdf(system_id: str, user: LoggedIn):
    system, name = _export_view(system_id, user)
    found = None
    if user.reads("area.sbom") and user.reads("area.vulns") and any(f["checked_at"] for f in inventory.vulnerabilities()["feeds"]):
        found = [f for f in access.vulnerabilities(user, inventory.vulnerabilities()["result"])["findings"] if any(system_id in h["systems"] for h in f["hits"])]
    return _download(pdf.excerpt(system, user, inventory.risk_setup(), found, VERSION), "application/pdf", f"{name}.pdf")


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
