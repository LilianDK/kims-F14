"""Sprache der Oberfläche, je Anfrage aus dem Cookie.

Texte im Code stehen als Paar an Ort und Stelle: tr("Risiken", "Risks"). Feste Texte, die als Daten vorliegen, also Feldnamen, Hinweise, Kataloge und Meldungen,
stehen mit ihrer englischen Fassung in static/en.json. Dieselbe Datei nutzt static/js/lang.js. Gespeichert und über die API ausgegeben wird immer der deutsche
Wortlaut, übersetzt wird erst beim Anzeigen und in den Dateien zum Herunterladen. So kann eine Übersetzung nie einen gespeicherten Wert überschreiben.
"""
import json
import re
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

COOKIE, LANGUAGES = "kims_lang", ("de", "en")
ENGLISH: dict[str, str] = json.loads((Path(__file__).parent / "static" / "en.json").read_text(encoding="utf-8"))
_now: ContextVar[str] = ContextVar("lang", default="de")


def use(value: str | None) -> None:
    _now.set(value if value in LANGUAGES else "de")


def current() -> str:
    return _now.get()


def tr(de: str, en: str) -> str:
    return en if _now.get() == "en" else de


def _pattern(german: str) -> re.Pattern:
    """Muster mit {} für eingesetzte Werte. Steht wenig fester Text darin, passen nur Zahlen, damit kein fremder Text getroffen wird."""
    parts, fixed = german.split("{}"), german.replace("{}", "")
    value = "(.+?)" if "„" in fixed or len(re.findall(r"[^\W\d_]", fixed)) >= 8 else r"([\d.,]+)"
    return re.compile(value.join(re.escape(p) for p in parts), re.S)


PATTERNS = [(de[0], _pattern(de), en) for de, en in sorted(ENGLISH.items(), key=lambda pair: -len(pair[0])) if "{}" in de]



@lru_cache
def _starting_with(first: str) -> list[tuple[re.Pattern, str]]:
    return [(pattern, english) for start, pattern, english in PATTERNS if start in ("{", first)]


@lru_cache(20000)
def _english(text: str) -> str:
    if text in ENGLISH or not text:
        return ENGLISH.get(text, "")
    for pattern, english in _starting_with(text[0]):
        if match := pattern.fullmatch(text):
            values = iter(match.groups())
            return re.sub(r"\{\}", lambda _: _inserted(next(values)), english)
    if match := re.fullmatch(r"(: |\d+\. |[A-Z]\d? |F-\d+ )?(.+?)( \(\d+\))?", text, re.S):       # ": Zweck" im Verlauf, "4. Zweck" und "A3 Risiken" mit Nummer, "Zweck (3)" als Zwischenüberschrift
        if match[1] or match[3]:
            return (match[1] or "") + _english(match[2]) + (match[3] or "")
    return text


def _inserted(value: str) -> str:
    """Eingesetzter Wert. Aufzählungen Stück für Stück, das längste bekannte zuerst, weil Bezeichnungen selbst Kommas enthalten."""
    if (whole := _english(value)) != value or ", " not in value:
        return whole
    parts, result = value.split(", "), []
    while parts:
        size = next((n for n in range(len(parts), 0, -1) if ", ".join(parts[:n]) in ENGLISH), 1)
        result.append(_english(", ".join(parts[:size])))
        parts = parts[size:]
    return re.sub(r" (bearbeiten|lesen|kein Zugriff|erlaubt)(?=,|$)", lambda m: " " + ENGLISH[m[1]], ", ".join(result))      # „Architect lesen“ in der Historie der Rollen


def word(text: str) -> str:
    """Fester Text in der Sprache der Anfrage. Unbekanntes bleibt, wie es ist."""
    return _english(text) if _now.get() == "en" and isinstance(text, str) else text


def written(text: str) -> str:
    """Text für Dateien zum Herunterladen: mehrzeilige Zellen Zeile für Zeile, Tage in festen Texten als JJJJ-MM-TT, damit Tag und Monat nicht verwechselt werden"""
    if _now.get() != "en" or not isinstance(text, str):
        return text
    english = _english(text)
    if english == text and "\n" in text:
        return "\n".join(map(written, text.split("\n")))
    return re.sub(r"\b(\d\d)\.(\d\d)\.(\d{4})\b", r"\3-\2-\1", english) if english != text or len(text) == 10 else text
