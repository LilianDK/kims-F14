"""Grundschutz++ und die Zuordnung zu ISO 27001 beim BSI herunterladen, einmal in der Woche."""
import json
import logging
import threading
from contextlib import closing
from datetime import timedelta

import config
import inventory
import standards
from vulnfeeds import _client, _now, _words

log = logging.getLogger("uvicorn.error")
EVERY, RETRY = timedelta(days=7), timedelta(hours=2)
_start, _wake, _stop = threading.Lock(), threading.Event(), threading.Event()
state = {"running": False}


def update(force: bool = False) -> None:
    if not _start.acquire(blocking=False):
        return
    try:
        with closing(inventory._connect()) as db:
            known = standards.feed(db)
        last, wait = (known["tried_at"], RETRY) if known["error"] else (known["checked_at"], EVERY)
        if not force and last > (_now() - wait).isoformat():
            return
        state["running"] = True
        try:
            with _client() as client:
                catalog, mapping = (client.get(url).raise_for_status().content for url in (config.STANDARDS_GSPP_URL, config.STANDARDS_LINKS_URL))
            version, found = standards.parse(json.loads(catalog))
            links = standards.parse_links(json.loads(mapping))
            with inventory._lock, closing(inventory._connect()) as db, db:
                standards.store(db, version, found, links, _now().isoformat(timespec="seconds"))
        except Exception as exc:        # der alte Stand bleibt stehen
            log.warning("Grundschutz++: %s: %s", type(exc).__name__, exc)
            with inventory._lock, closing(inventory._connect()) as db, db:
                standards.failed(db, _words(exc), _now().isoformat(timespec="seconds"))
    finally:
        state["running"] = False
        _start.release()


def _loop() -> None:
    while not _stop.is_set():
        try:
            force, _loop.force = _loop.force, False
            update(force)
        except Exception:
            log.exception("Vorgabenkatalog")
        _wake.wait(1800)
        _wake.clear()


_loop.force = False


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="vorgaben", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()


def refresh() -> None:
    _loop.force = state["running"] = True
    _wake.set()
