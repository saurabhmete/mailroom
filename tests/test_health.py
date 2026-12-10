from fastapi.testclient import TestClient

from mailroom.config import Settings, get_settings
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
