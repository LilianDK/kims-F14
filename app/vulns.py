"""Bekannte Sicherheitslücken: Abgleich der SBOMs mit OSV.dev, NVD und der Liste ausgenutzter Lücken der CISA.

Der Abgleich läuft nur hier. vulnfeeds.py lädt ganze Listen herunter, Namen von Paketen verlassen die App nie.
Gespeichert werden aus den Listen nur Einträge zu Paketen, die in einer SBOM stehen. Dazu kommen von Hand erfasste Lücken.
Was sich nicht prüfen lässt, steht in unchecked: "nicht prüfbar" ist etwas anderes als "nicht betroffen".
"""
import json
import re
from collections import Counter

import sbom
import versions

SEVERITIES = {"critical": "kritisch", "high": "hoch", "medium": "mittel", "low": "gering", "unknown": "ohne Angabe"}
RANK = {s: i for i, s in enumerate(SEVERITIES)}
KEV, NVD, CERT = "CISA", "NVD", "CERT-Bund"
LABELS = {"PyPI": "OSV: Python", "npm": "OSV: JavaScript", "Go": "OSV: Go", "crates.io": "OSV: Rust", "Debian": "OSV: Debian", "Ubuntu": "OSV: Ubuntu", "Alpine": "OSV: Alpine",
          "Red Hat": "OSV: Red Hat", NVD: "NVD: Laufzeiten", KEV: "CISA: ausgenutzte Lücken", CERT: "CERT-Bund: Sicherheitshinweise"}
_LANGUAGES = {"pypi": "PyPI", "npm": "npm", "golang": "Go", "cargo": "crates.io"}
# Laufzeiten und Server, die als Image oder als einzelne Datei in einer SBOM stehen: Name -> (Hersteller:Produkt in der NVD, nötige Stellen der Version)
RUNTIMES = {"python": ("python:python", 3), "node": ("nodejs:node.js", 3), "nodejs": ("nodejs:node.js", 3), "redis": ("redis:redis", 3), "postgres": ("postgresql:postgresql", 2),
            "postgresql": ("postgresql:postgresql", 2), "mongo": ("mongodb:mongodb", 3), "mongodb": ("mongodb:mongodb", 3), "clickhouse-server": ("clickhouse:clickhouse", 3),
            "ollama": ("ollama:ollama", 3), "langfuse": ("langfuse:langfuse", 3), "nginx": ("f5:nginx", 3), "openssl": ("openssl:openssl", 3), "openjdk": ("oracle:openjdk", 1), "busybox": ("busybox:busybox", 3)}

TABLES = """
    CREATE TABLE IF NOT EXISTS vuln_records (
        feed TEXT NOT NULL, record TEXT NOT NULL, area TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (feed, record, area, name)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS vuln_feeds (
        feed TEXT PRIMARY KEY, data_at TEXT NOT NULL, full_at TEXT NOT NULL, checked_at TEXT NOT NULL, tried_at TEXT NOT NULL, error TEXT NOT NULL, covered TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS vuln_manual (
        id TEXT PRIMARY KEY, cve TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, since TEXT NOT NULL, fixed TEXT NOT NULL,
        severity TEXT NOT NULL, summary TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS vuln_cleared (
        id TEXT PRIMARY KEY, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE, vuln TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        version TEXT NOT NULL, reason TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, UNIQUE (system_id, vuln, kind, name, version));
"""


# ---------- Wo ein Paket nachgeschlagen wird ----------
def _distro(kind: str, distro: str) -> tuple[str, str] | None:
    """debian-13.8 -> ("Debian", "Debian:13"). None: Dafür gibt es keine frei nutzbare Liste."""
    name, _, version = distro.partition("-")
    major, minor = (version.split(".") + ["", ""])[:2]
    if kind == "deb" and name in ("debian", "dhi") and major:      # dhi: gehärtete Images auf Debian-Basis
        return "Debian", f"Debian:{major}"
    if kind == "deb" and name == "ubuntu" and minor:
        return "Ubuntu", f"Ubuntu:{major}.{minor}"
    if kind == "apk" and name == "alpine" and minor:
        return "Alpine", f"Alpine:v{major}.{minor}"
    if kind == "rpm" and name in ("rhel", "redhat") and major:
        return "Red Hat", f"Red Hat:{major}"
    return None


def area_of(ecosystem: str) -> str:
    """Bezeichnung aus OSV auf die eigene Kurzform: Ubuntu:Pro:20.04:LTS -> Ubuntu:20.04, Red Hat:enterprise_linux:9::baseos -> Red Hat:9"""
    if ecosystem.startswith("Ubuntu:"):
        m = re.search(r":(\d\d\.\d\d)", ecosystem)
        return f"Ubuntu:{m[1]}" if m and "FIPS" not in ecosystem and "Realtime" not in ecosystem else ""
    if ecosystem.startswith("Red Hat:"):
        m = re.match(r"Red Hat:enterprise_linux:(\d+)(?:\.\d+)?::", ecosystem)
        return f"Red Hat:{m[1]}" if m else ""
    return ecosystem


def _places(c) -> tuple[list[tuple[str, str, str, str, str]], str]:
    """([(Liste, Bereich, Name dort, Art des Vergleichs, Version)], Grund falls nicht prüfbar)"""
    kind, name, version = c["kind"], c["name"], c["version"]
    if kind in _LANGUAGES:
        if not version:
            return [], "ohne Version in der SBOM"
        return [(_LANGUAGES[kind], _LANGUAGES[kind], name, kind, version.removeprefix("v") if kind == "golang" else version)], ""
    if kind in ("deb", "apk", "rpm"):
        if not version:
            return [], "ohne Version in der SBOM"
        if not c["distro"]:
            return [], "Systempakete ohne Angabe der Distribution, bitte die SBOM neu hochladen"
        source, _, source_version = c["source"].partition("@")
        if kind == "rpm" or not source:       # Red Hat nennt die einzelnen Pakete, die anderen das Quellpaket
            source, source_version = name, version
        found = [_distro(kind, d) for d in c["distro"].split(",")]
        lost = sorted({d.partition("-")[0].capitalize() for d, f in zip(c["distro"].split(","), found) if not f})
        return [(*f, source, kind, source_version or version) for f in found if f], f"{', '.join(lost)}: dafür gibt es keine frei nutzbare Liste" if lost else ""
    if kind in ("container", "other"):
        runtime = RUNTIMES.get(name.rpartition("/")[2].lower())
        if runtime:
            product, parts = runtime
            m = re.match(r"v?(\d+(?:\.\d+)*)", version)
            if m and m[1].count(".") + 1 >= parts:
                return [(NVD, "cpe", product, "cpe", m[1])], ""
            return [], f"Laufzeit {name.rpartition('/')[2]} {version}: genaue Version fehlt".replace("  ", " ")
    return [], {"model": "", "os": "", "container": ""}.get(kind, "Bestandteile ohne Paketquelle")


PACKAGE = ("kind", "name", "version", "source", "distro")


def _components(db) -> list[dict]:
    """Jedes Paket einmal, mit allen Anwendungen, in denen es steckt. Bei vielen Anwendungen wiederholen sich fast alle."""
    owner = dict(db.execute("SELECT id, system_id FROM sboms").fetchall())
    result: dict[tuple, dict] = {}
    cursor = db.cursor()
    cursor.row_factory = None           # einfache Tupel, hier kommen schnell eine Million Zeilen
    for sbom_id, *package in cursor.execute(f"SELECT sbom_id, {', '.join(PACKAGE)} FROM components"):
        if sbom_id in owner:
            result.setdefault(tuple(package), {})[owner[sbom_id]] = None
    return [{**dict(zip(PACKAGE, package)), "systems": list(systems)} for package, systems in result.items()]


_wanted: tuple = ("", {})


def wanted(db) -> dict[str, set[tuple[str, str]]]:
    """Je Liste die Pakete, zu denen Einträge gebraucht werden. Bleibt in der App, und bis sich eine SBOM ändert auch im Speicher: nur lesen."""
    global _wanted
    if _wanted[0] != (now := sbom.stamp(db)):
        _wanted = (now, _read_wanted(db))
    return _wanted[1]


def _read_wanted(db) -> dict[str, set[tuple[str, str]]]:
    result: dict[str, set] = {KEV: set(), CERT: set()}
    for c in _components(db):
        for feed, area, name, _, _ in _places(c)[0]:
            result.setdefault(feed, set()).add((area, name))
    return result


# ---------- Ablage ----------
def feeds(db) -> dict[str, dict]:
    return {r["feed"]: dict(r) for r in db.execute("SELECT * FROM vuln_feeds")}


def store(db, feed: str, rows: list[tuple], covered, data_at: str, at: str, *, full: bool, gone: list[str] = ()) -> None:
    """rows: [(Kennung, Bereich, Name, Eintrag)]. full ersetzt alles, sonst nur die geänderten Einträge aus gone."""
    if full:
        db.execute("DELETE FROM vuln_records WHERE feed = ?", (feed,))
    db.executemany("DELETE FROM vuln_records WHERE feed = ? AND record = ?", [(feed, g) for g in gone])
    db.executemany("INSERT OR REPLACE INTO vuln_records VALUES (?, ?, ?, ?, ?)", [(feed, r, a, n, json.dumps(d, ensure_ascii=False)) for r, a, n, d in rows])
    old = feeds(db).get(feed, {})
    db.execute("INSERT OR REPLACE INTO vuln_feeds VALUES (?, ?, ?, ?, ?, '', ?)",
               (feed, data_at, at if full else old.get("full_at", at), at, at, json.dumps(sorted(covered))))


def failed(db, feed: str, error: str, at: str) -> None:
    """Die alten Daten bleiben, checked_at zeigt weiter den letzten Erfolg."""
    db.execute("INSERT OR IGNORE INTO vuln_feeds VALUES (?, '', '', '', '', '', '[]')", (feed,))
    db.execute("UPDATE vuln_feeds SET error = ?, tried_at = ? WHERE feed = ?", (error[:300], at, feed))


def covered(feed: dict | None) -> set[tuple[str, str]]:
    return {tuple(x) for x in json.loads(feed["covered"])} if feed else set()


# ---------- Schweregrad ----------
_V3 = {"AV": {"N": .85, "A": .62, "L": .55, "P": .2}, "AC": {"L": .77, "H": .44}, "UI": {"N": .85, "R": .62}, "C": {"H": .56, "L": .22, "N": 0}}
_PR = {"U": {"N": .85, "L": .62, "H": .27}, "C": {"N": .85, "L": .68, "H": .5}}


def cvss3(vector: str) -> float | None:
    """Grundwert nach CVSS 3.1 aus einer Zeile wie CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"""
    try:
        m = dict(p.split(":") for p in vector.split("/")[1:])
        changed = m["S"] == "C"
        iss = 1 - (1 - _V3["C"][m["C"]]) * (1 - _V3["C"][m["I"]]) * (1 - _V3["C"][m["A"]])
        impact = 7.52 * (iss - .029) - 3.25 * (iss - .02) ** 15 if changed else 6.42 * iss
        if impact <= 0:
            return 0.0
        total = min((impact + 8.22 * _V3["AV"][m["AV"]] * _V3["AC"][m["AC"]] * _PR[m["S"]][m["PR"]] * _V3["UI"][m["UI"]]) * (1.08 if changed else 1), 10)
        tenth = round(total * 100000)       # aufrunden auf eine Stelle, wie in der Norm beschrieben
        return tenth / 100000 if tenth % 10000 == 0 else (tenth // 10000 + 1) / 10
    except (KeyError, ValueError):
        return None


def level(score: float) -> str:
    return "critical" if score >= 9 else "high" if score >= 7 else "medium" if score >= 4 else "low"


WORDS = {"critical": "critical", "high": "high", "important": "high", "moderate": "medium", "medium": "medium", "low": "low", "negligible": "low", "unimportant": "low"}


# ---------- Abgleich ----------
def _hit(kind: str, version: str, data: dict) -> tuple[bool, str]:
    """Betroffen, und ab welcher Version behoben"""
    if version in data["versions"]:
        fixes = [v for events in data["ranges"] for what, v in events if what == "fixed"]
        return True, next((f for f in fixes if versions.compare(kind, version, f) < 0), "")
    module = re.search(r"\.module[+_]", version) if kind == "rpm" else None
    for events in data["ranges"]:
        if module and any(v != "0" and versions._deb(v)[1].split(".")[0] != versions._deb(version)[1].split(".")[0] for _, v in events):
            continue        # Module von Red Hat gibt es in mehreren Linien nebeneinander, etwa nodejs 22 und 24
        inside, fixed = versions.affected(kind, version, events)
        if inside:
            return True, fixed
    return False, ""


def _names(record: str, data: dict) -> list[str]:
    """Unter welcher Kennung eine Lücke geführt wird: CVE, sonst GHSA, sonst die eigene der Quelle"""
    known = [record, *data["aliases"]]
    return sorted({x for x in known if x.startswith("CVE-")}) or sorted(x for x in known if x.startswith("GHSA-"))[:1] or [record]


def add_manual(db, new_id: str, m: dict, user: str, at: str) -> None:
    """Lücke von Hand erfassen, etwa wenn sie in keiner Liste steht. ValueError mit Text für die Oberfläche."""
    m = {k: v.strip() for k, v in m.items()}
    if not m["cve"] or not m["name"] or not m["summary"]:
        raise ValueError("Kennung, Paket und Beschreibung sind nötig.")
    if m["severity"] not in SEVERITIES or not db.execute("SELECT 1 FROM components WHERE kind = ? AND name = ? COLLATE NOCASE", (m["kind"], m["name"])).fetchone():
        raise ValueError("Dieses Paket steht in keiner SBOM. Art und Name müssen genau so lauten wie in der Tabelle der Pakete.")
    if any(len(v) > n for v, n in ((m["cve"], 60), (m["name"], 300), (m["since"], 100), (m["fixed"], 100), (m["summary"], 1000))):
        raise ValueError("Eine Angabe ist zu lang.")
    for v in filter(None, (m["since"], m["fixed"])):
        try:
            versions.compare(_scheme(m["kind"]), v, "0")
        except ValueError:
            raise ValueError(f"Die Version „{v}“ lässt sich nicht lesen.") from None
    cve = m["cve"].upper() if m["cve"].lower().startswith("cve-") else m["cve"]
    db.execute("INSERT INTO vuln_manual VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, cve, m["kind"], m["name"], m["since"], m["fixed"], m["severity"], m["summary"], user, at))


def _scheme(kind: str) -> str:
    return kind if kind in (*_LANGUAGES, "deb", "apk", "rpm") else "cpe"


# ---------- Hinweise von CERT-Bund ----------
def advisories(db) -> list[dict]:
    return [{"id": r["record"], **json.loads(r["data"])} for r in db.execute("SELECT record, data FROM vuln_records WHERE feed = ?", (CERT,))]


def _words(name: str) -> list[str]:
    """Wörter eines Produktnamens ohne Versionen und Zahlen: „Microsoft 365 Copilot <1.0.3“ heißt woanders „Microsoft Copilot“."""
    return [w for w in re.findall(r"[a-z0-9äöüß]+", re.split(r"[<>]", name.lower())[0]) if not w.isdigit()]


def _within(short: list[str], long: list[str]) -> bool:
    """Kommen alle Wörter in dieser Reihenfolge vor?"""
    rest = iter(long)
    return all(w in rest for w in short)


_known: tuple = (None, {}, {})      # Stand der Meldungen, Produkte daraus und Treffer je Name


def notices(db) -> dict[str, list[dict]]:
    """Anwendungen ohne SBOM, meist eingekaufte, lassen sich nur nach dem Namen vergleichen. Ob die eigene Version betroffen ist, bleibt offen."""
    global _known
    names = {r["id"]: tuple(_words(json.loads(r["data"])["name"])) for r in db.execute("SELECT id, data FROM systems WHERE id NOT IN (SELECT system_id FROM sboms)")}
    feed = db.execute("SELECT checked_at, data_at FROM vuln_feeds WHERE feed = ?", (CERT,)).fetchone()
    stamp = (tuple(feed or ()), db.execute("PRAGMA database_list").fetchone()["file"])
    if _known[0] != stamp:
        _known = (stamp, _products(advisories(db)), {})
    _, products, found = _known
    for name in {n for n in names.values() if len(n) > 1} - found.keys():
        found[name] = _about(name, products)
    return {i: list(found[name]) for i, name in names.items() if found.get(name)}


def _products(advisories_: list[dict]) -> dict[str, dict[tuple, list[dict]]]:
    """Meldungen je Produkt, zu finden über jedes Wort des Produktnamens"""
    products: dict[tuple, list[dict]] = {}
    for a in advisories_:
        for p in {p for p in map(tuple, map(_words, a["products"])) if len(p) > 1}:       # ein einzelnes Wort trifft zu viel
            products.setdefault(p, []).append({k: a[k] for k in ("id", "title", "severity", "url", "updated")})
    result: dict[str, dict[tuple, list[dict]]] = {}
    for p, meant in products.items():
        for word in p:
            result.setdefault(word, {})[p] = meant
    return result


def _about(name: tuple, products: dict[str, dict[tuple, list[dict]]]) -> list[dict]:
    """Meldungen zu einem Namen, neueste zuerst. Wer passt, hat mindestens ein Wort gemeinsam."""
    near = {p: meant for word in name for p, meant in products.get(word, {}).items()}
    hits = {a["id"]: a for p, meant in near.items() if _within(p, name) or _within(name, p) for a in meant}
    return sorted(sorted(hits.values(), key=lambda a: a["id"]), key=lambda a: a["updated"], reverse=True)


def cleared(db) -> dict[tuple, dict]:
    """Als „nicht betroffen“ gekennzeichnete Funde: (Lücke, Art, Paket, Version, Anwendung). Eine neue Paketversion trifft die Kennzeichnung nicht mehr."""
    return {(r["vuln"], r["kind"], r["name"], r["version"], r["system_id"]): dict(r) for r in db.execute("SELECT * FROM vuln_cleared ORDER BY at DESC")}


def split(found: dict, marks: dict[tuple, dict]) -> dict:
    """Gekennzeichnete Funde aus „findings“ in eine eigene Liste „cleared“ verschieben. So zählen Tabelle, Graph, PDF und Excel nur offene."""
    if not marks:
        return {**found, "cleared": []}
    findings, done = [], []
    for f in found["findings"]:
        hits = []
        for h in f["hits"]:
            key = (f["id"], h["kind"], h["name"], h["version"])
            done += [{"severity": f["severity"], "score": f["score"], "exploited": f["exploited"], **marks[(*key, i)]} for i in h["systems"] if (*key, i) in marks]
            if rest := [i for i in h["systems"] if (*key, i) not in marks]:
                hits.append({**h, "systems": rest})
        if hits:
            findings.append({**f, "hits": hits})
    return {**found, "findings": findings, "cleared": done}


_cache: tuple = (None, None)


def result(db) -> dict:
    """{"findings", "unchecked"} über alle Anwendungen. Gerechnet wird nur, wenn sich SBOMs, Listen oder Handeinträge geändert haben."""
    global _cache
    stamp = json.dumps([[tuple(r) for r in db.execute(q)] for q in ("SELECT feed, checked_at, error FROM vuln_feeds ORDER BY feed",
                                                                    "SELECT * FROM vuln_manual ORDER BY id")]) + sbom.stamp(db)
    if _cache[0] != stamp:
        _cache = (stamp, _match(db))
    return _cache[1]


def _records(db, where: str, *values) -> dict[str, dict]:
    return {r["record"]: json.loads(r["data"]) for r in db.execute(f"SELECT record, data FROM vuln_records WHERE {where}", values)}


def _merge(found: dict, key: str, c: dict, fixed: str, source: str, severity: str, score: float | None, summary: str, published: str, manual_id: str = "") -> None:
    """Fund zu einer Lücke hinzufügen. Mehrere Quellen ergeben einen Eintrag mit dem höchsten Schweregrad und dem frühesten Datum."""
    f = found.setdefault(key, {"id": key, "severity": "unknown", "score": None, "summary": "", "published": "", "sources": [], "manual": [], "hits": {}})
    if RANK[severity] < RANK[f["severity"]]:
        f["severity"] = severity
    if score is not None:
        f["score"] = max(score, f["score"] or 0)
    if not f["summary"] or f["summary"].endswith(" vulnerabilities"):      # Sammelmeldungen von Ubuntu sagen nur den Paketnamen
        f["summary"] = summary or f["summary"]
    f["published"] = min(filter(None, (f["published"], published)), default="")
    for value, into in ((source, f["sources"]), (manual_id, f["manual"])):
        if value and value not in into:
            into.append(value)
    hit = f["hits"].setdefault((c["kind"], c["name"], c["version"]), {"kind": c["kind"], "name": c["name"], "version": c["version"], "fixed": fixed, "systems": {}})
    hit["fixed"] = hit["fixed"] or fixed
    hit["systems"].update(dict.fromkeys(c["systems"]))        # wie eine Liste ohne Doppelte, auch bei tausenden schnell


def _manual_hit(m: dict, c: dict) -> tuple[bool, str]:
    """Trifft ein Handeintrag das Paket? Dazu die Version, ab der die Lücke behoben ist."""
    if (m["kind"], m["name"].lower()) != (c["kind"], c["name"].lower()):
        return False, ""
    base = c["version"].removeprefix("v")
    if not base:
        return True, m["fixed"]
    try:
        return versions.affected(_scheme(c["kind"]), base, [["introduced", m["since"] or "0"], *([["fixed", m["fixed"]]] if m["fixed"] else [])])
    except ValueError:
        return True, m["fixed"]        # lieber einmal zu viel melden


def _advised(db) -> dict[str, list]:
    """Hinweise von CERT-Bund je CVE"""
    result: dict[str, list] = {}
    for a in advisories(db):
        for cve in a["cves"]:
            result.setdefault(cve, []).append({k: a[k] for k in ("id", "title", "severity", "url")})
    return result


def _match(db) -> dict:
    records: dict[tuple, list] = {}
    for r in db.execute("SELECT feed, record, area, name, data FROM vuln_records WHERE feed NOT IN (?, ?) AND area <> 'score'", (KEV, CERT)):
        records.setdefault((r["feed"], r["area"], r["name"]), []).append((r["record"], json.loads(r["data"])))
    scores, exploited, advised = _records(db, "feed = ? AND area = 'score'", NVD), _records(db, "feed = ?", KEV), _advised(db)
    loaded, manual = {k for k, f in feeds(db).items() if f["checked_at"]}, [dict(r) for r in db.execute("SELECT * FROM vuln_manual")]
    found: dict[str, dict] = {}
    unchecked: dict[str, Counter] = {}
    checked: Counter = Counter()
    memo: dict[tuple, list | None] = {}

    def hits(place) -> list | None:
        """Treffer eines Pakets in seiner Liste, None bei unlesbarer Version. Dasselbe Paket steckt oft in vielen Anwendungen."""
        if place not in memo:
            feed, area, name, kind, version = place
            try:
                memo[place] = [(r, d, fixed) for r, d in records.get((feed, area, name), []) for hit, fixed in [_hit(kind, version, d)] if hit]
            except ValueError:
                memo[place] = None
        return memo[place]

    for c in _components(db):
        places, reason = _places(c)
        reasons = [reason] if reason else []
        for place in places:
            label = LABELS[place[0]]
            if place[0] not in loaded:
                reasons.append(f"{label}: noch nicht geladen")
            elif hits(place) is None:
                reasons.append("Version nicht lesbar")
            else:
                checked.update(c["systems"])
                for record, d, fixed in hits(place):
                    for key in _names(record, d):
                        known = scores.get(key, {}) if d["severity"] == "unknown" else {}
                        _merge(found, key, c, fixed, label, known.get("severity", d["severity"]), known.get("score", d["score"]), d["summary"], d["published"])
        for i in c["systems"] if reasons else ():
            unchecked.setdefault(i, Counter()).update(reasons)
        for m in manual:
            inside, fixed = _manual_hit(m, c)
            if inside:
                _merge(found, m["cve"], c, fixed, "von Hand", m["severity"], None, m["summary"], m["at"][:10], m["id"])
    findings = [{**f, "hits": [{**h, "systems": list(h["systems"])} for h in f["hits"].values()], "exploited": exploited.get(f["id"]), "cert": advised.get(f["id"], [])} for f in found.values()]
    for f in findings:
        if f["severity"] == "unknown" and f["cert"]:
            f["severity"] = min((a["severity"] for a in f["cert"]), key=RANK.get)
    findings.sort(key=lambda f: (not f["exploited"], RANK[f["severity"]], -(f["score"] or 0), f["id"]))
    return {"findings": findings, "unchecked": {i: dict(r.most_common()) for i, r in unchecked.items() if r}, "checked": dict(checked)}
