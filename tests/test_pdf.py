"""PDF-Auszug: enthält nur, was die Rolle lesen darf, und kommt mit jeder Eingabe zurecht."""
import io

from pypdf import PdfReader


def text(client, system_id):
    r = client.get(f"/api/systems/{system_id}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf", r.text[:200]
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)


def test_every_system_gives_a_pdf(client):
    for s in client.get("/api/systems").json():
        found = text(client, s["id"])
        assert s["values"]["name"] in found and "Entwurf" in found and "KI-generiert" in found


def test_only_what_the_role_may_read(client):
    s = client.get("/api/systems").json()[0]
    client.put(f"/api/systems/{s['id']}", json={"revision": s["revision"], "values": {"stakeholder": "Personengeheim 😀 漢字 " + "sehrlangeswort" * 60}})
    assert "Personengeheim" in text(client, s["id"])
    role = next(r for r in client.get("/api/access").json()["roles"] if r["id"] == "guest")
    client.put("/api/access/roles/guest", json={k: role[k] for k in ("revision", "name", "scope")} | {"rights": {**role["rights"], "action.export": "yes"}})
    client.role, client.person = "user", "Gast"
    found = text(client, s["id"])
    assert s["values"]["name"] in found and "Personengeheim" not in found and "Risiken" not in found and "SBOM" not in found and "Art. 3" not in found
    client.person = "Neu"
    client.role = "admin"
    client.put("/api/access/people", json={"name": "Prüf", "role_id": "auditor", "systems": []})
    client.role, client.person = "user", "Prüf"
    assert client.get(f"/api/systems/{s['id']}/pdf").status_code == 403
