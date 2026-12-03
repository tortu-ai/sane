"""Crash boundaries: load isolation + route boundary (T017 — US2)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from sane_core.errors import SaneError
from sane_core.plugins import loader, registry
from sane_core.plugins.loader import PluginState
from sane_core.security.ratelimit import RateLimitedError
from tests.plugins.fixtures import (
    CORE_DIST,
    FailsWithRouterPlugin,
    FakeEntryPoint,
    NotAPlugin,
    RaisingInRegisterPlugin,
    RouteBearingPlugin,
    WellBehavedPlugin,
    write_pyproject,
)

SECRET = "hunter2-super-secret-credential"


def _run_loader(eps: list[FakeEntryPoint], tmp_path: Path, api_router: APIRouter | None = None):
    loader.reset_for_testing()
    pyproject = write_pyproject(tmp_path, None)
    return loader.load_plugins(
        api_router,
        entry_points_provider=lambda: list(eps),
        pyproject_path=pyproject,
        dist_version_lookup=lambda name: None,
    )


def _status_by_id(statuses, plugin_id: str):
    return next(s for s in statuses if s.plugin_id == plugin_id)


# ---------------------------------------------------------------------------
# Load boundary (research R3.1)
# ---------------------------------------------------------------------------


def test_raising_on_import_fails_visibly_others_load(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    eps = [
        FakeEntryPoint(
            "fixture-broken-import",
            None,
            dist=CORE_DIST,
            load_exc=ImportError("cannot import name 'missing'"),
        ),
        FakeEntryPoint("fixture-well-behaved", WellBehavedPlugin, dist=CORE_DIST),
    ]
    with caplog.at_level(logging.ERROR, logger="sane_core.plugins.loader"):
        statuses = _run_loader(eps, tmp_path)  # startup completes — no raise

    broken = _status_by_id(statuses, "fixture-broken-import")
    assert broken.state is PluginState.FAILED
    # Summary: class + message + last frame, capped, no locals, no secrets.
    assert "ImportError" in (broken.error or "")
    assert "cannot import name 'missing'" in (broken.error or "")
    assert "fixtures.py" in (broken.error or "")
    assert len(broken.error or "") <= 500
    assert SECRET not in (broken.error or "")
    assert "plugin.load_failed id=fixture-broken-import" in caplog.text

    healthy = _status_by_id(statuses, "fixture-well-behaved")
    assert healthy.state is PluginState.LOADED
    assert registry.get("fixture-well-behaved") is WellBehavedPlugin
    assert registry.get("fixture-broken-import") is None


def test_raising_in_register_fails_visibly(tmp_path: Path) -> None:
    eps = [
        FakeEntryPoint("fixture-raises-register", RaisingInRegisterPlugin, dist=CORE_DIST),
        FakeEntryPoint("fixture-well-behaved", WellBehavedPlugin, dist=CORE_DIST),
    ]
    statuses = _run_loader(eps, tmp_path)
    broken = _status_by_id(statuses, "fixture-raises-register")
    assert broken.state is PluginState.FAILED
    assert "boom during registration" in (broken.error or "")
    assert SECRET not in (broken.error or "")
    assert _status_by_id(statuses, "fixture-well-behaved").state is PluginState.LOADED


def test_entry_point_resolving_to_non_plugin_fails_with_type_error(tmp_path: Path) -> None:
    eps = [FakeEntryPoint("fixture-not-a-plugin", NotAPlugin, dist=CORE_DIST)]
    statuses = _run_loader(eps, tmp_path)
    status = _status_by_id(statuses, "fixture-not-a-plugin")
    assert status.state is PluginState.FAILED
    assert "TypeError" in (status.error or "")
    assert "not a BasePlugin subclass" in (status.error or "")


# ---------------------------------------------------------------------------
# Route boundary (research R3.3 / R7)
# ---------------------------------------------------------------------------


async def _client_for(api_router: APIRouter) -> AsyncClient:
    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_plugin_route_mounted_at_default_prefix_and_serves(tmp_path: Path) -> None:
    api_router = APIRouter()
    eps = [FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=CORE_DIST)]
    _run_loader(eps, tmp_path, api_router=api_router)

    async with await _client_for(api_router) as client:
        response = await client.get("/api/v1/plugins/fixture-routes/ok")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


async def test_plugin_route_exception_returns_attributed_500_without_traceback(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    api_router = APIRouter()
    eps = [FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=CORE_DIST)]
    _run_loader(eps, tmp_path, api_router=api_router)

    with caplog.at_level(logging.ERROR, logger="sane_core.plugins.loader"):
        async with await _client_for(api_router) as client:
            response = await client.get("/api/v1/plugins/fixture-routes/boom")

    assert response.status_code == 500
    assert response.json() == {"detail": "Plugin 'fixture-routes' failed to handle the request"}
    body = response.text
    assert "RuntimeError" not in body
    assert "Traceback" not in body
    assert SECRET not in body
    # Server-side log attributed to the plugin id (full traceback there).
    assert "plugin.route_error id=fixture-routes" in caplog.text


async def test_validation_error_passes_through_boundary_as_422(tmp_path: Path) -> None:
    """FastAPI request-validation errors are not plugin bugs — the boundary
    must let them reach FastAPI's own 422 handler, not wrap them in a 500."""
    api_router = APIRouter()
    eps = [FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=CORE_DIST)]
    _run_loader(eps, tmp_path, api_router=api_router)

    async with await _client_for(api_router) as client:
        response = await client.post("/api/v1/plugins/fixture-routes/echo", json={"prompt": ""})
    assert response.status_code == 422


async def test_core_4xx_error_passes_through_boundary() -> None:
    """A core error with a 4xx status (a rate limit) keeps its status."""
    with pytest.raises(RateLimitedError):
        async with loader.route_error_boundary("fixture-routes"):
            raise RateLimitedError(30)


async def test_core_5xx_error_is_still_wrapped(caplog: pytest.LogCaptureFixture) -> None:
    with (
        caplog.at_level(logging.ERROR, logger="sane_core.plugins.loader"),
        pytest.raises(HTTPException) as err,
    ):
        async with loader.route_error_boundary("fixture-routes"):
            raise SaneError(SECRET)
    assert err.value.status_code == 500
    assert SECRET not in str(err.value.detail)
    assert "plugin.route_error id=fixture-routes" in caplog.text


async def test_failed_plugin_router_is_never_mounted(tmp_path: Path) -> None:
    api_router = APIRouter()
    eps = [FakeEntryPoint("fixture-fails-with-router", FailsWithRouterPlugin, dist=CORE_DIST)]
    statuses = _run_loader(eps, tmp_path, api_router=api_router)
    assert _status_by_id(statuses, "fixture-fails-with-router").state is PluginState.FAILED

    async with await _client_for(api_router) as client:
        response = await client.get("/api/v1/plugins/fixture-fails-with-router/ok")
    assert response.status_code == 404
