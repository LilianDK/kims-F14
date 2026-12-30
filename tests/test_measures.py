"""Maßnahmen als eigene Einträge, Ursachen von Risiken und die Übernahme alter Datenbanken"""
import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import main
import ontology
from test_access import act, rights, world  # noqa: F401

MEASURE = {"title": "Vier-Augen-Prüfung", "responsible": "Kim Muster", "due": "2020-01-31", "risks": ["TD-01", "TD-03"]}


def first(client):
    return client.get(f"/api/systems/{client.get('/api/systems').json()[0]['id']}").json()


def test_measure_is_created_changed_and_deleted(client):
    s = first(client)
    url = f"/api/systems/{s['id']}/measures"
    r = client.post(url, json=MEASURE)
    assert r.status_code == 201
    m = r.json()["measures"][0]
    assert (m["number"], m["state"], m["risks"], m["user"]) == ("M-001", "offen", ["TD-01", "TD-03"], "Test")
    assert r.json()["history"][0]["action"] == "Maßnahme angelegt"
    changed = client.put(f"{url}/{m['id']}", json={**MEASURE, "revision": 1, "state": "umgesetzt", "requirements": ["iso:A.5.1"]}).json()
    assert changed["measures"][0]["requirements"] == ["iso:A.5.1"] and "Stand, Vorgaben" in changed["history"][0]["detail"]
    assert client.put(f"{url}/{m['id']}", json={**MEASURE, "revision": 1}).status_code == 409
    book = load_workbook(io.BytesIO(client.get("/api/export").content))
    row = list(book["Maßnahmen"].iter_rows(values_only=True))[1]
    assert row[1] == "Vier-Augen-Prüfung" and row[-3:] == ("31.01.2020", "umgesetzt", "nein")
    assert client.delete(f"{url}/{m['id']}").json()["measures"] == []
    assert client.post(url, json=MEASURE).json()["measures"][0]["number"] == "M-002"       # Nummern kommen nie wieder


@pytest.mark.parametrize("bad", [{"title": " "}, {"due": "31.01.2020"}, {"due": "2020-02-31"}, {"state": "x"}, {"risks": ["XX-01"]}, {"risks": []}, {"requirements": ["x"]}, {"title": "x" * 201}])
def test_wrong_entries_are_rejected(client, bad):
    assert client.post(f"/api/systems/{first(client)['id']}/measures", json={**MEASURE, **bad}).status_code == 400


def test_measures_follow_the_rights_on_risks_and_standards(client, world):  # noqa: F811
    url = f"/api/systems/{world[0]}/measures"
    m = client.post(url, json={**MEASURE, "requirements": ["iso:A.5.1"]}).json()["measures"][0]
    client.post(f"/api/systems/{world[1]}/measures", json=MEASURE)
    rights(client, "architect", area__standards="")
    act(client, "architect")
    seen = client.get(f"/api/systems/{world[0]}").json()["measures"]
    assert seen[0]["title"] == MEASURE["title"] and seen[0]["requirements"] == []
    assert client.put(f"{url}/{m['id']}", json={**MEASURE, "revision": 1}).status_code == 403
    rights(client, "risk-manager", area__standards="")
    act(client, "risk-manager")
    assert client.put(f"{url}/{m['id']}", json={**MEASURE, "revision": 1, "requirements": []}).status_code == 403
    assert client.put(f"{url}/{m['id']}", json={**MEASURE, "revision": 1, "title": "Neu"}).status_code == 200
    act(client, "admin")
    assert client.get(f"/api/systems/{world[0]}").json()["measures"][0]["requirements"] == ["iso:A.5.1"]      # Verborgenes bleibt
    act(client, "business-owner")
    assert client.post(f"/api/systems/{world[1]}/measures", json=MEASURE).status_code == 404
    act(client, "guest")
    assert "measures" not in client.get(f"/api/systems/{world[0]}").json()


def test_causes_come_from_the_application_and_follow_the_rights(client, world):  # noqa: F811
    url = f"/api/systems/{world[0]}"
    refs = [c["ref"] for c in client.get(f"{url}/causes").json()]
    package, dataset = "package:pypi/geheimpaket", next(r for r in refs if r.startswith("dataset:"))
    assert package in refs
    checks = {"TD-01": {"state": "ja", "causes": [package, dataset]}}
    saved = client.put(f"{url}/risks", json={"revision": 0, "checks": checks}).json()["risk_check"]
    assert saved["causes"][package] == "Python geheimpaket" and "Datengeheim" in saved["causes"][dataset]
    assert client.put(f"{url}/risks", json={"revision": 1, "checks": {"TD-01": {"state": "ja", "causes": ["package:pypi/gibtsnicht"]}}}).status_code == 400
    rights(client, "risk-manager", area__sbom="")
    act(client, "risk-manager")
    seen = client.get(url).json()["risk_check"]
    assert seen["entries"]["TD-01"]["causes"] == [dataset] and "geheimpaket" not in str(seen)
    assert "geheimpaket" not in client.get(f"{url}/causes").text
    r = client.put(f"{url}/risks", json={"revision": 1, "checks": {"TD-01": {"state": "ja", "causes": [package]}}})
    assert r.status_code == 200
    current = client.get(url).json()["risk_check"]["revision"]
    assert client.put(f"{url}/risks", json={"revision": current, "checks": {"TD-01": {"state": "ja", "note": "neu", "causes": []}}}).status_code == 200
    act(client, "admin")
    assert client.get(url).json()["risk_check"]["entries"]["TD-01"]["causes"] == [package]      # Verborgenes bleibt


def test_old_measure_texts_become_entries_without_loss(client, tmp_path):
    s = first(client)
    long = "Zeile eins\n" + "sehr langer Text " * 30
    old = {"TD-01": {"state": "ja", "note": "n", "likelihood": 4, "impact": 4, "measure": "Stichproben", "likelihood_after": 2},
           "TD-02": {"state": "ja", "note": "", "measure": "Stichproben"}, "TD-03": {"state": "ja", "note": "", "measure": long}, "TD-04": {"state": "nein", "note": "b"}}
    with sqlite3.connect(tmp_path / "kims.db") as db:
        db.execute("INSERT OR REPLACE INTO risk_checks VALUES (?, 3, ?, 'Alt', '2026-01-01T00:00:00+00:00')", (s["id"], json.dumps(old)))
        db.execute("DROP TABLE measures")
    for _ in range(2):      # der zweite Start ändert nichts mehr
        with TestClient(main.app) as again:
            now = again.get(f"/api/systems/{s['id']}").json()
    assert [(m["title"], m["risks"], m["state"], m["responsible"]) for m in now["measures"][:1]] == [("Stichproben", ["TD-01", "TD-02"], "offen", "")]
    assert len(now["measures"]) == 2 and now["measures"][1]["description"] == long and len(now["measures"][1]["title"]) <= 200
    assert now["risk_check"]["entries"] == {k: {x: v for x, v in c.items() if x != "measure"} for k, c in old.items()}


def test_every_relation_connects_known_objects_and_has_a_name(client):
    data = client.get("/api/model").json()
    objects = {o["id"] for o in data["objects"]}
    assert all(r["from"] in objects and r["to"] in objects and r["label"] for r in data["relations"])
    assert {(r["from"], r["to"]) for r in data["relations"]} == {r[:2] for r in ontology.RELATIONS}
    assert len({(o["column"], o["row"]) for o in data["objects"]}) == len(data["objects"])       # kein Kasten auf einem anderen
