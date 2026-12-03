"""Unit tests for sane_core.registry.poller — poll_once + run_poll_loop."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.service import create_user
from sane_core.registry import poller, service
from sane_core.registry.models import AppStatus
from tests.test_registry_service import VALID_MANIFEST


async def _register_an_app(db_session: AsyncSession):
    """Insert one RegisteredApp directly (bypassing manifest fetch)."""
    user = await create_user(db_session, email="health@example.com", password="password123!")
    await db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        app = await service.register_app(
            db_session,
            owner=user,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
    await db_session.commit()
    return app


# ---------------------------------------------------------------------------
# poll_once — happy path + failure modes
# ---------------------------------------------------------------------------


async def test_poll_once_marks_healthy_on_ok_response(db_session: AsyncSession) -> None:
    app = await _register_an_app(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/health"
        return httpx.Response(200, json={"status": "ok", "version": "1.0.0"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        count = await poller.poll_once(db_session, client=client)

    await db_session.refresh(app)
    assert count == 1
    assert app.status == AppStatus.HEALTHY
    assert app.last_health_ok is True
    assert app.last_health_at is not None
    assert app.last_error is None


async def test_poll_once_marks_offline_on_http_error(db_session: AsyncSession) -> None:
    app = await _register_an_app(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    await db_session.refresh(app)
    assert app.status == AppStatus.OFFLINE
    assert app.last_health_ok is False
    assert "HTTP 503" in app.last_error


async def test_poll_once_marks_offline_on_connection_error(
    db_session: AsyncSession,
) -> None:
    app = await _register_an_app(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    await db_session.refresh(app)
    assert app.status == AppStatus.OFFLINE
    assert app.last_health_ok is False
    assert "ConnectError" in app.last_error


async def test_poll_once_marks_offline_on_non_json_body(
    db_session: AsyncSession,
) -> None:
    app = await _register_an_app(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>plain text</html>")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    await db_session.refresh(app)
    assert app.status == AppStatus.OFFLINE
    assert app.last_error == "non-JSON response"


async def test_poll_once_marks_offline_on_unexpected_payload(
    db_session: AsyncSession,
) -> None:
    app = await _register_an_app(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "degraded"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    await db_session.refresh(app)
    assert app.status == AppStatus.OFFLINE
    assert "unexpected health payload" in app.last_error


async def test_poll_once_when_no_apps_registered_returns_zero(
    db_session: AsyncSession,
) -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200))
    async with httpx.AsyncClient(transport=transport) as client:
        count = await poller.poll_once(db_session, client=client)
    assert count == 0


async def test_poll_once_uses_manifest_sane_api_health_path(
    db_session: AsyncSession,
) -> None:
    """When manifest advertises a custom health path, use it."""
    app = await _register_an_app(db_session)
    app.manifest = {**app.manifest, "sane_api": {"health": "/custom/health"}}
    await db_session.commit()

    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    assert paths == ["/custom/health"]


async def test_poll_once_defaults_when_no_health_key(db_session: AsyncSession) -> None:
    """Manifest without sane_api.health falls back to /api/v1/health."""
    app = await _register_an_app(db_session)
    app.manifest = {**app.manifest, "sane_api": {}}
    await db_session.commit()

    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        await poller.poll_once(db_session, client=client)

    assert paths == ["/api/v1/health"]


# ---------------------------------------------------------------------------
# run_poll_loop — startup / shutdown behavior
# ---------------------------------------------------------------------------


async def test_run_poll_loop_disabled_when_interval_zero() -> None:
    """interval_seconds=0 short-circuits to return immediately."""
    # Provide a non-functional sessionmaker — it should never be called.
    sm: async_sessionmaker = None  # type: ignore[assignment]
    await poller.run_poll_loop(sm, interval_seconds=0, timeout_seconds=5.0)


async def test_run_poll_loop_cancellable(db_engine) -> None:
    """Spawning and immediately cancelling the loop unwinds cleanly."""
    sm = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    task = asyncio.create_task(poller.run_poll_loop(sm, interval_seconds=1, timeout_seconds=1.0))
    # Give it a tick to spin up then cancel
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_run_poll_loop_survives_iteration_error(
    db_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If one iteration blows up, the loop logs and continues on the next tick."""
    calls = {"count": 0}

    async def failing_poll_once(db, *, client):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("simulated DB blip")
        return 0

    monkeypatch.setattr(poller, "poll_once", failing_poll_once)

    sm = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    # Short interval so we can observe two iterations quickly.
    task = asyncio.create_task(poller.run_poll_loop(sm, interval_seconds=1, timeout_seconds=1.0))
    # Wait long enough for iteration 1 (fails) and iteration 2 (ok) to run.
    for _ in range(50):
        await asyncio.sleep(0.05)
        if calls["count"] >= 2:
            break
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls["count"] >= 2
