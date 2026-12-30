"""Listen aus dem Internet im Hintergrund laden. Gemeinsame Grundlage von vulnfeeds.py und standardfeed.py."""
import logging
import threading
from datetime import datetime, timezone

import httpx

log = logging.getLogger("uvicorn.error")


def client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(60, connect=20), follow_redirects=True, headers={"User-Agent": "KIMS"})


def now() -> datetime:
    return datetime.now(timezone.utc)


def ago(span) -> str:
    """Zeitpunkt in der Form, in der er in der Datenbank steht"""
    return (now() - span).isoformat()


def words(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"{exc.request.url.host} antwortet mit Fehler {exc.response.status_code}."
    if isinstance(exc, httpx.HTTPError):
        return "Keine Verbindung. Ist der Rechner online, und lässt die Firewall die Adresse zu?"
    return "Die Liste ließ sich nicht lesen."


class Loop:
    """Ruft update(force) beim Start auf, dann in festem Abstand und sofort nach wake oder refresh."""

    def __init__(self, name: str, seconds: int, update):
        self.name, self.seconds, self.update = name, seconds, update
        self.busy, self.stopped = threading.Lock(), threading.Event()
        self._wake, self._force = threading.Event(), False

    def _run(self) -> None:
        while not self.stopped.is_set():
            try:
                force, self._force = self._force, False
                self.update(force)
            except Exception:
                log.exception(self.name)
            self._wake.wait(self.seconds)
            self._wake.clear()

    def start(self) -> None:
        self.stopped.clear()
        threading.Thread(target=self._run, name=self.name, daemon=True).start()

    def stop(self) -> None:
        self.stopped.set()
        self._wake.set()

    def wake(self) -> None:
        """Nachsehen, ob etwas fällig ist"""
        self._wake.set()

    def refresh(self) -> None:
        """Sofort laden, zum Beispiel per Knopf"""
        self._force = True
        self._wake.set()
