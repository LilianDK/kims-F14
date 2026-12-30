"""KIMS-F14 · Inventar und Dokumentation der KI-Anwendungen.

Aufbau:
  schema.py     Datenmodell: 12 Felder des Factsheets und Kapitel der Dokumentation
  inventory.py  Speichern in SQLite, mit Versionen und Protokoll
  seed/         Anwendungen, die beim ersten Start angelegt werden
  datasets.py   Test-, Validierungs- und Trainingsdatensätze der KI-Systeme
  sbom.py       SBOMs lesen und Pakete über alle KI-Anwendungen vergleichen
  vcio.py       Bewertung nach VDE SPEC 90012, Grundlage des Management-Reports
  criteria.py   Prüfung der Merkmale nach Art. 3 Nr. 1 KI-Verordnung
  llm.py        Aufruf des On-Prem-LLM
  prompts.py    Prompt dafür, von Admins änderbar
  risks.py      Risikokatalog mit den Gruppen Macro, MITRE und Additional Risks
  portal.py     Anmeldung und Rolle aus app-portal
  export.py     Excel- und Markdown-Export
  static/       Oberfläche (Aussehen: static/css/theme.css)
"""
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

import config
import criteria
import datasets
import export
import inventory
import llm
import risks
import sbom
import schema
import vcio
from models import Assessment, ChapterText, DatasetUpdate, Generate, NewDataset, NewSystem, Revision, RiskChecks, SystemUpdate
from portal import User, admin_user, current_user

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…)
CSP = "default-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    inventory.init()
    yield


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

LoggedIn = Annotated[User, Depends(current_user)]
Admin = Annotated[User, Depends(admin_user)]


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
    return {"name": user.name, "admin": user.is_admin, "build": BUILD}


@app.get("/api/release-notes")
def release_notes(_user: LoggedIn):
    return {"version": VERSION, "markdown": (HERE / "RELEASE_NOTES.md").read_text(encoding="utf-8")}


@app.get("/api/schema")
def get_schema(_user: LoggedIn):
    return {"fields": schema.FIELDS, "limits": schema.LIMITS, "chapters": schema.CHAPTERS, "countings": schema.COUNTINGS, "not_supplied": schema.NOT_SUPPLIED,
            "criteria": criteria.CRITERIA, "criteria_fields": schema.CRITERIA_FIELDS, "ai": bool(config.LLM_BASE_URL),
            "package_kinds": sbom.KINDS, "dataset_fields": datasets.FIELDS, "dataset_limits": datasets.LIMITS, "vcio": {"model": vcio.MODEL, "source": vcio.SOURCE},
            "risks": {"catalog": risks.CATALOG, "states": risks.STATES, "groups": risks.GROUPS}}


# ---------- Inventar ----------
@app.get("/api/systems")
def list_systems(_user: LoggedIn):
    return inventory.list_all()


@app.post("/api/systems", status_code=201)
def create_system(body: NewSystem, user: LoggedIn):
    return inventory.create(body.values, user.name)


@app.get("/api/systems/{system_id}")
def get_system(system_id: str, _user: LoggedIn):
    return inventory.get(system_id)


@app.put("/api/systems/{system_id}")
def update_system(system_id: str, body: SystemUpdate, user: LoggedIn):
    return inventory.update(system_id, body.revision, body.values, user.name)


@app.post("/api/systems/{system_id}/review")
def review_system(system_id: str, body: Revision, user: LoggedIn):
    return inventory.review(system_id, body.revision, user.name)


@app.delete("/api/systems/{system_id}")
def delete_system(system_id: str, user: Admin):
    inventory.delete(system_id, user.name)
    return {}


@app.post("/api/systems/{system_id}/criteria")
async def generate_criteria(system_id: str, body: Generate, user: LoggedIn):
    return await inventory.generate_criteria(system_id, body.revision, body.criteria, user.name)


@app.post("/api/systems/{system_id}/criteria/{criterion}/confirm")
def confirm_criterion(system_id: str, criterion: str, body: Revision, user: LoggedIn):
    return inventory.confirm_criterion(system_id, body.revision, criterion, user.name)


# ---------- Verwaltung ----------
@app.get("/api/prompt")
def get_prompt(_user: Admin):
    return inventory.prompt_view()


@app.put("/api/prompt")
def put_prompt(body: ChapterText, user: Admin):
    return inventory.save_prompt(body.version, body.text, user.name)


# ---------- Dokumentation ----------
@app.put("/api/systems/{system_id}/chapters/{chapter}")
def put_chapter(system_id: str, chapter: str, body: ChapterText, user: LoggedIn):
    return inventory.save_chapter(system_id, chapter, body.version, body.text, user.name)


@app.get("/api/systems/{system_id}/chapters/{chapter}/versions")
def get_chapter_versions(system_id: str, chapter: str, _user: LoggedIn):
    return inventory.chapter_versions(system_id, chapter)


# ---------- Datensätze ----------
@app.post("/api/systems/{system_id}/datasets", status_code=201)
def add_dataset(system_id: str, body: NewDataset, user: LoggedIn):
    return inventory.add_dataset(system_id, body.role, body.test_id, body.values, user.name)


@app.put("/api/systems/{system_id}/datasets/{dataset_id}")
def update_dataset(system_id: str, dataset_id: str, body: DatasetUpdate, user: LoggedIn):
    return inventory.update_dataset(system_id, dataset_id, body.revision, body.values, user.name)


@app.delete("/api/systems/{system_id}/datasets/{dataset_id}")
def delete_dataset(system_id: str, dataset_id: str, user: LoggedIn):
    return inventory.delete_dataset(system_id, dataset_id, user.name)


# ---------- SBOMs und Pakete ----------
async def _body(request: Request) -> bytes:
    """Datei lesen und abbrechen, sobald sie zu groß wird."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > sbom.MAX_BYTES:
            raise HTTPException(413, f"Die Datei ist zu groß (höchstens {sbom.MAX_BYTES // 1024 // 1024} MB).")
    return bytes(content)


@app.put("/api/systems/{system_id}/sboms/{name}")
def put_sbom(system_id: str, name: str, user: LoggedIn, content: Annotated[bytes, Depends(_body)]):
    return inventory.add_sbom(system_id, name, content, user.name)


@app.delete("/api/systems/{system_id}/sboms/{sbom_id}")
def delete_sbom(system_id: str, sbom_id: str, user: LoggedIn):
    return inventory.delete_sbom(system_id, sbom_id, user.name)


@app.get("/api/packages")
def list_packages(_user: LoggedIn):
    return inventory.packages()


# ---------- Bewertung ----------
@app.put("/api/systems/{system_id}/assessment")
def put_assessment(system_id: str, body: Assessment, user: LoggedIn):
    return inventory.assess(system_id, body.revision, {k: r.model_dump() for k, r in body.ratings.items()}, user.name)


@app.put("/api/systems/{system_id}/risks")
def put_risks(system_id: str, body: RiskChecks, user: LoggedIn):
    return inventory.check_risks(system_id, body.revision, {k: c.model_dump() for k, c in body.checks.items()}, user.name)


# ---------- Export ----------
def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/export")
def export_list(_user: LoggedIn):
    return _download(export.workbook(inventory.list_all(), inventory.all_datasets(), inventory.all_risk_checks()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     f"ki-anwendungen_{datetime.now():%Y%m%d_%H%M%S}.xlsx")


@app.get("/api/systems/{system_id}/export")
def export_system(system_id: str, _user: LoggedIn):
    system = inventory.get(system_id)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", system["values"]["name"]).strip("-.") or "anwendung"
    return _download(export.markdown(system).encode(), "text/markdown; charset=utf-8", f"{system['number']}_{name}.md")


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
