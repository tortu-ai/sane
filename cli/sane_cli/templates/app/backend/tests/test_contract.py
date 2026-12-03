"""Starter tests: the app inherits the Sane App Contract surface from the substrate.

health, the plugin host, and the discovery manifest come from sane-core via
``create_sane_app`` — this app does not re-implement them. It ships its own
identity manifest router (``app.api.v1.well_known``) through ``extra_routers``.
"""

from app.main import app
from fastapi.testclient import TestClient


def test_sane_manifest_served() -> None:
    client = TestClient(app)
    response = client.get("/.well-known/sane-manifest.json")
    assert response.status_code == 200
    body = response.json()
    # A well-formed Sane manifest, advertising the inherited health endpoint.
    assert body["type"]
    assert body["sane_api"]["health"] == "/api/v1/health"


def test_plugin_host_inherited() -> None:
    # /api/v1/plugins is owned by the substrate plugin host (auth-gated), not a
    # scaffold placeholder. It is mounted (not 404) — the app inherited it.
    client = TestClient(app)
    response = client.get("/api/v1/plugins")
    assert response.status_code != 404
