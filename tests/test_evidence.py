"""Nachweise in der Dokumentation: was docsi data über Datensätze meldet, und hochgeladene Berichte zu Evaluation und Performance."""
import io
import json

import openpyxl
import pytest

import config
import inventory
import materials
import reports

TOKEN = "d" * 40
DOC = {"id": "a1", "name": "Testfälle", "role": "test", "version": "3", "profile_filled": 18, "profile_total": 18, "analysis": True, "data_handling": True,
       "url": "https://data.example/#ds/a1", "report_url": "https://data.example/api/datasets/a1/report.pdf", "updated_at": "2026-12-31T19:00:00Z"}
PDF = b"%PDF-1.7 bericht"


@pytest.fixture
def send(client, monkeypatch):
    monkeypatch.setattr(config, "DATASETS_TOKEN", TOKEN)
    return lambda *docs, system="KI-002", token=TOKEN: client.put(f"/api/interface/datasets/{system}", json={"datasets": list(docs)}, headers={"Authorization": f"Bearer {token}"})


def second(client):
    i = client.get("/api/systems").json()[1]["id"]
    return client.get(f"/api/systems/{i}").json()


# ---------- docsi data ----------
def test_key_is_required_and_separate_from_the_evaluation(client, send, monkeypatch):
    assert send(DOC, token="falsch").status_code == 401
    monkeypatch.setattr(config, "EVALUATION_TOKEN", "k" * 40)
    assert send(DOC, token="k" * 40).status_code == 401
    monkeypatch.setattr(config, "DATASETS_TOKEN", "kurz")
    assert send(DOC, token="kurz").status_code == 503 and second(client)["dataset_docs_list"] == []


def test_selection_lists_number_and_name_only(client, send):
    found = client.get("/api/interface/datasets/systems", headers={"Authorization": f"Bearer {TOKEN}"}).json()
    assert len(found) == 12 and found[0] == {"number": "KI-001", "name": "docsi-F14"}


@pytest.mark.parametrize("change, state", [({}, "vorhanden"), ({"data_handling": False}, "vorhanden"), ({"profile_filled": 17}, "begonnen"), ({"analysis": False}, "begonnen")])
def test_when_a_documentation_counts(client, send, change, state):
    assert second(client)["dataset_docs"] == {"state": "fehlt", "complete": 0, "total": 0}
    assert send({**DOC, **change}).json()["state"] == state
    assert client.get("/api/systems").json()[1]["dataset_docs"]["state"] == state == second(client)["dataset_docs"]["state"]


def test_the_whole_state_is_replaced_and_repeating_changes_nothing(client, send):
    send(DOC, {**DOC, "id": "b2", "name": "Training", "role": "training"})
    s = second(client)
    assert {"B1", "B2"} <= set(s["chapters"]) and s["history"][0]["action"] == inventory.DOCS_TAKEN and s["history"][0]["user"] == "docsi data (Schnittstelle)"
    assert send(DOC, {**DOC, "id": "b2", "name": "Training", "role": "training"}).json()["changed"] == 0 and len(second(client)["history"]) == len(s["history"])
    assert send(DOC).json()["changed"] == 1 and [d["id"] for d in second(client)["dataset_docs_list"]] == ["a1"]
    assert send().json()["state"] == "fehlt" and client.get("/api/trail/check").json()["ok"]


@pytest.mark.parametrize("change, word", [({"role": "quatsch"}, "Möglich sind"), ({"profile_filled": 19}, "mehr Angaben"), ({"url": "javascript:alert(1)"}, "Link"), ({"report_url": "https://ich:geheim@data.example/"}, "Zugangsdaten"), ({"name": " "}, "Namen")])
def test_wrong_input_changes_nothing(client, send, change, word):
    r = send(DOC, {**DOC, "id": "b2", **change})
    assert r.status_code == 400 and word in r.json()["detail"] and second(client)["dataset_docs_list"] == []
    assert send(DOC, DOC).status_code == 400 and send(DOC, system="KI-999").status_code == 404


def test_people_need_the_right_and_the_system(client):
    ids = [s["id"] for s in client.get("/api/systems").json()]
    client.put("/api/access/people", json={"name": "Dev", "role_id": "developer", "systems": ids[1:2]})
    client.role, client.person = "user", "Dev"
    assert client.put("/api/interface/datasets/KI-002", json={"datasets": [DOC]}).status_code == 200
    assert client.put("/api/interface/datasets/KI-001", json={"datasets": [DOC]}).status_code == 404
    assert [s["number"] for s in client.get("/api/interface/datasets/systems").json()] == ["KI-002"]
    client.person = "Gast"
    assert client.put("/api/interface/datasets/KI-002", json={"datasets": [DOC]}).status_code == 403
    assert "dataset_docs" not in client.get("/api/systems").json()[1] and client.get(f"/api/systems/{ids[1]}").json()["dataset_docs_list"] == []


def test_exports_name_the_documentation(client, send):
    send(DOC)
    i = second(client)["id"]
    client.put(f"/api/systems/{i}/reports/E/lauf.pdf", content=PDF)
    text = client.get(f"/api/systems/{i}/export").text
    assert "Datensatz-Dokumentation aus docsi data" in text and "Testfälle" in text and "lauf.pdf" in text
    assert client.get(f"/api/systems/{i}/pdf").content.startswith(b"%PDF-")
    rows = list(openpyxl.load_workbook(io.BytesIO(client.get("/api/export").content)).worksheets[0].values)
    column = rows[0].index("Datensatz-Dokumentation")
    assert [r[column] for r in rows[1:4]] == ["fehlt", "vorhanden", "fehlt"]


# ---------- Berichte ----------
def test_reports_belong_to_their_chapter(client):
    i = second(client)["id"]
    s = client.put(f"/api/systems/{i}/reports/E/Lauf 1.pdf", content=PDF).json()
    r = s["reports"][0]
    assert (r["chapter"], r["name"], r["size"]) == ("E", "Lauf 1.pdf", len(PDF)) and "E" in s["chapters"] and "E" in client.get("/api/systems").json()[1]["chapters"]
    found = client.get(f"/api/systems/{i}/reports/{r['id']}")
    assert found.content == PDF and "attachment" in found.headers["content-disposition"]
    other = client.get("/api/systems").json()[0]["id"]
    assert client.get(f"/api/systems/{other}/reports/{r['id']}").status_code == 404
    s = client.delete(f"/api/systems/{i}/reports/{r['id']}").json()
    assert s["reports"] == [] and "E" not in s["chapters"] and s["history"][0]["action"] == inventory.REPORT_REMOVED


@pytest.mark.parametrize("path, content", [("E/a.exe", b"MZ"), ("E/a.png", b"\x89PNG\r\n\x1a\n"), ("E/a.pdf", b"kein pdf"), ("A1/a.pdf", PDF), ("quatsch/a.pdf", PDF)])
def test_reports_are_checked(client, path, content):
    i = second(client)["id"]
    assert client.put(f"/api/systems/{i}/reports/{path}", content=content).status_code == 400 and second(client)["reports"] == []


def test_reports_follow_the_rights_of_the_chapter(client, monkeypatch):
    s = second(client)
    url = f"/api/systems/{s['id']}/reports"
    r = client.put(f"{url}/Z/last.pdf", content=PDF).json()["reports"][0]
    client.put("/api/access/people", json={"name": "Arch", "role_id": "architect", "systems": []})
    client.put("/api/access/people", json={"name": "Audit", "role_id": "auditor", "systems": []})
    client.role, client.person = "user", "Arch"
    assert client.get(f"{url}/{r['id']}").status_code == 200 and client.put(f"{url}/Z/x.pdf", content=PDF).status_code == 403 == client.delete(f"{url}/{r['id']}").status_code
    client.person = "Audit"
    assert client.get(f"{url}/{r['id']}").status_code == 403 == client.get(f"{url}/x").status_code
    found = client.get(f"/api/systems/{s['id']}").json()
    assert found["reports"] == [] and inventory.REPORT_ADDED not in json.dumps(found["history"], ensure_ascii=False)
    client.role, client.person = "admin", "Test"
    monkeypatch.setattr(materials, "MAX_FILE", 5)
    assert client.put(f"{url}/Z/x.pdf", content=PDF).status_code == 413
    assert reports.TYPES.keys() == {"pdf", "docx", "odt", "xlsx", "ods"}
