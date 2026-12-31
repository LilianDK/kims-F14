"""Datenkatalog: Einträge über alle Anwendungen, Rechte je Feld und Zuordnung nur zu sichtbaren Anwendungen."""
import io

import pytest
from openpyxl import load_workbook

import datasets

ENTRY = {"name": "Kundenanfragen", "dk_usage": "w1,w2", "dk_pii": "ja", "dk_security": "w3", "dk_location": "s3://intern/anfragen", "dk_owner": "Alex Muster"}


@pytest.fixture
def ids(client):
    return [s["id"] for s in client.get("/api/systems").json()]


def add(client, systems, **values):
    r = client.post("/api/sources", json={"values": {**ENTRY, **values}, "systems": systems})
    assert r.status_code == 201, r.text
    return next(s for s in r.json()["sources"] if s["id"] == r.json()["id"])


def kims(client):
    return next(m for m in client.get("/api/sources/attributes").json() if m["name"] == "KIMS-F14")["objects"]


def act(client, role, systems=()):
    client.role, client.person = "admin", "Test"
    client.put("/api/access/people", json={"name": role, "role_id": role, "systems": list(systems)})
    client.role, client.person = "user", role


def test_entry_is_shared_by_several_systems(client, ids):
    s = add(client, ids[:2])
    assert s["number"] == "DK-001" and s["systems"] == ids[:2] and s["values"]["dk_pii"] == "ja"
    r = client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {"dk_owner": "Kim"}, "systems": ids[1:3]}).json()["sources"][0]
    assert r["revision"] == 2 and r["systems"] == ids[1:3] and r["values"]["name"] == "Kundenanfragen"
    assert [h["action"] for h in r["history"]] == ["Zuordnung zu KI-Anwendungen geändert", "Geändert", "Angelegt"] and r["history"][1]["detail"] == "Verantwortliche Person"
    assert client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {"dk_owner": "x"}}).status_code == 409
    client.delete(f"/api/systems/{ids[1]}")
    assert client.get("/api/sources").json()["sources"][0]["systems"] == ids[2:3]
    assert client.delete(f"/api/sources/{s['id']}").json()["sources"] == []
    assert add(client, [])["number"] == "DK-002"


@pytest.mark.parametrize("change, word", [({"name": " "}, "Name"), ({"dk_location": "https://a:geheim@b/c"}, "Zugangsdaten"), ({"dk_usage": "w99"}, "Verwendung"), ({"quatsch": "x"}, "Unbekannt")])
def test_wrong_input_is_explained(client, change, word):
    r = client.post("/api/sources", json={"values": {**ENTRY, **change}, "systems": []})
    assert r.status_code == 400 and word in r.json()["detail"]


def test_datasets_of_the_systems_are_listed_too(client, ids):
    client.post(f"/api/systems/{ids[0]}/datasets", json={"role": "test", "values": {"dataset_name": "Prüffälle"}})
    found = client.get("/api/sources").json()["datasets"]
    assert [(d["system"], d["role"], d["values"]["dataset_name"]) for d in found] == [(ids[0], "test", "Prüffälle")]


def test_roles_see_and_change_only_what_they_may(client, ids):
    s, other = add(client, ids[:2]), add(client, ids[2:3], name="Fremd")
    act(client, "auditor")
    seen = client.get("/api/sources").json()["sources"]
    assert len(seen) == 2 and "dk_location" not in seen[0]["values"] and "s3://" not in client.get("/api/sources").text
    assert client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {"dk_owner": "x"}}).status_code == 403
    act(client, "developer", ids[:1])
    seen = client.get("/api/sources").json()["sources"]
    assert [x["systems"] for x in seen] == [ids[:1]] and seen[0]["values"]["dk_location"]
    assert client.put(f"/api/sources/{other['id']}", json={"revision": 1, "values": {"dk_owner": "x"}}).status_code == 404
    assert client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {}, "systems": [ids[2]]}).status_code == 404
    assert client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {}, "systems": []}).status_code == 400
    assert client.post("/api/sources", json={"values": ENTRY}).status_code == 400
    assert client.delete(f"/api/sources/{s['id']}").status_code == 409
    assert client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {"dk_owner": "Neu"}, "systems": ids[:1]}).status_code == 200
    client.role, client.person = "admin", "Test"
    assert client.get("/api/sources").json()["sources"][0]["systems"] == ids[:2]       # die fremde Zuordnung bleibt
    act(client, "guest")
    assert client.get("/api/sources").status_code == 403 and client.get("/api/schema").json()["source_fields"] == []


def test_own_fields_and_shared_values(client, ids):
    model = client.get("/api/model").json()
    department = next(f for f in model["fields"] if f["key"] == "department")
    sent = {k: department[k] for k in ("label", "type", "hint", "group", "column", "filter", "optional", "revision", "retired")}
    assert client.put("/api/model/fields/department", json={**sent, "options": [{"label": "HR"}]}).status_code == 200
    s = add(client, ids[:1], dk_department="w1")
    r = client.put("/api/model/fields/department", json={**sent, "revision": 2, "options": []})
    assert r.status_code == 409 and "Kundenanfragen" in r.json()["detail"]
    assert client.delete("/api/model/fields/department?revision=2").status_code == 409
    new = {"object": "source", "label": "Lieferant", "type": "text", "group": "Herkunft", "rights": {"auditor": "read"}}
    assert client.post("/api/model/fields", json={**new, "group": "Allgemein"}).status_code == 400
    f = next(f for f in client.post("/api/model/fields", json=new).json()["fields"] if f["label"] == "Lieferant")
    assert f["id"] == "F-500" and f["key"] not in client.get("/api/systems").json()[0]["values"]
    r = client.put(f"/api/sources/{s['id']}", json={"revision": 1, "values": {f["key"]: "Muster GmbH"}})
    assert r.json()["sources"][0]["values"][f["key"]] == "Muster GmbH"
    act(client, "auditor")
    assert client.get("/api/sources").json()["sources"][0]["values"][f["key"]] == "Muster GmbH"
    act(client, "developer", ids[:1])
    assert f["key"] not in client.get("/api/sources").json()["sources"][0]["values"]


def test_excel(client, ids):
    add(client, ids[:2], name="=1+1")
    book = load_workbook(io.BytesIO(client.get("/api/sources/export").content))
    rows = list(book["Datenkatalog"].iter_rows(values_only=True))
    assert rows[1][0] == "DK-001" and rows[1][1] == "=1+1" and book["Datenkatalog"]["B2"].data_type == "s"
    assert "Betriebsdaten, Testdaten" in rows[1] and rows[1][-1].count("KI-") >= 2
    assert ("Eintrag im Datenkatalog", "PII enthalten") in [(r[1], r[3]) for r in book["Alle Attribute"].iter_rows(values_only=True)]
    assert book["Alle Attribute"].max_row > 1900 and ("Microsoft Copilot Chat", "offen") in [r[:2] for r in book["Alle Attribute"].iter_rows(values_only=True)]


def test_attributes_of_kims_come_from_the_model(client):
    objects = {o["id"]: o for o in kims(client)}
    model = {o["id"]: o for o in client.get("/api/model").json()["objects"]}
    assert {i: [a["id"] for a in o["attributes"]] for i, o in objects.items()} == {i: [a["id"] for a in o["attributes"]] for i, o in model.items()}
    names = {(i, a["label"]) for i, o in objects.items() for a in o["attributes"] if a["pii"]}
    assert {("person", "Name"), ("audit", "Von"), ("source", "Verantwortliche Person"), ("system", "Geprüft von und am")} <= names and ("system", "Version") not in names
    client.post("/api/model/fields", json={"label": "Kostenstelle", "type": "text", "group": "Allgemein"})
    assert "Kostenstelle" in [a["label"] for o in kims(client) if o["id"] == "system" for a in o["attributes"]]
    act(client, "auditor")
    labels = [a["label"] for o in kims(client) if o["id"] == "system" for a in o["attributes"]]
    assert "Zweck: Ziel" in labels and "Grundlage der Angaben" not in labels and "Kostenstelle" not in labels


def test_every_attribute_of_the_data_profile_is_in_the_catalogue(client):
    """Jedes Attribut des Datenprofils ist ein Feld im Datenkatalog. Sechs heißen dort anders."""
    other = {"dataset_name": "name", "dataset_description.summary": "dk_description", "dataset_structure.fields": "dk_attributes", "dataset_collection.source": "dk_origin",
             "further_information.licensing_information": "dk_rights"}
    fields = client.get("/api/schema").json()["source_fields"]
    keys, by_label = {f["key"] for f in fields}, {f["label"]: f for f in fields}
    for f in datasets.PROFILE:
        assert other[f["key"]] in keys if f["key"] in other else f"Nr. {f['number']} im Datenprofil" in by_label[f["label"]]["hint"], f["label"]


def test_attributes_of_the_other_systems(client, ids):
    found = {m["name"]: m for m in client.get("/api/sources/attributes").json()}
    assert set(found) == {s["values"]["name"] for s in client.get("/api/systems").json()}
    assert found["Microsoft Copilot Chat"]["objects"] == []          # die Lücke bleibt sichtbar
    release = next(o for o in found["docsi-F14"]["objects"] if o["title"] == "releases")
    assert "translations" in [a["label"] for a in release["attributes"]]      # erst später ergänzte Spalte
    every = [a["id"] for m in found.values() for o in m["objects"] for a in o["attributes"]]
    assert len(set(every)) == len(every) > 1900
    act(client, "developer", ids[:1])
    assert [m["system"] for m in client.get("/api/sources/attributes").json() if m["system"]] == ids[:1]
    act(client, "guest")
    assert client.get("/api/sources/attributes").status_code == 403
