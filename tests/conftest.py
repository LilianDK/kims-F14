import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import config  # noqa: E402
import main  # noqa: E402
import portal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App mit leerem Datenordner, angemeldet als Admin. Rolle ändern: client.role = "user"."""
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    with TestClient(main.app) as c:
        c.role = "admin"
        main.app.dependency_overrides[portal.current_user] = lambda: portal.User("Test", c.role)
        yield c
    main.app.dependency_overrides.clear()
