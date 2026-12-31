"""Dokumentation der Datensätze, wie sie die Anwendung docsi data meldet. Sie gehört zur technischen Dokumentation eines KI-Systems.

docsi data schickt nach jeder Änderung den ganzen Stand eines KI-Systems. Hier stehen nur Angaben und Verweise, nie die Daten selbst. Ändern lassen sie sich nur dort.
state() ist die einzige Stelle, die festlegt, ab wann eine Dokumentation als vorhanden zählt. Danach zählt der Management-Report.
"""
import datasets
import materials
import store

STATES = {"vorhanden": "vorhanden", "begonnen": "begonnen", "fehlt": "fehlt"}
MOST = 200
TABLE = """
    CREATE TABLE IF NOT EXISTS dataset_docs (
        system_id TEXT NOT NULL REFERENCES systems (id) ON DELETE CASCADE, id TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, version TEXT NOT NULL,
        profile_filled INTEGER NOT NULL, profile_total INTEGER NOT NULL, analysis INTEGER NOT NULL, data_handling INTEGER NOT NULL,
        url TEXT NOT NULL, report_url TEXT NOT NULL, updated_at TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (system_id, id));
"""
SENT = ["id", "name", "role", "version", "profile_filled", "profile_total", "analysis", "data_handling", "url", "report_url", "updated_at"]


def _view(row) -> dict:
    found = {k: row[k] for k in (*SENT, "at")} | {k: bool(row[k]) for k in ("analysis", "data_handling")}
    return {**found, "complete": complete(found)}


def complete(d: dict) -> bool:
    """Das Datenprofil ist ganz ausgefüllt, und zur aktuellen Version gibt es die Analyse"""
    return d["profile_total"] > 0 and d["profile_filled"] >= d["profile_total"] and bool(d["analysis"])


def state(found: list[dict]) -> str:
    return "vorhanden" if any(d["complete"] for d in found) else "begonnen" if found else "fehlt"


def summary(found: list[dict]) -> dict:
    return {"state": state(found), "complete": sum(d["complete"] for d in found), "total": len(found)}


def chapters(found: list[dict]) -> set[str]:
    """Kapitel der Dokumentation, zu denen docsi data etwas beiträgt"""
    return {c for c, key in (("B1", "data_handling"), ("B2", "analysis")) if any(d[key] for d in found)}


def of_system(db, system_id: str) -> list[dict]:
    return [_view(r) for r in db.execute("SELECT * FROM dataset_docs WHERE system_id = ? ORDER BY name, id", (system_id,))]


def by_system(db) -> dict[str, list[dict]]:
    """Wie of_system(), für alle Anwendungen auf einmal"""
    return store.grouped(db.execute("SELECT * FROM dataset_docs ORDER BY name, id"), _view)


def _clean(d: dict) -> dict:
    d = {k: " ".join(v.split()) if isinstance(v, str) else v for k, v in d.items()}
    if not d["id"] or not d["name"]:
        raise ValueError("Jeder Datensatz braucht eine Kennung und einen Namen.")
    if d["role"] not in datasets.ROLES:
        raise ValueError(f"Unbekannte Art „{d['role'][:60]}“. Möglich sind: {', '.join(datasets.ROLES)}.")
    if d["profile_filled"] > d["profile_total"]:
        raise ValueError(f"„{d['name'][:60]}“: Es sind mehr Angaben ausgefüllt, als das Profil hat.")
    for key in ("url", "report_url"):
        if d[key]:
            datasets.check_location(materials.check_url(d[key]))
    return d


def replace(db, system_id: str, sent: list[dict], at: str) -> list[str]:
    """Stand eines KI-Systems übernehmen. Zurück kommen die Namen der Datensätze, bei denen sich etwas geändert hat."""
    new = {d["id"]: d for d in map(_clean, sent)}
    if len(new) != len(sent):
        raise ValueError("Eine Kennung kommt mehrfach vor.")
    old = {d["id"]: d for d in of_system(db, system_id)}
    changed = []
    for i, d in new.items():
        if i not in old or any(old[i][k] != d[k] for k in SENT):
            db.execute(f"INSERT INTO dataset_docs (system_id, at, {', '.join(SENT)}) VALUES ({', '.join('?' * (len(SENT) + 2))}) ON CONFLICT (system_id, id) DO UPDATE SET at = excluded.at, "
                       + ", ".join(f"{k} = excluded.{k}" for k in SENT[1:]), (system_id, at, *(d[k] for k in SENT)))
            changed.append(d["name"])
    for i in old.keys() - new.keys():
        db.execute("DELETE FROM dataset_docs WHERE system_id = ? AND id = ?", (system_id, i))
        changed.append(f"{old[i]['name']} entfernt")
    return changed
