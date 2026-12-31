"""Ursachen eines Risikos: Verweise der Risikoprüfung auf das, woraus das Risiko entsteht.

Ein Verweis ist Text: package:<Art>/<Name> für KI-Modelle und Pakete aus der SBOM, dataset:<Kennung> für Datensätze und source:<Kennung> für
Einträge im Datenkatalog. Stehen mehrere Anwendungen mit demselben Modell da, wird so die gemeinsame Ursache sichtbar.
"""
import json

import sbom

RIGHTS = {"package": "area.sbom", "dataset": "dataset.dataset_name", "source": "source.name"}


def right(ref: str) -> str:
    """Wer das sehen darf, darf auch die Ursache sehen"""
    return RIGHTS[ref.partition(":")[0]]


def _package(kind: str, name: str) -> str:
    return f"{sbom.KINDS.get(kind, kind)} {name}"


def options(db, system_id: str) -> list[dict]:
    """Was bei einer Anwendung als Ursache in Frage kommt, Modelle und Daten zuerst"""
    rows = db.execute("SELECT DISTINCT c.kind, c.name FROM components c JOIN sboms s ON s.id = c.sbom_id WHERE s.system_id = ? ORDER BY c.kind != 'model', c.name COLLATE NOCASE", (system_id,))
    packages = [{"ref": f"package:{r['kind']}/{r['name']}", "label": _package(r["kind"], r["name"])} for r in rows]
    models = [p for p in packages if p["ref"].startswith("package:model/")]
    data = [{"ref": ref, "label": label} for ref, label in _data(db, "system_id = ?", "id IN (SELECT source_id FROM source_systems WHERE system_id = ?)", [system_id]).items()]
    return [*models, *data, *packages[len(models):]]


def _data(db, datasets: str, sources: str, values: list[str]) -> dict[str, str]:
    """Bezeichnungen der Datensätze und der Einträge im Datenkatalog, auf die die Bedingungen passen. Nie alle, denn gelesen wird das bei jedem Öffnen einer Anwendung."""
    result = {f"dataset:{r['id']}": f"Datensatz DS-{r['number']:03d} {json.loads(r['data']).get('dataset_name', '')}".strip() for r in db.execute(f"SELECT id, number, data FROM datasets WHERE {datasets} ORDER BY number", values)}
    return result | {f"source:{r['id']}": f"Daten DK-{r['number']:03d} {json.loads(r['data']).get('name', '')}".strip() for r in db.execute(f"SELECT id, number, data FROM sources WHERE {sources} ORDER BY number", values)}


def all_data(db) -> dict[str, str]:
    """Bezeichnungen aller Datensätze und Einträge, für labels() über viele Anwendungen"""
    return _data(db, "1", "1", [])


def labels(db, checks: dict, data: dict[str, str] | None = None) -> dict[str, str]:
    """Lesbare Namen aller eingetragenen Ursachen. Was es nicht mehr gibt, ist als solches zu erkennen. data: all_data(), wenn es schon da ist"""
    refs = {r for c in checks.values() for r in c.get("causes", [])}
    if not refs:
        return {}
    if data is None:
        ids = [r.partition(":")[2] for r in refs if not r.startswith("package:")]
        match = f"id IN ({', '.join('?' * len(ids))})"
        data = _data(db, match, match, ids)
    return {r: _package(*r.removeprefix("package:").split("/", 1)) if r.startswith("package:") else data[r] if r in data else "gelöschter Eintrag" for r in refs}
