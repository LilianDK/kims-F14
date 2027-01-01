"""Farben in theme.css: Kontraste nach WCAG 2.2 AA in hell und dunkel, 4,5:1 für Text und 3:1 für Bedienelemente und Zeichen."""
import re
from pathlib import Path

import main
import pytest

STYLES = Path(main.__file__).parent / "static/css"      # im fertigen Image liegt die App nicht neben den Tests
CSS = (STYLES / "theme.css").read_text(encoding="utf-8")


def _block(heading: str) -> dict:
    start = CSS.index(heading)
    return dict(re.findall(r"(--[\w-]+): *([^;]+);", CSS[start:CSS.index("\n}", start)]))


LIGHT = _block("5. Farbschema") | _block("6. Farben hell")
THEMES = {"hell": LIGHT, "dunkel": LIGHT | _block("7. Farben dunkel")}
SURFACES = ("--panel", "--surface", "--surface-2", "--stripe", "--row-hover", "--input")
BADGES = [name for name in LIGHT if name.startswith(("--grade-", "--risk-", "--ai", "--human"))]
PAIRS = ([(text, back, 4.5) for text in ("--text", "--muted", "--link", "--heading", "--warn", "--severe") for back in SURFACES]
         + [(text, back, 4.5) for text, back in (("--on-pattern", "--bg"), ("--heading", "--bg"), ("--on-primary", "--primary"), ("--on-primary", "--primary-hover"),
                                                 ("--topbar-text", "--topbar"), ("--topbar-muted", "--topbar"), ("--on-notice", "--notice"), ("--on-severe", "--severe"), ("--on-level-4", "--level-4"))]
         + [("--on-level", f"--level-{n}", 4.5) for n in (1, 2, 3)] + [("--on-badge", back, 4.5) for back in BADGES]
         + [(mark, back, 3) for mark in ("--control-line", "--primary", "--graph-model") for back in ("--panel", "--surface", "--input", "--stripe")]
         + [(mark, "--panel", 3) for mark in LIGHT if mark.startswith("--tone-")] + [("--primary", "--bg", 3)])


def _rgb(theme: dict, name: str) -> tuple:
    value = theme[name]
    if inner := re.match(r"var\((.+)\)", value):
        return _rgb(theme, inner[1])
    if parts := re.match(r"rgba\((\d+), (\d+), (\d+)", value):
        return tuple(int(p) for p in parts.groups())
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _light(color: tuple) -> float:
    return sum(share * (c / 255 / 12.92 if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4) for share, c in zip((0.2126, 0.7152, 0.0722), color))


def contrast(theme: dict, one: str, two: str) -> float:
    low, high = sorted((_light(_rgb(theme, one)), _light(_rgb(theme, two))))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", THEMES)
def test_contrast(name):
    weak = [(a, b, round(contrast(THEMES[name], a, b), 2)) for a, b, least in PAIRS if contrast(THEMES[name], a, b) < least]
    assert not weak


def test_colors_live_in_one_file():
    """Farben stehen nur in theme.css. Ausnahme ist die Folie, sie sieht in hell und dunkel gleich aus, und der Druck."""
    for file in ("base", "layout", "wind"):
        found = re.findall(r"#[0-9a-fA-F]{6}\b", (STYLES / f"{file}.css").read_text(encoding="utf-8"))
        assert not found, file
