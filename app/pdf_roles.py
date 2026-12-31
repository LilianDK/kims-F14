"""Rollen und Rechte als PDF, immer aus dem aktuellen Stand. Die Matrix steht im Querformat, die Kopfzeile wiederholt sich auf jeder Seite."""
from collections import Counter
from datetime import datetime
from itertools import groupby

from fpdf.fonts import FontFace

import access
import schema
from lang import word
from package import VERSION
from pdf import GREY, NAVY, SOFT, Sheet

SHORT = {"": "–", "read": "L", "edit": "B", "yes": "ja"}
MARK = {"edit": FontFace(emphasis="BOLD", fill_color=(185, 208, 238)), "yes": FontFace(emphasis="BOLD", fill_color=(185, 208, 238)), "read": FontFace(fill_color=(232, 239, 249)), "": FontFace(color=GREY)}
PER_PAGE = 9        # so viele Rollen passen lesbar nebeneinander


def _level(role: dict, right: dict) -> str:
    if role["id"] == access.ADMIN and right["id"] != access.EXPORT:
        return right["levels"][-1]
    return role["rights"].get(right["id"], "")


def _about(role: dict, resources: list[dict], people: int) -> list[str]:
    """Beschreibung aus den Rechten, nicht von Hand, damit sie nie veraltet"""
    levels = [(r, _level(role, r)) for r in resources]
    actions = [r["label"] for r, level in levels if level == "yes"]
    editable = [(group, sum(1 for _ in rows)) for group, rows in groupby((r["group"] for r, level in levels if level == "edit"))]
    count = Counter(level for _, level in levels)
    return [role["name"], access.SCOPES[role["scope"]], f"{count['read'] + count['edit']} von {sum('read' in r['levels'] for r in resources)}", "\n".join(f"{word(g)}: {n}" for g, n in editable) or "nichts", "\n".join(actions) or "keine", str(people)]


def document(data: dict, people: bool, changes: bool) -> bytes:
    now, roles, resources = datetime.now(), data["roles"], data["resources"]
    names = {r["id"]: r["name"] for r in roles}
    pdf = Sheet("Rollen und Rechte in KIMS-F14", f"KIMS-F14 {VERSION}, Stand {now:%d.%m.%Y %H:%M}")
    pdf.text_("Rollen und Rechte", 20, True, NAVY, 1)
    pdf.text_(f"KIMS-F14 Version {VERSION}, Stand {now:%d.%m.%Y %H:%M}. Entstanden aus den geltenden Einstellungen.", color=GREY, after=3)
    pdf.head("So funktionieren die Rechte")
    for text in ("Jede Person hat genau eine Rolle. Ohne Eintrag in der Matrix besteht kein Zugriff, das gilt auch für neue Felder und Ansichten.",
                 f"Admin wird man nur im Portal. Alle anderen Rollen ordnet ein Admin in der Verwaltung zu. Wer neu dazukommt, hat die Rolle „{names.get(data['default_role'], data['default_role'])}“.",
                 "Der Server prüft jede Anfrage gegen diese Rechte. Die Oberfläche blendet nur zusätzlich aus. Jede Änderung an Rollen und Rechten steht im Änderungsprotokoll."):
        pdf.text_(text)
    pdf.head("Rollen im Überblick")
    count = Counter(p["role_id"] for p in data["people"])
    pdf.grid([["Rolle", "Gilt für", "Lesbar", "Darf bearbeiten", "Darf außerdem", "Personen"], *[[*_about(r, resources, count[r["id"]])[:5], "aus dem Portal" if r["id"] == access.ADMIN else str(count[r["id"]])] for r in roles]], (17, 14, 11, 23, 25, 10), first_bold=True)
    pdf.text_("„Darf bearbeiten“ nennt je Gruppe die Zahl der Felder und Ansichten. Einzeln stehen sie in der Matrix.", 8, color=GREY)
    for start in range(0, len(roles), PER_PAGE):
        shown = roles[start:start + PER_PAGE]
        pdf.add_page(orientation="L")
        pdf.head("Matrix" + (f", Rollen {start + 1} bis {start + len(shown)}" if len(roles) > PER_PAGE else ""))
        pdf.text_("L: lesen, B: lesen und bearbeiten, ja: erlaubt, –: kein Zugriff", 8, color=GREY)
        rows = [["Recht", *[r["name"] for r in shown]]]
        for group, rights in groupby(resources, key=lambda r: r["group"]):
            title = FontFace(emphasis="BOLD", color=NAVY, fill_color=SOFT)
            rows.append([(group, title), *[(" ", title)] * len(shown)])
            rows += [[r["label"], *[(SHORT[level], MARK[level]) for level in (_level(role, r) for role in shown)]] for r in rights]
        pdf.grid(rows, (30, *[70 / len(shown)] * len(shown)))
    notes = [[r["label"], r["hint"]] for r in resources if r["hint"]]
    pdf.add_page(orientation="P")
    if notes:
        pdf.head("Hinweise zu einzelnen Rechten")
        pdf.grid([["Recht", "Hinweis"], *notes], (30, 70), first_bold=True)
    if people:
        pdf.head("Personen und ihre Rolle")
        pdf.text_("Enthält Namen. Bitte nur an Berechtigte weitergeben.", 8, color=GREY)
        if data["people"]:
            pdf.grid([["Person", "Rolle", "Zugeordnete Anwendungen"], *[[p["name"], names.get(p["role_id"], p["role_id"]), str(len(p["systems"])) if p["systems"] else "keine"] for p in data["people"]]], (40, 35, 25), first_bold=True)
        else:
            pdf.text_("Noch niemand eingetragen. Admins stehen im Portal.")
    if changes:
        pdf.head("Letzte Änderungen")
        # Einträge zu Personen nennen Namen
        log = [e for e in data["log"] if people or e["detail"].startswith(("Rolle ", "Neue"))][:30]
        if log:
            pdf.grid([["Am", *(["Von"] if people else []), "Änderung"], *[[f"{schema.german(e['at'][:10])} {e['at'][11:16]} UTC", *([e["user"]] if people else []), e["detail"]] for e in log]], (18, 17, 65) if people else (18, 82))
        else:
            pdf.text_("Seit dem Anlegen hat niemand etwas geändert.")
    return bytes(pdf.output())
