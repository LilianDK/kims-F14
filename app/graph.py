"""Der Graph zur Ontologie und ein fester Katalog von Abfragen, aus dem der Chat auswählt.

Der Graph entsteht je Anfrage im Speicher aus Daten, die access.py schon auf die Rechte der Person gekürzt hat. Was sie nicht sehen darf, ist
also gar nicht erst drin, und es gibt keinen zweiten Bestand, der veralten kann. Zählen, Filtern und Auswirkungen rechnet dieser Teil, nie
das Sprachmodell. Pakete, Datensätze und Einträge im Datenkatalog haben als Knoten dieselben Kennungen wie die Ursachen in causes.py.
"""
import asyncio
import difflib
from collections import Counter
from dataclasses import dataclass, field

import access
import catalogs
import inventory
import measures
import risks
import sbom
import schema
import sources
import standards
import store
import textsearch
import vulns
from models import Filter, Query
from web import detailed

MAX_CHOICES = 8
HIGH = 2                    # ab dieser Stufe (Hoch) braucht ein Risiko eine Maßnahme
LEVELS = [i for i, _ in risks.LEVELS]
# Angaben, die keine Felder des Factsheets sind, sich aber genauso filtern lassen: (Kennung, Bezeichnung, nötiges Recht, Wert)
EXTRA = [("sbom", "SBOM vorhanden", "area.sbom", lambda s: s.get("packages", 0) > 0),
         ("testdatensatz", "Testdatensatz vorhanden", "dataset.dataset_name", lambda s: s.get("test_datasets", 0) > 0),
         ("geprueft", "Factsheet geprüft", "field.name", lambda s: s["reviewed"])]
KINDS = {"system": "KI-Anwendung", "department": "Abteilung", "vulnerability": "Sicherheitslücke", "source": "Datenkatalog", "dataset": "Datensatz", "measure": "Maßnahme", "risk": "Risiko",
         "package": "Paket", "requirement": "Vorgabe"}


@dataclass
class Result:
    understood: str
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)         # {"cells": [...], "link": "#…"}
    summary: str = ""                                       # wichtigste Aussage in einem Satz, mit den Zahlen
    notes: list[str] = field(default_factory=list)          # Grenzen der Antwort
    choices: list[dict] = field(default_factory=list)       # Rückfrage: {"label", "query"}
    focus: dict = field(default_factory=dict)               # was der Paketgraph zeigen kann

    def add(self, link: str, *cells) -> None:
        self.rows.append({"cells": [str(c) for c in cells], "link": link})


@dataclass
class Node:
    id: str
    label: str
    names: list[str]
    data: dict

    @property
    def kind(self) -> str:
        return self.id.partition(":")[0]


class Graph:
    def __init__(self, user: access.Access):
        self.user, self.nodes, self.edges = user, {}, {}
        self.systems = detailed(user)
        self.by_id = {s["id"]: s for s in self.systems}
        self.fields = [f for f in schema.FIELDS if user.reads(f"field.{f['key']}")]
        setup = catalogs.risk_setup() if user.reads("area.risks") else {"catalog": [], "starts": {"from": risks.DEFAULT_FROM}}
        self.starts, self.risks = setup["starts"]["from"], {r["id"]: r for c in setup["catalog"] for r in c["risks"]}
        self.packages = access.packages(user, inventory.packages()) if user.reads("area.sbom") else []
        self.vulns = access.vulnerabilities(user, catalogs.vulnerabilities()["result"]) if user.reads("area.sbom") and user.reads("area.vulns") else {"findings": [], "unchecked": {}, "cleared": []}
        self.sources = access.source_list(user, catalogs.all_sources()) if user.reads("source.name") else []
        self._build()

    # ---------- Aufbau ----------
    def _node(self, node_id: str, label: str, names: list[str], data: dict | None = None) -> str:
        self.nodes[node_id] = Node(node_id, label, [n.casefold() for n in names if n], data or {})
        return node_id

    def _link(self, a: str, relation: str, b: str, **data) -> None:
        """Beziehung in beide Richtungen auffindbar, der Name gilt von a nach b"""
        self.edges.setdefault((a, relation), []).append((b, data))
        self.edges.setdefault((b, f"^{relation}"), []).append((a, data))

    def next(self, node_id: str, relation: str) -> list[tuple[str, dict]]:
        """Nachbarn über eine Beziehung, mit ^ davor entgegen der Richtung"""
        return self.edges.get((node_id, relation), [])

    def _build(self) -> None:
        for s in self.systems:
            node = self._node(f"system:{s['id']}", self.name(s["id"]), [s["number"], s["values"].get("name", ""), self.name(s["id"])])
            for o in self._departments(s):
                self._link(node, "gehört zu", self._node(f"department:{o['id']}", o["label"], [o["label"], o["name"]]))
            for d in s.get("datasets", []):
                if d["values"].get("dataset_name"):
                    self._link(node, "nutzt", self._node(f"dataset:{d['id']}", f"{d['number']} {d['values']['dataset_name']}", [d["number"], d["values"]["dataset_name"]]))
        for r in self.risks.values():
            self._node(f"risk:{r['id']}", f"{r['id']} {r['title']}", [r["id"], r["title"]])
        for p in self.packages:
            node = self._node(f"package:{p['kind']}/{p['name']}", f"{sbom.KINDS[p['kind']]} {p['name']}", [p["name"]], p)
            for version, ids in p["versions"].items():
                for i in ids:
                    self._link(f"system:{i}", "enthält", node, version=version)
        for f in self.vulns["findings"]:
            node = self._node(f"vulnerability:{f['id']}", f["id"], [f["id"]], f)
            for h in f["hits"]:
                self._link(f"package:{h['kind']}/{h['name']}", "hat Sicherheitslücke", node, version=h["version"], fixed=h["fixed"], systems=h["systems"])
        for m in self.vulns["cleared"]:
            if f"vulnerability:{m['vuln']}" not in self.nodes:      # überall als nicht betroffen gekennzeichnet, trotzdem auffindbar
                self._node(f"vulnerability:{m['vuln']}", m["vuln"], [m["vuln"]], {"id": m["vuln"], "severity": m["severity"], "exploited": m["exploited"], "summary": ""})
        for d in self.sources:
            node = self._node(f"source:{d['id']}", f"{d['number']} {d['values']['name']}", [d["number"], d["values"]["name"]], d)
            for i in d["systems"]:
                self._link(f"system:{i}", "nutzt", node)
        for s in self.systems:
            for m in s.get("measures", []):
                node = self._node(f"measure:{m['id']}", f"{m['number']} {m['title']}", [m["number"], m["title"]], m)
                self._link(f"system:{s['id']}", "setzt um", node)
                for r in m["risks"]:
                    self._link(node, "mindert", f"risk:{r}")
            for r in s.get("risks", {}).get("applies", []):
                self._link(f"system:{s['id']}", "hat Risiko", f"risk:{r}")
                for ref in s["risk_check"]["entries"][r].get("causes", []):
                    self._link(ref, "ist Ursache von", f"risk:{r}", system=s["id"])
        if self.user.reads("area.standards"):
            data = catalogs.standards_view()
            for r in data["requirements"]:
                self._node(f"requirement:{r['id']}", f"{r['label']} {r['title']}", [r["label"], r["title"], f"{r['label']} {r['title']}"])
            for i, found in data["checks"].items():
                for requirement, check in found.items() if i in self.by_id else ():
                    self._link(f"system:{i}", "wird geprüft gegen", f"requirement:{requirement}", state=check["state"], note=check["note"])

    def _departments(self, s: dict) -> list[dict]:
        f = next((f for f in self.fields if f["key"] == "department"), None)
        return [o for o in f["options"] if o["id"] in s["values"]["department"].split(",")] if f else []

    # ---------- Kleine Helfer ----------
    def name(self, system_id: str) -> str:
        s = self.by_id[system_id]
        return f"{s['number']} {s['values'].get('name', '')}".strip()

    def departments(self, system_id: str) -> str:
        if not self.user.reads("field.department"):
            return "kein Zugriff"
        return ", ".join(self.nodes[n].label for n, _ in self.next(f"system:{system_id}", "gehört zu")) or "offen"

    def without_sbom(self) -> str:
        missing = [self.name(s["id"]) for s in self.systems if not s.get("packages")]
        return f"{len(missing)} von {len(self.systems)} KI-Anwendungen haben keine SBOM. Ob sie betroffen sind, lässt sich nicht prüfen: {', '.join(missing)}." if missing else ""

    def rated(self, check: dict, pair: tuple) -> tuple[int, str]:
        """Stufe als Zahl zum Vergleichen und als Text, -1 ohne Bewertung"""
        value = risks.score(check, pair)
        if not value:
            return -1, "nicht bewertet"
        level = risks.level(value, self.starts)
        return LEVELS.index(level), f"{dict(risks.LEVELS)[level]} ({value})"

    # ---------- Namen auflösen ----------
    def find(self, text: str, kinds: tuple = tuple(KINDS)) -> list[Node]:
        """Genau passende Namen vor Teiltreffern, bei Teiltreffern zählt die erste Art, in der es welche gibt"""
        if text in self.nodes:
            return [self.nodes[text]]
        wanted, found = " ".join(text.casefold().split()), [n for n in self.nodes.values() if n.kind in kinds]
        if not wanted:
            return []
        if exact := [n for n in found if wanted in n.names]:
            return sorted(exact, key=lambda n: kinds.index(n.kind))
        if len(wanted) < 3:
            return []
        for kind in kinds:
            if part := [n for n in found if n.kind == kind and any(wanted in name for name in n.names)]:
                return part
        return []

    def similar(self, text: str) -> list[str]:
        names = {name: n.label for n in self.nodes.values() for name in n.names}
        return list(dict.fromkeys(names[m] for m in difflib.get_close_matches(text.casefold(), names, 3, 0.75)))

    def one(self, query: Query, kinds: tuple = tuple(KINDS)) -> tuple[Node | None, Result | None]:
        """Ein Knoten zum Thema der Frage, sonst eine Rückfrage oder der Hinweis, dass KIMS nichts dazu kennt"""
        found = self.find(query.thema, kinds)
        if len(found) == 1:
            return found[0], None
        if not found:
            close = self.similar(query.thema)
            return None, Result(f"Gesucht: „{query.thema}“", summary=f"Zu „{query.thema}“ gibt es in den Daten, die du sehen darfst, keinen Eintrag.",
                                notes=[f"Ähnlich geschrieben: {', '.join(close)}."] if close else [])
        choices = [{"label": f"{KINDS[n.kind]}: {n.label}", "query": {**query.model_dump(), "thema": n.id}} for n in found[:MAX_CHOICES]]
        more = [f"Es gibt {len(found) - MAX_CHOICES} weitere Treffer. Ein genauerer Name hilft."] if len(found) > MAX_CHOICES else []
        return None, Result(f"Gesucht: „{query.thema}“", summary=f"„{query.thema}“ passt zu {len(found)} Einträgen. Was meinst du?", choices=choices, notes=more)

    def within(self, query: Query) -> tuple[list[dict], str, Node | None, Result | None]:
        """Anwendungen, auf die sich eine Frage beschränkt: alle, die einer Abteilung oder eine einzelne. Andere Knoten gibt sie zurück."""
        matching, where = self.matching(query)
        if not query.thema:
            return matching, where, None, None
        node, problem = self.one(query)
        if not node:
            return [], "", None, problem
        ids = {node.id} if node.kind == "system" else {n for n, _ in self.next(node.id, "^gehört zu")} if node.kind == "department" else None
        systems = matching if ids is None else [s for s in matching if f"system:{s['id']}" in ids]
        return systems, f" zu {node.label}{where}", node if ids is None else None, None

    def matching(self, query: Query) -> tuple[list[dict], str]:
        """Anwendungen, die zu den Filtern der Frage passen, und die Filter als Text"""
        tests = [_condition(self, f) for f in query.filter]
        return [s for s in self.systems if all(t(s) for t, _ in tests)], f" mit {', '.join(text for _, text in tests)}" if tests else ""


# ---------- Abfragen ----------
def impact(g: Graph, q: Query) -> Result:
    """Wer ist betroffen? Vom Paket, der Lücke, den Daten, der Vorgabe oder dem Risiko zu Anwendungen und Abteilungen"""
    words = q.thema.split()
    version = words[-1].lstrip("vV") if len(words) > 1 and words[-1].lstrip("vV")[:1].isdigit() and not g.find(q.thema) else ""
    node, problem = g.one(q.model_copy(update={"thema": " ".join(words[:-1])}) if version else q)
    if not node:
        if problem.rows or problem.choices or not g.user.reads("area.sbom"):
            return problem
        if q.thema.casefold().startswith(("cve-", "ghsa-")):
            problem.notes.append("Der Graph enthält nur Sicherheitslücken, die ein Paket aus einer vorhandenen SBOM treffen.")
        problem.notes += [n for n in [g.without_sbom()] if n]
        return problem
    if node.kind == "system":
        return profile(g, q.model_copy(update={"thema": node.id}))
    r = Result(f"Auswirkung von {'' if node.kind == 'package' else KINDS[node.kind] + ' '}{node.label}" + (f", Version {version}" if version else ""))
    if node.kind in ("package", "vulnerability"):
        r.columns = ["KI-Anwendung", "Abteilungen", "Paket", "Version", *["Behoben ab"] * (node.kind == "vulnerability")]
        if node.kind == "package":
            r.focus = {"package": node.data["name"]}
            others = Counter(e["version"] or "ohne Angabe" for _, e in g.next(node.id, "^enthält") if version and e["version"] != version and not e["version"].startswith(f"{version}."))
            if others:
                r.notes.append(f"In anderen Versionen kommt es auch vor: {', '.join(f'{v} in {n}' for v, n in others.most_common(10))}. Betrifft die Lücke einen Bereich von Versionen, bitte ohne Version fragen.")
            for s, e in sorted(g.next(node.id, "^enthält"), key=lambda x: g.nodes[x[0]].label):
                if not version or e["version"] == version or e["version"].startswith(f"{version}."):
                    r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]), node.data["name"], e["version"] or "ohne Angabe")
        else:
            r.focus = {"vulnerability": node.data["id"]} if g.next(node.id, "^hat Sicherheitslücke") else {}
            for p, e in g.next(node.id, "^hat Sicherheitslücke"):
                for i in e["systems"]:
                    r.add(f"#{i}", g.name(i), g.departments(i), g.nodes[p].data["name"], e["version"] or "ohne Angabe", e["fixed"] or "keine Behebung bekannt")
            r.rows.sort(key=lambda x: x["cells"])
            f = node.data
            r.notes.append(f"Schwere {vulns.SEVERITIES[f['severity']]}" + (", wird laut CISA bereits ausgenutzt" if f["exploited"] else "") + f". {f['summary']}".rstrip())
            marks = [f"{g.name(m['system_id'])} ({m['reason']})" for m in g.vulns["cleared"] if m["vuln"] == f["id"]]
            if marks:
                r.notes.append(f"Als nicht betroffen gekennzeichnet: {'; '.join(dict.fromkeys(marks))}.")
        r.notes += [n for n in [g.without_sbom()] if n]
    elif node.kind == "risk":
        r.columns = ["KI-Anwendung", "Abteilungen", "Stufe", "Maßnahmen"]
        for s, _ in g.next(node.id, "^hat Risiko"):
            system = g.by_id[s[7:]]
            r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]), g.rated(system["risk_check"]["entries"][node.id[5:]], risks.BEFORE)[1], len(measures.open_for(system["measures"], node.id[5:])) or "keine")
        r.notes.append(_unchecked(g, g.systems))
    elif node.kind == "requirement":
        r.columns = ["KI-Anwendung", "Stand", "Nachweis"]
        for s, e in g.next(node.id, "^wird geprüft gegen"):
            r.add(f"#{s[7:]}", g.nodes[s].label, standards.STATES.get(e["state"], "offen"), e["note"] or "offen")
        if len(r.rows) < len(g.systems):
            r.notes.append(f"Bei {len(g.systems) - len(r.rows)} KI-Anwendungen ist zu dieser Vorgabe noch nichts eingetragen.")
    elif node.kind == "measure":
        return tasks(g, q.model_copy(update={"thema": node.id}))
    else:
        r.columns = ["KI-Anwendung", "Abteilungen"]
        for relation in ("^nutzt", "^gehört zu"):
            for s, _ in g.next(node.id, relation):
                r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]))
    matching, where = g.matching(q)
    r.understood += where
    everyone = len({x["link"] for x in r.rows})
    r.rows = [x for x in r.rows if x["link"][1:] in {s["id"] for s in matching}]
    if where:                  # eine zu enge Auswahl darf nie wie „nicht betroffen“ aussehen
        r.notes.insert(0, f"Ohne diese Einschränkung sind es {everyone} von {len(g.systems)} KI-Anwendungen.")
    r.notes = [n for n in r.notes if n]
    count = len({x["link"] for x in r.rows})
    names = sorted({o for x in r.rows for o in (g.nodes[n].label for n, _ in g.next(f"system:{x['link'][1:]}", "gehört zu"))})
    r.summary = f"{node.label}{f' {version}' if version else ''}: {count} von {len(g.systems)} KI-Anwendungen" + (f", Abteilungen: {', '.join(names)}" if names else "") + (f", nur{where}" if where else "") + "."
    return r


def _unchecked(g: Graph, systems: list[dict]) -> str:
    left = [g.name(s["id"]) for s in systems if s["risks"]["done"] < s["risks"]["total"]]
    return f"Bei {len(left)} von {len(systems)} KI-Anwendungen ist die Risikoprüfung noch nicht vollständig, dort können weitere Risiken fehlen." if left else ""


def _condition(g: Graph, f) -> tuple:
    """(Test, Text) zu einem Filter. Unbekannte Felder und Werte sind ein Fehler, damit nie etwas anderes gezählt wird als gefragt"""
    wanted = f.wert.strip().casefold()
    extra = next((e for e in EXTRA if e[0] == f.feld and g.user.reads(e[2])), None)
    if extra:
        if wanted not in ("ja", "nein"):
            raise store.Invalid(f"„{f.feld}“ kennt nur ja und nein.")
        return lambda s: (extra[3](s) == (wanted == "ja")) != f.nicht, f"{extra[1]}: {'nicht ' if f.nicht else ''}{wanted}"
    fld = next((x for x in g.fields if x["key"] == f.feld), None)
    if not fld:
        raise store.Invalid(f"Das Feld „{f.feld}“ gibt es nicht.")
    text = f"{fld['label']}: {'nicht ' if f.nicht else ''}{f.wert}"
    if wanted in ("offen", "leer", ""):
        return lambda s: (schema.shown(fld, s["values"]) in ("offen", "–")) != f.nicht, f"{fld['label']}: {'nicht ' if f.nicht else ''}offen"
    if fld["options"] is not None:
        # Erst genau, dann als Wortanfang: „hoch“ meint „Hoch (Anhang III)“, aber nie auch „sehr hoch“
        named = {o["id"]: [o["id"].casefold(), o["label"].casefold(), (o.get("name") or "").casefold()] for o in fld["options"]}
        ids = [i for i, names in named.items() if wanted in names] or [i for i, names in named.items() if any(n.startswith(wanted) for n in names)]
        if not ids:
            raise store.Invalid(f"„{fld['label']}“ kennt den Wert „{f.wert}“ nicht. Möglich: {', '.join(o['label'] for o in fld['options'])}.")
        return lambda s: (fld["type"] == "tests" and bool(set(ids) & schema.tests(s["values"][fld["key"]]).keys()) or bool(set(ids) & set(s["values"][fld["key"]].split(",")))) != f.nicht, text
    return lambda s: (wanted in schema.shown(fld, s["values"]).casefold()) != f.nicht, text


def listing(g: Graph, q: Query) -> Result:
    """Zählen und filtern nach allen Feldern, die die Rolle lesen darf, eigene eingeschlossen"""
    found, about, other, problem = g.within(q)
    if problem:
        return problem
    if other:
        return impact(g, q)
    group = next((f for f in g.fields if f["key"] == q.gruppe), None)
    if q.gruppe and not group:
        raise store.Invalid(f"Das Feld „{q.gruppe}“ gibt es nicht.")
    where = g.matching(q)[1].removeprefix(" mit ")
    r = Result("KI-Anwendungen" + about + (f", gezählt nach {group['label']}" if group else ""))
    r.summary = f"{len(found)} von {len(g.systems)} KI-Anwendungen passen" + (f" ({where})." if where else ".")
    if group:
        def shares(s):
            return schema.shown(group, s["values"]).split(", ") if group["type"] == "multi" else [schema.shown(group, s["values"])]
        count = Counter(v for s in found for v in shares(s))
        r.columns = [group["label"], "Anzahl", "KI-Anwendungen"]
        for value, n in count.most_common():
            r.add("", value, n, ", ".join(g.name(s["id"]) for s in found if value in shares(s)))
        if group["type"] == "multi":
            r.notes.append("Eine Anwendung kann zu mehreren Werten gehören, die Summe kann deshalb höher sein.")
        return r
    shown = [f for f in g.fields if f["key"] in {x.feld for x in q.filter}]
    basic = [f for f in g.fields if f["key"] in ("risk", "department", "status") and f not in shown]
    r.columns = ["KI-Anwendung", *[f["label"] for f in (*shown, *basic)]]
    for s in found:
        r.add(f"#{s['id']}", g.name(s["id"]), *[schema.shown(f, s["values"])[:300] for f in (*shown, *basic)])
    return r


def profile(g: Graph, q: Query) -> Result:
    node, problem = g.one(q)
    if not node:
        return problem
    if node.kind != "system":
        return impact(g, q.model_copy(update={"thema": node.id}))
    s = g.by_id[node.id[7:]]
    r, link = Result(f"Steckbrief von {node.label}", ["Angabe", "Inhalt"]), ""
    r.add(f"#{s['id']}", node.label, "Factsheet geprüft" if s["reviewed"] else "Factsheet im Entwurf")
    shown = [(f, schema.shown(f, s["values"])) for f in g.fields]
    for f, value in shown:
        if value not in ("offen", "–", "entfällt"):
            r.add(link, f["label"], value)
    if "risks" in s:
        r.add(link, "Risiken", f"{len(s['risks']['applies'])} treffen zu, {s['risks']['done']} von {s['risks']['total']} geprüft" + "".join(f"; {g.nodes[f'risk:{i}'].label}" for i in s["risks"]["applies"] if f"risk:{i}" in g.nodes))
        r.add(link, "Maßnahmen", "; ".join(measures.short(m) for m in s["measures"]) or "keine")
    if "packages" in s:
        r.add(link, "Pakete laut SBOM", s["packages"] or schema.missing(s["values"]))
        models = [g.nodes[n].data["name"] for n, _ in g.next(node.id, "enthält") if g.nodes[n].data["kind"] == "model"]
        r.add(link, "KI-Modelle laut SBOM", ", ".join(dict.fromkeys(models)) or "keine eingetragen")
        if g.user.reads("area.vulns"):
            severity = Counter(f["severity"] for f in g.vulns["findings"] if any(s["id"] in h["systems"] for h in f["hits"]))
            r.add(link, "Bekannte Sicherheitslücken", ", ".join(f"{label} {severity[k]}" for k, label in vulns.SEVERITIES.items() if severity[k]) or ("keine gefunden" if s["packages"] else "nicht prüfbar, SBOM fehlt"))
    data = [g.nodes[n].label for n, _ in g.next(node.id, "nutzt")]
    if data:
        r.add(link, "Daten", ", ".join(data))
    left = [f["label"] for f, value in shown if value == "offen"]
    r.summary = f"{node.label}: {len(shown) - len(left)} von {len(shown)} Angaben im Factsheet, die du sehen darfst, sind geklärt."
    if left:
        r.notes.append(f"Noch offen: {', '.join(left)}.")
    return r


def assessed(g: Graph, q: Query) -> Result:
    """Zutreffende Risiken, auf Wunsch nur ab einer Stufe oder nur solche ab Hoch ohne Maßnahme"""
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    if only and only.kind == "measure":
        return tasks(g, q)
    least = HIGH if q.unbehandelt else LEVELS.index(q.stufe) if q.stufe in LEVELS else -1
    r = Result("Zutreffende Risiken" + about + (f" ab Stufe {risks.LEVELS[least][1]}" if least >= 0 else "") + (" ohne Maßnahme" if q.unbehandelt else ""),
               ["KI-Anwendung", "Risiko", "Stufe", "Nach den Maßnahmen", "Maßnahmen", "Ursachen"])
    unrated, found = 0, []
    for s in systems:
        for i in s["risks"]["applies"]:
            check, against = s["risk_check"]["entries"][i], measures.open_for(s["measures"], i)
            refs = check.get("causes", [])
            if only and not (only.id == f"risk:{i}" or only.id in refs):
                continue
            level, text = g.rated(check, risks.BEFORE)
            unrated += level < 0
            if level >= least and not (q.unbehandelt and against):
                found.append((level, s, i, text, g.rated(check, risks.AFTER)[1], against, refs))
    for _, s, i, before, after, against, refs in sorted(found, key=lambda x: -(risks.score(x[1]["risk_check"]["entries"][x[2]], risks.BEFORE) or 0)):
        r.add(f"#{s['id']}", g.name(s["id"]), f"{i} {g.risks[i]['title'] if i in g.risks else ''}".strip(), before, after, "; ".join(measures.short(m) for m in against) or "keine", ", ".join(s["risk_check"]["causes"][x] for x in refs) or "offen")
    r.summary = f"{len(found)} Risiken in {len({x[1]['id'] for x in found})} KI-Anwendungen."
    if least >= 0 and unrated:
        r.notes.append(f"Nicht enthalten sind zutreffende Risiken ohne Bewertung, das sind {unrated}.")
    r.notes += [n for n in [_unchecked(g, systems)] if n]
    return r


def tasks(g: Graph, q: Query) -> Result:
    """Maßnahmen mit Verantwortlichen und Terminen"""
    person = q.thema.casefold() if q.thema and any(q.thema.casefold() in m["responsible"].casefold() for s in g.systems for m in s["measures"]) and not g.find(q.thema, ("system", "department")) else ""
    systems, about, only, problem = (g.matching(q)[0], f" von {q.thema}{g.matching(q)[1]}", None, None) if person else g.within(q)
    if problem:
        return problem
    r = Result(("Überfällige Maßnahmen" if q.ueberfaellig else "Maßnahmen") + about + (f", Stand {measures.STATES[q.stand]}" if q.stand else ""),
               ["Maßnahme", "KI-Anwendung", "Risiken", "Verantwortlich", "Fällig am", "Stand"])
    found = [(m, s) for s in systems for m in s["measures"] if person in m["responsible"].casefold() and (not q.stand or m["state"] == q.stand) and (not q.ueberfaellig or measures.overdue(m))
             and (not only or only.id == f"measure:{m['id']}" or only.id in {f"risk:{i}" for i in m["risks"]} | {f"requirement:{i}" for i in m["requirements"]})]
    for m, s in sorted(found, key=lambda x: (x[0]["due"] or "9999", x[0]["number"])):
        r.add(f"#{s['id']}", f"{m['number']} {m['title']}", g.name(s["id"]), ", ".join(m["risks"]) or "keine", m["responsible"] or "offen",
              (schema.german(m["due"]) if m["due"] else "offen") + (" überfällig" if measures.overdue(m) else ""), measures.STATES[m["state"]])
    late = sum(measures.overdue(m) for m, _ in found)
    r.summary = f"{len(found)} Maßnahmen, davon {late} überfällig."
    return r


def flaws(g: Graph, q: Query) -> Result:
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    if only and only.kind != "package":
        return impact(g, q)
    ids = {s["id"] for s in systems}
    r = Result("Sicherheitslücken" + about + (", die bereits ausgenutzt werden" if q.stufe == "ausgenutzt" else f", Schwere {vulns.SEVERITIES[q.stufe]}" if q.stufe in vulns.SEVERITIES else ""),
               ["Lücke", "Schwere", "Wird ausgenutzt", "Pakete", "KI-Anwendungen", "Behoben ab"])
    affected = set()
    for f in g.vulns["findings"]:
        hits = [h for h in f["hits"] if ids & set(h["systems"]) and (not only or only.id == f"package:{h['kind']}/{h['name']}")]
        if not hits or (q.stufe == "ausgenutzt" and not f["exploited"]) or (q.stufe in vulns.SEVERITIES and f["severity"] != q.stufe):
            continue
        mine = list(dict.fromkeys(i for h in hits for i in h["systems"] if i in ids))
        affected |= set(mine)
        r.add("#pakete", f["id"], vulns.SEVERITIES[f["severity"]], "ja" if f["exploited"] else "nein", ", ".join(dict.fromkeys(h["name"] for h in hits)), ", ".join(map(g.name, mine)),
              ", ".join(dict.fromkeys(h["fixed"] for h in hits if h["fixed"])) or "keine Behebung bekannt")
    r.summary = f"{len(r.rows)} Sicherheitslücken in {len(affected)} von {len(systems)} KI-Anwendungen."
    if marked := sum(m["system_id"] in ids for m in g.vulns["cleared"]):
        r.notes.append(f"Nicht mitgezählt sind {marked} Funde, die jemand als nicht betroffen gekennzeichnet hat.")
    if not any(f["checked_at"] for f in catalogs.vulnerabilities()["feeds"]):
        r.notes.append("Die Listen mit Sicherheitslücken sind noch nicht geladen, es zählen nur von Hand erfasste.")
    r.notes += [n for n in [g.without_sbom()] if n]
    if len(ids & g.vulns["unchecked"].keys()):
        r.notes.append("Einzelne Pakete lassen sich nicht prüfen, die Gründe stehen unter „Pakete“.")
    return r


def shared(g: Graph, q: Query) -> Result:
    """Gemeinsame Ursachen: Aus welchem Modell, Paket oder Datenbestand entstehen Risiken in mehreren Anwendungen, und wer nutzt es noch?"""
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    ids, r = {s["id"] for s in systems}, Result("Ursachen von Risiken" + about, ["Ursache", "KI-Anwendungen mit Risiko", "Risiken", "Nutzen es auch, ohne Risiko mit dieser Ursache"])
    found = []
    for ref in dict.fromkeys(a for a, relation in g.edges if relation == "ist Ursache von"):
        links = [(risk, e["system"]) for risk, e in g.next(ref, "ist Ursache von") if e["system"] in ids]
        if not links or (only and only.id not in (ref, *[risk for risk, _ in links])):
            continue
        hit = list(dict.fromkeys(i for _, i in links))
        label = g.nodes[ref].label if ref in g.nodes else next(s["risk_check"]["causes"][ref] for s in systems if ref in s["risk_check"]["causes"])
        users = [s[7:] for relation in ("^enthält", "^nutzt") for s, _ in g.next(ref, relation)]
        found.append((len(hit), label, hit, sorted({risk[5:] for risk, _ in links}), [i for i in dict.fromkeys(users) if i not in hit]))
    for n, label, hit, risk_ids, others in sorted(found, key=lambda x: (-x[0], x[1])):
        r.add(f"#{hit[0]}" if n == 1 else "", label, f"{n}: {', '.join(map(g.name, hit))}", ", ".join(risk_ids), ", ".join(map(g.name, others)) or "keine")
    r.summary = f"{len(found)} eingetragene Ursachen, {sum(x[0] > 1 for x in found)} davon betreffen mehrere KI-Anwendungen."
    without = sum(not c.get("causes") for s in systems for i in s["risks"]["applies"] for c in [s["risk_check"]["entries"][i]])
    if without:
        r.notes.append(f"Bei {without} zutreffenden Risiken ist noch keine Ursache eingetragen.")
    return r


def gaps(g: Graph, q: Query) -> Result:
    """Fehlende Angaben, zu einem Feld, einer Anwendung oder im Überblick"""
    wanted = q.thema.casefold()
    fld = next((f for f in g.fields if wanted and wanted in (f["key"], f["label"].casefold())), None)
    if fld:
        systems, where = g.matching(q)
        missing = [s for s in systems if fld["key"] in s["open"] or schema.shown(fld, s["values"]) == "offen"]
        r = Result(f"KI-Anwendungen ohne Angabe zu „{fld['label']}“{where}", ["KI-Anwendung"], summary=f"Bei {len(missing)} von {len(systems)} KI-Anwendungen{where} fehlt „{fld['label']}“.")
        for s in missing:
            r.add(f"#{s['id']}", g.name(s["id"]))
        return r
    extra = next((e for e in EXTRA if e[0] in wanted and g.user.reads(e[2])), None)       # „SBOM“ und „Testdatensatz“ sind keine Felder, fehlen aber genauso
    if extra:
        return listing(g, Query(art="liste", filter=[*q.filter, Filter(feld=extra[0], wert="nein")]))
    systems, about, other, problem = g.within(q)
    if problem or other:
        return problem or impact(g, q)
    r = Result("Fehlende Angaben" + about, ["KI-Anwendung", "Offene Felder", *["SBOM"] * g.user.reads("area.sbom"), *["Testdatensatz"] * g.user.reads("dataset.dataset_name"), *["Risiken geprüft"] * g.user.reads("area.risks")])
    labels = {f["key"]: f["label"] for f in g.fields}
    for s in sorted(systems, key=lambda s: -len(s["open"])):
        r.add(f"#{s['id']}", g.name(s["id"]), f"{len(s['open'])}: {', '.join(labels[k] for k in s['open'])}" if s["open"] else "keine", *([("vorhanden" if s["packages"] else schema.missing(s["values"]))] if "packages" in s else []),
              *(["vorhanden" if s["test_datasets"] else schema.missing(s["values"])] if g.user.reads("dataset.dataset_name") else []), *([f"{s['risks']['done']} von {s['risks']['total']}"] if "risks" in s else []))
    r.summary = f"{sum(bool(s['open']) for s in systems)} von {len(systems)} KI-Anwendungen haben offene Felder, zusammen {sum(len(s['open']) for s in systems)}."
    return r


def nothing(_g: Graph, _q: Query) -> Result:
    return Result("Keine Frage zum Inventar", summary="Dazu kann ich nichts sagen. Ich beantworte Fragen zu dem, was in KIMS steht: KI-Anwendungen, Risiken, Maßnahmen, Vorgaben, Daten, Pakete und Sicherheitslücken.")


def passages(g: Graph) -> list[dict]:
    """Alle Texte, in denen die Textsuche nachsieht: Kapitel, lange Felder, Begründungen, Maßnahmen, Nachweise und Datenkatalog"""
    result, titles = [], {c["id"]: c["title"] for c in schema.CHAPTERS}

    def add(where: str, link: str, text: str) -> None:
        result.extend({"where": where, "link": link, "text": part} for part in textsearch.split(text))
    for s in g.systems:
        name, link = g.name(s["id"]), f"#{s['id']}"
        for f in g.fields:
            if f["long"]:
                add(f"{name}, {f['label']}", link, s["values"][f["key"]])
        for f in schema.CRITERIA_FIELDS:
            if f["key"].endswith("_reason") and f["key"] in s["values"]:
                add(f"{name}, {f['label']}", link, s["values"][f["key"]])
        for c, d in s["documentation"].items():
            add(f"{name}, Kapitel {c} {titles.get(c, '')}", link, d["text"])
        for i, check in s.get("risk_check", {}).get("entries", {}).items():
            add(f"{name}, Risiko {i}", link, check["note"])
        for m in s.get("measures", []):
            add(f"{name}, Maßnahme {m['number']}", link, "\n".join(filter(None, [m["title"], m["description"]])))
        for requirement, e in g.next(f"system:{s['id']}", "wird geprüft gegen"):
            add(f"{name}, Vorgabe {g.nodes[requirement].label if requirement in g.nodes else requirement[12:]}", link, e["note"])
        for d in s.get("datasets", []):
            add(f"{name}, Datensatz {d['number']}", link, "\n".join(v for k, v in d["values"].items() if v and k != "location"))
    for d in g.sources:
        add(f"Datenkatalog {d['number']} {d['values']['name']}", "#daten", "\n".join(schema.shown(f, d["values"]) for f in sources.FIELDS if f["long"] and d["values"].get(f["key"])))
    return result


# Abfrage: (Funktion, nötiges Recht, Bezeichnung für den Hinweis)
QUERIES = {"auswirkung": (impact, "", ""), "liste": (listing, "", ""), "steckbrief": (profile, "", ""), "risiken": (assessed, "area.risks", "Risiken"), "massnahmen": (tasks, "area.risks", "Maßnahmen"),
           "luecken": (flaws, "area.vulns", "Sicherheitslücken"), "ursachen": (shared, "area.risks", "Risiken und ihre Ursachen"), "fehlt": (gaps, "", ""), "unklar": (nothing, "", "")}


# Zusätze, die nur manche Abfragen kennen, mit ihren Werten. Bezeichnungen gelten auch, Modelle schreiben oft „in Arbeit“ statt „arbeit“.
GRADES = {("risiken", "stufe"): dict(risks.LEVELS), ("luecken", "stufe"): {**vulns.SEVERITIES, "ausgenutzt": "ausgenutzt"}, ("massnahmen", "stand"): measures.STATES}


def _tidy(q: Query) -> tuple[Query, list[str]]:
    """Zusätze an die richtige Stelle bringen und prüfen. Dazu die, mit denen diese Abfrage nichts anfangen kann: Die Antwort nennt sie."""
    change, ignored = {"filter": []}, []
    for f in q.filter:
        if (q.art, f.feld) in GRADES and not f.nicht:
            change[f.feld] = f.wert
        elif q.art == "risiken" and f.feld == "risk" and f.wert.casefold() in {x.casefold() for level in risks.LEVELS for x in level}:
            change["stufe"] = f.wert         # „hohe Risiken“ meint die Stufe in der Risikomatrix, nicht „Hochrisiko“ nach KI-Verordnung
        elif f.wert.strip() or q.art == "liste" and not q.gruppe:        # leer heißt nur beim Filtern „offen“, sonst hat das Modell bloß das Feld genannt
            change["filter"].append(f)
    q = q.model_copy(update=change)
    for key in ("stufe", "stand"):
        if value := getattr(q, key).strip().casefold():
            known = GRADES.get((q.art, key))
            found = next((i for i, label in (known or {}).items() if value in (i.casefold(), label.casefold())), "")
            if known and not found:
                raise store.Invalid(f"„{key}“ kennt den Wert „{value}“ nicht. Möglich: {', '.join(known)}.")
            q = q.model_copy(update={key: found})
            ignored += [] if known else [value]
    if q.filter and q.art in ("steckbrief", "suche"):
        ignored += [f"{f.feld}: {f.wert}" for f in q.filter]
    ignored += [word for word, on, art in (("unbehandelt", q.unbehandelt, "risiken"), ("überfällig", q.ueberfaellig, "massnahmen")) if on and q.art != art]
    return q, ignored


async def run(user: access.Access, q: Query) -> Result:
    q, ignored = _tidy(q)
    g = await asyncio.to_thread(Graph, user)
    if q.art == "suche" and len(named := g.find(q.thema, ("system",))) == 1:           # „Was ist docsi?“ meint die Anwendung, keine Textstelle
        q = q.model_copy(update={"art": "steckbrief", "thema": named[0].id})
    if q.art == "suche":
        r = Result(f"Textsuche nach „{q.thema}“", ["Fundstelle", "Auszug"])
        found = await textsearch.search(q.thema, passages(g))
        for p in found:
            r.add(p["link"], p["where"], p["text"])
        r.summary = f"{len(found)} passende Textstellen." if found else "Keine passende Textstelle."
    else:
        action, right, label = QUERIES[q.art]
        if right and not user.reads(right) or q.art == "luecken" and not user.reads("area.sbom"):
            return Result("Kein Zugriff", summary=f"{label} darf die Rolle „{user.role}“ nicht sehen.")
        r = await asyncio.to_thread(action, g, q)
        if q.filter and q.art in ("risiken", "massnahmen", "luecken", "ursachen"):       # sonst sieht „0 Risiken“ aus wie „es gibt keine“
            systems, where = g.matching(q)
            r.notes.insert(0, f"Berücksichtigt sind nur KI-Anwendungen{where}, das sind {len(systems)} von {len(g.systems)}.")
    if ignored and q.art != "unklar":
        r.notes.insert(0, f"In dieser Antwort nicht berücksichtigt: {', '.join(ignored)}.")
    if user.scope == "own" and q.art != "unklar":
        r.notes.append("Bezogen auf die KI-Anwendungen, denen du zugeordnet bist.")
    return r
