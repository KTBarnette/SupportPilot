import psycopg
from fastapi.testclient import TestClient

from supportpilot.main import app

client = TestClient(app)


def test_health_is_independent_of_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert client.get("/api/health").json() == {"status": "ok"}


def test_readiness_requires_database_configuration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_readiness_handles_connection_error(monkeypatch):
    def failed_connect(*args, **kwargs):
        raise psycopg.OperationalError("internal database detail")

    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/supportpilot")
    monkeypatch.setattr(psycopg, "connect", failed_connect)

    response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_api_rejects_oversize_and_redacts_validation_input():
    data = b"x" * 4097
    assert client.post("/api/turns", content=data).status_code == 413
    response = client.post("/api/turns", json={"id": "private-input-marker"})
    assert response.status_code == 422
    assert "private-input-marker" not in response.text
