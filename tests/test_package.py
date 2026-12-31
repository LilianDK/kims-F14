"""Exporte: Datenkatalog als YAML und ODCS, Gesamtpaket mit Dateien und Prüfsummen, Rollen und Rechte als PDF."""
import hashlib
import io
import json
import zipfile

import pytest
import yaml

import package
import store
from test_sources import ENTRY, act, add

BOM = json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"type": "library", "name": "fastapi", "version": "1.0", "purl": "pkg:pypi/fastapi@1.0"}]}).encode()


@pytest.fixture
def ids(client):
    return [s["id"] for s in client.get("/api/systems").json()]


def pack(client, system=""):
    r = client.get("/api/export/package.zip", params={"system": system} if system else {})
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return z, yaml.safe_load(z.read("manifest.yaml")), lambda name: yaml.safe_load(z.read(f"data/{name}.yaml"))["records"]


def upload(client, system):
    r = client.put(f"/api/systems/{system}/sboms/app.cdx.json", content=BOM)
    assert r.status_code == 200, r.text


def test_every_file_is_listed_with_its_checksum(client, ids):
    upload(client, ids[0])
    z, manifest, _ = pack(client)
    assert {f["path"] for f in manifest["files"]} | {"manifest.yaml"} == set(z.namelist())
    assert all(hashlib.sha256(z.read(f["path"])).hexdigest() == f["sha256"] and len(z.read(f["path"])) == f["size"] for f in manifest["files"])
    assert manifest["objects"]["system"] == 12 and all(not n.startswith("/") and ".." not in n for n in z.namelist())


def test_catalogue_names_the_fields_of_the_records(client, ids):
    """Sonst passt das Mapping-Sheet nicht zum Export"""
    add(client, ids[:1])
    upload(client, ids[0])
    client.post(f"/api/systems/{ids[0]}/datasets", json={"role": "test", "values": {"dataset_name": "Prüffälle"}})
    client.post(f"/api/systems/{ids[0]}/measures", json={"title": "Prüfen"})
    client.put(f"/api/systems/{ids[0]}/risks", json={"revision": 0, "checks": {"MR-01": {"state": "ja", "note": "x"}}})
    z, _, records = pack(client)
    objects = next(a for a in yaml.safe_load(z.read("catalog.yaml"))["applications"] if a["name"] == "KIMS-F14")["objects"]
    for o in objects:
        for a in (a for a in o["attributes"] if a["options"] and f"data/{o['id']}.yaml" in z.namelist()):
            found = {str(v) for r in records(o["id"]) for v in (r[a["key"]] if isinstance(r[a["key"]], list) else [r[a["key"]]]) if v != "" and not isinstance(v, dict)}
            assert found <= {str(x["value"]) for x in a["options"]}, (o["id"], a["key"], found)
    checked = 0
    for o in objects:
        if f"data/{o['id']}.yaml" not in z.namelist() or not records(o["id"]):
            continue
        have, named = {k for r in records(o["id"]) for k in r}, {k for a in o["attributes"] for k in a["key"].split(", ")}
        assert named <= have, (o["id"], named - have)
        checked += 1
    assert checked >= 14
    assert records("source")[0]["systems"] == ids[:1] and records("source")[0]["dk_usage"] == ["w1", "w2"]


def test_original_sbom_is_kept_and_older_ones_are_named_as_gaps(client, ids):
    upload(client, ids[0])
    z, manifest, records = pack(client, ids[0])
    kept = next(r for r in records("sbom") if r["file"])
    assert z.read(kept["file"]) == BOM and {g["record"] for g in manifest["gaps"]} == {r["id"] for r in records("sbom") if not r["file"]}


def test_package_of_one_application_holds_nothing_of_the_others(client, ids):
    add(client, ids[:1], name="Meins")
    add(client, ids[1:2], name="Fremd")
    z, manifest, records = pack(client, ids[0])
    assert manifest["scope"]["id"] == ids[0] and [r["id"] for r in records("system")] == ids[:1] and [r["name"] for r in records("source")] == ["Meins"]
    rest = [n for n in z.namelist() if n.startswith("data/")]
    assert not any(i in z.read(n).decode() for i in ids[1:] for n in rest) and "data/person.yaml" not in rest and "data/role.yaml" not in rest
    assert client.get("/api/export/package.zip", params={"system": "gibtsnicht"}).status_code == 404


def test_no_secret_leaves_with_the_package(client, monkeypatch):
    import config
    monkeypatch.setattr(config, "LLM_API_KEY", "sehr-geheimer-schluessel")
    with store.writing() as db:
        db.execute("INSERT INTO ai_drafts (id, system_id, field, data, model, basis, user, at) SELECT 'x', id, 'goal', '{\"api_key\": \"geheim-123\"}', '', '', 'Test', 'x' FROM systems LIMIT 1")
    z, _, _ = pack(client)
    assert not any(b"sehr-geheimer-schluessel" in z.read(n) for n in z.namelist()) and b"geheim-123" not in z.read("data/ai_drafts.yaml")


def test_settings_come_along_without_keys(client, ids):
    r = client.put("/api/settings", json={"values": {"llm_url": "http://modell/v1", "llm_api_key": "eigengeheim", "chat_length": 700}, "revision": client.get("/api/settings").json()["revision"]})
    assert r.status_code == 200, r.text
    z, _, records = pack(client)
    assert {r["key"]: r["value"] for r in records("setting")}["chat_length"] == "700" and not any(b"eigengeheim" in z.read(n) for n in z.namelist())
    assert not [n for n in pack(client, ids[0])[0].namelist() if "setting" in n]


def test_yaml_and_contracts_follow_the_role(client, ids):
    add(client, ids[:1])
    add(client, ids[1:2], name="Fremd")
    act(client, "developer", ids[:1])
    r = client.get("/api/sources/export.yaml")
    found = yaml.safe_load(r.content)
    assert r.status_code == 200 and [e["name"] for e in found["entries"]] == [ENTRY["name"]] and found["format"] == "kims-export"
    contracts = zipfile.ZipFile(io.BytesIO(client.get("/api/sources/export.odcs.zip").content))
    first = yaml.safe_load(contracts.read(contracts.namelist()[0]))
    assert first["apiVersion"] == "v3.1.0" and first["kind"] == "DataContract" and first["schema"][0]["properties"]
    assert client.get("/api/export/package.zip").status_code == 403 and client.get("/api/access/roles.pdf").status_code == 403


def test_every_export_is_in_the_log(client):
    pack(client)
    client.get("/api/sources/export.yaml")
    client.get("/api/access/roles.pdf")
    found = client.get("/api/trail", params={"object": "exports"}).json()["entries"]
    assert len(found) == 3 and all(e["user"] == "Test" for e in found)


def test_roles_pdf_names_people_only_on_request(client, monkeypatch):
    import pdf_roles
    seen = []
    monkeypatch.setattr(pdf_roles.Sheet, "grid", lambda _self, rows, *_a, **_k: seen.append(str(rows)))
    client.put("/api/access/people", json={"name": "Ada Beispiel", "role_id": "auditor", "systems": []})
    r = client.get("/api/access/roles.pdf")
    assert r.content[:4] == b"%PDF" and "Ada Beispiel" not in "".join(seen) and "Exportieren" in "".join(seen)
    client.get("/api/access/roles.pdf", params={"people": True})
    assert "Ada Beispiel" in "".join(seen)


def test_guide_and_mapping_sheet(client):
    for lang in ("de", "en"):
        assert client.get("/api/export/migration.pdf", params={"lang": lang}).content[:4] == b"%PDF"
    assert client.get("/api/export/mapping.ods").content[:2] == b"PK"


def test_yaml_survives_special_text():
    text = {"a": "Zeile 1\nZeile 2", "b": " vorn\n", "c": "x \ny", "d": "ja", "e": "0.10", "f": "\x07", "g": "😀\n„ü“", "h": "2026-01-01", "i": ""}
    assert yaml.safe_load(package.to_yaml(text)) == text
