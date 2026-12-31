import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import access  # noqa: E402
import api_systems  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402
import portal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App mit leerem Datenordner, angemeldet als Admin mit Exportrecht. Anderes Konto: client.role = "user", client.person = "Name"."""
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "VULN_UPDATE", False)       # Tests laden nichts aus dem Netz
    monkeypatch.setattr(config, "STANDARDS_UPDATE", False)
    monkeypatch.setattr(config, "TRANSLATE", False)         # kein Aufruf des Modells nebenbei, test_texts.py stößt es selbst an
    with TestClient(main.app) as c:
        c.role, c.person = "admin", "Test"
        access.save_role("admin", 1, "Admin", "all", {access.EXPORT: "yes"}, "Test")
        main.app.dependency_overrides[portal.current_user] = lambda: portal.User(c.person, c.role)

        async def person(_request):         # die Schnittstelle ruft die Anmeldung selbst auf
            return portal.User(c.person, c.role)
        monkeypatch.setattr(api_systems, "current_user", person)
        yield c
    main.app.dependency_overrides.clear()
