"""Vorgabenkatalog: Einlesen des BSI-Formats, Stand je Anwendung, Rechte und Auswahl nach Schutzbedarf. Alle Texte hier sind erfunden."""
import io
import json

import httpx
import pytest
from openpyxl import load_workbook

import config
import standardfeed
import standards


def control(n, objects="", level="normal-SdT", children=()):
    return {"id": f"_u{n}", "title": f"Titel {n}", "params": [{"id": f"p{n}", "label": "Frist", "values": ["30 Tage"]}],
            "props": [{"name": "alt-identifier", "value": f"u{n}"}, {"name": "label", "value": f"T.{n}"}, {"name": "sec_level", "value": level}, {"name": "confidentiality", "value": "2"}, {"name": "integrity", "value": "0"}, {"name": "availability", "value": "0"}],
            "parts": [{"name": "statement", "props": [{"name": "modal_verb", "value": "SOLLTE"}, {"name": "target_object_categories", "value": objects}], "prose": f"Etwas binnen {{{{ insert: param, p{n} }}}} tun."}, {"name": "guidance", "prose": "Ein Hinweis."}],
            "controls": list(children)}


def catalog(count=120):
    controls = [control(1, "Anwendungen", children=[control(2, "Daten, Netze", "erhöht")]), *(control(n) for n in range(3, count + 1))]
    return {"catalog": {"metadata": {"last-modified": "2026-12-18T06:16:05Z"}, "groups": [{"title": "Thema", "groups": [{"title": "Teil", "controls": controls}]}]}}


MAPPING = {"mapping-collection": {"mappings": [{"maps": [{"sources": [{"id-ref": "8.13"}], "targets": [{"id-ref": "x", "props": [{"name": "alt-identifier", "value": "u1"}]}]}]}]}}


@pytest.fixture
def load(client, monkeypatch):
    def run(content=None, status=200):
        def answer(request):
            return httpx.Response(status, json=MAPPING if "Mappings" in str(request.url) else content or catalog())
        monkeypatch.setattr(standardfeed, "_client", lambda: httpx.Client(transport=httpx.MockTransport(answer)))
        standardfeed.update(force=True)
        return client.get("/api/standards").json()
    return run


def put(client, system, *items):
    return client.put("/api/standards/checks", json={"system": system, "items": [{"revision": 0, **i} for i in items]})


def test_catalog_is_read_with_values_levels_and_links(load, client):
    data = load()
    first, second = data["requirements"][:2]
    assert first["text"] == "Etwas binnen 30 Tage tun." and first["label"] == "T.1" and first["area"] == "app" and first["group"] == "Thema" and first["part"] == "Teil"
    assert second["raised"] and second["objects"] == ["Daten", "Netze"] and data["requirements"][2]["area"] == "org"
    assert first["links"] == ["iso:A.8.13"] and next(r for r in data["requirements"] if r["id"] == "iso:A.8.13")["links"] == ["u1"]
    assert data["feed"]["version"] == "2026-12-18" and client.get("/api/standards/guidance/u1").json()["text"] == "Ein Hinweis."


def test_failed_or_broken_download_keeps_the_old_catalog(load):
    load()
    assert load(status=500)["feed"]["error"] and len(load(catalog(5))["requirements"]) == 120 + len(standards.ISO_ITEMS)


def test_withdrawn_requirement_stays_where_it_is_used(load, client):
    load()
    put(client, "", {"id": "u120", "state": "erfuellt"})
    data = load(catalog(118))
    assert [r["withdrawn"] for r in data["requirements"] if r["id"] in ("u119", "u120")] == [True]


def test_iso_has_own_words_only():
    annex = [r for r in standards.ISO_ITEMS if r["label"].startswith("A.")]
    assert len(annex) == 93 and len({r["id"] for r in standards.ISO_ITEMS}) == len(standards.ISO_ITEMS) and all(r["title"] and not r["text"] for r in standards.ISO_ITEMS)


def test_state_needs_a_reason_and_the_current_revision(client):
    system = client.get("/api/systems").json()[0]["id"]
    i = "iso:A.8.13"
    assert put(client, system, {"id": i, "state": "entfaellt"}).status_code == 400
    assert put(client, system, {"id": "iso:A.8.1", "state": "erfuellt"}, {"id": "quatsch"}).status_code == 404 and system not in client.get("/api/standards").json()["checks"]
    assert put(client, system, {"id": i, "state": "erfuellt", "note": "Sicherung täglich"}).json()[i]["revision"] == 1
    assert put(client, system, {"id": i, "state": "nicht"}).status_code == 409
    assert client.get(f"/api/systems/{system}").json()["history"][0]["detail"] == "A.8.13 erfüllt"
    client.delete(f"/api/systems/{system}")
    assert system not in client.get("/api/standards").json()["checks"]


def test_roles(client):
    ids = [s["id"] for s in client.get("/api/systems").json()]
    put(client, ids[1], {"id": "iso:A.8.13", "state": "erfuellt"})
    for role in ("business-owner", "auditor", "guest"):
        client.put("/api/access/people", json={"name": role, "role_id": role, "systems": ids[:1]})
    client.role, client.person = "user", "business-owner"
    data = client.get("/api/standards").json()
    assert ids[1] not in data["checks"] and not data["org_editable"]
    assert put(client, ids[0], {"id": "iso:A.8.13", "state": "teilweise"}).status_code == 200
    assert put(client, ids[1], {"id": "iso:A.8.13", "state": "nicht", "revision": 1}).status_code == 404
    assert put(client, "", {"id": "iso:A.5.1", "state": "erfuellt"}).status_code == 403
    client.person = "auditor"
    assert client.get("/api/standards").status_code == 200 and put(client, ids[0], {"id": "iso:A.8.15", "state": "erfuellt"}).status_code == 403
    client.person = "guest"
    assert client.get("/api/standards").status_code == 403


def test_raised_requirements_follow_the_protection_need(load, client):
    found = load()["requirements"]
    low, high = {"values": {"protection_c": "w1"}}, {"values": {"protection_c": "w3"}}
    second = next(r for r in found if r["id"] == "u2")
    assert not standards.applies(second, "app", standards.protection([low])) and standards.applies(second, "app", standards.protection([low, high]))
    assert not standards.applies(second, "app", {"a"}) and not standards.applies(second, "org", {"c"})


def test_excel(load, client):
    load()
    system = client.get("/api/systems").json()[0]
    put(client, system["id"], {"id": "u1", "state": "entfaellt", "note": "=kein Bedarf"})
    book = load_workbook(io.BytesIO(client.get(f"/api/standards/export?system={system['id']}").content))
    row = next(r for r in book["Grundschutz++"].iter_rows(values_only=True) if r[0] == "T.1")
    assert row[7:10] == ("ja", "nicht anwendbar", "=kein Bedarf") and row[11] == "A.8.13"
    assert "CC BY-SA 4.0" in json.dumps(list(book["Quellen"].iter_rows(values_only=True)), ensure_ascii=False)


def test_refresh_only_when_switched_on(client, monkeypatch):
    assert client.post("/api/standards/refresh").status_code == 409
    monkeypatch.setattr(config, "STANDARDS_UPDATE", True)
    assert client.post("/api/standards/refresh").status_code == 200
