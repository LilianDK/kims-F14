#!/usr/bin/env python3
"""Erzeugt app/seed/sboms/*.json aus den Repositories der vorbelegten Anwendungen.

Aufruf: python tools/seed_sboms.py ORDNER [ANWENDUNG …]      ohne Namen alle. ORDNER enthält die geklonten Repositories (leaper-arc, docsi-f14, …)
Übernommen werden nur Art, Name, Version, Lizenz und bei Systempaketen Quellpaket und Distribution. Zwei Repositories legen keine SBOM ab, dort werden die Pakete mit pip aus
requirements.txt aufgelöst (braucht Python 3.12 und Netz). Modelle und Basis-Images stehen in keiner der SBOMs außer
bei firefly und docsi, sie kommen aus Dockerfile und Helm-Werten und sind unten eingetragen.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import sbom  # noqa: E402

OWN = "KIMS-F14"   # liegt nicht im ORDNER, sondern ist dieses Repository

PY312, PY313 = "3.12-debian13", "3.13-debian13"
# Anwendung: (SBOM-Dateien, Python-Basis-Image, Modelle)
APPS = {
    "docsi-F14": (["app/sbom.cdx.json"], PY312, ["gemma4", "bge-m3", "bge-reranker-v2-m3"]),
    "emunutes-F14": (["sbom/app.cdx.json", "sbom/audio.cdx.json"], PY312, ["gemma4", "whisper-large-v3"]),
    "probe-ARC": (["sbom/probe-arc-app.cdx.json", "sbom/probe-arc-extractor.cdx.json", "sbom/probe-arc-reranker.cdx.json"], PY312,
                  ["gemma4", "bge-m3", "bge-reranker-v2-m3"]),
    "spotter-ARC": (["sbom/spotter-arc.spdx.json", "sbom/spotter-arc-extractor.spdx.json"], PY312, ["gemma4", "bge-m3", "bge-reranker-v2-m3"]),
    "leaper-ARC": ("app/requirements.txt", PY312, ["fastText-Wortvektoren"]),
    "bloodhound-F14": (["sbom/bloodhound-f14.cdx.json"], PY312, ["gemma-4-31B-it"]),
    "hornet-ARC": ("requirements.txt", PY312, ["gemma4"]),
    "firefly-ARC": (["sbom/firefly-arc.cdx.json"], PY313, ["qwen2.5:7b"]),
    "quackflow-F14": (["sbom/app.cdx.json", "sbom/extractor.cdx.json"], PY312, ["gemma4"]),
    OWN: (["sbom/app.cdx.json"], PY312, ["gemma4"]),
}


def resolve(requirements: Path) -> bytes:
    """Installiert requirements.txt in eine frische Umgebung und beschreibt sie als CycloneDX."""
    with tempfile.TemporaryDirectory() as work:
        python = f"{work}/venv/bin/python"
        subprocess.run(["python3.12", "-m", "venv", f"{work}/venv"], check=True)
        subprocess.run([python, "-m", "pip", "install", "-q", "-r", str(requirements)], check=True)
        listed = json.loads(subprocess.run([python, "-m", "pip", "list", "--format", "json", "--exclude", "pip"],
                                           check=True, capture_output=True).stdout)
    return json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [
        {"type": "library", "name": p["name"], "version": p["version"], "purl": f"pkg:pypi/{p['name']}@{p['version']}"} for p in listed]}).encode()


def main(folder: Path, only: list[str]) -> None:
    for app, (source, base, models) in APPS.items():
        if only and app not in only:
            continue
        repo = ROOT if app == OWN else folder / app.lower()
        commit = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%h"], check=True, capture_output=True, text=True).stdout.strip()
        entries = []
        if isinstance(source, str):
            entries.append({"name": f"{app.lower()}-requirements", **sbom.parse(resolve(repo / source)),
                            "note": f"Aus {source} (Stand {commit}) aufgelöst, nicht aus dem Image. Versionen können vom laufenden Stand abweichen."})
        else:
            for path in source:
                entries.append({"name": Path(path).name, **sbom.parse((repo / path).read_bytes()), "note": f"Aus dem Repository, {path} (Stand {commit})."})
        parts = [("container", "dhi.io/python", base, "")] + [("model", *(m.split(":") if ":" in m else (m, "")), "") for m in models]
        entries.append({"name": "modelle-und-basis-image", "format": "von Hand", "created": "", "components": sorted(parts),
                        "note": f"Aus Dockerfile, README und Helm-Werten (Stand {commit}). Der Betrieb kann andere Modelle nutzen."})
        lines = ",\n".join(json.dumps({**e, "components": None}, ensure_ascii=False)[:-len("null}")] + "[\n"
                           + ",\n".join(json.dumps(c if any(c[4:]) else c[:4], ensure_ascii=False) for c in e["components"]) + "]}"
                           for e in ({**{k: v for k, v in x.items() if k != "components"}, "components": x["components"]} for x in entries))
        (ROOT / "app" / "seed" / "sboms" / f"{app}.json").write_text(f"[{lines}]\n", encoding="utf-8")
        print(app, [(e["name"], len(e["components"])) for e in entries])


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2:])
