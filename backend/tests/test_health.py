from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_liveness_does_not_check_dependencies(monkeypatch):
    def unexpected():
        raise AssertionError("liveness must not check dependencies")

    monkeypatch.setattr("app.main.check_database", unexpected)
    monkeypatch.setattr("app.main.check_mqtt", unexpected)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ecotwin-backend"}


def test_readiness_returns_503_when_dependencies_unavailable(monkeypatch):
    monkeypatch.setattr("app.main.check_database", lambda: False)
    monkeypatch.setattr("app.main.check_mqtt", lambda: False)

    response = client.get("/api/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "database": "unavailable",
        "mqtt": "unavailable",
    }


def test_readiness_returns_200_when_dependencies_are_healthy(monkeypatch):
    monkeypatch.setattr("app.main.check_database", lambda: True)
    monkeypatch.setattr("app.main.check_mqtt", lambda: True)

    response = client.get("/api/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "mqtt": "ok"}
