"""Änderungsprotokoll lesen, filtern, exportieren und frühere Stände wiederherstellen. Geschrieben wird es in trail.py.

Wiederherstellen ändert nichts am Protokoll: Der frühere Stand wird als neue Version gespeichert. Möglich ist das für die letzten Stände je Eintrag,
wie viele das sind, steht in der Verwaltung (KEEP zum Start). Ältere bleiben im Protokoll sichtbar.
"""
import io
import json
import sqlite3

from openpyxl import Workbook

import access
import datasets
import export
import fields
import inventory
from lang import tr, word
import measures
import model
import prompts
import schema
import settings
import sources
import store
import texts
import trail

KEEP, MAX_KEEP, PAGE, MAX_EXPORT = 10, 1000, 50, 20000
# Tabelle: Bezeichnung für Menschen
OBJECTS = {
    "systems": "Factsheet", "chapters": "Kapitel der Dokumentation", "datasets": "Datensatz", "dataset_docs": "Datensatz-Dokumentation", "reports": "Bericht", "sboms": "SBOM", "sbom_files": "Original-Datei einer SBOM", "exports": "Export", "risk_checks": "Risikoprüfung", "measures": "Maßnahme", "assessments": "Bewertung nach VDE SPEC 90012",
    "requirement_checks": "Stand einer Vorgabe", "slides": "Folie", "materials": "Marketing Material", "translations": "Übersetzung", "ai_drafts": "Vorschlag der KI", "vuln_cleared": "Lücke: nicht betroffen", "vuln_manual": "Lücke, von Hand erfasst",
    "sources": "Eintrag im Datenkatalog", "source_systems": "Datenkatalog: genutzt von", "attribute_kinds": "Einordnung eines Attributs", "model_fields": "Feld im Datenmodell", "field_ids": "ID eines Attributs",
    "prompt_texts": "Prompt", "prompts": "Prompt (früherer Aufbau)", "additional_risks": "Additional Risk", "risk_levels": "Schwellen der Risikomatrix", "roles": "Rolle und Rechte", "people": "Rolle einer Person",
    "members": "Anwendung einer Person", "settings": "Einstellung", "trail_settings": "Einstellung des Protokolls", "vuln_feeds": "Liste der Sicherheitslücken", "standards_feed": "Vorgabenkatalog", "protokoll": "Änderungsprotokoll"}
FIXED = {"dataset_docs": "Diese Angaben meldet docsi data, ändern lassen sie sich nur dort.", "exports": "Ein Export ist ein Nachweis, kein Stand.", "sbom_files": "Stelle die SBOM wieder her, die Datei kommt mit.", "ai_drafts": "Ein Vorschlag der KI lässt sich neu erzeugen.", "vuln_feeds": "Diese Liste lädt KIMS von selbst.", "standards_feed": "Diesen Katalog lädt KIMS von selbst.",
         "field_ids": "Eine vergebene ID bleibt für immer.", "translations": "Stelle den Text wieder her, seine Übersetzung kommt mit.", "prompts": "Diese Tabelle nutzt KIMS nicht mehr.", "protokoll": "Das ist ein Hinweis, kein Eintrag."}
VERSIONED = {"chapters", "prompt_texts"}        # jede Version ist eine eigene Zeile, der letzte Teil des Schlüssels zählt sie
COLUMNS = {"origins": "Herkunft", "rights": "Recht", "reviewed_by": "Geprüft von", "reviewed_at": "Geprüft am", "text": "Text", "name": "Name", "title": "Titel", "alt": "Beschreibung", "content": "Datei", "components": "Paketliste",
           "role": "Art", "state": "Stand", "note": "Nachweis", "category": "Kategorie", "source": "Quelle", "retired": "Stillgelegt", "starts": "Schwellen", "keep": "Wiederherstellbare Stände", "role_id": "Rolle", "scope": "Geltungsbereich",
           "kind": "Art", "url": "Adresse", "format": "Format", "created": "Erstellt", "reason": "Begründung", "model": "Modell", "field": "Feld", "value": "Wert", "position": "Reihenfolge", "type": "Dateityp", "size": "Größe", "version": "Version",
           "hinweis": "Hinweis", "test_id": "Gehört zu Testdatensatz", "summary": "Beschreibung", "severity": "Schwere", "since": "Betroffen ab", "fixed": "Behoben ab", "cve": "Kennung", "vuln": "Kennung", "data_at": "Stand der Liste", "covered": "Abgedeckt",
           "likelihood": "Wahrscheinlichkeit", "impact": "Auswirkung", "likelihood_after": "Wahrscheinlichkeit nach der Maßnahme", "impact_after": "Auswirkung nach der Maßnahme", "causes": "Ursachen", "level": "Stufe",
           "origin": "Herkunft", "user": "Von", "at": "Am", "label": "Bezeichnung", "hint": "Erklärung", "group": "Gruppe", "options": "Werte", "ki": "KI-generiert", "mensch": "Human Control", "records": "Datensätze", "files": "Dateien", "hash": "Prüfsumme", "full_at": "Vollständig geladen am",
           "chapter": "Kapitel", "profile_filled": "Ausgefüllte Angaben", "profile_total": "Angaben im Datenprofil", "analysis": "Analyse", "data_handling": "Umgang mit Daten", "report_url": "Bericht", "place": "Stelle", "de": "Deutsch", "en": "Englisch", "prompt_version": "Fassung der Anweisung"}
QUIET = {"id", "number", "revision", "user", "at", "updated_by", "updated_at", "system_id", "key"}         # ändert sich bei jedem Speichern oder steht schon in der Zeile
JSON_COLUMNS = {"data", "origins", "rights", "starts", "links", "covered"}


# ---------- Darstellen ----------
def _labels(table: str) -> dict[str, str]:
    found = {"systems": [*schema.FIELDS, *schema.ALL_FIELDS], "sources": sources.FIELDS, "datasets": datasets.FIELDS}.get(table)
    return {f["key"]: f["label"] for f in found} if found else measures.LABELS if table == "measures" else {k: r["label"] for k, r in access.BY_ID.items()} if table == "roles" else {}


def _flat(value, path: tuple = ()) -> dict[tuple, str]:
    if isinstance(value, dict):
        return {k: v for name, part in value.items() for k, v in _flat(part, (*path, str(name))).items()}
    if isinstance(value, list) and any(isinstance(v, dict) for v in value):
        return {path: "\n".join(", ".join(f"{COLUMNS.get(k, k)}: {x}" for k, x in v.items() if x not in ("", None)) if isinstance(v, dict) else str(v) for v in value)}
    return {path: ", ".join(map(str, value)) if isinstance(value, list) else "" if value is None else str(value)}


def _parts(state: dict | None) -> dict[tuple, str]:
    """Stand als einzelne Angaben"""
    result = {}
    for column, value in (state or {}).items():
        if column in QUIET:
            continue
        if column in JSON_COLUMNS and isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        result |= _flat(value, () if column == "data" and isinstance(value, dict) else (column,))
    return result


def _shown(fields_: dict, table: str, path: tuple, value: str) -> str:
    """Kennungen aus Auswahlfeldern als Bezeichnung, damit das Protokoll ohne Nachschlagen lesbar ist"""
    f = fields_.get(path[-1]) if len(path) == 1 and table in ("systems", "sources") else None
    if f and value and f["options"]:
        try:
            return schema.shown(f, {f["key"]: value}) or value
        except (KeyError, ValueError):
            return value
    if table == "roles" and path[0] == "rights":
        return access.WORDS.get(value, value)
    if table == "translations" and value:
        return {"source": COLUMNS, "state": texts.STATES}.get(path[-1], {}).get(value, value)
    if path and path[-1] == "origin":
        return COLUMNS.get(value, value)
    return value


def _differences(table: str, before: dict | None, after: dict | None) -> list[dict]:
    old, new, labels = _parts(before), _parts(after), _labels(table)
    fields_ = {f["key"]: f for f in (schema.ALL_FIELDS if table == "systems" else sources.FIELDS)}
    rows = []
    for path in dict.fromkeys([*new, *old]):
        a, b = old.get(path, ""), new.get(path, "")
        if a != b and (not path or path[-1] != "basis"):
            named = [labels.get(p) or COLUMNS.get(p) or p for p in path] or ["Inhalt"]
            rows.append({"field": " › ".join(named), "old": _shown(fields_, table, path, a), "new": _shown(fields_, table, path, b)})
    return rows


def _entity(row) -> tuple[str, str]:
    """Eintrag, zu dem eine Zeile gehört. Bei Texten mit Versionen sind es mehrere Zeilen."""
    parts = json.loads(row["key"])
    return row["object"], json.dumps(parts[:-1] if row["object"] in VERSIONED else parts, ensure_ascii=False)


def _state(row) -> dict | None:
    return json.loads(row["payload"])["state"] if row else None


def _before(db, row):
    """Voriger Stand desselben Eintrags"""
    if row["version"] > 1:
        return db.execute("SELECT * FROM log.trail WHERE object = ? AND key = ? AND version = ?", (row["object"], row["key"], row["version"] - 1)).fetchone()
    if row["object"] in VERSIONED:
        *parts, n = json.loads(row["key"])
        return db.execute("SELECT * FROM log.trail WHERE object = ? AND key = ? ORDER BY version DESC LIMIT 1", (row["object"], json.dumps([*parts, str(int(n) - 1)], ensure_ascii=False))).fetchone()
    return None


def _latest(db, row) -> int:
    """Nummer des neuesten Stands"""
    if row["object"] in VERSIONED:
        *parts, _ = json.loads(row["key"])
        start = json.dumps(parts, ensure_ascii=False)[:-1] + ', "'
        return max(int(json.loads(r["key"])[-1]) for r in db.execute("SELECT key FROM log.trail WHERE object = ? AND substr(key, 1, ?) = ?", (row["object"], len(start), start)))
    return db.execute("SELECT MAX(version) FROM log.trail WHERE object = ? AND key = ?", (row["object"], row["key"])).fetchone()[0]


def _number(row) -> int:
    return int(json.loads(row["key"])[-1]) if row["object"] in VERSIONED else row["version"]


def _why_not(db, row, keep_: int) -> str:
    """Leer, wenn sich dieser Stand wiederherstellen lässt, sonst der Grund"""
    if row["object"] in FIXED or row["object"] not in OBJECTS:
        return FIXED.get(row["object"], "Dafür gibt es noch keinen Weg zurück.")
    if _state(row) is None:
        return "Hier wurde gelöscht. Stelle den Stand davor wieder her."
    behind = _latest(db, row) - _number(row)
    exists = row["object"] not in VERSIONED or _exists(db, row)
    if not behind and exists:
        return "Das ist der aktuelle Stand."
    return f"Zu alt zum Wiederherstellen, eingestellt {"ist der letzte Stand" if keep_ == 1 else f"sind die letzten {keep_} Stände"}." if behind > keep_ else ""


def _exists(db, row) -> bool:
    keys = trail.tables(db).get(row["object"])
    return bool(keys and db.execute(f'SELECT 1 FROM main."{row["object"]}" WHERE {" AND ".join(f"CAST({k} AS TEXT) = ?" for k in keys)}', json.loads(row["key"])).fetchone())


class _Names:
    """Bezeichnungen zu Kennungen, auch von gelöschten Einträgen"""
    def __init__(self, db):
        self.db, self.known = db, {}

    def system(self, i: str) -> str:
        if i and i not in self.known:
            row = self.db.execute("SELECT payload FROM log.trail WHERE object = 'systems' AND system_id = ? AND op != 'gelöscht' ORDER BY seq DESC LIMIT 1", (i,)).fetchone()
            state = _state(row)
            self.known[i] = f"KI-{state['number']:03d} {json.loads(state['data'])['name']}" if state else "Organisation" if i != "" and len(i) < 32 else ""
        return self.known.get(i, "")

    def entry(self, row, state: dict) -> str:
        table, parts = row["object"], json.loads(row["key"])
        data = json.loads(state["data"]) if isinstance(state.get("data"), str) and state["data"].startswith("{") else {}
        if table == "systems":
            return ""            # steht schon in der Spalte Anwendung
        if table in ("datasets", "sources", "measures", "model_fields"):
            return data.get("dataset_name") or data.get("name") or data.get("title") or data.get("label") or parts[0]
        if table == "source_systems":
            source = self.db.execute("SELECT payload FROM log.trail WHERE object = 'sources' AND key = ? AND op != 'gelöscht' ORDER BY seq DESC LIMIT 1", (json.dumps(parts[:1]),)).fetchone()
            return json.loads(_state(source)["data"])["name"] if source else parts[0]
        if table == "sbom_files":
            return ""
        if table == "exports":
            return {"catalog": "Datenkatalog (YAML)", "odcs": "Datenkatalog (ODCS)", "package": "Gesamtpaket", "roles": "Rollen und Rechte (PDF)"}.get(state["kind"], state["kind"])
        if table == "translations":
            return state["place"]
        if table in ("materials", "additional_risks"):
            return state["title"]
        if table in ("sboms", "roles", "people", "members", "dataset_docs", "reports"):
            return state["name"]
        if table in ("vuln_cleared", "vuln_manual"):
            return f"{state.get('vuln') or state.get('cve')} {state['name']}"
        if table == "prompt_texts":
            return next((p["title"] for c in prompts.CHECKS for p in c["parts"] if p["key"] == parts[0]), parts[0])
        if table == "settings":
            return settings.label(parts[0]) if parts[0] in settings.SPECS else parts[0]
        if table == "ai_drafts":
            return state["field"]
        if table in ("risk_checks", "assessments", "slides", "risk_levels", "trail_settings", "standards_feed", "protokoll"):
            return ""
        return parts[1] if table in ("chapters", "requirement_checks") else parts[0]


def _entry(db, names: _Names, row, keep_: int) -> dict:
    payload, earlier = json.loads(row["payload"]), _before(db, row)
    state, before = payload["state"], _state(earlier)
    why = _why_not(db, row, keep_)
    return {**{k: row[k] for k in ("seq", "at", "source", "request", "op", "hash", "system_id", "batch")}, "op": "geändert" if row["object"] in VERSIONED and before and state else row["op"], "version": _number(row), "user": payload["user"], "role": payload["role"],
            "object": row["object"], "object_label": OBJECTS.get(row["object"], row["object"]), "key": row["key"], "system": names.system(row["system_id"]), "entry": names.entry(row, state or before or {}), "changes": _differences(row["object"], before, state), "restorable": not why, "why": why}


def _where(f: dict) -> tuple[str, list]:
    tests, values = ["1"], []
    for column, value in (("system_id", f.get("system")), ("object", f.get("object")), ("key", f.get("key")), ("source", f.get("source")), ("op", f.get("op")), ("batch", f.get("batch"))):
        if value:
            tests.append(f"{column} = ?")
            values.append(value)
    for test, value in (("json_extract(payload, '$.user') = ?", f.get("user")), ("at >= ?", f.get("since")), ("at < ?", f.get("until")), ("seq < ?", f.get("before"))):
        if value:
            tests.append(test)
            values.append(value)
    for part in (f.get("q") or "").split()[:8]:
        once = json.dumps(part, ensure_ascii=False)[1:-1]       # im Protokoll steht der Text in JSON, Angaben in data noch einmal darin
        forms = {once, json.dumps(once, ensure_ascii=False)[1:-1]}
        tests.append(f"({' OR '.join(["payload LIKE ? ESCAPE '!'"] * len(forms))} OR key LIKE ? ESCAPE '!')")
        values += [f"%{x.replace('!', '!!').replace('%', '!%').replace('_', '!_')}%" for x in (*forms, part)]
    return " AND ".join(tests), values


def keep(db) -> dict:
    row = db.execute("SELECT revision, keep FROM trail_settings").fetchone()
    return dict(row) if row else {"revision": 0, "keep": KEEP}


def page(f: dict) -> dict:
    with store.logged() as db:
        where, values = _where(f)
        now, names = keep(db), _Names(db)
        rows = db.execute(f"SELECT * FROM log.trail WHERE {where} ORDER BY seq DESC LIMIT ?", (*values, PAGE + 1)).fetchall()
        total_where, total_values = _where({**f, "before": None})
        used = [r[0] for r in db.execute("SELECT DISTINCT object FROM log.trail")]
        return {"entries": [_entry(db, names, r, now["keep"]) for r in rows[:PAGE]], "more": len(rows) > PAGE, "total": db.execute(f"SELECT COUNT(*) FROM log.trail WHERE {total_where}", total_values).fetchone()[0], "settings": {**now, "most": MAX_KEEP},
                "filters": {"objects": sorted(({"id": o, "label": OBJECTS.get(o, o)} for o in used), key=lambda o: o["label"]), "sources": [s for s in trail.SOURCES if db.execute("SELECT 1 FROM log.trail WHERE source = ? LIMIT 1", (s,)).fetchone()],
                            "users": [r[0] for r in db.execute("SELECT DISTINCT json_extract(payload, '$.user') AS u FROM log.trail ORDER BY u COLLATE NOCASE")],
                            "systems": sorted(({"id": r[0], "label": names.system(r[0])} for r in db.execute("SELECT DISTINCT system_id FROM log.trail WHERE system_id != ''").fetchall()), key=lambda s: s["label"])},
                "exempt": trail.EXEMPT}


def whole(seq: int) -> dict:
    """Ein früherer Stand mit allen Angaben"""
    with store.logged() as db:
        row = _row(db, seq)
        return {"seq": seq, "parts": [{"field": d["field"], "value": d["new"]} for d in _differences(row["object"], None, _state(row))]}


def verify() -> dict:
    with store.logged() as db:
        return trail.verify(db)


# ---------- Export ----------
def _path(text: str) -> str:
    return " › ".join(map(word, text.split(" › ")))


def workbook(f: dict) -> bytes:
    """Eine Zeile je geänderter Angabe"""
    rows = [["Eintrag Nr.", "Zeitpunkt (UTC)", "Person", "Rolle", "Quelle", "Anfrage", "KI-Anwendung", "Bereich", "Eintrag", "Version", "Aktion", "Angabe", "Alter Wert", "Neuer Wert", "Prüfsumme"]]
    with store.logged() as db:
        where, values = _where(f)
        names = _Names(db)
        for row in db.execute(f"SELECT * FROM log.trail WHERE {where} ORDER BY seq DESC LIMIT ?", (*values, MAX_EXPORT)).fetchall():
            e = _entry(db, names, row, 0)
            head = [str(e["seq"]), e["at"], e["user"], e["role"], e["source"], e["request"], e["system"], e["object_label"], _path(e["entry"]), str(e["version"]), tr("Lücke", "gap") if e["op"] == "Lücke" else e["op"]]
            rows += [[*head, _path(c["field"]), c["old"][:32000], c["new"][:32000], e["hash"]] for c in e["changes"] or [{"field": "", "old": "", "new": ""}]]
            if len(rows) > 1_000_000:
                raise store.Invalid("Zu viele Einträge für eine Excel-Datei. Bitte vorher filtern.")
    book = Workbook()
    export._sheet(book.active, "Änderungsprotokoll", rows, {12, 13, 14}, stored=(13, 14))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def raw(f: dict):
    """Unverändert, eine Zeile JSON je Eintrag. Damit lässt sich die Kette auch außerhalb von KIMS nachrechnen."""
    with store.logged() as db:
        where, values = _where(f)
        for row in db.execute(f"SELECT * FROM log.trail WHERE {where} ORDER BY seq", values):
            yield json.dumps(dict(row), ensure_ascii=False) + "\n"


# ---------- Wiederherstellen ----------
def save_keep(revision: int, number: int, user: str) -> dict:
    if not 1 <= number <= MAX_KEEP:
        raise store.Invalid(f"Möglich sind 1 bis {MAX_KEEP} Stände.")
    with store.writing() as db:
        now = keep(db)
        if now["revision"] != revision:
            raise store.Conflict("Jemand hat das inzwischen geändert. Bitte die Seite neu laden.")
        if now["keep"] != number:
            db.execute("INSERT INTO trail_settings VALUES (1, 1, ?) ON CONFLICT (id) DO UPDATE SET revision = revision + 1, keep = excluded.keep", (number,))
        return {**keep(db), "most": MAX_KEEP}


def _row(db, seq: int):
    row = db.execute("SELECT * FROM log.trail WHERE seq = ?", (seq,)).fetchone()
    if not row:
        raise store.NotFound("Diesen Eintrag gibt es im Protokoll nicht.")
    return row


def _file(db, value: str) -> bytes:
    return db.execute("SELECT content FROM log.trail_files WHERE hash = ?", (value.removeprefix("sha256:"),)).fetchone()["content"]


def _put(db, table: str, key: str, state: dict, user: str = "") -> None:
    """Zeile so speichern, wie sie im Protokoll steht. Mit user: als neuer Stand dieser Person."""
    columns = {c["name"]: c["type"] for c in db.execute(f'PRAGMA main.table_info("{table}")')}
    where, parts = " AND ".join(f"CAST({k} AS TEXT) = ?" for k in trail.tables(db)[table]), json.loads(key)
    now = db.execute(f'SELECT * FROM main."{table}" WHERE {where}', parts).fetchone()
    values = {k: _file(db, v) if columns[k] == "BLOB" and v else v for k, v in state.items() if k in columns}
    for k, v in values.items():
        if v == trail.MASKED:
            if not now:
                raise store.Conflict("Dieser Stand enthält einen Schlüssel, der nicht im Protokoll steht. Bitte neu anlegen.")
            values[k] = now[k]
    if "revision" in columns:
        values["revision"] = (now["revision"] if now else state["revision"]) + 1
    if user:
        for name, value in {"user": user, "updated_by": user, "at": store.now(), "updated_at": store.now(), "reviewed_by": None, "reviewed_at": None}.items():
            if name in columns:
                values[name] = value
    if table == "sboms":            # neu hochgeladen heißt neue Kennung, der Name ist je Anwendung eindeutig
        db.execute("DELETE FROM sboms WHERE system_id = ? AND name = ? AND id != ?", (state["system_id"], state["name"], state["id"]))
    if now:
        db.execute(f'UPDATE main."{table}" SET {", ".join(f"{k} = ?" for k in values)} WHERE {where}', (*values.values(), *parts))
    else:
        db.execute(f'INSERT INTO main."{table}" ({", ".join(values)}) VALUES ({", ".join("?" * len(values))})', tuple(values.values()))
    if table == "sboms":
        db.execute("DELETE FROM components WHERE sbom_id = ?", (state["id"],))
        for c in json.loads(_file(db, state["components"])):
            db.execute(f"INSERT INTO components ({', '.join(c)}) VALUES ({', '.join('?' * len(c))})", tuple(c.values()))


def _fitted(db, table: str, state: dict) -> dict:
    """Inhalt an das heutige Datenmodell anpassen: Gelöschte Felder fallen weg, neue bleiben leer. Danach gelten die Prüfungen wie beim Speichern."""
    if table not in ("systems", "sources"):
        return state
    old = json.loads(state["data"])
    if table == "sources":
        known = {f["key"] for f in sources.FIELDS} | {f["key"] for f in model.every_field(db)}
        old = {k: v for k, v in old.items() if k in known}
        with store.checked():
            return {**state, "data": json.dumps({**old, **sources.clean(old, old)}, ensure_ascii=False)}
    known = schema.LIMITS.keys() | {f["key"] for f in model.every_field(db)}
    old = {**dict.fromkeys(schema.LIMITS, ""), **{k: v for k, v in old.items() if k in known}}
    return {**state, "data": json.dumps(inventory._clean(old, old), ensure_ascii=False)}


def _add_field(db, row, state: dict, user: str) -> None:
    """Gelöschtes eigenes Feld: dazu gehören die leeren Werte in den Einträgen und die Rechte von damals"""
    data, gone = json.loads(state["data"]), db.execute("SELECT * FROM log.trail WHERE object = 'model_fields' AND key = ? ORDER BY version DESC LIMIT 1", (row["key"],)).fetchone()
    _put(db, "model_fields", row["key"], state)
    if data.get("object", "system") == "system":
        fields.fill(db, [state["key"]], {})
    right = f"{'field' if data.get('object', 'system') == 'system' else data['object']}.{state['key']}"
    levels = {}
    for r in db.execute("SELECT * FROM log.trail WHERE batch = ? AND object = 'roles'", (gone["batch"],)).fetchall():
        then = _state(_before(db, r))
        levels[json.loads(r["key"])[0]] = json.loads(then["rights"]).get(right, "") if then else ""
    access.grant(db, right, levels, user)


def _reload(db) -> None:
    fields.load(db)
    settings.load(db)
    access.refresh()


def restore(seq: int, user: str) -> dict:
    """Früheren Stand als neue Version speichern. War der Eintrag gelöscht, kommt alles zurück, was dabei mit gelöscht wurde."""
    try:
        with trail.by(trail.RESTORED), store.writing(after=_reload) as db:
            db.execute("BEGIN")
            db.execute("PRAGMA defer_foreign_keys = ON")       # gilt nur innerhalb der Transaktion, geprüft wird am Ende
            row = _row(db, seq)
            if why := _why_not(db, row, keep(db)["keep"]):
                raise store.Invalid(why)
            together = 0
            table, state, label = row["object"], _state(row), OBJECTS[row["object"]]
            if table in VERSIONED:
                _new_version(db, row, state, user)
            elif _exists(db, row):
                if table == "model_fields" and (lost := _lost(db, state)):
                    raise store.Conflict(f"Noch in Gebrauch und damals nicht vorhanden: {', '.join(lost)}.")
                if table == "roles":
                    state = {**state, "position": db.execute("SELECT position FROM roles WHERE id = ?", (state["id"],)).fetchone()[0]}
                _put(db, table, row["key"], _fitted(db, table, state), user)
            elif table == "model_fields":
                _add_field(db, row, state, user)
            else:
                together = _bring_back(db, row, _fitted(db, table, state))
            if row["system_id"] and db.execute("SELECT 1 FROM systems WHERE id = ?", (row["system_id"],)).fetchone():
                store.log(db, row["system_id"], user, RESTORED, f"{label}, Version {_number(row)}")
    except sqlite3.IntegrityError:
        raise store.Conflict("Dieser Stand passt nicht mehr zu den heutigen Daten. Meist fehlt ein Eintrag, zu dem er gehört, oder der Platz ist inzwischen belegt. Stelle zuerst den übergeordneten Eintrag wieder her.") from None
    return {"object": label, "version": _number(row), "together": together}


RESTORED = "Früherer Stand wiederhergestellt"


def _lost(db, state: dict) -> list[str]:
    field = next(f for f in model.every_field(db) if f["key"] == state["key"])
    kept, labels = {o["id"] for o in json.loads(state["data"]).get("options", [])}, {o["id"]: o["label"] for o in field["options"]}
    return [labels[i] for i in fields._used(db, field) if i in labels and i not in kept]


def _new_version(db, row, state: dict, user: str) -> None:
    if row["object"] == "chapters":
        inventory.find(db, state["system_id"])
        inventory._add_chapter(db, state["system_id"], state["chapter"], state["text"], user)
    else:
        with store.checked():
            prompts.save(db, state["key"], prompts.current(db, state["key"])["version"] + 1, state["text"], user, store.now())


def _bring_back(db, row, state: dict) -> int:
    """Löschung rückgängig machen, mit allem, was in derselben Aktion verschwand. Liefert, wie viele Einträge dazukamen."""
    count = 0
    _put(db, row["object"], row["key"], state)
    gone = db.execute("SELECT batch FROM log.trail WHERE object = ? AND key = ? AND op = 'gelöscht' ORDER BY version DESC LIMIT 1", (row["object"], row["key"])).fetchone()
    for other in db.execute("SELECT * FROM log.trail WHERE batch = ? AND op = 'gelöscht' AND object != 'ai_drafts' ORDER BY seq", (gone["batch"],)).fetchall():
        if other["object"] in trail.tables(db) and not _exists(db, other):
            _put(db, other["object"], other["key"], _state(_before(db, other)))
            count += 1
    return count
