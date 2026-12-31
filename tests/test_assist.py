"""KI-Hilfe im Factsheet: Vorschläge ändern nichts, die Herkunft steht nach dem Speichern fest"""
import io
import json

import pytest
from openpyxl import load_workbook

import assist
import criteria
import inventory
import schema
import store
from test_access import act, rights, world  # noqa: F401
from test_app import FakeLLM, new

TEXT = {"text": "Fertiger Text.", "passt": "teilweise", "kommentar": "Der zweite Satz gehört ins Feld Ziel.", "fragen": ["Wer nutzt es?"]}
RISK = {"stufe": "Hoch", "begruendung": "Anhang III Nr. 4.", "fragen": []}


def ask(client, s, field, answer, monkeypatch, **body):
    fake = FakeLLM(monkeypatch, content=json.dumps(answer, ensure_ascii=False))
    return client.post(f"/api/systems/{s['id']}/assist/{field}", json=body), fake


def save(client, s, values, ai=None):
    r = client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": values, "ai": ai or {}})
    assert r.status_code == 200, r.text
    return r.json()


def test_text_from_notes_in_rounds(client, monkeypatch):
    s = new(client, domain="Bereich")
    r, fake = ask(client, s, "goal", TEXT, monkeypatch, notes="schneller, weniger tippen", draft="Alter Vorschlag", wish="kürzer", values={"capability": "noch nicht gespeichert"})
    found, sent = r.json(), fake.body()["messages"]
    assert found["values"] == {"goal": "Fertiger Text."} and found["fits"] == "teilweise" and found["questions"] == ["Wer nutzt es?"]
    assert all(x in sent[1]["content"] for x in ("Bereich", "schneller", "Alter Vorschlag", "kürzer", "noch nicht gespeichert"))
    assert assist.COMMON_PROMPT in sent[0]["content"] and assist.PROMPTS["goal"] in sent[0]["content"] and "150 Wörter" in sent[0]["content"]
    now = client.get(f"/api/systems/{s['id']}").json()
    assert now["values"]["goal"] == "" and now["revision"] == s["revision"] and now["ai"] == {}
    s = save(client, now, {"goal": "Fertiger Text."}, {"goal": found["id"]})
    assert s["ai"]["goal"]["origin"] == "ki" and s["ai"]["goal"]["model"] == "gemma4" and "KI-Vorschlag übernommen" in [h["action"] for h in s["history"]]
    s = save(client, s, {"goal": "Fertiger Text, von mir geändert."})
    assert s["ai"]["goal"]["origin"] == "mensch" and s["ai"]["goal"]["user"] == "Test"
    assert save(client, s, {"goal": ""})["ai"] == {}


def test_edited_before_saving_confirmed_and_foreign_draft(client, monkeypatch):
    s, other = new(client), new(client)
    draft = ask(client, s, "goal", TEXT, monkeypatch, notes="x")[0].json()["id"]
    assert save(client, other, {"goal": "Fertiger Text."}, {"goal": draft})["ai"] == {}        # Vorschlag einer anderen Anwendung
    assert save(client, s, {"goal": "Fertiger Text. Plus."}, {"goal": draft})["ai"]["goal"]["origin"] == "mensch"
    s = client.get(f"/api/systems/{s['id']}").json()
    s = save(client, s, {"goal": "Fertiger Text."}, {"goal": draft})
    url = f"/api/systems/{s['id']}/assist/goal/confirm"
    s = client.post(url, json={"revision": s["revision"]}).json()
    assert s["ai"]["goal"]["origin"] == "mensch" and s["history"][0]["action"] == "KI-Text bestätigt"
    assert client.post(url.replace("goal", "domain"), json={"revision": s["revision"]}).status_code == 400
    assert client.post(url, json={"revision": 0}).status_code == 409


def test_check_only_judges(client, monkeypatch):
    s = new(client, goal="Fasst Texte zusammen")
    r, fake = ask(client, s, "goal", {k: v for k, v in TEXT.items() if k != "text"}, monkeypatch, mode="check")
    assert set(r.json()) == {"fits", "comment", "questions"} and "Schreibe keinen neuen Text" in fake.body()["messages"][0]["content"]
    assert ask(client, new(client), "goal", TEXT, monkeypatch, mode="check")[0].status_code == 400
    assert ask(client, s, "misuse", TEXT, monkeypatch, mode="check")[0].status_code == 404
    assert ask(client, s, "provider", TEXT, monkeypatch)[0].status_code == 404


def test_word_limit(client, monkeypatch):
    long = "Wort " * 151
    assert client.post("/api/systems", json={"values": {"name": "x", "goal": long}}).status_code == 400
    s = new(client, goal="Wort " * 150)
    r = client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": {"domain": long}})
    assert r.status_code == 400 and "151 Wörter" in r.json()["detail"]
    with store.writing() as db:         # längerer Text von früher: bleibt, bis ihn jemand ändert
        db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**s["values"], "goal": long.strip()}), s["id"]))
    assert schema.words(save(client, s, {"domain": "kurz"})["values"]["goal"]) == 151
    r, fake = ask(client, s, "goal", {**TEXT, "text": long}, monkeypatch, notes="x")
    assert r.status_code == 200 and len(fake.requests) == 2 and "Kürze ihn" in fake.body()["messages"][1]["content"]


def test_risk_uses_purpose_and_criteria(client, monkeypatch):
    s = new(client, eu_ai="ja", domain="Personalauswahl", art3_4_reason="Nutzt ein Sprachmodell", provider="Geheimer Anbieter")
    r, fake = ask(client, s, "risk", RISK, monkeypatch)
    sent = fake.body()["messages"][1]["content"]
    assert r.json()["values"] == {"risk": "hoch", "risk_reason": "Anhang III Nr. 4."}
    assert "Personalauswahl" in sent and "Nutzt ein Sprachmodell" in sent and "Geheimer Anbieter" not in sent
    saved = save(client, s, r.json()["values"], {"risk": r.json()["id"]})
    assert saved["ai"]["risk"]["origin"] == "ki" and not saved["ai"]["risk"]["stale"]
    assert save(client, saved, {"goal": "Neues Ziel"})["ai"]["risk"]["stale"]
    s = client.get(f"/api/systems/{s['id']}").json()
    assert save(client, s, {"risk": "minimal"})["ai"]["risk"]["origin"] == "mensch"
    assert "kein KI-System" in ask(client, new(client, eu_ai="nein", domain="x"), "risk", RISK, monkeypatch)[0].json()["detail"]
    assert ask(client, new(client), "risk", RISK, monkeypatch)[0].status_code == 400


def test_misuse_items_are_added_to_own_text(client, monkeypatch):
    s = new(client, domain="Bereich", misuse="Eigener Satz.", hosting="w1")
    r, fake = ask(client, s, "misuse", {"vorschlaege": ["Erster\nVorschlag.", "Zweiter Vorschlag."]}, monkeypatch)
    assert r.json()["items"] == ["Erster Vorschlag.", "Zweiter Vorschlag."]
    assert "Eigener Satz." in fake.body()["messages"][1]["content"] and "Eigenes Rechenzentrum" in fake.body()["messages"][1]["content"]
    ai = {"misuse": r.json()["id"]}
    assert save(client, s, {"misuse": "Eigener Satz.\nZweiter Vorschlag."}, ai)["ai"]["misuse"]["origin"] == "ki"
    s = client.get(f"/api/systems/{s['id']}").json()
    assert save(client, s, {"misuse": "Zweiter Vorschlag, geändert."}, ai)["ai"]["misuse"]["origin"] == "mensch"


@pytest.mark.parametrize("field,answer", [("goal", {**TEXT, "passt": "vielleicht"}), ("goal", {**TEXT, "text": ""}), ("goal", [1]), ("risk", {**RISK, "stufe": "sehr hoch"}), ("misuse", {"vorschlaege": []}), ("misuse", {"vorschlaege": [{"a": 1}]})])
def test_broken_answers_change_nothing(client, monkeypatch, field, answer):
    assert ask(client, new(client, domain="x"), field, answer, monkeypatch, notes="x")[0].status_code == 502
    with store.reading() as db:
        assert not db.execute("SELECT 1 FROM ai_drafts").fetchone()


def test_rights(client, world, monkeypatch):  # noqa: F811
    act(client, "admin")
    s = client.get(f"/api/systems/{world[0]}").json()
    rights(client, "business-owner", field__hosting="")
    act(client, "business-owner")
    r, fake = ask(client, s, "misuse", {"vorschlaege": ["Eins."]}, monkeypatch)
    assert r.status_code == 200 and "Hosting" not in fake.body()["messages"][1]["content"]
    assert ask(client, s, "goal", TEXT, monkeypatch, notes="x", values={"version": "9"})[0].status_code == 403
    assert client.post(f"/api/systems/{world[1]}/assist/goal", json={"notes": "x"}).status_code == 404
    act(client, "developer")
    assert client.post(f"/api/systems/{s['id']}/assist/goal", json={"notes": "x"}).status_code == 403
    act(client, "guest")
    shown = client.get(f"/api/systems/{s['id']}").json()["ai"]
    assert set(shown) <= {"domain", "goal"} and all(set(o) == {"origin", "stale"} for o in shown.values())


def test_delivered_texts_are_marked_once_and_exported(client):
    systems = client.get("/api/systems").json()
    assert all(s["ai"]["domain"] == {**s["ai"]["domain"], "origin": "ki", "model": "Claude"} for s in systems)
    with store.writing() as db:         # Stand vor dem Update
        db.execute("DELETE FROM seeded WHERE key = 'herkunft-ki-felder'")
        for s in systems:
            old = json.loads(db.execute("SELECT origins FROM systems WHERE id = ?", (s["id"],)).fetchone()["origins"])
            db.execute("UPDATE systems SET origins = ? WHERE id = ?", (json.dumps({k: o for k, o in old.items() if k in criteria.IDS}), s["id"]))
        data = json.loads(db.execute("SELECT data FROM systems WHERE id = ?", (systems[0]["id"],)).fetchone()["data"])
        db.execute("UPDATE systems SET data = ? WHERE id = ?", (json.dumps({**data, "goal": "Von Hand"}), systems[0]["id"]))
    inventory.init()
    now = client.get("/api/systems").json()
    assert "goal" not in now[0]["ai"] and now[0]["ai"]["domain"]["origin"] == now[1]["ai"]["goal"]["origin"] == "ki"
    client.role = "admin"
    rows = [[c.value for c in r] for r in load_workbook(io.BytesIO(client.get("/api/export").content))["Herkunft der Texte"].iter_rows()]
    assert [now[0]["number"], now[0]["values"]["name"], "Zweck: Anwendungsbereich", "KI-generiert"] in rows
    assert "[KI-generiert]" in client.get(f"/api/systems/{now[0]['id']}/export").text


def test_sections_hold_every_field_once(client):
    s = client.get("/api/schema").json()
    keys = [k for section in s["sections"] for item in section["items"] for k in item]
    assert sorted(keys) == sorted(f["key"] for f in s["fields"]) and keys == [f["key"] for f in s["fields"]]
    assert [x["title"] for x in s["sections"]] == ["Steckbrief", "Zweck", "Einstufung", "Daten und Schutz", "Betrieb"] and all(len(x["items"]) <= 5 for x in s["sections"])
    made = client.post("/api/model/fields", json={"label": "Kostenstelle", "type": "text", "group": "Allgemein"})
    assert made.status_code in (200, 201), made.text
    assert client.get("/api/schema").json()["sections"][-1]["title"] == "Weitere Angaben"
