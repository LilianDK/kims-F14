"""Einstellungen für KI, Textsuche, Graph und Chat, Protokoll der Fragen und die Seite über den Graphen"""
import asyncio
import json
import stat
from datetime import datetime, timedelta, timezone

import httpx
import pytest

import chatlog
import config
import llm
import model
import ontology
import settings
import settings_en
import store
from test_access import act, rights, world  # noqa: F401
from test_chat import ask


def put(client, status=200, **values):
    r = client.put("/api/settings", json={"revision": client.get("/api/settings").json()["revision"], "values": values})
    assert r.status_code == status, r.text
    return r.json()


def test_values_apply_at_once_and_can_be_reset(client):
    assert len(ask(client, art="liste")["rows"]) == 12
    body = put(client, chat_rows=10, graph_high="mittel", graph_relations=["mindert", "gehört zu"])
    assert len(ask(client, art="liste")["rows"]) == 10 and settings.get("graph_relations") == ["gehört zu", "mindert"]
    assert body["revision"] == 3 and "„Zeilen der Tabelle im Chat“: 200 → 10" in str(body["log"])
    item = next(i for g in body["groups"] for i in g["items"] if i["key"] == "chat_rows")
    assert item["own"] and item["standard"] == 200
    assert put(client, chat_rows=None)["revision"] == 4 and settings.get("chat_rows") == 200
    assert client.put("/api/settings", json={"revision": 1, "values": {"chat_rows": 20}}).status_code == 409
    with store.reading() as db:
        settings._own = {}
        settings.load(db)
    assert settings.get("graph_high") == "mittel"        # steht in der Datenbank, nicht nur im Speicher


@pytest.mark.parametrize("values", [{"chat_rows": 5}, {"chat_rows": 10.5}, {"chat_rows": True}, {"chat_rows": "20"}, {"gibtsnicht": 1}, {"graph_relations": ["x"]}, {"graph_high": "x"}, {"llm_json": "ja"}, {"llm_model": " "}, {"search_close": 2},
                                    {"llm_url": "ftp://x"}, {"llm_url": "http://"}, {"llm_url": "http://name:wort@server/v1"}, {"llm_url": "http://x:99999"}, {"llm_url": "javascript:alert(1)"}, {"llm_api_key": "zwei worte"}, {"llm_api_key": "schlüssel"}])
def test_wrong_values_are_rejected(client, values):
    put(client, 400, **values)
    assert client.get("/api/settings").json()["revision"] == 0


def test_keys_stay_secret_and_belong_to_one_address(client, monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://eigen/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "umgebungsgeheim")
    assert settings.get("llm_api_key") == "umgebungsgeheim"
    body = put(client, llm_url="http://fremd/v1")
    assert settings.get("llm_api_key") == "" and "umgebungsgeheim" not in json.dumps(body)       # der Schlüssel aus der Umgebung geht nicht an eine andere Adresse
    body = put(client, llm_api_key="eigengeheim")
    assert settings.get("llm_api_key") == "eigengeheim" and next(i for g in body["groups"] for i in g["items"] if i["key"] == "llm_api_key")["set"]
    path = settings._file()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with store.reading() as db:
        everything = "\n".join(db.iterdump())
    assert "eigengeheim" not in everything + json.dumps(body) + client.get("/api/settings").text + client.get("/api/graph").text
    put(client, llm_url="http://dritte/v1")
    assert settings.get("llm_api_key") == "" and "eigengeheim" not in path.read_text()
    put(client, llm_url=None)
    assert settings.get("llm_api_key") == "umgebungsgeheim"


def test_restoring_an_address_takes_effect_but_never_moves_a_key(client):
    put(client, llm_url="http://alt/v1")
    put(client, llm_url="http://neu/v1", llm_api_key="neuergeheimer")
    log = client.get("/api/trail").json()
    assert "neuergeheimer" not in json.dumps(log)
    first = min((e for e in log["entries"] if e["object"] == "settings" and "alt" in json.dumps(e)), key=lambda e: e["seq"])
    assert client.post(f"/api/trail/{first['seq']}/restore").status_code == 200
    assert settings.get("llm_url") == "http://alt/v1" and settings.get("llm_api_key") == ""


def test_only_entitled_roles_change_settings_and_only_admins_read_the_log(client, world):  # noqa: F811
    act(client, "risk-manager")
    assert client.get("/api/settings").status_code == 403 and client.put("/api/settings", json={"revision": 0, "values": {}}).status_code == 403 and client.post("/api/settings/test/llm").status_code == 403
    rights(client, "risk-manager", admin__ai="yes")
    act(client, "risk-manager")
    assert put(client, chat_rows=20) and client.get("/api/chat/log").status_code == 403


def test_connection_test_says_what_is_wrong(client, monkeypatch):
    assert client.post("/api/settings/test/llm").json() == {"ok": False, "text": "Es ist keine Adresse gespeichert."}
    put(client, llm_url="http://llm/v1", embed_url="http://embed/v1", rerank_url="http://rerank/v1")
    seen = []

    async def post(self, url, json, headers):
        seen.append((url, json))
        body = {"choices": [{"message": {"content": "{}"}}]} if "chat" in url else {"data": [{"embedding": [1.0]}]} if "embed" in url else {"results": []}
        return httpx.Response(200, json=body)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert client.post("/api/settings/test/llm").json()["ok"] and client.post("/api/settings/test/embed").json()["ok"]
    assert client.post("/api/settings/test/rerank").json() == {"ok": False, "text": llm.unreadable()}
    assert seen[0][0] == "http://llm/v1/chat/completions" and client.post("/api/settings/test/x").status_code == 422
    put(client, llm_temperature=0.3, llm_json=False)
    asyncio.run(llm.complete("a", "b"))
    assert seen[-1][1]["temperature"] == 0.3 and "response_format" not in seen[-1][1]


# ---------- Protokoll der Fragen ----------
def test_log_keeps_the_wording_only_if_switched_on_and_expires(client):
    def logged():
        return client.get("/api/chat/log").json()["rows"]
    client.post("/api/chat", json={"question": "Was macht Kim Muster?"})
    assert logged()[0]["user"] == "Test" and logged()[0]["way"] == "feste Regeln" and "Muster" not in str(logged())
    put(client, chat_log="mit")
    client.post("/api/chat", json={"question": "Was macht Kim Muster?"})
    assert logged()[0]["question"] == "Was macht Kim Muster?" and logged()[0]["settings"] == 1 and len(logged()) == 2
    put(client, chat_log="aus")
    client.post("/api/chat", json={"question": "Und jetzt?"})
    assert len(logged()) == 2
    with store.writing() as db:
        db.execute("UPDATE chat_log SET at = ? WHERE question != ''", ((datetime.now(timezone.utc) - timedelta(days=91)).isoformat(timespec="seconds"),))
    assert len(logged()) == 1 and chatlog.view()["total"] == 1


# ---------- Graph und Ontologie ----------
def test_graph_page_shows_only_what_the_person_may_see(client, world):  # noqa: F811
    page = client.get("/api/graph").json()
    assert {o["id"] for o in page["objects"]} >= {"system", "setting", "question"} and page["graph"]["start"].startswith("system:")
    assert not any(s["key"].endswith(("_url", "_api_key")) for s in page["settings"])
    found = client.get("/api/graph/nodes", params={"q": "gemma4"}).json()[0]
    node = client.get("/api/graph/node", params={"node": found["id"]}).json()
    assert node["groups"][0]["relation"] == "enthält" and not node["groups"][0]["out"] and node["groups"][0]["total"] == 7
    rights(client, "developer", action__chat="yes")
    act(client, "developer")
    assert client.get("/api/graph/node", params={"node": f"system:{world[1]}"}).status_code == 404
    assert world[1] not in client.get("/api/graph/node", params={"node": found["id"]}).text
    rights(client, "guest", action__chat="yes")
    act(client, "guest")
    assert client.get("/api/graph/nodes", params={"q": "gemma4"}).json() == [] and [k["id"] for k in client.get("/api/graph").json()["graph"]["kinds"]] == ["system"]


def test_text_matches_bring_their_context_from_the_graph(client):
    s = client.get("/api/systems").json()[0]
    client.put(f"/api/systems/{s['id']}/chapters/D3", json={"version": 0, "text": "Kennwort Zwiebelfisch."})
    a = ask(client, art="suche", thema="Zwiebelfisch")
    assert a["columns"][-1] == "Zusammenhang im Graphen" and "enthält KI-Modell" in a["rows"][0]["cells"][2] and "Wortsuche" in a["how"]["steps"][0]
    put(client, graph_depth=2, graph_context=30)
    assert "KI-Modell gemma4" in ask(client, art="suche", thema="Zwiebelfisch")["rows"][0]["cells"][2]
    put(client, graph_depth=0)
    assert len(ask(client, art="suche", thema="Zwiebelfisch")["columns"]) == 2


def test_values_are_readable_in_the_change_log(client):
    put(client, chat_length=900, llm_model="gemma4-gross")
    entries = [e for e in client.get("/api/trail").json()["entries"] if e["object"] == "settings"]
    assert {e["entry"] for e in entries} == {"Höchstlänge einer Antwort in Tokens", "Modell"} and "900" in str(entries) and "gemma4-gross" in str(entries)
    from trail import SECRET
    assert {k for k in settings.SPECS if SECRET.search(k)} == set(settings.PAIRS.values())


def test_every_setting_and_object_has_an_english_text():
    assert settings.SPECS.keys() == settings_en.ITEMS.keys() and {g[0] for g in settings.GROUPS} == settings_en.GROUPS.keys()
    assert all(bool(s["hint"]) == bool(settings_en.ITEMS[k][1]) and (s["options"] or {}).keys() <= settings_en.OPTIONS.keys() for k, s in settings.SPECS.items())
    assert {o["id"] for o in model.entities([])["objects"]} == ontology.ENGLISH.keys() and {r[4] for r in ontology.RELATIONS} == ontology.LABELS.keys()
