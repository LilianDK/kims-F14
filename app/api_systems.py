"""Schnittstellen zu einer KI-Anwendung: Factsheet, Dokumentation, Datensätze, SBOMs, Bewertung, Testergebnisse und Auszüge"""
import hmac
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

import access
import assist
import catalogs
import causes
import config
import criteria
import datasets
import export
import inventory
import materials
import pdf
import reports
import sbom
import schema
import texts
import trail
import vulnfeeds
from access import Access, current_access
from models import Assessment, Assist, ChapterText, DatasetDocs, DatasetUpdate, Generate, MeasureUpdate, NewDataset, NewMeasure, NewSystem, Revision, RiskChecks, SystemUpdate, TestResults
from portal import current_user
import web
from web import LoggedIn, VERSION, detailed, download, editable, excel, visible

api = APIRouter()


# ---------- Inventar ----------
@api.get("/api/systems")
def list_systems(user: LoggedIn):
    return texts.Reply(visible(user))           # fertig als Antwort, sonst geht FastAPI jeden Wert noch einmal einzeln durch


@api.post("/api/systems", status_code=201)
def create_system(body: NewSystem, user: LoggedIn):
    user.need("action.create")
    editable(user, "field", body.values, ("name", "eu_ai"))
    system = inventory.create(body.values, user.name)
    access.join(system["id"], user.name)
    return access.view(user, system)


@api.get("/api/systems/{system_id}")
def get_system(system_id: str, user: LoggedIn):
    user.enter(system_id)
    return access.view(user, inventory.get(system_id))


@api.put("/api/systems/{system_id}")
def update_system(system_id: str, body: SystemUpdate, user: LoggedIn):
    """Nicht mitgeschickte Felder bleiben, wie sie sind."""
    user.enter(system_id)
    values = {k: v for k, v in body.values.items() if k != "eu_ai"}      # ergibt sich immer aus den Merkmalen
    editable(user, "field", values)
    if not values:
        raise HTTPException(403, f"Die Rolle „{user.role}“ darf hier nichts ändern.")
    return access.view(user, inventory.update(system_id, body.revision, values, user.name, body.ai))


@api.post("/api/systems/{system_id}/review")
def review_system(system_id: str, body: Revision, user: LoggedIn):
    user.enter(system_id)
    user.need("action.review")
    return access.view(user, inventory.review(system_id, body.revision, user.name))


@api.delete("/api/systems/{system_id}")
def delete_system(system_id: str, user: LoggedIn):
    user.enter(system_id)
    user.need("action.delete")
    inventory.delete(system_id, user.name)
    return {}


@api.post("/api/systems/{system_id}/criteria")
async def generate_criteria(system_id: str, body: Generate, user: LoggedIn):
    user.enter(system_id)
    ids = criteria.IDS if body.criteria is None else [i for i in body.criteria if i in criteria.IDS]
    user.need("action.generate", *[f"field.{i}{part}" for i in ids for part in ("", "_reason")])
    for key in criteria.INPUTS:         # die KI bekommt nur, was die Person selbst lesen darf
        user.need_read(f"field.{key}")
    return access.view(user, await inventory.generate_criteria(system_id, body.revision, body.criteria, user.name))


@api.post("/api/systems/{system_id}/criteria/{criterion}/confirm")
def confirm_criterion(system_id: str, criterion: str, body: Revision, user: LoggedIn):
    user.enter(system_id)
    user.need("action.confirm")
    if criterion in criteria.IDS:
        user.need(f"field.{criterion}", f"field.{criterion}_reason")
    return access.view(user, inventory.confirm_criterion(system_id, body.revision, criterion, user.name))


@api.post("/api/systems/{system_id}/assist/{field}")
async def assist_field(system_id: str, field: str, body: Assist, user: LoggedIn):
    """Vorschlag oder Einschätzung der KI zu einem Feld. Gespeichert wird erst mit dem Factsheet."""
    user.enter(system_id)
    user.need("action.generate", *[f"field.{k}" for k in assist.FIELDS.get(field, ())])
    if field not in assist.KINDS or (body.mode == "check" and assist.KINDS[field] != "text"):
        raise HTTPException(404, "Dafür gibt es keine KI-Hilfe.")
    for key in criteria.INPUTS:         # die KI bekommt nur, was die Person selbst lesen darf
        user.need_read(f"field.{key}")
    editable(user, "field", body.values)
    return await inventory.assist_field(system_id, field, body, user.fields(), user.name)


@api.post("/api/systems/{system_id}/assist/{field}/confirm")
def confirm_field(system_id: str, field: str, body: Revision, user: LoggedIn):
    user.enter(system_id)
    user.need("action.confirm", *[f"field.{k}" for k in assist.FIELDS.get(field, ())])
    return access.view(user, inventory.confirm_field(system_id, body.revision, field, user.name))


# ---------- Dokumentation ----------
@api.put("/api/systems/{system_id}/chapters/{chapter}")
def put_chapter(system_id: str, chapter: str, body: ChapterText, user: LoggedIn):
    user.enter(system_id)
    if chapter in schema.CHAPTER_IDS:
        user.need(f"chapter.{chapter}")
    return access.view(user, inventory.save_chapter(system_id, chapter, body.version, body.text, user.name))


@api.get("/api/systems/{system_id}/chapters/{chapter}/versions")
def get_chapter_versions(system_id: str, chapter: str, user: LoggedIn):
    user.enter(system_id)
    if chapter in schema.CHAPTER_IDS:
        user.need_read(f"chapter.{chapter}")
    return inventory.chapter_versions(system_id, chapter)


# ---------- Datensätze ----------
@api.post("/api/systems/{system_id}/datasets", status_code=201)
def add_dataset(system_id: str, body: NewDataset, user: LoggedIn):
    user.enter(system_id)
    user.need("dataset.dataset_name")
    editable(user, "dataset", body.values)
    return access.view(user, inventory.add_dataset(system_id, body.role, body.test_id, body.values, user.name))


@api.put("/api/systems/{system_id}/datasets/{dataset_id}")
def update_dataset(system_id: str, dataset_id: str, body: DatasetUpdate, user: LoggedIn):
    user.enter(system_id)
    if not body.values or not any(user.edits(f"dataset.{k}") for k in datasets.LIMITS):
        user.need("dataset.dataset_name")
    editable(user, "dataset", body.values)
    return access.view(user, inventory.update_dataset(system_id, dataset_id, body.revision, body.values, user.name))


@api.delete("/api/systems/{system_id}/datasets/{dataset_id}")
def delete_dataset(system_id: str, dataset_id: str, user: LoggedIn):
    user.enter(system_id)
    user.need("dataset.dataset_name")
    return access.view(user, inventory.delete_dataset(system_id, dataset_id, user.name))


# ---------- SBOMs ----------
def _sbom_editor(system_id: str, user: LoggedIn) -> Access:
    """Vor dem Lesen der Datei prüfen"""
    user.enter(system_id)
    user.need("area.sbom")
    return user


@api.put("/api/systems/{system_id}/sboms/{name}")
def put_sbom(system_id: str, name: str, user: Annotated[Access, Depends(_sbom_editor)], content: Annotated[bytes, Depends(web.body(lambda: sbom.MAX_BYTES))]):
    system = inventory.add_sbom(system_id, name, content, user.name)
    vulnfeeds.loop.wake()
    return access.view(user, system)


@api.delete("/api/systems/{system_id}/sboms/{sbom_id}")
def delete_sbom(system_id: str, sbom_id: str, user: Annotated[Access, Depends(_sbom_editor)]):
    return access.view(user, inventory.delete_sbom(system_id, sbom_id, user.name))


# ---------- Bewertung ----------
@api.put("/api/systems/{system_id}/assessment")
def put_assessment(system_id: str, body: Assessment, user: LoggedIn):
    user.enter(system_id)
    user.need("area.vcio")
    return access.view(user, inventory.assess(system_id, body.revision, {k: r.model_dump() for k, r in body.ratings.items()}, user.name))


@api.put("/api/systems/{system_id}/risks")
def put_risks(system_id: str, body: RiskChecks, user: LoggedIn):
    user.enter(system_id)
    user.need("area.risks")
    return access.view(user, inventory.check_risks(system_id, body.revision, {k: c.model_dump() for k, c in body.checks.items()}, user.name, lambda ref: user.reads(causes.right(ref))))


@api.get("/api/systems/{system_id}/causes")
def get_causes(system_id: str, user: LoggedIn):
    """Modelle, Daten und Pakete, die als Ursache eines Risikos in Frage kommen"""
    user.enter(system_id)
    user.need("area.risks")
    return [o for o in inventory.cause_options(system_id) if user.reads(causes.right(o["ref"]))]


def _measure(body: NewMeasure, user: Access) -> dict:
    user.need("area.risks")
    if body.requirements is not None:
        user.need_read("area.standards")
    return body.model_dump(exclude={"revision"} | ({"requirements"} if body.requirements is None else set()))


@api.post("/api/systems/{system_id}/measures", status_code=201)
def add_measure(system_id: str, body: NewMeasure, user: LoggedIn):
    user.enter(system_id)
    return access.view(user, inventory.save_measure(system_id, "", 0, _measure(body, user), user.name))


@api.put("/api/systems/{system_id}/measures/{measure_id}")
def put_measure(system_id: str, measure_id: str, body: MeasureUpdate, user: LoggedIn):
    user.enter(system_id)
    return access.view(user, inventory.save_measure(system_id, measure_id, body.revision, _measure(body, user), user.name))


@api.delete("/api/systems/{system_id}/measures/{measure_id}")
def delete_measure(system_id: str, measure_id: str, user: LoggedIn):
    user.enter(system_id)
    user.need("area.risks")
    return access.view(user, inventory.delete_measure(system_id, measure_id, user.name))


# ---------- Berichte zu Evaluation und Performance ----------
def _chapter(level: str):
    """Vor dem Lesen der Datei prüfen: Ein Bericht gehört zu seinem Kapitel und folgt dessen Rechten"""
    def check(system_id: str, chapter: str, user: LoggedIn) -> Access:
        user.enter(system_id)
        if chapter in schema.CHAPTER_IDS:
            (user.need if level == "edit" else user.need_read)(f"chapter.{chapter}")
        return user
    return check


@api.put("/api/systems/{system_id}/reports/{chapter}/{name}", status_code=201)
def add_report(system_id: str, chapter: str, name: str, user: Annotated[Access, Depends(_chapter("edit"))], content: Annotated[bytes, Depends(web.body(lambda: materials.MAX_FILE))]):
    return access.view(user, inventory.add_report(system_id, chapter, name, content, user.name))


def _report(system_id: str, report_id: str, user: Access, level: str) -> dict:
    user.enter(system_id)
    if not any(user.reads(f"chapter.{c}") for c in reports.CHAPTERS):
        user.need_read(f"chapter.{reports.CHAPTERS[0]}")            # wer keine Berichte sieht, erfährt auch nicht, ob es einen gibt
    found = inventory.report(system_id, report_id)
    (user.need if level == "edit" else user.need_read)(f"chapter.{found['chapter']}")
    return found


@api.get("/api/systems/{system_id}/reports/{report_id}")
def get_report(system_id: str, report_id: str, user: LoggedIn):
    found = _report(system_id, report_id, user, "read")
    return download(found["content"], found["type"], re.sub(r"[^A-Za-z0-9._-]+", "-", found["name"]).strip("-."))


@api.delete("/api/systems/{system_id}/reports/{report_id}")
def delete_report(system_id: str, report_id: str, user: LoggedIn):
    _report(system_id, report_id, user, "edit")
    return access.view(user, inventory.remove_report(system_id, report_id, user.name))


# ---------- Schnittstellen für Programme ----------
def _program(right: str, key: str, name: str):
    """Ein Programm meldet sich mit „Authorization: Bearer …“ an (None), sonst zählt das Recht der angemeldeten Person."""
    async def check(request: Request) -> Access | None:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            user = current_access(request, await current_user(request))
            user.need(right)
            return user
        wanted = getattr(config, key)
        if len(wanted) < config.MIN_TOKEN:
            raise HTTPException(503, f"Die Schnittstelle ist nicht eingerichtet ({key} mit mindestens {config.MIN_TOKEN} Zeichen).")
        if not hmac.compare_digest(token.strip().encode(), wanted.encode()):
            raise HTTPException(401, "Der Schlüssel stimmt nicht.")
        trail.identify(name, "", f"{request.method} {request.scope['route'].path}", trail.INTERFACE)
        return None
    return check


EVALUATION, DATASETS = "Evaluation (Schnittstelle)", "docsi data (Schnittstelle)"
Evaluator, DatasetSource = Annotated[Access | None, Depends(_program("interface.evaluation", "EVALUATION_TOKEN", EVALUATION))], Annotated[Access | None, Depends(_program("interface.data", "DATASETS_TOKEN", DATASETS))]


@api.put("/api/interface/evaluation/{system}/tests")
def put_test_results(system: str, body: TestResults, user: Evaluator):
    """system: Nr. (KI-002), Kennung oder Name der KI-Anwendung"""
    if user:
        user.enter(inventory.by_name(system))
    return inventory.take_tests(system, [t.model_dump() for t in body.tests], user.name if user else EVALUATION)


@api.get("/api/interface/datasets/systems")
def list_for_datasets(user: DatasetSource):
    """Auswahl in docsi data: zu welchem KI-System ein Datensatz gehört"""
    return [{"number": s["number"], "name": s["values"]["name"]} for s in inventory.list_all() if not user or user.covers(s["id"])]


@api.put("/api/interface/datasets/{system}")
def put_dataset_docs(system: str, body: DatasetDocs, user: DatasetSource):
    """Ganzer Stand der Dokumentation zu den Datensätzen eines KI-Systems. system wie bei den Testergebnissen"""
    system_id = inventory.by_name(system)
    if user:
        user.enter(system_id)
    return inventory.take_dataset_docs(system_id, [d.model_dump() for d in body.datasets], user.name if user else DATASETS)


# ---------- Export ----------
@api.get("/api/export")
def export_list(user: LoggedIn):
    user.need(access.EXPORT)
    return excel(export.workbook(detailed(user), user, catalogs.risk_setup()), "ki-anwendungen")


def _export_view(system_id: str, user: Access) -> tuple[dict, str]:
    user.enter(system_id)
    user.need(access.EXPORT)
    system = texts.show(access.view(user, inventory.get(system_id)))
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", system["values"]["name"]).strip("-.") or "anwendung"
    return system, f"{system['number']}_{name}"


@api.get("/api/systems/{system_id}/export")
def export_system(system_id: str, user: LoggedIn):
    system, name = _export_view(system_id, user)
    return download(export.markdown(system, user, catalogs.risk_setup()).encode(), "text/markdown; charset=utf-8", f"{name}.md")


@api.get("/api/systems/{system_id}/pdf")
def export_pdf(system_id: str, user: LoggedIn):
    system, name = _export_view(system_id, user)
    found, cleared = None, 0
    if user.reads("area.sbom") and user.reads("area.vulns") and any(f["checked_at"] for f in catalogs.vulnerabilities()["feeds"]):
        known = access.vulnerabilities(user, catalogs.vulnerabilities()["result"])
        found = [f for f in known["findings"] if any(system_id in h["systems"] for h in f["hits"])]
        cleared = len({m["vuln"] for m in known["cleared"] if m["system_id"] == system_id})
    return download(pdf.excerpt(system, user, catalogs.risk_setup(), found, cleared, VERSION), "application/pdf", f"{name}.pdf")
