"""Schnittstelle für Testergebnisse: nur mit Schlüssel oder Recht, und nachvollziehbar, woher ein Ergebnis kommt."""
import json

import pytest

import config

TOKEN = "k" * 40
RESULT = {"test": "Integrationstest", "state": "bestanden", "date": "2026-12-30", "result": "Alle Fälle liefen durch. Keine Auffälligkeiten."}


@pytest.fixture
def send(client, monkeypatch):
    monkeypatch.setattr(config, "EVALUATION_TOKEN", TOKEN)
    return lambda *results, system="KI-002", token=TOKEN: client.put(f"/api/interface/evaluation/{system}/tests", json={"tests": list(results)}, headers={"Authorization": f"Bearer {token}"})


def tests(client):
    s = client.get("/api/systems").json()[1]
    return s, json.loads(s["values"]["tests"] or "{}")


def test_key_is_required(client, send, monkeypatch):
    assert send(RESULT, token="falsch").status_code == 401
    monkeypatch.setattr(config, "EVALUATION_TOKEN", "")
    assert send(RESULT, token="").status_code == 503 and send(RESULT).status_code == 503
    monkeypatch.setattr(config, "EVALUATION_TOKEN", "kurz")
    assert send(RESULT, token="kurz").status_code == 503
    assert tests(client)[1] == {}


def test_results_keep_their_origin(client, send):
    assert send(RESULT).json()["taken"] == ["Integrationstest"]
    s, now = tests(client)
    assert now == {"w2": {"state": "bestanden", "date": "2026-12-30", "result": RESULT["result"], "origin": "schnittstelle"}}
    # Das Formular schickt immer alle Tests mit. Unveränderte behalten ihre Herkunft, vortäuschen lässt sie sich nicht
    form = {"w2": {k: v for k, v in now["w2"].items() if k != "origin"}, "w1": {"state": "bestanden", "date": "", "result": "", "origin": "schnittstelle"}}
    s = client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": {"tests": json.dumps(form)}}).json()
    now = json.loads(s["values"]["tests"])
    assert now["w2"]["origin"] == "schnittstelle" and "origin" not in now["w1"]
    form["w2"]["result"] = "Von mir geändert"
    s = client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": {"tests": json.dumps(form)}}).json()
    assert "origin" not in json.loads(s["values"]["tests"])["w2"]


def test_newest_result_counts_and_review_survives_a_repetition(client, send):
    send(RESULT, system="emunutes-f14")
    s, _ = tests(client)
    client.post(f"/api/systems/{s['id']}/review", json={"revision": s["revision"]})
    assert send({**RESULT, "date": "2026-12-01", "state": "nicht bestanden"}).json()["older"] == ["Integrationstest"]
    send({**RESULT, "date": "2026-12-31"})
    s, now = tests(client)
    assert s["reviewed"] and now["w2"]["date"] == "2026-12-31"
    send({**RESULT, "date": "2026-12-31", "state": "Nicht bestanden"})
    s, now = tests(client)
    assert not s["reviewed"] and now["w2"]["state"] == "nicht"
    assert [h["user"] for h in client.get(f"/api/systems/{s['id']}").json()["history"] if h["action"] == "Testergebnisse übernommen"] == ["Evaluation (Schnittstelle)"] * 3


@pytest.mark.parametrize("change, word", [({"test": "Quatsch"}, "Möglich sind"), ({"state": "gut"}, "Möglich sind"), ({"date": "31.12.2026"}, "Tests"), ({"result": "x" * 601}, "600")])
def test_wrong_input_is_explained_and_changes_nothing(client, send, change, word):
    r = send(RESULT, {**RESULT, **change})
    assert r.status_code == 400 and word in r.json()["detail"] and tests(client)[1] == {}
    assert send(RESULT, system="KI-999").status_code == 404


def test_people_need_the_right_and_the_system(client):
    ids = [s["id"] for s in client.get("/api/systems").json()]
    client.put("/api/access/people", json={"name": "Dev", "role_id": "developer", "systems": ids[1:2]})
    client.role, client.person = "user", "Dev"
    assert client.put("/api/interface/evaluation/KI-002/tests", json={"tests": [RESULT]}).status_code == 200
    assert client.put("/api/interface/evaluation/KI-001/tests", json={"tests": [RESULT]}).status_code == 404
    client.person = "Gast"
    assert client.put("/api/interface/evaluation/KI-002/tests", json={"tests": [RESULT]}).status_code == 403
