"""Speichern der eigenen Felder aus der Verwaltung. Das Datenmodell selbst beschreibt model.py."""
import json
from contextlib import closing

import model
import schema
import sources
import store


def load(db) -> None:
    schema.load(model.all_fields(db))
    sources.load(model.all_fields(db, "source"))


def fill(db, keys, known: dict) -> None:
    for row in db.execute("SELECT id, data FROM systems").fetchall():
        values = json.loads(row["data"])
        new = {k: known.get(values["name"], {}).get(k, "") for k in keys if k not in values}
        if new:
            db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**values, **new}, ensure_ascii=False), row["id"]))


def every_field() -> list[dict]:
    with store.reading() as db:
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
        raise store.NotFound("Dieses Feld gibt es nicht oder es steht fest.")
    if found["revision"] != revision:
        raise store.Conflict("Jemand hat dieses Feld inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save(key: str, revision: int, sent: dict, user: str, granted) -> None:
    """Eigenes Feld anlegen (ohne Kennung) oder ändern. granted(db, key) vergibt bei neuen Feldern die Rechte in derselben Transaktion."""
    with store.lock:
        with closing(store.connect()) as db, db:
            before = _own_field(db, key, revision) if key else None
            own = model.every_field(db)
            object_ = before["object"] if before else sent["object"]
            sent = {**sent, "object": object_, **({"options": before["options"]} if before and before.get("shared") else {})}
            fixed = (*schema.CORE, *schema.CRITERIA_FIELDS) if object_ == "system" else (sources.NAME,)
            others = [f["label"] for f in fixed] + [f["label"] for f in own if f["key"] != key and f["object"] == object_]
            with store.checked():
                field = model.clean(sent, set(others))
            if not before:
                key = model.new_key(field["label"], {f["key"] for f in own} | schema.LIMITS.keys())
                model.insert(db, {"key": key, **field})
                if object_ == "system":
                    fill(db, [key], {})
                granted(db, key)
                store.log_catalog(db, user, f"Feld „{field['label']}“ angelegt ({model.OBJECTS[object_]}, {model.TYPES[field['type']]})")
            else:
                if field["type"] != before["type"]:
                    raise store.Invalid("Die Art eines Feldes lässt sich nicht ändern. Bitte ein neues anlegen und das alte stilllegen.")
                used, kept, known = _used(db, before), {o["id"] for o in field["options"]}, {o["id"]: o["label"] for o in before["options"]}
                lost = [f"{known[i]} ({', '.join(names)})" for i, names in used.items() if i in known and i not in kept]
                if lost:
                    raise store.Conflict(f"Noch in Gebrauch: {'; '.join(lost)}. Bitte stilllegen statt entfernen.")
                if {o["id"] for o in sent["options"] if o["id"]} - known.keys():
                    raise store.Invalid("Unbekannter Wert.")
                data = {k: v for k, v in before.items() if k not in model.META}
                if data != field:
                    db.execute("UPDATE model_fields SET data = ?, revision = revision + 1 WHERE key = ?", (json.dumps(field, ensure_ascii=False), key))
                    names = {"label": "Bezeichnung", "hint": "Erklärung", "group": "Gruppe", "column": "Spalte", "filter": "Filter", "optional": "darf leer bleiben",
                             "retired": "stillgelegt" if field["retired"] else "wieder aktiv", "options": f"Werte: {', '.join(o['label'] for o in field['options'])}"}
                    store.log_catalog(db, user, f"Feld „{before['label']}“ geändert: {'; '.join(names[k] for k in field if data[k] != field[k])}")
        with store.reading() as db:
            load(db)


def delete(key: str, revision: int, user: str, revoked) -> None:
    with store.lock:
        with closing(store.connect()) as db, db:
            field = _own_field(db, key, revision)
            if taken := [f["label"] for f in model.every_field(db) if f.get("shared") == key]:
                raise store.Conflict(f"Der Datenkatalog nutzt die Werte dieses Feldes („{taken[0]}“). Bitte stilllegen statt löschen.")
            if used := _used(db, field):
                raise store.Conflict(f"Das Feld ist ausgefüllt bei: {', '.join(sorted({n for names in used.values() for n in names}))}. Bitte stilllegen statt löschen.")
            db.execute("DELETE FROM model_fields WHERE key = ?", (key,))
            table = TABLE_OF[field["object"]]
            for row in db.execute(f"SELECT id, data FROM {table}").fetchall():
                values = json.loads(row["data"])
                values.pop(key, None)
                db.execute(f"UPDATE {table} SET data = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), row["id"]))
            revoked(db, f"{'field' if field['object'] == 'system' else field['object']}.{key}")
            store.log_catalog(db, user, f"Feld „{field['label']}“ gelöscht")
        with store.reading() as db:
            load(db)
