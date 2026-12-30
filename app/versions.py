"""Versionen vergleichen. Jede Paketart ordnet ihre Versionen anders, ein Textvergleich würde Lücken übersehen.

compare(art, a, b) liefert -1, 0 oder 1. Eine Version, die sich nicht lesen lässt, ergibt ValueError.
"""
import re

from packaging.version import InvalidVersion, Version


def _sign(a, b) -> int:
    return (a > b) - (a < b)


# ---------- npm, Go, Rust (SemVer) ----------
_SEMVER = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.\d+)*(?:-?([0-9A-Za-z.-]+))?(?:\+.*)?$")


def _semver(text: str):
    m = _SEMVER.match(text)
    if not m:
        raise ValueError(text)
    # Vorabversionen kommen vor der fertigen Version, Zahlen darin vor Wörtern
    pre = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in m[4].split(".")] if m[4] else []
    return tuple(int(x or 0) for x in m.group(1, 2, 3)), not pre, pre


# ---------- Debian und Ubuntu ----------
def _order(c: str) -> int:
    return -1 if c == "~" else ord(c) if c.isalpha() else ord(c) + 256


def _deb_part(a: str, b: str) -> int:
    while a or b:
        x, y = re.match(r"\D*", a)[0], re.match(r"\D*", b)[0]
        a, b = a[len(x):], b[len(y):]
        for i in range(max(len(x), len(y))):
            p, q = _order(x[i]) if i < len(x) else 0, _order(y[i]) if i < len(y) else 0
            if p != q:
                return _sign(p, q)
        x, y = re.match(r"\d*", a)[0], re.match(r"\d*", b)[0]
        a, b = a[len(x):], b[len(y):]
        if int(x or 0) != int(y or 0):
            return _sign(int(x or 0), int(y or 0))
    return 0


def _deb(text: str) -> tuple[int, str, str]:
    epoch, colon, rest = text.partition(":")
    if not colon:
        epoch, rest = "0", text
    if not epoch.isdigit() or not rest or " " in rest:
        raise ValueError(text)
    upstream, dash, revision = rest.rpartition("-")
    return int(epoch), upstream if dash else rest, revision if dash else ""


# ---------- Red Hat ----------
def _rpm_part(a: str, b: str) -> int:
    tokens = [re.findall(r"\d+|[A-Za-z]+|~|\^", x) for x in (a, b)]
    for i in range(max(map(len, tokens))):
        x, y = (t[i] if i < len(t) else "" for t in tokens)
        if x == y:
            continue
        for mark, low in (("~", True), ("^", False)):
            if mark in (x, y):
                other = y if x == mark else x
                first = -1 if low or other else 1       # ~ steht vor allem, ^ nur nach dem Ende
                return first if x == mark else -first
        if not x or not y:
            return 1 if x else -1
        if x.isdigit() != y.isdigit():
            return 1 if x.isdigit() else -1
        result = _sign(int(x), int(y)) if x.isdigit() else _sign(x, y)
        if result:
            return result
    return 0


# ---------- Alpine ----------
_APK = re.compile(r"(\d+(?:\.\d+)*)([a-z]?)((?:_[a-z]+\d*)*)(?:~[0-9a-f]+)?(?:-r(\d+))?$")
_SUFFIX = {"alpha": -4, "beta": -3, "pre": -2, "rc": -1, "cvs": 1, "svn": 2, "git": 3, "hg": 4, "p": 5}


def _apk(text: str):
    m = _APK.match(text)
    if not m:
        raise ValueError(text)
    suffixes = [(_SUFFIX.get(name, 0), int(n or 0)) for name, n in re.findall(r"_([a-z]+)(\d*)", m[3])]
    return [int(x) for x in m[1].split(".")], m[2], [*suffixes, (0, 0)], int(m[4] or 0)


def compare(kind: str, a: str, b: str) -> int:
    if a == b:
        return 0
    if kind == "pypi":
        try:
            return _sign(Version(a), Version(b))
        except InvalidVersion as exc:
            raise ValueError(str(exc)) from None
    if kind in ("npm", "golang", "cargo"):
        return _sign(_semver(a), _semver(b))
    if kind == "apk":
        return _sign(_apk(a), _apk(b))
    x, y = _deb(a), _deb(b)             # Debian, Red Hat und einfache Zahlen mit Punkten
    part = _rpm_part if kind == "rpm" else _deb_part
    return _sign(x[0], y[0]) or part(x[1], y[1]) or part(x[2], y[2])


def affected(kind: str, version: str, events: list[list[str]]) -> tuple[bool, str]:
    """Liegt version im betroffenen Bereich, und ab welcher Version ist die Lücke behoben ("" = noch nicht)?
    events: [["introduced", v], ["fixed", v], ["last", v]], in der Reihenfolge der Quelle."""
    inside, fixed = False, ""
    for what, at in events:
        order = 1 if at == "0" else compare(kind, version, at)
        if what == "introduced" and order >= 0:
            inside, fixed = True, ""
        elif what == "after" and order > 0:
            inside, fixed = True, ""
        elif what == "fixed":
            if order >= 0:
                inside = False
            elif inside and not fixed:
                fixed = at
        elif what == "last" and order > 0:
            inside = False
    return inside, fixed if inside else ""
