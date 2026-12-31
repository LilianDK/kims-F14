import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import access
import config
import history
import inventory
import llm
import main
import store
import trail
from test_access import SBOM

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


@pytest.fixture
def first(client):
    return client.get("/api/systems").json()[0]["id"]


def load(client, i):
    return client.get(f"/api/systems/{i}").json()


def log(client, **filters):
    r = client.get("/api/trail", params=filters)
    assert r.status_code == 200, r.text
    return r.json()["entries"]


def goal(client, i, text):
    return client.put(f"/api/systems/{i}", json={"revision": load(client, i)["revision"], "values": {"goal": text}})


def intact(client):
    c = client.get("/api/trail/check").json()
    assert c["ok"], c["problem"]
    return c


def test_every_change_has_old_and_new_value(client, first):
    before = load(client, first)["values"]["goal"]
    assert goal(client, first, "Neues Ziel").status_code == 200
    e = log(client, system=first)[0]
    assert (e["user"], e["role"], e["source"], e["request"], e["version"]) == ("Test", "Admin", trail.HUMAN, "PUT /api/systems/{system_id}", 3)
    assert {"field": "Zweck: Ziel", "old": before, "new": "Neues Ziel"} in e["changes"]
    assert intact(client)["outside"] == 0


def test_no_table_is_forgotten(client):
    """Jede Tabelle ist erfasst oder steht mit Grund in EXEMPT, und hat einen Namen für Menschen"""
    with store.reading() as db:
        assert trail.tables(db).keys() <= history.OBJECTS.keys()
        everything = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    assert everything == {t for t in everything if t in trail.EXEMPT or t in history.OBJECTS}


def test_state_always_equals_the_database(client, first):
    """Nach vielen Änderungen über die Schnittstellen darf ein voller Abgleich nichts Neues finden"""
    s = load(client, first)
    client.put(f"/api/systems/{first}/sboms/a.json", content=SBOM)
    client.put(f"/api/systems/{first}/sboms/a.json", content=SBOM)
    client.put(f"/api/systems/{first}/materials/a.png", content=PNG)
    client.put(f"/api/systems/{first}/chapters/D1", json={"version": len(client.get(f"/api/systems/{first}/chapters/D1/versions").json()), "text": "Neu"})
    client.put(f"/api/systems/{first}/risks", json={"revision": 0, "checks": {"MR-01": {"state": "ja", "note": "x"}}})
    client.post(f"/api/systems/{first}/measures", json={"title": "Prüfen"})
    client.put("/api/access/people", json={"name": "Ada", "role_id": "auditor", "systems": [first]})
    client.put("/api/access/people", json={"name": "Ada", "role_id": "architect", "systems": []})
    client.post("/api/model/fields", json={"label": "Eigenes", "type": "text"})
    client.post("/api/sources", json={"values": {"name": "Bestand"}, "systems": [first]})
    client.post(f"/api/systems/{first}/review", json={"revision": s["revision"]})
    client.put("/api/sources/attributes/kind", json={"id": "docsi-F14.accounts.id", "kind": "fachlich"})
    with store.logged() as db, db:
        assert trail.sync(db, trail.OUTSIDE) == 0
    found = {(e["object"], e["source"]) for e in log(client)}
    assert {("sboms", trail.IMPORT), ("materials", trail.IMPORT), ("members", trail.HUMAN), ("model_fields", trail.HUMAN), ("attribute_kinds", trail.HUMAN), ("people", trail.HUMAN)} <= found
    intact(client)


def test_change_fails_without_the_log(client, first, monkeypatch):
    def broken(_db):
        raise sqlite3.OperationalError("attempt to write a readonly database")
    monkeypatch.setattr(trail, "seal", broken)
    before = load(client, first)
    r = goal(client, first, "Ohne Protokoll")
    assert r.status_code == 503 and "Nicht gespeichert" in r.json()["detail"]
    after = load(client, first)
    assert (after["values"], after["revision"]) == (before["values"], before["revision"])


def test_failed_change_leaves_no_entry(client, first):
    count = client.get("/api/trail").json()["total"]
    assert client.put(f"/api/systems/{first}", json={"revision": 99, "values": {"goal": "x"}}).status_code == 409
    assert client.get("/api/trail").json()["total"] == count


def _forge(statement, *values):
    with sqlite3.connect(trail.path()) as db:
        db.executescript("DROP TRIGGER IF EXISTS trail_update; DROP TRIGGER IF EXISTS trail_delete;")
        db.execute(statement, values)


def test_log_only_grows(client):
    with sqlite3.connect(trail.path()) as db:
        for statement in ("UPDATE trail SET source = 'x'", "DELETE FROM trail", "DELETE FROM trail_files"):
            with pytest.raises(sqlite3.IntegrityError, match="nur ergänzen"):
                db.execute(statement)


@pytest.mark.parametrize("statement,word", [("UPDATE trail SET payload = replace(payload, 'Test', 'Niemand') WHERE seq = (SELECT MAX(seq) FROM trail)", "nachträglich verändert"), ("DELETE FROM trail WHERE seq = 5", "fehlt etwas"),
                                            ("DELETE FROM trail WHERE seq = (SELECT MAX(seq) FROM trail)", "Am Ende fehlen")])
def test_manipulation_is_found(client, first, statement, word):
    goal(client, first, "Neu")
    _forge(statement)
    c = client.get("/api/trail/check").json()
    assert not c["ok"] and word in c["problem"]


def test_changes_past_the_app_show_up_after_a_restart(client, first):
    with store.connect() as db:
        db.execute("DELETE FROM measures")
        db.execute("UPDATE systems SET updated_by = 'Heimlich' WHERE id = ?", (first,))
    with TestClient(main.app):
        pass
    e = log(client, source=trail.OUTSIDE)
    assert [x["object"] for x in e] == ["systems"] and client.get("/api/trail/check").json()["outside"] == 1


def test_swapped_log_shows_up(client):
    trail.path().unlink()
    with TestClient(main.app):
        pass
    assert log(client, object="protokoll")[0]["op"] == "Lücke" and intact(client)["outside"] == 1


def test_existing_data_becomes_the_baseline(client, first):
    values = load(client, first)["values"]
    with store.connect() as db:
        db.execute("DROP TABLE trail_head")
    trail.path().unlink()
    with TestClient(main.app):
        pass
    assert load(client, first)["values"] == values and log(client, system=first, object="systems")[0]["source"] == trail.BASELINE
    assert intact(client)["outside"] == 0


def test_restore_is_a_new_version(client, first):
    before = load(client, first)["values"]
    goal(client, first, "Neu")
    client.post(f"/api/systems/{first}/review", json={"revision": load(client, first)["revision"]})
    now, _reviewed, old = log(client, system=first, object="systems")[:3]
    assert not now["restorable"] and old["restorable"]
    assert client.post(f"/api/trail/{now['seq']}/restore").status_code == 400
    assert client.post(f"/api/trail/{old['seq']}/restore").status_code == 200
    s = load(client, first)
    assert s["values"] == before and not s["reviewed"] and s["history"][0]["action"] == history.RESTORED
    e = log(client, system=first, object="systems")[0]
    assert (e["source"], e["version"], e["user"]) == (trail.RESTORED, 5, "Test")


def test_only_the_last_versions_are_restorable(client, first):
    for n in range(12):
        goal(client, first, f"Stand {n}")
    found = log(client, system=first, object="systems")
    assert [e["version"] for e in found if e["restorable"]] == list(range(13, 3, -1)) and "letzten 10" in found[-1]["why"]
    assert client.post(f"/api/trail/{found[-1]['seq']}/restore").status_code == 400
    assert client.put("/api/trail/settings", json={"revision": 0, "keep": 2}).json()["keep"] == 2
    assert client.put("/api/trail/settings", json={"revision": 0, "keep": 3}).status_code == 409
    assert client.put("/api/trail/settings", json={"revision": 1, "keep": 0}).status_code == 400
    assert sum(e["restorable"] for e in log(client, system=first, object="systems")) == 2 and len(log(client, system=first, object="systems")) == 14
    assert log(client)[0]["changes"] == [{"field": "Wiederherstellbare Stände", "old": "", "new": "2"}]


def test_deleted_application_comes_back_with_everything(client, first):
    client.put(f"/api/systems/{first}/sboms/a.json", content=SBOM)
    t = client.post(f"/api/systems/{first}/datasets", json={"role": "test", "values": {"dataset_name": "Test"}}).json()["datasets"][-1]
    client.post(f"/api/systems/{first}/datasets", json={"role": "validation", "test_id": t["id"], "values": {"dataset_name": "Validierung"}})
    client.put(f"/api/systems/{first}/materials/a.png", content=PNG)
    client.put("/api/access/people", json={"name": "Ada", "role_id": "auditor", "systems": [first]})
    before = load(client, first)
    assert client.delete(f"/api/systems/{first}").status_code == 200
    gone, last = log(client, system=first, object="systems")[:2]
    assert gone["op"] == "gelöscht" and not gone["restorable"] and last["restorable"]
    r = client.post(f"/api/trail/{last['seq']}/restore")
    assert r.status_code == 200 and r.json()["together"] > 5, r.text
    after = load(client, first)
    for key in ("number", "values", "documentation", "measures", "test_datasets", "packages"):
        assert after[key] == before[key], key
    assert [{**d, "revision": 0} for d in after["datasets"]] == [{**d, "revision": 0} for d in before["datasets"]]
    m = after["marketing"]["materials"][-1]
    assert client.get(f"/api/systems/{first}/materials/{m['id']}/content").content == PNG
    assert next(p for p in client.get("/api/access").json()["people"] if p["name"] == "Ada")["systems"] == [first]
    intact(client)


def test_texts_with_versions(client, first):
    version = len(client.get(f"/api/systems/{first}/chapters/D1/versions").json())
    for n, text in enumerate(("eins", "zwei")):
        client.put(f"/api/systems/{first}/chapters/D1", json={"version": version + n, "text": text})
    new, old = [e for e in log(client, system=first, object="chapters") if e["entry"] == "D1"][:2]
    assert new["op"] == "geändert" and new["changes"] == [{"field": "Text", "old": "eins", "new": "zwei"}] or {"field": "Text", "old": "eins", "new": "zwei"} in new["changes"]
    assert old["restorable"] and client.post(f"/api/trail/{old['seq']}/restore").status_code == 200
    assert client.get(f"/api/systems/{first}/chapters/D1/versions").json()[0]["text"] == "eins"
    client.put("/api/prompt/goal", json={"version": 0, "text": "Prompt A"})
    client.put("/api/prompt/goal", json={"version": 1, "text": "Prompt B"})
    a = log(client, object="prompt_texts")[1]
    assert client.post(f"/api/trail/{a['seq']}/restore").status_code == 200 and log(client, object="prompt_texts")[0]["version"] == 3


def test_deleted_field_comes_back_with_its_rights(client, first):
    client.post("/api/model/fields", json={"label": "Eigenes Feld", "type": "text", "rights": {"auditor": "read"}})
    key = next(f["key"] for f in client.get("/api/schema").json()["fields"] if f["label"] == "Eigenes Feld")
    assert client.delete(f"/api/model/fields/{key}?revision=1").status_code == 200
    old = log(client, object="model_fields")[1]
    assert old["restorable"]
    r = client.post(f"/api/trail/{old['seq']}/restore")
    assert r.status_code == 200, r.text
    assert load(client, first)["values"][key] == ""
    rights = {r["id"]: r["rights"].get(f"field.{key}", "") for r in client.get("/api/access").json()["roles"]}
    assert rights["auditor"] == "read" and rights["developer"] == ""
    with store.logged() as db, db:
        assert trail.sync(db, trail.OUTSIDE) == 0


def test_ai_is_named_as_source(client, first, monkeypatch):
    async def complete(_system, _material):
        return '{"text": "Vorschlag.", "fragen": []}'
    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://ki.test/v1")
    client.post(f"/api/systems/{first}/slide/complication/suggest", json={"notes": ""})
    e = log(client)[0]
    assert (e["object"], e["source"], e["user"]) == ("ai_drafts", trail.AI, "Test") and not e["restorable"]


def test_secrets_never_reach_the_log(client):
    with store.writing() as db:
        db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    with store.writing() as db:
        db.executemany("INSERT INTO settings VALUES (?, ?)", [("llm_api_key", "sk-geheim-1"), ("llm_model", "gemma4")])
    with store.logged() as db:
        text = "".join(r["payload"] for r in db.execute("SELECT payload FROM log.trail WHERE object = 'settings'"))
    assert "sk-geheim" not in text and trail.MASKED in text and "gemma4" in text


def test_filter_search_and_export(client, first):
    goal(client, first, "100% \"Zitat\" ü_x")
    client.person = "Ada"
    client.post("/api/sources", json={"values": {"name": "Bestand"}})
    assert {e["user"] for e in log(client, user="Ada")} == {"Ada"} and [e["system_id"] for e in log(client, q='100% "Zitat" ü_x')] == [first]
    assert not log(client, q="100%x") and not log(client, since="2999-01-01") and log(client, until="2999-01-01")
    page = client.get("/api/trail").json()
    assert page["more"] and log(client, before=page["entries"][-1]["seq"])[0]["seq"] < page["entries"][-1]["seq"]
    rows = list(load_workbook(io.BytesIO(client.get("/api/trail/export.xlsx", params={"user": "Ada"}).content)).active.values)
    assert rows[0][2] == "Person" and {r[2] for r in rows[1:]} == {"Ada"} and any(r[13] == "Bestand" for r in rows)
    lines = [json.loads(x) for x in client.get("/api/trail/export.jsonl").text.splitlines()]
    assert [x["seq"] for x in lines] == list(range(1, len(lines) + 1)) and all(a["hash"] == b["prev"] for a, b in zip(lines, lines[1:]))


def test_rights(client, first):
    seq = log(client)[0]["seq"]
    client.role, client.person = "user", "Ada"
    client.get("/api/me")
    for path in ("", "/check", f"/{seq}", "/export.xlsx", "/export.jsonl"):
        assert client.get(f"/api/trail{path}").status_code == 403
    client.role, client.person = "admin", "Test"
    role = next(r for r in client.get("/api/access").json()["roles"] if r["id"] == "auditor")
    client.put("/api/access/roles/auditor", json={**{k: role[k] for k in ("revision", "name", "scope")}, "rights": {**role["rights"], access.TRAIL: "yes"}})
    client.put("/api/access/people", json={"name": "Ada", "role_id": "auditor", "systems": []})
    client.role, client.person = "user", "Ada"
    assert client.get("/api/trail").status_code == 200 and client.get("/api/trail/export.xlsx").status_code == 403
    assert client.post(f"/api/trail/{seq}/restore").status_code == 403 and client.put("/api/trail/settings", json={"revision": 0, "keep": 3}).status_code == 403


def test_own_folder_for_the_log(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", str(tmp_path / "log"))
    with TestClient(main.app):
        assert inventory.list_all() and (tmp_path / "log" / trail.FILE).exists()
