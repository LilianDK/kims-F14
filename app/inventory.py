"""Inventar der KI-Anwendungen: Factsheet, Dokumentation und Protokoll aller Änderungen.

Ablage in einer SQLite-Datei im Datenordner. Änderung und Protokolleintrag landen in derselben Transaktion.
Ein Factsheet ist Entwurf, bis es jemand als geprüft kennzeichnet. Jede Änderung daran macht es wieder zum Entwurf.
Kapitel der Dokumentation werden nie überschrieben, jedes Speichern ergibt die nächste Version.
"""
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

import config
import criteria
import datasets
import llm
import model
import prompts
import risks
import sbom
import schema
import sources
import standards
import vcio
import vulns

SEED = Path(__file__).parent / "seed" / "systems.json"
SEED_SBOMS = Path(__file__).parent / "seed" / "sboms"   # erzeugt mit tools/seed_sboms.py
MAX_CHAPTER = 100_000
STANDARDS_SAVED = "Vorgaben geändert"
TESTS_TAKEN = "Testergebnisse übernommen"
_lock = Lock()  # Lesen, Ändern und Schreiben gehören zusammen (die App läuft mit genau einem Prozess)


class Invalid(ValueError):
    """Text ist für die Oberfläche, ebenso bei den beiden anderen."""


class NotFound(LookupError):
    pass


class Conflict(Exception):
    pass


def _connect() -> sqlite3.Connection:
    db = sqlite3.connect(Path(config.DATA_DIR) / "kims.db")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init() -> None:
    Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
    with closing(_connect()) as db:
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
        """ + datasets.TABLE + sbom.TABLES + prompts.TABLE + risks.TABLES + model.TABLE + vulns.TABLES + sources.TABLES + standards.TABLES)
        with db:
            sbom.upgrade(db, _delivered())
            model.start(db)
        _load_model(db)
    _add_new_fields()
    _seed()


def _load_model(db) -> None:
    schema.load(model.all_fields(db))
    sources.load(model.all_fields(db, "source"))


def _delivered() -> dict[tuple[str, str], dict]:
    return {(e["name"], e["note"]): e for path in SEED_SBOMS.glob("*.json") for e in json.loads(path.read_text(encoding="utf-8"))}


def _add_new_fields() -> None:
    """Felder, die es beim Speichern noch nicht gab, in vorhandenen Einträgen ergänzen. Die mitgelieferten bekommen ihren Wert, andere bleiben offen."""
    known = {e["values"]["name"]: e["values"] for e in json.loads(SEED.read_text(encoding="utf-8"))}
    with _lock, closing(_connect()) as db, db:
        _fill(db, schema.LIMITS, known)


def _fill(db, keys, known: dict) -> None:
    for row in db.execute("SELECT id, data FROM systems").fetchall():
        values = json.loads(row["data"])
        new = {k: known.get(values["name"], {}).get(k, "") for k in keys if k not in values}
        if new:
            db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**values, **new}, ensure_ascii=False), row["id"]))


def _seed() -> None:
    """Mitgelieferte Anwendungen anlegen, jede genau einmal. Geänderte oder gelöschte Einträge bleiben, wie sie sind."""
    for entry in json.loads(SEED.read_text(encoding="utf-8")):
        with _lock, closing(_connect()) as db, db:
            if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (entry["key"],)).rowcount:
                system_id = _insert(db, schema.clean(entry["values"]), "Vorbelegung", "ki", "Claude")
                for chapter, text in entry.get("chapters", {}).items():
                    _add_chapter(db, system_id, chapter, text, "Vorbelegung")
                for entry_sbom in json.loads((SEED_SBOMS / f"{entry['key']}.json").read_text(encoding="utf-8")):
                    sbom.replace(db, system_id, uuid.uuid4().hex, entry_sbom["name"], entry_sbom, entry_sbom["note"], "Vorbelegung", _now())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(db, system_id: str, user: str, action: str, detail: str = "") -> None:
    db.execute("INSERT INTO audit (system_id, at, user, action, detail) VALUES (?, ?, ?, ?, ?)",
               (system_id, _now(), user, action, detail))


def _row(db, system_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM systems WHERE id = ?", (system_id,)).fetchone()
    if not row:
        raise NotFound("Diese KI-Anwendung gibt es nicht.")
    return row


def _view(row: sqlite3.Row, filled: list[str], tests: int, packages: int, ratings: dict, checks: dict, catalog: list[dict]) -> dict:
    values, origins = json.loads(row["data"]), json.loads(row["origins"])
    if any(values[i] or values[f"{i}_reason"] for i in criteria.IDS) and "A1" not in filled:
        filled = ["A1", *filled]    # füllt sich aus der Prüfung im Factsheet
    return {"id": row["id"], "number": f"KI-{row['number']:03d}", "revision": row["revision"], "values": values,
            "open": schema.open_fields(values), "chapters": filled, "test_datasets": tests, "packages": packages, "vcio": vcio.summary(ratings),
            "risks": risks.summary(checks, catalog), "criteria": {"conclusion": criteria.conclusion(values), "report": criteria.report(values, origins),
            "origins": {k: {**{x: o[x] for x in ("origin", "model", "user", "at")}, "stale": o["basis"] != criteria.basis(values)} for k, o in origins.items()}},
            "reviewed_by": row["reviewed_by"],
            "reviewed_at": row["reviewed_at"], "updated_by": row["updated_by"], "updated_at": row["updated_at"]}


def _latest_chapters(db) -> dict[str, dict[str, sqlite3.Row]]:
    rows = db.execute("SELECT system_id, chapter, MAX(version) AS version, text, user, at FROM chapters GROUP BY system_id, chapter")
    result: dict[str, dict[str, sqlite3.Row]] = {}
    for r in rows:
        result.setdefault(r["system_id"], {})[r["chapter"]] = r
    return result


def list_all() -> list[dict]:
    with closing(_connect()) as db:
        chapters = _latest_chapters(db)
        tests, packages = datasets.test_counts(db), sbom.package_counts(db)
        ratings, checks, catalog = _entries(db, "assessments"), _entries(db, "risk_checks"), risks.catalog(db)
        changed = dict(db.execute("SELECT system_id, MAX(at) FROM audit GROUP BY system_id").fetchall())
        return [{**_view(row, [c for c, r in chapters.get(row["id"], {}).items() if r["text"]], tests.get(row["id"], 0), packages.get(row["id"], 0),
                      ratings.get(row["id"], {}), checks.get(row["id"], {}), catalog), "changed_at": changed[row["id"]]}
                for row in db.execute("SELECT * FROM systems ORDER BY number")]


def get(system_id: str) -> dict:
    """Eine Anwendung mit Texten der Dokumentation und Protokoll."""
    with closing(_connect()) as db:
        row = _row(db, system_id)
        latest = _latest_chapters(db).get(system_id, {})
        history = [dict(h) for h in db.execute("SELECT at, user, action, detail FROM audit WHERE system_id = ? ORDER BY id DESC", (system_id,))]
        linked = datasets.of_system(db, system_id)
        assessment, risk_check = _stand(db, "assessments", system_id), _stand(db, "risk_checks", system_id)
        return {**_view(row, [c for c, r in latest.items() if r["text"]], sum(d["role"] == "test" for d in linked),
                        sbom.package_counts(db).get(system_id, 0), assessment["entries"], risk_check["entries"], risks.catalog(db)),
                "assessment": assessment, "risk_check": risk_check,
                "datasets": linked, "sboms": sbom.of_system(db, system_id), "history": history, "changed_at": history[0]["at"],
                "documentation": {c: {k: r[k] for k in ("version", "text", "user", "at")} for c, r in latest.items()}}


def _origins(before: dict, values: dict, old: dict, user: str, origin: str = "mensch", model: str = "") -> dict:
    """Herkunft je Merkmal. Wer Ergebnis oder Begründung ändert, übernimmt das Merkmal. Leere Merkmale haben keine Herkunft."""
    result = {}
    for i in criteria.IDS:
        keys = (i, f"{i}_reason")
        if not any(values[k] for k in keys):
            continue
        if i in old and all(before.get(k, "") == values[k] for k in keys):
            result[i] = old[i]
        else:
            result[i] = {"origin": origin, "model": model, "user": user, "at": _now(), "basis": criteria.basis(values)}
    return result


def _insert(db, values: dict, user: str, origin: str = "mensch", model: str = "") -> str:
    system_id = uuid.uuid4().hex
    db.execute("INSERT INTO systems (id, revision, data, origins, updated_by, updated_at) VALUES (?, 1, ?, ?, ?, ?)",
               (system_id, json.dumps(values, ensure_ascii=False), json.dumps(_origins({}, values, {}, user, origin, model)), user, _now()))
    _log(db, system_id, user, "Angelegt", values["name"])
    return system_id


def _clean(values: dict, before: dict | None = None) -> dict:
    """before: bisheriger Datensatz. Werte stillgelegter Felder daraus bleiben unverändert erhalten."""
    parked = {k: v for k, v in (before or {}).items() if k not in schema.LIMITS}
    try:
        return {**parked, **schema.clean({k: v for k, v in values.items() if k not in parked})}
    except ValueError as exc:
        raise Invalid(str(exc)) from None


def _by_hand(sent: dict, before: dict) -> dict:
    kinds = {f["key"] for f in schema.FIELDS if f["type"] == "tests"}
    return {k: schema.by_hand(v, before.get(k, "")) if k in kinds and v else v for k, v in sent.items()}


def create(values: dict, user: str) -> dict:
    values = _clean(_by_hand(values, {}))
    with _lock, closing(_connect()) as db, db:
        system_id = _insert(db, values, user)
    return get(system_id)


def _current(db, system_id: str, revision: int) -> sqlite3.Row:
    row = _row(db, system_id)
    if row["revision"] != revision:
        raise Conflict("Jemand hat das Factsheet inzwischen geändert. Bitte die Seite neu laden.")
    return row


def update(system_id: str, revision: int, sent: dict, user: str) -> dict:
    """Nur die mitgeschickten Felder ändern. Prüfen und Zusammenführen gehören in dieselbe Transaktion."""
    with _lock, closing(_connect()) as db, db:
        row = _current(db, system_id, revision)
        before = json.loads(row["data"])
        merged = {**before, **_by_hand(sent, before)}
        # Wer die Risikostufe nicht bearbeiten darf, schickt sie nicht mit. Entfällt sie durch die Änderung, wird sie geleert
        if "risk" not in sent and not schema.has_risk({**merged, "eu_ai": criteria.result(merged)}):
            merged["risk"] = ""
        values = _clean(merged, before)
        changed = [f["label"] for f in schema.ALL_FIELDS if before[f["key"]] != values[f["key"]]]
        if changed:
            _store(db, system_id, values, _origins(before, values, json.loads(row["origins"]), user), user, "Factsheet geändert", ", ".join(changed))
    return get(system_id)


def take_tests(system: str, results: list[dict], user: str) -> dict:
    """Testergebnisse aus der Evaluation übernehmen. system: Nr., Kennung oder Name. Je Test zählt das neueste Datum.
    Geprüfte Factsheets bleiben geprüft, solange sich nur Datum und Text ändern. Ein neuer Stand macht sie wieder zum Entwurf."""
    system_id = next((s["id"] for s in list_all() if system.casefold() in (s["id"], s["number"].casefold(), s["values"]["name"].casefold())), None)
    if not system_id:
        raise NotFound("Diese KI-Anwendung gibt es nicht.")
    field = next((f for f in schema.FIELDS if f["key"] == "tests"), None)
    if not field:
        raise Conflict("Das Feld „Tests“ ist stillgelegt.")
    kinds, states = {o["label"].casefold(): o["id"] for o in field["options"] if not o["retired"]}, {label.casefold(): k for k, label in schema.TEST_STATES.items()}
    with _lock, closing(_connect()) as db, db:
        row = _row(db, system_id)
        before = json.loads(row["data"])
        old = schema.tests(before["tests"])
        now, taken, older = dict(old), [], []
        for r in results:
            key, state = kinds.get(r["test"].strip().casefold()), states.get(r["state"].strip().casefold())
            if not key:
                raise Invalid(f"Unbekannter Test „{r['test'][:60]}“. Möglich sind: {', '.join(o['label'] for o in field['options'] if not o['retired'])}.")
            if not state:
                raise Invalid(f"Unbekannter Stand „{r['state'][:60]}“. Möglich sind: {', '.join(schema.TEST_STATES.values())}.")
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
                _log(db, system_id, user, TESTS_TAKEN, detail)
    return {"system": system_id, "taken": taken, "older": older}


def _store(db, system_id: str, values: dict, origins: dict, user: str, action: str, detail: str) -> None:
    """Neuer Stand des Factsheets, damit ist es wieder Entwurf."""
    db.execute("""UPDATE systems SET revision = revision + 1, data = ?, origins = ?, updated_by = ?, updated_at = ?,
                  reviewed_by = NULL, reviewed_at = NULL WHERE id = ?""",
               (json.dumps(values, ensure_ascii=False), json.dumps(origins), user, _now(), system_id))
    _log(db, system_id, user, action, detail)


def _titles(ids: list[str]) -> str:
    return ", ".join(c["title"] for c in criteria.CRITERIA if c["id"] in ids)


async def generate_criteria(system_id: str, revision: int, ids: list[str] | None, user: str) -> dict:
    """Merkmale nach Art. 3 Nr. 1 aus den Feldern 6 bis 8 entwerfen lassen. Ohne ids alle, die nicht unter Human Control stehen."""
    with closing(_connect()) as db:
        row = _current(db, system_id, revision)
        prompt = prompts.current(db)
    before, origins = json.loads(row["data"]), json.loads(row["origins"])
    if ids is None:
        ids = [i for i in criteria.IDS if origins.get(i, {}).get("origin") != "mensch"]
        if not ids:
            raise Invalid("Alle Merkmale stehen unter Human Control. Einzelne lassen sich direkt am Feld neu erzeugen.")
    if not ids or set(ids) - set(criteria.IDS):
        raise Invalid("Unbekanntes Merkmal.")
    if not any(before[k] for k in criteria.INPUTS):
        raise Invalid("Bitte zuerst die Felder 6 bis 8 ausfüllen, daraus entstehen die Texte.")
    fields = {f["key"]: f for f in schema.FIELDS}
    material = "\n\n".join(f"{fields[k]['label']}:\n{before[k] or '(keine Angabe)'}" for k in criteria.INPUTS)
    try:
        answer = await llm.complete(f"{prompt['text']}\n\n{criteria.format_rule(ids)}", material)
        generated = criteria.read_answer(answer, ids, schema.LIMITS["art3_1_reason"])
    except ValueError as exc:
        raise llm.LLMError(str(exc)) from None
    values = {**before, **generated}
    detail = f"{_titles(ids)} (Modell {config.LLM_MODEL}, Prompt Version {prompt['version']})"
    values["eu_ai"] = criteria.result(values)
    if values["risk"] and not schema.has_risk(values):
        detail += f". Risikostufe „{values['risk']}“ entfällt, weil es danach kein KI-System ist"
        values["risk"] = ""
    values = _clean(values, before)
    with _lock, closing(_connect()) as db, db:
        _current(db, system_id, revision)       # inzwischen geändert? Dann nichts überschreiben
        kept = {k: o for k, o in origins.items() if k not in ids}
        _store(db, system_id, values, _origins(before, values, kept, user, "ki", config.LLM_MODEL), user, "Von KI erzeugt", detail)
    return get(system_id)


def confirm_criterion(system_id: str, revision: int, criterion: str, user: str) -> dict:
    """Einen Entwurf der KI unverändert übernehmen. Danach steht das Merkmal unter Human Control."""
    with _lock, closing(_connect()) as db, db:
        row = _current(db, system_id, revision)
        values, origins = json.loads(row["data"]), json.loads(row["origins"])
        if criterion not in origins:
            raise Invalid("Zu diesem Merkmal gibt es noch nichts zu bestätigen.")
        origins[criterion] = {"origin": "mensch", "model": "", "user": user, "at": _now(), "basis": criteria.basis(values)}
        _store(db, system_id, values, origins, user, "Von Hand bestätigt", _titles([criterion]))
    return get(system_id)


# ---------- Prompt ----------
def prompt_view() -> dict:
    with closing(_connect()) as db:
        return prompts.view(db)


def save_prompt(version: int, text: str, user: str) -> dict:
    with _lock, closing(_connect()) as db, db:
        if prompts.current(db)["version"] != version:
            raise Conflict("Jemand hat den Prompt inzwischen geändert. Bitte die Seite neu laden.")
        try:
            prompts.save(db, version + 1, text, user, _now())
        except ValueError as exc:
            raise Invalid(str(exc)) from None
        return prompts.view(db)


def review(system_id: str, revision: int, user: str) -> dict:
    with _lock, closing(_connect()) as db, db:
        _current(db, system_id, revision)
        db.execute("UPDATE systems SET revision = revision + 1, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
                   (user, _now(), system_id))
        _log(db, system_id, user, "Factsheet geprüft")
    return get(system_id)


def delete(system_id: str, user: str) -> None:
    """Löscht Factsheet und Dokumentation. Das Protokoll bleibt in der Datenbank."""
    with _lock, closing(_connect()) as db, db:
        _log(db, system_id, user, "Gelöscht", json.loads(_row(db, system_id)["data"])["name"])
        db.execute("DELETE FROM systems WHERE id = ?", (system_id,))
        db.execute("DELETE FROM chapters WHERE system_id = ?", (system_id,))
        db.execute("DELETE FROM requirement_checks WHERE system_id = ?", (system_id,))


def _add_chapter(db, system_id: str, chapter: str, text: str, user: str, based_on: int | None = None) -> None:
    last = db.execute("SELECT version, text FROM chapters WHERE system_id = ? AND chapter = ? ORDER BY version DESC LIMIT 1",
                      (system_id, chapter)).fetchone()
    version, before = (last["version"], last["text"]) if last else (0, "")
    if based_on is not None and based_on != version:
        raise Conflict("Jemand hat dieses Kapitel inzwischen geändert. Bitte den eigenen Text sichern und neu laden.")
    if text != before:
        db.execute("INSERT INTO chapters VALUES (?, ?, ?, ?, ?, ?)", (system_id, chapter, version + 1, text, user, _now()))
        _log(db, system_id, user, "Dokumentation geändert", f"{chapter}, Version {version + 1}")


def _check_chapter(chapter: str) -> None:
    if chapter not in schema.CHAPTER_IDS:
        raise NotFound("Dieses Kapitel gibt es nicht.")


def save_chapter(system_id: str, chapter: str, based_on: int, text: str, user: str) -> dict:
    _check_chapter(chapter)
    text = text.strip()
    if len(text) > MAX_CHAPTER:
        raise Invalid(f"Das Kapitel ist zu lang (höchstens {MAX_CHAPTER} Zeichen).")
    with _lock, closing(_connect()) as db, db:
        _row(db, system_id)
        _add_chapter(db, system_id, chapter, text, user, based_on)
    return get(system_id)


def chapter_versions(system_id: str, chapter: str) -> list[dict]:
    _check_chapter(chapter)
    with closing(_connect()) as db:
        _row(db, system_id)
        rows = db.execute("SELECT version, text, user, at FROM chapters WHERE system_id = ? AND chapter = ? ORDER BY version DESC",
                          (system_id, chapter))
        return [dict(r) for r in rows]


# ---------- Datensätze ----------
def _clean_dataset(values: dict) -> dict:
    try:
        return datasets.clean(values)
    except ValueError as exc:
        raise Invalid(str(exc)) from None


def _dataset(db, system_id: str, dataset_id: str) -> dict:
    dataset = datasets.find(db, system_id, dataset_id)
    if not dataset:
        raise NotFound("Diesen Datensatz gibt es nicht.")
    return dataset


def _dataset_label(dataset: dict) -> str:
    return f"{datasets.ROLES[dataset['role']]} {dataset['number']}, {dataset['values']['dataset_name']}"


def add_dataset(system_id: str, role: str, test_id: str | None, values: dict, user: str) -> dict:
    values = _clean_dataset(values)
    if role not in datasets.ROLES:
        raise Invalid("Unbekannte Art von Datensatz.")
    if (role == "test") != (test_id is None):
        raise Invalid("Validierungs- und Trainingsdatensätze gehören immer zu einem Testdatensatz.")
    with _lock, closing(_connect()) as db, db:
        _row(db, system_id)
        if test_id is not None and _dataset(db, system_id, test_id)["role"] != "test":
            raise Invalid("Verknüpfen geht nur mit einem Testdatensatz.")
        if test_id is not None and any(d["test_id"] == test_id and d["role"] == role for d in datasets.of_system(db, system_id)):
            raise Conflict(f"Zu diesem Testdatensatz gibt es schon einen {datasets.ROLES[role]}.")
        _log(db, system_id, user, "Datensatz angelegt", _dataset_label(datasets.insert(db, system_id, role, test_id, values)))
    return get(system_id)


def update_dataset(system_id: str, dataset_id: str, revision: int, sent: dict, user: str) -> dict:
    with _lock, closing(_connect()) as db, db:
        before = _dataset(db, system_id, dataset_id)
        values = _clean_dataset({**before["values"], **sent})
        if before["revision"] != revision:
            raise Conflict("Jemand hat den Datensatz inzwischen geändert. Bitte die Seite neu laden.")
        if before["values"] != values:
            db.execute("UPDATE datasets SET revision = revision + 1, data = ? WHERE id = ?",
                       (json.dumps(values, ensure_ascii=False), dataset_id))
            _log(db, system_id, user, "Datensatz geändert", _dataset_label({**before, "values": values}))
    return get(system_id)


def delete_dataset(system_id: str, dataset_id: str, user: str) -> dict:
    """Mit einem Testdatensatz verschwinden auch die Angaben zu seinem Validierungs- und Trainingsdatensatz."""
    with _lock, closing(_connect()) as db, db:
        _dataset(db, system_id, dataset_id)
        for d in datasets.of_system(db, system_id):
            if dataset_id in (d["id"], d["test_id"]):
                _log(db, system_id, user, "Datensatz gelöscht", _dataset_label(d))
        db.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
    return get(system_id)


# ---------- Datenkatalog ----------
def all_sources() -> list[dict]:
    with closing(_connect()) as db:
        return sources.all_sources(db)


def _source(db, source_id: str, revision: int | None = None) -> dict:
    found = next((s for s in sources.all_sources(db) if s["id"] == source_id), None)
    if not found:
        raise NotFound("Diesen Eintrag im Datenkatalog gibt es nicht.")
    if revision is not None and found["revision"] != revision:
        raise Conflict("Jemand hat diesen Eintrag inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save_source(source_id: str, revision: int, sent: dict, systems: list[str] | None, user: str) -> str:
    """Eintrag anlegen (ohne Kennung) oder ändern. Nicht mitgeschickte Felder bleiben, systems = None lässt die Zuordnung, wie sie ist."""
    with _lock, closing(_connect()) as db, db:
        names = {r["id"]: json.loads(r["data"])["name"] for r in db.execute("SELECT id, data FROM systems")}
        if set(systems or []) - names.keys():
            raise NotFound("Diese KI-Anwendung gibt es nicht.")
        known = _source(db, source_id, revision) if source_id else None
        before = json.loads(db.execute("SELECT data FROM sources WHERE id = ?", (source_id,)).fetchone()["data"]) if known else {}
        try:
            values = sources.clean({**before, **sent}, before)
        except ValueError as exc:
            raise Invalid(str(exc)) from None
        if not known:
            source_id = sources.insert(db, values, user, _now())
            sources.link(db, source_id, systems or [])
            sources.log(db, source_id, user, _now(), "Angelegt")
            return source_id
        changed = [f["label"] for f in sources.FIELDS if before.get(f["key"], "") != values[f["key"]]]
        linked = systems is not None and set(systems) != set(known["systems"])
        if changed or linked:
            db.execute("UPDATE sources SET data = ?, revision = revision + 1, user = ?, at = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), user, _now(), source_id))
        if changed:
            sources.log(db, source_id, user, _now(), "Geändert", ", ".join(changed))
        if linked:
            sources.link(db, source_id, systems)
            sources.log(db, source_id, user, _now(), "Zuordnung zu KI-Anwendungen geändert")
        return source_id


def delete_source(source_id: str, user: str) -> None:
    with _lock, closing(_connect()) as db, db:
        known = _source(db, source_id)
        db.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        sources.log(db, source_id, user, _now(), "Gelöscht", f"{known['number']} {known['values']['name']}")


# ---------- Vorgaben ----------
def standards_view() -> dict:
    with closing(_connect()) as db:
        return {"requirements": standards.requirements(db), "checks": standards.checks(db), "feed": standards.feed(db)}


def guidance(requirement_id: str) -> str:
    with closing(_connect()) as db:
        row = db.execute("SELECT guidance FROM requirements WHERE id = ?", (requirement_id,)).fetchone()
    if not row:
        raise NotFound("Diese Vorgabe gibt es nicht.")
    return row["guidance"]


def save_checks(system_id: str, items: list[dict], user: str) -> dict[str, dict]:
    """Stand mehrerer Vorgaben für eine Anwendung oder die Organisation (standards.ORG). Alles oder nichts."""
    with _lock, closing(_connect()) as db, db:
        if system_id != standards.ORG:
            _row(db, system_id)
        known, before, changed = {r["id"]: r["label"] for r in standards.requirements(db)}, standards.checks(db).get(system_id, {}), []
        for item in items:
            i = item["id"]
            if i not in known:
                raise NotFound("Diese Vorgabe gibt es nicht.")
            old = before.get(i, {"revision": 0, "state": "", "note": ""})
            if old["revision"] != item["revision"]:
                raise Conflict(f"Jemand hat {known[i]} inzwischen geändert. Bitte die Seite neu laden.")
            try:
                state, note = standards.clean(item)
            except ValueError as exc:
                raise Invalid(f"{known[i]}: {exc}") from None
            if (state, note) != (old["state"], old["note"]):
                db.execute("INSERT OR REPLACE INTO requirement_checks VALUES (?, ?, ?, ?, ?, ?, ?)", (system_id, i, old["revision"] + 1, state, note, user, _now()))
                changed.append(f"{known[i]} {standards.STATES.get(state, standards.OPEN)}")
        if changed and system_id != standards.ORG:
            _log(db, system_id, user, STANDARDS_SAVED, ", ".join(changed[:20]) + (f" und {len(changed) - 20} weitere" if len(changed) > 20 else ""))
        return {i["id"]: c for c_all in [standards.checks(db).get(system_id, {})] for i in items if (c := c_all.get(i["id"]))}


# ---------- SBOMs ----------
def add_sbom(system_id: str, name: str, content: bytes, user: str) -> dict:
    name = name.strip()
    if not name or len(name) > 200:
        raise Invalid("Der Dateiname fehlt oder ist zu lang.")
    try:
        parsed = sbom.parse(content)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    with _lock, closing(_connect()) as db, db:
        _row(db, system_id)
        sbom.replace(db, system_id, uuid.uuid4().hex, name, parsed, "", user, _now())
        _log(db, system_id, user, "SBOM hochgeladen", f"{name}, {len(parsed['components'])} Einträge")
    return get(system_id)


def delete_sbom(system_id: str, sbom_id: str, user: str) -> dict:
    with _lock, closing(_connect()) as db, db:
        row = db.execute("SELECT name FROM sboms WHERE id = ? AND system_id = ?", (sbom_id, system_id)).fetchone()
        if not row:
            raise NotFound("Diese SBOM gibt es nicht.")
        db.execute("DELETE FROM sboms WHERE id = ?", (sbom_id,))
        _log(db, system_id, user, "SBOM gelöscht", row["name"])
    return get(system_id)


def packages() -> list[dict]:
    with closing(_connect()) as db:
        return sbom.packages(db)


# ---------- Sicherheitslücken ----------
def vulnerabilities() -> dict:
    with closing(_connect()) as db:
        needed, known = vulns.wanted(db), vulns.feeds(db)
        feeds = [{"id": f, "label": label, **{k: known.get(f, {}).get(k, "") for k in ("data_at", "checked_at", "error")}} for f, label in vulns.LABELS.items() if f in needed]
        return {"result": {**vulns.result(db), "notices": vulns.notices(db)}, "feeds": feeds, "manual": [dict(r) for r in db.execute("SELECT * FROM vuln_manual ORDER BY at DESC")]}


def add_vulnerability(entry: dict, user: str) -> None:
    with _lock, closing(_connect()) as db, db:
        try:
            vulns.add_manual(db, uuid.uuid4().hex, entry, user, _now())
        except ValueError as exc:
            raise Invalid(str(exc)) from None
        _log_catalog(db, user, f"Lücke {entry['cve']} von Hand erfasst: {entry['name']}")


def delete_vulnerability(entry_id: str, user: str) -> None:
    with _lock, closing(_connect()) as db, db:
        row = db.execute("SELECT cve, name FROM vuln_manual WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            raise NotFound("Diesen Eintrag gibt es nicht.")
        db.execute("DELETE FROM vuln_manual WHERE id = ?", (entry_id,))
        _log_catalog(db, user, f"Lücke {row['cve']} entfernt: {row['name']}")


# ---------- Bewertung nach VDE SPEC 90012 und Risiken ----------
def _entries(db, table: str) -> dict[str, dict]:
    return {r["system_id"]: json.loads(r["data"]) for r in db.execute(f"SELECT system_id, data FROM {table}")}


def _stand(db, table: str, system_id: str) -> dict:
    row = db.execute(f"SELECT * FROM {table} WHERE system_id = ?", (system_id,)).fetchone()
    return {"revision": row["revision"], "entries": json.loads(row["data"]), "user": row["user"], "at": row["at"]} if row \
        else {"revision": 0, "entries": {}, "user": "", "at": ""}


def _save_entries(table: str, clean, describe, action: str, system_id: str, revision: int, entries: dict, user: str) -> dict:
    with _lock, closing(_connect()) as db, db:
        _row(db, system_id)
        stand = _stand(db, table, system_id)
        if stand["revision"] != revision:
            raise Conflict("Jemand hat diese Angaben inzwischen geändert. Bitte die Seite neu laden.")
        old = stand["entries"]
        try:
            entries = clean(db, old, entries)
        except ValueError as exc:
            raise Invalid(str(exc)) from None
        changed = [k for k in dict.fromkeys([*entries, *old]) if old.get(k) != entries.get(k)]
        if changed:
            db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?, ?, ?)",
                       (system_id, revision + 1, json.dumps(entries, ensure_ascii=False), user, _now()))
            _log(db, system_id, user, action,
                 ", ".join(f"{k} {describe(old.get(k, {}))} zu {describe(entries.get(k, {}))}" for k in changed))
    return get(system_id)


def assess(system_id: str, revision: int, ratings: dict, user: str) -> dict:
    return _save_entries("assessments", lambda _db, _old, new: vcio.clean(new), lambda r: r.get("level") or "offen", "Bewertung geändert", system_id, revision, ratings, user)


def check_risks(system_id: str, revision: int, checks: dict, user: str) -> dict:
    def clean(db, old, new):        # Stillgelegte Risiken bleiben änderbar, wo sie schon eingetragen sind
        return risks.clean(new, {r["id"] for c in risks.catalog(db) for r in c["risks"] if not r["retired"] or r["id"] in old})
    return _save_entries("risk_checks", clean, risks.describe, "Risiken geändert", system_id, revision, checks, user)


# ---------- Risikokatalog ----------
def risk_setup() -> dict:
    """Katalog und Schwellen der Risikomatrix"""
    with closing(_connect()) as db:
        return {"catalog": risks.catalog(db), "starts": risks.starts(db)}


def catalog_log(prefix: str = "") -> list[dict]:
    """Protokoll des Risikokatalogs, mit prefix „Feld “ das des Datenmodells"""
    with closing(_connect()) as db:
        test = "detail LIKE 'Feld „%'" if prefix else "detail NOT LIKE 'Feld „%' AND detail NOT LIKE 'Lücke %'"
        return [dict(r) for r in db.execute(f"SELECT at, user, detail FROM catalog_log WHERE {test} ORDER BY id DESC LIMIT 200")]


def _log_catalog(db, user: str, detail: str) -> None:
    db.execute("INSERT INTO catalog_log (at, user, detail) VALUES (?, ?, ?)", (_now(), user, detail))


def _additional(db, risk_id: str, revision: int | None = None) -> dict:
    found = next((r for r in risks.additional(db) if r["id"] == risk_id), None)
    if not found:
        raise NotFound("Dieses Risiko gibt es nicht oder es lässt sich nicht ändern.")
    if revision is not None and found["revision"] != revision:
        raise Conflict("Jemand hat dieses Risiko inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save_risk(risk_id: str, revision: int, values: dict, retired: bool, user: str) -> None:
    """Additional Risk anlegen (ohne Kennung) oder ändern"""
    try:
        values = risks.clean_risk(values)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    with _lock, closing(_connect()) as db, db:
        row = tuple(values[k] for k in risks.TEXTS)
        if not risk_id:
            number = db.execute("INSERT INTO additional_risks (revision, title, category, text, source, retired) VALUES (1, ?, ?, ?, ?, 0)", row).lastrowid
            _log_catalog(db, user, f"AR-{number:02d} „{values['title']}“ angelegt")
            return
        before = _additional(db, risk_id, revision)
        changes = [label for k, (label, _) in risks.TEXTS.items() if before[k] != values[k]]
        if before["retired"] != retired:
            changes.append("stillgelegt" if retired else "wieder aktiv")
        if changes:
            db.execute("UPDATE additional_risks SET title = ?, category = ?, text = ?, source = ?, retired = ?, revision = revision + 1 WHERE number = ?",
                       (*row, retired, risks.number(risk_id)))
            _log_catalog(db, user, f"{risk_id} „{before['title']}“ geändert: {', '.join(changes)}")


def delete_risk(risk_id: str, user: str) -> None:
    with _lock, closing(_connect()) as db, db:
        before = _additional(db, risk_id)
        if any(risk_id in checks for checks in _entries(db, "risk_checks").values()):
            raise Conflict("Das Risiko ist bei KI-Anwendungen eingetragen. Bitte stilllegen statt löschen.")
        db.execute("DELETE FROM additional_risks WHERE number = ?", (risks.number(risk_id),))
        _log_catalog(db, user, f"{risk_id} „{before['title']}“ gelöscht")


def save_risk_levels(revision: int, starts: list[int], user: str) -> None:
    try:
        starts = risks.clean_starts(starts)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    with _lock, closing(_connect()) as db, db:
        before = risks.starts(db)
        if before["revision"] != revision:
            raise Conflict("Jemand hat die Schwellen inzwischen geändert. Bitte die Seite neu laden.")
        if before["from"] != starts:
            db.execute("INSERT OR REPLACE INTO risk_levels VALUES (1, ?, ?)", (revision + 1, json.dumps(starts)))
            _log_catalog(db, user, f"Schwellen der Risikomatrix: {before['from']} zu {starts}")


# ---------- Datenmodell ----------
def own_fields() -> list[dict]:
    with closing(_connect()) as db:
        return model.every_field(db)


TABLE_OF = {"system": "systems", "source": "sources"}     # wo die Werte der Felder eines Objekts liegen


def _used(db, field: dict) -> dict[str, list[str]]:
    """Gespeicherte Werte eines Feldes und die Einträge dazu, bei Tests und Mehrfachauswahl jeder Wert einzeln.
    Felder, die ihre Werte von diesem übernehmen (model.SHARED), zählen mit."""
    result: dict[str, list[str]] = {}
    for f in [field, *(x for x in model.every_field(db) if x.get("shared") == field["key"])]:
        for row in db.execute(f"SELECT data FROM {TABLE_OF[f['object']]}"):
            values = json.loads(row["data"])
            if value := values.get(f["key"]):
                for part in schema.tests(value) if f["type"] == "tests" else value.split(",") if f["type"] == "multi" else [value]:
                    result.setdefault(part, []).append(values["name"])
    return result


def _own_field(db, key: str, revision: int) -> dict:
    found = next((f for f in model.every_field(db) if f["key"] == key), None)
    if not found:
        raise NotFound("Dieses Feld gibt es nicht oder es steht fest.")
    if found["revision"] != revision:
        raise Conflict("Jemand hat dieses Feld inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save_field(key: str, revision: int, sent: dict, user: str, granted) -> None:
    """Eigenes Feld anlegen (ohne Kennung) oder ändern. granted(db, key) vergibt bei neuen Feldern die Rechte in derselben Transaktion."""
    with _lock:
        with closing(_connect()) as db, db:
            before = _own_field(db, key, revision) if key else None
            own = model.every_field(db)
            object_ = before["object"] if before else sent["object"]
            sent = {**sent, "object": object_, **({"options": before["options"]} if before and before.get("shared") else {})}
            fixed = (*schema.CORE, *schema.CRITERIA_FIELDS) if object_ == "system" else (sources.NAME,)
            others = [f["label"] for f in fixed] + [f["label"] for f in own if f["key"] != key and f["object"] == object_]
            try:
                field = model.clean(sent, set(others))
            except ValueError as exc:
                raise Invalid(str(exc)) from None
            if not before:
                key = model.new_key(field["label"], {f["key"] for f in own} | schema.LIMITS.keys())
                model.insert(db, {"key": key, **field})
                if object_ == "system":
                    _fill(db, [key], {})
                granted(db, key)
                _log_catalog(db, user, f"Feld „{field['label']}“ angelegt ({model.OBJECTS[object_]}, {model.TYPES[field['type']]})")
            else:
                if field["type"] != before["type"]:
                    raise Invalid("Die Art eines Feldes lässt sich nicht ändern. Bitte ein neues anlegen und das alte stilllegen.")
                used, kept, known = _used(db, before), {o["id"] for o in field["options"]}, {o["id"]: o["label"] for o in before["options"]}
                lost = [f"{known[i]} ({', '.join(names)})" for i, names in used.items() if i in known and i not in kept]
                if lost:
                    raise Conflict(f"Noch in Gebrauch: {'; '.join(lost)}. Bitte stilllegen statt entfernen.")
                if {o["id"] for o in sent["options"] if o["id"]} - known.keys():
                    raise Invalid("Unbekannter Wert.")
                data = {k: v for k, v in before.items() if k not in model.META}
                if data != field:
                    db.execute("UPDATE model_fields SET data = ?, revision = revision + 1 WHERE key = ?", (json.dumps(field, ensure_ascii=False), key))
                    names = {"label": "Bezeichnung", "hint": "Erklärung", "group": "Gruppe", "column": "Spalte", "filter": "Filter", "optional": "darf leer bleiben",
                             "retired": "stillgelegt" if field["retired"] else "wieder aktiv", "options": f"Werte: {', '.join(o['label'] for o in field['options'])}"}
                    _log_catalog(db, user, f"Feld „{before['label']}“ geändert: {'; '.join(names[k] for k in field if data[k] != field[k])}")
        with closing(_connect()) as db:
            _load_model(db)


def delete_field(key: str, revision: int, user: str, revoked) -> None:
    with _lock:
        with closing(_connect()) as db, db:
            field = _own_field(db, key, revision)
            if taken := [f["label"] for f in model.every_field(db) if f.get("shared") == key]:
                raise Conflict(f"Der Datenkatalog nutzt die Werte dieses Feldes („{taken[0]}“). Bitte stilllegen statt löschen.")
            if used := _used(db, field):
                raise Conflict(f"Das Feld ist ausgefüllt bei: {', '.join(sorted({n for names in used.values() for n in names}))}. Bitte stilllegen statt löschen.")
            db.execute("DELETE FROM model_fields WHERE key = ?", (key,))
            table = TABLE_OF[field["object"]]
            for row in db.execute(f"SELECT id, data FROM {table}").fetchall():
                values = json.loads(row["data"])
                values.pop(key, None)
                db.execute(f"UPDATE {table} SET data = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), row["id"]))
            revoked(db, f"{'field' if field['object'] == 'system' else field['object']}.{key}")
            _log_catalog(db, user, f"Feld „{field['label']}“ gelöscht")
        with closing(_connect()) as db:
            _load_model(db)
