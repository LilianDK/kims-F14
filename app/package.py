"""Export in offenen Formaten: der Datenkatalog als YAML und alles zusammen als ZIP. Beschrieben in docs/migration.md, Änderungen am Aufbau erhöhen FORMAT_VERSION.

Gelesen wird jede Tabelle einmal, unabhängig davon, wie viele KI-Anwendungen es gibt. Neue Tabellen kommen von selbst mit, Ausnahmen stehen mit Grund in LEFT_OUT.
Die Feldnamen in data/ sind dieselben wie „key“ im Katalog. Jeder Export steht im Änderungsprotokoll.
"""
import hashlib
import json
import re
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from itertools import batched
from pathlib import Path

import yaml

import access
import criteria
import datasets
import materials
import measures
import ontology
import risks
import schema
import slide
import sources
import standards
import store
import trail
import vulns

FORMAT, FORMAT_VERSION, ODCS_VERSION = "kims-export", 1, "v3.1.0"
VERSION = (Path(__file__).parent / "VERSION").read_text(encoding="utf-8").strip()
TABLE = "CREATE TABLE IF NOT EXISTS exports (id TEXT PRIMARY KEY, at TEXT NOT NULL, user TEXT NOT NULL, kind TEXT NOT NULL, scope TEXT NOT NULL, records INTEGER NOT NULL, files INTEGER NOT NULL, hash TEXT NOT NULL);"
# Tabelle: Objekt im Datenkatalog. Andere Tabellen heißen im Paket wie in der Datenbank
OBJECTS = {"systems": "system", "chapters": "chapter", "datasets": "dataset", "dataset_docs": "dataset_doc", "reports": "report", "sboms": "sbom", "components": "component", "risk_checks": "check", "measures": "measure", "assessments": "assessment", "requirement_checks": "requirement_check", "requirements": "requirement",
           "slides": "slide", "materials": "material", "translations": "translation", "sources": "source", "people": "person", "roles": "role", "prompt_texts": "prompt", "additional_risks": "risk", "audit": "audit", "exports": "export", "settings": "setting"}
LEFT_OUT = {"seeded": "internal marker", "trail_head": "belongs to the change log", "embeddings": "can be recomputed", "vuln_records": "public lists of OSV.dev, NVD and CISA, not data of this application", "sbom_files": "stored as files", "prompts": "no longer used, contained in prompt",
            "chat_log": "personal data with its own retention period"}
SPLIT = {"risk_checks": "risk", "assessments": "indicator", "slides": "part"}         # eine Zeile enthält mehrere Einträge
# Feste Attribute heißen im Datenmodell nach ihrer Bezeichnung. Hier steht das Feld dazu in data/
_WHO = {"Von": "user", "Am": "at"}
KEYS = {
    "system": {"Nr.": "number", "Geprüft von und am": "reviewed_by, reviewed_at", "Geändert von und am": "updated_by, updated_at"}, "choice": {"Feld": "field", "Kürzel oder Wert": "label", "Langer Name": "name", "Stillgelegt": "retired"},
    "criterion": {"Merkmal": "criterion", "Ergebnis": "result", "Begründung": "reason", "Herkunft": "origin", "Modell": "model", **_WHO}, "chapter": {"Kapitel": "chapter", "Version": "version", "Text": "text", **_WHO},
    "setting": {"Einstellung": "key", "Wert": "value", "Stand": "revision", **_WHO},
    "person": {"Name": "name", "Rolle": "role_id", "Zugeordnete Anwendungen": "systems"}, "audit": {**_WHO, "Aktion": "action", "Einzelheit": "detail"},
    "trail": {"Nr.": "seq", **_WHO, "Quelle": "source", "Anfrage": "request", "Gehört zu": "object, key", "Version": "version", "Aktion": "op", "Stand": "payload", "Prüfsumme": "hash"},
    "prompt": {"Version": "version", "Text": "text", **_WHO}, "role": {"Name": "name", "Geltungsbereich": "scope", "Rechte": "rights"}, "dataset": {"Nr.": "number", "Art": "role", "Gehört zu Testdatensatz": "test_id"},
    "dataset_doc": {"Kennung in docsi data": "id", "Name": "name", "Art": "role", "Version": "version", "Ausgefüllte Angaben": "profile_filled", "Angaben im Datenprofil": "profile_total", "Analyse": "analysis", "Umgang mit Daten": "data_handling",
                    "Adresse": "url", "Bericht": "report_url", "Geändert am": "updated_at", "Am": "at"}, "report": {"Kapitel": "chapter", "Name": "name", "Datei": "file", "Größe": "size", **_WHO},
    "source": {"Nr.": "number", "Genutzt von": "systems", **_WHO}, "sbom": {"Name": "name", "Format": "format", "Erstellt": "created", "Hinweis": "note", **_WHO},
    "check": {"Trifft zu": "state", "Begründung": "note", "Wahrscheinlichkeit": risks.RATING[0], "Auswirkung": risks.RATING[1], "Ursachen": "causes", "Wahrscheinlichkeit nach der Maßnahme": risks.RATING[2], "Auswirkung nach der Maßnahme": risks.RATING[3], **_WHO},
    "measure": {"Nr.": "number", "Maßnahme": "title", "Beschreibung": "description", "Verantwortlich": "responsible", "Fällig am": "due", "Stand": "state", "Risiken": "risks", "Vorgaben": "requirements", **_WHO},
    "assessment": {"Indikator": "indicator", "Stufe": "level", "Notiz": "note", **_WHO}, "requirement_check": {"Stand": "state", "Nachweis": "note", **_WHO},
    "requirement": {"Nr.": "label", "Standard": "standard", "Thema": "group", "Titel": "title", "Anforderung": "text", "Hinweise": "guidance", "Sicherheitsniveau": "raised", "Zielobjekte": "objects", "Entspricht": "links"},
    "slide": {"Teil": "part", "Text": "text", "Herkunft": "origin", "Modell": "model", **_WHO}, "material": {"Art": "kind", "Titel": "title", "Beschreibung": "alt", "Datei": "file", "Größe": "size", "Adresse": "url", **_WHO},
    "translation": {"Stelle": "place", "Quelle": "source", "Deutsch": "de", "Englisch": "en", "Stand": "state", "Prüfsumme": "hash", "Modell": "model", "Fassung der Anweisung": "prompt_version", **_WHO},
    "component": {"Art": "kind", "Name": "name", "Version": "version", "Lizenz": "license"}, "vulnerability": {"Kennung": "cve", "Schwere": "severity", "CVSS": "cvss", "Wird ausgenutzt": "exploited", "Betroffen ab": "since", "Behoben ab": "fixed", "Beschreibung": "summary", "Quelle": "source"},
    "risk": {"ID": "id", "Gruppe": "group", "Kategorie": "category", "Titel": "title", "Beschreibung": "text", "Quelle": "source", "Stillgelegt": "retired"}}


def _fixed() -> dict:
    """Auswahlwerte außerhalb des Datenmodells. Als Funktion, weil access erst nach diesem Modul fertig geladen ist."""
    return {("measure", "Stand"): measures.STATES, ("check", "Trifft zu"): risks.STATES, ("requirement_check", "Stand"): standards.STATES, ("dataset", "Art"): datasets.ROLES, ("dataset_doc", "Art"): datasets.ROLES, ("criterion", "Ergebnis"): dict(criteria.STATES),
            ("criterion", "Herkunft"): {"ki": slide.WORDS["ki"], "mensch": slide.WORDS["mensch"]}, ("slide", "Herkunft"): slide.WORDS, ("material", "Art"): materials.KINDS, ("role", "Geltungsbereich"): access.SCOPES,
            ("vulnerability", "Schwere"): vulns.SEVERITIES, ("requirement", "Sicherheitsniveau"): {True: "erhöht", False: "normal"},
            ("trail", "Quelle"): {s: s for s in trail.SOURCES}, ("trail", "Aktion"): {o: o for o in ("angelegt", "geändert", "gelöscht")}}


# ---------- YAML ----------
class _Dumper(getattr(yaml, "CSafeDumper", yaml.SafeDumper)):
    pass


_Dumper.add_representer(str, lambda d, text: d.represent_scalar("tag:yaml.org,2002:str", text, style="|" if "\n" in text and not re.search(r"[ \t]\n|^\s|[^\t\n\x20-\x7e\xa0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", text) else None))
_Dumper.ignore_aliases = lambda *_: True


def to_yaml(content) -> bytes:
    return yaml.dump(content, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000).encode("utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _head() -> dict:
    return {"format": FORMAT, "format_version": FORMAT_VERSION, "app": "KIMS-F14", "app_version": VERSION, "exported_at": _now()}


# ---------- Datenkatalog ----------
def _options(object_id: str, a: dict) -> list[dict]:
    found = {"system": schema.ALL_FIELDS, "source": sources.FIELDS}.get(object_id, [])
    if f := next((f for f in found if f["label"] == a["label"] and f["options"]), None):
        return [{"value": o["id"], "label": o["label"], "retired": bool(o.get("retired"))} for o in f["options"]]
    return [{"value": k, "label": label, "retired": False} for k, label in _fixed().get((object_id, a["label"]), {}).items()]


def _attribute(own: bool, object_id: str, a: dict) -> dict:
    key = KEYS.get(object_id, {}).get(a["label"]) or a["key"] if own else a["label"]
    return {"id": a["id"], "key": key, **{k: a[k] for k in ("label", "type", "note", "meaning", "kind", "chosen", "pii", "filled", "used")}, "options": _options(object_id, a) if own else []}


def catalog(found: list[dict], own: str) -> dict:
    """found: Datenmodelle, wie die Rolle sie sehen darf. own: Name von KIMS selbst in dieser Liste"""
    applications = [{"id": m["system"], "name": m["name"], "source_revision": m["stand"], "objects": [
        {"id": o.get("id") or o["title"], "title": o["title"], "text": o["text"], "attributes": [_attribute("id" in o, o.get("id", ""), a) for a in o["attributes"]]} for o in m["objects"]]} for m in found]
    return {**_head(), "applications": applications, "relations": ontology.relations() if any(a["name"] in (own, "KIMS") for a in applications) else []}


_LOGICAL = {"Zahl": "integer", "Datum": "date", "Ja oder Nein": "boolean", "Verweise": "array", "Zeitpunkt": "timestamp", "int": "integer", "float": "number", "bool": "boolean", "INTEGER": "integer", "REAL": "number", "date": "date", "datetime": "timestamp", "list": "array", "dict": "object"}


def odcs(content: dict) -> list[tuple[str, dict]]:
    """Je Anwendung ein Datenvertrag nach dem Open Data Contract Standard. Was der Standard nicht kennt, steht in customProperties."""
    def custom(**values):
        return [{"property": k, "value": v} for k, v in values.items() if v not in ("", [], None)]

    def attribute(a, n):
        logical = _LOGICAL.get(a["type"], "string")
        return {"id": f"p{n}", "name": a["key"], "businessName": a["label"], "logicalType": logical, "physicalType": a["type"] or "text", **({"description": a["meaning"]} if a["meaning"] else {}), **({"items": {"logicalType": "string"}} if logical == "array" else {}),
                "tags": [t for t in (a["kind"], "pii" if a["pii"] else "") if t], "customProperties": custom(kimsId=a["id"], note=a["note"], filledBy=a["filled"], usedFor=a["used"], options=[f"{o['value']}={o['label']}" for o in a["options"]])}
    contracts = []
    for m in content["applications"]:
        if m["objects"]:
            contracts.append((f"{plain(m['name'])}.odcs.yaml", {
                "apiVersion": ODCS_VERSION, "kind": "DataContract", "id": f"kims-{m['id'] or 'self'}", "name": m["name"], "version": "1.0.0", "status": "draft", "description": {"purpose": f"Data model of {m['name']}, exported from the KIMS data catalogue."},
                "schema": [{"id": f"s{i}", "name": o["id"], "logicalType": "object", "physicalType": "object", "businessName": o["title"], "description": o["text"], "properties": [attribute(a, n) for n, a in enumerate(o["attributes"], 1)]} for i, o in enumerate(m["objects"], 1)],
                "customProperties": custom(exportedAt=content["exported_at"], kimsVersion=content["app_version"], sourceRevision=m["source_revision"])}))
    return contracts


# ---------- Datensätze ----------
def plain(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-.")[:120] or "file"


def _parsed(name: str, value):
    if isinstance(value, str) and name in ("data", "origins", "rights", "starts", "links", "covered") and value[:1] in "[{":
        return json.loads(value)
    return value


def values(table: str, data: dict) -> dict:
    """Mehrfachauswahl als Liste, Tests als Objekt. In der Datenbank steht beides als Text."""
    kinds = {f["key"]: f["type"] for f in (schema.ALL_FIELDS if table == "systems" else sources.FIELDS if table == "sources" else ())}
    return {k: [x for x in v.split(",") if x] if kinds.get(k) == "multi" else schema.tests(v) if kinds.get(k) == "tests" else v for k, v in data.items()}


def _record(table: str, row) -> dict:
    """Zeile mit lesbaren Feldern. Der Inhalt aus „data“ rückt eine Ebene nach oben, sein Name gewinnt dort nie gegen eine Spalte."""
    record = {k: "" if row[k] is None else trail._mask(k, _parsed(k, row[k])) for k in row.keys() if not isinstance(row[k], bytes)}
    if {"key", "value"} <= record.keys() and trail.SECRET.search(str(record["key"])):
        record["value"] = trail.MASKED
    data = record.pop("data", None)
    if not isinstance(data, dict):
        return record | ({"data": data} if data is not None else {})
    return {**record, **{k if k not in record else f"data_{k}": v for k, v in values(table, data).items()}}


def _records(db, table: str, scope: set[str] | None) -> list[dict]:
    columns = {c["name"] for c in db.execute(f'PRAGMA main.table_info("{table}")')}
    records = [_record(table, r) for r in db.execute(f'SELECT * FROM main."{table}" ORDER BY {"number" if "number" in columns else "1, 2" if len(columns) > 1 else "1"}')]
    if scope is not None:
        records = [r for r in records if (r.get("id") if table == "systems" else r.get("system_id")) in scope]
    if table in SPLIT:
        fixed = ("system_id", "revision", "user", "at")
        blank = dict.fromkeys(risks.RATING, "") | {"causes": []} if table == "risk_checks" else {}         # leere Felder stehen auch im Export
        return [{**{k: r[k] for k in fixed if k in r}, SPLIT[table]: key, **blank, **(value if isinstance(value, dict) else {"value": value})} for r in records for key, value in r.items() if key not in fixed]
    return records


def _tables(db) -> list[str]:
    return [r[0] for r in db.execute("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name") if r[0] not in LEFT_OUT]


def _numbered(prefix: str, records: list[dict]) -> None:
    for r in records:
        r["number"] = f"{prefix}-{r['number']:03d}"


def _objects(db, scope: set[str] | None) -> dict[str, list[dict]]:
    """Alle Datensätze je Objekt. scope: nur diese KI-Anwendungen, dann fehlt alles, was für alle gilt"""
    found = {}
    for table in _tables(db):
        columns = {c["name"] for c in db.execute(f'PRAGMA main.table_info("{table}")')}
        if scope is None or table == "systems" or "system_id" in columns:
            found[OBJECTS.get(table, table)] = _records(db, table, scope)
    used: dict[str, list[str]] = {}
    for r in found.get("source_systems", []):
        used.setdefault(r["source_id"], []).append(r["system_id"])
    if scope is not None and used:
        found["source"] = [r for r in _records(db, "sources", None) if r["id"] in used]
    for r in found.get("source", []):
        r["systems"] = used.get(r["id"], [])
    for name, prefix in (("system", "KI"), ("dataset", "DS"), ("source", "DK"), ("measure", "M")):
        _numbered(prefix, found.get(name, []))
    for r in found.get("person", []):
        r["systems"] = [m["system_id"] for m in found["members"] if m["name"] == r["name"]]
    if scope is None:
        extra = {f"AR-{r['number']:02d}": r for r in found.get("risk", [])}
        found["risk"] = [{"id": r["id"], "group": c["group"], "category": c["title"], "title": r["title"], "text": r["text"], "source": extra.get(r["id"], {}).get("source", ""), "retired": bool(r["retired"])} for c in risks.catalog(db) for r in c["risks"]]
        guidance = {r["id"]: r.get("guidance", "") for r in found.get("requirement", [])}
        found["requirement"] = [{**r, "guidance": guidance.get(r["id"], "")} for r in standards.requirements(db)]
        found["choice"] = [{"field": f["key"], "value": o["id"], "label": o["label"], "name": o.get("name", ""), "retired": bool(o.get("retired"))} for f in (*schema.ALL_FIELDS, *sources.FIELDS) for o in f["options"] or []]
    origins = {r["id"]: r.get("origins", {}) for r in found["system"]}
    found["criterion"] = [{"system_id": r["id"], "criterion": i, "result": r.get(i, ""), "reason": r.get(f"{i}_reason", ""), **{k: origins[r["id"]].get(i, {}).get(k, "") for k in ("origin", "model", "user", "at")}} for r in found["system"] for i in criteria.IDS]
    return found


def _components(db, boms: set[str]):
    """Einzeln, denn das sind mit Abstand die meisten Datensätze: bei tausend Anwendungen über hunderttausend"""
    return (_record("components", r) for r in db.execute("SELECT * FROM components ORDER BY sbom_id, kind, name, version") if r["sbom_id"] in boms)


# ---------- Paket ----------
class _Zip:
    def __init__(self, file):
        self.zip, self.entries = zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED), []

    def add(self, path: str, content: bytes, media_type: str, **about) -> None:
        self.zip.writestr(path, content)
        self.entries.append({"path": path, "sha256": hashlib.sha256(content).hexdigest(), "size": len(content), "media_type": media_type, **about})

    def stream(self, path: str, parts, media_type: str, **about) -> None:
        """Wie add(), aber Stück für Stück, damit nie eine ganze Datei im Speicher liegt"""
        digest, size = hashlib.sha256(), 0
        with self.zip.open(path, "w", force_zip64=True) as file:
            for part in parts:
                file.write(part)
                digest.update(part)
                size += len(part)
        self.entries.append({"path": path, "sha256": digest.hexdigest(), "size": size, "media_type": media_type, **about})

    def records(self, name: str, records) -> int:
        """data/<Objekt>.yaml, zurück kommt die Zahl der Datensätze"""
        count = 0

        def parts():
            nonlocal count
            for some in batched(records, 500):
                yield (b"" if count else f"object: {name}\nrecords:\n".encode()) + to_yaml(list(some))
                count += len(some)
            if not count:
                yield to_yaml({"object": name, "records": []})
        self.stream(f"data/{name}.yaml", parts(), "application/yaml", object=name)
        return count


def _files(db, pack: _Zip, found: dict, scope: set[str] | None) -> list[dict]:
    """Bilder, Dateien und Original-SBOMs. Liefert, was fehlt."""
    gaps = []
    for r in found["material"]:
        if r["kind"] != "link":
            r["file"] = f"files/material/{r['id']}/{plain(r['name'])}"
            pack.add(r["file"], db.execute("SELECT content FROM materials WHERE id = ?", (r["id"],)).fetchone()[0], r["type"], object="material", record=r["id"])
    for r in found["report"]:
        r["file"] = f"files/report/{r['id']}/{plain(r['name'])}"
        pack.add(r["file"], db.execute("SELECT content FROM reports WHERE id = ?", (r["id"],)).fetchone()[0], r["type"], object="report", record=r["id"])
    for r in found["sbom"]:
        original = db.execute("SELECT content FROM sbom_files WHERE sbom_id = ?", (r["id"],)).fetchone()
        r["file"] = f"files/sbom/{r['id']}/{plain(r['name'])}" if original else ""
        if original:
            pack.add(r["file"], original[0], "application/json", object="sbom", record=r["id"])
        else:
            gaps.append({"object": "sbom", "record": r["id"], "reason": "Original file was not kept (delivered with KIMS or uploaded before 0.19.0). The package list is in data/component.yaml."})
    if scope is None:                   # frühere Fassungen, auf die das Änderungsprotokoll verweist
        known = {e["sha256"] for e in pack.entries}
        for r in db.execute("SELECT hash, content FROM log.trail_files ORDER BY hash"):
            if r["hash"] not in known:
                pack.add(f"log/files/{r['hash']}", r["content"], "application/octet-stream", object="trail", record=r["hash"])
    return gaps


README = """This package was exported from KIMS-F14.

manifest.yaml  what is in here, with a checksum for every file
catalog.yaml   objects, attributes, stable IDs, meaning, allowed values and lineage
odcs/          the same data models as data contracts (Open Data Contract Standard)
data/          the records, one file per object. Field names are the "key" from catalog.yaml
files/         original images, documents and SBOMs
log/           change log, one JSON entry per line, and earlier versions of files

Text is UTF-8, times are ISO 8601 in UTC, an empty value is "".
The package contains personal data (names of users, free text). Handle it accordingly.
The migration guide is in app/docs/migration.md of the KIMS-F14 repository.
"""


def build(content: dict, system: dict | None, user: str) -> tempfile.SpooledTemporaryFile:
    """content: catalog(). system: nur diese KI-Anwendung, sonst alles"""
    scope = {system["id"]} if system else None
    out = tempfile.SpooledTemporaryFile(max_size=20_000_000)
    with store.logged() as db:
        db.execute("BEGIN")         # ein Stand für alle Tabellen, auch wenn jemand währenddessen speichert
        found, pack = _objects(db, scope), _Zip(out)
        gaps = _files(db, pack, found, scope)
        pack.add("catalog.yaml", to_yaml(content), "application/yaml")
        for name, contract in odcs(content):
            pack.add(f"odcs/{name}", to_yaml(contract), "application/yaml")
        licensed, counts = bool(found.get("requirement")), {}
        found["component"] = _components(db, {r["id"] for r in found["sbom"]})
        for name in sorted(found):
            counts[name] = pack.records(name, found.pop(name))
        log = db.execute("SELECT * FROM log.trail WHERE ? = '' OR system_id = ? ORDER BY seq", (system["id"] if system else "",) * 2)
        pack.stream("log/changes.jsonl", ((json.dumps(dict(r), ensure_ascii=False) + "\n").encode() for r in log), "application/x-ndjson", object="trail")
        pack.add("README.txt", README.encode(), "text/plain")
        manifest = {**_head(), "scope": {"type": "system", "id": system["id"], "number": system["number"], "name": system["values"]["name"]} if system else {"type": "all"}, "objects": counts, "files": pack.entries, "gaps": gaps,
                    "left_out": LEFT_OUT, "notes": ["Requirements of Grundschutz++ come from the German Federal Office for Information Security (BSI), licence CC BY-SA 4.0."] if licensed else []}
        manifest_bytes = to_yaml(manifest)
        pack.zip.writestr("manifest.yaml", manifest_bytes)
        pack.zip.close()
    note(user, "package", system["values"]["name"] if system else "all", sum(manifest["objects"].values()), len(pack.entries) + 1, hashlib.sha256(manifest_bytes).hexdigest())
    out.seek(0)
    return out


def note(user: str, kind: str, scope: str, records: int, files: int, digest: str) -> None:
    """Jeder Export steht im Änderungsprotokoll"""
    with store.writing(quiet=True) as db:
        db.execute("INSERT INTO exports VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (uuid.uuid4().hex, store.now(), user, kind, scope, records, files, digest))
