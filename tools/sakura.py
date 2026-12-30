#!/usr/bin/env python3
"""Zeichnet das Hintergrundmuster aus Kirschzweigen nach app/static/img, für hell und dunkel und jede Jahreszeit.

pattern-light-0.svg ist der feste Hauptast. pattern-light-spring-1.svg bis -3.svg tragen die Seitenäste und wiegen sich in wind.css
gegeneinander. Daran hängen im Frühling Blüten, im Sommer und Herbst Blätter, im Winter nichts. Die Äste sind immer dieselben.

Aufruf: python tools/sakura.py      Die Kachel ist 960 x 960 groß und fügt sich nahtlos an (Größe auch in theme.css).
Ein Hauptast läuft schräg durch und trifft am Rand wieder auf sich selbst. Daran hängen Seitenäste mit offenen Blüten, seitlichen
Blüten und Knospen. Anderes Muster: SEED ändern. Farben: COLORS.
"""
import math
import random
from pathlib import Path

SIZE, SEED, LAYERS = 960, 21, 4
IMG = Path(__file__).resolve().parent.parent / "app" / "static" / "img"
# Blütenblätter in zwei Tönen, jeweils mit Rand, dazu Kontur, Staubfäden, Staubbeutel, Kelch und Ast
# Bewusst Ton in Ton mit --bg in theme.css, damit das Muster hinter dem Inhalt zurücktritt
COLORS = {"light": dict(a="#f4f8fc", a2="#ebf1f8", b="#eff4fa", b2="#e6edf6", line="#c3d1e4", thread="#cad7e7", dot="#bfcee1", calyx="#c8d5e6", branch="#cfdbea"),
          "dark": dict(a="#14305c", a2="#122b53", b="#122c55", b2="#10274c", line="#234a86", thread="#22467f", dot="#2a5190", calyx="#0f2446", branch="#11284c")}
# Blätter in zwei Tönen mit Rippe, ebenfalls nah an --bg
LEAVES = {"light": {"summer": dict(a="#cfe0dc", b="#c6d9d6", line="#b1c9c6"), "autumn": dict(a="#e6d9c9", b="#ecd3bb", line="#d3bda4")},
          "dark": {"summer": dict(a="#133a50", b="#11334a", line="#1f5064"), "autumn": dict(a="#3b3442", b="#47373a", line="#5f4a47")}}
LEAF = "M0 0C-2-4-9-8-10-16C-10.500-22-6-28 0-36C6-28 10.500-22 10-16C9-8 2-4 0 0Z"
RIBS = "M0 2L0-32M0-8L-6-14M0-8L6-14M0-15L-7-21M0-15L7-21M0-22L-4-27M0-22L4-27"

PETAL = "M0 0C-6-4-16-12-15-22C-14.500-27-10-31-5-30.500C-3-30.300-1-29.500 0-28C1.200-29.800 4-31 7-30.400C12-29.500 15.500-25 15-20C14-11 6-4 0 0Z"
RIM = "M-15-22C-14.500-27-10-31-5-30.500C-3-30.300-1-29.500 0-28C1.200-29.800 4-31 7-30.400C12-29.500 15.500-25 15-20C12.500-22 10-26.500 6-25C3-24 1-26-2-25C-7-23.500-9-25.500-11-21.500C-12-19.500-14-20-15-22Z"
CALYX = "M0 3C-4 3-5 0-4.500-2C-6-4-8-8-7.500-10C-5-9-3-7-2-5C-1.500-8-0.500-11 0-12C.500-11 1.500-8 2-5C3-7 5-9 7.500-10C8-8 6-4 4.500-2C5 0 4 3 0 3Z"


def petal(tone: str, turn: float, scale: float = 1) -> str:
    return f'<g transform="rotate({turn}) scale({scale * .86:.2f} {scale * 1.06:.2f})"><path d="{PETAL}" class="{tone} l"/><path d="{RIM}" class="{tone}2"/></g>'


def threads(angles: list[float], y: float, lengths: tuple[float, ...]) -> str:
    """Feine, leicht gebogene Staubfäden mit Punkt am Ende"""
    lines = dots = ""
    for n, angle in enumerate(angles):
        length, a = lengths[n % len(lengths)], math.radians(angle)
        ex, ey = math.sin(a) * length, y - math.cos(a) * length
        lines += f"M0 {y}Q{math.sin(a - .25) * length * .6:.1f} {y - math.cos(a - .25) * length * .6:.1f} {ex:.1f} {ey:.1f}"
        dots += f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r=".95"/>'
    return f'<path d="{lines}" class="t"/><g class="d">{dots}</g>'


def symbols() -> str:
    flower = "".join(petal("ab"[n % 2], turn) for n, turn in enumerate([0, 144, 288, 72, 216])) + threads([n * 360 / 17 for n in range(17)], 0, (15, 11, 17, 9))
    side = "".join(petal(t, turn, s) for t, turn, s in (("b", -52, .95), ("b", 54, .95), ("a", -20, 1.02), ("a", 24, 1.0)))
    side += threads([-44, -30, -17, -5, 8, 20, 33, 45], -6, (20, 25, 22, 27)) + f'<path d="{CALYX}" class="c"/>'
    bud = ('<path d="M0 0C-10-4-12-16-7-24C-4-28 1-30 3-28C-1-20-2-8 0 0Z" class="b l"/><path d="M0 0C10-3 13-15 8-24C5-29 0-31-4-27C-6-18-5-7 0 0Z" class="a l"/>'
           f'<path d="{CALYX}" class="c"/>')
    return f'<g id="f">{flower}</g><g id="s">{side}</g><g id="k">{bud}</g>'


def leaves(look: dict) -> str:
    """Blätter an den Stellen der Blüten: f drei, s zwei, k eins"""
    def one(tone, turn, scale):
        return (f'<g transform="rotate({turn}) scale({scale})"><path d="{LEAF}" fill="{look[tone]}" stroke="{look["line"]}" stroke-width=".6"/>'
                f'<path d="{RIBS}" fill="none" stroke="{look["line"]}" stroke-width=".7"/></g>')
    return f'<g id="f">{one("b", 130, .85)}{one("a", 10, 1)}{one("b", -105, .9)}</g><g id="s">{one("b", -38, .9)}{one("a", 28, .95)}</g><g id="k">{one("a", 0, .75)}</g>'


def curve(points: list, steps: int = 14) -> list:
    """Glatte Linie durch alle Punkte (Catmull-Rom)"""
    p = [points[0], *points, points[-1]]
    return [tuple(.5 * (2 * b[i] + (c[i] - a[i]) * t + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * t * t + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * t ** 3) for i in (0, 1))
            for a, b, c, d in zip(p, p[1:], p[2:], p[3:]) for t in (s / steps for s in range(steps))] + [points[-1]]


def branch(line: list, start: float, end: float, rnd: random.Random) -> str:
    """Fläche statt Linie, damit der Ast dünner wird und kleine Knoten hat"""
    left, right = [], []
    for n, (x, y) in enumerate(line):
        (x0, y0), (x1, y1) = line[max(0, n - 1)], line[min(len(line) - 1, n + 1)]
        long = math.hypot(x1 - x0, y1 - y0) or 1
        w = (start + (end - start) * n / (len(line) - 1)) * (1 + (rnd.uniform(-.13, .13) if 1 < n < len(line) - 2 else 0))
        nx, ny = -(y1 - y0) / long * w, (x1 - x0) / long * w
        left.append(f"{x + nx:.1f} {y + ny:.1f}")
        right.append(f"{x - nx:.1f} {y - ny:.1f}")
    return f'<path d="M{"L".join(left + right[::-1])}Z" class="w"/>'


def plan(rnd: random.Random) -> tuple[list, list]:
    """Äste und Blüten an ihren Stellen. Rechnet über den Rand hinweg, damit nichts übereinander liegt."""
    branches, blooms = [], []

    def room(x, y, need):
        return all(math.hypot((x - bx + SIZE / 2) % SIZE - SIZE / 2, (y - by + SIZE / 2) % SIZE - SIZE / 2) > need + size for bx, by, size in ((b[1], b[2], b[5]) for b in blooms))

    def bloom(kind, x, y, scale, turn, need, layer):
        reach = {"f": 29, "s": 24, "k": 13}[kind] * scale
        if not room(x, y, need * reach):
            return False
        blooms.append((kind, x, y, scale, turn, reach, layer))
        return True

    # Hauptast: Anfang und Ende sind auf der Kachel derselbe Punkt, am Übergang läuft er in gleicher Richtung weiter
    main = [(0, 430), (120, 372), (215, 250), (330, 205), (425, 60), (560, -20), (640, -165), (770, -245), (850, -400), (960, -530)]
    line = curve([(-110, 560), *main, (1080, -588)])[14:-14]
    branches.append((line, 7.5, 7.5, 0))
    for i, n in enumerate(range(6, len(line), 22)):         # Blütengruppen auf dem Ast
        (x, y), layer = line[n], 1 + i % (LAYERS - 1)
        bloom("f", x + rnd.uniform(-10, 10), y + rnd.uniform(-10, 10), rnd.uniform(1.25, 1.6), rnd.uniform(0, 72), .8, layer)
        turn = rnd.uniform(0, 6.3)
        bloom("f", x + math.cos(turn) * 62, y + math.sin(turn) * 62, rnd.uniform(1.05, 1.35), rnd.uniform(0, 72), .55, layer)
    for i, n in enumerate(range(4, len(line) - 4, 11)):     # Seitenäste, abwechselnd nach beiden Seiten
        (x, y), (x1, y1), layer = line[n], line[n + 1], 1 + i % (LAYERS - 1)
        ahead, side = math.atan2(y1 - y, x1 - x), 1 if i % 2 else -1
        angle, length = ahead + side * rnd.uniform(.75, 1.25), rnd.uniform(190, 360)
        points = [(x, y)]
        for part in range(1, 5):
            angle += rnd.uniform(-.38, .38)
            points.append((points[-1][0] + math.cos(angle) * length / 4, points[-1][1] + math.sin(angle) * length / 4))
        if not room(*points[-1], 34):
            continue
        shoot = curve(points, 7)
        branches.append((shoot, 4.6, 1.9, layer))
        bloom("f", *points[-1], rnd.uniform(1.15, 1.5), rnd.uniform(0, 72), .6, layer)
        for part in (9, 14, 19, 24):            # Zweige daran, am Ende Blüte oder Knospe
            (sx, sy), (tx, ty) = shoot[part], shoot[part + 1]
            for s in (-1, 1):
                a, reach = math.atan2(ty - sy, tx - sx) + s * rnd.uniform(.6, 1.15), rnd.uniform(38, 74)
                ex, ey = sx + math.cos(a) * reach, sy + math.sin(a) * reach
                kind = rnd.choice("kksssf")
                if bloom(kind, ex, ey, rnd.uniform(1.0, 1.25), rnd.uniform(0, 72) if kind == "f" else math.degrees(a) + 90 + rnd.uniform(-20, 20), .85, layer):
                    mid = ((sx + ex) / 2 + math.sin(a) * 6 * s, (sy + ey) / 2 - math.cos(a) * 6 * s)
                    branches.append((curve([(sx, sy), mid, (ex, ey)], 5), 1.9, 1.3, layer))
    return branches, blooms


def around(x0, y0, x1, y1):
    """Alle Verschiebungen um ganze Kacheln, bei denen etwas davon in der Kachel zu sehen ist"""
    return [(dx, dy) for dx in range(-3 * SIZE, 3 * SIZE + 1, SIZE) for dy in range(-3 * SIZE, 3 * SIZE + 1, SIZE)
            if x1 + dx > 0 and x0 + dx < SIZE and y1 + dy > 0 and y0 + dy < SIZE]


def pattern(c: dict, symbols: str) -> list[str]:
    """Alle Ebenen. Ohne symbols bleiben die Zweige kahl"""
    rnd = random.Random(SEED)
    branches, blooms = plan(rnd)
    layers = [[] for _ in range(LAYERS)]
    for line, start, end, layer in branches:
        shape, xs, ys = branch(line, start, end, rnd), [p[0] for p in line], [p[1] for p in line]
        layers[layer] += [f'<g transform="translate({dx} {dy})">{shape}</g>' for dx, dy in around(min(xs) - 10, min(ys) - 10, max(xs) + 10, max(ys) + 10)]
    for kind, x, y, scale, turn, _, layer in sorted(blooms if symbols else [], key=lambda b: "ksf".index(b[0])):
        r = 34 * scale
        layers[layer] += [f'<use href="#{kind}" transform="translate({x + dx:.1f} {y + dy:.1f}) rotate({turn:.0f}) scale({scale:.2f})"/>' for dx, dy in around(x - r, y - r, x + r, y + r)]
    return [colored(c, f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">{f"<defs>{symbols}</defs>" if n and symbols else ""}{"".join(parts)}</svg>\n') for n, parts in enumerate(layers)]


def colored(c: dict, svg: str) -> str:
    looks = {"a l": f'fill="{c["a"]}" stroke="{c["line"]}" stroke-width=".6"', "b l": f'fill="{c["b"]}" stroke="{c["line"]}" stroke-width=".6"', "a2": f'fill="{c["a2"]}"',
             "b2": f'fill="{c["b2"]}"', "t": f'fill="none" stroke="{c["thread"]}" stroke-width=".7"', "d": f'fill="{c["dot"]}"', "c": f'fill="{c["calyx"]}"', "w": f'fill="{c["branch"]}"'}
    for name, look in looks.items():        # Attribute statt <style>, das verbieten die Sicherheitsregeln der App (CSP)
        svg = svg.replace(f'class="{name}"', look)
    return svg


if __name__ == "__main__":
    for name, colors in COLORS.items():
        for season, hung in {"spring": symbols(), "summer": leaves(LEAVES[name]["summer"]), "autumn": leaves(LEAVES[name]["autumn"]), "winter": ""}.items():
            trunk, *moving = pattern(colors, hung)
            (IMG / f"pattern-{name}-0.svg").write_text(trunk, encoding="utf-8")
            for n, svg in enumerate(moving, start=1):
                (IMG / f"pattern-{name}-{season}-{n}.svg").write_text(svg, encoding="utf-8")
