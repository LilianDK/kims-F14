"""SBOMs (Software-Stücklisten) der KI-Anwendungen und ihre Vernetzung über gemeinsame Pakete.

Gelesen werden CycloneDX und SPDX als JSON. Gespeichert wird nur, was für die Suche nötig ist: Art, Name, Version, Lizenz und bei Systempaketen Quellpaket und Distribution.
Eine Anwendung kann mehrere SBOMs haben (zum Beispiel je Dienst eine). Gleicher Dateiname ersetzt die ältere.
"""
import json
from urllib.parse import parse_qs, unquote

import nesting
import store

MAX_BYTES = 30 * 1024 * 1024
MAX_COMPONENTS = 50_000
KINDS = {"pypi": "Python", "npm": "JavaScript", "deb": "Debian/Ubuntu", "apk": "Alpine", "rpm": "Red Hat", "golang": "Go",
         "cargo": "Rust", "model": "KI-Modell", "container": "Container-Image", "os": "Betriebssystem", "other": "Sonstiges"}

TABLES = """
    CREATE TABLE IF NOT EXISTS sboms (
        id TEXT PRIMARY KEY, system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE,
        name TEXT NOT NULL, format TEXT NOT NULL, created TEXT NOT NULL, note TEXT NOT NULL,
        user TEXT NOT NULL, at TEXT NOT NULL, UNIQUE (system_id, name));
    CREATE TABLE IF NOT EXISTS components (
        sbom_id TEXT NOT NULL REFERENCES sboms (id) ON DELETE CASCADE,
        kind TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL, license TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT '', distro TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (sbom_id, kind, name, version)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS sbom_files (sbom_id TEXT PRIMARY KEY REFERENCES sboms (id) ON DELETE CASCADE, content BLOB NOT NULL);
"""


def _from_purl(purl: str) -> tuple[str, str, str, str, str]:
    """pkg:npm/%40scope/name@1.0?arch=x -> ("npm", "@scope/name", "1.0", "", "")
    pkg:deb/debian/libssl3@3.5-1?distro=debian-13.8&upstream=openssl -> ("deb", "libssl3", "3.5-1", "openssl", "debian-13.8")
    Schwachstellenlisten der Distributionen nennen meist das Quellpaket, hier openssl."""
    path, _, query = purl.removeprefix("pkg:").split("#")[0].partition("?")
    kind, _, rest = path.strip("/").partition("/")
    path, at, version = rest.rpartition("@")
    if not at:
        path, version = rest, ""
    path, version, source, distro = unquote(path), unquote(version), "", ""
    if kind in ("deb", "apk", "rpm"):
        path = path.rpartition("/")[2]   # ohne den Namen der Distribution
        extra = {k: v[0] for k, v in parse_qs(query).items()}
        source, distro = extra.get("upstream", ""), extra.get("distro", "")
        if kind == "rpm" and extra.get("epoch", "0") != "0" and ":" not in version:
            version = f"{extra['epoch']}:{version}"
    if kind == "pypi":
        path = path.lower().replace("_", "-").replace(".", "-")
    return kind, path, version, source, distro


def _component(kind: str, name: str, version: str, purl: str, license_: str) -> tuple | None:
    source = distro = ""
    if kind in ("container", "machine-learning-model", "operating-system"):
        kind = {"container": "container", "machine-learning-model": "model", "operating-system": "os"}[kind]
    elif purl.startswith("pkg:"):
        kind, name, version, source, distro = _from_purl(purl)
        kind = {"oci": "container", "docker": "container", "huggingface": "model"}.get(kind, kind if kind in KINDS else "other")
    else:
        kind = "other"
    name, version = name.strip()[:300], version.strip()[:200]
    return (kind, name, "" if version == "UNKNOWN" else version, license_[:300], source[:300], distro[:100]) if name else None


def _cyclonedx(document: dict):
    stack = list(document.get("components") or [])
    while stack:
        c = stack.pop()
        stack.extend(c.get("components") or [])
        if c.get("type") == "file" and not c.get("version"):
            continue   # einzelne Dateien ohne Version sind keine Pakete
        licenses = [entry.get("expression") or (entry.get("license") or {}).get("id") or (entry.get("license") or {}).get("name") or ""
                    for entry in c.get("licenses") or []]
        yield _component(c.get("type", ""), c.get("name", ""), str(c.get("version") or ""), c.get("purl") or "", ", ".join(filter(None, licenses)))


def _spdx(document: dict):
    for p in document.get("packages") or []:
        if p.get("primaryPackagePurpose") == "FILE":
            continue   # das untersuchte Verzeichnis selbst
        purl = next((r.get("referenceLocator", "") for r in p.get("externalRefs") or [] if r.get("referenceType") == "purl"), "")
        license_ = next((x for x in (p.get("licenseConcluded"), p.get("licenseDeclared")) if x and x not in ("NOASSERTION", "NONE")), "")
        kind = {"CONTAINER": "container", "OPERATING-SYSTEM": "operating-system"}.get(p.get("primaryPackagePurpose", ""), "")
        yield _component(kind, p.get("name", ""), str(p.get("versionInfo") or ""), purl, license_)


def parse(content: bytes) -> dict:
    """{"format", "created", "components": [(Art, Name, Version, Lizenz, Quellpaket, Distribution)]}, sonst ValueError mit Text für die Oberfläche."""
    if len(content) > MAX_BYTES:
        raise ValueError(f"Die Datei ist zu groß (höchstens {MAX_BYTES // 1024 // 1024} MB).")
    try:
        if nesting.too_deep(content):
            raise ValueError
        document = json.loads(content)
        if document.get("bomFormat") == "CycloneDX":
            format_, created = f"CycloneDX {document.get('specVersion', '')}", (document.get("metadata") or {}).get("timestamp")
            found = _cyclonedx(document)
        elif document.get("spdxVersion"):
            format_, created = str(document["spdxVersion"]).replace("-", " "), (document.get("creationInfo") or {}).get("created")
            found = _spdx(document)
        else:
            raise ValueError
        components = {}
        for c in filter(None, found):
            old = components.get(c[:3])
            # Gleiches Paket in mehreren Images: alle Distributionen merken
            components[c[:3]] = c if not old else (*c[:3], c[3] or old[3], old[4] or c[4], ",".join(sorted({*filter(None, old[5].split(",")), *filter(None, [c[5]])})))
    except (ValueError, AttributeError, TypeError, RecursionError):
        raise ValueError("Das ist keine lesbare SBOM. Unterstützt werden CycloneDX und SPDX als JSON.") from None
    if not components:
        raise ValueError("In dieser SBOM stehen keine Pakete.")
    if len(components) > MAX_COMPONENTS:
        raise ValueError(f"Die SBOM hat zu viele Einträge (höchstens {MAX_COMPONENTS}).")
    return {"format": format_[:50], "created": str(created or "")[:40], "components": sorted(components.values())}


def upgrade(db, delivered: dict[tuple[str, str], dict]) -> None:
    """Ältere Datenbank: Quellpaket und Distribution gab es noch nicht. Die mitgelieferten SBOMs bekommen sie nachgetragen."""
    if "distro" in {r["name"] for r in db.execute("PRAGMA table_info(components)")}:
        return
    for column in ("source", "distro"):
        db.execute(f"ALTER TABLE components ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    for row in db.execute("SELECT id, name, note FROM sboms WHERE user = 'Vorbelegung'").fetchall():
        entry = delivered.get((row["name"], row["note"]))
        if entry:
            db.execute("DELETE FROM components WHERE sbom_id = ?", (row["id"],))
            _insert(db, row["id"], entry["components"])


def _insert(db, sbom_id: str, components) -> None:
    db.executemany("INSERT INTO components VALUES (?, ?, ?, ?, ?, ?, ?)", [(sbom_id, *c, *[""] * (6 - len(c))) for c in components])


def by_system(db, system_id: str = "") -> dict[str, list[dict]]:
    """SBOMs je Anwendung, von allen oder nur von einer"""
    rows = db.execute(f"""SELECT s.system_id, s.id, s.name, s.format, s.created, s.note, s.user, s.at, COUNT(*) AS components,
                         GROUP_CONCAT(DISTINCT c.kind) AS kinds FROM sboms s JOIN components c ON c.sbom_id = s.id
                         {"WHERE s.system_id = ?" if system_id else ""} GROUP BY s.id ORDER BY s.name""", (system_id,) if system_id else ())
    return store.grouped(rows, lambda r: {**{k: r[k] for k in r.keys() if k != "system_id"}, "kinds": [k for k in KINDS if k in r["kinds"].split(",")]})


def of_system(db, system_id: str) -> list[dict]:
    return by_system(db, system_id).get(system_id, [])


def package_counts(db, system_id: str = "") -> dict[str, int]:
    """Pakete je Anwendung, jedes nur einmal gezählt, auch wenn es in mehreren SBOMs steht. Von allen Anwendungen oder nur von einer"""
    return dict(db.execute(f"""SELECT system_id, COUNT(*) FROM (SELECT DISTINCT s.system_id, c.kind, c.name FROM sboms s
                              JOIN components c ON c.sbom_id = s.id {'WHERE s.system_id = ?' if system_id else ''}) GROUP BY system_id""", (system_id,) if system_id else ()).fetchall())


def stamp(db) -> str:
    """Ändert sich, sobald eine SBOM dazukommt, ersetzt wird oder wegfällt"""
    return db.execute("PRAGMA database_list").fetchone()["file"] + "".join(r[0] for r in db.execute("SELECT id FROM sboms ORDER BY id"))


_packages: tuple = ("", [])


def packages(db) -> list[dict]:
    """Alle Pakete mit ihren Versionen und den Anwendungen, die sie enthalten. Meistgenutzte zuerst. Bleibt im Speicher, bis sich eine SBOM ändert: nur lesen."""
    global _packages
    if _packages[0] != (now := stamp(db)):
        _packages = (now, _read_packages(db))
    return _packages[1]


def _read_packages(db) -> list[dict]:
    owner = dict(db.execute("SELECT id, system_id FROM sboms").fetchall())
    found: dict[tuple, dict] = {}           # (Art, Name): Version: Lizenz und Anwendungen
    cursor = db.cursor()
    cursor.row_factory = None               # einfache Tupel, hier kommen schnell eine Million Zeilen
    for sbom_id, kind, name, version, license_ in cursor.execute("SELECT sbom_id, kind, name, version, license FROM components"):
        if sbom_id in owner:
            known = found.setdefault((kind, name), {}).setdefault(version, ["", set()])
            known[0] = max(known[0], license_)
            known[1].add(owner[sbom_id])
    result = {}
    for (kind, name), versions in found.items():
        ordered = sorted(versions.items())
        result[kind, name] = {"kind": kind, "name": name, "license": next((x for _, (x, _) in ordered if x), ""), "versions": {v: sorted(ids) for v, (_, ids) in ordered},
                              "systems": len(set().union(*(ids for _, ids in versions.values())))}
    return sorted(result.values(), key=lambda p: (-p["systems"], p["name"].lower(), p["kind"]))


def replace(db, system_id: str, sbom_id: str, name: str, parsed: dict, note: str, user: str, at: str, original: bytes | None = None) -> None:
    """original: hochgeladene Datei, für den Export unverändert aufbewahrt"""
    db.execute("DELETE FROM sboms WHERE system_id = ? AND name = ?", (system_id, name))
    db.execute("INSERT INTO sboms VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (sbom_id, system_id, name, parsed["format"], parsed["created"], note, user, at))
    _insert(db, sbom_id, parsed["components"])
    if original:
        db.execute("INSERT INTO sbom_files VALUES (?, ?)", (sbom_id, original))
