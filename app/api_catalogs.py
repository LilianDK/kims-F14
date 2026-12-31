"""Schnittstellen über alle KI-Anwendungen: Datenkatalog, Vorgaben, Pakete und Sicherheitslücken"""

import hashlib
import io
import zipfile
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

import access
import catalogs
import config
import export
import datasets
import inventory
import model
import package
import pdf_guide
import schema
import sources
import standardfeed
import standards
import structure
import texts
import vulnfeeds
from access import Access
from models import AttributeKind, ClearFindings, FindingChoice, NewSource, NewVulnerability, PackageChoice, SourceUpdate, StandardChecks
from web import Admin, LoggedIn, download, editable, excel, visible

api = APIRouter()


# ---------- Datenkatalog ----------
def _sources(user: Access) -> dict:
    user.need_read("source.name")
    keys = user.dataset_fields()
    datasets_ = [{"system": i, **access.dataset(user, d)} for i, found in catalogs.all_datasets().items() if user.covers(i) for d in found] if "dataset_name" in keys else []
    return {"sources": access.source_list(user, catalogs.all_sources()), "datasets": datasets_}


def _objects(user: Access) -> list[dict]:
    """Attribute von KIMS selbst. Felder, die die Rolle nicht lesen darf, fehlen auch hier."""
    hidden = {name: {f["label"] for f in found if not user.reads(f"{right}.{f['key']}")}
              for name, right, found in [("system", "field", schema.FIELDS), ("dataset", "dataset", datasets.FIELDS), ("source", "source", sources.FIELDS)]}
    return model.catalogue([f for f in schema.FIELDS if "id" in f], hidden)


def _attributes(user: Access) -> list[dict]:
    """Datenmodell je sichtbarer Anwendung. Ohne bekanntes Datenmodell bleibt die Liste leer, damit die Lücke zu sehen ist."""
    user.need_read("source.name")
    names = {s["id"]: s["values"]["name"] for s in inventory.list_all() if user.covers(s["id"])}
    found = [{"system": i, "name": name, **({"stand": "", "objects": _objects(user)} if name == structure.OWN else structure.of(name) or {"stand": "", "objects": []})} for i, name in names.items()]
    if structure.OWN not in names.values():
        found = [{"system": "", "name": "KIMS", "stand": "", "objects": _objects(user)}, *found]
    chosen = catalogs.attribute_kinds()
    for a in (a for m in found for o in m["objects"] for a in o["attributes"]):
        a |= {"kind": chosen.get(a["id"], a["kind"]), "chosen": a["id"] in chosen}
    return found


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
    kept = [i for s in catalogs.all_sources() if s["id"] == source_id for i in s["systems"] if not user.covers(i)]
    return [*(sent or []), *kept]


def _enter_source(user: Access, source_id: str) -> None:
    if source_id not in {s["id"] for s in access.source_list(user, catalogs.all_sources())}:
        raise HTTPException(404, "Diesen Eintrag im Datenkatalog gibt es nicht.")


@api.get("/api/sources")
def list_sources(user: LoggedIn):
    return _sources(user)


@api.get("/api/sources/attributes")
def list_attributes(user: LoggedIn):
    return texts.supplied(_attributes(user))


@api.put("/api/sources/attributes/kind")
def put_attribute_kind(body: AttributeKind, user: LoggedIn):
    """Von Hand festlegen, ob ein Attribut fachlich oder technisch ist. Leer: wieder der Vorschlag"""
    user.need("source.name")
    if not any(a["id"] == body.id for m in _attributes(user) for o in m["objects"] for a in o["attributes"]):
        raise HTTPException(404, "Dieses Attribut gibt es nicht.")
    catalogs.save_attribute_kind(body.id, body.kind, user.name)
    return next(a for m in texts.supplied(_attributes(user)) for o in m["objects"] for a in o["attributes"] if a["id"] == body.id)


@api.post("/api/sources", status_code=201)
def add_source(body: NewSource, user: LoggedIn):
    user.need("source.name")
    editable(user, "source", body.values)
    return {"id": catalogs.save_source("", 0, body.values, _linked(user, body.systems), user.name), **_sources(user)}


@api.put("/api/sources/{source_id}")
def put_source(source_id: str, body: SourceUpdate, user: LoggedIn):
    if not body.values and body.systems is None or not user.reads("source.name"):
        user.need("source.name")
    editable(user, "source", body.values)
    if body.systems is not None:
        user.need(f"source.{sources.SYSTEMS}")
    _enter_source(user, source_id)
    return {"id": catalogs.save_source(source_id, body.revision, body.values, _linked(user, body.systems, source_id), user.name), **_sources(user)}


@api.delete("/api/sources/{source_id}")
def delete_source(source_id: str, user: LoggedIn):
    user.need("source.name")
    _enter_source(user, source_id)
    if any(not user.covers(i) for s in catalogs.all_sources() if s["id"] == source_id for i in s["systems"]):
        raise HTTPException(409, "Auch andere KI-Anwendungen nutzen diesen Eintrag. Bitte nur die eigene Zuordnung entfernen.")
    catalogs.delete_source(source_id, user.name)
    return _sources(user)


@api.get("/api/sources/export")
def export_sources(user: LoggedIn):
    user.need(access.EXPORT)
    found = _sources(user)
    systems = visible(user)
    return excel(export.sources(texts.show(found), texts.supplied(_attributes(user)), systems, user), "datenkatalog")


def _yaml_catalog(user: Access) -> dict:
    return package.catalog(_attributes(user), structure.OWN)


@api.get("/api/sources/export.yaml")
def export_yaml(user: LoggedIn):
    """Alles aus dem Datenkatalog in einer Datei: Attribute, Einträge und Datensätze, soweit die Rolle sie lesen darf"""
    user.need(access.EXPORT)
    content, found = _yaml_catalog(user), _sources(user)
    data = package.to_yaml({**content, "entries": [{**{k: s[k] for k in ("id", "number", "revision", "systems")}, **package.values("sources", s["values"])} for s in found["sources"]],
                            "datasets": [{**{k: d[k] for k in ("id", "number", "role", "test_id", "revision")}, "system_id": d["system"], **d["values"]} for d in found["datasets"]]})
    package.note(user.name, "catalog", "all", len(found["sources"]) + len(found["datasets"]), 1, hashlib.sha256(data).hexdigest())
    return download(data, "application/yaml", f"kims-datenkatalog_{datetime.now():%Y%m%d}.yaml")


@api.get("/api/sources/export.odcs.zip")
def export_odcs(user: LoggedIn):
    """Je Anwendung ein Datenvertrag nach dem Open Data Contract Standard, für Kataloge wie DataHub und OpenMetadata"""
    user.need(access.EXPORT)
    out = io.BytesIO()
    contracts = package.odcs(_yaml_catalog(user))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        for name, contract in contracts:
            file.writestr(name, package.to_yaml(contract))
    package.note(user.name, "odcs", "all", 0, len(contracts), hashlib.sha256(out.getvalue()).hexdigest())
    return download(out.getvalue(), "application/zip", f"kims-odcs_{datetime.now():%Y%m%d}.zip")


@api.get("/api/export/package.zip")
def export_package(user: Admin, system: str = ""):
    """Alles, was KIMS speichert, als ein Paket. system: nur diese KI-Anwendung. Enthält auch, was andere Rollen nicht lesen dürfen, deshalb nur für Admins."""
    user.need(access.EXPORT)
    chosen = inventory.get(system) if system else None
    content = _yaml_catalog(user)
    file = package.build(content, chosen, user.name)
    name = f"{chosen['number']}_{package.plain(chosen['values']['name'])}" if chosen else "gesamt"
    return StreamingResponse(iter(lambda: file.read(1 << 20), b""), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="kims_{name}_{datetime.now():%Y%m%d}.zip"'}, background=BackgroundTask(file.close))


@api.get("/api/export/migration.pdf")
def migration_guide(user: LoggedIn, lang: Literal["de", "en"] = "de"):
    user.need(access.EXPORT)
    return download(pdf_guide.document("migration", lang), "application/pdf", "kims-migrationshandbuch.pdf" if lang == "de" else "kims-migration-guide.pdf")


@api.get("/api/export/mapping.ods")
def mapping_sheet(user: LoggedIn):
    user.need(access.EXPORT)
    return download((pdf_guide.DOCS / "kims-datenkatalog-mapping-vorlage.ods").read_bytes(), "application/vnd.oasis.opendocument.spreadsheet", "kims-datenkatalog-mapping-vorlage.ods")


# ---------- Vorgaben ----------
def _enter_scope(user: Access, system_id: str) -> None:
    if system_id != standards.ORG:
        user.enter(system_id)


@api.get("/api/standards")
def get_standards(user: LoggedIn):
    user.need_read("area.standards")
    data = catalogs.standards_view()
    who = user.reads("area.history")
    checks = {s: {i: c if who else {**c, "user": ""} for i, c in entries.items()} for s, entries in data["checks"].items() if s == standards.ORG or user.covers(s)}
    return {**data, "checks": checks, "feed": {k: v for k, v in data["feed"].items() if k != "links"}, "standards": standards.STANDARDS, "states": standards.STATES, "goals": {k: label for k, (_, label) in standards.GOALS.items()},
            "high": standards.HIGH, "max_note": standards.MAX_NOTE, "auto": config.STANDARDS_UPDATE, "org_editable": user.edits("area.standards") and user.scope == "all", **standardfeed.state}


@api.get("/api/standards/guidance/{requirement_id}")
def get_guidance(requirement_id: str, user: LoggedIn):
    user.need_read("area.standards")
    return {"text": catalogs.guidance(requirement_id)}


@api.put("/api/standards/checks")
def put_standard_checks(body: StandardChecks, user: LoggedIn):
    user.need("area.standards")
    _enter_scope(user, body.system)
    if body.system == standards.ORG and user.scope != "all":
        raise HTTPException(403, "Den Stand der Organisation ändern nur Rollen, die alle Anwendungen sehen.")
    return catalogs.save_checks(body.system, [i.model_dump() for i in body.items], user.name)


@api.post("/api/standards/refresh")
def refresh_standards(user: LoggedIn):
    user.need("area.standards")
    if not config.STANDARDS_UPDATE:
        raise HTTPException(409, "Das Laden ist abgeschaltet (STANDARDS_UPDATE).")
    standardfeed.refresh()
    return {}


@api.get("/api/standards/export")
def export_standards(user: LoggedIn, system: str = standards.ORG):
    user.need(access.EXPORT)
    user.need_read("area.standards")
    _enter_scope(user, system)
    systems = visible(user)
    return excel(export.standards(texts.show(catalogs.standards_view()), system, systems), "vorgaben")


# ---------- Pakete ----------
@api.get("/api/packages")
def list_packages(user: LoggedIn):
    user.need_read("area.sbom")
    return texts.Reply(access.packages(user, inventory.packages()))


@api.post("/api/packages/export")
def export_packages(body: PackageChoice, user: LoggedIn):
    """Auswirkung als Tabelle: je Paket, Version und Anwendung eine Zeile, mit Gruppe und Abteilungen"""
    user.need(access.EXPORT)
    user.need_read("area.sbom")
    chosen = {tuple(p) for p in body.packages}
    found = [p for p in access.packages(user, inventory.packages()) if (p["kind"], p["name"]) in chosen]
    systems = visible(user)
    return excel(export.impact(found, systems, body.apps), "auswirkung")


# ---------- Sicherheitslücken ----------
def _vulns(user: Access, edit: bool = False) -> None:
    user.need_read("area.sbom")
    user.need("area.vulns") if edit else user.need_read("area.vulns")


def _vuln_view(user: Access) -> dict:
    data = catalogs.vulnerabilities()
    return {**access.vulnerabilities(user, data["result"]), "feeds": data["feeds"], "manual": data["manual"] if user.edits("area.vulns") else [], "auto": config.VULN_UPDATE, **vulnfeeds.state}


@api.get("/api/vulnerabilities")
def list_vulnerabilities(user: LoggedIn):
    _vulns(user)
    return texts.Reply(_vuln_view(user))


@api.post("/api/vulnerabilities/refresh")
def refresh_vulnerabilities(user: LoggedIn):
    _vulns(user, edit=True)
    if not config.VULN_UPDATE:
        raise HTTPException(409, "Das Laden der Listen ist abgeschaltet (VULN_UPDATE).")
    vulnfeeds.loop.refresh()
    return {}


@api.post("/api/vulnerabilities/manual", status_code=201)
def add_vulnerability(body: NewVulnerability, user: LoggedIn):
    _vulns(user, edit=True)
    catalogs.add_vulnerability(body.model_dump(), user.name)
    return _vuln_view(user)


@api.delete("/api/vulnerabilities/manual/{entry_id}")
def delete_vulnerability(entry_id: str, user: LoggedIn):
    _vulns(user, edit=True)
    catalogs.delete_vulnerability(entry_id, user.name)
    return _vuln_view(user)


@api.post("/api/vulnerabilities/cleared", status_code=201)
def clear_findings(body: ClearFindings, user: LoggedIn):
    _vulns(user, edit=True)
    for system_id in {h.system for h in body.hits}:
        user.enter(system_id)
    catalogs.clear_findings(body.vuln, [h.model_dump() for h in body.hits], body.reason, user.name)
    return _vuln_view(user)


@api.delete("/api/vulnerabilities/cleared/{mark_id}")
def reopen_finding(mark_id: str, user: LoggedIn):
    _vulns(user, edit=True)
    user.enter(catalogs.cleared_system(mark_id))
    catalogs.reopen_finding(mark_id, user.name)
    return _vuln_view(user)


@api.post("/api/vulnerabilities/export")
def export_vulnerabilities(body: FindingChoice, user: LoggedIn):
    """Eine Zeile je Lücke, Paket, Version und Anwendung"""
    user.need(access.EXPORT)
    _vulns(user)
    view, wanted = _vuln_view(user), set(body.ids)
    systems = visible(user)
    return excel(export.vulnerabilities(texts.show({**view, "findings": [f for f in view["findings"] if f["id"] in wanted]}), systems), "sicherheitsluecken")
