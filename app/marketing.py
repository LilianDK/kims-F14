"""Marketing Material einer KI-Anwendung: Folie (slide.py) und Bilder, Dateien, Links (materials.py). Hier stehen die Änderungen mit Protokoll."""
import json
from pathlib import Path

import assist
import settings
import inventory
import materials
import prompts
import slide
import store
import trail

ADDED, EDITED, REMOVED, SLIDE = "Marketing Material hinzugefügt", "Marketing Material geändert", "Marketing Material entfernt", "Folie geändert"
ACTIONS = (ADDED, EDITED, REMOVED, SLIDE)
SEED = Path(__file__).parent / "seed" / "marketing"


# ---------- Bilder, Dateien, Links ----------
def add_file(system_id: str, name: str, content: bytes, user: str) -> dict:
    name = name.strip()[:200]
    with store.checked():
        kind, type_ = materials.check_file(name, content)
        title, _ = materials.clean_text(name.rpartition(".")[0][:materials.MAX_TITLE] or name)
        with trail.by(trail.IMPORT), store.writing() as db:
            inventory.find(db, system_id)
            materials.insert(db, system_id, kind, title, user, store.now(), name=name, type_=type_, content=content)
            store.log(db, system_id, user, ADDED, f"{materials.KINDS[kind]} „{title}“")
    return inventory.get(system_id)


def add_link(system_id: str, title: str, url: str, user: str) -> dict:
    with store.checked():
        url, (title, _) = materials.check_url(url), materials.clean_text(title)
        with store.writing() as db:
            inventory.find(db, system_id)
            materials.insert(db, system_id, "link", title, user, store.now(), url=url)
            store.log(db, system_id, user, ADDED, f"Link „{title}“")
    return inventory.get(system_id)


def _material(db, system_id: str, material_id: str) -> dict:
    if not (found := materials.find(db, system_id, material_id)):
        raise store.NotFound("Diesen Eintrag gibt es nicht mehr.")
    return found


def change(system_id: str, material_id: str, title: str, alt: str, first: bool, user: str) -> dict:
    """Titel und Beschreibung ändern, first: an den Anfang der Reihenfolge"""
    with store.checked():
        title, alt = materials.clean_text(title, alt)
    with store.writing() as db:
        old = _material(db, system_id, material_id)
        position = db.execute("SELECT MIN(position) - 1 FROM materials WHERE system_id = ?", (system_id,)).fetchone()[0] if first else old["position"]
        db.execute("UPDATE materials SET title = ?, alt = ?, position = ? WHERE id = ?", (title, alt, position, material_id))
        store.log(db, system_id, user, EDITED, f"„{title}“")
    return inventory.get(system_id)


def remove(system_id: str, material_id: str, user: str) -> dict:
    with store.writing() as db:
        old = _material(db, system_id, material_id)
        db.execute("DELETE FROM materials WHERE id = ?", (material_id,))
        store.log(db, system_id, user, REMOVED, f"{materials.KINDS[old['kind']]} „{old['title']}“")
    return inventory.get(system_id)


def content(system_id: str, material_id: str) -> dict:
    with store.reading() as db:
        found = _material(db, system_id, material_id)
    if found["content"] is None:
        raise store.NotFound("Ein Link hat keine Datei.")
    return found


# ---------- Folie ----------
def _values(db, system_id: str) -> dict:
    return json.loads(inventory.find(db, system_id)["data"])


def _part(key: str) -> dict:
    if key not in slide.BY_KEY:
        raise store.NotFound("Diesen Teil gibt es im Marketing Material nicht.")
    return slide.BY_KEY[key]


def _open(db, system_id: str, revision: int) -> tuple[dict, dict]:
    values = _values(db, system_id)
    now, own = slide.stored(db, system_id)
    if now != revision:
        raise store.Conflict("Jemand hat das Marketing Material inzwischen geändert. Bitte die Seite neu laden.")
    return values, own


def save_slide(system_id: str, revision: int, texts: dict[str, str], taken: dict[str, str], user: str) -> dict:
    with store.checked(), store.writing() as db:
        values, own = _open(db, system_id, revision)
        new = slide.changed(own, values, texts, assist.drafts(db, system_id, {f"slide.{k}": v for k, v in taken.items()}), user, store.now())
        if new != own:
            slide.store_parts(db, system_id, revision, new)
            store.log(db, system_id, user, SLIDE, ", ".join(p["title"] for p in slide.BY_KEY.values() if own.get(p["key"]) != new.get(p["key"])))
    return inventory.get(system_id)


def confirm_part(system_id: str, revision: int, key: str, user: str) -> dict:
    """Text der KI unverändert übernehmen, danach steht er unter Human Control"""
    part = _part(key)
    with store.writing() as db:
        values, own = _open(db, system_id, revision)
        if own.get(key, {}).get("origin") != "ki":
            raise store.Invalid("Zu diesem Teil gibt es nichts zu bestätigen.")
        own[key] |= {"origin": "mensch", "drafted": True, "model": "", "user": user, "at": store.now(), "basis": slide.basis(part, values)}
        slide.store_parts(db, system_id, revision, own)
        store.log(db, system_id, user, SLIDE, f"{part['title']}, KI-Text bestätigt")
    return inventory.get(system_id)


async def suggest(system_id: str, key: str, notes: str, user: str) -> dict:
    """Vorschlag der KI. Auf die Folie kommt er erst beim Speichern."""
    part = _part(key)
    if not part["basis"]:
        raise store.Invalid("Diesen Teil schreibt nur ein Mensch, im Factsheet steht nichts dazu.")
    with store.reading() as db:
        values = _values(db, system_id)
        system = prompts.assemble(prompts.current(db, "leaflet" if part in slide.LEAFLET else "slide")["text"], prompts.current(db, key)["text"], slide.answer_format(part if part in slide.LEAFLET else None))
    if not any(values.get(k) for k in part["basis"]):
        raise store.Invalid("Bitte zuerst die Zweckfelder im Factsheet ausfüllen, daraus entsteht der Vorschlag.")
    found = await slide.ask(part, system, values, notes.strip())
    with trail.by(trail.AI), store.writing() as db:
        inventory.find(db, system_id)
        return {"id": assist.keep(db, system_id, f"slide.{key}", {"text": found["text"]}, slide.basis(part, values), user), "model": settings.get("llm_model"), **found}


# ---------- Mitgeliefertes ----------
def seed() -> None:
    """Bilder mit erfundenen Beispieldaten und ein Entwurf für „Complication“, je Anwendung genau einmal. Was schon da ist, bleibt."""
    entries = json.loads((SEED / "marketing.json").read_text(encoding="utf-8"))
    for name, entry in entries.items():
        with store.writing() as db:
            if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"marketing:{name}",)).rowcount == 0:
                continue
            system = next((r for r in db.execute("SELECT id, data FROM systems") if json.loads(r["data"])["name"] == name), None)
            if not system:
                continue
            values, part, now = json.loads(system["data"]), slide.BY_KEY["complication"], store.now()
            if slide.stored(db, system["id"])[0] == 0:
                slide.store_parts(db, system["id"], 0, {part["key"]: {"text": entry["complication"], "origin": "ki", "model": "Claude", "user": "Vorbelegung", "at": now, "basis": slide.basis(part, values)}})
            if not materials.of_system(db, system["id"]):
                for image in entry["images"]:
                    materials.insert(db, system["id"], "image", image["title"], "Vorbelegung", now, image["alt"], image["file"], "image/webp", content=(SEED / image["file"]).read_bytes())
    for name, entry in entries.items():
        _seed_leaflet(name, entry["leaflet"])


def _seed_leaflet(name: str, drafts: dict[str, str]) -> None:
    """Entwürfe für den Zweiseiter, je Anwendung einmal. Teile, die schon jemand geschrieben hat, bleiben."""
    with store.writing() as db:
        if db.execute("INSERT OR IGNORE INTO seeded (key) VALUES (?)", (f"leaflet:{name}",)).rowcount == 0:
            return
        system = next((r for r in db.execute("SELECT id, data FROM systems") if json.loads(r["data"])["name"] == name), None)
        if system:
            values, now, (revision, own) = json.loads(system["data"]), store.now(), slide.stored(db, system["id"])
            drafted = {k: {"text": t, "origin": "ki", "model": "Claude", "user": "Vorbelegung", "at": now, "basis": slide.basis(slide.BY_KEY[k], values)} for k, t in drafts.items()}
            slide.store_parts(db, system["id"], revision, drafted | own)
