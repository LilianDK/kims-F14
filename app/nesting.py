"""Zu tief verschachteltes JSON abweisen, bevor es gelesen wird.

Python liest JSON rekursiv. In manchen Umgebungen, so im gehärteten Image, ist der Speicher dafür aufgebraucht, bevor Python
selbst mit RecursionError abbricht, und der ganze Prozess stürzt ab. FastAPI liest den Inhalt vor der Anmeldung, deshalb prüft Limit jede Anfrage.
"""
import json
import re

MOST = 100          # Ebenen, echte Inhalte haben höchstens etwa zehn
_TEXTS = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"', re.DOTALL)
_OTHER = bytes(set(range(256)) - set(b"[]{}"))


def too_deep(content: bytes) -> bool:
    """Auch True, wenn Klammern nicht zusammenpassen, das ist ohnehin kein JSON."""
    left = _TEXTS.sub(b"", content).translate(None, _OTHER)
    for _ in range(MOST):       # jeder Durchgang entfernt mindestens die innerste Ebene
        if not left:
            return False
        left = left.replace(b"[]", b"").replace(b"{}", b"")
    return bool(left)


class Limit:
    """Anfragen mit JSON prüfen. SBOMs liest sbom.py selbst, sie können groß sein."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or b"json" not in dict(scope["headers"]).get(b"content-type", b"").lower() or "/sboms/" in scope["path"]:
            return await self.app(scope, receive, send)
        body, more = bytearray(), True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body += message.get("body", b"")
            more = message.get("more_body", False)
        if too_deep(bytes(body)):
            answer = json.dumps({"detail": "Die Anfrage enthält kein lesbares JSON."}, ensure_ascii=False).encode()
            await send({"type": "http.response.start", "status": 400, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(answer)).encode())]})
            return await send({"type": "http.response.body", "body": answer})
        waiting = [{"type": "http.request", "body": bytes(body), "more_body": False}]

        async def replay():
            return waiting.pop() if waiting else await receive()
        return await self.app(scope, replay, send)
