"""Grundschutz++ und die Zuordnung zu ISO 27001 beim BSI herunterladen, einmal in der Woche."""
import json
from datetime import timedelta

import config
import standards
import store
from feed import Loop, ago, client, log, words

EVERY, RETRY = timedelta(days=7), timedelta(hours=2)
state = {"running": False}


def update(force: bool = False) -> None:
    if not loop.busy.acquire(blocking=False):
        return
    try:
        with store.reading() as db:
            known = standards.feed(db)
        last, wait = (known["tried_at"], RETRY) if known["error"] else (known["checked_at"], EVERY)
        if not force and last > ago(wait):
            return
        state["running"] = True
        try:
            with client() as http:
                catalog, mapping = (http.get(url).raise_for_status().content for url in (config.STANDARDS_GSPP_URL, config.STANDARDS_LINKS_URL))
            version, found = standards.parse(json.loads(catalog))
            links = standards.parse_links(json.loads(mapping))
            with store.writing() as db:
                standards.store(db, version, found, links, store.now())
        except Exception as exc:        # der alte Stand bleibt stehen
            log.warning("Grundschutz++: %s: %s", type(exc).__name__, exc)
            with store.writing() as db:
                standards.failed(db, words(exc), store.now())
    finally:
        state["running"] = False
        loop.busy.release()


loop = Loop("Vorgabenkatalog", 1800, update)


def refresh() -> None:
    state["running"] = True             # die Oberfläche fragt sofort nach dem Knopf danach
    loop.refresh()
