"""Rollen und Rechte: Geprüft wird immer die API selbst, nie die Oberfläche."""
import io
import json

import pytest
from fastapi.routing import APIRoute
from openpyxl import load_workbook

import access
import config
import main

SBOM = json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "components": [{"type": "library", "name": "geheimpaket", "version": "1.0", "purl": "pkg:pypi/geheimpaket@1.0"}]}).encode()
ROLES = ["business-owner", "architect", "developer", "risk-manager", "auditor", "guest"]
OPEN = {"/healthz", "/api/info", "/api/me", "/api/release-notes", "/api/schema", "/api/systems", "/api/local-role"}


@pytest.fixture
def world(client):
    """Zwei Anwendungen mit Daten in allen Bereichen, je Rolle eine Person mit Zugriff auf die erste."""
    systems = client.get("/api/systems").json()
    ids = [systems[0]["id"], systems[1]["id"]]
    for i in ids:
        s = client.put(f"/api/systems/{i}/sboms/a.json", content=SBOM).json()
        s = client.post(f"/api/systems/{i}/datasets", json={"role": "test", "values": {"dataset_name": "Datengeheim", "location": "s3://geheim/x"}}).json()
        client.put(f"/api/systems/{i}/chapters/D1", json={"version": 0, "text": "Promptgeheim"})
        assert client.put(f"/api/systems/{i}", json={"revision": s["revision"], "values": {"stakeholder": "Personengeheim"}}).status_code == 200
    for role in ROLES:
        assert client.put("/api/access/people", json={"name": role, "role_id": role, "systems": ids[:1]}).status_code == 200
    return ids


def act(client, role):
    client.role, client.person = ("admin", "Test") if role == "admin" else ("user", role)
    return client


def rights(client, role, **changes):
    act(client, "admin")
    current = next(r for r in client.get("/api/access").json()["roles"] if r["id"] == role)
    r = client.put(f"/api/access/roles/{role}", json={k: current[k] for k in ("revision", "name", "scope")} | {"rights": {**current["rights"], **{k.replace("__", "."): v for k, v in changes.items()}}})
    assert r.status_code == 200, r.text


def test_every_route_is_closed_for_a_role_without_rights(client, world):
    """Neue Wege fallen hier auf: Alles außer OPEN muss für „just another dude“ gesperrt sein."""
    act(client, "guest")
    bodies = {"/api/systems/{system_id}/slide": {"texts": {}}, "/api/interface/datasets/{system}": {"datasets": []}, "/api/systems/{system_id}/links": {"title": "x", "url": "https://x.example"}, "/api/systems/{system_id}/materials/{material_id}/about": {"title": "x"}, "/api/sources/attributes/kind": {"id": "x", "kind": ""},
              "/api/systems/{system_id}": {"values": {"goal": "x"}}, "/api/systems/{system_id}/chapters/{chapter}": {"version": 1, "text": "x"}, "/api/prompt/{key}": {"version": 0, "text": "x"},
              "/api/systems/{system_id}/datasets": {"role": "test", "values": {"dataset_name": "x"}}, "/api/systems/{system_id}/datasets/{dataset_id}": {"values": {"dataset_name": "x"}},
              "/api/systems/{system_id}/assessment": {"ratings": {}}, "/api/systems/{system_id}/risks": {"checks": {}}, "/api/access/roles": {"name": "x"}, "/api/risks": {"title": "x", "category": "x", "text": "x"}, "/api/risks/{risk_id}": {"title": "x", "category": "x", "text": "x"}, "/api/risk-levels": {"starts": [2, 3, 4]},
              "/api/sources": {"values": {"name": "x"}}, "/api/standards/checks": {"items": [{"id": "x", "revision": 0}]}, "/api/sources/{source_id}": {"values": {"name": "x"}}, "/api/packages/export": {"packages": []}, "/api/interface/evaluation/{system}/tests": {"tests": [{"test": "x", "state": "x"}]}, "/api/vulnerabilities/export": {"ids": []}, "/api/vulnerabilities/cleared": {"vuln": "x", "reason": "x", "hits": []}, "/api/vulnerabilities/manual": {"cve": "x", "kind": "pypi", "name": "x", "summary": "x"}, "/api/model/fields": {"label": "x", "type": "text"}, "/api/model/fields/{key}": {"label": "x", "type": "text"},
              "/api/access/roles/{role_id}": {"name": "x", "scope": "all", "rights": {}}, "/api/access/people": {"name": "guest", "role_id": "architect"},
              "/api/systems/{system_id}/measures": {"title": "x"}, "/api/systems/{system_id}/measures/{measure_id}": {"title": "x"}, "/api/trail/settings": {"keep": 5}, "/api/chat": {"question": "x"}, "/api/chat/text": {"query": {"art": "liste"}}, "/api/chat/table": {"query": {"art": "liste"}}, "/api/settings": {"values": {}}}
    checked = 0
    for route in (r for part in (main.app, *(p.api for p in main.PARTS)) for r in part.routes if isinstance(r, APIRoute)):
        for method in route.methods:
            if (route.path in OPEN and method == "GET") or route.path in ("/api/local-role", "/") or (route.path == "/api/systems/{system_id}" and method == "GET"):
                continue
            path = route.path.format(system_id=world[0], chapter="A1", dataset_id="x", sbom_id="x", name="x", criterion="art3_1", role_id="guest", risk_id="AR-01", key="status", entry_id="x", mark_id="x", system="KI-001", source_id="x", requirement_id="x", measure_id="x", field="goal", material_id="x", report_id="x", part="solution", kind="odp", seq=1, service="llm")
            if "{" in path or not path.startswith("/api"):
                continue
            body = {"values": {"name": "x"}} if route.path == "/api/systems" else {**bodies.get(route.path, {}), **({"revision": 1} if route.path not in ("/api/systems/{system_id}/measures", "/api/systems/{system_id}/links", "/api/systems/{system_id}/materials/{material_id}/about", "/api/systems/{system_id}/slide/{part}/suggest", "/api/sources/attributes/kind", "/api/chat", "/api/chat/text", "/api/chat/table", "/api/settings/test/{service}", "/api/sources", "/api/standards/checks", "/api/interface/evaluation/{system}/tests", "/api/interface/datasets/{system}", "/api/access/roles", "/api/access/people", "/api/prompt/{key}", "/api/systems/{system_id}/assist/{field}", "/api/risks", "/api/model/fields", "/api/packages/export", "/api/vulnerabilities/export", "/api/vulnerabilities/manual", "/api/vulnerabilities/cleared") and "chapters" not in route.path and not (route.path.endswith("/datasets")) else {})}
            path += "?node=x" if route.path == "/api/graph/node" else ""
            path += "?revision=1" if (method, route.path) == ("DELETE", "/api/model/fields/{key}") else ""
            r = client.request(method, path, json=body if method in ("POST", "PUT") else None)
            assert r.status_code == 403, (method, route.path, r.status_code, r.text[:200])
            checked += 1
    assert checked >= 20


def test_guest_gets_only_the_released_fields(client, world):
    act(client, "guest")
    for system in [*client.get("/api/systems").json(), client.get(f"/api/systems/{world[0]}").json()]:
        assert set(system["values"]) == {"name", "sourcing", "version", "domain", "goal"}
        assert not {"vcio", "assessment", "risks", "risk_check", "packages", "sboms", "reviewed_by", "updated_by", "test_datasets"} & system.keys()
        assert set(system["open"]) <= set(system["values"]) and not system["criteria"]["origins"] and not system["criteria"]["report"] and not system["criteria"]["conclusion"]
    everything = client.get(f"/api/systems/{world[0]}").text + client.get("/api/systems").text
    assert "geheim" not in everything
    schema = client.get("/api/schema").json()
    assert {f["key"] for f in schema["fields"]} == {"name", "sourcing", "version", "domain", "goal"} and not any(f["editable"] for f in schema["fields"])
    assert schema["dataset_fields"] == schema["chapters"] == schema["criteria_fields"] == schema["risks"]["catalog"] == schema["vcio"]["model"] == []


def test_unassigned_people_are_guests_and_show_up_for_the_admin(client):
    client.role, client.person = "user", "Unbekannt"
    assert client.get("/api/me").json()["role"] == "just another dude"
    act(client, "admin")
    assert {"name": "Unbekannt", "role_id": "guest", "systems": []} in client.get("/api/access").json()["people"]


@pytest.mark.parametrize("role", ["business-owner", "developer"])
def test_own_scope_hides_other_applications_everywhere(client, world, role):
    act(client, role)
    mine, other = world
    assert [s["id"] for s in client.get("/api/systems").json()] == [mine]
    revision = client.get(f"/api/systems/{mine}").json()["revision"]
    assert client.get(f"/api/systems/{other}").status_code == 404
    assert client.put(f"/api/systems/{other}", json={"revision": revision, "values": {"version": "x"}}).status_code == 404
    assert client.get(f"/api/systems/{other}/chapters/A1/versions").status_code == 404
    assert client.get(f"/api/systems/{other}/export").status_code == 404
    if role == "developer":
        for p in client.get("/api/packages").json():
            assert {i for ids in p["versions"].values() for i in ids} == {mine} and p["systems"] == 1
        sheets = load_workbook(io.BytesIO(client.get("/api/export").content))
        assert "emunutes" not in str([[c.value for c in row] for ws in sheets for row in ws.iter_rows()])
        act(client, "admin")
        shared = client.get(f"/api/systems/{other}").json()["datasets"][0]
        act(client, role)
        assert client.put(f"/api/systems/{mine}/datasets/{shared['id']}", json={"revision": shared["revision"], "values": {"dataset_name": "x"}}).status_code == 404


def test_who_may_export(client, world):
    allowed = {"architect", "developer", "risk-manager"}
    for role in ROLES:
        act(client, role)
        for path in ("/api/export", f"/api/systems/{world[0]}/export"):
            assert client.get(path).status_code == (200 if role in allowed else 403), (role, path)


def test_admin_starts_without_export_and_can_be_granted_only_that(client):
    access.save_role("admin", 2, "Admin", "all", {}, "Test")
    assert client.get("/api/export").status_code == 403
    rights(client, "admin", action__export="yes")
    assert client.get("/api/export").status_code == 200
    r = client.get("/api/access").json()["roles"][0]
    assert client.put("/api/access/roles/admin", json={"revision": r["revision"], "name": "Chef", "scope": "own", "rights": {}}).status_code == 400
    assert client.delete("/api/access/roles/admin").status_code == 400
    assert client.put("/api/access/people", json={"name": "x", "role_id": "admin"}).status_code == 400


def test_interfaces_only_for_developer(client, world):
    for role in ROLES:
        act(client, role)
        r = client.get("/api/me").json()["rights"]
        assert bool(r["interface.data"]) == bool(r["interface.evaluation"]) == (role == "developer")


def test_auditor_sees_metadata_but_no_details(client, world):
    act(client, "auditor")
    s = client.get(f"/api/systems/{world[0]}").json()
    assert s["values"]["goal"] and "source" not in s["values"] and "sboms" not in s and "location" not in s["datasets"][0]["values"]
    text = json.dumps(s, ensure_ascii=False)
    assert "s3://" not in text and "Promptgeheim" not in text and "geheimpaket" not in text and "SBOM" not in str(s["history"]) and "D1" not in str(s["history"])
    assert client.get(f"/api/systems/{world[0]}/chapters/D1/versions").status_code == 403
    assert client.post(f"/api/systems/{world[0]}/review", json={"revision": s["revision"]}).status_code == 200


def test_field_right_works_for_reading_writing_history_and_export(client, world):
    rights(client, "architect", field__stakeholder="")
    act(client, "architect")
    s = client.get(f"/api/systems/{world[0]}").json()
    label = next(r["label"] for r in access.RESOURCES if r["id"] == "field.stakeholder")
    assert "stakeholder" not in s["values"] and "stakeholder" not in s["open"] and "Stakeholder" not in str(s["history"])
    assert "Personengeheim" not in client.get(f"/api/systems/{world[0]}/export").text
    cells = str([[c.value for c in row] for ws in load_workbook(io.BytesIO(client.get("/api/export").content)) for row in ws.iter_rows()])
    assert "Personengeheim" not in cells and label not in cells
    # Ein gesperrtes Feld blockiert die ganze Änderung, auch die erlaubten Teile
    r = client.put(f"/api/systems/{world[0]}", json={"revision": s["revision"], "values": {"version": "7", "stakeholder": "neu"}})
    assert r.status_code == 403 and client.get(f"/api/systems/{world[0]}").json()["values"]["version"] != "7"
    assert client.put(f"/api/systems/{world[0]}", json={"revision": s["revision"], "values": {"version": "7"}}).json()["values"]["version"] == "7"
    act(client, "admin")
    assert client.get(f"/api/systems/{world[0]}").json()["values"]["stakeholder"] == "Personengeheim"


def test_dataset_field_right(client, world):
    rights(client, "architect", dataset__dataset_description__languages="edit")
    act(client, "architect")
    d = client.get(f"/api/systems/{world[0]}").json()["datasets"][0]
    url = f"/api/systems/{world[0]}/datasets/{d['id']}"
    assert client.put(url, json={"revision": d["revision"], "values": {"dataset_description.languages": "Deutsch", "location": "s3://neu"}}).status_code == 403
    assert client.put(url, json={"revision": d["revision"], "values": {"dataset_description.languages": "Deutsch"}}).status_code == 200
    assert client.delete(url).status_code == 403
    act(client, "admin")
    assert client.get(f"/api/systems/{world[0]}").json()["datasets"][0]["values"] | {"location": "s3://geheim/x", "dataset_description.languages": "Deutsch"} == client.get(f"/api/systems/{world[0]}").json()["datasets"][0]["values"]


def test_unknown_or_new_rights_stay_closed(client, world, monkeypatch):
    extra = {"id": "field.neu", "group": "Factsheet", "label": "Neu", "levels": ["", "read"], "least": "", "hint": ""}
    monkeypatch.setitem(access.BY_ID, "field.neu", extra)
    for role in ROLES:
        act(client, role)
        assert client.get("/api/me").json()["rights"]["field.neu"] == ""
    act(client, "admin")
    r = client.get("/api/access").json()["roles"][1]
    assert client.put(f"/api/access/roles/{r['id']}", json={"revision": r["revision"], "name": r["name"], "scope": "all", "rights": {"field.gibtsnicht": "read"}}).status_code == 400
    assert client.put(f"/api/access/roles/{r['id']}", json={"revision": r["revision"], "name": r["name"], "scope": "all", "rights": {"field.eu_ai": "edit"}}).status_code == 400


def test_managing_roles_and_people(client, world):
    roles = client.post("/api/access/roles", json={"name": "Datenschutz", "copy_from": "auditor"}).json()["roles"]
    new = roles[-1]
    assert new["name"] == "Datenschutz" and new["rights"] == next(r for r in roles if r["id"] == "auditor")["rights"]
    assert client.post("/api/access/roles", json={"name": "datenschutz"}).status_code == 409
    client.put("/api/access/people", json={"name": "Erika", "role_id": new["id"]})
    assert client.delete(f"/api/access/roles/{new['id']}").status_code == 409
    client.delete("/api/access/people/Erika")
    assert client.delete(f"/api/access/roles/{new['id']}").status_code == 200
    assert client.delete("/api/access/roles/guest").status_code == 400
    assert any("Datenschutz" in x["detail"] and x["user"] == "Test" for x in client.get("/api/access").json()["log"])
    old = client.get("/api/access").json()["roles"][1]
    rights(client, old["id"], field__source="")
    assert client.put(f"/api/access/roles/{old['id']}", json={k: old[k] for k in ("revision", "name", "scope", "rights")}).status_code == 409


def test_new_application_belongs_to_its_creator(client, world):
    act(client, "business-owner")
    s = client.post("/api/systems", json={"values": {"name": "Meine"}}).json()
    assert client.get(f"/api/systems/{s['id']}").status_code == 200
    assert client.post("/api/systems", json={"values": {"name": "Noch eine", "source": "x"}}).status_code == 403


def test_role_switch_works_only_on_the_own_machine(client, monkeypatch):
    assert client.get("/api/me").json()["local_roles"] == []
    assert client.post("/api/local-role", json={"role_id": "guest"}).status_code == 404
    client.cookies.set(access.LOCAL_COOKIE, "guest")
    assert client.get("/api/me").json()["admin"]
    monkeypatch.setattr(config, "LOCAL_USER", "lokal")
    assert client.get("/api/me").json()["role_id"] == "guest"
    client.role = "user"       # ein Cookie hebt nie Rechte an
    client.cookies.set(access.LOCAL_COOKIE, "admin")
    assert client.get("/api/me").json()["role_id"] == "guest"
