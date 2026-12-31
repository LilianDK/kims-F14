"""Viele KI-Anwendungen: Sammeln in einem Rutsch und Behalten im Speicher dürfen am Ergebnis nichts ändern"""
import copy
import sqlite3
from pathlib import Path

import access
import config
import graph
import inventory
import store
import vulns
from test_app import new
from test_measures import MEASURE

ADMIN = access.Access("KIMS", access.ADMIN, "Admin", {})


def test_reading_all_at_once_equals_reading_each(client):
    made = new(client)
    assert client.post(f"/api/systems/{made['id']}/measures", json=MEASURE).status_code < 300
    assert client.post(f"/api/systems/{made['id']}/datasets", json={"role": "test", "test_id": None, "values": {"dataset_name": "Fragen"}}).status_code < 300
    found = list(inventory.each())
    assert found and found == [inventory.get(s["id"]) for s in inventory.list_all()]
    assert any(s["datasets"] for s in found) and any(s["sboms"] for s in found) and any(s["measures"] for s in found)


def test_kept_results_follow_every_change(client):
    first = inventory.list_all()
    assert inventory.list_all() is first and graph.of(ADMIN) is graph.of(ADMIN)
    made = new(client, goal="Neues Ziel")
    assert made["id"] in {s["id"] for s in inventory.list_all()} and made["id"] in graph.of(ADMIN).by_id
    client.delete(f"/api/systems/{made['id']}")
    assert made["id"] not in {s["id"] for s in inventory.list_all()} and made["id"] not in graph.of(ADMIN).by_id


def test_notes_like_the_chat_log_keep_what_is_kept(client):
    kept = inventory.list_all()
    with store.writing(quiet=True) as db:
        db.execute("INSERT INTO people VALUES ('Neu', 'user')")
    assert inventory.list_all() is kept
    with store.writing() as db:
        db.execute("UPDATE systems SET updated_by = 'Jemand'")
    assert {s["updated_by"] for s in inventory.list_all()} == {"Jemand"}
    with sqlite3.connect(Path(config.DATA_DIR) / "kims.db") as db:         # an KIMS vorbei, zum Beispiel eine eingespielte Sicherung
        db.execute("UPDATE systems SET updated_by = 'Betrieb'")
    assert {s["updated_by"] for s in inventory.list_all()} == {"Betrieb"}


def test_requests_never_change_what_is_kept(client):
    kept = copy.deepcopy(inventory.list_all())
    for path in ("systems", "packages", "vulnerabilities", "sources", "sources/attributes", "standards", "export", "sources/export", "graph"):
        client.get(f"/api/{path}")
    client.post("/api/chat", json={"question": "", "query": {"art": "liste"}, "earlier": []})
    assert inventory.list_all() == kept


def test_people_with_different_rights_get_different_graphs(client):
    everything, own = graph.of(ADMIN), graph.of(access.Access("Ida", "own", "Eigene", {"field.name": "read"}, "own", frozenset({inventory.list_all()[0]["id"]})))
    assert len(own.systems) == 1 < len(everything.systems) and "goal" not in own.systems[0]["values"]


def test_names_match_the_same_notices_as_comparing_all_with_all():
    offered = [{"id": f"W{n}", "title": "", "severity": "high", "url": "", "updated": f"2026-01-0{n}", "products": p} for n, p in enumerate(
        (["Microsoft 365 Copilot <1.0"], ["Copilot"], ["Microsoft Windows"], ["Acme Copilot Studio", "Microsoft Copilot Studio Server"], ["Studio Microsoft"]), 1)]
    products = vulns._products(offered)
    for name in ("Microsoft Copilot", "Microsoft Copilot Studio", "Windows", "Acme Studio", "Studio Microsoft Copilot"):
        words = tuple(vulns._words(name))
        slow = {a["id"] for a in offered for p in map(vulns._words, a["products"]) if len(p) > 1 and len(words) > 1 and (vulns._within(p, words) or vulns._within(words, p))}
        assert {a["id"] for a in (vulns._about(words, products) if len(words) > 1 else [])} == slow
