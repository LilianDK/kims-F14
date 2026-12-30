"""Aufruf des On-Prem-LLM über die OpenAI-kompatible Schnittstelle, nach dem Muster von quackflow-F14."""
import ssl

import httpx

import config


class LLMError(Exception):
    """Text ist für die Oberfläche."""


def _context() -> ssl.SSLContext:
    """Zertifikate werden immer geprüft. Eine interne Zertifizierungsstelle kommt über LLM_CA_FILE dazu."""
    context = ssl.create_default_context()
    if config.LLM_CA_FILE:
        context.load_verify_locations(config.LLM_CA_FILE)
    return context


async def complete(system: str, user: str) -> str:
    if not config.LLM_BASE_URL:
        raise LLMError("Es ist kein Sprachmodell eingerichtet (LLM_BASE_URL).")
    payload = {"model": config.LLM_MODEL, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if config.LLM_JSON_MODE:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}
    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=_context()) as client:
            r = await client.post(f"{config.LLM_BASE_URL}/chat/completions", json=payload, headers=headers)
        if r.status_code in (401, 403):
            raise LLMError("Der KI-Server lehnt den Zugriff ab. Bitte LLM_API_KEY prüfen.")
        if r.status_code == 404:
            raise LLMError(f"Der KI-Server kennt die Adresse oder das Modell „{config.LLM_MODEL}“ nicht.")
        if r.status_code != 200:
            raise LLMError(f"Der KI-Server meldet Fehler {r.status_code}.")
        content = r.json()["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError
        return content
    except httpx.TimeoutException:
        raise LLMError("Die KI hat nicht rechtzeitig geantwortet.") from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise LLMError("Das Zertifikat des KI-Servers wird nicht anerkannt. Die interne Zertifizierungsstelle steht in LLM_CA_FILE."
                       if "CERTIFICATE_VERIFY_FAILED" in str(exc) else "Der KI-Server ist nicht erreichbar.") from None
    except OSError:
        raise LLMError("Die Datei aus LLM_CA_FILE fehlt oder ist kein gültiges Zertifikat.") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError("Der KI-Server antwortet nicht im erwarteten Format.") from None
