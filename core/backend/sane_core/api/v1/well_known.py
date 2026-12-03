"""Well-known endpoints — the substrate's discovery surface.

Two endpoints, both unauthenticated (cached by satellite apps at registration):

- ``/.well-known/sane-public-key``    — RS256 public key PEM for SSO JWT validation
- ``/.well-known/sane-manifest.json`` — the substrate's own manifest (per Sane App Contract)
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from sane_core import __version__
from sane_core.auth import sso
from sane_core.config import get_settings

router = APIRouter()


@router.get(
    "/.well-known/sane-public-key",
    summary="RS256 public key (PEM)",
    include_in_schema=True,
)
async def sane_public_key() -> Response:
    """Return the PEM-encoded RS256 public key.

    Content-type is ``application/x-pem-file`` (cached by satellite apps).
    Satellites should fetch this once at registration and cache indefinitely;
    rotate by re-registering.
    """
    pem = sso.read_public_key_pem()
    return Response(
        content=pem,
        media_type="application/x-pem-file",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get(
    "/.well-known/sane-manifest.json",
    summary="Sane substrate manifest (Sane App Contract endpoint)",
)
async def sane_manifest() -> dict:
    """Return the substrate's self-manifest per the Sane App Contract.

    The body's ``id``/``type`` advertise the substrate as ``"sane-core"``.
    Distributions that build on this substrate ship their own manifests
    with their own id/type via their own routes.
    """
    settings = get_settings()
    # base_url derived from ALLOWED_ORIGINS primary entry; operators override
    # via SANE_BASE_URL once we add that knob (Phase 3+). For now the first
    # origin is the canonical base.
    base_url = (settings.cors_origins[0] if settings.cors_origins else "").rstrip("/")
    return {
        "id": "sane-core",
        "name": "Sane",
        "version": __version__,
        "type": "sane-core",
        "base_url": base_url,
        "capabilities": [
            "auth",
            "sso-issuer",
            "connections",
            "delegated-tokens",
            # Registry / workspace / plugins / themes land in later phases.
        ],
        "nav": [
            {"label": "Dashboard", "path": "/dashboard", "icon": "layout-dashboard"},
            {"label": "Connections", "path": "/connections", "icon": "key"},
        ],
        "sane_api": {
            "base": "/api/v1",
            "health": "/api/v1/health",
            "connections": "/api/v1/connections",
        },
        "required_connections": [],
        "auth": {
            "type": "sane-sso",
            "public_key_endpoint": f"{base_url}/.well-known/sane-public-key",
        },
    }
