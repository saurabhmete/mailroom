from fastapi.testclient import TestClient

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app


def test_health_ok():
    client = TestClient(create_app())
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_settings_can_be_overridden_per_test():
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(environment="test")
    r = TestClient(app).get("/health")
    assert r.json()["environment"] == "test"


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("MAILROOM_ENVIRONMENT", "prod")
    assert Settings().environment == "prod"


def test_ready_ok_with_migrated_database(session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    r = TestClient(app).get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "reminders_overdue": 0, "oldest_overdue_since": None}


def test_ready_503_when_database_fails():
    class Broken:
        def execute(self, *a, **k):
            raise ConnectionError("db down")

    app = create_app()
    app.dependency_overrides[get_session] = lambda: Broken()
    r = TestClient(app).get("/ready")
    assert r.status_code == 503
    assert "ConnectionError" in r.json()["detail"]
