"""Fragen ohne Sprachmodell verstehen: feste Regeln nach Namen, Feldwerten und Schlüsselwörtern.

Damit antwortet der Chat auch, wenn kein Sprachmodell eingerichtet oder erreichbar ist. Was keine Regel erkennt, geht in die Textsuche.
"""
import re

import graph
import measures
import risks
import settings
import vulns
from lang import ENGLISH
from models import Filter, Query

_FLAW = re.compile(r"\b(cve-\d{4}-\d+|ghsa(?:-[a-z0-9]{4}){3})\b", re.I)
_GAP = r"\bfehl|nicht (?:eingetragen|ausgefüllt)|not (?:entered|filled)|\boffen|unvollständig|\bmissing\b|\bopen\b|incomplete"
_KINDS = ("system", "department", "source", "dataset", "measure", "requirement", "risk", "package")


def _named(g: graph.Graph, text: str, question: str) -> graph.Node | None:
    """Längster Name aus dem Graphen, der als ganzes Wort in der Frage steht. Bibliotheken heißen oft wie gewöhnliche Wörter, sie zählen nur, wenn nach Nutzung oder Paketen gefragt ist."""
    packages = re.search(r"nutz|verwend|paket|bibliothek|betroffen|enth[aä]lt|steck|version|einsetz|eingesetzt|setzen|trifft|lücke|vulnerab|\bhit\b|\buse|using|package|librar|affected|contain|impact", text)
    best, length = None, 2
    for n in sorted(g.nodes.values(), key=lambda n: _KINDS.index(n.kind) if n.kind in _KINDS else 99):
        if n.kind == "package" and n.data["kind"] != "model" and not packages:
            continue
        first = re.split(r"[\s-]", n.names[1])[0] if n.kind == "system" and len(n.names) > 1 else ""        # „docsi“ meint docsi-F14
        for name in [*n.names, *[first] * (len(first) > 3 and len(g.find(first, ("system",))) == 1)]:
            if len(name) > length and name in text and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text):
                best, length = n, len(name)
    if not best:                 # Kürzel wie HR nur in Großbuchstaben, sonst passt zu viel
        best = next((n for n in g.nodes.values() if n.kind == "department" and re.search(rf"(?<![\w-]){re.escape(n.label)}(?![\w-])", question)), None)
    return best


def _word(label: str) -> str:
    return re.sub(r"\s*\(.*", "", label).casefold()


def _filters(g: graph.Graph, text: str) -> list[Filter]:
    """Auswahlwerte, die wörtlich in der Frage stehen, zum Beispiel „eingekauft“. Je Feld nur der längste."""
    result = []
    for f in g.fields:
        if f["options"] and f["type"] in ("choice", "multi") and f["key"] != "department":
            words = [_word(x) for o in f["options"] for x in {o["label"], ENGLISH.get(o["label"], "")}]
            hits = [w for w in words if len(w) > 3 and re.search(rf"(?<!\w){re.escape(w)}(?:e|en|er|es)?(?!\w)", text)]
            if hits:
                result.append(Filter(feld=f["key"], wert=max(hits, key=len)))
    return result[:8]


def _level(text: str, known: dict[str, str]) -> str:
    """Stufe aus der Frage, auch gebeugt („hohe Risiken“). Die längste passt, damit „sehr hoch“ nicht als „hoch“ gilt."""
    hits = [(len(label), i) for i, german in known.items() for label in {german, ENGLISH.get(german, german)} if re.search(rf"(?<!\w){re.escape(label.casefold())[:-1]}\w{{0,4}}(?!\w)", text.replace("hohe", "hoche"))]
    return max(hits)[1] if hits else ""


def understand(g: graph.Graph, question: str) -> Query:
    text = " ".join(question.casefold().split())
    if flaw := _FLAW.search(text):
        return Query(art="auswirkung", thema=flaw[0].upper() if flaw[0].startswith("cve") else flaw[0])
    if re.match(r"(?:bitte )?(?:lösch|änder|ignorier|trag|setz|delete|remove|change|ignore|set )", text):         # der Chat ändert nichts
        return Query(art="unklar")
    node = _named(g, text, question)
    thema = "" if not node else node.label if len(g.find(node.label)) == 1 else node.id
    if hit := re.search(r"betroffen|trifft|ausfällt|affected|\bhit\b", text):
        version = re.search(r"\bv?(\d+(?:\.\d+)+)\b", text)
        if node and node.kind in ("package", "source", "dataset"):
            return Query(art="auswirkung", thema=f"{node.data['name']} {version[1]}" if version and node.kind == "package" else thema)
        unknown = re.search(r"(?:von|by) ([\w.@/-]{3,})", text)
        if hit and not node and unknown:
            return Query(art="auswirkung", thema=unknown[1])
    names = {f["key"]: [x.casefold() for x in {f["label"], ENGLISH.get(f["label"], f["label"])}] for f in g.fields}
    field = next((f for f in sorted(g.fields, key=lambda f: -len(f["label"])) if any(n in text for n in names[f["key"]])), None)
    counted = re.search(r"\b(?:je|pro|nach|jede[rsn]?|per|by|each|every)\s+(.+)", text)
    if counted and (group := next((f for f in g.fields if any(n in counted[1] for n in names[f["key"]])), None)):
        return Query(art="liste", gruppe=group["key"], thema=thema)
    if re.search(r"maßnahme|massnahme|überfällig|ueberfaellig|measure|overdue", text) and not re.search(r"risik|risk", text):
        return Query(art="massnahmen", thema=thema, ueberfaellig=bool(re.search(r"überfällig|ueberfaellig|verpasst|overdue|missed", text)), stand=_level(text, measures.STATES))
    person = next((m["responsible"] for s in g.systems for m in s.get("measures", []) if len(m["responsible"]) > 3 and m["responsible"].casefold() in text), "")
    if person or re.search(r"\bumgesetzt\b|\bin arbeit\b", text) and "risik" not in text:
        return Query(art="massnahmen", thema=person or thema, stand="" if person else _level(text, measures.STATES))
    if re.search(r"ursache|verursach|\bsources?\b|root cause", text):
        return Query(art="ursachen", thema=thema)
    if re.search(r"\brisik(?:o|en)\b|\brisks?\b(?! level)", text):
        free = bool(re.search(r"unbehandelt|(?:ohne|keine) ma(?:ß|ss)nahme|unmitigated|(?:without|no|without a) measure", text))
        return Query(art="risiken", thema=thema, unbehandelt=free, stufe="" if free else _level(text, dict(risks.LEVELS)))
    if re.search(r"lücke|luecke|schwachstelle|\bcve|vulnerabilit", text):
        return Query(art="luecken", thema=thema, stufe="ausgenutzt" if re.search(r"ausgenutzt|exploited", text) else _level(text, vulns.SEVERITIES))
    if re.search(_GAP + r"|\bohne\b|\bkeine?n?\b|\bwithout\b", text):
        extra = next((e[1] for e in graph.EXTRA if e[0] in text), "")
        if field or extra or re.search(_GAP, text):
            return Query(art="fehlt", thema=thema or (extra.split()[0].casefold() if extra else field["label"] if field else ""))
    if node and node.kind != "department":
        return Query(art="steckbrief" if node.kind == "system" else "auswirkung", thema=thema)
    filters = _filters(g, text)
    if filters or node or re.search(r"wie ?viele|anzahl|welche (?:ki-)?(?:anwendungen|systeme)|alle (?:ki-)?(?:anwendungen|systeme)|how many|(?:which|all) (?:ai )?(?:applications|systems)", text) and not re.search(r"nutz|verwend|steht|\buse|using|written", text):
        return Query(art="liste", filter=filters, thema=thema)
    stop = {*settings.get("search_stop").casefold().split(), "steht", "gibt", "welche", "what", "which", "is", "are", "about", "written", "does", "say", "to", "in", "of"}
    return Query(art="suche", thema=" ".join(w for w in re.findall(r"[\w-]+", question) if len(w) > 2 and w.casefold() not in stop)[:500] or question[:500])
