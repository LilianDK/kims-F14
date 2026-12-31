"""Inventar der KI-Anwendungen: Factsheet, Dokumentation und Protokoll aller Änderungen.

Ablage in einer SQLite-Datei im Datenordner. Änderung und Protokolleintrag landen in derselben Transaktion.
Ein Factsheet ist Entwurf, bis es jemand als geprüft kennzeichnet. Jede Änderung daran macht es wieder zum Entwurf.
Kapitel der Dokumentation werden nie überschrieben, jedes Speichern ergibt die nächste Version.
"""
import asyncio
import json
import sqlite3
import uuid
from pathlib import Path

import assist
import config
import causes
import chatlog
import criteria
import datasetdocs
import datasets
import fields
import lang
import lineage
import llm
import materials
import measures
import model
import package
import prompts
import reports
import risks
import sbom
import schema
import settings
import slide
import sources
import standards
import store
import trail
import textsearch
import texts
import vcio
import vulns

SEED = Path(__file__).parent / "seed" / "systems.json"
SEED_SBOMS = Path(__file__).parent / "seed" / "sboms"   # erzeugt mit tools/seed_sboms.py
MAX_CHAPTER = 100_000
PARALLEL = 3                    # so viele Merkmale gehen gleichzeitig an das Sprachmodell
TESTS_TAKEN = "Testergebnisse übernommen"
DOCS_TAKEN, REPORT_ADDED, REPORT_REMOVED = "Dokumentation der Datensätze übernommen", "Bericht hochgeladen", "Bericht entfernt"
AI_TAKEN, AI_CONFIRMED = "KI-Vorschlag übernommen", "KI-Text bestätigt"


def init() -> None:
    Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
    with store.reading() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS systems (
                number INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, origins TEXT NOT NULL,
                updated_by TEXT NOT NULL, updated_at TEXT NOT NULL, reviewed_by TEXT, reviewed_at TEXT);
            CREATE TABLE IF NOT EXISTS chapters (
                system_id TEXT NOT NULL, chapter TEXT NOT NULL, version INTEGER NOT NULL, text TEXT NOT NULL,
                user TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (system_id, chapter, version));
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT, system_id TEXT NOT NULL, at TEXT NOT NULL, user TEXT NOT NULL,
                action TEXT NOT NULL, detail TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS assessments (
                system_id TEXT PRIMARY KEY REFERENCES systems (id) ON DELETE CASCADE, revision INTEGER NOT NULL, data TEXT NOT NULL,
                user TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS risk_checks (
                system_id TEXT PRIMARY KEY REFERENCES systems (id) ON DELETE CASCADE, revision INTEGER NOT NULL, data TEXT NOT NULL,
                user TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS seeded (key TEXT PRIMARY KEY);
            CREATE INDEX IF NOT EXISTS audit_system ON audit (system_id);
        """ + datasets.TABLE + sbom.TABLES + prompts.TABLE + assist.TABLE + risks.TABLES + model.TABLE + vulns.TABLES + sources.TABLES + standards.TABLES + measures.TABLES + textsearch.TABLE + texts.TABLE + slide.TABLE + materials.TABLE + datasetdocs.TABLE + reports.TABLE + lineage.TABLE + settings.TABLE + chatlog.TABLE + trail.SETTINGS + package.TABLE)
        with db:
            sbom.upgrade(db, _delivered())
            model.start(db)
            measures.adopt(db)
            prompts.adopt(db, store.now())
        fields.load(db)
        settings.load(db)
    _add_new_fields()
    _renew_sboms()
    _seed()
    _mark_delivered()


def _delivered() -> dict[tuple[str, str], dict]:
    return {(e["name"], e["note"]): e for path in SEED_SBOMS.glob("*.json") for e in json.loads(path.read_text(encoding="utf-8"))}


def _add_new_fields() -> None:
    """Felder, die es beim Speichern noch nicht gab, in vorhandenen Einträgen ergänzen. Die mitgelieferten bekommen ihren Wert, andere bleiben offen."""
    known = {e["values"]["name"]: e["values"] for e in json.loads(SEED.read_text(encoding="utf-8"))}
    with store.writing() as db:
        fields.fill(db, schema.LIMITS, known)


def _renew_sboms() -> None:
    """Mitgelieferte SBOMs mit einem Update erneuern. Was jemand selbst hochgeladen oder gelöscht hat, bleibt so."""
    keys = {e["values"]["name"]: e["key"] for e in json.loads(SEED.read_text(encoding="utf-8"))}
    with store.writing() as db:
        rows = db.execute("SELECT s.system_id, s.name, s.note, y.data FROM sboms s JOIN systems y ON y.id = s.system_id WHERE s.user = 'Vorbelegung'").fetchall()
        for row in rows:
            if key := keys.get(json.loads(row["data"])["name"]):
                for new in json.loads((SEED_SBOMS / f"{key}.json").read_text(encoding="utf-8")):
                    if new["name"] == row["name"] and new["note"] != row["note"]:
                        sbom.replace(db, row["system_id"], uuid.uuid4().hex, new["name"], new, new["note"], "Vorbelegung", store.now())
                        store.log(db, row["system_id"], "Vorbelegung", "SBOM erneuert", f"{new['name']}, {len(new['components'])} Einträge")


def _seed() -> None:
    """Mitgelieferte Anwendungen anlegen, jede genau einmal. Geänderte oder gelöschte Einträge bleiben, wie sie sind."""
    for entry in json.loads(SEED.read_text(encoding="utf-8")):
        with store.writing() as db:
            if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (entry["key"],)).rowcount:
                system_id = _insert(db, schema.clean(entry["values"]), "Vorbelegung", "ki", "Claude")
                for chapter, text in entry.get("chapters", {}).items():
                    _add_chapter(db, system_id, chapter, text, "Vorbelegung")
                for entry_sbom in json.loads((SEED_SBOMS / f"{entry['key']}.json").read_text(encoding="utf-8")):
                    sbom.replace(db, system_id, uuid.uuid4().hex, entry_sbom["name"], entry_sbom, entry_sbom["note"], "Vorbelegung", store.now())


def _mark_delivered() -> None:
    """Mitgelieferte Texte als KI-generiert kennzeichnen, einmalig. Was jemand inzwischen geändert hat, bleibt ohne Angabe."""
    delivered = {e["values"]["name"]: e["values"] for e in json.loads(SEED.read_text(encoding="utf-8"))}
    with store.writing() as db:
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES ('herkunft-ki-felder')").rowcount == 0:
            return
        for row in db.execute("SELECT id, data, origins FROM systems").fetchall():
            values, old = json.loads(row["data"]), json.loads(row["origins"])
            new = delivered.get(values["name"])
            if not new:
                continue
            at = db.execute("SELECT MIN(at) AS at FROM audit WHERE system_id = ?", (row["id"],)).fetchone()["at"]
            marks = {k: o for k, o in assist.seeded(values, at).items() if k not in old and all(values.get(f, "") == new.get(f, "") for f in assist.FIELDS[k])}
            db.execute("UPDATE systems SET origins = ? WHERE id = ?", (json.dumps({**old, **marks}), row["id"]))


def find(db, system_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM systems WHERE id = ?", (system_id,)).fetchone()
    if not row:
        raise store.NotFound("Diese KI-Anwendung gibt es nicht.")
    return row


def _view(row: sqlite3.Row, filled: list[str], tests: int, packages: int, ratings: dict, checks: dict, catalog: list[dict], docs: list[dict], reported) -> dict:
    values, origins = json.loads(row["data"]), json.loads(row["origins"])
    if any(values[i] or values[f"{i}_reason"] for i in criteria.IDS) and "A1" not in filled:
        filled = ["A1", *filled]    # füllt sich aus der Prüfung im Factsheet
    filled += [c for c in sorted({*datasetdocs.chapters(docs), *reported}) if c not in filled]     # Nachweise aus docsi data und hochgeladene Berichte
    return {"id": row["id"], "number": f"KI-{row['number']:03d}", "revision": row["revision"], "values": values,
            "open": schema.open_fields(values), "chapters": filled, "test_datasets": tests, "dataset_docs": datasetdocs.summary(docs), "packages": packages, "vcio": vcio.summary(ratings),
            "risks": risks.summary(checks, catalog), "criteria": {"conclusion": criteria.conclusion(values), "report": criteria.report(values, origins),
            "origins": {k: {**{x: o[x] for x in ("origin", "model", "user", "at")}, "stale": o["basis"] != criteria.basis(values)} for k, o in origins.items() if k in criteria.IDS}},
            "ai": assist.shown(values, origins),
            "reviewed_by": row["reviewed_by"],
            "reviewed_at": row["reviewed_at"], "updated_by": row["updated_by"], "updated_at": row["updated_at"]}


def _latest_chapters(db, system_id: str = "") -> dict[str, dict[str, sqlite3.Row]]:
    """Neueste Fassung je Kapitel, von allen Anwendungen oder nur von einer"""
    rows = db.execute(f"SELECT system_id, chapter, MAX(version) AS version, text, user, at FROM chapters {'WHERE system_id = ?' if system_id else ''} GROUP BY system_id, chapter", (system_id,) if system_id else ())
    result: dict[str, dict[str, sqlite3.Row]] = {}
    for r in rows:
        result.setdefault(r["system_id"], {})[r["chapter"]] = r
    return result


def _list() -> list[dict]:
    with store.reading() as db:
        chapters = _latest_chapters(db)
        tests, packages = datasets.test_counts(db), sbom.package_counts(db)
        docs, reported = datasetdocs.by_system(db), reports.chapters(db)
        ratings, checks, catalog = entries(db, "assessments"), entries(db, "risk_checks"), risks.catalog(db)
        changed = dict(db.execute("SELECT system_id, MAX(at) FROM audit GROUP BY system_id").fetchall())
        return [{**_view(row, [c for c, r in chapters.get(row["id"], {}).items() if r["text"]], tests.get(row["id"], 0), packages.get(row["id"], 0),
                      ratings.get(row["id"], {}), checks.get(row["id"], {}), catalog, docs.get(row["id"], []), reported.get(row["id"], ())), "changed_at": changed[row["id"]]}
                for row in db.execute("SELECT * FROM systems ORDER BY number")]


_kept = store.Kept(_list, most=2)


def list_all() -> list[dict]:
    """Alle Anwendungen für die Liste, ohne Rechte einer Person. Bleibt je Sprache im Speicher, bis jemand speichert: nur lesen."""
    return _kept(lang.current())


def get(system_id: str) -> dict:
    """Eine Anwendung mit Texten der Dokumentation und Protokoll."""
    with store.reading() as db:
        history = [_event(h) for h in db.execute("SELECT at, user, action, detail FROM audit WHERE system_id = ? ORDER BY id DESC", (system_id,))]
        return _full(db, find(db, system_id), _latest_chapters(db, system_id).get(system_id, {}), history, datasets.of_system(db, system_id), sbom.package_counts(db, system_id).get(system_id, 0),
                     _stand(db, "assessments", system_id), _stand(db, "risk_checks", system_id), risks.catalog(db), measures.of_system(db, system_id), slide.stored(db, system_id),
                     materials.of_system(db, system_id), sbom.of_system(db, system_id), datasetdocs.of_system(db, system_id), reports.of_system(db, system_id))


def each():
    """Alle Anwendungen nacheinander, je wie get(). Jede Tabelle wird nur einmal gelesen, sonst dauern Graph und Exporte bei vielen Anwendungen Minuten."""
    with store.reading() as db:
        db.execute("BEGIN")         # ein Stand für alle Tabellen
        chapters, linked, counts, catalog, names = _latest_chapters(db), datasets.by_system(db), sbom.package_counts(db), risks.catalog(db), causes.all_data(db)
        ratings, checks = ({r["system_id"]: _entry(r) for r in db.execute(f"SELECT * FROM {table}")} for table in ("assessments", "risk_checks"))
        history = store.grouped(db.execute("SELECT system_id, at, user, action, detail FROM audit ORDER BY id DESC"), _event)
        planned, slides, files, boms = measures.by_system(db), slide.all_stored(db), materials.by_system(db), sbom.by_system(db)
        docs, reported = datasetdocs.by_system(db), reports.by_system(db)
        rows = db.execute("SELECT * FROM systems ORDER BY number").fetchall()
        db.rollback()               # ab hier wartet niemand mehr, der speichern will
        for row in rows:
            i = row["id"]
            yield _full(db, row, chapters.pop(i, {}), history.pop(i, []), linked.pop(i, []), counts.get(i, 0), ratings.pop(i, None) or _entry(None), checks.pop(i, None) or _entry(None), catalog,
                        planned.pop(i, []), slides.pop(i, (0, {})), files.pop(i, []), boms.pop(i, []), docs.pop(i, []), reported.pop(i, []), names)


def _event(row) -> dict:
    return {k: row[k] for k in ("at", "user", "action", "detail")}


def _full(db, row, latest: dict, history: list[dict], linked: list[dict], packages: int, assessment: dict, risk_check: dict, catalog: list[dict], planned: list[dict],
          slides: tuple[int, dict], files: list[dict], boms: list[dict], docs: list[dict], reported: list[dict], names: dict[str, str] | None = None) -> dict:
    return {**_view(row, [c for c, r in latest.items() if r["text"]], sum(d["role"] == "test" for d in linked), packages, assessment["entries"], risk_check["entries"], catalog, docs, {x["chapter"] for x in reported}),
            "dataset_docs_list": docs, "reports": reported, "assessment": assessment, "risk_check": {**risk_check, "causes": causes.labels(db, risk_check["entries"], names)}, "measures": planned,
            "marketing": {"slide": slide.view(*slides, json.loads(row["data"])), "materials": files},
            "datasets": linked, "sboms": boms, "history": history, "changed_at": history[0]["at"],
            "documentation": {c: {k: r[k] for k in ("version", "text", "user", "at")} for c, r in latest.items()}}


def _origins(before: dict, values: dict, old: dict, user: str, origin: str = "mensch", model: str = "", found: dict | None = None) -> dict:
    """Herkunft je Merkmal und je Feld mit KI-Hilfe. found: übernommene Vorschläge. Wer Ergebnis oder Begründung ändert, übernimmt das Merkmal. Leere Merkmale haben keine Herkunft."""
    result = assist.origins(before, values, old, user, found or {})
    for i in criteria.IDS:
        keys = (i, f"{i}_reason")
        if not any(values[k] for k in keys):
            continue
        if i in old and all(before.get(k, "") == values[k] for k in keys):
            result[i] = old[i]
        else:
            result[i] = {"origin": origin, "model": model, "user": user, "at": store.now(), "basis": criteria.basis(values)}
    return result


def _insert(db, values: dict, user: str, origin: str = "mensch", model: str = "") -> str:
    system_id = uuid.uuid4().hex
    db.execute("INSERT INTO systems (id, revision, data, origins, updated_by, updated_at) VALUES (?, 1, ?, ?, ?, ?)",
               (system_id, json.dumps(values, ensure_ascii=False), json.dumps(_origins({}, values, {}, user, origin, model)), user, store.now()))
    store.log(db, system_id, user, "Angelegt", values["name"])
    return system_id


def _clean(values: dict, before: dict | None = None) -> dict:
    """before: bisheriger Datensatz. Werte stillgelegter Felder daraus bleiben unverändert erhalten."""
    parked = {k: v for k, v in (before or {}).items() if k not in schema.LIMITS}
    with store.checked():
        cleaned = schema.clean({k: v for k, v in values.items() if k not in parked})
        schema.check_words(cleaned, before or {})
        return {**parked, **cleaned}


def _by_hand(sent: dict, before: dict) -> dict:
    kinds = {f["key"] for f in schema.FIELDS if f["type"] == "tests"}
    return {k: schema.by_hand(v, before.get(k, "")) if k in kinds and v else v for k, v in sent.items()}


def create(values: dict, user: str) -> dict:
    values = _clean(_by_hand(values, {}))
    with store.writing() as db:
        system_id = _insert(db, values, user)
    return get(system_id)


def _current(db, system_id: str, revision: int) -> sqlite3.Row:
    row = find(db, system_id)
    if row["revision"] != revision:
        raise store.Conflict("Jemand hat das Factsheet inzwischen geändert. Bitte die Seite neu laden.")
    return row


def update(system_id: str, revision: int, sent: dict, user: str, taken: dict | None = None) -> dict:
    """Nur die mitgeschickten Felder ändern. taken: übernommene Vorschläge der KI. Prüfen und Zusammenführen gehören in dieselbe Transaktion."""
    with store.writing() as db:
        row = _current(db, system_id, revision)
        before = json.loads(row["data"])
        merged = {**before, **_by_hand(sent, before)}
        # Wer die Risikostufe nicht bearbeiten darf, schickt sie nicht mit. Entfällt sie durch die Änderung, wird sie geleert
        if "risk" not in sent and not schema.has_risk({**merged, "eu_ai": criteria.result(merged)}):
            merged["risk"] = ""
        values = _clean(merged, before)
        changed = [f["label"] for f in schema.ALL_FIELDS if before[f["key"]] != values[f["key"]]]
        if changed:
            old = json.loads(row["origins"])
            origins = _origins(before, values, old, user, found=assist.drafts(db, system_id, taken or {}))
            _store(db, system_id, values, origins, user, "Factsheet geändert", ", ".join(changed))
            if by_ai := [k for k in assist.KINDS if origins.get(k, {}).get("origin") == "ki" and origins[k] != old.get(k)]:
                store.log(db, system_id, user, AI_TAKEN, _labels(by_ai))
    return get(system_id)


def by_name(system: str) -> str:
    """Kennung zu Nr., Kennung oder Name einer Anwendung, so wie Programme sie in den Schnittstellen nennen"""
    found = next((s["id"] for s in list_all() if system.casefold() in (s["id"], s["number"].casefold(), s["values"]["name"].casefold())), None)
    if not found:
        raise store.NotFound("Diese KI-Anwendung gibt es nicht.")
    return found


def take_dataset_docs(system_id: str, sent: list[dict], user: str) -> dict:
    """Dokumentation der Datensätze aus docsi data übernehmen, immer der ganze Stand einer Anwendung"""
    with store.checked(), store.writing() as db:
        find(db, system_id)
        if changed := datasetdocs.replace(db, system_id, sent, store.now()):
            store.log(db, system_id, user, DOCS_TAKEN, ", ".join(changed)[:500])
        return {"system": system_id, "changed": len(changed), "state": datasetdocs.state(datasetdocs.of_system(db, system_id))}


# ---------- Berichte zu Evaluation und Performance ----------
def add_report(system_id: str, chapter: str, name: str, content: bytes, user: str) -> dict:
    with trail.by(trail.IMPORT), store.checked(), store.writing() as db:
        find(db, system_id)
        name = reports.insert(db, system_id, chapter, name, content, user, store.now())
        store.log(db, system_id, user, REPORT_ADDED, f"{chapter}, „{name}“")
    return get(system_id)


def remove_report(system_id: str, report_id: str, user: str) -> dict:
    with store.writing() as db:
        old = reports.find(db, system_id, report_id)
        db.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        store.log(db, system_id, user, REPORT_REMOVED, f"{old['chapter']}, „{old['name']}“")
    return get(system_id)


def report(system_id: str, report_id: str) -> dict:
    with store.reading() as db:
        return reports.find(db, system_id, report_id)


def take_tests(system: str, results: list[dict], user: str) -> dict:
    """Testergebnisse aus der Evaluation übernehmen. system: Nr., Kennung oder Name. Je Test zählt das neueste Datum.
    Geprüfte Factsheets bleiben geprüft, solange sich nur Datum und Text ändern. Ein neuer Stand macht sie wieder zum Entwurf."""
    system_id = by_name(system)
    field = next((f for f in schema.FIELDS if f["key"] == "tests"), None)
    if not field:
        raise store.Conflict("Das Feld „Tests“ ist stillgelegt.")
    kinds, states = {o["label"].casefold(): o["id"] for o in field["options"] if not o["retired"]}, {label.casefold(): k for k, label in schema.TEST_STATES.items()}
    with store.writing() as db:
        row = find(db, system_id)
        before = json.loads(row["data"])
        old = schema.tests(before["tests"])
        now, taken, older = dict(old), [], []
        for r in results:
            key, state = kinds.get(r["test"].strip().casefold()), states.get(r["state"].strip().casefold())
            if not key:
                raise store.Invalid(f"Unbekannter Test „{r['test'][:60]}“. Möglich sind: {', '.join(o['label'] for o in field['options'] if not o['retired'])}.")
            if not state:
                raise store.Invalid(f"Unbekannter Stand „{r['state'][:60]}“. Möglich sind: {', '.join(schema.TEST_STATES.values())}.")
            if now.get(key, {}).get("date", "") > r["date"]:
                older.append(r["test"])
                continue
            now[key] = {"state": state, "date": r["date"], "result": r["result"].strip(), "origin": schema.INTERFACE}
            taken.append(r["test"])
        values = _clean({**before, "tests": json.dumps(now, ensure_ascii=False)}, before)
        if values != before:
            new = schema.tests(values["tests"])
            detail = ", ".join(f"{o['label']} {schema.TEST_STATES[new[o['id']]['state']]}" for o in field["options"] if o["id"] in new and new[o["id"]] != old.get(o["id"]))
            if any(old.get(k, {}).get("state") != t["state"] for k, t in new.items()):
                _store(db, system_id, values, json.loads(row["origins"]), user, TESTS_TAKEN, detail)
            else:
                db.execute("UPDATE systems SET revision = revision + 1, data = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), system_id))
                store.log(db, system_id, user, TESTS_TAKEN, detail)
    return {"system": system_id, "taken": taken, "older": older}


def _store(db, system_id: str, values: dict, origins: dict, user: str, action: str, detail: str) -> None:
    """Neuer Stand des Factsheets, damit ist es wieder Entwurf."""
    db.execute("""UPDATE systems SET revision = revision + 1, data = ?, origins = ?, updated_by = ?, updated_at = ?,
                  reviewed_by = NULL, reviewed_at = NULL WHERE id = ?""",
               (json.dumps(values, ensure_ascii=False), json.dumps(origins), user, store.now(), system_id))
    store.log(db, system_id, user, action, detail)


def _titles(ids: list[str]) -> str:
    return ", ".join(c["title"] for c in criteria.CRITERIA if c["id"] in ids)


async def generate_criteria(system_id: str, revision: int, ids: list[str] | None, user: str) -> dict:
    """Merkmale nach Art. 3 Nr. 1 aus den Zweckfeldern entwerfen lassen, jedes mit eigenem Prompt. Scheitert eines, wird nichts übernommen. Ohne ids alle, die nicht unter Human Control stehen."""
    with store.reading() as db:
        row = _current(db, system_id, revision)
        common, own = prompts.current(db, "art3"), {i: prompts.current(db, i) for i in criteria.IDS}
    before, origins = json.loads(row["data"]), json.loads(row["origins"])
    if ids is None:
        ids = [i for i in criteria.IDS if origins.get(i, {}).get("origin") != "mensch"]
        if not ids:
            raise store.Invalid("Alle Merkmale stehen unter Human Control. Einzelne lassen sich direkt am Feld neu erzeugen.")
    if not ids or set(ids) - set(criteria.IDS):
        raise store.Invalid("Unbekanntes Merkmal.")
    if not any(before[k] for k in criteria.INPUTS):
        raise store.Invalid("Bitte zuerst die Zweckfelder ausfüllen, daraus entstehen die Texte.")
    labels = {f["key"]: f["label"] for f in schema.FIELDS}
    material = "\n\n".join(f"{labels[k]}:\n{before[k] or '(keine Angabe)'}" for k in criteria.INPUTS)
    slots = asyncio.Semaphore(PARALLEL)

    async def draft(i: str) -> dict:
        async with slots:
            answer = await llm.complete(prompts.assemble(common["text"], own[i]["text"], criteria.format_rule([i])), material)
        return criteria.read_answer(answer, [i], schema.LIMITS["art3_1_reason"])
    tasks = [asyncio.create_task(draft(i)) for i in ids]
    try:
        generated = {k: v for part in await asyncio.gather(*tasks) for k, v in part.items()}
    except ValueError as exc:
        raise llm.LLMError(str(exc)) from None
    finally:
        for task in tasks:              # nach einem Fehler nicht weiter rechnen lassen
            task.cancel()
    values = {**before, **generated}
    detail = (", ".join(f"{_titles([i])} (Prompt Version {own[i]['version']})" for i in criteria.IDS if i in ids)
              + f", Modell {settings.get('llm_model')}, gemeinsamer Teil Version {common['version']}")
    values["eu_ai"] = criteria.result(values)
    if values["risk"] and not schema.has_risk(values):
        detail += f". Risikostufe „{values['risk']}“ entfällt, weil es danach kein KI-System ist"
        values["risk"] = ""
    values = _clean(values, before)
    with trail.by(trail.AI), store.writing() as db:
        _current(db, system_id, revision)       # inzwischen geändert? Dann nichts überschreiben
        kept = {k: o for k, o in origins.items() if k not in ids}
        _store(db, system_id, values, _origins(before, values, kept, user, "ki", settings.get("llm_model")), user, "Von KI erzeugt", detail)
    return get(system_id)


def confirm_criterion(system_id: str, revision: int, criterion: str, user: str) -> dict:
    """Einen Entwurf der KI unverändert übernehmen. Danach steht das Merkmal unter Human Control."""
    with store.writing() as db:
        row = _current(db, system_id, revision)
        values, origins = json.loads(row["data"]), json.loads(row["origins"])
        if criterion not in origins:
            raise store.Invalid("Zu diesem Merkmal gibt es noch nichts zu bestätigen.")
        origins[criterion] = {"origin": "mensch", "model": "", "user": user, "at": store.now(), "basis": criteria.basis(values)}
        _store(db, system_id, values, origins, user, "Von Hand bestätigt", _titles([criterion]))
    return get(system_id)


def _labels(keys: list[str]) -> str:
    return ", ".join(f["label"] for f in schema.FIELDS if f["key"] in keys)


async def assist_field(system_id: str, key: str, body, readable: list[str], user: str) -> dict:
    """KI-Hilfe zu einem Feld (assist.py). Am Factsheet ändert sich nichts."""
    with store.reading() as db:
        row = find(db, system_id)
        common, own = prompts.current(db, "assist"), prompts.current(db, key)
    unknown = body.values.keys() - schema.LIMITS.keys()
    if unknown or any(len(v) > schema.LIMITS[k] for k, v in body.values.items()):
        raise store.Invalid("Unbekanntes oder zu langes Feld.")
    saved = json.loads(row["data"])
    values = {k: v for k, v in {**saved, **{k: v.strip() for k, v in body.values.items()}}.items() if k in readable}
    if key == "risk" and not schema.has_risk(saved):
        raise store.Invalid("Eine Risikostufe gibt es nur für KI-Systeme im Anwendungsbereich der KI-Verordnung. Diese Anwendung ist kein KI-System oder ausgenommen.")
    if assist.KINDS[key] != "text" and not any(values[k] for k in criteria.INPUTS):
        raise store.Invalid("Bitte zuerst die Zweckfelder ausfüllen, daraus entsteht der Vorschlag.")
    if body.mode == "check" and not values[key]:
        raise store.Invalid("Das Feld ist noch leer.")
    if assist.KINDS[key] == "text" and body.mode == "write" and not (body.notes.strip() or body.draft.strip() or values[key]):
        raise store.Invalid("Bitte erst ein paar Stichpunkte eingeben.")
    found = await assist.ask(key, body.mode, common["text"], own["text"], assist.material(key, values, body.notes.strip(), body.draft.strip(), body.wish.strip()))
    if body.mode == "check":
        return found
    with trail.by(trail.AI), store.writing() as db:
        find(db, system_id)         # inzwischen gelöscht?
        return {"id": assist.keep(db, system_id, key, found, criteria.basis(values), user), "model": settings.get("llm_model"), **found}


def confirm_field(system_id: str, revision: int, key: str, user: str) -> dict:
    """Einen Text der KI unverändert übernehmen. Danach steht das Feld unter Human Control."""
    with store.writing() as db:
        row = _current(db, system_id, revision)
        values, origins = json.loads(row["data"]), json.loads(row["origins"])
        if key not in assist.KINDS or key not in origins:
            raise store.Invalid("Zu diesem Feld gibt es nichts zu bestätigen.")
        origins[key] = assist.by_human(values, user)
        _store(db, system_id, values, origins, user, AI_CONFIRMED, _labels([key]))
    return get(system_id)


def review(system_id: str, revision: int, user: str) -> dict:
    with store.writing() as db:
        _current(db, system_id, revision)
        db.execute("UPDATE systems SET revision = revision + 1, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
                   (user, store.now(), system_id))
        store.log(db, system_id, user, "Factsheet geprüft")
    return get(system_id)


def delete(system_id: str, user: str) -> None:
    """Löscht Factsheet und Dokumentation. Das Protokoll bleibt in der Datenbank."""
    with store.writing() as db:
        store.log(db, system_id, user, "Gelöscht", json.loads(find(db, system_id)["data"])["name"])
        db.execute("DELETE FROM systems WHERE id = ?", (system_id,))
        db.execute("DELETE FROM chapters WHERE system_id = ?", (system_id,))
        db.execute("DELETE FROM requirement_checks WHERE system_id = ?", (system_id,))


def _add_chapter(db, system_id: str, chapter: str, text: str, user: str, based_on: int | None = None) -> None:
    last = db.execute("SELECT version, text FROM chapters WHERE system_id = ? AND chapter = ? ORDER BY version DESC LIMIT 1",
                      (system_id, chapter)).fetchone()
    version, before = (last["version"], last["text"]) if last else (0, "")
    if based_on is not None and based_on != version:
        raise store.Conflict("Jemand hat dieses Kapitel inzwischen geändert. Bitte den eigenen Text sichern und neu laden.")
    if text != before:
        db.execute("INSERT INTO chapters VALUES (?, ?, ?, ?, ?, ?)", (system_id, chapter, version + 1, text, user, store.now()))
        store.log(db, system_id, user, "Dokumentation geändert", f"{chapter}, Version {version + 1}")


def _check_chapter(chapter: str) -> None:
    if chapter not in schema.CHAPTER_IDS:
        raise store.NotFound("Dieses Kapitel gibt es nicht.")


def save_chapter(system_id: str, chapter: str, based_on: int, text: str, user: str) -> dict:
    _check_chapter(chapter)
    text = text.strip()
    if len(text) > MAX_CHAPTER:
        raise store.Invalid(f"Das Kapitel ist zu lang (höchstens {MAX_CHAPTER} Zeichen).")
    with store.writing() as db:
        find(db, system_id)
        _add_chapter(db, system_id, chapter, text, user, based_on)
    return get(system_id)


def chapter_versions(system_id: str, chapter: str) -> list[dict]:
    _check_chapter(chapter)
    with store.reading() as db:
        find(db, system_id)
        rows = db.execute("SELECT version, text, user, at FROM chapters WHERE system_id = ? AND chapter = ? ORDER BY version DESC",
                          (system_id, chapter))
        return [dict(r) for r in rows]


# ---------- Datensätze ----------
def _clean_dataset(values: dict) -> dict:
    with store.checked():
        return datasets.clean(values)


def _dataset(db, system_id: str, dataset_id: str) -> dict:
    dataset = datasets.find(db, system_id, dataset_id)
    if not dataset:
        raise store.NotFound("Diesen Datensatz gibt es nicht.")
    return dataset


def _dataset_label(dataset: dict) -> str:
    return f"{datasets.ROLES[dataset['role']]} {dataset['number']}, {dataset['values']['dataset_name']}"


def add_dataset(system_id: str, role: str, test_id: str | None, values: dict, user: str) -> dict:
    values = _clean_dataset(values)
    if role not in datasets.ROLES:
        raise store.Invalid("Unbekannte Art von Datensatz.")
    if (role == "test") != (test_id is None):
        raise store.Invalid("Validierungs- und Trainingsdatensätze gehören immer zu einem Testdatensatz.")
    with store.writing() as db:
        find(db, system_id)
        if test_id is not None and _dataset(db, system_id, test_id)["role"] != "test":
            raise store.Invalid("Verknüpfen geht nur mit einem Testdatensatz.")
        if test_id is not None and any(d["test_id"] == test_id and d["role"] == role for d in datasets.of_system(db, system_id)):
            raise store.Conflict(f"Zu diesem Testdatensatz gibt es schon einen {datasets.ROLES[role]}.")
        store.log(db, system_id, user, "Datensatz angelegt", _dataset_label(datasets.insert(db, system_id, role, test_id, values)))
    return get(system_id)


def update_dataset(system_id: str, dataset_id: str, revision: int, sent: dict, user: str) -> dict:
    with store.writing() as db:
        before = _dataset(db, system_id, dataset_id)
        values = _clean_dataset({**before["values"], **sent})
        if before["revision"] != revision:
            raise store.Conflict("Jemand hat den Datensatz inzwischen geändert. Bitte die Seite neu laden.")
        if before["values"] != values:
            db.execute("UPDATE datasets SET revision = revision + 1, data = ? WHERE id = ?",
                       (json.dumps(values, ensure_ascii=False), dataset_id))
            store.log(db, system_id, user, "Datensatz geändert", _dataset_label({**before, "values": values}))
    return get(system_id)


def delete_dataset(system_id: str, dataset_id: str, user: str) -> dict:
    """Mit einem Testdatensatz verschwinden auch die Angaben zu seinem Validierungs- und Trainingsdatensatz."""
    with store.writing() as db:
        _dataset(db, system_id, dataset_id)
        for d in datasets.of_system(db, system_id):
            if dataset_id in (d["id"], d["test_id"]):
                store.log(db, system_id, user, "Datensatz gelöscht", _dataset_label(d))
        db.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
    return get(system_id)


# ---------- SBOMs ----------
def add_sbom(system_id: str, name: str, content: bytes, user: str) -> dict:
    name = name.strip()
    if not name or len(name) > 200:
        raise store.Invalid("Der Dateiname fehlt oder ist zu lang.")
    with store.checked():
        parsed = sbom.parse(content)
    with trail.by(trail.IMPORT), store.writing() as db:
        find(db, system_id)
        sbom.replace(db, system_id, uuid.uuid4().hex, name, parsed, "", user, store.now(), content)
        store.log(db, system_id, user, "SBOM hochgeladen", f"{name}, {len(parsed['components'])} Einträge")
    return get(system_id)


def delete_sbom(system_id: str, sbom_id: str, user: str) -> dict:
    with store.writing() as db:
        row = db.execute("SELECT name FROM sboms WHERE id = ? AND system_id = ?", (sbom_id, system_id)).fetchone()
        if not row:
            raise store.NotFound("Diese SBOM gibt es nicht.")
        db.execute("DELETE FROM sboms WHERE id = ?", (sbom_id,))
        store.log(db, system_id, user, "SBOM gelöscht", row["name"])
    return get(system_id)


def packages() -> list[dict]:
    with store.reading() as db:
        return sbom.packages(db)


# ---------- Bewertung nach VDE SPEC 90012 und Risiken ----------
def entries(db, table: str) -> dict[str, dict]:
    return {r["system_id"]: json.loads(r["data"]) for r in db.execute(f"SELECT system_id, data FROM {table}")}


def _stand(db, table: str, system_id: str) -> dict:
    return _entry(db.execute(f"SELECT * FROM {table} WHERE system_id = ?", (system_id,)).fetchone())


def _entry(row) -> dict:
    return {"revision": row["revision"], "entries": json.loads(row["data"]), "user": row["user"], "at": row["at"]} if row \
        else {"revision": 0, "entries": {}, "user": "", "at": ""}


def _save_entries(table: str, clean, describe, action: str, system_id: str, revision: int, entries: dict, user: str) -> dict:
    with store.writing() as db:
        find(db, system_id)
        stand = _stand(db, table, system_id)
        if stand["revision"] != revision:
            raise store.Conflict("Jemand hat diese Angaben inzwischen geändert. Bitte die Seite neu laden.")
        old = stand["entries"]
        with store.checked():
            entries = clean(db, old, entries)
        changed = [k for k in dict.fromkeys([*entries, *old]) if old.get(k) != entries.get(k)]
        if changed:
            db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?, ?, ?)",
                       (system_id, revision + 1, json.dumps(entries, ensure_ascii=False), user, store.now()))
            store.log(db, system_id, user, action,
                 ", ".join(f"{k} {describe(old.get(k, {}))} zu {describe(entries.get(k, {}))}" for k in changed))
    return get(system_id)


def assess(system_id: str, revision: int, ratings: dict, user: str) -> dict:
    return _save_entries("assessments", lambda _db, _old, new: vcio.clean(new), lambda r: r.get("level") or "offen", "Bewertung geändert", system_id, revision, ratings, user)


def check_risks(system_id: str, revision: int, checks: dict, user: str, visible=lambda _ref: True) -> dict:
    """visible: welche Ursachen die Person lesen darf. Verborgene bleiben beim Speichern erhalten."""
    def clean(db, old, new):        # Stillgelegte Risiken bleiben änderbar, wo sie schon eingetragen sind, ebenso frühere Ursachen
        before = {k: c.get("causes", []) for k, c in old.items()}
        new = {k: {**c, "causes": [*c["causes"], *[r for r in before.get(k, []) if not visible(r)]]} for k, c in new.items()}
        possible = {o["ref"] for o in causes.options(db, system_id) if visible(o["ref"])}
        return risks.clean(new, {r["id"] for c in risks.catalog(db) for r in c["risks"] if not r["retired"] or r["id"] in old}, possible.union(*before.values()))
    return _save_entries("risk_checks", clean, risks.describe, "Risiken geändert", system_id, revision, checks, user)


def cause_options(system_id: str) -> list[dict]:
    with store.reading() as db:
        find(db, system_id)
        return causes.options(db, system_id)


# ---------- Maßnahmen ----------
def save_measure(system_id: str, measure_id: str, revision: int, sent: dict, user: str) -> dict:
    """Anlegen (ohne Kennung) oder ändern. Nicht mitgeschickte Angaben bleiben, wie sie sind."""
    with store.writing() as db:
        find(db, system_id)
        before = measures.find(db, system_id, measure_id) if measure_id else {}
        if before and before["revision"] != revision:
            raise store.Conflict("Jemand hat diese Maßnahme inzwischen geändert. Bitte die Seite neu laden.")
        old = {k: before[k] for k in measures.LABELS} if before else {}
        with store.checked():
            values = measures.clean(sent, old, {r["id"] for c in risks.catalog(db) for r in c["risks"]}, {r["id"] for r in standards.requirements(db)})
        if not before:
            made = measures.insert(db, system_id, values, user)
            store.log(db, system_id, user, measures.SAVED[0], f"{made['number']} {made['title']}")
        elif changed := [label for k, label in measures.LABELS.items() if old[k] != values[k]]:
            db.execute("UPDATE measures SET revision = revision + 1, data = ?, user = ?, at = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), user, store.now(), measure_id))
            store.log(db, system_id, user, measures.SAVED[1], f"{before['number']} {values['title']}: {', '.join(changed)}")
    return get(system_id)


def delete_measure(system_id: str, measure_id: str, user: str) -> dict:
    with store.writing() as db:
        before = measures.find(db, system_id, measure_id)
        db.execute("DELETE FROM measures WHERE id = ?", (measure_id,))
        store.log(db, system_id, user, measures.SAVED[2], f"{before['number']} {before['title']}")
    return get(system_id)
