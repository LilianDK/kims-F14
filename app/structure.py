"""Attribute der vorbelegten KI-Anwendungen für den Datenkatalog. Die Liste kommt aus deren Quellcode (tools/seed_attributes.py)."""
import json
from pathlib import Path

import lineage

APPS = json.loads((Path(__file__).parent / "seed" / "attributes.json").read_text(encoding="utf-8"))
OWN = "KIMS-F14"   # diese Anwendung, ihre Attribute kommen aus model.py
# Namen von Attributen, die meist eine Person nennen. Vorschlag, nicht geprüft
_NAMES = {"who", "account", "email", "participants", "creator", "author", "updated_by", "uploaded_by", "owner", "ownerId", "remover", "closer", "user", "vorname", "nachname",
          "firstName", "lastName", "phone", "telefon", "username", "contacts"}

_PEOPLE = {"accounts", "User", "UserIn", "StoredUser", "NewAccount", "Setup", "Login", "LoginIn", "Me", "ContactRef"}


def of(name: str) -> dict | None:
    """Objekte und Attribute einer Anwendung. Die Kennung eines Attributs besteht aus Anwendung, Objekt und Name, sie ist damit eindeutig."""
    if not (app := APPS.get(name)):
        return None
    return {"stand": app["commit"], "objects": [{"title": o["name"], "text": " ".join(filter(None, [f"{o['kind']}.", o["text"]])), "attributes": [
        {"id": f"{name}.{o['name']}.{label}", "label": label, "type": type_, "meaning": meaning, "note": "", "kind": more[0] if more else lineage.kind(label, type_), "filled": "", "used": [], "pii": label in _NAMES or (label == "name" and o["name"] in _PEOPLE)} for label, type_, meaning, *more in o["attributes"]]} for o in app["objects"]]}
