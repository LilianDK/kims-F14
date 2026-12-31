"""Anmeldung und Rollen aus app-portal (übernommen aus leaper-ARC).

Das Portal setzt nach der Anmeldung das Cookie `portal_session`. Diese App reicht genau dieses Cookie an
`/api/me` des Portals weiter und bekommt Name und Rolle zurück. Eigene Nutzer oder Passwörter gibt es hier nicht.
Ist das Portal nicht erreichbar, wird niemand eingelassen.
"""
from dataclasses import dataclass
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx
from fastapi import HTTPException, Request

import config

COOKIE = "portal_session"


@dataclass(frozen=True)
class User:
    name: str
    role: str  # "admin" oder "user"; die Rolle innerhalb von KIMS steht in access.py

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def session_token(cookie_header: str) -> str | None:
    """Wie im Portal selbst zerlegen: Fremde Cookies auf derselben Domain können SimpleCookie stören."""
    for part in cookie_header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE and value:
            return value.strip('"')
    return None


_shared: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    """Eine Verbindung für alle Anfragen, sonst kostet jede einen neuen Aufbau. Cookies aus Antworten merkt sie sich nie: Die Sitzung einer Person darf nicht in der Anfrage der nächsten landen."""
    global _shared
    if _shared is None or _shared.is_closed:
        _shared = httpx.AsyncClient(timeout=config.PORTAL_TIMEOUT, cookies=CookieJar(DefaultCookiePolicy(allowed_domains=[])))
    return _shared


async def close() -> None:
    global _shared
    if _shared is not None:
        await _shared.aclose()
        _shared = None


async def current_user(request: Request) -> User:
    if config.LOCAL_USER:
        if request.url.hostname not in ("localhost", "127.0.0.1"):
            raise HTTPException(403, "Mit LOCAL_USER antwortet die App nur unter localhost.")
        return User(config.LOCAL_USER, "admin")
    token = session_token(request.headers.get("cookie", ""))
    if not token:
        raise HTTPException(401, "Bitte zuerst im Portal anmelden.")
    try:
        r = await _client().get(f"{config.PORTAL_URL}/api/me", headers={"Cookie": f"{COOKIE}={token}"})
        if r.status_code == 401:
            raise HTTPException(401, "Die Anmeldung ist abgelaufen. Bitte im Portal neu anmelden.")
        r.raise_for_status()
        me = r.json()
        return User(str(me["name"]), str(me["role"]))
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Das Portal ist nicht erreichbar, die Anmeldung kann nicht geprüft werden.") from None
