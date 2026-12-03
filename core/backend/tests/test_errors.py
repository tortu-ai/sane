"""Core error envelope + register_exception_handlers wiring (roadmap P3).

The substrate-level ``{error, message, hint?, trace_id}`` envelope and the
``SaneError`` hierarchy map to enveloped HTTP responses, wired into
``create_sane_app`` so core routes (not just plugin routes) get one shape.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.testclient import TestClient

from sane_core.errors import (
    AuthzError,
    NotFoundError,
    SaneError,
    ValidationError,
    envelope,
)
from sane_core.main import create_sane_app


def _client_raising(exc: Exception) -> TestClient:
    """Build a TestClient whose /_boom route raises ``exc``."""
    router = APIRouter()

    @router.get("/_boom")
    async def _boom() -> dict:
        raise exc

    app = create_sane_app(extra_routers=[router])
    return TestClient(app, raise_server_exceptions=False)


def test_envelope_shape():
    body = envelope("not_found", "gone", hint="look again")
    assert body["error"] == "not_found"
    assert body["message"] == "gone"
    assert body["hint"] == "look again"
    assert "trace_id" in body


def test_envelope_omits_absent_hint():
    body = envelope("not_found", "gone")
    assert "hint" not in body


def test_not_found_maps_to_404_envelope():
    with _client_raising(NotFoundError("world 7 missing")) as client:
        resp = client.get("/_boom")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"] == "not_found"
    assert body["message"] == "world 7 missing"
    assert "trace_id" in body


def test_authz_maps_to_403():
    with _client_raising(AuthzError("nope")) as client:
        resp = client.get("/_boom")
    assert resp.status_code == 403
    assert resp.json()["error"] == "not_allowed"


def test_validation_maps_to_422():
    with _client_raising(ValidationError("bad field")) as client:
        resp = client.get("/_boom")
    assert resp.status_code == 422
    assert resp.json()["error"] == "validation_error"


def test_base_sane_error_maps_to_500_envelope():
    with _client_raising(SaneError("kaboom")) as client:
        resp = client.get("/_boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"] == "internal_error"
    assert "trace_id" in body


def test_hint_rides_through_handler():
    with _client_raising(AuthzError("nope", hint="switch persona")) as client:
        resp = client.get("/_boom")
    assert resp.json()["hint"] == "switch persona"


def test_handlers_wired_into_factory():
    """register_exception_handlers runs inside create_sane_app."""
    app = create_sane_app()
    assert SaneError in app.exception_handlers
