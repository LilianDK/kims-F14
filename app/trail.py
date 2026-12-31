"""Änderungsprotokoll in einer eigenen Log-Datenbank (kims-log.db): Jede Änderung an einer Zeile in kims.db ergibt dort eine neue Version.

Erfasst wird nicht an den einzelnen Speicherstellen, sondern an einer: store.writing() ruft watch() vor und seal() nach der Änderung. Trigger merken sich,
welche Zeilen berührt wurden, seal() vergleicht sie mit ihrer letzten Version. Beide Dateien schreibt dieselbe Transaktion, es gibt also keine Änderung
ohne Eintrag und keinen Eintrag ohne Änderung. Das gilt auch nach einem Absturz, aber nur ohne WAL: Mit PRAGMA journal_mode = WAL sichert SQLite
Transaktionen über mehrere Dateien nicht mehr gemeinsam ab, deshalb bleibt es beim Rollback-Journal. Neue Tabellen sind von selbst dabei, Ausnahmen stehen mit Grund in EXEMPT.

Jeder Eintrag enthält die Prüfsumme des vorigen. Wer nachträglich etwas ändert oder entfernt, unterbricht diese Kette. Die Prüfsumme des letzten Eintrags steht
auch in kims.db (trail_head) und im Log der Anwendung, damit eine ausgetauschte Log-Datenbank auffällt. sync() findet beim Start, was an KIMS vorbei geändert wurde.
"""
import hashlib
import json
import logging
import re
import secrets
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

import config

FILE = "kims-log.db"
EXEMPT = {
    "seeded": "Merker, was mitgeliefert und schon angelegt ist", "components": "steht als Paketliste beim Eintrag der SBOM", "embeddings": "Zwischenspeicher der Textsuche, jederzeit neu berechenbar",
    "chat_log": "Chat-Protokoll mit eigener Löschfrist", "vuln_records": "öffentliche Listen von OSV.dev, NVD und CISA, ihr Stand steht in vuln_feeds", "requirements": "öffentlicher Katalog des BSI, sein Stand steht in standards_feed",
    "audit": "Kurzfassung für den Verlauf", "access_log": "Kurzfassung für die Verwaltung", "catalog_log": "Kurzfassung für die Verwaltung", "source_log": "Kurzfassung für den Datenkatalog", "trail_head": "gehört zum Protokoll selbst"}
IGNORED = {"vuln_feeds": {"tried_at", "checked_at", "error"}, "standards_feed": {"tried_at", "checked_at", "error"}}        # ändert sich bei jedem Versuch, ohne dass neue Daten kommen
ONCE = {"ai_drafts"}         # Vorschläge der KI löscht KIMS nach einigen Tagen, im Protokoll bleiben sie
SECRET = re.compile(r"api_?key|password|passwort|secret|token$", re.I)
MASKED = "(nicht protokolliert)"
HUMAN, AI, IMPORT, INTERFACE, AUTO, UPDATE, BASELINE, OUTSIDE, RESTORED, TRANSLATION = ("Mensch", "KI, von einem Menschen ausgelöst", "Import einer Datei", "Schnittstelle", "automatischer Abgleich", "Vorbelegung oder Update", "Bestand vor dem Protokoll", "an KIMS vorbei geändert", "Wiederherstellung", "Übersetzung")
SOURCES = [HUMAN, AI, TRANSLATION, IMPORT, RESTORED, INTERFACE, AUTO, UPDATE, BASELINE, OUTSIDE]
START = "0" * 64
MAIN = "CREATE TABLE IF NOT EXISTS trail_head (id INTEGER PRIMARY KEY CHECK (id = 1), seq INTEGER NOT NULL, hash TEXT NOT NULL);"
SETTINGS = "CREATE TABLE IF NOT EXISTS trail_settings (id INTEGER PRIMARY KEY CHECK (id = 1), revision INTEGER NOT NULL, keep INTEGER NOT NULL);"      # wie viele Stände sich wiederherstellen lassen
LOG = """
    CREATE TABLE IF NOT EXISTS log.trail (
        seq INTEGER PRIMARY KEY, batch TEXT NOT NULL, at TEXT NOT NULL, source TEXT NOT NULL, request TEXT NOT NULL, object TEXT NOT NULL, key TEXT NOT NULL, version INTEGER NOT NULL,
        system_id TEXT NOT NULL, op TEXT NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL, UNIQUE (object, key, version));
    CREATE INDEX IF NOT EXISTS log.trail_batch ON trail (batch);
    CREATE INDEX IF NOT EXISTS log.trail_system ON trail (system_id, seq);
    CREATE INDEX IF NOT EXISTS log.trail_time ON trail (at);
    CREATE TABLE IF NOT EXISTS log.trail_files (hash TEXT PRIMARY KEY, content BLOB NOT NULL);
""" + "".join(f"""
    CREATE TRIGGER IF NOT EXISTS log.{table}_{what.lower()} BEFORE {what} ON {table} BEGIN SELECT RAISE(ABORT, 'Das Änderungsprotokoll lässt sich nur ergänzen.'); END;
""" for table in ("trail", "trail_files") for what in ("UPDATE", "DELETE"))
_CHAINED = ("seq", "batch", "at", "source", "request", "object", "key", "version", "system_id", "op", "payload_hash", "prev")


class Actor:
    """Wer gerade handelt. Die Middleware legt einen je Anfrage an, access.py trägt die Person ein."""
    def __init__(self, user: str = "KIMS", source: str = AUTO, request: str = ""):
        self.user, self.role, self.source, self.request = user, "", source, request


_ACTOR: ContextVar[Actor | None] = ContextVar("actor", default=None)


def actor() -> Actor:
    return _ACTOR.get() or Actor()


@contextmanager
def acting(who: Actor):
    token = _ACTOR.set(who)
    try:
        yield who
    finally:
        _ACTOR.reset(token)


def identify(user: str, role: str, request: str, source: str = "") -> None:
    """Person der laufenden Anfrage eintragen"""
    if who := _ACTOR.get():
        who.user, who.role, who.request, who.source = user, role, request, source or who.source


@contextmanager
def by(source: str):
    """Quelle für die Änderungen in diesem Block, die Person bleibt"""
    now = actor()
    new = Actor(now.user, source, now.request)
    new.role = now.role
    with acting(new):
        yield


# ---------- Zeilen lesen ----------
def path() -> Path:
    return Path(config.LOG_DIR or config.DATA_DIR) / FILE


def attach(db) -> None:
    db.execute("ATTACH DATABASE ? AS log", (str(path()),))


def _has(db, schema: str, table: str) -> bool:
    return bool(db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone())


def tables(db) -> dict[str, list[str]]:
    """Alle erfassten Tabellen und ihre Schlüssel"""
    result = {}
    for (name,) in db.execute("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        if name not in EXEMPT:
            columns = db.execute(f'PRAGMA main.table_info("{name}")').fetchall()
            result[name] = ["id"] if any(c["name"] == "id" for c in columns) else [c["name"] for c in sorted(columns, key=lambda c: c["pk"]) if c["pk"]]
            assert result[name], f"Tabelle {name} braucht einen Primärschlüssel, sonst lässt sie sich nicht protokollieren."
    return result


def _key(values) -> str:
    return json.dumps([str(v) for v in values], ensure_ascii=False)


def _file(db, content: bytes) -> str:
    digest = hashlib.sha256(content).hexdigest()
    db.execute("INSERT INTO log.trail_files SELECT ?, ? WHERE NOT EXISTS (SELECT 1 FROM log.trail_files WHERE hash = ?)", (digest, content, digest))
    return f"sha256:{digest}"


def _mask(name: str, value):
    if value and SECRET.search(name):
        return MASKED
    return {k: _mask(k, v) for k, v in value.items()} if isinstance(value, dict) else value


def _state(db, table: str, row) -> dict:
    """Zeile so, wie sie ins Protokoll kommt: Dateien als Prüfsumme, Geheimes gar nicht"""
    state = {k: _file(db, bytes(row[k])) if isinstance(row[k], bytes) else _mask(k, row[k]) for k in row.keys() if k not in IGNORED.get(table, ())}
    if {"key", "value"} <= state.keys() and state["value"] and SECRET.search(str(state["key"])):         # Einstellungen: Name und Wert stehen in zwei Spalten
        state["value"] = MASKED
    if table == "sboms":
        parts = [dict(c) for c in db.execute("SELECT * FROM components WHERE sbom_id = ? ORDER BY kind, name, version", (row["id"],))]
        state["components"] = _file(db, json.dumps(parts, ensure_ascii=False).encode())
    return state


def _last(db, table: str, key: str):
    return db.execute("SELECT version, payload FROM log.trail WHERE object = ? AND key = ? ORDER BY version DESC LIMIT 1", (table, key)).fetchone()


# ---------- Schreiben ----------
def _hash(entry: dict) -> str:
    return hashlib.sha256(json.dumps([entry[k] for k in _CHAINED], ensure_ascii=False).encode()).hexdigest()


def _append(db, batch: str, source: str, changes: list[tuple]) -> None:
    """changes: Tabelle, Schlüssel, Version, Aktion, Stand (None: gelöscht), Anwendung"""
    if not changes:
        return
    who, at = actor(), datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    head = db.execute("SELECT seq, hash FROM log.trail ORDER BY seq DESC LIMIT 1").fetchone()
    seq, prev = (head["seq"], head["hash"]) if head else (0, START)
    for table, key, version, op, state, system_id in changes:
        # Zufallswert, damit sich der Inhalt nicht aus der Prüfsumme erraten lässt
        payload = json.dumps({"user": who.user, "role": who.role, "state": state, "salt": secrets.token_hex(8)}, ensure_ascii=False)
        seq += 1
        entry = {"seq": seq, "batch": batch, "at": at, "source": source, "request": who.request, "object": table, "key": key, "version": version, "system_id": system_id, "op": op,
                 "payload": payload, "payload_hash": hashlib.sha256(payload.encode()).hexdigest(), "prev": prev}
        entry["hash"] = prev = _hash(entry)
        db.execute(f"INSERT INTO log.trail ({', '.join(entry)}) VALUES ({', '.join('?' * len(entry))})", tuple(entry.values()))
    db.execute("INSERT INTO trail_head VALUES (1, ?, ?) ON CONFLICT (id) DO UPDATE SET seq = excluded.seq, hash = excluded.hash", (seq, prev))
    logging.getLogger("uvicorn.error").info("Änderungsprotokoll: Eintrag %s, Prüfsumme %s", seq, prev)


def system_of(table: str, state: dict) -> str:
    """Kennung der KI-Anwendung, zu der die Zeile gehört, sonst leer"""
    return state.get("id", "") if table == "systems" else state.get("system_id") or ""


def _compare(db, table: str, keys: list[str], touched) -> list[tuple]:
    """Berührte Zeilen mit ihrer letzten Version vergleichen"""
    changes = []
    for key in touched:
        row = db.execute(f'SELECT * FROM main."{table}" WHERE {" AND ".join(f"{k} = ?" for k in keys)}', json.loads(key)).fetchone()
        last = _last(db, table, key)
        before = json.loads(last["payload"])["state"] if last else None
        state = _state(db, table, row) if row else None
        if state == before or (state is None and table in ONCE):
            continue
        changes.append((table, key, last["version"] + 1 if last else 1, "gelöscht" if state is None else "geändert" if before else "angelegt", state, system_of(table, state or before)))
    return changes


def _mark(table: str, key: str) -> str:
    """Zeile merken, jede nur einmal. Kein INSERT OR IGNORE: Bei einem Upsert gilt dessen Konfliktregel auch hier und bricht die Änderung ab."""
    return f"INSERT INTO touched SELECT {table}, {key} WHERE NOT EXISTS (SELECT 1 FROM touched WHERE object = {table} AND key = {key});"


def watch(db) -> bool:
    """Vor einer Änderung: Log-Datenbank anhängen und berührte Zeilen merken. Ist sie nicht beschreibbar, scheitert auch die Änderung."""
    if not _has(db, "main", "trail_head"):
        return False         # noch nicht eingerichtet, start() holt alles nach
    attach(db)
    db.execute("PRAGMA recursive_triggers = ON")         # sonst fehlt, was INSERT OR REPLACE verdrängt
    db.execute("CREATE TEMP TABLE touched (object TEXT NOT NULL, key TEXT NOT NULL, PRIMARY KEY (object, key))")
    for table, keys in tables(db).items():
        for what, sides in (("INSERT", ("NEW",)), ("UPDATE", ("OLD", "NEW")), ("DELETE", ("OLD",))):
            marks = "".join(_mark(f"'{table}'", f"json_array({', '.join(f'CAST({s}.{k} AS TEXT)' for k in keys)})") for s in sides)
            db.execute(f'CREATE TEMP TRIGGER "watch_{table}_{what}" AFTER {what} ON main."{table}" BEGIN {marks} END')
    for what, side in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):          # Pakete gehören zu ihrer SBOM
        db.execute(f"CREATE TEMP TRIGGER watch_components_{what} AFTER {what} ON main.components BEGIN {_mark("'sboms'", f'json_array({side}.sbom_id)')} END")
    db.commit()
    return True


def seal(db) -> None:
    """Nach der Änderung, in derselben Transaktion"""
    touched: dict[str, list[str]] = {}
    for r in db.execute("SELECT object, key FROM touched ORDER BY rowid").fetchall():
        touched.setdefault(r["object"], []).append(_key(json.loads(r["key"])))
    known = tables(db)
    _append(db, secrets.token_hex(8), actor().source, [c for table, keys in touched.items() for c in _compare(db, table, known[table], keys)])


# ---------- Start ----------
def sync(db, source: str) -> int:
    """Alle Zeilen mit dem Protokoll vergleichen und nachtragen, was fehlt"""
    changes = []
    for table, keys in tables(db).items():
        rows = [_key(r) for r in db.execute(f'SELECT {", ".join(keys)} FROM main."{table}" ORDER BY rowid')]
        gone = [r["key"] for r in db.execute("SELECT DISTINCT key FROM log.trail WHERE object = ?", (table,))]
        changes += _compare(db, table, keys, dict.fromkeys([*rows, *gone]))
    for (table,) in db.execute("SELECT DISTINCT object FROM log.trail").fetchall():        # ganze Tabelle entfernt
        if table != "protokoll" and not _has(db, "main", table):
            for r in db.execute("SELECT DISTINCT key FROM log.trail WHERE object = ?", (table,)).fetchall():
                last = _last(db, table, r["key"])
                if (before := json.loads(last["payload"])["state"]) is not None and table not in ONCE:
                    changes.append((table, r["key"], last["version"] + 1, "gelöscht", None, system_of(table, before)))
    _append(db, secrets.token_hex(8), source, changes)
    return len(changes)


def _fits(db) -> bool:
    """Gehört diese Log-Datenbank zu kims.db?"""
    head = db.execute("SELECT * FROM trail_head").fetchone()
    last = db.execute("SELECT MAX(seq) FROM log.trail").fetchone()[0]
    return not head and not last or bool(head) and bool(last == head["seq"] and db.execute("SELECT 1 FROM log.trail WHERE seq = ? AND hash = ?", tuple(head)[1:]).fetchone())


def start(reading, source: str = "") -> None:
    """Ohne source: beim Start, bevor KIMS etwas ändert. Mit source: alles nachtragen, was das Einrichten geändert hat."""
    Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
    path().parent.mkdir(parents=True, exist_ok=True)
    with reading() as db:
        if not source:
            _open_up(db)
            return
        attach(db)
        with db:
            sync(db, source)


def _open_up(db) -> None:
    """Einrichten, Bestand übernehmen oder Änderungen an KIMS vorbei festhalten"""
    old = _has(db, "main", "systems")
    db.execute(MAIN)
    db.commit()
    attach(db)
    db.executescript(LOG)
    with db:
        if not _fits(db):
            last = _last(db, "protokoll", _key(["1"]))
            _append(db, secrets.token_hex(8), OUTSIDE, [("protokoll", _key(["1"]), last["version"] + 1 if last else 1, "Lücke", {"hinweis": "Log-Datenbank und kims.db passen nicht zusammen, eine der beiden Dateien wurde ausgetauscht oder zurückgesetzt."}, "")])
        if old:
            first = not db.execute("SELECT 1 FROM log.trail WHERE object != 'protokoll' LIMIT 1").fetchone()
            sync(db, BASELINE if first else OUTSIDE)


# ---------- Prüfen ----------
def verify(db) -> dict:
    """Kette nachrechnen. Meldet die erste Stelle, die nicht stimmt."""
    prev, expected, problem = START, 1, ""
    for row in db.execute("SELECT * FROM log.trail ORDER BY seq"):
        r = dict(row)
        if r["seq"] != expected:
            problem = f"Zwischen Eintrag {expected - 1} und {r['seq']} fehlt etwas."
        elif r["prev"] != prev or _hash(r) != r["hash"] or hashlib.sha256(r["payload"].encode()).hexdigest() != r["payload_hash"]:
            problem = f"Eintrag {r['seq']} wurde nachträglich verändert."
        if problem:
            break
        prev, expected = r["hash"], expected + 1
    if not problem and not _fits(db):
        problem = "Am Ende fehlen Einträge oder die Log-Datenbank gehört nicht zu dieser Datenbank."
    if not problem:
        for r in db.execute("SELECT hash, content FROM log.trail_files"):
            if hashlib.sha256(r["content"]).hexdigest() != r["hash"]:
                problem = f"Eine abgelegte Datei wurde verändert ({r['hash'][:12]})."
                break
    gaps = db.execute("SELECT COUNT(*) FROM log.trail WHERE source = ?", (OUTSIDE,)).fetchone()[0]
    return {"ok": not problem, "problem": problem, "checked": expected - 1, "hash": prev, "outside": gaps}
