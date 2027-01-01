"""Der Graph zur Ontologie und ein fester Katalog von Abfragen, aus dem der Chat auswählt.

Der Graph entsteht im Speicher aus Daten, die access.py schon auf die Rechte der Person gekürzt hat. Was sie nicht sehen darf, ist
also gar nicht erst drin. Er bleibt nur, bis jemand etwas speichert, und kann deshalb nicht veralten. Zählen, Filtern und Auswirkungen rechnet dieser Teil, nie
das Sprachmodell. Pakete, Datensätze und Einträge im Datenkatalog haben als Knoten dieselben Kennungen wie die Ursachen in causes.py.
"""
import asyncio
import difflib
import json
from collections import Counter
from dataclasses import dataclass, field

import access
import catalogs
import inventory
import measures
import risks
import sbom
import schema
import settings
import sources
import standards
import store
import textsearch
import vulns
from lang import ENGLISH, current, tr, word
from models import Filter, Query
from web import detailed

LEVELS = [i for i, _ in risks.LEVELS]
# Angaben, die keine Felder des Factsheets sind, sich aber genauso filtern lassen: (Kennung, Bezeichnung, nötiges Recht, Wert)
EXTRA = [("sbom", "SBOM vorhanden", "area.sbom", lambda s: s.get("packages", 0) > 0),
         ("testdatensatz", "Testdatensatz vorhanden", "dataset.dataset_name", lambda s: s.get("test_datasets", 0) > 0),
         ("datensatzdoku", "Datensatz-Dokumentation vorhanden", "dataset.dataset_name", lambda s: s.get("dataset_docs", {}).get("state") == "vorhanden"),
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
    steps: list[str] = field(default_factory=list)          # wie die Textsuche gelaufen ist
    node: str = ""                                          # Knoten, um den es geht, für das Bild des Graphen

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
        self.texts: list[dict] | None = None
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
            node = self._node(f"package:{p['kind']}/{p['name']}", f"{word(sbom.KINDS[p['kind']])} {p['name']}", [p["name"]], p)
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

    def around(self, node_id: str) -> list[str]:
        """Zusammenhang zu einem Texttreffer: Beziehungen zu den Nachbarn, Schritt für Schritt bis zur eingestellten Tiefe. Von Paketen zählen nur KI-Modelle."""
        most, found, seen, level = settings.get("graph_context"), [], {node_id}, [node_id]
        for depth in range(settings.get("graph_depth")):
            following = []
            for at in level:
                for relation in settings.get("graph_relations"):
                    for way in (relation, f"^{relation}") if depth else (relation,):
                        for other, _ in self.next(at, way):
                            if other in seen or other not in self.nodes or (relation == "enthält" and "package:model/" not in (f"{at} {other}")):
                                continue
                            seen.add(other)
                            following.append(other)
                            a, b = (at, other) if way == relation else (other, at)
                            found.append(f"{word(relation)} {self.nodes[b].label}" if a == node_id else f"{self.nodes[a].label} {word(relation)} {self.nodes[b].label}")
                            if len(found) >= most:
                                return found
            level = following
        return found

    def _departments(self, s: dict) -> list[dict]:
        f = next((f for f in self.fields if f["key"] == "department"), None)
        return [o for o in f["options"] if o["id"] in s["values"]["department"].split(",")] if f else []

    # ---------- Kleine Helfer ----------
    def name(self, system_id: str) -> str:
        s = self.by_id[system_id]
        return f"{s['number']} {s['values'].get('name', '')}".strip()

    def departments(self, system_id: str) -> str:
        if not self.user.reads("field.department"):
            return tr("kein Zugriff", "no access")
        return ", ".join(self.nodes[n].label for n, _ in self.next(f"system:{system_id}", "gehört zu")) or word("offen")

    def without_sbom(self) -> str:
        missing = [self.name(s["id"]) for s in self.systems if not s.get("packages")]
        return tr(f"{len(missing)} von {len(self.systems)} KI-Anwendungen haben keine SBOM. Ob sie betroffen sind, lässt sich nicht prüfen: {', '.join(missing)}.",
                  f"{len(missing)} of {len(self.systems)} AI applications have no SBOM. Whether they are affected cannot be checked: {', '.join(missing)}.") if missing else ""

    def rated(self, check: dict, pair: tuple) -> tuple[int, str]:
        """Stufe als Zahl zum Vergleichen und als Text, -1 ohne Bewertung"""
        value = risks.score(check, pair)
        if not value:
            return -1, tr("nicht bewertet", "not rated")
        level = risks.level(value, self.starts)
        return LEVELS.index(level), f"{word(dict(risks.LEVELS)[level])} ({value})"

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
        return list(dict.fromkeys(names[m] for m in difflib.get_close_matches(text.casefold(), names, 3, settings.get("graph_similar"))))

    def one(self, query: Query, kinds: tuple = tuple(KINDS)) -> tuple[Node | None, Result | None]:
        """Ein Knoten zum Thema der Frage, sonst eine Rückfrage oder der Hinweis, dass KIMS nichts dazu kennt"""
        found, searched = self.find(query.thema, kinds), tr(f"Gesucht: „{query.thema}“", f"Searched for: “{query.thema}”")
        if len(found) == 1:
            return found[0], None
        if not found:
            close = self.similar(query.thema)
            return None, Result(searched, summary=tr(f"Zu „{query.thema}“ gibt es in den Daten, die du sehen darfst, keinen Eintrag.", f"There is no entry for “{query.thema}” in the data you may see."),
                                notes=[tr(f"Ähnlich geschrieben: {', '.join(close)}.", f"Similar spelling: {', '.join(close)}.")] if close else [])
        most = settings.get("graph_choices")
        choices = [{"label": f"{word(KINDS[n.kind])}: {n.label}", "query": {**query.model_dump(), "thema": n.id}} for n in found[:most]]
        more = [tr(f"Es gibt {len(found) - most} weitere Treffer. Ein genauerer Name hilft.", f"There are {len(found) - most} more matches. A more exact name helps.")] if len(found) > most else []
        return None, Result(searched, summary=tr(f"„{query.thema}“ passt zu {len(found)} Einträgen. Was meinst du?", f"“{query.thema}” matches {len(found)} entries. Which one do you mean?"), choices=choices, notes=more)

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
        return systems, tr(f" zu {node.label}{where}", f" for {node.label}{where}"), node if ids is None else None, None

    def matching(self, query: Query) -> tuple[list[dict], str]:
        """Anwendungen, die zu den Filtern der Frage passen, und die Filter als Text"""
        tests = [_condition(self, f) for f in query.filter]
        return [s for s in self.systems if all(t(s) for t, _ in tests)], tr(" mit ", " with ") + ", ".join(text for _, text in tests) if tests else ""


def _shown(f: dict, s: dict) -> str:
    """Wert eines Feldes, feste Bezeichnungen in der Sprache der Anfrage"""
    text = schema.shown(f, s["values"])
    return ", ".join(word(x) for x in text.split(", ")) if f["type"] == "multi" else word(text)


def _short(m: dict) -> str:
    return tr(measures.short(m), f"{m['number']} {m['title']} ({', '.join(filter(None, [ENGLISH[measures.STATES[m['state']]], m['responsible'], m['due'] and 'by ' + m['due']]))})")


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
            problem.notes.append(tr("Der Graph enthält nur Sicherheitslücken, die ein Paket aus einer vorhandenen SBOM treffen.", "The graph only contains vulnerabilities that hit a package from an available SBOM."))
        problem.notes += [n for n in [g.without_sbom()] if n]
        return problem
    if node.kind == "system":
        return profile(g, q.model_copy(update={"thema": node.id}))
    r = Result(node=node.id, understood=f"{tr('Auswirkung von', 'Impact of')} {'' if node.kind == 'package' else word(KINDS[node.kind]) + ' '}{node.label}" + (f", Version {version}" if version else ""))
    if node.kind in ("package", "vulnerability"):
        r.columns = [word("KI-Anwendung"), tr("Abteilungen", "Departments"), word("Paket"), "Version", *[tr("Behoben ab", "Fixed in")] * (node.kind == "vulnerability")]
        if node.kind == "package":
            r.focus = {"package": node.data["name"]}
            others = Counter(e["version"] or word("ohne Angabe") for _, e in g.next(node.id, "^enthält") if version and e["version"] != version and not e["version"].startswith(f"{version}."))
            if others:
                r.notes.append(tr(f"In anderen Versionen kommt es auch vor: {', '.join(f'{v} in {n}' for v, n in others.most_common(10))}. Betrifft die Lücke einen Bereich von Versionen, bitte ohne Version fragen.",
                                  f"It also occurs in other versions: {', '.join(f'{v} in {n}' for v, n in others.most_common(10))}. If the vulnerability affects a range of versions, please ask without a version."))
            for s, e in sorted(g.next(node.id, "^enthält"), key=lambda x: g.nodes[x[0]].label):
                if not version or e["version"] == version or e["version"].startswith(f"{version}."):
                    r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]), node.data["name"], e["version"] or word("ohne Angabe"))
        else:
            r.focus = {"vulnerability": node.data["id"]} if g.next(node.id, "^hat Sicherheitslücke") else {}
            for p, e in g.next(node.id, "^hat Sicherheitslücke"):
                for i in e["systems"]:
                    r.add(f"#{i}", g.name(i), g.departments(i), g.nodes[p].data["name"], e["version"] or word("ohne Angabe"), e["fixed"] or tr("keine Behebung bekannt", "no fix known"))
            r.rows.sort(key=lambda x: x["cells"])
            f = node.data
            r.notes.append(f"{tr('Schwere', 'Severity')} {word(vulns.SEVERITIES[f['severity']])}" + (tr(", wird laut CISA bereits ausgenutzt", ", already exploited according to CISA") if f["exploited"] else "") + f". {f['summary']}".rstrip())
            marks = [f"{g.name(m['system_id'])} ({m['reason']})" for m in g.vulns["cleared"] if m["vuln"] == f["id"]]
            if marks:
                r.notes.append(f"{tr('Als nicht betroffen gekennzeichnet', 'Marked as not affected')}: {'; '.join(dict.fromkeys(marks))}.")
        r.notes += [n for n in [g.without_sbom()] if n]
    elif node.kind == "risk":
        r.columns = [word("KI-Anwendung"), tr("Abteilungen", "Departments"), tr("Stufe", "Level"), tr("Maßnahmen", "Measures")]
        for s, _ in g.next(node.id, "^hat Risiko"):
            system = g.by_id[s[7:]]
            r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]), g.rated(system["risk_check"]["entries"][node.id[5:]], risks.BEFORE)[1], len(measures.open_for(system["measures"], node.id[5:])) or tr("keine", "none"))
        r.notes.append(_unchecked(g, g.systems))
    elif node.kind == "requirement":
        r.columns = [word("KI-Anwendung"), tr("Stand", "State"), tr("Nachweis", "Evidence")]
        for s, e in g.next(node.id, "^wird geprüft gegen"):
            r.add(f"#{s[7:]}", g.nodes[s].label, word(standards.STATES.get(e["state"], "offen")), e["note"] or word("offen"))
        if len(r.rows) < len(g.systems):
            r.notes.append(tr(f"Bei {len(g.systems) - len(r.rows)} KI-Anwendungen ist zu dieser Vorgabe noch nichts eingetragen.", f"For {len(g.systems) - len(r.rows)} AI applications nothing has been entered for this requirement yet."))
    elif node.kind == "measure":
        return tasks(g, q.model_copy(update={"thema": node.id}))
    else:
        r.columns = [word("KI-Anwendung"), tr("Abteilungen", "Departments")]
        for relation in ("^nutzt", "^gehört zu"):
            for s, _ in g.next(node.id, relation):
                r.add(f"#{s[7:]}", g.nodes[s].label, g.departments(s[7:]))
    matching, where = g.matching(q)
    r.understood += where
    everyone = len({x["link"] for x in r.rows})
    r.rows = [x for x in r.rows if x["link"][1:] in {s["id"] for s in matching}]
    if where:                  # eine zu enge Auswahl darf nie wie „nicht betroffen“ aussehen
        r.notes.insert(0, tr(f"Ohne diese Einschränkung sind es {everyone} von {len(g.systems)} KI-Anwendungen.", f"Without this restriction it is {everyone} of {len(g.systems)} AI applications."))
    r.notes = [n for n in r.notes if n]
    count = len({x["link"] for x in r.rows})
    names = sorted({o for x in r.rows for o in (g.nodes[n].label for n, _ in g.next(f"system:{x['link'][1:]}", "gehört zu"))})
    r.summary = f"{node.label}{f' {version}' if version else ''}: {count} {tr('von', 'of')} {len(g.systems)} {word('KI-Anwendungen')}" + (f", {tr('Abteilungen', 'departments')}: {', '.join(names)}" if names else "") + (f", {tr('nur', 'only')}{where}" if where else "") + "."
    return r


def _unchecked(g: Graph, systems: list[dict]) -> str:
    left = [g.name(s["id"]) for s in systems if s["risks"]["done"] < s["risks"]["total"]]
    return tr(f"Bei {len(left)} von {len(systems)} KI-Anwendungen ist die Risikoprüfung noch nicht vollständig, dort können weitere Risiken fehlen.",
              f"For {len(left)} of {len(systems)} AI applications the risk check is not complete, further risks may be missing there.") if left else ""


def _condition(g: Graph, f) -> tuple:
    """(Test, Text) zu einem Filter. Unbekannte Felder und Werte sind ein Fehler, damit nie etwas anderes gezählt wird als gefragt"""
    wanted, no = f.wert.strip().casefold(), tr("nicht ", "not ") if f.nicht else ""
    extra = next((e for e in EXTRA if e[0] == f.feld and g.user.reads(e[2])), None)
    if extra:
        wanted = {"yes": "ja", "no": "nein"}.get(wanted, wanted)
        if wanted not in ("ja", "nein"):
            raise store.Invalid(tr(f"„{f.feld}“ kennt nur ja und nein.", f"“{f.feld}” only knows yes and no."))
        return lambda s: (extra[3](s) == (wanted == "ja")) != f.nicht, f"{word(extra[1])}: {no}{word(wanted)}"
    fld = next((x for x in g.fields if x["key"] == f.feld), None)
    if not fld:
        raise store.Invalid(tr(f"Das Feld „{f.feld}“ gibt es nicht.", f"There is no field “{f.feld}”."))
    text = f"{word(fld['label'])}: {no}{f.wert}"
    if wanted in ("offen", "leer", "open", "empty", ""):
        return lambda s: (schema.shown(fld, s["values"]) in ("offen", "–")) != f.nicht, f"{word(fld['label'])}: {no}{word('offen')}"
    if fld["options"] is not None:
        # Erst genau, dann als Wortanfang: „hoch“ meint „Hoch (Anhang III)“, aber nie auch „sehr hoch“
        named = {o["id"]: [o["id"].casefold(), o["label"].casefold(), ENGLISH.get(o["label"], "").casefold(), (o.get("name") or "").casefold()] for o in fld["options"]}
        ids = [i for i, names in named.items() if wanted in names] or [i for i, names in named.items() if any(n.startswith(wanted) for n in names if n)]
        if not ids:
            raise store.Invalid(tr(f"„{fld['label']}“ kennt den Wert „{f.wert}“ nicht. Möglich: {', '.join(o['label'] for o in fld['options'])}.", f"“{word(fld['label'])}” does not know the value “{f.wert}”. Possible: {', '.join(word(o['label']) for o in fld['options'])}."))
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
        raise store.Invalid(tr(f"Das Feld „{q.gruppe}“ gibt es nicht.", f"There is no field “{q.gruppe}”."))
    where = g.matching(q)[1].removeprefix(tr(" mit ", " with "))
    r = Result(word("KI-Anwendungen") + about + (f", {tr('gezählt nach', 'counted by')} {word(group['label'])}" if group else ""))
    r.summary = tr(f"{len(found)} von {len(g.systems)} KI-Anwendungen passen", f"{len(found)} of {len(g.systems)} AI applications match") + (f" ({where})." if where else ".")
    if group:
        def shares(s):
            return _shown(group, s).split(", ") if group["type"] == "multi" else [_shown(group, s)]
        count = Counter(v for s in found for v in shares(s))
        r.columns = [word(group["label"]), tr("Anzahl", "Count"), word("KI-Anwendungen")]
        for value, n in count.most_common():
            r.add("", value, n, ", ".join(g.name(s["id"]) for s in found if value in shares(s)))
        if group["type"] == "multi":
            r.notes.append(tr("Eine Anwendung kann zu mehreren Werten gehören, die Summe kann deshalb höher sein.", "An application can belong to several values, so the sum can be higher."))
        return r
    shown = [f for f in g.fields if f["key"] in {x.feld for x in q.filter}]
    basic = [f for f in g.fields if f["key"] in ("risk", "department", "lifecycle") and f not in shown]
    r.columns = [word("KI-Anwendung"), *[word(f["label"]) for f in (*shown, *basic)]]
    for s in found:
        r.add(f"#{s['id']}", g.name(s["id"]), *[_shown(f, s)[:300] for f in (*shown, *basic)])
    return r


def profile(g: Graph, q: Query) -> Result:
    node, problem = g.one(q)
    if not node:
        return problem
    if node.kind != "system":
        return impact(g, q.model_copy(update={"thema": node.id}))
    s = g.by_id[node.id[7:]]
    r, link = Result(tr(f"Steckbrief von {node.label}", f"Profile of {node.label}"), [tr("Angabe", "Item"), tr("Inhalt", "Content")], node=node.id), ""
    r.add(f"#{s['id']}", node.label, word("Factsheet geprüft") if s["reviewed"] else tr("Factsheet im Entwurf", "Factsheet is a draft"))
    shown = [(f, schema.shown(f, s["values"])) for f in g.fields]
    for f, value in shown:
        if value not in ("offen", "–", "entfällt"):
            r.add(link, word(f["label"]), _shown(f, s))
    if "risks" in s:
        r.add(link, tr("Risiken", "Risks"), tr(f"{len(s['risks']['applies'])} treffen zu, {s['risks']['done']} von {s['risks']['total']} geprüft", f"{len(s['risks']['applies'])} apply, {s['risks']['done']} of {s['risks']['total']} checked") + "".join(f"; {g.nodes[f'risk:{i}'].label}" for i in s["risks"]["applies"] if f"risk:{i}" in g.nodes))
        r.add(link, tr("Maßnahmen", "Measures"), "; ".join(_short(m) for m in s["measures"]) or tr("keine", "none"))
    if "packages" in s:
        r.add(link, tr("Pakete laut SBOM", "Packages in the SBOM"), s["packages"] or word(schema.missing(s["values"])))
        models = [g.nodes[n].data["name"] for n, _ in g.next(node.id, "enthält") if g.nodes[n].data["kind"] == "model"]
        r.add(link, tr("KI-Modelle laut SBOM", "AI models in the SBOM"), ", ".join(dict.fromkeys(models)) or tr("keine eingetragen", "none entered"))
        if g.user.reads("area.vulns"):
            severity = Counter(f["severity"] for f in g.vulns["findings"] if any(s["id"] in h["systems"] for h in f["hits"]))
            r.add(link, tr("Bekannte Sicherheitslücken", "Known vulnerabilities"), ", ".join(f"{word(label)} {severity[k]}" for k, label in vulns.SEVERITIES.items() if severity[k]) or (tr("keine gefunden", "none found") if s["packages"] else tr("nicht prüfbar, SBOM fehlt", "cannot be checked, SBOM is missing")))
    data = [g.nodes[n].label for n, _ in g.next(node.id, "nutzt")]
    if data:
        r.add(link, tr("Daten", "Data"), ", ".join(data))
    left = [word(f["label"]) for f, value in shown if value == "offen"]
    r.summary = tr(f"{node.label}: {len(shown) - len(left)} von {len(shown)} Angaben im Factsheet, die du sehen darfst, sind geklärt.", f"{node.label}: {len(shown) - len(left)} of {len(shown)} factsheet items you may see are settled.")
    if left:
        r.notes.append(f"{tr('Noch offen', 'Still open')}: {', '.join(left)}.")
    return r


def assessed(g: Graph, q: Query) -> Result:
    """Zutreffende Risiken, auf Wunsch nur ab einer Stufe oder nur unbehandelte"""
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    if only and only.kind == "measure":
        return tasks(g, q)
    least = LEVELS.index(settings.get("graph_high")) if q.unbehandelt else LEVELS.index(q.stufe) if q.stufe in LEVELS else -1
    r = Result(tr("Zutreffende Risiken", "Applicable risks") + about + (f" {tr('ab Stufe', 'from level')} {word(risks.LEVELS[least][1])}" if least >= 0 else "") + (tr(" ohne Maßnahme", " without a measure") if q.unbehandelt else ""),
               [word("KI-Anwendung"), word("Risiko"), tr("Stufe", "Level"), tr("Nach den Maßnahmen", "After the measures"), tr("Maßnahmen", "Measures"), tr("Ursachen", "Sources")])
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
        r.add(f"#{s['id']}", g.name(s["id"]), f"{i} {g.risks[i]['title'] if i in g.risks else ''}".strip(), before, after, "; ".join(_short(m) for m in against) or tr("keine", "none"), ", ".join(s["risk_check"]["causes"][x] for x in refs) or word("offen"))
    r.summary = f"{len(found)} {tr('Risiken', 'risks')} in {len({x[1]['id'] for x in found})} {word('KI-Anwendungen')}."
    if least >= 0 and unrated:
        r.notes.append(tr(f"Nicht enthalten sind zutreffende Risiken ohne Bewertung, das sind {unrated}.", f"Applicable risks without a rating are not included, there are {unrated}."))
    r.notes += [n for n in [_unchecked(g, systems)] if n]
    return r


def tasks(g: Graph, q: Query) -> Result:
    """Maßnahmen mit Verantwortlichen und Terminen"""
    person = q.thema.casefold() if q.thema and any(q.thema.casefold() in m["responsible"].casefold() for s in g.systems for m in s["measures"]) and not g.find(q.thema, ("system", "department")) else ""
    systems, about, only, problem = (g.matching(q)[0], f" {tr('von', 'of')} {q.thema}{g.matching(q)[1]}", None, None) if person else g.within(q)
    if problem:
        return problem
    r = Result((tr("Überfällige Maßnahmen", "Overdue measures") if q.ueberfaellig else tr("Maßnahmen", "Measures")) + about + (f", {tr('Stand', 'state')} {word(measures.STATES[q.stand])}" if q.stand else ""),
               [word("Maßnahme"), word("KI-Anwendung"), tr("Risiken", "Risks"), tr("Verantwortlich", "Responsible"), tr("Fällig am", "Due on"), tr("Stand", "State")])
    found = [(m, s) for s in systems for m in s["measures"] if person in m["responsible"].casefold() and (not q.stand or m["state"] == q.stand) and (not q.ueberfaellig or measures.overdue(m))
             and (not only or only.id == f"measure:{m['id']}" or only.id in {f"risk:{i}" for i in m["risks"]} | {f"requirement:{i}" for i in m["requirements"]})]
    for m, s in sorted(found, key=lambda x: (x[0]["due"] or "9999", x[0]["number"])):
        r.add(f"#{s['id']}", f"{m['number']} {m['title']}", g.name(s["id"]), ", ".join(m["risks"]) or tr("keine", "none"), m["responsible"] or word("offen"),
              (tr(schema.german(m["due"]), m["due"]) if m["due"] else word("offen")) + (tr(" überfällig", " overdue") if measures.overdue(m) else ""), word(measures.STATES[m["state"]]))
    late = sum(measures.overdue(m) for m, _ in found)
    r.summary = tr(f"{len(found)} Maßnahmen, davon {late} überfällig.", f"{len(found)} measures, {late} of them overdue.")
    return r


def flaws(g: Graph, q: Query) -> Result:
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    if only and only.kind != "package":
        return impact(g, q)
    ids = {s["id"] for s in systems}
    r = Result(tr("Sicherheitslücken", "Vulnerabilities") + about + (tr(", die bereits ausgenutzt werden", " that are already exploited") if q.stufe == "ausgenutzt" else f", {tr('Schwere', 'severity')} {word(vulns.SEVERITIES[q.stufe])}" if q.stufe in vulns.SEVERITIES else ""),
               [tr("Lücke", "Vulnerability"), tr("Schwere", "Severity"), tr("Wird ausgenutzt", "Exploited"), tr("Pakete", "Packages"), word("KI-Anwendungen"), tr("Behoben ab", "Fixed in")])
    affected = set()
    for f in g.vulns["findings"]:
        hits = [h for h in f["hits"] if ids & set(h["systems"]) and (not only or only.id == f"package:{h['kind']}/{h['name']}")]
        if not hits or (q.stufe == "ausgenutzt" and not f["exploited"]) or (q.stufe in vulns.SEVERITIES and f["severity"] != q.stufe):
            continue
        mine = list(dict.fromkeys(i for h in hits for i in h["systems"] if i in ids))
        affected |= set(mine)
        r.add("#pakete", f["id"], word(vulns.SEVERITIES[f["severity"]]), word("ja" if f["exploited"] else "nein"), ", ".join(dict.fromkeys(h["name"] for h in hits)), ", ".join(map(g.name, mine)),
              ", ".join(dict.fromkeys(h["fixed"] for h in hits if h["fixed"])) or tr("keine Behebung bekannt", "no fix known"))
    r.summary = tr(f"{len(r.rows)} Sicherheitslücken in {len(affected)} von {len(systems)} KI-Anwendungen.", f"{len(r.rows)} vulnerabilities in {len(affected)} of {len(systems)} AI applications.")
    if marked := sum(m["system_id"] in ids for m in g.vulns["cleared"]):
        r.notes.append(tr(f"Nicht mitgezählt sind {marked} Funde, die jemand als nicht betroffen gekennzeichnet hat.", f"Not counted are {marked} findings that someone has marked as not affected."))
    if not any(f["checked_at"] for f in catalogs.vulnerabilities()["feeds"]):
        r.notes.append(tr("Die Listen mit Sicherheitslücken sind noch nicht geladen, es zählen nur von Hand erfasste.", "The vulnerability lists have not been loaded yet, only manually entered ones count."))
    r.notes += [n for n in [g.without_sbom()] if n]
    if len(ids & g.vulns["unchecked"].keys()):
        r.notes.append(tr("Einzelne Pakete lassen sich nicht prüfen, die Gründe stehen unter „Pakete“.", "Some packages cannot be checked, the reasons are listed under “Packages”."))
    return r


def shared(g: Graph, q: Query) -> Result:
    """Gemeinsame Ursachen: Aus welchem Modell, Paket oder Datenbestand entstehen Risiken in mehreren Anwendungen, und wer nutzt es noch?"""
    systems, about, only, problem = g.within(q)
    if problem:
        return problem
    ids, r = {s["id"] for s in systems}, Result(tr("Ursachen von Risiken", "Sources of risks") + about, [tr("Ursache", "Source"), tr("KI-Anwendungen mit Risiko", "AI applications with a risk"), tr("Risiken", "Risks"), tr("Nutzen es auch, ohne Risiko mit dieser Ursache", "Also use it, without a risk from this source")])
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
        r.add(f"#{hit[0]}" if n == 1 else "", label, f"{n}: {', '.join(map(g.name, hit))}", ", ".join(risk_ids), ", ".join(map(g.name, others)) or tr("keine", "none"))
    r.summary = tr(f"{len(found)} eingetragene Ursachen, {sum(x[0] > 1 for x in found)} davon betreffen mehrere KI-Anwendungen.", f"{len(found)} sources entered, {sum(x[0] > 1 for x in found)} of them affect several AI applications.")
    without = sum(not c.get("causes") for s in systems for i in s["risks"]["applies"] for c in [s["risk_check"]["entries"][i]])
    if without:
        r.notes.append(tr(f"Bei {without} zutreffenden Risiken ist noch keine Ursache eingetragen.", f"For {without} applicable risks no source has been entered yet."))
    return r


def gaps(g: Graph, q: Query) -> Result:
    """Fehlende Angaben, zu einem Feld, einer Anwendung oder im Überblick"""
    wanted = q.thema.casefold()
    fld = next((f for f in g.fields if wanted and wanted in (f["key"], f["label"].casefold(), ENGLISH.get(f["label"], "").casefold())), None)
    if fld:
        systems, where = g.matching(q)
        missing = [s for s in systems if fld["key"] in s["open"] or schema.shown(fld, s["values"]) == "offen"]
        r = Result(tr(f"KI-Anwendungen ohne Angabe zu „{fld['label']}“{where}", f"AI applications without “{word(fld['label'])}”{where}"), [word("KI-Anwendung")],
                   summary=tr(f"Bei {len(missing)} von {len(systems)} KI-Anwendungen{where} fehlt „{fld['label']}“.", f"“{word(fld['label'])}” is missing for {len(missing)} of {len(systems)} AI applications{where}."))
        for s in missing:
            r.add(f"#{s['id']}", g.name(s["id"]))
        return r
    extra = next((e for e in EXTRA if e[0] in wanted and g.user.reads(e[2])), None)       # „SBOM“ und „Testdatensatz“ sind keine Felder, fehlen aber genauso
    if extra:
        return listing(g, Query(art="liste", filter=[*q.filter, Filter(feld=extra[0], wert="nein")]))
    systems, about, other, problem = g.within(q)
    if problem or other:
        return problem or impact(g, q)
    r = Result(tr("Fehlende Angaben", "Missing information") + about, [word("KI-Anwendung"), tr("Offene Felder", "Open fields"), *["SBOM"] * g.user.reads("area.sbom"), *[tr("Testdatensatz", "Test dataset")] * g.user.reads("dataset.dataset_name"), *[tr("Risiken geprüft", "Risks checked")] * g.user.reads("area.risks")])
    labels = {f["key"]: word(f["label"]) for f in g.fields}
    there = tr("vorhanden", "available")
    for s in sorted(systems, key=lambda s: -len(s["open"])):
        r.add(f"#{s['id']}", g.name(s["id"]), f"{len(s['open'])}: {', '.join(labels[k] for k in s['open'])}" if s["open"] else tr("keine", "none"), *([(there if s["packages"] else word(schema.missing(s["values"])))] if "packages" in s else []),
              *([there if s["test_datasets"] else word(schema.missing(s["values"]))] if g.user.reads("dataset.dataset_name") else []), *([f"{s['risks']['done']} {tr('von', 'of')} {s['risks']['total']}"] if "risks" in s else []))
    r.summary = tr(f"{sum(bool(s['open']) for s in systems)} von {len(systems)} KI-Anwendungen haben offene Felder, zusammen {sum(len(s['open']) for s in systems)}.",
                   f"{sum(bool(s['open']) for s in systems)} of {len(systems)} AI applications have open fields, {sum(len(s['open']) for s in systems)} in total.")
    return r


def nothing(_g: Graph, _q: Query) -> Result:
    return Result(tr("Keine Frage zum Inventar", "Not a question about the inventory"),
                  summary=tr("Dazu kann ich nichts sagen. Ich beantworte Fragen zu dem, was in KIMS steht: KI-Anwendungen, Risiken, Maßnahmen, Vorgaben, Daten, Pakete und Sicherheitslücken.",
                             "I cannot say anything about that. I answer questions about what is in KIMS: AI applications, risks, measures, requirements, data, packages and vulnerabilities."))


def passages(g: Graph) -> list[dict]:
    if g.texts is None:         # bleibt mit dem Graphen im Speicher, der Suchindex dazu in textsearch.py
        g.texts = _passages(g)
    return g.texts


def _passages(g: Graph) -> list[dict]:
    """Alle Texte, in denen die Textsuche nachsieht: Kapitel, lange Felder, Begründungen, Maßnahmen, Nachweise und Datenkatalog"""
    result, titles = [], {c["id"]: c["title"] for c in schema.CHAPTERS}

    def add(where: str, link: str, text: str, node: str = "") -> None:
        result.extend({"where": where, "link": link, "text": part, "node": node or f"system:{link[1:]}"} for part in textsearch.split(text))
    for s in g.systems:
        name, link = g.name(s["id"]), f"#{s['id']}"
        for f in g.fields:
            if f["long"]:
                add(f"{name}, {word(f['label'])}", link, s["values"][f["key"]])
        for f in schema.CRITERIA_FIELDS:
            if f["key"].endswith("_reason") and f["key"] in s["values"]:
                add(f"{name}, {word(f['label'])}", link, s["values"][f["key"]])
        for c, d in s["documentation"].items():
            add(f"{name}, {tr('Kapitel', 'chapter')} {c} {titles.get(c, '')}", link, d["text"])
        for i, check in s.get("risk_check", {}).get("entries", {}).items():
            add(f"{name}, {word('Risiko')} {i}", link, check["note"])
        for m in s.get("measures", []):
            add(f"{name}, {word('Maßnahme')} {m['number']}", link, "\n".join(filter(None, [m["title"], m["description"]])))
        for requirement, e in g.next(f"system:{s['id']}", "wird geprüft gegen"):
            add(f"{name}, {word('Vorgabe')} {g.nodes[requirement].label if requirement in g.nodes else requirement[12:]}", link, e["note"])
        for d in s.get("datasets", []):
            add(f"{name}, {word('Datensatz')} {d['number']}", link, "\n".join(v for k, v in d["values"].items() if v and k != "location"))
    for d in g.sources:
        add(f"{word('Datenkatalog')} {d['number']} {d['values']['name']}", "#daten", "\n".join(schema.shown(f, d["values"]) for f in sources.FIELDS if f["long"] and d["values"].get(f["key"])), f"source:{d['id']}")
    return result


# Abfrage: (Funktion, nötiges Recht, Bezeichnung für den Hinweis)
QUERIES = {"auswirkung": (impact, "", ""), "liste": (listing, "", ""), "steckbrief": (profile, "", ""), "risiken": (assessed, "area.risks", "Risiken"), "massnahmen": (tasks, "area.risks", "Maßnahmen"),
           "luecken": (flaws, "area.vulns", "Sicherheitslücken"), "ursachen": (shared, "area.risks", "Risiken und ihre Ursachen"), "fehlt": (gaps, "", ""), "unklar": (nothing, "", "")}


# Beschreibung der Abfragen für die Seite „Ontologie und Graph-RAG“: (Bezeichnung, was sie beantwortet, Weg durch den Graphen, Beispiel, Beispielabfrage)
ABOUT = {
    "auswirkung": ("Auswirkung", "Wer nutzt ein Modell, Paket oder Daten, und wen trifft eine Lücke?", "Sicherheitslücke, Paket, KI-Anwendung, Abteilung", "Welche Anwendungen nutzen gemma4?", {"thema": "gemma4"}),
    "liste": ("Zählen und filtern", "Wie viele Anwendungen haben einen bestimmten Wert, auch in eigenen Feldern?", "Felder der KI-Anwendung", "Wie viele Anwendungen gibt es je KI-Lebenszyklus?", {"gruppe": "lifecycle"}),
    "steckbrief": ("Steckbrief", "Was ist zu einer Anwendung bekannt?", "KI-Anwendung und alle direkten Nachbarn", "Was ist docsi?", {"thema": "docsi"}),
    "risiken": ("Risiken", "Welche Risiken treffen zu, wie hoch sind sie, und was ist unbehandelt?", "KI-Anwendung, Risiko, Maßnahme, Ursache", "Welche hohen Risiken haben noch keine Maßnahme?", {"unbehandelt": True}),
    "massnahmen": ("Maßnahmen", "Wer muss was bis wann tun, und was ist überfällig?", "Maßnahme, Risiko, KI-Anwendung, Vorgabe", "Welche Maßnahmen sind überfällig?", {"ueberfaellig": True}),
    "luecken": ("Sicherheitslücken", "Welche bekannten Lücken stecken in den Paketen?", "Sicherheitslücke, Paket, KI-Anwendung", "Welche Sicherheitslücken werden bereits ausgenutzt?", {"stufe": "ausgenutzt"}),
    "ursachen": ("Gemeinsame Ursachen", "Welches Modell oder welche Daten lösen in mehreren Anwendungen Risiken aus?", "Modell, Paket oder Daten, Risiko, KI-Anwendung", "Welche Ursachen haben mehrere Risiken gemeinsam?", {}),
    "fehlt": ("Fehlende Angaben", "Wo fehlen Felder, SBOM oder Testdaten?", "Leere Felder der KI-Anwendung", "Wo fehlen noch Angaben?", {}),
    "suche": ("Textsuche", "Was steht in Kapiteln, Begründungen und Notizen?", "Textabschnitt, KI-Anwendung, deren Nachbarn", "Was steht zu Löschfristen?", {"thema": "Löschfristen"})}

ABOUT_EN = {
    "auswirkung": ("Impact", "Who uses a model, a package or data, and who is hit by a vulnerability?", "Vulnerability, package, AI application, department", "Which applications use gemma4?"),
    "liste": ("Count and filter", "How many applications have a certain value, including your own fields?", "Fields of the AI application", "How many applications are there per AI life cycle phase?"),
    "steckbrief": ("Profile", "What is known about an application?", "AI application and all direct neighbours", "What is docsi?"),
    "risiken": ("Risks", "Which risks apply, how high are they, and what is unmitigated?", "AI application, risk, measure, source", "Which high risks have no measure yet?"),
    "massnahmen": ("Measures", "Who has to do what by when, and what is overdue?", "Measure, risk, AI application, requirement", "Which measures are overdue?"),
    "luecken": ("Vulnerabilities", "Which known vulnerabilities are in the packages?", "Vulnerability, package, AI application", "Which vulnerabilities are already exploited?"),
    "ursachen": ("Shared sources", "Which model or data causes risks in several applications?", "Model, package or data, risk, AI application", "Which sources do several risks share?"),
    "fehlt": ("Missing information", "Where are fields, SBOM or test data missing?", "Empty fields of the AI application", "Where is information still missing?"),
    "suche": ("Text search", "What do chapters, reasons and notes say?", "Passage, AI application, its neighbours", "What is written about retention periods?")}


def about(art: str) -> tuple[str, str, str, str, dict]:
    """Beschreibung einer Abfrage in der Sprache der Anfrage"""
    return ABOUT[art] if tr("de", "en") == "de" else (*ABOUT_EN[art], ABOUT[art][4])


# Zusätze, die nur manche Abfragen kennen, mit ihren Werten. Bezeichnungen gelten auch, Modelle schreiben oft „in Arbeit“ statt „arbeit“.
GRADES = {("risiken", "stufe"): dict(risks.LEVELS), ("luecken", "stufe"): {**vulns.SEVERITIES, "ausgenutzt": "ausgenutzt"}, ("massnahmen", "stand"): measures.STATES}


def _key(user: access.Access) -> tuple:
    """Wer dieselben Rechte an denselben Anwendungen hat, sieht denselben Graphen. Die Namen darin hängen von der Sprache ab."""
    return current(), user.role_id, user.role, json.dumps(user.rights, sort_keys=True), user.scope, user.own


_kept = store.Kept(Graph, most=2)


def of(user: access.Access) -> Graph:
    """Der Graph dieser Person. Bleibt im Speicher, bis jemand etwas speichert: nur lesen."""
    return _kept(_key(user), user)


def _tidy(q: Query) -> tuple[Query, list[str]]:
    """Zusätze an die richtige Stelle bringen und prüfen. Dazu die, mit denen diese Abfrage nichts anfangen kann: Die Antwort nennt sie."""
    change, ignored = {"filter": []}, []
    named = {q.thema.casefold(), " ".join(q.thema.casefold().split()[:-1])} - {""}
    for f in q.filter:
        if f.wert.strip().casefold() in named and not f.nicht:
            continue                         # Modelle nennen das Thema gern noch einmal als Filter, das würde „0 betroffen“ ergeben
        if (q.art, f.feld) in GRADES and not f.nicht:
            change[f.feld] = f.wert
        elif q.art == "risiken" and f.feld == "risk" and f.wert.casefold() in {x.casefold() for level in risks.LEVELS for x in (*level, ENGLISH[level[1]])}:
            change["stufe"] = f.wert         # „hohe Risiken“ meint die Stufe in der Risikomatrix, nicht „Hochrisiko“ nach KI-Verordnung
        elif f.wert.strip() or q.art == "liste" and not q.gruppe:        # leer heißt nur beim Filtern „offen“, sonst hat das Modell bloß das Feld genannt
            change["filter"].append(f)
    q = q.model_copy(update=change)
    for key in ("stufe", "stand"):
        if value := getattr(q, key).strip().casefold():
            known = GRADES.get((q.art, key))
            found = next((i for i, label in (known or {}).items() if value in (i.casefold(), label.casefold(), ENGLISH.get(label, "").casefold())), "")
            if known and not found:
                raise store.Invalid(tr(f"„{key}“ kennt den Wert „{value}“ nicht. Möglich: {', '.join(known)}.", f"“{key}” does not know the value “{value}”. Possible: {', '.join(known)}."))
            q = q.model_copy(update={key: found})
            ignored += [] if known else [value]
    if q.filter and q.art in ("steckbrief", "suche"):
        ignored += [f"{f.feld}: {f.wert}" for f in q.filter]
    ignored += [word for word, on, art in ((tr("unbehandelt", "unmitigated"), q.unbehandelt, "risiken"), (tr("überfällig", "overdue"), q.ueberfaellig, "massnahmen")) if on and q.art != art]
    return q, ignored


def may(user: access.Access, art: str) -> bool:
    _, right, _ = QUERIES.get(art, ("", "", ""))
    return (not right or user.reads(right)) and (art != "luecken" or user.reads("area.sbom"))


async def run(user: access.Access, q: Query) -> Result:
    q, ignored = _tidy(q)
    g = await asyncio.to_thread(of, user)
    if q.art == "suche" and len(named := g.find(q.thema, ("system",))) == 1:           # „Was ist docsi?“ meint die Anwendung, keine Textstelle
        q = q.model_copy(update={"art": "steckbrief", "thema": named[0].id})
    if q.art == "suche":
        near = settings.get("graph_depth") > 0 and settings.get("graph_context") > 0
        r = Result(tr(f"Textsuche nach „{q.thema}“", f"Text search for “{q.thema}”"), [tr("Fundstelle", "Place"), tr("Auszug", "Excerpt"), *[tr("Zusammenhang im Graphen", "Context in the graph")] * near])
        found = await textsearch.search(q.thema, passages(g), r.steps)
        for p in found:
            r.add(p["link"], p["where"], p["text"], *["; ".join(g.around(p["node"])) or tr("keiner", "none")] * near)
        if near and found:
            r.steps.append(tr(f"Je Treffer bis zu {settings.get('graph_context')} Nachbarn aus dem Graphen, Suchtiefe {settings.get('graph_depth')}", f"Up to {settings.get('graph_context')} neighbours from the graph per match, search depth {settings.get('graph_depth')}"))
        r.summary = tr(f"{len(found)} passende Textstellen.", f"{len(found)} matching passages.") if found else tr("Keine passende Textstelle.", "No matching passage.")
    else:
        action, _, label = QUERIES[q.art]
        if not may(user, q.art):
            return Result(tr("Kein Zugriff", "No access"), summary=tr(f"{label} darf die Rolle „{user.role}“ nicht sehen.", f"The role “{user.role}” may not see this ({ABOUT_EN[q.art][0].lower()})."))
        r = await asyncio.to_thread(action, g, q)
        if q.filter and q.art in ("risiken", "massnahmen", "luecken", "ursachen"):       # sonst sieht „0 Risiken“ aus wie „es gibt keine“
            systems, where = g.matching(q)
            r.notes.insert(0, tr(f"Berücksichtigt sind nur KI-Anwendungen{where}, das sind {len(systems)} von {len(g.systems)}.", f"Only AI applications{where} are considered, that is {len(systems)} of {len(g.systems)}."))
    if ignored and q.art != "unklar":
        r.notes.insert(0, f"{tr('In dieser Antwort nicht berücksichtigt', 'Not considered in this answer')}: {', '.join(ignored)}.")
    if user.scope == "own" and q.art != "unklar":
        r.notes.append(tr("Bezogen auf die KI-Anwendungen, denen du zugeordnet bist.", "Refers to the AI applications you are assigned to."))
    return r


# ---------- Bild des Graphen ----------
def overview(user: access.Access) -> dict:
    """Wie viele Knoten und Beziehungen der Graph für diese Person hat"""
    g = of(user)
    kinds, links = Counter(n.kind for n in g.nodes.values()), Counter()
    for (a, relation), found in g.edges.items():
        if not relation.startswith("^"):
            for b, _ in found:
                links[a.partition(":")[0], relation, b.partition(":")[0]] += 1
    first = next((f"system:{s['id']}" for s in g.systems), "")
    return {"kinds": [{"id": k, "label": word(label), "count": kinds[k]} for k, label in KINDS.items() if kinds[k]], "start": first,
            "relations": [{"from": word(KINDS[a]), "label": word(r), "to": word(KINDS[b]), "count": n} for (a, r, b), n in sorted(links.items(), key=lambda x: -x[1])]}


def search_nodes(user: access.Access, text: str) -> list[dict]:
    g = of(user)
    wanted = " ".join(text.casefold().split())
    hits = [n for n in g.nodes.values() if wanted and any(wanted in name for name in n.names)]
    order = list(KINDS)
    hits.sort(key=lambda n: (wanted not in n.names, order.index(n.kind), len(n.label)))
    return [{"id": n.id, "label": n.label, "kind": word(KINDS[n.kind])} for n in hits[:20]]


def neighbours(user: access.Access, node_id: str) -> dict:
    """Ein Knoten mit seinen Nachbarn, nach Beziehung gruppiert. out: Die Beziehung geht vom Knoten aus."""
    g = of(user)
    node = g.nodes.get(node_id)
    if not node:
        raise store.NotFound(tr("Diesen Eintrag gibt es im Graphen nicht, oder du darfst ihn nicht sehen.", "This entry is not in the graph, or you may not see it."))
    groups = []
    for (at, relation), found in g.edges.items():
        if at != node_id:
            continue
        others: dict[str, list[str]] = {}
        for other, data in found:
            if other in g.nodes:
                others.setdefault(other, []).append(data.get("version", ""))
        nodes = sorted(({"id": i, "label": " ".join([g.nodes[i].label, *sorted({v for v in versions if v})]), "kind": word(KINDS[g.nodes[i].kind])} for i, versions in others.items()),
                       key=lambda n: (not n["id"].startswith("package:model/"), n["label"]))
        if nodes:
            groups.append({"relation": word(relation.lstrip("^")), "out": not relation.startswith("^"), "total": len(nodes), "nodes": nodes[:200]})
    return {"id": node.id, "label": node.label, "kind": word(KINDS[node.kind]), "link": f"#{node.id[7:]}" if node.kind == "system" else "", "groups": groups, "shown": settings.get("graph_neighbours")}
