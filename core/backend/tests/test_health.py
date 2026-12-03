"""Smoke tests for the /api/v1/health endpoint.

Verifies the app factory boots, CORS middleware is wired, and the health
endpoint returns the shape declared in the Sane App Contract.
"""

from __future__ import annotations

from httpx import AsyncClient

from sane_core import __version__


async def test_health_returns_ok(client: AsyncClient) -> None:
    """GET /api/v1/health returns 200 + the expected payload."""
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {"status": "ok", "version": __version__}


async def test_health_cors_allows_configured_origin(client: AsyncClient) -> None:
    """CORS preflight from an allowlisted origin is permitted."""
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    # Starlette returns 200 for allowed preflights; no body required.
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


async def test_app_docs_enabled_in_test_env(client: AsyncClient) -> None:
    """In non-production env, OpenAPI docs are served."""
    response = await client.get("/docs")
    assert response.status_code == 200


async def test_app_openapi_json_available(client: AsyncClient) -> None:
    """OpenAPI schema is served at /openapi.json in non-production env."""
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Sane"
    assert "/api/v1/health" in schema["paths"]
