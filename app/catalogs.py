"""Speichern der Kataloge, die für alle KI-Anwendungen gelten: Prompt, Daten, Vorgaben, Sicherheitslücken und Risiken"""
import json
import uuid

import datasets
import inventory
import lineage
import prompts
import risks
import sources
import standards
import store
import vulns

STANDARDS_SAVED = "Vorgaben geändert"
CLEARED, REOPENED = "Lücke als nicht betroffen gekennzeichnet", "Kennzeichnung „nicht betroffen“ zurückgenommen"
MAX_REASON = 2000


# ---------- Prompt ----------
def prompt_view() -> dict:
    with store.reading() as db:
        return prompts.view(db)


def save_prompt(key: str, version: int, text: str, user: str) -> dict:
    with store.writing() as db:
        if key not in prompts.DEFAULTS:
            raise store.NotFound("Diesen Prompt gibt es nicht.")
        if prompts.current(db, key)["version"] != version:
            raise store.Conflict("Jemand hat den Prompt inzwischen geändert. Bitte die Seite neu laden.")
        with store.checked():
            prompts.save(db, key, version + 1, text, user, store.now())
        return prompts.view(db)


# ---------- Datenkatalog ----------
def attribute_kinds() -> dict[str, str]:
    with store.reading() as db:
        return lineage.chosen(db)


def save_attribute_kind(attribute_id: str, kind: str, user: str) -> None:
    with store.writing() as db:
        if kind:
            db.execute("INSERT OR REPLACE INTO attribute_kinds VALUES (?, ?, ?, ?)", (attribute_id, kind, user, store.now()))
        else:
            db.execute("DELETE FROM attribute_kinds WHERE id = ?", (attribute_id,))


def all_datasets() -> dict[str, list[dict]]:
    """Datensätze je Anwendung, in der Reihenfolge der Anwendungen"""
    with store.reading() as db:
        found = datasets.by_system(db)
        return {r["id"]: found[r["id"]] for r in db.execute("SELECT id FROM systems ORDER BY number") if r["id"] in found}


def all_sources() -> list[dict]:
    with store.reading() as db:
        return sources.all_sources(db)


def _source(db, source_id: str, revision: int | None = None) -> dict:
    found = next((s for s in sources.all_sources(db) if s["id"] == source_id), None)
    if not found:
        raise store.NotFound("Diesen Eintrag im Datenkatalog gibt es nicht.")
    if revision is not None and found["revision"] != revision:
        raise store.Conflict("Jemand hat diesen Eintrag inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save_source(source_id: str, revision: int, sent: dict, systems: list[str] | None, user: str) -> str:
    """Eintrag anlegen (ohne Kennung) oder ändern. Nicht mitgeschickte Felder bleiben, systems = None lässt die Zuordnung, wie sie ist."""
    with store.writing() as db:
        names = {r["id"]: json.loads(r["data"])["name"] for r in db.execute("SELECT id, data FROM systems")}
        if set(systems or []) - names.keys():
            raise store.NotFound("Diese KI-Anwendung gibt es nicht.")
        known = _source(db, source_id, revision) if source_id else None
        before = json.loads(db.execute("SELECT data FROM sources WHERE id = ?", (source_id,)).fetchone()["data"]) if known else {}
        with store.checked():
            values = sources.clean({**before, **sent}, before)
        if not known:
            source_id = sources.insert(db, values, user, store.now())
            sources.link(db, source_id, systems or [])
            sources.log(db, source_id, user, store.now(), "Angelegt")
            return source_id
        changed = [f["label"] for f in sources.FIELDS if before.get(f["key"], "") != values[f["key"]]]
        linked = systems is not None and set(systems) != set(known["systems"])
        if changed or linked:
            db.execute("UPDATE sources SET data = ?, revision = revision + 1, user = ?, at = ? WHERE id = ?", (json.dumps(values, ensure_ascii=False), user, store.now(), source_id))
        if changed:
            sources.log(db, source_id, user, store.now(), "Geändert", ", ".join(changed))
        if linked:
            sources.link(db, source_id, systems)
            sources.log(db, source_id, user, store.now(), "Zuordnung zu KI-Anwendungen geändert")
        return source_id


def delete_source(source_id: str, user: str) -> None:
    with store.writing() as db:
        known = _source(db, source_id)
        db.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        sources.log(db, source_id, user, store.now(), "Gelöscht", f"{known['number']} {known['values']['name']}")


# ---------- Vorgaben ----------
def standards_view() -> dict:
    with store.reading() as db:
        return {"requirements": standards.requirements(db), "checks": standards.checks(db), "feed": standards.feed(db)}


def guidance(requirement_id: str) -> str:
    with store.reading() as db:
        row = db.execute("SELECT guidance FROM requirements WHERE id = ?", (requirement_id,)).fetchone()
    if not row:
        raise store.NotFound("Diese Vorgabe gibt es nicht.")
    return row["guidance"]


def save_checks(system_id: str, items: list[dict], user: str) -> dict[str, dict]:
    """Stand mehrerer Vorgaben für eine Anwendung oder die Organisation (standards.ORG). Alles oder nichts."""
    with store.writing() as db:
        if system_id != standards.ORG:
            inventory.find(db, system_id)
        known, before, changed = {r["id"]: r["label"] for r in standards.requirements(db)}, standards.checks(db).get(system_id, {}), []
        for item in items:
            i = item["id"]
            if i not in known:
                raise store.NotFound("Diese Vorgabe gibt es nicht.")
            old = before.get(i, {"revision": 0, "state": "", "note": ""})
            if old["revision"] != item["revision"]:
                raise store.Conflict(f"Jemand hat {known[i]} inzwischen geändert. Bitte die Seite neu laden.")
            try:
                state, note = standards.clean(item)
            except ValueError as exc:
                raise store.Invalid(f"{known[i]}: {exc}") from None
            if (state, note) != (old["state"], old["note"]):
                db.execute("INSERT OR REPLACE INTO requirement_checks VALUES (?, ?, ?, ?, ?, ?, ?)", (system_id, i, old["revision"] + 1, state, note, user, store.now()))
                changed.append(f"{known[i]} {standards.STATES.get(state, standards.OPEN)}")
        if changed and system_id != standards.ORG:
            store.log(db, system_id, user, STANDARDS_SAVED, ", ".join(changed[:20]) + (f" und {len(changed) - 20} weitere" if len(changed) > 20 else ""))
        return {i["id"]: c for c_all in [standards.checks(db).get(system_id, {})] for i in items if (c := c_all.get(i["id"]))}


# ---------- Sicherheitslücken ----------
def vulnerabilities() -> dict:
    with store.reading() as db:
        needed, known = vulns.wanted(db), vulns.feeds(db)
        feeds = [{"id": f, "label": label, **{k: known.get(f, {}).get(k, "") for k in ("data_at", "checked_at", "error")}} for f, label in vulns.LABELS.items() if f in needed]
        return {"result": {**vulns.split(vulns.result(db), vulns.cleared(db)), "notices": vulns.notices(db)}, "feeds": feeds, "manual": [dict(r) for r in db.execute("SELECT * FROM vuln_manual ORDER BY at DESC")]}


def add_vulnerability(entry: dict, user: str) -> None:
    with store.writing() as db:
        with store.checked():
            vulns.add_manual(db, uuid.uuid4().hex, entry, user, store.now())
        store.log_catalog(db, user, f"Lücke {entry['cve']} von Hand erfasst: {entry['name']}")


def delete_vulnerability(entry_id: str, user: str) -> None:
    with store.writing() as db:
        row = db.execute("SELECT cve, name FROM vuln_manual WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            raise store.NotFound("Diesen Eintrag gibt es nicht.")
        db.execute("DELETE FROM vuln_manual WHERE id = ?", (entry_id,))
        store.log_catalog(db, user, f"Lücke {row['cve']} entfernt: {row['name']}")


def clear_findings(vuln: str, hits: list[dict], reason: str, user: str) -> None:
    """Funde einer Lücke als „nicht betroffen“ kennzeichnen, je Paketversion und Anwendung. Alles oder nichts."""
    reason = reason.strip()
    if not reason or len(reason) > MAX_REASON:
        raise store.Invalid(f"Bitte eine Begründung mit höchstens {MAX_REASON} Zeichen eintragen.")
    if not hits:
        raise store.Invalid("Bitte mindestens einen Fund auswählen.")
    with store.writing() as db:
        found = vulns.split(vulns.result(db), vulns.cleared(db))["findings"]
        open_ = {(h["kind"], h["name"], h["version"], i) for f in found if f["id"] == vuln for h in f["hits"] for i in h["systems"]}
        for kind, name, version, system_id in dict.fromkeys((h["kind"], h["name"], h["version"], h["system"]) for h in hits):
            if (kind, name, version, system_id) not in open_:
                raise store.Conflict("Diesen Fund gibt es nicht mehr oder er ist schon gekennzeichnet. Bitte die Seite neu laden.")
            db.execute("INSERT INTO vuln_cleared VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (uuid.uuid4().hex, system_id, vuln, kind, name, version, reason, user, store.now()))
            store.log(db, system_id, user, CLEARED, f"{vuln}, {name} {version}: {reason}")


def cleared_system(mark_id: str) -> str:
    """Anwendung, zu der eine Kennzeichnung gehört"""
    with store.reading() as db:
        row = db.execute("SELECT system_id FROM vuln_cleared WHERE id = ?", (mark_id,)).fetchone()
    if not row:
        raise store.NotFound("Diese Kennzeichnung gibt es nicht.")
    return row["system_id"]


def reopen_finding(mark_id: str, user: str) -> None:
    with store.writing() as db:
        row = db.execute("DELETE FROM vuln_cleared WHERE id = ? RETURNING *", (mark_id,)).fetchone()
        if not row:
            raise store.NotFound("Diese Kennzeichnung gibt es nicht.")
        store.log(db, row["system_id"], user, REOPENED, f"{row['vuln']}, {row['name']} {row['version']}")


# ---------- Risikokatalog ----------
def risk_setup() -> dict:
    """Katalog und Schwellen der Risikomatrix"""
    with store.reading() as db:
        return {"catalog": risks.catalog(db), "starts": risks.starts(db)}


def _additional(db, risk_id: str, revision: int | None = None) -> dict:
    found = next((r for r in risks.additional(db) if r["id"] == risk_id), None)
    if not found:
        raise store.NotFound("Dieses Risiko gibt es nicht oder es lässt sich nicht ändern.")
    if revision is not None and found["revision"] != revision:
        raise store.Conflict("Jemand hat dieses Risiko inzwischen geändert. Bitte die Seite neu laden.")
    return found


def save_risk(risk_id: str, revision: int, values: dict, retired: bool, user: str) -> None:
    """Additional Risk anlegen (ohne Kennung) oder ändern"""
    with store.checked():
        values = risks.clean_risk(values)
    with store.writing() as db:
        row = tuple(values[k] for k in risks.TEXTS)
        if not risk_id:
            number = db.execute("INSERT INTO additional_risks (revision, title, category, text, source, retired) VALUES (1, ?, ?, ?, ?, 0)", row).lastrowid
            store.log_catalog(db, user, f"AR-{number:02d} „{values['title']}“ angelegt")
            return
        before = _additional(db, risk_id, revision)
        changes = [label for k, (label, _) in risks.TEXTS.items() if before[k] != values[k]]
        if before["retired"] != retired:
            changes.append("stillgelegt" if retired else "wieder aktiv")
        if changes:
            db.execute("UPDATE additional_risks SET title = ?, category = ?, text = ?, source = ?, retired = ?, revision = revision + 1 WHERE number = ?",
                       (*row, retired, risks.number(risk_id)))
            store.log_catalog(db, user, f"{risk_id} „{before['title']}“ geändert: {', '.join(changes)}")


def delete_risk(risk_id: str, user: str) -> None:
    with store.writing() as db:
        before = _additional(db, risk_id)
        if any(risk_id in checks for checks in inventory.entries(db, "risk_checks").values()):
            raise store.Conflict("Das Risiko ist bei KI-Anwendungen eingetragen. Bitte stilllegen statt löschen.")
        if db.execute("SELECT 1 FROM measures, json_each(measures.data, '$.risks') WHERE json_each.value = ?", (risk_id,)).fetchone():
            raise store.Conflict("Zu diesem Risiko gibt es Maßnahmen. Bitte stilllegen statt löschen.")
        db.execute("DELETE FROM additional_risks WHERE number = ?", (risks.number(risk_id),))
        store.log_catalog(db, user, f"{risk_id} „{before['title']}“ gelöscht")


def save_risk_levels(revision: int, starts: list[int], user: str) -> None:
    with store.checked():
        starts = risks.clean_starts(starts)
    with store.writing() as db:
        before = risks.starts(db)
        if before["revision"] != revision:
            raise store.Conflict("Jemand hat die Schwellen inzwischen geändert. Bitte die Seite neu laden.")
        if before["from"] != starts:
            db.execute("INSERT OR REPLACE INTO risk_levels VALUES (1, ?, ?)", (revision + 1, json.dumps(starts)))
            store.log_catalog(db, user, f"Schwellen der Risikomatrix: {before['from']} zu {starts}")
