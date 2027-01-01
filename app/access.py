"""Rollen und Rechte bis auf Feldebene (RBAC).

Jede Rolle hat je Feld, Ansicht und Aktion ein Recht. Was nicht erlaubt ist, ist gesperrt, auch neue Felder und Ansichten.
Durchgesetzt wird hier auf dem Server: view() baut jede Antwort nur aus erlaubten Teilen auf, need() prüft jede Änderung.
Die Oberfläche blendet nur aus, was ohnehin nicht ankommt.

Admin kommt aus dem Portal und darf alles, die Rolle ist fest. Einzige Ausnahme ist der Export, der auch hier einzeln erlaubt wird.
Alle anderen Rollen ordnet ein Admin in der Verwaltung zu. Wer keine hat, bekommt DEFAULT_ROLE.
Rollen mit scope "own" sehen nur Anwendungen, denen die Person zugeordnet ist.
"""
import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, HTTPException, Request

import catalogs
import causes
import config
import assist
import criteria
import datasets
import inventory
import marketing
import measures
import model
import schema
import slide
import sources
import store
import trail
from portal import User, current_user

ADMIN, DEFAULT_ROLE = "admin", "guest"
LOCAL_COOKIE = "kims_local_role"        # nur mit LOCAL_USER: Rolle zum Ausprobieren
LEVELS = {"rw": ["", "read", "edit"], "r": ["", "read"], "yes": ["", "yes"]}
WORDS = {"": "kein Zugriff", "read": "lesen", "edit": "bearbeiten", "yes": "erlaubt"}
START_EDIT = {"tests": "developer", "hosting": "architect"}      # dazu diese Rolle bei mitgelieferten Feldern
LIKE = "risk"      # Startrechte neuer Felder: wie bei diesem Feld
SCOPES = {"all": "alle Anwendungen", "own": "nur zugeordnete"}


TRAIL = "admin.trail"


def _resources() -> list[dict]:
    """Alles, wofür es ein Recht gibt, in der Reihenfolge der Matrix."""
    rows = []

    def add(group, key, label, kind="rw", least="", hint=""):
        rows.append({"id": key, "group": group, "label": label, "levels": LEVELS[kind], "least": least, "hint": hint})
    for f in schema.FIELDS:
        add("Factsheet", f"field.{f['key']}", schema.title(f), "r" if f["key"] == "eu_ai" else "rw", "read" if f["key"] == "name" else "",
            "Ergibt sich aus den Merkmalen." if f["key"] == "eu_ai" else "")
    for f in schema.CRITERIA_FIELDS:
        add("Merkmale nach Art. 3 Nr. 1 KI-VO", f"field.{f['key']}", f["label"])
    for f in datasets.FIELDS:
        add("Datensätze", f"dataset.{f['key']}", f["label"], hint="Bearbeiten erlaubt auch Anlegen und Löschen von Datensätzen." if f["key"] == "dataset_name" else "")
    for f in sources.FIELDS:
        add("Datenkatalog", f"source.{f['key']}", f["label"], hint="Lesen öffnet den Datenkatalog. Bearbeiten erlaubt auch Anlegen und Löschen von Einträgen." if f["key"] == "name" else "")
    add("Datenkatalog", f"source.{sources.SYSTEMS}", "Genutzt von KI-Anwendungen")
    add("Ansichten", "area.risks", "Risiken der Anwendung")
    add("Ansichten", "area.standards", "Vorgaben (Grundschutz++ und ISO 27001)", hint="Den Stand der Organisation ändern nur Rollen, die alle Anwendungen sehen.")
    add("Ansichten", "area.vcio", "Bewertung nach VDE SPEC 90012")
    add("Ansichten", "area.sbom", "SBOM und Paketgraph")
    add("Ansichten", "area.vulns", "Sicherheitslücken", hint="Setzt voraus, dass die Rolle SBOM und Paketgraph sehen darf. Bearbeiten erlaubt, Lücken von Hand zu erfassen und die Listen sofort zu laden.")
    add("Ansichten", "area.report", "Management-Report", "r", hint="Zeigt nur, was die Rolle auch sonst lesen darf.")
    add("Ansichten", "area.marketing", "Marketing Material (Folie, Bilder, Dateien)", hint="Lesen erlaubt auch das Herunterladen. Ein Teil der Folie fehlt, wenn die Rolle die Felder dahinter nicht lesen darf.")
    add("Ansichten", "area.history", "Verlauf und wer zuletzt geändert oder geprüft hat", "r")
    for c in schema.CHAPTERS:
        add("Dokumentation", f"chapter.{c['id']}", f"{c['id']} {c['title']}")
    for key, label in [("create", "Neue KI-Anwendung anlegen"), ("delete", "KI-Anwendung löschen"), ("review", "Als geprüft kennzeichnen"),
                       ("generate", "Texte von der KI erzeugen lassen"), ("confirm", "KI-Texte bestätigen"), ("export", "Exportieren (Excel, Markdown, Druck)"), ("chat", "Fragen an den Chat stellen")]:
        add("Aktionen", f"action.{key}", label, "yes")
    add("Schnittstellen", "interface.data", "Datenmanagement: Dokumentation der Datensätze übergeben", "yes", hint="Für Personen. Die Anwendung docsi data meldet sich mit einem eigenen Schlüssel an, siehe README.")
    add("Schnittstellen", "interface.evaluation", "Evaluation: Testergebnisse übergeben", "yes", hint="Für Personen. Ein Programm wie MLflow meldet sich mit einem eigenen Schlüssel an, siehe README.")
    add("Verwaltung", "admin.prompt", "Prompt sehen und ändern", "yes")
    add("Verwaltung", "admin.ai", "KI, Textsuche, Graph und Chat einstellen", "yes", hint="Legt auch fest, an welchen Server KIMS Inhalte aus dem Inventar schickt.")
    add("Verwaltung", "admin.catalog", "Risikokatalog sehen, Additional Risks und Schwellen der Risikomatrix pflegen", "yes")
    add("Verwaltung", TRAIL, "Änderungsprotokoll sehen", "yes", hint="Zeigt alle früheren und neuen Werte, auch aus Feldern, die die Rolle sonst nicht lesen darf. Früheres wiederherstellen kann nur ein Admin.")
    return rows


RESOURCES, BY_ID, _LABELS = [], {}, {}


def refresh() -> None:
    """Nach jeder Änderung am Datenmodell: Für jedes Feld gibt es genau ein Recht."""
    global RESOURCES, BY_ID, _LABELS
    RESOURCES = _resources()
    BY_ID = {r["id"]: r for r in RESOURCES}
    _LABELS = {f["label"]: f["key"] for f in schema.ALL_FIELDS}


refresh()
EXPORT, CHAT = "action.export", "action.chat"

TABLES = """
    CREATE TABLE IF NOT EXISTS roles (
        id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, scope TEXT NOT NULL, rights TEXT NOT NULL, revision INTEGER NOT NULL, position INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS people (name TEXT PRIMARY KEY, role_id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS members (
        system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE, name TEXT NOT NULL, PRIMARY KEY (system_id, name));
    CREATE INDEX IF NOT EXISTS members_name ON members (name);
    CREATE TABLE IF NOT EXISTS access_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user TEXT NOT NULL, detail TEXT NOT NULL);
"""

# ---------- Startrechte, danach zählt nur die Datenbank ----------
_CRITERIA = [f["key"] for f in schema.CRITERIA_FIELDS]
_PURPOSE = ["sourcing", "provider", "domain", "goal", "capability", "stakeholder", "misuse", "states", "certification"]
_LEGAL = ["safety", "safety_reason", "exclusion", "exclusion_reason", "iso", "iso_reason", "risk", "risk_reason", *_CRITERIA]


def _start() -> list[tuple[str, str, str, dict]]:
    def fields(level, keys):
        return {f"field.{k}": level for k in keys}

    def chapters(level, ids):
        return {f"chapter.{i}": level for i in ids}

    def yes(*keys):
        return dict.fromkeys(keys, "yes")
    all_fields = fields("read", schema.LIMITS)
    meta = {f"dataset.{f['key']}": "read" for f in datasets.FIELDS if f["key"] != "location"}      # Ablageort (S3) nur für Developer
    look = {"area.risks": "read", "area.vcio": "read", "area.report": "read", "area.history": "read"}
    design, first = ["D1", "D2", "D3", "D4"], ["A1", "A2", "A3", "A4", "A5"]
    ai = yes("action.generate", "action.confirm")
    return [
        (ADMIN, "Admin", "all", {}),
        ("business-owner", "Business Owner", "own", {**all_fields, **fields("edit", ["name", *_PURPOSE, *_LEGAL]), **meta, **look, "area.risks": "edit", "area.vcio": "edit",
                                                     **chapters("read", [*first, "B1", "E", "Z"]), **chapters("edit", ["A2", "A3", "A5"]), **ai, **yes("action.create")}),
        ("architect", "Architect", "all", {**all_fields, **fields("edit", ["version", "docsi"]), **meta, **look, "area.sbom": "edit",
                                           **chapters("read", schema.CHAPTER_IDS), **chapters("edit", ["A4", *design]), **yes(EXPORT)}),
        ("developer", "Developer", "own", {**all_fields, **fields("edit", ["version", "docsi", "source"]), **{f"dataset.{f['key']}": "edit" for f in datasets.FIELDS}, **look,
                                           "area.sbom": "edit", **chapters("read", schema.CHAPTER_IDS), **chapters("edit", ["A4", "B1", "B2", *design, "E", "Z"]),
                                           **yes(EXPORT, "interface.data", "interface.evaluation")}),
        ("risk-manager", "Risk Manager", "all", {**all_fields, **fields("edit", _LEGAL), **meta, **look, "area.risks": "edit", "area.sbom": "read",
                                                 **chapters("read", schema.CHAPTER_IDS), **chapters("edit", ["A2", "A3"]), **ai, **yes(EXPORT, "admin.catalog")}),
        ("auditor", "Auditor", "all", {**{k: v for k, v in all_fields.items() if k != "field.source"}, **meta, **look, **chapters("read", ["A1", "A2", "A3", "A5"]), **yes("action.review")}),
        (DEFAULT_ROLE, "just another dude", "all", fields("read", ["name", "sourcing", "version", "domain", "goal"])),
    ]


def init() -> None:
    with store.writing() as db:
        db.executescript(TABLES)
        if not db.execute("SELECT 1 FROM roles").fetchone():
            for position, (role_id, name, scope, rights) in enumerate(_start()):
                db.execute("INSERT INTO roles VALUES (?, ?, ?, ?, 1, ?)", (role_id, name, scope, json.dumps(_clean(rights, role_id)), position))
        for key in [f["key"] for f in model.all_fields(db)]:
            if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"right:{key}",)).rowcount:
                grant(db, f"field.{key}", {r["id"]: "edit" if START_EDIT.get(key) == r["id"] else r["rights"].get(f"field.{LIKE}", "") for r in _roles(db)}, "Start")
        for key in ["name", *[f["key"] for f in model.all_fields(db, "source")], sources.SYSTEMS]:
            if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"right:source.{key}",)).rowcount:
                grant(db, f"source.{key}", _source_start(key, _roles(db)), "Start")
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('right:area.standards')").rowcount:      # Startrechte wie bei den Risiken
            grant(db, "area.standards", {r["id"]: r["rights"].get("area.risks", "") for r in _roles(db)}, "Start")
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"right:{CHAT}",)).rowcount:      # erst einmal klein anfangen
            grant(db, CHAT, {"risk-manager": "yes"}, "Start")
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('right:area.marketing')").rowcount:      # wie der Report, also nicht für „just another dude“
            grant(db, "area.marketing", {r["id"]: "edit" if r["id"] == "business-owner" else "read" if r["rights"].get("area.report") else "" for r in _roles(db)}, "Start")
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('right:area.vulns')").rowcount:      # neue Ansicht: wer Pakete sieht, sieht auch ihre Lücken
            grant(db, "area.vulns", {r["id"]: "edit" if r["id"] == "risk-manager" else r["rights"].get("area.sbom", "") for r in _roles(db)}, "Start")


def _source_start(key: str, roles: list[dict]) -> dict[str, str]:
    """Startrechte im Datenkatalog: Wer Datensätze liest, liest auch ihn, den Ablageort nur Developer. Pflegen dürfen Developer und Business Owner."""
    likes = {r["id"]: r["rights"].get("dataset.location" if key == "dk_location" else "dataset.dataset_name", "") for r in roles}
    return {i: "edit" if level and i == "business-owner" else level for i, level in likes.items()}


def grant(db, key: str, levels: dict[str, str], user: str) -> None:
    """Ein neues Recht je Rolle, zum Beispiel field.status. Rollen ohne Angabe bekommen keinen Zugriff."""
    db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"right:{key.removeprefix('field.')}",))
    if any(v not in (LEVELS["yes"] if key.startswith("action.") else LEVELS["rw"]) for v in levels.values()):
        raise store.Invalid("Unbekanntes Recht.")
    words = []
    for role in _roles(db):
        level = levels.get(role["id"], "")
        if role["id"] != ADMIN:
            rights = {**role["rights"], key: level}
            db.execute("UPDATE roles SET rights = ?, revision = revision + 1 WHERE id = ?", (json.dumps({k: v for k, v in rights.items() if v}), role["id"]))
            words.append(f"{role['name']} {WORDS[level]}")
    _log(db, user, f"{'Neues Feld' if key.startswith(('field.', 'source.')) else 'Neue Aktion' if key.startswith('action.') else 'Neue Ansicht'} „{BY_ID[key]['label'] if key in BY_ID else key.removeprefix('field.')}“: {', '.join(words)}")


def revoke(db, key: str) -> None:
    """Rechte eines gelöschten Feldes entfernen, sonst gälten sie für ein späteres mit gleicher Kennung."""
    db.execute("DELETE FROM seeded WHERE key = ?", (f"right:{key.removeprefix('field.')}",))
    for role in _roles(db):
        if role["rights"].pop(key, None):
            db.execute("UPDATE roles SET rights = ?, revision = revision + 1 WHERE id = ?", (json.dumps(role["rights"]), role["id"]))


def _clean(rights: dict, role_id: str) -> dict:
    """Nur bekannte Rechte mit gültiger Stufe. Beim Admin zählt nur der Export, alles andere steht fest."""
    unknown = rights.keys() - BY_ID.keys()
    if unknown or any(v not in BY_ID[k]["levels"] for k, v in rights.items()):
        raise store.Invalid("Unbekanntes Recht.")
    if role_id == ADMIN:
        return {EXPORT: "yes"} if rights.get(EXPORT) else {}
    return {k: rights.get(k) or r["least"] for k, r in BY_ID.items() if rights.get(k) or r["least"]}


# ---------- Rechte einer Person ----------
@dataclass(frozen=True)
class Access:
    name: str
    role_id: str
    role: str
    rights: dict = field(hash=False)
    scope: str = "all"
    own: frozenset = frozenset()

    @property
    def is_admin(self) -> bool:
        return self.role_id == ADMIN

    def level(self, key: str) -> str:
        if key not in BY_ID:        # zum Beispiel ein stillgelegtes Feld
            return ""
        if self.is_admin and key != EXPORT:
            return BY_ID[key]["levels"][-1]
        return self.rights.get(key, "")

    def reads(self, key: str) -> bool:
        return bool(self.level(key))

    def edits(self, key: str) -> bool:
        return self.level(key) in ("edit", "yes")

    def need(self, *keys: str) -> None:
        """Ändern, Auslösen oder Betreten: ohne Recht Schluss, bevor etwas gelesen oder geschrieben wird."""
        if not all(k in BY_ID and self.edits(k) for k in keys):
            raise HTTPException(403, f"Das darf die Rolle „{self.role}“ nicht.")

    def need_read(self, key: str) -> None:
        if not (key in BY_ID and self.reads(key)):
            raise HTTPException(403, f"Das darf die Rolle „{self.role}“ nicht sehen.")

    def covers(self, system_id: str) -> bool:
        return self.scope == "all" or system_id in self.own

    def enter(self, system_id: str) -> None:
        """Fremde Anwendungen sind für Rollen mit scope "own" nicht vorhanden, auch nicht über die direkte Adresse."""
        if not self.covers(system_id):
            raise store.NotFound("Diese KI-Anwendung gibt es nicht.")

    def fields(self) -> list[str]:
        return [k for k in schema.LIMITS if self.reads(f"field.{k}")]

    def dataset_fields(self) -> list[str]:
        return [k for k in datasets.LIMITS if self.reads(f"dataset.{k}")]


def _load(name: str, role_id: str | None) -> Access:
    with store.reading() as db:
        if role_id is None:
            person = db.execute("SELECT role_id FROM people WHERE name = ?", (name,)).fetchone()
            role_id = person["role_id"] if person else DEFAULT_ROLE
        role = db.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone() or db.execute("SELECT * FROM roles WHERE id = ?", (DEFAULT_ROLE,)).fetchone()
        own = frozenset(r["system_id"] for r in db.execute("SELECT system_id FROM members WHERE name = ?", (name,)))
    return Access(name, role["id"], role["name"], json.loads(role["rights"]), role["scope"], own)


def current_access(request: Request, user: Annotated[User, Depends(current_user)]) -> Access:
    local = request.cookies.get(LOCAL_COOKIE) if config.LOCAL_USER and user.is_admin else None
    found = _load(user.name, local or (ADMIN if user.is_admin else None))
    trail.identify(found.name, found.role, f"{request.method} {getattr(request.scope.get('route'), 'path', request.url.path)}")
    return found


def remember(name: str) -> None:
    """Wer sich anmeldet, steht danach in der Verwaltung zur Auswahl."""
    with store.reading() as db:         # läuft bei jedem Seitenaufruf, geschrieben wird nur beim ersten Mal
        if db.execute("SELECT 1 FROM people WHERE name = ?", (name,)).fetchone():
            return
    with store.writing(quiet=True) as db:
        db.execute("INSERT OR IGNORE INTO people VALUES (?, ?)", (name, DEFAULT_ROLE))


# ---------- Antworten: nur erlaubte Teile übernehmen ----------
def _history(a: Access, entry: dict) -> dict | None:
    """Einträge im Verlauf nennen Felder und teils Werte. Übrig bleibt, was die Rolle auch an der Stelle selbst lesen darf."""
    action, detail = entry["action"], entry["detail"]
    if a.is_admin or action in ("Angelegt", "Factsheet geprüft"):
        return entry
    if action in ("Factsheet geändert", inventory.AI_TAKEN, inventory.AI_CONFIRMED):
        labels = [x for x in detail.split(", ") if x in _LABELS and a.reads(f"field.{_LABELS[x]}")]
        return {**entry, "detail": ", ".join(labels)} if labels else None
    if action in ("Von KI erzeugt", "Von Hand bestätigt"):
        needed = [f"field.{k}" for k in (*_CRITERIA, "risk")]
    elif action == "Dokumentation geändert":
        needed = [f"chapter.{detail.split(',')[0]}"]
    elif action in measures.SAVED:
        needed = ["area.risks"]
    elif action in marketing.ACTIONS:
        needed = ["area.marketing"]
    elif action in (inventory.REPORT_ADDED, inventory.REPORT_REMOVED):
        needed = [f"chapter.{detail.partition(',')[0]}"]
    elif action.startswith("Datensatz ") or action == inventory.DOCS_TAKEN:
        needed = ["dataset.dataset_name"]
    elif action.startswith("SBOM "):
        needed = ["area.sbom"]
    else:
        needed = {"Bewertung geändert": ["area.vcio"], "Risiken geändert": ["area.risks"], inventory.TESTS_TAKEN: ["field.tests"], catalogs.STANDARDS_SAVED: ["area.standards"],
                  catalogs.CLEARED: ["area.sbom", "area.vulns"], catalogs.REOPENED: ["area.sbom", "area.vulns"]}.get(action)
    return entry if needed and all(a.reads(k) for k in needed) else None


def dataset(a: Access, d: dict) -> dict:
    keys = a.dataset_fields()
    values = {k: d["values"][k] for k in keys}
    return {**{k: d[k] for k in ("id", "number", "role", "test_id", "revision")}, "values": values,
            "filled": sum(bool(values.get(f["key"])) for f in datasets.PROFILE)}


def _marketing(a: Access, found: dict) -> dict:
    """Folie nur mit Teilen, deren Grundlage die Rolle lesen darf. Personen nur, wenn sie den Verlauf sieht."""
    named = a.reads("area.history")
    slides = {name: [{**p, "user": p["user"] if named else ""} for p in found["slide"][name] if all(a.reads(f"field.{k}") for k in slide.BY_KEY[p["key"]]["basis"] if f"field.{k}" in BY_ID)] for name in ("parts", "leaflet")}
    return {"slide": {**found["slide"], **slides}, "materials": [{**m, "user": m["user"] if named else ""} for m in found["materials"]]}


def _risk_check(a: Access, found: dict) -> dict:
    """Ursachen nur, soweit die Rolle Pakete, Datensätze oder den Datenkatalog sehen darf"""
    labels = {r: label for r, label in found["causes"].items() if a.reads(causes.right(r))}
    return {**found, "causes": labels, "entries": {k: {**c, "causes": [r for r in c["causes"] if r in labels]} if "causes" in c else c for k, c in found["entries"].items()}}


def view(a: Access, s: dict) -> dict:
    """Eine KI-Anwendung so, wie die Rolle sie sehen darf. Baut die Antwort neu auf: Unbekanntes kommt nie mit."""
    keys = a.fields()
    out = {**{k: s[k] for k in ("id", "number", "revision", "changed_at")}, "reviewed": bool(s["reviewed_by"]),
           "values": {k: s["values"][k] for k in keys}, "open": [k for k in s["open"] if k in keys], "chapters": [c for c in s["chapters"] if a.reads(f"chapter.{c}")]}
    states = all(i in keys for i in criteria.IDS)
    full = states and all(f"{i}_reason" in keys for i in criteria.IDS)
    out["criteria"] = {"conclusion": s["criteria"]["conclusion"] if states else "", "report": s["criteria"]["report"] if full else "",
                       "origins": {i: o for i, o in s["criteria"]["origins"].items() if f"{i}_reason" in keys}}
    who = ("origin", "stale", "model", "user", "at") if a.reads("area.history") else ("origin", "stale")
    out["ai"] = {k: {x: o[x] for x in who} for k, o in s["ai"].items() if all(f in keys for f in assist.FIELDS[k])}
    if a.dataset_fields():
        out["test_datasets"] = s["test_datasets"]
    if a.reads("dataset.dataset_name"):
        out["dataset_docs"] = s["dataset_docs"]
    if a.reads("area.history"):
        out |= {k: s[k] for k in ("reviewed_by", "reviewed_at", "updated_by", "updated_at")}
    for area, parts in {"area.sbom": ("packages", "sboms"), "area.vcio": ("vcio", "assessment"), "area.risks": ("risks", "risk_check", "measures")}.items():
        if a.reads(area):
            out |= {k: s[k] for k in parts if k in s}
    if "measures" in out:
        out["risk_check"] = _risk_check(a, s["risk_check"])
        out["measures"] = [{**m, "requirements": m["requirements"] if a.reads("area.standards") else [], "user": m["user"] if a.reads("area.history") else ""} for m in s["measures"]]
    if "history" in s:      # Einzelansicht
        if a.reads("area.marketing"):
            out["marketing"] = _marketing(a, s["marketing"])
        out["history"] = [h for h in (_history(a, e) for e in s["history"]) if h] if a.reads("area.history") else []
        out["datasets"] = [dataset(a, d) for d in s["datasets"]] if a.dataset_fields() else []
        out["dataset_docs_list"] = s["dataset_docs_list"] if a.reads("dataset.dataset_name") else []
        out["reports"] = [{**r, "user": r["user"] if a.reads("area.history") else ""} for r in s["reports"] if a.reads(f"chapter.{r['chapter']}")]
        out["documentation"] = {c: d for c, d in s["documentation"].items() if a.reads(f"chapter.{c}")}
    return out


def source_list(a: Access, found: list[dict]) -> list[dict]:
    """Datenkatalog. Rollen mit scope "own" sehen Einträge, die eine ihrer Anwendungen nutzt, und davon nur die eigenen Anwendungen."""
    result, linked = [], a.reads(f"source.{sources.SYSTEMS}")
    labels = {f["label"] for f in sources.FIELDS if a.reads(f"source.{f['key']}")}
    for s in found:
        mine = [i for i in s["systems"] if a.covers(i)]
        if a.scope != "all" and not mine:
            continue
        history = [{**h, "detail": ", ".join(x for x in h["detail"].split(", ") if x in labels)} for h in s["history"]] if a.reads("area.history") else []
        result.append({**{k: s[k] for k in ("id", "number", "revision", "changed_at")}, "values": {f["key"]: s["values"][f["key"]] for f in sources.FIELDS if a.reads(f"source.{f['key']}")},
                       "systems": mine if linked else [], "history": [h for h in history if h["detail"] or not h["action"] == "Geändert"]})
    return result


def packages(a: Access, found: list[dict]) -> list[dict]:
    if a.scope == "all":
        return found
    result = []
    for p in found:
        versions = {v: mine for v, ids in p["versions"].items() if (mine := [i for i in ids if i in a.own])}
        if versions:
            result.append({**p, "versions": versions, "systems": len({i for ids in versions.values() for i in ids})})
    return result


def vulnerabilities(a: Access, found: dict) -> dict:
    """Sicherheitslücken nur für die Anwendungen, die die Person sehen darf"""
    def mine(ids):
        return [i for i in ids if a.scope == "all" or i in a.own]
    findings = []
    for f in found["findings"]:
        hits = [{**h, "systems": ids} for h in f["hits"] if (ids := mine(h["systems"]))]
        if hits:
            findings.append({**f, "hits": hits})
    named = a.reads("area.history")
    marks = [{**m, "user": m["user"] if named else ""} for m in found["cleared"] if mine([m["system_id"]])]
    return {"findings": findings, "cleared": marks, **{k: {i: found[k][i] for i in mine(found[k])} for k in ("unchecked", "checked", "notices")}}


# ---------- Verwaltung ----------
def _log(db, user: str, detail: str) -> None:
    db.execute("INSERT INTO access_log (at, user, detail) VALUES (?, ?, ?)", (store.now(), user, detail))


def _roles(db) -> list[dict]:
    return [{**dict(r), "rights": json.loads(r["rights"])} for r in db.execute("SELECT * FROM roles ORDER BY position")]


def overview() -> dict:
    with store.reading() as db:
        own: dict[str, list[str]] = {}
        for r in db.execute("SELECT system_id, name FROM members"):
            own.setdefault(r["name"], []).append(r["system_id"])
        return {"resources": RESOURCES, "scopes": SCOPES, "roles": _roles(db), "default_role": DEFAULT_ROLE,
                "people": [{"name": p["name"], "role_id": p["role_id"], "systems": own.get(p["name"], [])} for p in db.execute("SELECT * FROM people ORDER BY name COLLATE NOCASE")],
                "log": [dict(r) for r in db.execute("SELECT at, user, detail FROM access_log ORDER BY id DESC LIMIT 200")]}


def _role(db, role_id: str) -> dict:
    role = next((r for r in _roles(db) if r["id"] == role_id), None)
    if not role:
        raise store.NotFound("Diese Rolle gibt es nicht.")
    return role


def _name(db, name: str, but: str = "") -> str:
    name = name.strip()
    if not name or len(name) > 60:
        raise store.Invalid("Bitte einen Namen mit höchstens 60 Zeichen eintragen.")
    if any(r["name"].casefold() == name.casefold() and r["id"] != but for r in _roles(db)):
        raise store.Conflict("Eine Rolle mit diesem Namen gibt es schon.")
    return name


def add_role(name: str, copy: str, user: str) -> dict:
    with store.writing() as db:
        name = _name(db, name)
        source = _role(db, copy) if copy else {"scope": "all", "rights": {}, "name": "ohne Rechte"}
        if copy == ADMIN:
            raise store.Invalid("Die Rolle Admin lässt sich nicht kopieren.")
        role_id = f"{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'rolle'}-{uuid.uuid4().hex[:6]}"
        position = db.execute("SELECT MAX(position) + 1 FROM roles").fetchone()[0]
        db.execute("INSERT INTO roles VALUES (?, ?, ?, ?, 1, ?)", (role_id, name, source["scope"], json.dumps(_clean({k: v for k, v in source["rights"].items() if k in BY_ID}, role_id)), position))
        _log(db, user, f"Rolle „{name}“ angelegt, Vorlage: {source['name']}")
    return overview()


def save_role(role_id: str, revision: int, name: str, scope: str, rights: dict, user: str) -> dict:
    with store.writing() as db:
        before = _role(db, role_id)
        if before["revision"] != revision:
            raise store.Conflict("Jemand hat diese Rolle inzwischen geändert. Bitte die Seite neu laden.")
        name = _name(db, name, role_id)
        if role_id == ADMIN and (name != before["name"] or scope != "all"):
            raise store.Invalid("Die Rolle Admin steht fest, nur der Export lässt sich ändern.")
        if scope not in SCOPES:
            raise store.Invalid("Unbekannter Geltungsbereich.")
        parked = {k: v for k, v in before["rights"].items() if k not in BY_ID}      # stillgelegte Felder behalten ihre Rechte
        rights = _clean({k: v for k, v in rights.items() if k not in parked}, role_id)
        changes = [f"{r['label']}: {WORDS[before['rights'].get(k, '')]} zu {WORDS[rights.get(k, '')]}" for k, r in BY_ID.items() if before["rights"].get(k, "") != rights.get(k, "")]
        if name != before["name"]:
            changes.insert(0, f"umbenannt in „{name}“")
        if scope != before["scope"]:
            changes.insert(0, f"Geltungsbereich: {SCOPES[scope]}")
        if changes:
            db.execute("UPDATE roles SET name = ?, scope = ?, rights = ?, revision = revision + 1 WHERE id = ?", (name, scope, json.dumps({**parked, **rights}), role_id))
            _log(db, user, f"Rolle „{before['name']}“: {'; '.join(changes)}")
    return overview()


def delete_role(role_id: str, user: str) -> dict:
    with store.writing() as db:
        role = _role(db, role_id)
        if role_id in (ADMIN, DEFAULT_ROLE):
            raise store.Invalid("Diese Rolle wird gebraucht und lässt sich nicht löschen.")
        if db.execute("SELECT 1 FROM people WHERE role_id = ?", (role_id,)).fetchone():
            raise store.Conflict("Die Rolle ist noch Personen zugeordnet. Bitte diesen zuerst eine andere Rolle geben.")
        db.execute("DELETE FROM roles WHERE id = ?", (role_id,))
        _log(db, user, f"Rolle „{role['name']}“ gelöscht")
    return overview()


def save_person(name: str, role_id: str, systems: list[str], user: str) -> dict:
    name = name.strip()
    if not name or len(name) > 200:
        raise store.Invalid("Bitte den Namen aus dem Portal eintragen.")
    if role_id == ADMIN:
        raise store.Invalid("Admin wird man nur im Portal.")
    titles = {s["id"]: s["values"]["name"] for s in inventory.list_all()}
    if set(systems) - titles.keys():
        raise store.NotFound("Diese KI-Anwendung gibt es nicht.")
    with store.writing() as db:
        role = _role(db, role_id)
        db.execute("INSERT OR REPLACE INTO people VALUES (?, ?)", (name, role_id))
        db.execute("DELETE FROM members WHERE name = ?", (name,))
        db.executemany("INSERT INTO members VALUES (?, ?)", [(s, name) for s in dict.fromkeys(systems)])
        _log(db, user, f"{name}: Rolle „{role['name']}“, Anwendungen: {', '.join(titles[s] for s in systems) or 'keine'}")
    return overview()


def delete_person(name: str, user: str) -> dict:
    with store.writing() as db:
        db.execute("DELETE FROM people WHERE name = ?", (name,))
        db.execute("DELETE FROM members WHERE name = ?", (name,))
        _log(db, user, f"{name}: Zuordnung entfernt")
    return overview()


def join(system_id: str, name: str) -> None:
    """Wer eine Anwendung anlegt, ist ihr zugeordnet."""
    with store.writing() as db:
        db.execute("INSERT OR IGNORE INTO members VALUES (?, ?)", (system_id, name))
