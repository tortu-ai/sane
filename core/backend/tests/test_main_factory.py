"""create_sane_app route precedence (roadmap P3 manifest-override fix).

A distribution's ``extra_routers`` mount BEFORE the substrate routers, so on a
path the substrate also serves the distribution wins (FastAPI first-match-wins).
The bare substrate is unchanged when nothing collides.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.testclient import TestClient

from sane_core.main import create_sane_app


def test_extra_router_overrides_substrate_manifest():
    """An extra_router at the manifest path shadows the substrate's own."""
    override = APIRouter()

    @override.get("/.well-known/sane-manifest.json")
    async def _manifest() -> dict:
        return {"id": "distribution-app", "type": "distribution"}

    app = create_sane_app(extra_routers=[override])
    with TestClient(app) as client:
        resp = client.get("/.well-known/sane-manifest.json")

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "distribution-app"
    assert body["type"] == "distribution"


def test_substrate_manifest_intact_without_override():
    """With no collision the substrate serves its own manifest as before."""
    app = create_sane_app()
    with TestClient(app) as client:
        resp = client.get("/.well-known/sane-manifest.json")

    assert resp.status_code == 200
    assert resp.json()["id"] == "sane-core"
