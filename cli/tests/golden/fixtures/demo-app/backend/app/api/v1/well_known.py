"""Sane App Contract discovery surface (sane-core docs/APP_CONTRACT.md).

Serves this app's own manifest at ``/.well-known/sane-manifest.json`` —
fetched by a Sane hub at registration time and cached. Unauthenticated by
design.
"""

from __future__ import annotations

from app import __version__
from app.config import settings
from fastapi import APIRouter

router = APIRouter()


@router.get(
    "/.well-known/sane-manifest.json",
    summary="Sane App Contract manifest",
)
async def sane_manifest() -> dict:
    """Return this app's identity, capabilities, nav, and API map.

    ``auth.public_key_endpoint`` derives from ``SANE_HUB_URL`` (the hub this
    app registers with); it stays empty until a hub is configured.
    """
    hub = settings.hub_url.rstrip("/")
    return {
        "id": "demo",
        "name": "demo-app",
        "version": __version__,
        "type": "sane-app",
        "base_url": f"https://{settings.production_hostname}",
        "capabilities": [],
        "nav": [
            {"label": "Home", "path": "/", "icon": "home"},
        ],
        "sane_api": {
            "base": "/api/v1/sane",
            "health": "/api/v1/health",
        },
        "required_connections": [],
        "auth": {
            "type": "sane-sso",
            "public_key_endpoint": f"{hub}/.well-known/sane-public-key" if hub else "",
        },
    }
