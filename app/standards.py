"""Vorgabenkatalog: Grundschutz++ und ISO/IEC 27001, je Anforderung und Anwendung ein Stand mit Nachweis.

Grundschutz++ kommt vom BSI (Repository Stand-der-Technik-Bibliothek, Lizenz CC BY-SA 4.0) und wird beim Betrieb geladen, dieses Repository
enthält den Text nicht. Von ISO/IEC 27001:2022 stehen hier nur die Nummern und eigene kurze Beschreibungen (seed/iso27001.json), der Wortlaut
der Norm ist geschützt. Welche Anforderungen sich entsprechen, sagt die Zuordnung des BSI zu Anhang A.

Ein Teil der Anforderungen betrifft die ganze Organisation (Gebäude, Personal, Leitung), ein Teil die einzelne Anwendung. Beides wird getrennt
geführt: ORG steht für die Organisation.
"""
import json
import re
from pathlib import Path

GSPP, ISO, ORG = "gspp", "iso27001", ""
SOURCE = "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek"
STANDARDS = {GSPP: {"title": "Grundschutz++", "source": SOURCE, "note": "Quelle: Bundesamt für Sicherheit in der Informationstechnik (BSI), Stand-der-Technik-Bibliothek, Lizenz CC BY-SA 4.0. "
                                                                       "Platzhalter im Text sind durch ihre Vorgabewerte ersetzt."},
             ISO: {"title": "ISO/IEC 27001:2022", "source": "https://www.iso.org/standard/27001", "note": "Nur die Nummern der Norm mit eigenen kurzen Beschreibungen. Für den verbindlichen Wortlaut braucht ihr die Norm."}}
STATES = {"erfuellt": "erfüllt", "teilweise": "teilweise erfüllt", "nicht": "nicht erfüllt", "entfaellt": "nicht anwendbar"}
OPEN = "offen"
MAX_NOTE = 2000
GOALS = {"c": ("confidentiality", "Vertraulichkeit"), "i": ("integrity", "Integrität"), "a": ("availability", "Verfügbarkeit")}
HIGH = ("w2", "w3")             # Werte der Felder protection_*: hoch und sehr hoch
# Anforderungen an diese Zielobjekte beantwortet die einzelne Anwendung, alles andere die Organisation
APP_OBJECTS = {"Anwendungen", "Webanwendungen", "Daten", "Informationen"}
ISO_ITEMS = [{"id": f"iso:{x['label']}", "standard": ISO, "text": "", "part": "", "modal": "", "raised": False, "goals": {}, "objects": [], "withdrawn": False, **x}
             for x in json.loads((Path(__file__).parent / "seed" / "iso27001.json").read_text(encoding="utf-8"))]

TABLES = """
    CREATE TABLE IF NOT EXISTS requirements (id TEXT PRIMARY KEY, position INTEGER NOT NULL, data TEXT NOT NULL, guidance TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS standards_feed (
        id INTEGER PRIMARY KEY CHECK (id = 1), version TEXT NOT NULL, checked_at TEXT NOT NULL, tried_at TEXT NOT NULL, error TEXT NOT NULL, links TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS requirement_checks (
        system_id TEXT NOT NULL, requirement_id TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL,
        user TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (system_id, requirement_id));
"""


# ---------- Katalog des BSI lesen (OSCAL) ----------
def _props(item: dict) -> dict[str, str]:
    return {p["name"]: p["value"] for p in item.get("props") or []}


def parse(catalog: dict) -> tuple[str, list[dict]]:
    """Version und Anforderungen in der Reihenfolge des Katalogs"""
    catalog, found, params = catalog["catalog"], [], {}

    def collect(node):
        for p in node.get("params") or []:
            choice = (p.get("select") or {}).get("choice") or []
            params[p["id"]] = ", ".join(p.get("values") or []) or " oder ".join(choice) or p.get("label", "")
        for child in (*(node.get("groups") or []), *(node.get("controls") or [])):
            collect(child)

    def prose(text, depth=0):
        new = re.sub(r"\{\{\s*insert:\s*param,\s*([^\s}]+)\s*\}\}", lambda m: params.get(m[1], "…"), text)
        return prose(new, depth + 1) if new != text and depth < 5 else new.strip()

    def control(c, group, part):
        props, parts = _props(c), {p["name"]: p for p in c.get("parts") or []}
        statement = parts.get("statement", {})
        more = _props(statement)
        objects = [x.strip() for x in more.get("target_object_categories", "").split(",") if x.strip()]
        found.append({"id": props["alt-identifier"], "standard": GSPP, "label": props["label"], "title": c["title"], "text": prose(statement.get("prose", "")), "guidance": prose(parts.get("guidance", {}).get("prose", "")),
                      "group": group, "part": part, "modal": more.get("modal_verb", ""), "raised": props.get("sec_level") == "erhöht", "goals": {k: int(props.get(name) or 0) for k, (name, _) in GOALS.items()},
                      "objects": objects, "area": "app" if APP_OBJECTS & set(objects) else "org", "withdrawn": props.get("status") == "withdrawn"})
        for child in c.get("controls") or []:
            control(child, group, part)

    def walk(node, group, part):
        for c in node.get("controls") or []:
            control(c, group, part)
        for g in node.get("groups") or []:
            walk(g, group or g["title"], g["title"] if group else "")
    collect(catalog)
    walk(catalog, "", "")
    if len(found) < 100 or len({r["id"] for r in found}) != len(found):
        raise ValueError("Der Katalog ist unvollständig.")
    return catalog["metadata"]["last-modified"][:10], found


def parse_links(mapping: dict) -> dict[str, list[str]]:
    """Anhang A der ISO 27001 auf Anforderungen aus Grundschutz++, beide als Kennung"""
    result: dict[str, list[str]] = {}
    for m in (m for part in mapping["mapping-collection"]["mappings"] for m in part["maps"]):
        for source in m["sources"]:
            result.setdefault(f"iso:A.{source['id-ref'].removeprefix('A.')}", []).extend(i for t in m["targets"] if (i := _props(t).get("alt-identifier")))
    return {k: list(dict.fromkeys(v)) for k, v in result.items()}


# ---------- Ablage ----------
def feed(db) -> dict:
    row = db.execute("SELECT * FROM standards_feed").fetchone()
    return {**row, "links": json.loads(row["links"])} if row else {"version": "", "checked_at": "", "tried_at": "", "error": "", "links": {}}


def store(db, version: str, found: list[dict], links: dict, at: str) -> None:
    """Neuer Stand des Katalogs. Was das BSI entfernt, bleibt als zurückgezogen erhalten, wenn es dazu schon einen Eintrag gibt."""
    used = {r["requirement_id"] for r in db.execute("SELECT DISTINCT requirement_id FROM requirement_checks")} | {i for r in db.execute("SELECT data FROM measures") for i in json.loads(r["data"])["requirements"]}
    gone = [r for r in db.execute("SELECT * FROM requirements").fetchall() if r["id"] in used - {f["id"] for f in found}]
    db.execute("DELETE FROM requirements")
    db.executemany("INSERT INTO requirements VALUES (?, ?, ?, ?)", [(f["id"], n, json.dumps({k: v for k, v in f.items() if k not in ("id", "guidance")}, ensure_ascii=False), f["guidance"]) for n, f in enumerate(found)])
    db.executemany("INSERT INTO requirements VALUES (?, ?, ?, ?)", [(r["id"], len(found) + n, json.dumps({**json.loads(r["data"]), "withdrawn": True}, ensure_ascii=False), r["guidance"]) for n, r in enumerate(gone)])
    db.execute("INSERT OR REPLACE INTO standards_feed VALUES (1, ?, ?, ?, '', ?)", (version, at, at, json.dumps(links)))


def failed(db, error: str, at: str) -> None:
    db.execute("INSERT OR IGNORE INTO standards_feed VALUES (1, '', '', '', '', '{}')")
    db.execute("UPDATE standards_feed SET error = ?, tried_at = ?", (error[:300], at))


def requirements(db) -> list[dict]:
    links, back = feed(db)["links"], {}
    for iso, targets in links.items():
        for t in targets:
            back.setdefault(t, []).append(iso)
    found = [{"id": r["id"], **json.loads(r["data"])} for r in db.execute("SELECT id, data FROM requirements ORDER BY position")]
    known = {r["id"] for r in found}
    return [{**r, "links": back.get(r["id"], [])} for r in found] + [{**r, "links": [i for i in links.get(r["id"], []) if i in known]} for r in ISO_ITEMS]


def checks(db) -> dict[str, dict[str, dict]]:
    """Stand je Anwendung (oder ORG) und Anforderung"""
    result: dict[str, dict] = {}
    for r in db.execute("SELECT * FROM requirement_checks"):
        result.setdefault(r["system_id"], {})[r["requirement_id"]] = {k: r[k] for k in ("revision", "state", "note", "user", "at")}
    return result


def clean(item: dict) -> tuple[str, str]:
    state, note = item["state"], item["note"].strip()
    if state not in ("", *STATES):
        raise ValueError("Unbekannter Stand.")
    if len(note) > MAX_NOTE:
        raise ValueError(f"Der Nachweis ist zu lang (höchstens {MAX_NOTE} Zeichen).")
    if state == "entfaellt" and not note:
        raise ValueError("„Nicht anwendbar“ braucht eine Begründung.")
    return state, note


# ---------- Was gilt für wen ----------
def protection(systems: list[dict]) -> set[str]:
    """Schutzziele mit hohem oder sehr hohem Bedarf. Für die Organisation zählen alle Anwendungen zusammen."""
    return {k for k in GOALS for s in systems if s["values"].get(f"protection_{k}") in HIGH}


def applies(r: dict, area: str, high: set[str]) -> bool:
    """Vorschlag, ob eine Anforderung für die Organisation (org) oder eine Anwendung (app) in Frage kommt. Erhöhte nur bei höherem Schutzbedarf."""
    return r["area"] == area and not r["withdrawn"] and (not r["raised"] or any(r["goals"][k] for k in high))


def summary(found: list[dict], entries: dict, area: str, high: set[str]) -> dict[str, dict]:
    result = {}
    for standard in STANDARDS:
        mine = [entries.get(r["id"], {}).get("state", "") for r in found if r["standard"] == standard and applies(r, area, high)]
        result[standard] = {"total": len(mine), "open": mine.count(""), **{s: mine.count(s) for s in STATES}}
    return result
