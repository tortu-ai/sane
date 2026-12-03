"""Health polling for registered apps.

The poller runs as a single asyncio task started in the FastAPI app
lifespan. It periodically GETs each RegisteredApp's health endpoint and
updates the status column so the operator's dashboard reflects reality.

Design:
- ``poll_once(db, client)`` polls every RegisteredApp once and returns the
  number of apps checked. Tests call this directly without running the
  background loop.
- ``run_poll_loop(sessionmaker, interval)`` wraps poll_once in
  ``while True: ... await asyncio.sleep(interval)``. This is what the
  lifespan spawns. Cancellation via task.cancel() unwinds cleanly.
- Interval of 0 disables the loop entirely — used in tests + CI.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.net import UnsafeURLError, check_outbound_url
from sane_core.registry.models import AppStatus, RegisteredApp

logger = logging.getLogger(__name__)


DEFAULT_HEALTH_PATH = "/api/v1/health"


def _health_url(app: RegisteredApp) -> str:
    """Return the URL to poll for this app.

    Uses the manifest's sane_api.health path if advertised and it is a plain
    absolute path; anything else (``//evil``, ``@host``, a full URL) falls
    back to the contract's /api/v1/health so the host can't be changed.
    """
    health_path = app.manifest.get("sane_api", {}).get("health")
    if not _is_plain_path(health_path):
        health_path = DEFAULT_HEALTH_PATH
    return f"{app.base_url.rstrip('/')}{health_path}"


def _is_plain_path(path: object) -> bool:
    return (
        isinstance(path, str)
        and path.startswith("/")
        and not path.startswith("//")
        and not any(c in path for c in ("\\", "@", "#", "?", " "))
    )


async def _poll_app(client: httpx.AsyncClient, app: RegisteredApp) -> tuple[bool, str | None]:
    """Poll one app. Return (ok, error_message).

    The error message never includes the response body: it is shown to the
    app's owner, and a body would turn the poller into a way to read
    whatever the URL returns.
    """
    url = _health_url(app)
    try:
        await check_outbound_url(url)
    except UnsafeURLError as exc:
        return False, str(exc)
    try:
        response = await client.get(url, follow_redirects=False)
    except httpx.HTTPError as exc:
        return False, exc.__class__.__name__

    return _judge_health_response(response)


def _judge_health_response(response: httpx.Response) -> tuple[bool, str | None]:
    """Turn a health response into (ok, error) without echoing its body."""
    if response.is_redirect:
        return False, f"HTTP {response.status_code} redirect (not followed)"
    if response.status_code >= 400:
        return False, f"HTTP {response.status_code}"

    # Content-type loose: accept any 2xx with a parseable JSON that contains status=ok.
    try:
        payload = response.json()
    except ValueError:
        return False, "non-JSON response"

    if isinstance(payload, dict) and payload.get("status") == "ok":
        return True, None
    return False, "unexpected health payload"


async def poll_once(
    db: AsyncSession,
    *,
    client: httpx.AsyncClient,
) -> int:
    """Poll every RegisteredApp. Return the count polled.

    Updates each row's last_health_ok / last_health_at / status / last_error.
    Never raises — a failure on one app doesn't block the others.
    """
    stmt = select(RegisteredApp)
    result = await db.execute(stmt)
    apps = list(result.scalars().all())

    now = datetime.now(UTC)
    for app in apps:
        ok, error = await _poll_app(client, app)
        app.last_health_ok = ok
        app.last_health_at = now
        app.last_error = error
        app.status = AppStatus.HEALTHY if ok else AppStatus.OFFLINE
        logger.info(
            "registry.health_poll id=%s ok=%s error=%s",
            app.id,
            ok,
            error,
        )
    await db.flush()
    await db.commit()
    return len(apps)


async def run_poll_loop(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    interval_seconds: int,
    timeout_seconds: float,
) -> None:
    """Run poll_once every ``interval_seconds`` until cancelled.

    Each iteration opens a fresh session so the poller never holds a stale
    DB connection across a long sleep. httpx client is reused across all
    apps within a single iteration for connection pooling.

    A single iteration failure (e.g., DB down for 30s) logs and keeps going
    — the loop self-heals on the next tick.
    """
    if interval_seconds <= 0:
        logger.info("registry.poller.disabled interval=0")
        return

    logger.info(
        "registry.poller.started interval=%ds timeout=%.1fs", interval_seconds, timeout_seconds
    )

    try:
        while True:
            try:
                async with (
                    sessionmaker() as db,
                    httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False) as client,
                ):
                    count = await poll_once(db, client=client)
                logger.info("registry.poller.tick apps_polled=%d", count)
            except Exception as exc:
                logger.warning(
                    "registry.poller.iteration_failed reason=%s",
                    type(exc).__name__,
                )
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("registry.poller.stopped")
        raise
