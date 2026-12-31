"""Gemeinsames der Schnittstellen: wer angemeldet ist, was die Person sieht und wie Dateien ausgeliefert werden"""
import os
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

import access
import inventory
import texts
from access import Access, current_access
from lang import tr

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

LoggedIn = Annotated[Access, Depends(current_access)]


def _admin(user: LoggedIn) -> Access:
    if not user.is_admin:
        raise HTTPException(403, "Das darf nur ein Admin.")
    return user


Admin = Annotated[Access, Depends(_admin)]


def editable(user: Access, prefix: str, values: dict, but: tuple = ()) -> None:
    """Jedes mitgeschickte Feld braucht das Recht, es zu bearbeiten. Unveränderte Werte sind keine Ausnahme, sonst ließen sich gesperrte erraten."""
    user.need(*[f"{prefix}.{k}" for k in values if k not in but and f"{prefix}.{k}" in access.BY_ID])


def visible(user: Access) -> list[dict]:
    """Alle Anwendungen, die die Person sieht, je mit den Feldern, die sie lesen darf"""
    return texts.show([access.view(user, s) for s in inventory.list_all() if user.covers(s["id"])])


def detailed(user: Access) -> list[dict]:
    """Wie visible(), dazu Dokumentation, Datensätze, Risikoprüfung, Maßnahmen und Verlauf"""
    if user.scope == "all":
        return texts.show([access.view(user, s) for s in inventory.each()])
    return texts.show([access.view(user, inventory.get(s["id"])) for s in inventory.list_all() if user.covers(s["id"])])       # hier sind es wenige


def body(limit):
    """Hochgeladene Datei lesen und abbrechen, sobald sie zu groß wird. limit: Funktion, die die Grenze in Bytes nennt"""
    async def read(request: Request) -> bytes:
        content, most = bytearray(), limit()
        async for chunk in request.stream():
            content += chunk
            if len(content) > most:
                raise HTTPException(413, f"Die Datei ist zu groß (höchstens {most // 1024 // 1024} MB).")
        return bytes(content)
    return read


def download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


NAMES = {"datenkatalog": "data-catalogue", "vorgaben": "requirements", "auswirkung": "impact", "sicherheitsluecken": "vulnerabilities", "antwort": "answer", "ki-anwendungen": "ai-applications", "aenderungsprotokoll": "change-log"}


def excel(content: bytes, name: str) -> Response:
    name = tr(name, NAMES[name])
    return download(content, XLSX, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
