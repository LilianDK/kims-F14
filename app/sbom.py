"""SBOMs (Software-Stücklisten) der KI-Anwendungen und ihre Vernetzung über gemeinsame Pakete.

Gelesen werden CycloneDX und SPDX als JSON. Gespeichert wird nur, was für die Suche nötig ist: Art, Name, Version, Lizenz.
Eine Anwendung kann mehrere SBOMs haben (zum Beispiel je Dienst eine). Gleicher Dateiname ersetzt die ältere.
"""
import json
from urllib.parse import unquote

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
        PRIMARY KEY (sbom_id, kind, name, version)) WITHOUT ROWID;
"""


def _from_purl(purl: str) -> tuple[str, str, str]:
    """pkg:npm/%40scope/name@1.0?arch=x -> ("npm", "@scope/name", "1.0")"""
    kind, _, rest = purl.removeprefix("pkg:").split("#")[0].split("?")[0].strip("/").partition("/")
    path, at, version = rest.rpartition("@")
    if not at:
        path, version = rest, ""
    path = unquote(path)
    if kind in ("deb", "apk", "rpm"):
        path = path.rpartition("/")[2]   # ohne den Namen der Distribution
    if kind == "pypi":
        path = path.lower().replace("_", "-").replace(".", "-")
    return kind, path, unquote(version)


def _component(kind: str, name: str, version: str, purl: str, license_: str) -> tuple[str, str, str, str] | None:
    if kind in ("container", "machine-learning-model", "operating-system"):
        kind = {"container": "container", "machine-learning-model": "model", "operating-system": "os"}[kind]
    elif purl.startswith("pkg:"):
        kind, name, version = _from_purl(purl)
        kind = {"oci": "container", "docker": "container", "huggingface": "model"}.get(kind, kind if kind in KINDS else "other")
    else:
        kind = "other"
    name, version = name.strip()[:300], version.strip()[:200]
    return (kind, name, "" if version == "UNKNOWN" else version, license_[:300]) if name else None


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
    """{"format", "created", "components": [(Art, Name, Version, Lizenz)]}, sonst ValueError mit Text für die Oberfläche."""
    if len(content) > MAX_BYTES:
        raise ValueError(f"Die Datei ist zu groß (höchstens {MAX_BYTES // 1024 // 1024} MB).")
    try:
        document = json.loads(content)
        if document.get("bomFormat") == "CycloneDX":
            format_, created = f"CycloneDX {document.get('specVersion', '')}", (document.get("metadata") or {}).get("timestamp")
            found = _cyclonedx(document)
        elif document.get("spdxVersion"):
            format_, created = str(document["spdxVersion"]).replace("-", " "), (document.get("creationInfo") or {}).get("created")
            found = _spdx(document)
        else:
            raise ValueError
        components = {c[:3]: c for c in found if c}
    except (ValueError, AttributeError, TypeError, RecursionError):
        raise ValueError("Das ist keine lesbare SBOM. Unterstützt werden CycloneDX und SPDX als JSON.") from None
    if not components:
        raise ValueError("In dieser SBOM stehen keine Pakete.")
    if len(components) > MAX_COMPONENTS:
        raise ValueError(f"Die SBOM hat zu viele Einträge (höchstens {MAX_COMPONENTS}).")
    return {"format": format_[:50], "created": str(created or "")[:40], "components": sorted(components.values())}


def of_system(db, system_id: str) -> list[dict]:
    rows = db.execute("""SELECT s.id, s.name, s.format, s.created, s.note, s.user, s.at, COUNT(*) AS components,
                         GROUP_CONCAT(DISTINCT c.kind) AS kinds FROM sboms s JOIN components c ON c.sbom_id = s.id
                         WHERE s.system_id = ? GROUP BY s.id ORDER BY s.name""", (system_id,))
    return [{**dict(r), "kinds": [k for k in KINDS if k in r["kinds"].split(",")]} for r in rows]


def package_counts(db) -> dict[str, int]:
    """Pakete je Anwendung, jedes nur einmal gezählt, auch wenn es in mehreren SBOMs steht."""
    return dict(db.execute("""SELECT system_id, COUNT(*) FROM (SELECT DISTINCT s.system_id, c.kind, c.name FROM sboms s
                              JOIN components c ON c.sbom_id = s.id) GROUP BY system_id""").fetchall())


def packages(db) -> list[dict]:
    """Alle Pakete mit ihren Versionen und den Anwendungen, die sie enthalten. Meistgenutzte zuerst."""
    result: dict[tuple, dict] = {}
    for r in db.execute("""SELECT c.kind, c.name, c.version, s.system_id, MAX(c.license) AS license FROM components c JOIN sboms s ON s.id = c.sbom_id
                           GROUP BY c.kind, c.name, c.version, s.system_id"""):
        package = result.setdefault((r["kind"], r["name"]), {"kind": r["kind"], "name": r["name"], "license": "", "versions": {}})
        package["license"] = package["license"] or r["license"]
        package["versions"].setdefault(r["version"], []).append(r["system_id"])
    for package in result.values():
        package["systems"] = len({s for ids in package["versions"].values() for s in ids})
    return sorted(result.values(), key=lambda p: (-p["systems"], p["name"].lower(), p["kind"]))


def replace(db, system_id: str, sbom_id: str, name: str, parsed: dict, note: str, user: str, at: str) -> None:
    db.execute("DELETE FROM sboms WHERE system_id = ? AND name = ?", (system_id, name))
    db.execute("INSERT INTO sboms VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (sbom_id, system_id, name, parsed["format"], parsed["created"], note, user, at))
    db.executemany("INSERT INTO components VALUES (?, ?, ?, ?, ?)", [(sbom_id, *c) for c in parsed["components"]])
