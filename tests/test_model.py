"""Datenmodell: Felder aus der Verwaltung gelten überall, und Eingaben gehen nie verloren."""
import io
import json

import pytest
from openpyxl import load_workbook

import inventory
import model
import store

FIELD = {"label": "Kostenstelle", "type": "text", "group": "Umsetzung", "rights": {"auditor": "read", "architect": "edit"}}


def field(client, label):
    return next(f for f in client.get("/api/model").json()["fields"] if f["label"] == label)


def put(client, f, **changes):
    return client.put(f"/api/model/fields/{f['key']}", json={k: v for k, v in {**f, **changes}.items() if k not in ("key", "id")})


def system(client, n=0):
    return client.get("/api/systems").json()[n]


def write(client, s, **values):
    return client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": values})


def test_start_fields_exist_once_and_pii_only_where_named(client):
    fields = [f["label"] for f in client.get("/api/model").json()["fields"] if f["object"] == "system"]
    assert fields == ["Abteilung", "Anwendungsgruppe", "KI-Lebenszyklus", "PII möglich", "Informationssicherheitsklasse", "Hosting", "Tests", "Go-live", "End of Life", "Schutzbedarf Vertraulichkeit", "Schutzbedarf Integrität", "Schutzbedarf Verfügbarkeit"]
    marked = {s["values"]["name"]: s["values"]["pii"] for s in client.get("/api/systems").json()}
    assert {n for n, v in marked.items() if v == "ja"} == {"firefly-ARC", "emunutes-F14", "leaper-ARC"} and set(marked.values()) == {"", "ja"}
    assert all(s["values"][k] == "" for s in client.get("/api/systems").json() for k in ("lifecycle", "hosting", "security_class", "department", "go_live"))


def test_start_rights(client):
    rights = {r["id"]: r["rights"] for r in client.get("/api/access").json()["roles"]}
    assert {i for i, r in rights.items() if r.get("field.tests") == "edit"} == {"business-owner", "risk-manager", "developer"}
    assert not any(f"field.{f['key']}" in rights["guest"] for f in client.get("/api/model").json()["fields"])


def test_groups_follow_the_names(client):
    groups = {s["values"]["name"]: s["values"]["family"] for s in client.get("/api/systems").json()}
    assert all(g == ("w1" if n.endswith("-F14") else "w2" if n.endswith("-ARC") else "") for n, g in groups.items())


def test_new_field_appears_in_form_rights_and_exports(client):
    model = client.post("/api/model/fields", json=FIELD).json()
    key = next(f["key"] for f in model["fields"] if f["label"] == "Kostenstelle")
    assert "Kostenstelle" in [a["label"] for a in next(o for o in model["objects"] if o["id"] == "system")["attributes"]]
    assert write(client, system(client), **{key: "4711"}).json()["values"][key] == "4711"
    assert key in [f["key"] for f in client.get("/api/schema").json()["fields"]]
    rights = {r["id"]: r["rights"].get(f"field.{key}", "") for r in client.get("/api/access").json()["roles"]}
    assert (rights["auditor"], rights["architect"], rights["guest"]) == ("read", "edit", "")
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content)).worksheets[0]
    column = next(c for c in sheet.iter_cols(values_only=True) if c[0] == "Kostenstelle")
    assert column[1] == "4711"
    client.role, client.person = "user", "Gast"
    assert key not in system(client)["values"] and write(client, system(client), **{key: "x"}).status_code == 403


def test_only_defined_fields_are_accepted(client):
    assert write(client, system(client), kostenstelle="1").status_code == 400
    client.role = "user"
    assert client.get("/api/model").status_code == 403


def test_retired_field_keeps_values_and_rights(client):
    s = system(client)
    write(client, s, lifecycle="w3")
    f = field(client, "KI-Lebenszyklus")
    assert put(client, f, retired=True).status_code == 200
    s = system(client)
    assert client.get("/api/schema").status_code == 200        # Beispielfragen des Chats nutzen dieses Feld
    assert "lifecycle" not in s["values"] and write(client, s, version="9").status_code == 200
    role = next(r for r in client.get("/api/access").json()["roles"] if r["id"] == "auditor")
    assert client.put("/api/access/roles/auditor", json={k: role[k] for k in ("revision", "name", "scope", "rights")}).status_code == 200
    assert put(client, field(client, "KI-Lebenszyklus"), retired=False).status_code == 200
    assert system(client)["values"]["lifecycle"] == "w3"
    assert next(r for r in client.get("/api/access").json()["roles"] if r["id"] == "auditor")["rights"]["field.lifecycle"] == "read"


def test_withdrawn_field_is_retired_once_and_keeps_its_values(client):
    """Datenbank von vor 0.29.0: „Status“ gibt es noch, mit einem eigenen Wert, und eine Anwendung nutzt ihn."""
    old = model._start("status", "Status", "choice", "Allgemein", options=model._values("Beantragt", "03-TEST-1"), filter_=True)
    i = system(client)["id"]
    with store.writing() as db:
        model.insert(db, old)
        values = json.loads(db.execute("SELECT data FROM systems WHERE id = ?", (i,)).fetchone()["data"])
        db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**values, "status": "w2"}), i))
        db.execute("DELETE FROM seeded WHERE key = 'withdrawn:status'")
    inventory.init()
    f = field(client, "Status")
    assert f["retired"] and f["id"] == "F-005" and [o["label"] for o in f["options"]] == ["Beantragt", "03-TEST-1"]
    assert "status" not in system(client)["values"] and "status" not in [x["key"] for x in client.get("/api/schema").json()["fields"]]
    assert write(client, system(client), version="9").status_code == 200
    assert put(client, f, retired=False).status_code == 200
    inventory.init()
    assert not field(client, "Status")["retired"] and system(client)["values"]["status"] == "w2"


def test_two_phases_are_retired_once_and_stay_where_entered(client):
    """Datenbank von vor 0.29.0: acht Phasen, eine der beiden entfallenen ist schon eingetragen."""
    assert [o["id"] for o in field(client, "KI-Lebenszyklus")["options"]] == ["w1", "w2", "w3", "w4", "w5", "w8"]
    i, last = system(client)["id"], {"id": "w8", "label": "Außerbetriebnahme", "name": "Retirement", "retired": False}
    eight = [*model._values("Konzeption", "Entwurf", "Prüfung", "Bereitstellung", "Betrieb", "Kontinuierliche Validierung", "Neubewertung"), last]
    with store.writing() as db:
        data = json.loads(db.execute("SELECT data FROM model_fields WHERE key = 'lifecycle'").fetchone()["data"])
        db.execute("UPDATE model_fields SET data = ? WHERE key = 'lifecycle'", (json.dumps({**data, "options": eight, "hint": model.OLD_PHASES}),))
        values = json.loads(db.execute("SELECT data FROM systems WHERE id = ?", (i,)).fetchone()["data"])
        db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**values, "lifecycle": "w7"}), i))
        db.execute("DELETE FROM seeded WHERE key = 'withdrawn:lifecycle'")
    inventory.init()
    f = field(client, "KI-Lebenszyklus")
    assert [o["label"] for o in f["options"] if o["retired"]] == ["Kontinuierliche Validierung", "Neubewertung"] and len(f["options"]) == 8 and f["hint"] == model.PHASES
    assert system(client)["values"]["lifecycle"] == "w7" and write(client, system(client), version="9").status_code == 200
    assert put(client, f, options=[{**o, "retired": False} for o in f["options"]]).status_code == 200
    inventory.init()
    assert not any(o["retired"] for o in field(client, "KI-Lebenszyklus")["options"])


def test_values_in_use_can_be_retired_but_not_removed(client):
    f = field(client, "Abteilung")
    f = next(x for x in put(client, f, options=[{"label": "IT", "name": "Informationstechnik"}, {"label": "HR"}]).json()["fields"] if x["key"] == "department")
    it, hr = f["options"]
    s = write(client, system(client), department=f"{hr['id']},{it['id']}").json()
    assert s["values"]["department"] == f"{it['id']},{hr['id']}" and "IT, HR" in client.get(f"/api/systems/{s['id']}/export").text
    write(client, system(client), department=it["id"])
    assert put(client, f, options=[hr]).status_code == 409
    f = next(x for x in put(client, f, options=[{**it, "label": "ITK"}]).json()["fields"] if x["key"] == "department")
    assert f["options"] == [{"id": it["id"], "label": "ITK", "name": "Informationstechnik", "retired": False}]
    assert write(client, system(client), department="HR").status_code == 400
    assert client.delete(f"/api/model/fields/department?revision={f['revision']}").status_code == 409


def test_delete_unused_field_and_conflict(client):
    client.post("/api/model/fields", json=FIELD)
    f = field(client, "Kostenstelle")
    assert put(client, f, hint="neu").status_code == 200
    assert client.delete(f"/api/model/fields/{f['key']}?revision={f['revision']}").status_code == 409
    assert client.delete(f"/api/model/fields/{f['key']}?revision={f['revision'] + 1}").status_code == 200
    assert f["key"] not in system(client)["values"] and f"field.{f['key']}" not in json.dumps(client.get("/api/access").json())


@pytest.mark.parametrize("change", [{"label": ""}, {"label": "a, b"}, {"label": "version"}, {"label": "Hosting"}, {"type": "sql"}, {"group": "x"}, {"rights": {"auditor": "yes"}},
                                    {"type": "choice", "options": [{"label": "A"}, {"label": "a"}]}, {"type": "choice", "options": [{"label": " "}]}])
def test_invalid_definitions(client, change):
    assert client.post("/api/model/fields", json={**FIELD, **change}).status_code == 400
    assert len(client.get("/api/model").json()["fields"]) == len(model.START)


@pytest.mark.parametrize("values,status", [({"go_live": "2026-12-30", "end_of_life": "2030-01-01"}, 200), ({"go_live": "2026-12-30", "end_of_life": "2026-01-01"}, 400),
                                           ({"go_live": "30.12.2026"}, 400), ({"end_of_life": "2026-02-30"}, 400), ({"pii": "vielleicht"}, 400), ({"pii": "nein"}, 200)])
def test_dates_and_flag(client, values, status):
    assert write(client, system(client), **values).status_code == status


def test_number_and_type_stays(client):
    client.post("/api/model/fields", json={**FIELD, "label": "Kosten", "type": "number"})
    f = field(client, "Kosten")
    assert write(client, system(client), **{f["key"]: "3,5"}).json()["values"][f["key"]] == "3.5"
    assert write(client, system(client), **{f["key"]: "viel"}).status_code == 400
    assert put(client, f, type="text").status_code == 400


def test_tests_have_state_date_and_result_per_kind(client):
    value = json.dumps({"w4": {"state": "bestanden", "date": "2026-12-01", "result": " Zwölf Personen. Alle zufrieden. "}, "w2": {"state": "nicht", "date": ""}, "w1": {"state": "", "date": ""}})
    s = write(client, system(client), tests=value).json()
    assert json.loads(s["values"]["tests"]) == {"w2": {"state": "nicht", "date": "", "result": ""}, "w4": {"state": "bestanden", "date": "2026-12-01", "result": "Zwölf Personen. Alle zufrieden."}}
    assert "Integrationstest: nicht bestanden; User Acceptance Test: bestanden (01.12.2026). Zwölf Personen." in client.get(f"/api/systems/{s['id']}/export").text
    f = field(client, "Tests")
    assert put(client, f, options=[o for o in f["options"] if o["id"] != "w2"]).status_code == 409
    for bad in ("x", "[]", "3", '{"w1": 1}', '{"w99": {"state": "bestanden"}}', '{"w1": {"state": "gut"}}', '{"w1": {"state": "", "date": "2026-12-01"}}', '{"w1": {"state": "bestanden", "date": "morgen"}}'):
        assert write(client, system(client), tests=bad).status_code == 400, bad
    assert write(client, system(client), tests="{}").json()["values"]["tests"] == ""


def test_impact_table_names_groups_departments_and_unknown(client):
    model = put(client, field(client, "Abteilung"), options=[{"label": "IT"}]).json()
    it = next(f for f in model["fields"] if f["key"] == "department")["options"][0]["id"]
    s = write(client, system(client), department=it).json()
    r = client.post("/api/packages/export", json={"packages": [["pypi", "fastapi"]]})
    book = load_workbook(io.BytesIO(r.content))
    rows = list(book["Auswirkung"].iter_rows(values_only=True))
    assert rows[0][0] == "Paket" and len(rows) > 5 and {row[0] for row in rows[1:]} == {"fastapi"}
    mine = next(row for row in rows if row[5] == s["values"]["name"])
    assert mine[7:] == ("F14", "IT")
    assert [row[1] for row in book["Nicht prüfbar"].iter_rows(values_only=True)][1:] == ["Microsoft Copilot Studio", "Microsoft Copilot Chat"]
    only = load_workbook(io.BytesIO(client.post("/api/packages/export", json={"packages": [["pypi", "fastapi"]], "apps": [s["id"]]}).content))["Auswirkung"]
    assert only.max_row == 2


def test_every_attribute_has_one_id_that_is_never_reused(client):
    def ids():
        return {a["id"]: (o["id"], a["label"]) for o in client.get("/api/model").json()["objects"] for a in o["attributes"]}
    objects = client.get("/api/model").json()["objects"]
    assert len(ids()) == sum(len(o["attributes"]) for o in objects) and len(set(model.FIXED_IDS.values())) == len(model.FIXED_IDS) < model.OWN_FROM
    before = ids()
    created = client.post("/api/model/fields", json=FIELD).json()
    f = next(f for f in created["fields"] if f["label"] == "Kostenstelle")
    assert f["id"] == "F-500" and ids() == before | {"F-500": ("system", "Kostenstelle")}
    f = next(x for x in put(client, f, label="Kostenträger").json()["fields"] if x["key"] == f["key"])
    assert f["id"] == "F-500"
    assert client.delete(f"/api/model/fields/{f['key']}?revision={f['revision']}").status_code == 200
    assert field_ids(client.post("/api/model/fields", json=FIELD).json(), "Kostenstelle") == "F-501"
    sheet = load_workbook(io.BytesIO(client.get("/api/export").content))["Felder"]
    assert ("F-501", "KI-Anwendung", "Kostenstelle") in [row[:3] for row in sheet.iter_rows(values_only=True)]


def field_ids(data, label):
    return next(f["id"] for f in data["fields"] if f["label"] == label)
