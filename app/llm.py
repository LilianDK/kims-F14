"""Aufruf des On-Prem-LLM über die OpenAI-kompatible Schnittstelle, nach dem Muster von quackflow-F14."""
import ssl

import httpx

import config
import settings
from lang import tr



def unreadable() -> str:
    return tr("Der KI-Server antwortet nicht im erwarteten Format.", "The AI server does not answer in the expected format.")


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
        async with httpx.AsyncClient(timeout=settings.get("llm_timeout"), verify=_context()) as client:
            r = await client.post(f"{base}{path}", json=payload, headers=headers)
        if r.status_code in (401, 403):
            raise LLMError(tr("Der KI-Server lehnt den Zugriff ab. Bitte den API-Schlüssel prüfen (Verwaltung, KI und Suche).", "The AI server denies access. Please check the API key (Administration, AI and search)."))
        if r.status_code == 404:
            raise LLMError(tr(f"Der KI-Server kennt die Adresse oder das Modell „{payload['model']}“ nicht.", f"The AI server does not know the address or the model “{payload['model']}”."))
        if r.status_code != 200:
            raise LLMError(tr(f"Der KI-Server meldet Fehler {r.status_code}.", f"The AI server reports error {r.status_code}."))
        return r.json()
    except httpx.TimeoutException:
        raise LLMError(tr("Die KI hat nicht rechtzeitig geantwortet.", "The AI did not answer in time.")) from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise LLMError(tr("Das Zertifikat des KI-Servers wird nicht anerkannt. Die interne Zertifizierungsstelle steht in LLM_CA_FILE.", "The certificate of the AI server is not trusted. The internal certificate authority is set in LLM_CA_FILE.")
                       if "CERTIFICATE_VERIFY_FAILED" in str(exc) else tr("Der KI-Server ist nicht erreichbar.", "The AI server cannot be reached.")) from None
    except OSError:
        raise LLMError(tr("Die Datei aus LLM_CA_FILE fehlt oder ist kein gültiges Zertifikat.", "The file from LLM_CA_FILE is missing or not a valid certificate.")) from None
    except ValueError:
        raise LLMError(unreadable()) from None


async def complete(system: str, user: str, limit: int = 0, plain: bool = False) -> str:
    """plain: Die Antwort ist Text und kein JSON"""
    if not settings.get("llm_url"):
        raise LLMError(tr("Es ist kein Sprachmodell eingerichtet. Die Adresse steht in der Verwaltung unter „KI und Suche“.", "No language model is set up. The address is set in the administration under “AI and search”."))
    payload = {"model": settings.get("llm_model"), "temperature": settings.get("llm_temperature"), "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if limit:
        payload["max_tokens"] = limit
    if settings.get("llm_json") and not plain:
        payload["response_format"] = {"type": "json_object"}
    answer = await post(settings.get("llm_url"), "/chat/completions", payload, settings.get("llm_api_key"))
    try:
        content = answer["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None
    if not isinstance(content, str):
        raise LLMError(unreadable())
    return content
