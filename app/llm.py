"""Aufruf des On-Prem-LLM über die OpenAI-kompatible Schnittstelle, nach dem Muster von quackflow-F14."""
import ssl

import httpx

import config

UNREADABLE = "Der KI-Server antwortet nicht im erwarteten Format."


class LLMError(Exception):
    """Text ist für die Oberfläche."""


def _context() -> ssl.SSLContext:
    """Zertifikate werden immer geprüft. Eine interne Zertifizierungsstelle kommt über LLM_CA_FILE dazu."""
    context = ssl.create_default_context()
    if config.LLM_CA_FILE:
        context.load_verify_locations(config.LLM_CA_FILE)
    return context


async def post(base: str, path: str, payload: dict, key: str = "") -> dict:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=_context()) as client:
            r = await client.post(f"{base}{path}", json=payload, headers=headers)
        if r.status_code in (401, 403):
            raise LLMError("Der KI-Server lehnt den Zugriff ab. Bitte LLM_API_KEY prüfen.")
        if r.status_code == 404:
            raise LLMError(f"Der KI-Server kennt die Adresse oder das Modell „{payload['model']}“ nicht.")
        if r.status_code != 200:
            raise LLMError(f"Der KI-Server meldet Fehler {r.status_code}.")
        return r.json()
    except httpx.TimeoutException:
        raise LLMError("Die KI hat nicht rechtzeitig geantwortet.") from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise LLMError("Das Zertifikat des KI-Servers wird nicht anerkannt. Die interne Zertifizierungsstelle steht in LLM_CA_FILE."
                       if "CERTIFICATE_VERIFY_FAILED" in str(exc) else "Der KI-Server ist nicht erreichbar.") from None
    except OSError:
        raise LLMError("Die Datei aus LLM_CA_FILE fehlt oder ist kein gültiges Zertifikat.") from None
    except ValueError:
        raise LLMError(UNREADABLE) from None


async def complete(system: str, user: str, limit: int = 0) -> str:
    if not config.LLM_BASE_URL:
        raise LLMError("Es ist kein Sprachmodell eingerichtet (LLM_BASE_URL).")
    payload = {"model": config.LLM_MODEL, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if limit:
        payload["max_tokens"] = limit
    if config.LLM_JSON_MODE:
        payload["response_format"] = {"type": "json_object"}
    answer = await post(config.LLM_BASE_URL, "/chat/completions", payload, config.LLM_API_KEY)
    try:
        content = answer["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None
    if not isinstance(content, str):
        raise LLMError(UNREADABLE)
    return content
