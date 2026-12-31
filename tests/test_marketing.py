import io
import json
import re
import zipfile
from xml.dom import minidom

import pytest

import config
import inventory
import llm
import marketing
import materials
import slide
import store

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


@pytest.fixture
def first(client):
    return client.get("/api/systems").json()[0]["id"]


def load(client, i):
    return client.get(f"/api/systems/{i}").json()


def part(system, key):
    return next(p for p in system["marketing"]["slide"]["parts"] if p["key"] == key)


def as_role(client, role):
    client.cookies.set("kims_local_role", role)


def test_slide_follows_the_factsheet_until_someone_writes(client, first):
    s = load(client, first)
    situation = part(s, "situation")
    assert situation["origin"] == "factsheet" and situation["text"] == s["values"]["domain"]
    assert [(f["id"], f["used"]) for f in situation["sources"]] == [("F-025", True), ("F-028", False)]
    s = client.put(f"/api/systems/{first}", json={"revision": s["revision"], "values": {"domain": "Neuer Bereich."}}).json()
    assert part(s, "situation")["text"] == "Neuer Bereich."
    url, revision = f"/api/systems/{first}/slide", s["marketing"]["slide"]["revision"]
    s = client.put(url, json={"revision": revision, "texts": {"situation": "Von mir."}}).json()
    assert (part(s, "situation")["origin"], part(s, "situation")["stale"]) == ("mensch", False) and s["history"][0]["action"] == marketing.SLIDE
    assert client.put(url, json={"revision": revision, "texts": {"situation": "Zu spät."}}).status_code == 409
    s = client.put(f"/api/systems/{first}", json={"revision": s["revision"], "values": {"domain": "Wieder anders."}}).json()
    assert part(s, "situation")["text"] == "Von mir." and part(s, "situation")["stale"]
    s = client.put(url, json={"revision": s["marketing"]["slide"]["revision"], "texts": {"situation": ""}}).json()
    assert part(s, "situation")["text"] == "Wieder anders." and part(s, "situation")["origin"] == "factsheet"


def test_long_fields_are_shortened_to_whole_sentences(client, first):
    p = part(load(client, first), "solution")
    assert p["shortened"] and len(p["text"].split()) <= slide.MAX_WORDS and p["text"].endswith(".")
    s = load(client, first)
    r = client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"solution": "Wort " * 81}})
    assert r.status_code == 400 and "81 Wörter" in r.json()["detail"]
    assert client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"quatsch": "x"}}).status_code == 400


def test_suggestion_is_marked_until_confirmed(client, first, monkeypatch):
    sent = []

    async def complete(system, material):
        sent.append((system, material))
        return '{"text": "Vorschlag der KI.", "fragen": ["Wie oft?"]}'
    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://ki.test/v1")
    url, s = f"/api/systems/{first}/slide", load(client, first)
    found = client.post(f"{url}/complication/suggest", json={"notes": "kurz"}).json()
    assert found["text"] == "Vorschlag der KI." and s["values"]["goal"] in sent[0][1] and s["values"]["capability"] not in sent[0][1] and "Complication" in sent[0][0]
    s = client.put(url, json={"revision": s["marketing"]["slide"]["revision"], "texts": {"complication": found["text"]}, "ai": {"complication": found["id"]}}).json()
    p = part(s, "complication")
    assert p["origin"] == "ki" and [f["id"] for f in p["sources"] if f["used"]] == ["F-025", "F-026"]
    s = client.post(f"{url}/complication/confirm", json={"revision": s["marketing"]["slide"]["revision"]}).json()
    p = part(s, "complication")
    assert p["origin"] == "mensch" and p["drafted"] and all(f["used"] for f in p["sources"])
    # Wer den Vorschlag ändert, übernimmt ihn
    s = client.put(url, json={"revision": s["marketing"]["slide"]["revision"], "texts": {"complication": "Anders."}, "ai": {"complication": found["id"]}}).json()
    assert part(s, "complication")["origin"] == "mensch" and not part(s, "complication")["drafted"]


def test_exports_are_valid_and_escape_text(client, first):
    url, s = f"/api/systems/{first}/slide", load(client, first)
    client.put(url, json={"revision": s["marketing"]["slide"]["revision"], "texts": {"situation": "A < B & \"C\"\nzweite Zeile \x0b"}})
    r = client.get(f"{url}.odp")
    file = zipfile.ZipFile(io.BytesIO(r.content))
    assert file.infolist()[0].filename == "mimetype" and file.infolist()[0].compress_type == zipfile.ZIP_STORED
    for name in file.namelist()[1:]:
        minidom.parseString(file.read(name))
    content = file.read("content.xml").decode()
    assert "A &lt; B &amp;" in content and "KI-generiert" in content and "F-026 Zweck: Ziel" in content
    assert client.get(f"{url}.pdf").content.startswith(b"%PDF-") and client.get(f"{url}.pptx").status_code == 404


def test_materials_check_content_not_only_the_name(client, first):
    url = f"/api/systems/{first}/materials"
    assert client.put(f"{url}/bild.png", content=b"<svg onload=alert(1)>").status_code == 400
    assert client.put(f"{url}/bild.svg", content=b"<svg/>").status_code == 400
    s = client.put(f"{url}/bild.png", content=PNG).json()
    m = s["marketing"]["materials"][-1]
    assert (m["kind"], m["title"]) == ("image", "bild")
    r = client.get(f"{url}/{m['id']}/content")
    assert r.content == PNG and r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    s = client.put(f"{url}/{m['id']}/about", json={"title": "Start", "alt": "Startseite", "first": True}).json()
    assert s["marketing"]["materials"][0]["title"] == "Start"
    f = client.put(f"{url}/flyer.pdf", content=b"%PDF-1.7 x").json()["marketing"]["materials"][-1]
    assert "attachment" in client.get(f"{url}/{f['id']}/content").headers["content-disposition"]
    other = client.get("/api/systems").json()[1]["id"]
    assert client.get(f"/api/systems/{other}/materials/{m['id']}/content").status_code == 404
    s = client.delete(f"{url}/{m['id']}").json()
    assert all(x["id"] != m["id"] for x in s["marketing"]["materials"]) and s["history"][0]["action"] == marketing.REMOVED


@pytest.mark.parametrize("url,status", [("https://example.org/a", 201), ("javascript:alert(1)", 400), ("https://ich:geheim@example.org/", 400), ("//example.org", 400)])
def test_links(client, first, url, status):
    assert client.post(f"/api/systems/{first}/links", json={"title": "Seite", "url": url}).status_code == status


def test_too_big_files_are_refused(client, first, monkeypatch):
    monkeypatch.setattr(materials, "MAX_IMAGE", 30)
    assert client.put(f"/api/systems/{first}/materials/a.png", content=PNG).status_code == 400
    monkeypatch.setattr(materials, "MAX_FILE", 30)
    assert client.put(f"/api/systems/{first}/materials/a.pdf", content=b"%PDF-" + b"0" * 40).status_code == 413


def test_rights(client, first, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_USER", "Test")
    s = load(client, first)
    as_role(client, "auditor")
    seen = load(client, first)
    assert len(seen["marketing"]["slide"]["parts"]) == 3 and seen["marketing"]["materials"]
    assert client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"situation": "x"}}).status_code == 403
    assert client.put(f"/api/systems/{first}/materials/a.png", content=PNG).status_code == 403
    assert client.get(f"/api/systems/{first}/slide.odp").status_code == client.get(f"/api/systems/{first}/slide.pdf").status_code == 200        # ohne Exportrecht
    assert client.get(f"/api/systems/{first}/export").status_code == 403
    as_role(client, "guest")
    assert client.get(f"/api/systems/{first}/slide.pdf").status_code == 403
    assert "marketing" not in load(client, first)
    m = s["marketing"]["materials"][0]
    assert client.get(f"/api/systems/{first}/materials/{m['id']}/content").status_code == 403
    # Mit dem Recht fehlen noch die Teile, deren Felder die Rolle nicht liest: Fähigkeit und Beteiligte
    with store.writing() as db:
        rights = json.loads(db.execute("SELECT rights FROM roles WHERE id = 'guest'").fetchone()[0])
        db.execute("UPDATE roles SET rights = ? WHERE id = 'guest'", (json.dumps({**rights, "area.marketing": "read"}),))
    seen = load(client, first)["marketing"]
    assert [p["key"] for p in seen["slide"]["parts"]] == ["complication"] and seen["slide"]["parts"][0]["user"] == ""


def test_delivered_material_comes_only_once(client, first):
    s = load(client, first)
    assert s["marketing"]["materials"] and part(s, "complication")["origin"] == "ki"
    for m in s["marketing"]["materials"]:
        client.delete(f"/api/systems/{first}/materials/{m['id']}")
    inventory.init()
    marketing.seed()
    assert load(client, first)["marketing"]["materials"] == []
    data = json.loads((marketing.SEED / "marketing.json").read_text(encoding="utf-8"))
    for name, entry in data.items():
        for image in entry["images"]:
            assert materials.check_file(image["file"], (marketing.SEED / image["file"]).read_bytes())[0] == "image" and image["alt"], name


def test_catalogue_shows_lineage_and_kind(client):
    def find(i):
        return next(a for m in client.get("/api/sources/attributes").json() for o in m["objects"] for a in o["attributes"] if a["id"] == i)
    goal = find("F-026")
    assert goal["kind"] == "fachlich" and "Factsheet" in goal["filled"] and "Folie: Solution" in goal["used"]
    assert (find("F-001")["kind"], find("docsi-F14.accounts.id")["kind"], find("docsi-F14.accounts.id")["filled"]) == ("technisch", "technisch", "")
    own = [a for m in client.get("/api/sources/attributes").json() if m["name"] == "KIMS-F14" for o in m["objects"] for a in o["attributes"]]
    assert all(a["filled"] and a["kind"] and a["meaning"] for a in own)
    r = client.put("/api/sources/attributes/kind", json={"id": "docsi-F14.accounts.id", "kind": "fachlich"}).json()
    assert r["kind"] == "fachlich" and r["chosen"]
    assert not client.put("/api/sources/attributes/kind", json={"id": "docsi-F14.accounts.id", "kind": ""}).json()["chosen"]
    assert client.put("/api/sources/attributes/kind", json={"id": "gibt.es.nicht", "kind": "fachlich"}).status_code == 404


# ---------- Zweiseiter ----------
def _leaflet(client, i, kind, language):
    r = client.get(f"/api/systems/{i}/leaflet.{kind}?lang={language}")
    assert r.status_code == 200 and f"_{language}.{kind}" in r.headers["content-disposition"]
    return r.content


@pytest.mark.parametrize("language", ["de", "en"])
def test_leaflet_has_two_pages_in_both_languages_for_every_application(client, language):
    for s in client.get("/api/systems").json():
        assert len(re.findall(rb"/Type /Page\b", _leaflet(client, s["id"], "pdf", language))) == 2
        assert client.get(f"/api/systems/{s['id']}/marketing?lang={language}").json()["pending"] == []


def test_leaflet_stays_on_two_pages_with_the_longest_texts(client, first):
    s = load(client, first)
    texts = {p["key"]: "\n".join([" ".join(["Zusammenarbeiten"[:9]] * (p["most"] // (p["lines"] or 1)))] * (p["lines"] or 1)) for p in s["marketing"]["slide"]["leaflet"]}
    r = client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": texts})
    assert r.status_code == 200, r.text
    assert len(re.findall(rb"/Type /Page\b", _leaflet(client, first, "pdf", "de"))) == 2


def test_leaflet_language_does_not_depend_on_the_interface(client, first):
    german, english = (client.get(f"/api/systems/{first}/marketing?lang={x}").json() for x in ("de", "en"))
    assert german["leaflet"]["parts"]["benefit"]["title"] == "Der Nutzen" and english["leaflet"]["parts"]["benefit"]["title"] == "The benefits"
    assert german["leaflet"]["parts"]["message"]["text"] != english["leaflet"]["parts"]["message"]["text"]
    assert client.get(f"/api/systems/{first}/marketing").json()["lang"] == "de"
    assert client.get(f"/api/systems/{first}/marketing?lang=fr").status_code == 422
    # Neu geschrieben, noch nicht übersetzt: Die andere Sprache sagt es
    s = load(client, first)
    client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"message": "Ganz neu geschrieben."}})
    assert client.get(f"/api/systems/{first}/marketing?lang=en").json()["pending"] == ["message"]


def test_leaflet_shows_origin_and_leaves_out_what_is_open(client, first):
    page = client.get(f"/api/systems/{first}/marketing?lang=de").json()["leaflet"]
    assert page["open"] == ["contact"] and "contact" not in page["parts"] and "Kernbotschaft" in page["ai"]
    assert "noch nicht geprüft" in page["trust"]["rows"][0][1]
    file = zipfile.ZipFile(io.BytesIO(_leaflet(client, first, "odt", "de")))
    assert file.infolist()[0].filename == "mimetype" and file.infolist()[0].compress_type == zipfile.ZIP_STORED
    for name in ("content.xml", "styles.xml", "META-INF/manifest.xml"):
        minidom.parseString(file.read(name))
    assert "Kontakt" not in file.read("content.xml").decode() and "Mit KI entworfen" in file.read("styles.xml").decode()
    assert client.get(f"/api/systems/{first}/leaflet.docx").status_code == 404


def test_leaflet_limits_lines_and_people_write_status_themselves(client, first):
    s = load(client, first)
    r = client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"benefit": "a\nb\nc\nd"}})
    assert r.status_code == 400 and "3 Zeilen" in r.json()["detail"]
    assert client.post(f"/api/systems/{first}/slide/contact/suggest", json={"notes": ""}).status_code == 400


def test_an_update_brings_the_leaflet_without_touching_own_texts(client, first):
    s = load(client, first)
    client.put(f"/api/systems/{first}/slide", json={"revision": s["marketing"]["slide"]["revision"], "texts": {"message": "Von mir.", "benefit": ""}})
    with store.writing() as db:
        db.execute("DELETE FROM seeded WHERE key LIKE 'leaflet:%'")
    marketing.seed()
    parts = {p["key"]: p for p in load(client, first)["marketing"]["slide"]["leaflet"]}
    assert parts["message"]["text"] == "Von mir." and parts["benefit"]["origin"] == "ki"
