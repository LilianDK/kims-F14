"""Schwachstellenlisten herunterladen: OSV.dev, NVD, CISA KEV und CERT-Bund, einmal am Tag.

Geladen werden immer ganze Listen oder alles, was sich seit dem letzten Mal geändert hat. Welche Pakete die App kennt, erfährt niemand:
Gefiltert wird erst hier. Nach außen sichtbar ist nur, welche Listen gebraucht werden, zum Beispiel die für Python.
Die Quellen: https://google.github.io/osv.dev/data, https://nvd.nist.gov/vuln/data-feeds, https://www.cisa.gov/known-exploited-vulnerabilities-catalog,
https://wid.cert-bund.de (CSAF 2.0)
"""
import codecs
import csv
import json
import logging
import tempfile
import textwrap
import threading
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import httpx

import config
import inventory
import vulns

log = logging.getLogger("uvicorn.error")
EVERY, RETRY, FULL_EVERY = timedelta(hours=24), timedelta(hours=2), timedelta(days=30)
CERT_BACK = timedelta(days=365)  # so weit reichen die Hinweise von CERT-Bund beim ersten Laden zurück
MAX_SINGLE = 3000               # so viele geänderte Einträge werden einzeln geladen, sonst die ganze Liste
MAX_BYTES = 4 * 1024 ** 3
FIRST_YEAR = 2002
state = {"running": False, "step": ""}
_start, _wake, _stop = threading.Lock(), threading.Event(), threading.Event()


class _Stopped(Exception):
    pass


def _client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(60, connect=20), follow_redirects=True, headers={"User-Agent": "KIMS"})


def _get(client, url: str) -> bytes:
    if _stop.is_set():
        raise _Stopped
    r = client.get(url)
    r.raise_for_status()
    return r.content


def _stream(client, url: str, target) -> None:
    size = 0
    with client.stream("GET", url) as r:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            size += len(chunk)
            if _stop.is_set():
                raise _Stopped
            if size > MAX_BYTES:
                raise ValueError("Die Liste ist unerwartet groß.")
            target.write(chunk)


def _short(text: str) -> str:
    return textwrap.shorten(text, 300, placeholder=" …")


# ---------- OSV ----------
def _osv_rows(d: dict, want: set[tuple[str, str]]) -> list[tuple]:
    """Ein Eintrag von OSV auf das Nötige gekürzt, je betroffenem Paket eine Zeile"""
    if d.get("withdrawn"):
        return []
    score, severity = None, "unknown"
    for s in d.get("severity") or []:
        if s.get("type") == "CVSS_V3":
            score = vulns.cvss3(s["score"])
            severity = vulns.level(score) if score is not None else severity
        elif s.get("type") == "Ubuntu" and severity == "unknown":
            severity = vulns.WORDS.get(s["score"].lower(), severity)
    word = (d.get("database_specific") or {}).get("severity")
    if isinstance(word, str) and score is None:
        severity = vulns.WORDS.get(word.lower(), severity)
    if d["id"].startswith("MAL-"):
        severity = "critical"       # Schadcode im Paket selbst
    rows: dict[tuple, dict] = {}
    for a in d.get("affected") or []:
        package = a.get("package") or {}
        key = (vulns.area_of(package.get("ecosystem", "")), package.get("name", ""))
        if key not in want:
            continue
        row = rows.setdefault(key, {"severity": severity, "score": score, "summary": _short(d.get("summary") or d.get("details") or ""), "published": d.get("published", "")[:10],
                                    "aliases": sorted({*(d.get("aliases") or []), *(d.get("upstream") or [])}), "ranges": [], "versions": []})
        if (a.get("ecosystem_specific") or {}).get("urgency") == "unimportant":
            row["severity"], row["score"] = "low", None      # Debian: ohne Auswirkung auf das ausgelieferte Paket
        ranges = [[[{"last_affected": "last"}.get(what, what), at] for e in r.get("events") or [] for what, at in e.items() if what in ("introduced", "fixed", "last_affected")]
                  for r in a.get("ranges") or [] if r.get("type") != "GIT"]
        row["ranges"] += [r for r in ranges if r]
        if not ranges:
            row["versions"] += a.get("versions") or []
    return [(d["id"], *key, row) for key, row in rows.items()]


def _osv(client, feed: str, want: set, old: dict | None) -> dict:
    base = f"{config.VULN_OSV_URL}/{quote(feed)}"
    since = old["data_at"] if old and old["data_at"] and want <= vulns.covered(old) and old["full_at"] > (_now() - FULL_EVERY).isoformat() else ""
    newest, changed = "", []
    with client.stream("GET", f"{base}/modified_id.csv") as r:        # Neueste zuerst, ab dem bekannten Stand reicht es
        r.raise_for_status()
        for at, name in csv.reader(r.iter_lines()):
            newest = newest or at
            if not since or at <= since or len(changed) > MAX_SINGLE:
                break
            changed.append(name)
    if since and len(changed) <= MAX_SINGLE:
        with ThreadPoolExecutor(8) as pool:
            entries = list(pool.map(lambda i: json.loads(_get(client, f"{base}/{quote(i)}.json")), changed))
        return {"rows": [row for d in entries for row in _osv_rows(d, want)], "data_at": newest or since, "full": False, "gone": changed, "covered": vulns.covered(old) | want}
    rows = []
    with tempfile.TemporaryFile(dir=config.DATA_DIR) as file:         # im Datenordner, /tmp ist im Container klein
        _stream(client, f"{base}/all.zip", file)
        with zipfile.ZipFile(file) as z:
            for info in z.infolist():
                if _stop.is_set():
                    raise _Stopped
                rows += _osv_rows(json.loads(z.read(info)), want)
    return {"rows": rows, "data_at": newest, "full": True, "gone": [], "covered": want}


# ---------- NVD ----------
def _entries(chunks):
    """Einträge aus der Liste "vulnerabilities" einzeln lesen, eine Jahresdatei hat ausgepackt über 700 MB."""
    unzip, text, decoder, buffer, inside = zlib.decompressobj(31), codecs.getincrementaldecoder("utf-8")(), json.JSONDecoder(), "", False
    for chunk in chunks:
        if _stop.is_set():
            raise _Stopped
        buffer += text.decode(unzip.decompress(chunk))
        if not inside:
            at = buffer.find('"vulnerabilities"')
            start = buffer.find("[", at) if at >= 0 else -1
            if start < 0:
                continue
            buffer, inside = buffer[start + 1:], True
        position = 0
        while True:
            while position < len(buffer) and buffer[position] in " \t\r\n,":
                position += 1
            try:
                entry, position = decoder.raw_decode(buffer, position)
            except ValueError:
                break
            yield entry["cve"]
        buffer = buffer[position:]
    if not inside or not unzip.eof:
        raise ValueError("Die Liste der NVD ist unvollständig.")


def _nvd_score(cve: dict) -> tuple[float | None, str]:
    metrics = cve.get("metrics") or {}
    for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV40", "cvssMetricV2"):
        if metrics.get(key):
            score = max(m["cvssData"]["baseScore"] for m in metrics[key])
            return score, vulns.level(score)
    return None, "unknown"


def _nvd_rows(cve: dict, products: set[str], open_: set[str]) -> list[tuple]:
    if cve.get("vulnStatus") == "Rejected":
        return []
    rows: dict[str, dict] = {}
    score, severity = _nvd_score(cve)
    for node in (n for c in cve.get("configurations") or [] for n in c.get("nodes") or []):
        for m in node.get("cpeMatch") or []:
            part = m["criteria"].split(":")
            product = ":".join(part[3:5])
            if not m.get("vulnerable") or product not in products:
                continue
            text = next((d["value"] for d in cve.get("descriptions") or [] if d["lang"] == "en"), "")
            row = rows.setdefault(product, {"severity": severity, "score": score, "summary": _short(text), "published": cve.get("published", "")[:10], "aliases": [], "ranges": [], "versions": []})
            if part[5] not in ("*", "-"):
                if part[6] in ("*", "-"):
                    row["versions"].append(part[5])
                continue
            start = [["introduced", m["versionStartIncluding"]]] if "versionStartIncluding" in m else [["after", m["versionStartExcluding"]]] if "versionStartExcluding" in m else [["introduced", "0"]]
            end = [["fixed", m["versionEndExcluding"]]] if "versionEndExcluding" in m else [["last", m["versionEndIncluding"]]] if "versionEndIncluding" in m else []
            if part[5] == "*" or end:
                row["ranges"].append([*start, *end])
    found = [(cve["id"], "cpe", product, row) for product, row in rows.items()]
    return found + ([(cve["id"], "score", "", {"severity": severity, "score": score})] if cve["id"] in open_ and score is not None else [])


def _nvd(client, want: set, old: dict | None, open_: set[str]) -> dict:
    products = {name for _, name in want}
    # Die Datei "modified" reicht acht Tage zurück. Nach längerer Pause oder bei neuen Produkten braucht es alle Jahre
    recent = old and old["checked_at"] and want <= vulns.covered(old) and old["checked_at"] > (_now() - timedelta(days=6)).isoformat() and old["full_at"] > (_now() - FULL_EVERY).isoformat()
    rows, gone = [], []
    for part in ["modified"] if recent else [*range(FIRST_YEAR, _now().year + 1), "modified"]:
        state["step"] = f"{vulns.LABELS[vulns.NVD]}, {part}"
        with client.stream("GET", f"{config.VULN_NVD_URL}/nvdcve-2.0-{part}.json.gz") as r:
            if r.status_code == 404 and part == _now().year:
                continue            # Anfang Januar gibt es die neue Jahresdatei noch nicht
            r.raise_for_status()
            for cve in _entries(r.iter_raw(1 << 18)):
                if part == "modified":
                    gone.append(cve["id"])
                rows += _nvd_rows(cve, products, open_)
    if not recent:                  # "modified" steht am Schluss und gilt
        last = {(r[0], r[1], r[2]): r for r in rows}
        rows, gone = list(last.values()), []
    return {"rows": rows, "data_at": _now().isoformat(timespec="seconds"), "full": not recent, "gone": gone, "covered": (vulns.covered(old) | want) if recent else want}


# ---------- CISA ----------
def _kev(client) -> dict:
    d = json.loads(_get(client, config.VULN_KEV_URL))
    rows = [(v["cveID"], "", "", {"since": v["dateAdded"], "ransomware": v.get("knownRansomwareCampaignUse") == "Known"}) for v in d["vulnerabilities"]]
    return {"rows": rows, "data_at": d["dateReleased"], "full": True, "gone": [], "covered": set()}


# ---------- CERT-Bund ----------
def _cert_index(client) -> list[tuple[datetime, str]]:
    """Alle öffentlichen Hinweise mit dem Zeitpunkt der letzten Änderung. Das Verzeichnis nennt die Metadatei (CSAF 2.0, Abschnitt 7.1)."""
    found = []
    for d in json.loads(_get(client, config.VULN_CERT_URL)).get("distributions") or []:
        if base := d.get("directory_url"):
            base = base.rstrip("/")
            if not base.endswith(("/white", "/clear")) and "white" not in base:
                continue
            found += [(row[1], f"{base}/{row[0]}") for row in csv.reader(_get(client, f"{base}/changes.csv").decode().splitlines()) if len(row) > 1]
        for feed in (d.get("rolie") or {}).get("feeds") or []:
            if feed.get("tlp_label") in ("WHITE", "CLEAR"):
                found += [(e["updated"], e["content"]["src"]) for e in json.loads(_get(client, feed["url"]))["feed"].get("entry") or []]
    dated = {url: datetime.fromisoformat(at) for at, url in found}
    if not dated:
        raise ValueError("Das Verzeichnis von CERT-Bund ist leer.")
    return sorted((at if at.tzinfo else at.replace(tzinfo=timezone.utc), url) for url, at in dated.items())


_CERT_WORDS = {"kritisch": "critical", "hoch": "high", "mittel": "medium", "niedrig": "low"}


def _cert_row(d: dict) -> tuple:
    names = {}

    def walk(node):
        if p := node.get("product"):
            names[p["product_id"]] = p["name"]
        for child in node.get("branches") or []:
            walk(child)
    tree, doc = d.get("product_tree") or {}, d["document"]
    walk(tree)
    names |= {p["product_id"]: p["name"] for p in tree.get("full_product_names") or []}
    hit = {i for v in d.get("vulnerabilities") or [] for k in ("known_affected", "first_affected", "last_affected") for i in (v.get("product_status") or {}).get(k) or []}
    record = doc["tracking"]["id"]
    return record, "", "", {"title": _short(doc["title"]), "severity": _CERT_WORDS.get((doc.get("aggregate_severity") or {}).get("text", "").lower(), "unknown"),
                            "cves": sorted({v["cve"] for v in d.get("vulnerabilities") or [] if v.get("cve")}), "products": sorted({names[i] for i in hit if i in names})[:100],
                            "updated": doc["tracking"]["current_release_date"][:10], "url": f"https://wid.cert-bund.de/portal/wid/securityadvisory?name={quote(record.replace('-W-', '-'))}"}


def _cert(client, old: dict | None) -> dict:
    index, first = _cert_index(client), not (old and old["data_at"])
    since = _now() - CERT_BACK if first else datetime.fromisoformat(old["data_at"])
    urls = [url for at, url in index if at > since]

    def load(url, tries=3):
        if _stop.is_set():
            raise _Stopped
        try:
            r = client.get(url)
        except httpx.TransportError:        # bei einigen Tausend Abrufen darf einer haken
            if tries == 1:
                raise
            return load(url, tries - 1)
        if r.status_code == 404:        # inzwischen zurückgezogen
            return None
        return _cert_row(json.loads(r.raise_for_status().content))
    with ThreadPoolExecutor(6) as pool:
        rows = [r for r in pool.map(load, urls) if r]
    return {"rows": rows, "data_at": index[-1][0].isoformat(), "full": first, "gone": [r[0] for r in rows], "covered": set()}


# ---------- Ablauf ----------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _due(feed: dict | None, want: set, force: bool) -> bool:
    if force or not feed:
        return True
    if feed["error"]:
        return feed["tried_at"] < (_now() - RETRY).isoformat()
    return feed["checked_at"] < (_now() - EVERY).isoformat() or not want <= vulns.covered(feed)


def _words(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"{exc.request.url.host} antwortet mit Fehler {exc.response.status_code}."
    if isinstance(exc, httpx.HTTPError):
        return "Keine Verbindung. Ist der Rechner online, und lässt die Firewall die Adresse zu?"
    return "Die Liste ließ sich nicht lesen."


def update(force: bool = False) -> None:
    """Alle fälligen Listen laden. Fällt eine aus, bleiben ihre alten Daten stehen, und die anderen laufen weiter."""
    if not _start.acquire(blocking=False):
        return
    try:
        with closing(inventory._connect()) as db:
            want, known = vulns.wanted(db), vulns.feeds(db)
        # NVD zum Schluss: Sie liefert Schweregrade nach, die in den anderen Listen fehlen
        for feed in sorted(want, key=lambda f: (f == vulns.NVD, f)):
            if not _due(known.get(feed), want[feed], force):
                continue
            state.update(running=True, step=vulns.LABELS[feed])
            try:
                with _client() as client:
                    if feed == vulns.NVD:
                        with closing(inventory._connect()) as db:
                            open_ = {k for r in db.execute("SELECT record, data FROM vuln_records WHERE feed NOT IN (?, ?, ?)", (vulns.NVD, vulns.KEV, vulns.CERT))
                                     for d in [json.loads(r["data"])] if d["severity"] == "unknown" for k in vulns._names(r["record"], d)}
                        new = _nvd(client, want[feed], known.get(feed), open_)
                    else:
                        new = _kev(client) if feed == vulns.KEV else _cert(client, known.get(feed)) if feed == vulns.CERT else _osv(client, feed, want[feed], known.get(feed))
                with inventory._lock, closing(inventory._connect()) as db, db:
                    vulns.store(db, feed, new["rows"], new["covered"], new["data_at"], _now().isoformat(timespec="seconds"), full=new["full"], gone=new["gone"])
            except _Stopped:
                return
            except Exception as exc:        # eine unerwartete Antwort darf die anderen Listen nicht aufhalten
                log.warning("Schwachstellenliste %s: %s: %s", feed, type(exc).__name__, exc)
                with inventory._lock, closing(inventory._connect()) as db, db:
                    vulns.failed(db, feed, _words(exc), _now().isoformat(timespec="seconds"))
    finally:
        state.update(running=False, step="")
        _start.release()


def _loop() -> None:
    while not _stop.is_set():
        try:
            force, _loop.force = _loop.force, False
            update(force)
        except Exception:
            log.exception("Schwachstellenlisten")
        _wake.wait(600)
        _wake.clear()


_loop.force = False


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="schwachstellen", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()


def refresh() -> None:
    """Sofort laden, zum Beispiel per Knopf"""
    _loop.force = True
    _wake.set()


def look() -> None:
    """Nach einer neuen SBOM nachsehen, ob eine Liste fehlt"""
    _wake.set()
