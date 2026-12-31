#!/usr/bin/env python3
"""Erzeugt app/seed/attributes.json: die Attribute der vorbelegten Anwendungen für den Datenkatalog, gelesen aus deren Quellcode.

Aufruf: python tools/seed_attributes.py ORDNER      ORDNER enthält die geklonten Repositories (leaper-arc, docsi-f14, …). Braucht PyYAML.
Gelesen werden Tabellen (CREATE TABLE und später ergänzte Spalten), Datenmodelle im Code (Pydantic, Dataclass), die Funktionen in RECORDS,
die einen Datensatz als dict anlegen, und das beschriebene Modell von firefly. Der Code der Repositories wird dabei nicht ausgeführt.
Erklärungen sind die Kommentare und Hinweise aus dem Code. Fehlt eine, bleibt sie leer. Nichts davon ist ausgedacht.
Jedes Attribut ist [Name, Typ, Bedeutung, Art]. Die Art (fachlich oder technisch) steht in attribute_kinds.py und fehlt, wo sie unklar ist.
"""
import ast
import io
import json
import re
import sqlite3
import subprocess
import sys
import tokenize
from pathlib import Path

import yaml

from attribute_kinds import TECHNICAL, kind

APPS = ["docsi-F14", "emunutes-F14", "probe-ARC", "spotter-ARC", "leaper-ARC", "bloodhound-F14", "hornet-ARC", "firefly-ARC", "quackflow-F14"]
RECORDS = {"emunutes-F14": {"new_meeting": "Besprechung", "iteration": "Kodierung"}, "quackflow-F14": {"_new_version": "Profilversion"}}
YAML = {"firefly-ARC": "frontend/public/datenmodell.yaml"}
TARGET = Path(__file__).resolve().parent.parent / "app" / "seed" / "attributes.json"
TABLE, MODEL, RECORD = "Tabelle", "Modell im Code", "Datensatz in einer Datei"


def comments(source: str) -> dict[int, str]:
    return {t.start[0]: t.string.lstrip("# ").strip() for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type == tokenize.COMMENT}


def tables(parsed: list[tuple[ast.AST, str]]) -> list[dict]:
    """Tabellen in einer leeren Datenbank im Speicher anlegen und ihre Spalten lesen. Erklärung: der Kommentar hinter der Spalte."""
    db, notes, said = sqlite3.connect(":memory:"), {}, {}
    for text in (n.value for tree, _ in parsed for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and "CREATE TABLE" in n.value):
        for note, name, statement in re.findall(r"((?:^--[^\n]*\n)*)\s*CREATE TABLE IF NOT EXISTS (\w+)\s*(\((?:[^;']|'[^']*')*)", text, re.M):
            db.execute(f"CREATE TABLE IF NOT EXISTS {name} {statement}")
            said |= {(name, column): words.strip() for column, words in re.findall(r"^\s*(\w+) [^\n]*?--([^\n]*)$", statement.lstrip("("), re.M)}
            notes[name] = " ".join(line.lstrip("- ").strip() for line in note.splitlines())
    found = {name: {c[1]: c[2] for c in db.execute(f"PRAGMA table_info({name})")} for name in notes}
    for tree, source in parsed:         # spätere Spalten: (Tabelle, Spalte, Typ) in Tupeln und Aufrufen oder {Spalte: Typ} bei nur einer Tabelle
        behind, lines = comments(source), []
        for node in ast.walk(tree):
            values = node.elts if isinstance(node, ast.Tuple) else node.args if isinstance(node, ast.Call) else []
            words = [v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
            if len(words) == 3 and words[0] in found and re.match(r"TEXT|INTEGER|REAL|BLOB", words[2]):
                found[words[0]].setdefault(words[1], words[2].split()[0])
                lines.append((node.end_lineno, words[0], words[1]))
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_ADDED_COLUMNS":
                table = next(iter(found))
                for key, value in zip(node.value.keys, node.value.values):
                    found[table].setdefault(key.value, value.value.split()[0])
                    lines.append((key.lineno, table, key.value))
        for line, table, column in lines:
            if sum(other == line for other, _, _ in lines) == 1:    # sonst ist unklar, zu welcher Spalte der Kommentar gehört
                said.setdefault((table, column), behind.get(line, ""))
    return [{"name": name, "kind": TABLE, "text": notes[name], "attributes": [[k, t or "TEXT", said.get((name, k), "")] for k, t in columns.items()]} for name, columns in found.items()]


def hint(value: ast.AST | None, note: str) -> str:
    said = [k.value.value for k in getattr(value, "keywords", []) if k.arg == "description" and isinstance(k.value, ast.Constant)]
    return " ".join([*said, note]).strip()


def classes(tree: ast.AST, source: str) -> dict[str, dict]:
    notes, found = comments(source), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            fields = [[n.target.id, ast.unparse(n.annotation).replace("'", ""), hint(n.value, notes.get(n.end_lineno, ""))]
                      for n in node.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and not n.target.id.startswith("_") and n.target.id != "model_config"]
            found[node.name] = {"bases": [ast.unparse(b).split("[")[0] for b in node.bases], "data": any("dataclass" in ast.unparse(d) for d in node.decorator_list),
                                "fields": fields, "text": (ast.get_docstring(node) or "").split("\n\n")[0].replace("\n", " ")}
    return found


def records(tree: ast.AST, source: str, wanted: dict[str, str]) -> list[dict]:
    notes, found = comments(source), []
    for f in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in wanted):
        made = next(n.value for n in ast.walk(f) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict))
        types = {a.arg: ast.unparse(a.annotation) for a in f.args.args if a.annotation}
        rows = []
        for key, value in zip(made.keys, made.values):
            if isinstance(key, ast.Constant):
                kind = type(value.value).__name__ if isinstance(value, ast.Constant) and value.value is not None else "list" if isinstance(value, ast.List) else types.get(getattr(value, "id", ""), "")
                same = sum(getattr(k, "lineno", 0) == key.lineno for k in made.keys) == 1
                rows.append([key.value, kind, notes.get(key.lineno, "") if same else ""])
        found.append({"name": wanted[f.name], "kind": RECORD, "text": "", "attributes": rows})
    return found


def described(path: Path) -> list[dict]:
    """JSON Schema von firefly: Dokumente und ihre Bausteine"""
    defs = yaml.safe_load(path.read_text(encoding="utf-8"))["$defs"]

    def kind(p):
        ref = p.get("$ref", "").split("/")[-1]
        return ref or (f"Liste von {kind(p['items'])}" if p.get("type") == "array" and "items" in p else ", ".join(p["enum"]) if "enum" in p and all(isinstance(e, str) for e in p["enum"]) else str(p.get("type", "")))
    return [{"name": name, "kind": "Dokument in MongoDB" if "Sammlung" in d.get("title", "") else "Baustein eines Dokuments", "text": " ".join(filter(None, [d.get("title"), d.get("description")])).replace("\n", " "),
             "attributes": [[k, kind(p), " ".join(filter(None, [p.get("title"), p.get("description")])).replace("\n", " ")] for k, p in d["properties"].items()]}
            for name, d in defs.items() if d.get("properties") and name != "MitNamen"]


def read(app: str, repo: Path) -> dict:
    files = [p for p in sorted(repo.rglob("*.py")) if not {"tests", "node_modules", ".git", "vendor"} & set(p.relative_to(repo).parts) and not p.name.startswith("test_")]
    parsed = [(p, p.read_text(encoding="utf-8")) for p in files]
    trees = [(p, s, ast.parse(s)) for p, s in parsed]
    objects = described(repo / YAML[app]) if app in YAML else []
    if any("CREATE TABLE" in s for _, s in parsed):
        objects += tables([(t, s) for _, s, t in trees])
    known = {}
    for p, source, tree in trees:
        objects += records(tree, source, RECORDS.get(app, {}))
        for name, c in classes(tree, source).items():
            known[(p, name)] = c

    def resolve(p, name):       # erst dieselbe Datei, dann eine andere
        return (p, name) if (p, name) in known else next((k for k in known if k[1] == name), None)

    def fields(key, seen=()):
        c = known[key]
        inherited = [fields(k, (*seen, key)) for b in c["bases"] if (k := resolve(key[0], b.split(".")[-1])) and k not in (*seen, key)]
        model = c["data"] or any(b.split(".")[-1] == "BaseModel" for b in c["bases"]) or any(m for m, _ in inherited)
        merged = {f[0]: f for _, fs in inherited for f in fs} | {f[0]: f for f in c["fields"]}
        return model, list(merged.values())
    models = [(p, name, found, c["text"]) for (p, name), c in known.items() for model, found in [fields((p, name))] if model and found and not name.startswith("_")]
    names = [name for _, name, _, _ in models]
    for p, name, found, text in models:      # gleiche Namen in mehreren Dateien: Datei dazuschreiben
        objects.append({"name": f"{p.parent.name}.{p.stem}.{name}" if names.count(name) > 1 else name, "kind": MODEL, "text": text, "attributes": found})
    for o in objects:
        o["attributes"] = [[*a, *filter(None, [kind(app, o["name"], a[0])])] for a in o["attributes"]]
    unique = {o["name"] for o in objects}
    assert len(unique) == len(objects), (app, sorted(o["name"] for o in objects if sum(x["name"] == o["name"] for x in objects) > 1))
    known_names = {(o["name"], a[0]) for o in objects for a in o["attributes"]}
    stale = [(o, a) for o, own in TECHNICAL.get(app, {}).items() for a in own.split() if a != "*" and (o, a.lstrip("-?")) not in known_names]
    if stale:
        print(app, "In attribute_kinds.py steht, was es im Code nicht gibt:", stale)
    commit = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%h"], check=True, capture_output=True, text=True).stdout.strip()
    return {"commit": commit, "objects": objects}


def main(folder: Path) -> None:
    result = {app: read(app, folder / app.lower()) for app in APPS}
    apps = ",\n".join(f"{json.dumps(app)}: {{\"commit\": \"{a['commit']}\", \"objects\": [\n" + ",\n".join(json.dumps(o, ensure_ascii=False) for o in a["objects"]) + "]}" for app, a in result.items())
    TARGET.write_text(f"{{{apps}}}\n", encoding="utf-8")
    for app, a in result.items():
        print(app, a["commit"], len(a["objects"]), "Objekte,", sum(len(o["attributes"]) for o in a["objects"]), "Attribute")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
