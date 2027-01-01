"""KIMS-F14 · Inventar und Dokumentation der KI-Anwendungen.

Aufbau:
  web.py        Gemeinsames der Schnittstellen, dazu je Bereich eine Datei:
                api_systems.py, api_catalogs.py, api_chat.py und api_admin.py
  schema.py     Datenmodell: Felder des Factsheets und Kapitel der Dokumentation
  model.py      Eigene Felder aus der Verwaltung und Beschreibung aller Objekte
  store.py      Zugang zu SQLite, Protokoll und Fehlermeldungen
  trail.py      Änderungsprotokoll in der Log-Datenbank: jede Änderung als neue Version, mit Prüfsummen verkettet
  history.py    Änderungsprotokoll lesen, filtern und frühere Stände wiederherstellen
  inventory.py  Speichern der KI-Anwendungen, mit Versionen
  catalogs.py   Speichern der Kataloge, die für alle Anwendungen gelten
  fields.py     Speichern der eigenen Felder
  seed/         Anwendungen, die beim ersten Start angelegt werden
  datasets.py   Test-, Validierungs- und Trainingsdatensätze der KI-Systeme
  sources.py    Datenkatalog über alle KI-Anwendungen
  standards.py  Vorgabenkatalog: Grundschutz++ und ISO 27001
  feed.py       Listen im Hintergrund laden, Grundlage der beiden nächsten
  standardfeed.py  Grundschutz++ beim BSI laden
  sbom.py       SBOMs lesen und Pakete über alle KI-Anwendungen vergleichen
  versions.py   Versionen je Paketart vergleichen
  vulns.py      Abgleich der SBOMs mit bekannten Sicherheitslücken
  vulnfeeds.py  Listen dafür herunterladen: OSV.dev, NVD, CISA
  vcio.py       Bewertung nach VDE SPEC 90012, Grundlage des Management-Reports
  criteria.py   Prüfung der Merkmale nach Art. 3 Nr. 1 KI-Verordnung
  assist.py     KI-Hilfe beim Ausfüllen: Texte, Risikostufe, Fehlanwendungen
  lang.py       Feste Texte auf Deutsch und Englisch
  texts.py      Eingaben in beiden Sprachen: Übersetzung mit Herkunft, bilingual.py die Regeln dafür, in allen Anwendungen gleich
  llm.py        Aufruf des On-Prem-LLM
  prompts.py    Prompt dafür, von Admins änderbar
  risks.py      Risikokatalog mit den Gruppen Macro, MITRE und Additional Risks
  measures.py   Maßnahmen gegen Risiken als eigene Einträge
  causes.py     Ursachen eines Risikos: Modelle, Pakete und Daten
  ontology.py   Namen der Beziehungen zwischen den Objekten
  graph.py      Graph daraus und die Abfragen, die der Chat stellen darf
  textsearch.py Textsuche für den Chat, auf Wunsch mit Embeddings
  chat.py       Fragen in Abfragen übersetzen, Antworten formulieren und prüfen, chatprompts.py die Prompts dafür
  rules.py      Fragen ohne Sprachmodell nach festen Regeln verstehen
  chatlog.py    Protokoll der Fragen
  settings.py   Einstellungen für KI, Textsuche, Graph und Chat, connections.py Probeaufrufe
  portal.py     Anmeldung aus app-portal
  access.py     Rollen und Rechte bis auf Feldebene
  export.py     Excel- und Markdown-Export
  pdf.py        Auszug einer Anwendung als PDF
  marketing.py  Marketing Material: slide.py die Folie, slidefile.py ihre Dateien, leaflet.py der Zweiseiter, materials.py Bilder, Dateien und Links
  datasetdocs.py Dokumentation der Datensätze aus docsi data, reports.py hochgeladene Berichte zu Evaluation und Performance
  lineage.py    Woher jedes Attribut im Datenkatalog kommt
  static/       Oberfläche (Aussehen: static/css/theme.css)
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import access
import api_admin
import api_catalogs
import api_chat
import api_marketing
import api_systems
import api_trail
import catalogs
import chat
import config
import criteria
import datasets
import inventory
import lang
import llm
import marketing
import materials
import measures
import nesting
import portal
import risks
import reports
import sbom
import schema
import settings
import sources
import standardfeed
import store
import texts
import trail
import vcio
import vulnfeeds
import vulns
from models import RoleChoice
from web import BUILD, HERE, LoggedIn, VERSION

CSP = "default-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    trail.start(store.reading)
    checked = store.stamp()[:-1]          # ohne die Zahl der Schreibvorgänge, denn die meisten ändern beim Start nichts
    with trail.acting(trail.Actor("KIMS", trail.UPDATE)):
        inventory.init()
        access.refresh()
        access.init()
        marketing.seed()
        texts.adopt()
        if store.stamp()[:-1] != checked:       # der Abgleich liest alles, bei vielen Anwendungen dauert er am längsten
            trail.start(store.reading, trail.UPDATE)       # was beim Einrichten an store.writing() vorbeiging
    if config.TRANSLATE:
        texts.worker.start()
    if config.VULN_UPDATE:
        vulnfeeds.loop.start()
    if config.STANDARDS_UPDATE:
        standardfeed.loop.start()
    yield
    texts.worker.stop()
    await portal.close()
    standardfeed.loop.stop()
    vulnfeeds.loop.stop()


# Ohne /docs und /openapi.json: Die Schnittstellen sind nur für die eigene Oberfläche gedacht
app = FastAPI(title="KIMS-F14", version=VERSION, lifespan=lifespan, default_response_class=texts.Reply, docs_url=None, redoc_url=None, openapi_url=None)


app.add_middleware(texts.Incoming)
app.add_middleware(nesting.Limit)        # vor Incoming, das den Inhalt schon liest
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=6)   # die Paketliste hat mehrere Tausend Einträge


@app.middleware("http")
async def guard(request: Request, call_next):
    """Sprache setzen, Schreibzugriffe von fremden Seiten abweisen, Sicherheits-Header setzen, kein veralteter Stand im Browser."""
    lang.use(request.cookies.get(lang.COOKIE))
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        response = JSONResponse({"detail": "Verboten"}, 403)
    else:
        with trail.acting(trail.Actor("KIMS", trail.HUMAN)):        # die Person trägt access.py ein
            response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


STATUS = {store.Invalid: 400, store.NotFound: 404, store.Conflict: 409, store.Unlogged: 503, llm.LLMError: 502}


async def readable_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, STATUS[type(exc)])


for error in STATUS:
    app.add_exception_handler(error, readable_error)


# ---------- Status ----------
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/info")
def info():
    """Ohne Anmeldung erreichbar: nur, was die Seite für Kopfzeile und Portal-Link braucht."""
    return {"version": VERSION, "portal_url": config.PORTAL_PUBLIC_URL, "prototype": config.PROTOTYPE_BANNER}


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
    return {"version": VERSION, "markdown": (HERE / lang.tr("RELEASE_NOTES.md", "RELEASE_NOTES.en.md")).read_text(encoding="utf-8")}


@app.get("/api/schema")
def get_schema(user: LoggedIn):
    def allowed(items, prefix, key="key"):
        return [{**x, "editable": user.edits(f"{prefix}.{x[key]}")} for x in items if user.reads(f"{prefix}.{x[key]}")]
    may = user.reads("area.risks") or user.reads("admin.catalog")
    setup = catalogs.risk_setup() if may else {"catalog": [], "starts": {"revision": 0, "from": []}}
    return {"fields": allowed(schema.FIELDS, "field"), "groups": schema.GROUPS, "sections": schema.sections([f["key"] for f in schema.FIELDS if user.reads(f"field.{f['key']}")]), "test_states": schema.TEST_STATES, "max_result": schema.MAX_RESULT, "limits": {**sources.LIMITS, **schema.LIMITS}, "source_fields": allowed(sources.FIELDS, "source"), "source_groups": sources.GROUPS, "chapters": allowed(schema.CHAPTERS, "chapter", "id"),
            "countings": [c for c in schema.COUNTINGS if all(user.reads(f"field.{k}") for k in c["where"])], "not_supplied": schema.NOT_SUPPLIED,
            "criteria": criteria.CRITERIA, "criteria_fields": allowed(schema.CRITERIA_FIELDS, "field"), "ai": bool(settings.get("llm_url")), "chat": chat.examples(user) if user.reads(access.CHAT) else [],
            "measure_states": measures.STATES if user.reads("area.risks") else {},
            "package_kinds": sbom.KINDS, "severities": vulns.SEVERITIES, "dataset_fields": allowed(datasets.FIELDS, "dataset"), "dataset_limits": datasets.LIMITS,
            "materials": {"types": list(materials.TYPES)}, "reports": {"chapters": reports.CHAPTERS, "types": list(reports.TYPES)}, "dataset_docs": user.reads("dataset.dataset_name"),
            "vcio": {"model": vcio.MODEL if user.reads("area.vcio") else [], "source": vcio.SOURCE},
            "risks": {**setup, "states": risks.STATES, "groups": risks.GROUPS if may else [], "levels": [{"id": i, "label": label} for i, label in risks.LEVELS],
                      "likelihood": risks.LIKELIHOOD, "impact": risks.IMPACT}}


PARTS = (api_systems, api_marketing, api_catalogs, api_chat, api_admin, api_trail)
for part in PARTS:
    app.include_router(part.api)
app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
