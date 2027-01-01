import hashlib
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import access
import config
import criteria
import datasets
import inventory
import llm
import main
import nesting
import portal
import prompts
import risks
import store
import vcio

APPS = ["docsi-F14", "emunutes-F14", "probe-ARC", "spotter-ARC", "leaper-ARC", "bloodhound-F14", "hornet-ARC", "firefly-ARC", "quackflow-F14", "KIMS-F14", "Microsoft Copilot Studio", "Microsoft Copilot Chat"]


def new(client, eu_ai=None, **values):
    if eu_ai:   # ergibt sich immer aus den Merkmalen
        values |= {i: "erfuellt" for i in criteria.REQUIRED} | ({} if eu_ai == "ja" else {"art3_4": "nicht"})
    r = client.post("/api/systems", json={"values": {"name": "Neu", **values}})
    assert r.status_code == 201, r.text
    return r.json()


def test_seed_is_complete_draft_and_only_created_once(client):
    systems = client.get("/api/systems").json()
    assert [s["values"]["name"] for s in systems] == APPS
    assert all(s["reviewed_by"] is None and s["values"]["source"] and s["chapters"] == ["A1", *(["A4"] if s["values"]["name"] != "KIMS-F14" else [])] for s in systems)
    assert all({o["origin"] for o in s["criteria"]["origins"].values()} == {"ki"} for s in systems)
    # Nicht belegbar und deshalb offen
    assert all("states" in s["open"] for s in systems)
    studio = next(s for s in systems if s["values"]["name"] == "Microsoft Copilot Studio")       # hängt am einzelnen Agenten
    assert studio["values"]["eu_ai"] == "" and studio["values"]["risk"] == ""
    assert "risk" in systems[4]["open"]
    client.delete(f"/api/systems/{systems[0]['id']}")
    inventory.init()
    assert len(client.get("/api/systems").json()) == 11


def test_create_update_review_conflict(client):
    s = new(client)
    assert s["number"] == "KI-013" and "provider" in s["open"]
    s = client.post(f"/api/systems/{s['id']}/review", json={"revision": s["revision"]}).json()
    assert s["reviewed_by"] == "Test"
    url = f"/api/systems/{s['id']}"
    changed = client.put(url, json={"revision": s["revision"], "values": {**s["values"], "risk": "hoch"}}).json()
    assert changed["reviewed_by"] is None and changed["history"][0]["detail"]
    assert client.put(url, json={"revision": s["revision"], "values": s["values"]}).status_code == 409


@pytest.mark.parametrize("values", [{"name": " "}, {"name": "x", "risk": "egal"}, {"name": "x" * 500},
    {"name": "x", "docsi": "javascript:alert(1)"}, {"name": "x", "docsi": "//fremd.example"}, {"name": "x", "docsi": "/\\fremd.example"}])
def test_invalid_values(client, values):
    assert client.post("/api/systems", json={"values": values}).status_code == 400


@pytest.mark.parametrize("link", ["https://docsi.example.com/#c1", "/docsi/#c1"])
def test_docsi_link(client, link):
    assert new(client, docsi=link)["values"]["docsi"] == link


def test_countings_use_known_fields_and_values(client):
    fields = {f["key"]: f for f in client.get("/api/schema").json()["fields"]}
    for counting in client.get("/api/schema").json()["countings"]:
        for key, values in counting["where"].items():
            assert set(values) <= {"", *(o["id"] for o in fields[key]["options"])}


@pytest.mark.parametrize("scope", [{"eu_ai": "nein"}, {"eu_ai": "ja", "exclusion": "militaer"}])
def test_no_risk_level_outside_the_regulation(client, scope):
    s = new(client, **scope, iso="ja")
    assert not {"risk", "risk_reason"} & set(s["open"])
    assert "entfällt" in client.get(f"/api/systems/{s['id']}/export").text
    r = client.put(f"/api/systems/{s['id']}", json={"revision": 1, "values": {**s["values"], "risk": "minimal"}})
    assert r.status_code == 400


def test_seed_counts(client):
    values = [s["values"] for s in client.get("/api/systems").json()]
    assert all(v["iso"] == "ja" for v in values)
    assert [v["name"] for v in values if v["eu_ai"] != "ja"] == ["leaper-ARC", "Microsoft Copilot Studio"]


def test_chapters_are_versioned(client):
    s = new(client)
    url = f"/api/systems/{s['id']}/chapters/A1"
    assert client.put(url, json={"version": 0, "text": "eins"}).json()["chapters"] == ["A1"]
    assert client.put(url, json={"version": 0, "text": "zwei"}).status_code == 409
    client.put(url, json={"version": 1, "text": "zwei"})
    assert [v["text"] for v in client.get(url + "/versions").json()] == ["zwei", "eins"]
    assert client.put(f"/api/systems/{s['id']}/chapters/Q9", json={"version": 0, "text": "x"}).status_code == 404


def test_exports(client):
    s = new(client, goal="=1+1")
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content)).active
    cells = [c for row in sheet.iter_rows() for c in row]
    assert not [c for c in cells if c.data_type == "f"]
    assert "=1+1" in [c.value for c in cells] and "offen" in [c.value for c in cells]
    text = client.get(f"/api/systems/{s['id']}/export").text
    assert "Neu" in text and "offen" in text


def test_datasets_belong_to_a_test_dataset(client):
    s = new(client)
    url = f"/api/systems/{s['id']}/datasets"
    assert s["test_datasets"] == 0 and s["datasets"] == []

    def add(role, test_id=None, **values):
        return client.post(url, json={"role": role, "test_id": test_id, "values": {"name": role, **values}})

    assert add("training").status_code == 400
    test = add("test").json()["datasets"][0]
    assert add("test", test["id"]).status_code == 400
    training = add("training", test["id"], location="=1+1").json()["datasets"][1]
    assert add("training", test["id"]).status_code == 409
    assert add("validation", training["id"]).status_code == 400
    assert add("validation", "gibtsnicht").status_code == 404
    other = new(client)
    assert client.post(f"/api/systems/{other['id']}/datasets",
                       json={"role": "training", "test_id": test["id"], "values": {"name": "x"}}).status_code == 404
    after = add("validation", test["id"]).json()
    assert [d["role"] for d in after["datasets"]] == ["test", "validation", "training"] and after["test_datasets"] == 1
    assert client.put(f"{url}/{test['id']}", json={"revision": 1, "values": {"name": "Neu"}}).status_code == 200
    assert client.put(f"{url}/{test['id']}", json={"revision": 1, "values": {"name": "Alt"}}).status_code == 409
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["Datensätze"]
    assert sheet.max_row == 4 and not [c for row in sheet.iter_rows() for c in row if c.data_type == "f"]
    assert "Trainingsdatensatz" in client.get(f"/api/systems/{s['id']}/export").text
    assert client.delete(f"{url}/{test['id']}").json()["datasets"] == []


def test_deleting_a_system_removes_its_datasets(client):
    s = new(client)
    client.post(f"/api/systems/{s['id']}/datasets", json={"role": "test", "values": {"name": "x"}})
    assert client.delete(f"/api/systems/{s['id']}").status_code == 200
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM datasets").fetchone()[0] == 0


@pytest.mark.parametrize("location,status", [("s3://bucket/test/v1", 201), ("https://user:geheim@s3.example.com/x", 400),
                                             ("https://s3.example.com/x?X-Amz-Signature=abc", 400)])
def test_dataset_location_without_credentials(client, location, status):
    url = f"/api/systems/{new(client)['id']}/datasets"
    assert client.post(url, json={"role": "test", "values": {"name": "x", "location": location}}).status_code == status


def test_data_profile_has_18_attributes_and_reads_old_entries(client):
    assert len(datasets.PROFILE) == 18 and datasets.PROFILE[6]["key"] == "dataset_collection.conceptional_decision"
    s = new(client)
    url = f"/api/systems/{s['id']}/datasets"
    values = {f["key"]: f"Wert {f['number']}" for f in datasets.PROFILE}
    d = client.post(url, json={"role": "test", "values": values}).json()["datasets"][0]
    assert d["filled"] == 18 and {k: d["values"][k] for k in values} == values
    assert client.post(url, json={"role": "test", "values": {"modality": "Text"}}).status_code == 400
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["Datensätze"]
    assert "10 dataset_collection.PII" in [c.value for c in sheet[1]] and "Wert 18" in [c.value for c in sheet[2]]
    with store.connect() as db:      # Stand vor dem Datenprofil
        db.execute("UPDATE datasets SET data = ?", (json.dumps({"name": "Alt", "version": "1", "location": "", "description": "Text"}),))
    old = client.get(f"/api/systems/{s['id']}").json()["datasets"][0]
    assert old["values"]["dataset_name"] == "Alt" and old["values"]["dataset_description.summary"] == "Text" and old["filled"] == 2


CDX = {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [
    {"type": "library", "name": "Foo_Bar", "version": "1.0", "purl": "pkg:pypi/Foo_Bar@1.0", "licenses": [{"license": {"id": "MIT"}}]},
    {"type": "library", "name": "openssl", "version": "3.5.4", "purl": "pkg:deb/debian/openssl@3.5.4-1%2Bdeb13?arch=amd64"},
    {"type": "library", "name": "x", "purl": "pkg:npm/%40scope/x@2.0", "components": [
        {"type": "machine-learning-model", "name": "gemma4"}]},
    {"type": "file", "name": "/etc/passwd"}]}
SPDX = {"spdxVersion": "SPDX-2.3", "packages": [
    {"name": "foo-bar", "versionInfo": "2.0", "externalRefs": [{"referenceType": "purl", "referenceLocator": "pkg:pypi/foo-bar@2.0"}]},
    {"name": "wurzel", "primaryPackagePurpose": "FILE"}]}


def test_packages_across_systems(client):
    for s in client.get("/api/systems").json():
        client.delete(f"/api/systems/{s['id']}")
    assert client.get("/api/packages").json() == []
    a, b = new(client)["id"], new(client)["id"]
    r = client.put(f"/api/systems/{a}/sboms/app.cdx.json", json=CDX).json()
    assert r["packages"] == 4 and r["sboms"][0]["format"] == "CycloneDX 1.6"
    client.put(f"/api/systems/{b}/sboms/b.spdx.json", json=SPDX)
    found = {p["name"]: p for p in client.get("/api/packages").json()}
    assert set(found) == {"foo-bar", "openssl", "@scope/x", "gemma4"}
    assert found["foo-bar"] == {"kind": "pypi", "name": "foo-bar", "license": "MIT", "systems": 2, "versions": {"1.0": [a], "2.0": [b]}}
    assert found["openssl"]["versions"] == {"3.5.4-1+deb13": [a]} and found["gemma4"]["kind"] == "model"
    # Gleicher Name ersetzt, Entfernen räumt die Pakete mit weg
    again = client.put(f"/api/systems/{a}/sboms/app.cdx.json", json=SPDX).json()
    assert len(again["sboms"]) == 1 and again["packages"] == 1
    assert client.delete(f"/api/systems/{a}/sboms/{again['sboms'][0]['id']}").json()["packages"] == 0
    assert client.delete(f"/api/systems/{b}").status_code == 200
    assert client.get("/api/packages").json() == []


@pytest.mark.parametrize("content", [b"", b"[]", b"{}", b"kein json", b"[" * 100_000, b'{"bomFormat": "CycloneDX"}',
                                     b'{"bomFormat": "CycloneDX", "components": ["x"]}', b'{"bomFormat": "CycloneDX", "components": [{"type": "library", "name": 5}]}'])
def test_unreadable_sbom(client, content):
    assert client.put(f"/api/systems/{new(client)['id']}/sboms/x.json", content=content).status_code == 400


def test_deeply_nested_json_is_rejected_before_it_is_read(client):
    main.app.dependency_overrides.clear()       # auch ohne Anmeldung
    for content in (b"[" * 100_000, b'{"a":' * 100_000, b"[" * 5_000 + b"]" * 5_000):
        assert client.post("/api/systems", content=content, headers={"Content-Type": "application/json"}).status_code == 400


def test_nesting_counts_only_brackets_outside_of_texts():
    assert not nesting.too_deep(b'{"a": "' + b"[" * 500 + b'\\"{", "b": [[], {"c": [1]}]}')
    assert not nesting.too_deep(b"[" * 99 + b"]" * 99) and nesting.too_deep(b"[" * 101 + b"]" * 101)


def test_sbom_too_large(client, monkeypatch):
    monkeypatch.setattr(main.sbom, "MAX_BYTES", 10)
    assert client.put(f"/api/systems/{new(client)['id']}/sboms/x.json", content=b"x" * 11).status_code == 413


def test_seed_sboms_connect_the_systems(client):
    systems = client.get("/api/systems").json()
    assert all(s["packages"] or s["values"]["sourcing"] == "eingekauft" for s in systems)
    found = {(p["kind"], p["name"]): p for p in client.get("/api/packages").json()}
    assert found["container", "dhi.io/python"]["systems"] == 10
    assert found["model", "gemma4"]["systems"] == 7


def test_vcio_model_is_complete():
    assert [len([i for i in vcio.INDICATORS if i[0] == v]) for v in "TAPFR"] == [12, 11, 8, 12, 10]
    assert sum(len(v["criteria"]) for v in vcio.MODEL) == 15


@pytest.mark.parametrize("levels,expected", [("AB", "B"), ("AA", "A"), ("AG", "D"), ("AD", "C"), ("GG", "G")])
def test_vcio_average_rounds_up(levels, expected):
    ratings = {f"T1.{n}": {"level": level} for n, level in enumerate(levels, 1)}
    assert vcio.summary(ratings)["criteria"]["T1"]["level"] == expected


def test_vcio_missing_skipped_and_anchor():
    result = vcio.summary({"T1.1": {"level": "A"}, "P2.1": {"level": "A"}, "F2.1": {"level": "-"}, "F2.2": {"level": "C"},
                           **{f"A3.{n}": {"level": "-"} for n in range(1, 6)}, **{f"A1.{n}": {"level": "B"} for n in range(1, 5)},
                           "A2.1": {"level": "B"}, "A2.2": {"level": "B"}})
    assert result["criteria"]["T1"]["level"] == "" and result["values"]["T"]["level"] == ""
    assert result["criteria"]["P2"]["level"] == "A" and result["values"]["P"]["level"] == ""
    assert result["criteria"]["F2"]["level"] == "C"
    assert result["criteria"]["A3"]["level"] == "-" and result["values"]["A"]["level"] == "B"


def test_assessment_is_saved_and_reported(client):
    s = new(client)
    assert s["vcio"]["done"] == 0 and {v["level"] for v in s["vcio"]["values"].values()} == {""}
    url = f"/api/systems/{s['id']}/assessment"
    ratings = {i: {"level": "B", "note": "=1+1"} for i in vcio.INDICATORS}
    saved = client.put(url, json={"revision": 0, "ratings": ratings}).json()
    assert {v["level"] for v in saved["vcio"]["values"].values()} == {"B"} and saved["vcio"]["done"] == 53
    assert client.put(url, json={"revision": 0, "ratings": {}}).status_code == 409
    for bad in ({"T1.1": {"level": "H"}}, {"X1.1": {"level": "A"}}, {"T1.1": {"level": "-"}}):
        assert client.put(url, json={"revision": 1, "ratings": bad}).status_code == 400
    listed = next(x for x in client.get("/api/systems").json() if x["id"] == s["id"])
    assert listed["vcio"] == saved["vcio"]
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["VDE SPEC 90012"]
    assert sheet["D2"].value == "nicht bewertet" and sheet["D14"].value == "B"
    assert "Transparenz: B" in client.get(f"/api/systems/{s['id']}/export").text


def test_only_admin_deletes(client):
    s = new(client)
    client.role = "user"
    assert client.delete(f"/api/systems/{s['id']}").status_code == 403
    client.role = "admin"
    assert client.delete(f"/api/systems/{s['id']}").status_code == 200
    assert client.get(f"/api/systems/{s['id']}").status_code == 404


def test_cross_site_and_headers(client):
    r = client.post("/api/systems", json={"values": {"name": "x"}}, headers={"sec-fetch-site": "cross-site"})
    assert r.status_code == 403
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]
    assert client.get("/docs").status_code == 404


def test_every_data_route_needs_login(client):
    main.app.dependency_overrides.clear()
    for method, path in [("GET", "/api/me"), ("GET", "/api/systems"), ("POST", "/api/systems"), ("GET", "/api/systems/x"), ("PUT", "/api/systems/x"),
                         ("DELETE", "/api/systems/x"), ("POST", "/api/systems/x/review"), ("PUT", "/api/systems/x/chapters/A1"),
                         ("GET", "/api/systems/x/chapters/A1/versions"), ("POST", "/api/systems/x/datasets"), ("PUT", "/api/systems/x/datasets/y"), ("DELETE", "/api/systems/x/datasets/y"),
                         ("PUT", "/api/systems/x/sboms/y"), ("DELETE", "/api/systems/x/sboms/y"), ("GET", "/api/packages"), ("PUT", "/api/systems/x/assessment"), ("PUT", "/api/systems/x/risks"), ("POST", "/api/systems/x/criteria"), ("POST", "/api/systems/x/criteria/y/confirm"),
                         ("GET", "/api/prompt"), ("PUT", "/api/prompt/art3_1"),
                         ("GET", "/api/export"), ("GET", "/api/systems/x/export"),
                         ("GET", "/api/schema"), ("GET", "/api/release-notes")]:
        assert client.request(method, path).status_code == 401, path
    assert client.get("/healthz").status_code == client.get("/api/info").status_code == 200


@pytest.mark.parametrize("answer,status", [((200, {"name": "Ada", "role": "user"}), 200), ((401, {}), 401), ((500, {}), 503), ((200, {}), 503)])
def test_portal_login(client, monkeypatch, answer, status):
    main.app.dependency_overrides.clear()
    seen = []

    def portal_app(request):
        seen.append(request.headers["cookie"])
        return httpx.Response(answer[0], json=answer[1])

    real = httpx.AsyncClient
    monkeypatch.setattr(portal.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(portal_app), **kw))
    r = client.get("/api/me", headers={"cookie": "fremd=1; portal_session=abc"})
    assert r.status_code == status
    assert seen == ["portal_session=abc"]  # nur das eigene Cookie geht ans Portal


def test_portal_never_mixes_sessions(client, monkeypatch):
    """Alle teilen sich eine Verbindung zum Portal. Setzt es dabei ein neues Cookie, darf das nicht bei der nächsten Person landen."""
    main.app.dependency_overrides.clear()
    seen, made, real = [], [], httpx.AsyncClient

    def portal_app(request):
        seen.append(request.headers["cookie"])
        return httpx.Response(200, json={"name": "Ada", "role": "user"}, headers={"set-cookie": "portal_session=neu; Path=/"})
    monkeypatch.setattr(portal.httpx, "AsyncClient", lambda **kw: made.append(1) or real(transport=httpx.MockTransport(portal_app), **kw))
    for token in "abc":
        client.cookies.clear()
        assert client.get("/api/me", headers={"cookie": f"portal_session={token}"}).status_code == 200
    assert seen == [f"portal_session={t}" for t in "abc"] and len(made) == 1


def test_known_person_costs_no_write(client, monkeypatch):
    client.get("/api/me")
    monkeypatch.setattr(access.store, "writing", lambda: pytest.fail("Ein Seitenaufruf darf nichts schreiben"))
    assert client.get("/api/me").status_code == 200


def test_local_user_only_on_localhost(client, monkeypatch):
    main.app.dependency_overrides.clear()
    monkeypatch.setattr(config, "LOCAL_USER", "lokal")
    assert client.get("/api/me").status_code == 403
    assert TestClient(main.app, base_url="http://localhost").get("/api/me").json()["admin"] is True


def test_risk_catalog_matches_the_wiki():
    assert [len(c["risks"]) for c in risks.FIXED] == [4, 3, 3, 4, 3, 4]
    assert [r["id"] for c in risks.FIXED for r in c["risks"]] == [f"{k}-{n:02d}" for k, count in (("LR", 4), ("EC", 3), ("SO", 3), ("ET", 4), ("IC", 3), ("TD", 4)) for n in range(1, count + 1)]


def test_risks_are_open_until_checked_and_reported(client):
    assert all(s["risks"] == {"applies": [], "ratings": {}, "done": 0, "total": 21} for s in client.get("/api/systems").json())
    s = new(client)
    url = f"/api/systems/{s['id']}/risks"
    checks = {"TD-03": {"state": "ja", "note": "=1+1"}, "LR-02": {"state": "nein"}, "SO-01": {"note": "klären"}, "SO-02": {}}
    saved = client.put(url, json={"revision": 0, "checks": checks}).json()
    assert saved["risks"] == {"applies": ["TD-03"], "ratings": {"TD-03": {}}, "done": 2, "total": 21}
    assert set(saved["risk_check"]["entries"]) == {"TD-03", "LR-02", "SO-01"}
    assert "TD-03 offen zu ja" in saved["history"][0]["detail"]
    assert client.put(url, json={"revision": 0, "checks": {}}).status_code == 409
    for bad in ({"XX-01": {"state": "ja"}}, {"TD-01": {"state": "vielleicht"}}, {"TD-01": {"note": "x" * 2001}}):
        assert client.put(url, json={"revision": 1, "checks": bad}).status_code == 400
    assert "- TD-03 Unforeseen behavior: trifft zu (=1+1)" in client.get(f"/api/systems/{s['id']}/export").text
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["Risiken"]
    row = next(r for r in sheet.iter_rows(values_only=True) if r[0] == "TD-03")
    assert sheet.max_row == 22 and row[-1] == "trifft zu (=1+1)" and row[5] == "offen"


@pytest.mark.parametrize("states,expected", [(["erfuellt"] * 6, "ja"), (["erfuellt"] * 5 + ["nicht"], "nein"), (["erfuellt"] * 5 + [""], ""), (["", "nicht", "", "", "", ""], "nein")])
def test_result_follows_from_the_mandatory_criteria(client, states, expected):
    s = new(client, art3_7="nicht", **dict(zip(criteria.REQUIRED, states)))
    assert s["values"]["eu_ai"] == expected
    # Ein mitgeschickter Wert zählt nicht
    assert client.put(f"/api/systems/{s['id']}", json={"revision": 1, "values": {**s["values"], "eu_ai": "ja", "goal": "x"}}).json()["values"]["eu_ai"] == expected


REAL_CLIENT = httpx.AsyncClient


class FakeLLM:
    """Ersetzt den KI-Server und merkt sich, was er bekommen hat."""
    def __init__(self, monkeypatch, status=200, content=None, error=None):
        self.requests = []

        def handle(request):
            self.requests.append(request)
            if error:
                raise error
            body = json.loads(request.content)
            ids = [i for i in criteria.IDS if f"- {i}:" in body["messages"][0]["content"]]
            answer = {i: {"ergebnis": "erfüllt", "begruendung": f"Grund {i}"} for i in ids}
            text = content if content is not None else f"```json\n{json.dumps(answer, ensure_ascii=False)}\n```"
            return httpx.Response(status, json={"choices": [{"message": {"content": text}}]})

        monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handle), timeout=kw["timeout"]))
        monkeypatch.setattr(config, "LLM_BASE_URL", "http://ki.test/v1")

    def body(self, n=-1):
        return json.loads(self.requests[n].content)


def generate(client, s, ids=None):
    return client.post(f"/api/systems/{s['id']}/criteria", json={"revision": s["revision"], "criteria": ids})


def test_generated_from_fields_6_to_8_only(client, monkeypatch):
    fake = FakeLLM(monkeypatch)
    s = new(client, name="Geheimname", domain="Bereich6", goal="Ziel7", capability="Fähigkeit8", misuse="Feld10", provider="Feld2")
    s = generate(client, s).json()
    sent = json.dumps(fake.body(), ensure_ascii=False)
    assert all(x in sent for x in ("Bereich6", "Ziel7", "Fähigkeit8")) and not any(x in sent for x in ("Geheimname", "Feld10", "Feld2"))
    assert s["values"]["eu_ai"] == "ja" and s["values"]["art3_4_reason"] == "Grund art3_4"
    assert {o["origin"] for o in s["criteria"]["origins"].values()} == {"ki"} and s["history"][0]["action"] == "Von KI erzeugt"


def test_manual_change_becomes_human_control_and_is_not_overwritten(client, monkeypatch):
    fake = FakeLLM(monkeypatch)
    s = generate(client, new(client, goal="Ziel")).json()
    url = f"/api/systems/{s['id']}"
    s = client.put(url, json={"revision": s["revision"], "values": {**s["values"], "art3_2_reason": "Von mir"}}).json()
    origin = {i: o["origin"] for i, o in s["criteria"]["origins"].items()}
    assert origin["art3_2"] == "mensch" and origin["art3_1"] == "ki"
    s = client.post(f"{url}/criteria/art3_1/confirm", json={"revision": s["revision"]}).json()
    assert s["criteria"]["origins"]["art3_1"]["origin"] == "mensch" and s["criteria"]["origins"]["art3_1"]["user"] == "Test"
    s = generate(client, s).json()
    assert s["values"]["art3_2_reason"] == "Von mir" and not any("- art3_2:" in fake.body(n)["messages"][0]["content"] for n in range(7, len(fake.requests)))
    s = generate(client, s, ["art3_2"]).json()      # ausdrücklich neu erzeugt: wieder KI-generiert
    assert s["values"]["art3_2_reason"] == "Grund art3_2" and s["criteria"]["origins"]["art3_2"]["origin"] == "ki"


def test_changed_purpose_marks_texts_as_stale(client, monkeypatch):
    FakeLLM(monkeypatch)
    s = generate(client, new(client, goal="Ziel")).json()
    assert not any(o["stale"] for o in s["criteria"]["origins"].values())
    s = client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": {**s["values"], "goal": "Neu"}}).json()
    assert all(o["stale"] and o["origin"] == "ki" for o in s["criteria"]["origins"].values())


@pytest.mark.parametrize("content", ["kein JSON", "{}", '{"art3_1": {"ergebnis": "vielleicht", "begruendung": "x"}}', "[1]"])
def test_unusable_answer_changes_nothing(client, monkeypatch, content):
    FakeLLM(monkeypatch, content=content)
    s = new(client, goal="Ziel")
    r = generate(client, s)
    assert r.status_code == 502 and "Format" in r.json()["detail"]
    assert client.get(f"/api/systems/{s['id']}").json()["revision"] == 1


def test_generation_errors_are_readable(client, monkeypatch):
    s = new(client, goal="Ziel")
    assert "kein Sprachmodell" in generate(client, s).json()["detail"]
    FakeLLM(monkeypatch, status=401)
    assert "API-Schlüssel" in generate(client, s).json()["detail"]
    FakeLLM(monkeypatch, error=httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED]"))
    assert "LLM_CA_FILE" in generate(client, s).json()["detail"]
    assert generate(client, new(client)).status_code == 400                    # Felder 6 bis 8 leer
    assert generate(client, {**s, "revision": 9}).status_code == 409
    monkeypatch.setattr(config, "LLM_CA_FILE", "/gibt/es/nicht")
    assert "LLM_CA_FILE" in generate(client, s).json()["detail"]


def test_risk_level_falls_away_when_ai_finds_no_ai_system(client, monkeypatch):
    s = new(client, goal="Ziel", risk="minimal")
    answer = {i: {"ergebnis": "nicht erfüllt", "begruendung": "x"} for i in criteria.IDS}
    FakeLLM(monkeypatch, content=json.dumps(answer))
    s = generate(client, s).json()
    assert s["values"]["eu_ai"] == "nein" and s["values"]["risk"] == "" and "entfällt" in s["history"][0]["detail"]


def test_every_criterion_has_its_own_prompt(client, monkeypatch):
    check = client.get("/api/prompt").json()["checks"][0]
    assert [p["key"] for p in check["parts"]] == criteria.IDS and len({p["text"] for p in check["parts"]}) == 7
    assert all(p["version"] == 0 and p["text"] == p["default"] and p["key"] in p["fixed"] for p in check["parts"])
    assert client.put("/api/prompt/art3", json={"version": 0, "text": "Mein Rahmen"}).status_code == 200
    saved = client.put("/api/prompt/art3_2", json={"version": 0, "text": "Meine Autonomie"}).json()["checks"][0]["parts"][1]
    assert saved["version"] == 1 and saved["user"] == "Test"
    assert client.put("/api/prompt/art3_2", json={"version": 0, "text": "Zu spät"}).status_code == 409
    assert client.put("/api/prompt/art3_2", json={"version": 1, "text": " "}).status_code == 400
    assert client.put("/api/prompt/gibtsnicht", json={"version": 0, "text": "x"}).status_code == 404
    fake = FakeLLM(monkeypatch)
    detail = generate(client, new(client, goal="Ziel")).json()["history"][0]["detail"]
    assert "Autonomer Betrieb (Prompt Version 1)" in detail and "Ziele (Prompt Version 0)" in detail and "gemeinsamer Teil Version 1" in detail
    sent = [fake.body(n)["messages"][0]["content"] for n in range(len(fake.requests))]
    assert len(sent) == 7 and all(s.startswith("Mein Rahmen") for s in sent)
    assert sum("Meine Autonomie" in s for s in sent) == 1 and all(sum(f"- {i}:" in s for i in criteria.IDS) == 1 for s in sent)
    assert client.put("/api/prompt/art3_2", json={"version": 1, "text": saved["default"]}).json()["checks"][0]["parts"][1]["version"] == 2
    client.role = "user"
    assert client.get("/api/prompt").status_code == client.put("/api/prompt/art3_2", json={"version": 2, "text": "x"}).status_code == 403


@pytest.mark.parametrize("own", [True, False])
def test_earlier_prompt_is_kept(client, own, monkeypatch):
    old = "Mein alter Prompt" if own else "Mitgelieferter alter Prompt"
    if not own:
        monkeypatch.setattr(prompts, "OLD_DEFAULT", hashlib.sha256(old.encode()).hexdigest())
    with store.writing() as db:
        db.execute("DELETE FROM seeded WHERE key = 'prompt-je-merkmal'")
        db.executemany("INSERT INTO prompts VALUES (?, ?, 'Lilian', '2026-12-30T10:00:00+00:00')", [(1, "Erster"), (2, old)])
    inventory.init()
    inventory.init()
    common = client.get("/api/prompt").json()["checks"][0]["common"]
    assert (common["text"], common["version"], common["user"]) == ((old, 2, "Lilian") if own else (criteria.COMMON_PROMPT, 3, "Update"))
    assert [v["text"] for v in common["versions"]][-2:] == [old, "Erster"]


def test_criteria_in_exports(client):
    s = client.get("/api/systems").json()[0]
    text = client.get(f"/api/systems/{s['id']}/export").text
    assert "4. Ableitung aus den Eingaben: Erfüllt." in text and "[KI-generiert]" in text and "Alle sechs Pflichtmerkmale" in text
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["Art. 3 Nr. 1 KI-VO"]
    assert sheet.max_row == 1 + 12 * 7


def test_last_change_covers_everything_about_an_application(client):
    s = new(client)
    with store.connect() as db:
        db.execute("UPDATE audit SET at = '2020-01-01T00:00:00+00:00'")
    client.put(f"/api/systems/{s['id']}/chapters/A3", json={"version": 0, "text": "x"})
    changed = {x["id"]: x["changed_at"] for x in client.get("/api/systems").json()}
    assert changed.pop(s["id"]) > "2026" and set(changed.values()) == {"2020-01-01T00:00:00+00:00"}


def test_bought_systems_do_not_count_as_own_gaps(client):
    systems = {s["values"]["name"]: s for s in client.get("/api/systems").json()}
    assert [n for n, s in systems.items() if s["values"]["sourcing"] != "eigen"] == APPS[-2:]
    assert "vom Anbieter nicht bereitgestellt" in client.get(f"/api/systems/{systems['Microsoft Copilot Chat']['id']}/export").text
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content)).active
    assert "vom Anbieter nicht bereitgestellt" in [c.value for c in sheet[12]] and "vom Anbieter nicht bereitgestellt" not in [c.value for c in sheet[2]]


def test_entries_from_before_a_new_field_still_work(client):
    s = client.post("/api/systems", json={"values": {"name": "Alt"}}).json()
    with store.connect() as db:
        for row in db.execute("SELECT id, data FROM systems").fetchall():
            db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({k: v for k, v in json.loads(row["data"]).items() if k != "sourcing"}), row["id"]))
    inventory.init()
    sourcing = {x["values"]["name"]: x["values"]["sourcing"] for x in client.get("/api/systems").json()}
    assert sourcing["docsi-F14"] == "eigen" and sourcing["Alt"] == "" and client.get(f"/api/systems/{s['id']}").status_code == 200


# ---------- Additional Risks und Risikomatrix ----------
RISK = {"title": "Lieferstopp", "category": "Betrieb", "text": "Der Anbieter stellt den Dienst ein.", "source": "Workshop"}


def test_additional_risks_are_maintained_and_only_retired_once_used(client):
    assert client.post("/api/risks", json={**RISK, "title": " "}).status_code == 400
    r = client.post("/api/risks", json=RISK).json()
    risk = r["catalog"][-1]["risks"][0]
    assert risk["id"] == "AR-01" and r["catalog"][-1]["group"] == "additional" and "AR-01" in r["log"][0]["detail"]
    assert client.get("/api/systems").json()[0]["risks"]["total"] == 22
    changed = client.put("/api/risks/AR-01", json={**RISK, "title": "Ausfall", "revision": 1}).json()["catalog"][-1]["risks"][0]
    assert changed["title"] == "Ausfall" and client.put("/api/risks/AR-01", json={**RISK, "revision": 1}).status_code == 409
    for path in ("LR-01", "AR-99"):         # Macro Risks sind nur lesbar
        assert client.put(f"/api/risks/{path}", json={**RISK, "revision": 1}).status_code == 404 and client.delete(f"/api/risks/{path}").status_code == 404
    s = new(client)
    s = client.put(f"/api/systems/{s['id']}/risks", json={"revision": 0, "checks": {"AR-01": {"state": "ja"}}}).json()
    assert client.delete("/api/risks/AR-01").status_code == 409
    client.put("/api/risks/AR-01", json={**RISK, "revision": 2, "retired": True})
    view = client.get(f"/api/systems/{s['id']}").json()["risks"]
    assert view["applies"] == ["AR-01"] and view["total"] == 21 and view["done"] == 0
    url = f"/api/systems/{s['id']}/risks"
    assert client.put(url, json={"revision": 1, "checks": {"AR-01": {"state": "nein"}}}).status_code == 200      # dort noch änderbar
    other = new(client)
    assert client.put(f"/api/systems/{other['id']}/risks", json={"revision": 0, "checks": {"AR-01": {"state": "ja"}}}).status_code == 400
    client.post("/api/risks", json=RISK)
    assert client.delete("/api/risks/AR-02").status_code == 200
    assert client.post("/api/risks", json=RISK).json()["catalog"][-1]["risks"][-1]["id"] == "AR-03"      # Kennungen kommen nie wieder


def test_risk_rating_gives_level_before_and_after_the_measure(client):
    s = new(client)
    url = f"/api/systems/{s['id']}/risks"
    checks = {"TD-01": {"state": "ja", "likelihood": 5, "impact": 4, "likelihood_after": 2, "impact_after": 4}, "TD-02": {"state": "ja", "likelihood": 3},
              "TD-03": {"state": "nein", "likelihood": 5, "impact": 5}}
    saved = client.put(url, json={"revision": 0, "checks": checks}).json()
    assert saved["risks"]["ratings"] == {"TD-01": {"likelihood": 5, "impact": 4, "likelihood_after": 2, "impact_after": 4}, "TD-02": {"likelihood": 3}}
    assert "TD-01 offen zu ja (Wert 20) (nach Maßnahme 8)" in saved["history"][0]["detail"]
    for bad in ({"likelihood": 6}, {"impact": -1}, {"impact_after": 2.5}, {"impact": "x"}):
        assert client.put(url, json={"revision": 1, "checks": {"TD-01": {"state": "ja", **bad}}}).status_code in (400, 422)
    rows = list(load_workbook(io.BytesIO(client.get("/api/export").content))["Risikomatrix"].iter_rows(values_only=True))
    assert rows[1][2:8] == ("TD-01", "Data deficiency / quality", "5 sehr wahrscheinlich", "4 hoch", "20", "Sehr hoch") and rows[1][-1] == "Mittel"
    assert rows[2][6:8] == ("offen", "nicht bewertet")
    assert "- Stufe: Sehr hoch" in client.get(f"/api/systems/{s['id']}/export").text


def test_risk_levels_have_configurable_thresholds(client):
    starts = client.get("/api/schema").json()["risks"]["starts"]
    assert starts == {"revision": 0, "from": [5, 10, 15]} and [risks.level(v, [5, 10, 15]) for v in (4, 5, 9, 10, 14, 15, 25)] == ["niedrig", "mittel", "mittel", "hoch", "hoch", "sehr-hoch", "sehr-hoch"]
    for bad in ([5, 5, 9], [1, 5, 9], [5, 9, 26], [5, 9]):
        assert client.put("/api/risk-levels", json={"revision": 0, "starts": bad}).status_code == 400
    assert client.put("/api/risk-levels", json={"revision": 0, "starts": [4, 8, 16]}).json()["starts"] == {"revision": 1, "from": [4, 8, 16]}
    assert client.put("/api/risk-levels", json={"revision": 0, "starts": [5, 8, 16]}).status_code == 409


def test_update_renews_delivered_sboms_but_keeps_own_uploads(client):
    system = next(s for s in client.get("/api/systems").json() if s["values"]["name"] == "quackflow-F14")
    own = json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"type": "library", "name": "eigenes", "version": "1", "purl": "pkg:pypi/eigenes@1"}]}).encode()
    client.put(f"/api/systems/{system['id']}/sboms/extractor.cdx.json", content=own)
    with store.writing() as db:
        old = db.execute("SELECT id FROM sboms WHERE system_id = ? AND name = 'app.cdx.json'", (system["id"],)).fetchone()["id"]
        db.execute("UPDATE sboms SET note = 'alter Stand' WHERE id = ?", (old,))
        db.execute("DELETE FROM components WHERE sbom_id = ? AND name <> 'starlette'", (old,))
    inventory.init()
    now = client.get(f"/api/systems/{system['id']}").json()
    sizes = {b["name"]: b["components"] for b in now["sboms"]}
    assert sizes["app.cdx.json"] > 20 and sizes["extractor.cdx.json"] == 1
    inventory.init()        # beim nächsten Start ändert sich nichts mehr
    assert [h["action"] for h in client.get(f"/api/systems/{system['id']}").json()["history"]].count("SBOM erneuert") == 1


def test_prototype_banner_can_be_switched_off(client, monkeypatch):
    assert client.get("/api/info").json()["prototype"] is True and "DIES IST EIN PROTOTYP UND KEINE VOLLWERTIGE ANWENDUNG." in client.get("/").text
    monkeypatch.setattr(config, "PROTOTYPE_BANNER", False)
    assert client.get("/api/info").json()["prototype"] is False
