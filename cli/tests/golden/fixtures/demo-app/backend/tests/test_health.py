"""Starter test: the health endpoint answers 200 (hello-world contract).

``/api/v1/health`` is served by the sane-core substrate (inherited via
``create_sane_app``), not re-implemented in this app.
"""

from app.main import app
from fastapi.testclient import TestClient


def test_health_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "version" in body
