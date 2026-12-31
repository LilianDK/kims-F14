"""Eingaben in beiden Sprachen: Quelle, Übersetzung, Protokoll und der Weg zurück"""
import json

import bilingual
import history
import lang
import llm
import settings
import store
import texts
import trail

DE, EN = "Wir prüfen Rechnungen für 120 Kunden.", "We check invoices for 120 customers."
EN2, DE2 = "We check all invoices within 3 days.", "Wir prüfen alle Rechnungen in 3 Tagen."
ANSWERS = {DE: EN, EN2: DE2}


def _translate(answers=ANSWERS):
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return answers.get(prompt.split("<text>\n", 1)[1].rsplit("\n</text>", 1)[0], "")
    bilingual.Worker(texts._Store(), ask, lambda: "testmodell").run_once()
    return asked


def _new(client, **values):
    return client.post("/api/systems", json={"values": {"name": "Rechnungsprüfer", **values}}).json()


def _get(client, system, language):
    client.cookies.set(lang.COOKIE, language)
    return client.get(f"/api/systems/{system['id']}").json()


def _save(client, system, language, **values):
    client.cookies.set(lang.COOKIE, language)
    r = client.put(f"/api/systems/{system['id']}", json={"revision": system["revision"], "values": values, "ai": {}})
    assert r.status_code == 200, r.text
    return r.json()


def test_german_text_appears_in_english_and_the_other_way_round(client):
    s = _new(client, goal=DE)
    assert _get(client, s, "en")["values"]["goal"] == DE                    # noch nicht übersetzt, also das Original mit Hinweis
    assert _get(client, s, "en")["texts"][DE]["state"] == "pending"
    assert "texts" not in _get(client, s, "de")
    _translate()
    english = _get(client, s, "en")
    about = english["texts"][EN]
    assert english["values"]["goal"] == EN and english["revision"] == s["revision"]
    assert (about["source"], about["original"], about["model"], about["prompt_version"], about["user"]) == ("de", DE, "testmodell", bilingual.PROMPT_VERSION, "Test")
    after = _save(client, english, "en", goal=EN2)                              # jetzt ist Englisch die Quelle und überschreibt das Deutsche
    assert after["values"]["goal"] == EN2 and "texts" not in after
    _translate()
    german = _get(client, s, "de")
    assert german["values"]["goal"] == DE2 and german["texts"][DE2]["source"] == "en"


def test_saving_what_was_only_read_changes_nothing(client):
    s = _new(client, goal=DE, capability=EN2)
    _translate()
    english = _get(client, s, "en")
    after = _save(client, english, "en", **{k: english["values"][k] for k in ("goal", "capability", "domain")})
    assert after["revision"] == s["revision"]
    with store.reading() as db:
        assert json.loads(db.execute("SELECT data FROM systems WHERE id = ?", (s["id"],)).fetchone()[0])["goal"] == DE


def test_a_translation_never_starts_another_one(client):
    _new(client, goal=DE)
    assert len([p for p in _translate() if DE in p]) == 1
    assert not [p for p in _translate({}) if DE in p or EN in p]


def test_the_log_shows_source_translation_and_who(client):
    s = _new(client, goal=DE)
    _translate()
    client.cookies.set(lang.COOKIE, "en")
    entries = client.get("/api/trail", params={"object": "translations", "system": s["id"]}).json()["entries"]
    made, typed = entries[0], entries[1]
    assert (typed["source"], typed["user"], made["source"], made["user"]) == (trail.HUMAN, "Test", trail.TRANSLATION, "KIMS")
    new = {c["field"]: (c["old"], c["new"]) for c in made["changes"]}
    assert new["Englisch"] == ("", EN) and new["Modell"][1] == "testmodell" and new["Fassung der Anweisung"][1] == bilingual.PROMPT_VERSION
    assert DE in {c["new"] for c in typed["changes"]}                             # im Protokoll steht der gespeicherte Wortlaut
    assert client.get("/api/trail/check").json()["ok"]


def test_a_restored_text_brings_its_translation_back(client):
    s = _new(client, goal=DE)
    _translate()
    _save(client, _get(client, s, "de"), "de", goal="Ein ganz anderer Satz steht hier.")
    old = next(e for e in client.get("/api/trail", params={"object": "systems", "system": s["id"]}).json()["entries"] if e["version"] == 1)
    assert client.post(f"/api/trail/{old['seq']}/restore").status_code == 200
    assert _get(client, s, "en")["values"]["goal"] == EN


def test_a_deleted_system_comes_back_with_its_translations(client):
    s = _new(client, goal=DE)
    _translate()
    client.delete(f"/api/systems/{s['id']}")
    gone = client.get("/api/trail", params={"object": "systems", "system": s["id"]}).json()["entries"]
    assert client.post(f"/api/trail/{next(e for e in gone if e['restorable'])['seq']}/restore").status_code == 200
    assert _get(client, s, "en")["values"]["goal"] == EN


def test_same_words_with_two_originals_keep_the_one_in_the_field(client):
    other = "Wir prüfen die Rechnungen von 120 Kunden."
    s = _new(client, goal=DE, capability=other)
    _translate({DE: EN, other: EN})
    english = _get(client, s, "en")
    assert _save(client, english, "en", goal=EN, capability=EN)["revision"] == s["revision"]


def test_without_a_model_the_text_waits(client):
    s = _new(client, goal=DE)
    assert texts._ask("Übersetze") is None and texts.state()["pending"] >= 1
    assert _get(client, s, "en")["texts"][DE]["state"] == "pending"


def test_the_model_is_asked_for_text_and_not_for_json(client, monkeypatch):
    sent = []

    async def post(_base, _path, payload, _key=""):
        sent.append(payload)
        return {"choices": [{"message": {"content": EN}}]}
    monkeypatch.setattr(llm, "post", post)
    with store.lock:
        pass
    monkeypatch.setattr(settings, "get", lambda key: {"llm_url": "http://llm", "llm_model": "m", "llm_temperature": 0, "llm_json": True, "llm_api_key": ""}[key])
    assert texts._ask("x") == EN and "response_format" not in sent[0]


def test_chapters_measures_and_files_follow_the_language(client):
    s = _new(client, goal=DE)
    client.put(f"/api/systems/{s['id']}/chapters/A1", json={"version": 0, "text": EN2})
    _translate({DE: EN, EN2: "Ein übersetzter Satz mit 3 Tagen."})
    client.cookies.set(lang.COOKIE, "en")
    assert EN in client.get(f"/api/systems/{s['id']}/export").text
    client.cookies.set(lang.COOKIE, "de")
    assert DE in client.get(f"/api/systems/{s['id']}/export").text


def test_every_table_with_free_text_is_covered(client):
    """Wer eine Tabelle mit Text von Menschen ergänzt, entscheidet hier, ob sie übersetzt wird"""
    without = {"dataset_docs", "reports", "sbom_files", "exports", "ai_drafts", "vuln_manual", "source_systems", "attribute_kinds", "field_ids", "prompt_texts", "prompts", "risk_levels", "roles", "people", "members", "settings",
               "trail_settings", "vuln_feeds", "standards_feed", "translations", "protokoll"}
    assert history.OBJECTS.keys() - texts.TABLES == without


def test_supplied_texts_are_there_in_english_from_the_start(client):
    """Auch ohne Sprachmodell: alle vorbelegten Einträge und die Beschreibungen der Attribute"""
    assert texts.state()["pending"] == 0
    client.cookies.set(lang.COOKIE, "en")
    for s in client.get("/api/systems").json():
        found = client.get(f"/api/systems/{s['id']}").json()
        assert not [t for t, a in found.get("texts", {}).items() if a["state"] != "translated"]
        assert not found["values"]["goal"].startswith("Ziel")
    attributes = [a for m in client.get("/api/sources/attributes").json() for o in m["objects"] for a in o["attributes"]]
    assert "Identifier of the account" in {a["meaning"] for a in attributes}


def test_a_supplied_word_never_changes_what_someone_enters(client):
    """„Project“ steht als Übersetzung bei den Attributen und darf trotzdem ein Name sein"""
    client.cookies.set(lang.COOKIE, "en")
    assert client.post("/api/systems", json={"values": {"name": "Project title"}}).json()["values"]["name"] == "Project title"
