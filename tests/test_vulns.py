"""Sicherheitslücken: richtig verglichen, vollständig gemeldet, und Paketnamen gehen nie nach außen."""
import gzip
import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest
from openpyxl import load_workbook

import catalogs
import inventory
import store
import versions
import vulnfeeds
import vulns


@pytest.mark.parametrize("kind, low, high", [
    ("deb", "3.5.10-1~deb13u1", "3.5.10-1~deb13u1+dhi1"), ("deb", "1.0~rc1-1", "1.0-1"), ("deb", "2.0-1", "1:1.0-1"), ("deb", "1.2-2ubuntu9.2", "1.2-2ubuntu9.10"),
    ("rpm", "1:3.5.9-4.el9", "1:3.5.10-1.el9_9"), ("rpm", "1.0-1.el9", "1.0-1.el9_2"), ("rpm", "1.0~rc1-1", "1.0-1"), ("rpm", "1.0-1", "1.0^git1-1"),
    ("apk", "1.2.3_rc1-r0", "1.2.3-r0"), ("apk", "1.9-r0", "1.10-r0"), ("apk", "1.2.3-r9", "1.2.3a-r0"), ("npm", "1.0.0-2", "1.0.0-10"), ("npm", "1.0.0-alpha", "1.0.0"),
    ("golang", "1.21.9", "1.21.12"), ("golang", "v0.0.0-20230320061759-8cc1b52080c5", "0.0.1"), ("pypi", "1.0rc1", "1.0"), ("pypi", "1.9", "1.10"), ("cpe", "7.4.9", "7.4.12")])
def test_versions_are_ordered_like_in_their_ecosystem(kind, low, high):
    assert versions.compare(kind, low, high) == -1 and versions.compare(kind, high, low) == 1 and versions.compare(kind, low, low) == 0


def test_ranges():
    events = [["introduced", "0"], ["fixed", "1.9.0"], ["introduced", "2.0.0"], ["fixed", "2.6.0"]]
    assert [versions.affected("npm", v, events) for v in ("1.8.9", "1.9.0", "2.5.9", "2.6.0")] == [(True, "1.9.0"), (False, ""), (True, "2.6.0"), (False, "")]
    assert versions.affected("pypi", "3.0", [["introduced", "0"], ["last", "3.0"]]) == (True, "")


def test_cvss():
    assert vulns.cvss3("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H") == 9.8 and vulns.cvss3("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N") == 6.1
    assert vulns.cvss3("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H") == 10.0 and vulns.cvss3("Unsinn") is None


def osv(record, ecosystem, name, fixed, *, alias=(), severity="HIGH", **more):
    return {"id": record, "aliases": list(alias), "summary": f"Lücke in {name}", "published": "2026-11-01T00:00:00Z", "database_specific": {"severity": severity},
            "affected": [{"package": {"ecosystem": ecosystem, "name": name}, "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": fixed}]}]}], **more}


def nvd(cve, product, end):
    return {"cve": {"id": cve, "published": "2026-10-01T00:00:00", "descriptions": [{"lang": "en", "value": "Runtime flaw"}],
                    "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 9.8}}]},
                    "configurations": [{"nodes": [{"cpeMatch": [{"vulnerable": True, "criteria": f"cpe:2.3:a:{product}:*:*:*:*:*:*:*:*", "versionStartIncluding": "3.0", "versionEndExcluding": end}]}]}]}}


def cert(record, day, cves, product):
    return {"document": {"title": f"{product}: Mehrere Schwachstellen", "references": [{"category": "self", "url": f"https://wid.cert-bund.de/{record}.json"}, {"category": "self", "url": f"https://wid.cert-bund.de/portal/wid/securityadvisory?name={record.replace('-W-', '-')}"}], "aggregate_severity": {"text": "hoch"}, "tracking": {"id": record, "current_release_date": f"{day}T10:00:00.000+00:00"}},
            "product_tree": {"branches": [{"name": "Hersteller", "branches": [{"product": {"product_id": "T1", "name": product}}, {"product": {"product_id": "T2", "name": "Microsoft Copilot Studio"}}]}]},
            "vulnerabilities": [{"cve": c, "product_status": {"known_affected": ["T1"], "fixed": ["T2"]}} for c in cves]}


class Net:
    """Ersatz für die drei Quellen, merkt sich jede Anfrage"""

    def __init__(self):
        self.lists = {"PyPI": [osv("GHSA-aaaa", "PyPI", "geheimpaket", "2.0", alias=["CVE-2026-1"]), osv("PYSEC-1", "PyPI", "geheimpaket", "2.0", alias=["CVE-2026-1"], severity=""),
                               osv("GHSA-bbbb", "PyPI", "geheimpaket", "0.9"), osv("GHSA-cccc", "PyPI", "anderes", "9")],
                      "Debian": [osv("DEBIAN-CVE-2026-2", "Debian:13", "openssl", "3.5.10-1~deb13u1", upstream=["CVE-2026-2"]), osv("DEBIAN-CVE-2026-3", "Debian:12", "openssl", "9", upstream=["CVE-2026-3"])]}
        self.asked, self.broken, self.rolie, self.torn = [], set(), False, 0
        self.cert = [cert("WID-SEC-W-2026-0001", "2026-12-20", ["CVE-2026-1"], "Muster geheimpaket"), cert("WID-SEC-W-2026-0002", "2026-12-21", ["CVE-2026-99"], "Microsoft 365 Copilot <1.0.3"), cert("WID-SEC-W-2020-0003", "2020-01-01", ["CVE-2026-1"], "alt")]

    def __call__(self, request):
        path = httpx.URL(str(request.url)).path
        self.asked.append(path)
        if any(b in path for b in self.broken):
            return httpx.Response(503)
        if path.endswith("known_exploited_vulnerabilities.json"):
            return httpx.Response(200, json={"dateReleased": "2026-12-30T00:00:00Z", "vulnerabilities": [{"cveID": "CVE-2026-1", "dateAdded": "2026-11-05", "knownRansomwareCampaignUse": "Known"}]})
        if path.endswith("provider-metadata.json") and self.rolie:
            return httpx.Response(200, json={"distributions": [{"rolie": {"feeds": [{"tlp_label": "WHITE", "url": "https://cert.test/w/bsi-white.json"}, {"tlp_label": "GREEN", "url": "https://cert.test/g/green.json"}]}}]})
        if path.endswith("provider-metadata.json"):
            return httpx.Response(200, json={"distributions": [{"directory_url": "https://cert.test/csaf/white/"}, {"directory_url": "https://cert.test/csaf/green/"}]})
        if path.endswith("changes.csv") and self.rolie:
            return httpx.Response(404)
        if path.endswith("bsi-white.json"):
            return httpx.Response(200, json={"feed": {"entry": [{"updated": d["document"]["tracking"]["current_release_date"], "content": {"src": f"https://cert.test/{d['document']['tracking']['id'].lower()}.json"}} for d in self.cert]}})
        if path.endswith("changes.csv"):
            return httpx.Response(200, text="".join(f'"2026/{d["document"]["tracking"]["id"].lower()}.json","{d["document"]["tracking"]["current_release_date"]}"\r\n' for d in self.cert))
        if "/wid-sec" in path and self.torn:
            self.torn -= 1
            return httpx.Response(200, text='{"document": {"ti')
        if "/wid-sec" in path:
            return httpx.Response(200, json=next(d for d in self.cert if d["document"]["tracking"]["id"].lower() in path))
        if "nvdcve" in path:
            entries = [nvd("CVE-2026-4", "nodejs:node.js", "24.5.1")] if "2026" in path else []
            return httpx.Response(200, stream=httpx.ByteStream(gzip.compress(json.dumps({"format": "NVD_CVE", "vulnerabilities": entries}, indent=1).encode())))
        feed, name = path.split("/")[-2:]
        entries = self.lists.get(feed, [])
        if name == "modified_id.csv":
            return httpx.Response(200, text="".join(f"{d.get('modified', '2026-12-01T00:00:00Z')},{d['id']}\n" for d in sorted(entries, key=lambda d: d.get("modified", ""), reverse=True)))
        if name == "all.zip":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for d in entries:
                    z.writestr(f"{d['id']}.json", json.dumps(d))
            return httpx.Response(200, content=buf.getvalue())
        return httpx.Response(200, json=next(d for d in entries if f"{d['id']}.json" == name))


SBOM = {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [
    {"type": "library", "name": "geheimpaket", "version": "1.0", "purl": "pkg:pypi/geheimpaket@1.0"},
    {"type": "library", "name": "libssl3", "version": "3.5.9-1", "purl": "pkg:deb/debian/libssl3@3.5.9-1?distro=debian-13.8&upstream=openssl"},
    {"type": "library", "name": "bash", "version": "5.3-r1", "purl": "pkg:apk/wolfi/bash@5.3-r1?distro=wolfi-20230201"},
    {"type": "container", "name": "docker.io/library/node", "version": "24.5.0-slim"}, {"type": "container", "name": "redis", "version": "7"}]}


@pytest.fixture
def net(client, monkeypatch):
    """Nur eine Anwendung hat eine SBOM, die Quellen sind nachgebaut."""
    fake = Net()
    monkeypatch.setattr(vulnfeeds, "client", lambda: httpx.Client(transport=httpx.MockTransport(fake)))
    vulnfeeds.loop.stopped.clear()
    with store.writing() as db:
        db.execute("DELETE FROM sboms")
    fake.system = client.get("/api/systems").json()[0]
    assert client.put(f"/api/systems/{fake.system['id']}/sboms/a.json", content=json.dumps(SBOM)).status_code == 200
    return fake


def view(client):
    data = client.get("/api/vulnerabilities").json()
    return data, {f["id"]: f for f in data["findings"]}


def test_match_reports_every_source_once_and_names_what_it_cannot_check(client, net):
    data, _ = view(client)
    assert data["findings"] == [] and "noch nicht geladen" in str(data["unchecked"])          # ohne Listen nie "nicht betroffen"
    vulnfeeds.update()
    data, found = view(client)
    assert set(found) == {"CVE-2026-1", "CVE-2026-2", "CVE-2026-4"} and data["findings"][0]["id"] == "CVE-2026-1"      # ausgenutzte zuerst
    assert found["CVE-2026-1"]["exploited"] == {"since": "2026-11-05", "ransomware": True} and found["CVE-2026-1"]["severity"] == "high"
    assert [(h["name"], h["version"], h["fixed"], h["systems"]) for h in found["CVE-2026-2"]["hits"]] == [("libssl3", "3.5.9-1", "3.5.10-1~deb13u1", [net.system["id"]])]
    assert found["CVE-2026-4"]["severity"] == "critical" and found["CVE-2026-4"]["hits"][0]["fixed"] == "24.5.1"
    reasons = data["unchecked"][net.system["id"]]
    assert any("Wolfi" in r for r in reasons) and any("redis" in r for r in reasons) and data["checked"][net.system["id"]] == 3


def test_no_package_name_leaves_the_app(client, net):
    vulnfeeds.update()
    vulnfeeds.update(force=True)
    assert net.asked and not any(word in path for path in net.asked for word in ("geheimpaket", "openssl", "libssl", "node.js", "redis", "bash"))


def test_later_only_changes_are_loaded_and_errors_keep_the_old_data(client, net):
    vulnfeeds.update()
    net.asked.clear()
    vulnfeeds.update()
    assert net.asked == []                  # erst nach einem Tag wieder
    net.lists["PyPI"][0] = osv("GHSA-aaaa", "PyPI", "geheimpaket", "0.5", alias=["CVE-2026-1"], modified="2026-12-20T00:00:00Z")
    net.lists["PyPI"][1] = {**net.lists["PyPI"][1], "withdrawn": "2026-12-20T00:00:00Z", "modified": "2026-12-20T00:00:00Z"}
    net.broken = {"Debian"}
    vulnfeeds.update(force=True)
    assert not any("PyPI/all.zip" in p for p in net.asked) and any("GHSA-aaaa.json" in p for p in net.asked)
    data, found = view(client)
    assert "CVE-2026-1" not in found and "CVE-2026-2" in found
    debian = next(f for f in data["feeds"] if f["id"] == "Debian")
    assert debian["error"] and debian["checked_at"]


def test_manual_entry_table_and_rights(client, net):
    entry = {"cve": "cve-2026-9", "kind": "pypi", "name": "geheimpaket", "since": "0.5", "fixed": "1.1", "severity": "critical", "summary": "Noch in keiner Liste"}
    assert client.post("/api/vulnerabilities/manual", json={**entry, "name": "gibtsnicht"}).status_code == 400
    data = client.post("/api/vulnerabilities/manual", json=entry).json()
    assert [(f["id"], f["sources"], f["hits"][0]["fixed"]) for f in data["findings"]] == [("CVE-2026-9", ["von Hand"], "1.1")]
    book = load_workbook(io.BytesIO(client.post("/api/vulnerabilities/export", json={"ids": ["CVE-2026-9"]}).content))
    rows = list(book["Sicherheitslücken"].iter_rows(values_only=True))
    assert len(rows) == 2 and rows[1][:2] == ("CVE-2026-9", "kritisch") and rows[1][4:10] == ("geheimpaket", "Python", "1.0", "1.1", net.system["number"], net.system["values"]["name"])
    assert "Microsoft Copilot Chat" in [r[1] for r in book["Nicht prüfbar"].iter_rows(values_only=True)] and "noch nie" in [r[2] for r in book["Stand der Daten"].iter_rows(values_only=True)]
    client.put("/api/access/people", json={"name": "Dev", "role_id": "developer", "systems": []})
    client.put("/api/access/people", json={"name": "Prüf", "role_id": "auditor", "systems": []})
    client.role, client.person = "user", "Dev"
    other = client.get("/api/vulnerabilities").json()
    assert other["findings"] == [] and other["unchecked"] == {}          # nicht zugeordnet, also auch keine Lücken
    client.person = "Prüf"
    assert client.get("/api/vulnerabilities").status_code == 403
    client.role, client.person = "admin", "Test"
    assert client.delete(f"/api/vulnerabilities/manual/{data['manual'][0]['id']}").json()["findings"] == []


def test_old_database_gets_distribution_for_delivered_sboms(client):
    with store.writing() as db:
        db.execute("ALTER TABLE components DROP COLUMN distro")
        db.execute("ALTER TABLE components DROP COLUMN source")
    inventory.init()
    with store.reading() as db:
        assert db.execute("SELECT COUNT(*) FROM components WHERE kind = 'deb' AND distro = ''").fetchone()[0] <= 1
        assert ("Debian:13", "openssl") in vulns.wanted(db)["Debian"]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_cert_bund_adds_german_advisories_and_checks_bought_systems_by_name(client, net):
    vulnfeeds.update()
    data, found = view(client)
    assert [(a["id"], a["severity"]) for a in found["CVE-2026-1"]["cert"]] == [("WID-SEC-W-2026-0001", "high")] and found["CVE-2026-1"]["cert"][0]["url"].endswith("name=WID-SEC-2026-0001")
    names = {s["id"]: s["values"]["name"] for s in client.get("/api/systems").json()}
    assert {names[i]: [a["id"] for a in found] for i, found in data["notices"].items()} == {n: ["WID-SEC-W-2026-0002"] for n in ("Microsoft Copilot Studio", "Microsoft Copilot Chat")}
    assert not any("w-2020" in path or "green" in path for path in net.asked)
    net.asked.clear()
    net.cert[0] = cert("WID-SEC-W-2026-0001", "2026-12-29", ["CVE-2026-2"], "Muster geheimpaket")
    vulnfeeds.update(force=True)
    vulns._cache = (None, None)         # beide Läufe liegen in derselben Sekunde
    _, found = view(client)
    assert sum("/wid-sec" in p for p in net.asked) == 2 and not found["CVE-2026-1"]["cert"] and found["CVE-2026-2"]["cert"]


def test_cert_bund_reads_rolie_lists_and_repeats_torn_answers(client, net):
    net.rolie, net.torn = True, 2
    vulnfeeds.update()
    data, found = view(client)
    assert found["CVE-2026-1"]["cert"] and data["notices"] and not next(f for f in data["feeds"] if f["id"] == vulns.CERT)["error"]


def test_product_names_are_compared_word_by_word():
    def same(a, b):
        return vulns._within(vulns._words(a), vulns._words(b))
    assert same("Microsoft Copilot Studio", "Microsoft 365 Copilot Studio") and same("Microsoft 365 Copilot <1.0.3", "Microsoft Copilot Chat")
    assert not same("Microsoft Copilot Studio", "Microsoft Visual Studio Code Copilot Chat Extension") and not same("Microsoft Edge", "Microsoft Copilot Chat")


OWN_SBOM = Path(__file__).parent.parent / "sbom" / "app.cdx.json"


@pytest.mark.skipif(not OWN_SBOM.exists(), reason="liegt nur im Repository, nicht im Image")
def test_own_sbom_matches_version_and_package_urls():
    own = json.loads(OWN_SBOM.read_text(encoding="utf-8"))
    assert [c["purl"] for c in own["components"] if not c["purl"].endswith(f"@{c['version']}")] == []


def test_cleared_findings_are_counted_apart_and_only_for_that_version(client, net):
    vulnfeeds.update()
    _, found = view(client)
    f = found["CVE-2026-2"]
    hit = {"kind": f["hits"][0]["kind"], "name": "libssl3", "version": "3.5.9-1", "system": net.system["id"]}
    mark = {"vuln": f["id"], "reason": "Fehlalarm, Korrektur übernommen", "hits": [hit]}
    assert client.post("/api/vulnerabilities/cleared", json={**mark, "reason": " "}).status_code == 400
    assert client.post("/api/vulnerabilities/cleared", json={**mark, "hits": []}).status_code == 400
    assert client.post("/api/vulnerabilities/cleared", json={**mark, "hits": [{**hit, "version": "9"}]}).status_code == 409
    data = client.post("/api/vulnerabilities/cleared", json=mark).json()
    assert "CVE-2026-2" not in {x["id"] for x in data["findings"]} and [(c["vuln"], c["version"], c["reason"], c["user"]) for c in data["cleared"]] == [("CVE-2026-2", "3.5.9-1", "Fehlalarm, Korrektur übernommen", "Test")]
    assert client.post("/api/vulnerabilities/cleared", json=mark).status_code == 409        # schon gekennzeichnet
    book = load_workbook(io.BytesIO(client.post("/api/vulnerabilities/export", json={"ids": []}).content))
    assert book["Nicht betroffen"]["A2"].value == "CVE-2026-2"
    assert client.get(f"/api/systems/{net.system['id']}/pdf").status_code == 200
    # Eine andere Version desselben Pakets ist wieder offen
    with store.writing() as db:
        db.execute("UPDATE components SET version = '3.5.8-1' WHERE name = 'libssl3'")
    vulns._cache = (None, None)
    data, found = view(client)
    assert "CVE-2026-2" in found and data["cleared"] == []
    with store.writing() as db:
        db.execute("UPDATE components SET version = '3.5.9-1' WHERE name = 'libssl3'")
    vulns._cache = (None, None)
    data, _ = view(client)
    back = client.delete(f"/api/vulnerabilities/cleared/{data['cleared'][0]['id']}").json()
    assert "CVE-2026-2" in {x["id"] for x in back["findings"]} and back["cleared"] == []
    actions = [h["action"] for h in client.get(f"/api/systems/{net.system['id']}").json()["history"]]
    assert catalogs.CLEARED in actions and catalogs.REOPENED in actions


def test_cleared_findings_follow_the_scope(client, net):
    vulnfeeds.update()
    _, found = view(client)
    h = found["CVE-2026-2"]["hits"][0]
    client.post("/api/vulnerabilities/cleared", json={"vuln": "CVE-2026-2", "reason": "geheimgrund", "hits": [{"kind": h["kind"], "name": h["name"], "version": h["version"], "system": net.system["id"]}]})
    mark = view(client)[0]["cleared"][0]["id"]
    other = next(s["id"] for s in client.get("/api/systems").json() if s["id"] != net.system["id"])
    client.put("/api/access/people", json={"name": "dev", "role_id": "developer", "systems": [other]})
    client.role, client.person = "user", "dev"
    assert "geheimgrund" not in client.get("/api/vulnerabilities").text
    assert client.delete(f"/api/vulnerabilities/cleared/{mark}").status_code in (403, 404)
    client.role, client.person = "admin", "Test"
    assert view(client)[0]["cleared"][0]["id"] == mark
