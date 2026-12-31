"""Ursachen eines Risikos: Verweise der Risikoprüfung auf das, woraus das Risiko entsteht.

Ein Verweis ist Text: package:<Art>/<Name> für KI-Modelle und Pakete aus der SBOM, dataset:<Kennung> für Datensätze und source:<Kennung> für
Einträge im Datenkatalog. Stehen mehrere Anwendungen mit demselben Modell da, wird so die gemeinsame Ursache sichtbar.
"""
import json

import sbom
import sources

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
    data = [{"ref": ref, "label": label} for ref, (label, system, used) in _data(db).items() if system_id == system or system_id in used]
    return [*models, *data, *packages[len(models):]]


def _data(db) -> dict[str, tuple]:
    result = {f"dataset:{r['id']}": (f"Datensatz DS-{r['number']:03d} {json.loads(r['data']).get('dataset_name', '')}".strip(), r["system_id"], []) for r in db.execute("SELECT id, number, system_id, data FROM datasets ORDER BY number")}
    return result | {f"source:{s['id']}": (f"Daten {s['number']} {s['values'].get('name', '')}".strip(), "", s["systems"]) for s in sources.all_sources(db)}


def labels(db, checks: dict) -> dict[str, str]:
    """Lesbare Namen aller eingetragenen Ursachen. Was es nicht mehr gibt, ist als solches zu erkennen."""
    refs = {r for c in checks.values() for r in c.get("causes", [])}
    if not refs:
        return {}
    data = _data(db)
    return {r: _package(*r.removeprefix("package:").split("/", 1)) if r.startswith("package:") else data[r][0] if r in data else "gelöschter Eintrag" for r in refs}
