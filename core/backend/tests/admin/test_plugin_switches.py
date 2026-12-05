"""The admin API: switching plugins on and off, and the Restart button."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.admin import restart
from sane_core.admin.models import RestartRequest
from sane_core.audit.models import AuditEvent
from sane_core.config import get_settings
from sane_core.jobs.app import CORE_NAMESPACE, core_blueprints
from sane_core.plugins import loader, switches
from sane_core.plugins.loader import PluginState, PluginStatus

from .conftest import ADMIN, World

PLUGINS = f"{ADMIN}/plugins"
RESTART = f"{ADMIN}/restart"


@pytest.fixture(autouse=True)
def _external_plugin() -> Iterator[None]:
    """Add one loaded, non-built-in plugin (``fixture``) to the host's statuses."""
    saved = list(loader._STATUSES)
    loader._STATUSES.append(
        PluginStatus(
            plugin_id="fixture",
            distribution="sane-plugin-fixture",
            state=PluginState.LOADED,
            distribution_version="0.1.0",
        )
    )
    switches.reset_for_testing()
    yield
    loader._STATUSES[:] = saved
    switches.reset_for_testing()


async def _row(client: AsyncClient, plugin_id: str) -> dict:
    resp = await client.get(PLUGINS)
    assert resp.status_code == 200, resp.text
    return next(r for r in resp.json() if r["id"] == plugin_id)


async def test_switches_need_a_super_admin(client: AsyncClient, world: World) -> None:
    assert (await client.get(PLUGINS)).status_code == 401
    assert (await world.ada.get(PLUGINS)).status_code == 403
    resp = await world.ada.put(f"{PLUGINS}/fixture", json={"on": False})
    assert resp.status_code == 403


async def test_switch_off_and_on(world: World, db_session: AsyncSession) -> None:
    row = await _row(world.root, "fixture")
    assert row["switch"] == {"on": True, "switchable": True, "restart_needed": False}

    resp = await world.root.put(f"{PLUGINS}/fixture", json={"on": False})
    assert resp.status_code == 200, resp.text
    # Off at once; its code stays loaded until a restart.
    assert resp.json()["switch"] == {"on": False, "switchable": True, "restart_needed": True}

    listed = next(
        p for p in (await world.root.get("/api/v1/plugins")).json() if p["id"] == "fixture"
    )
    assert listed["switch"]["on"] is False

    resp = await world.root.put(f"{PLUGINS}/fixture", json={"on": True})
    assert resp.json()["switch"] == {"on": True, "switchable": True, "restart_needed": False}

    actions = (
        (
            await db_session.execute(
                select(AuditEvent.action)
                .where(AuditEvent.target_id == "fixture")
                .order_by(AuditEvent.occurred_at)
            )
        )
        .scalars()
        .all()
    )
    assert sorted(actions) == ["plugin.switched_off", "plugin.switched_on"]


async def test_built_ins_cannot_be_switched(world: World) -> None:
    built_in = next(s for s in loader.all_statuses() if s.distribution == "sane-core")
    row = await _row(world.root, built_in.plugin_id)
    assert row["switch"]["switchable"] is False
    resp = await world.root.put(f"{PLUGINS}/{built_in.plugin_id}", json={"on": False})
    assert resp.status_code == 409
    assert "built_in" in resp.text


async def test_unknown_plugin_is_404(world: World) -> None:
    resp = await world.root.put(f"{PLUGINS}/no-such-plugin", json={"on": False})
    assert resp.status_code == 404


# -- restart ----------------------------------------------------------------------


@pytest.fixture
def restart_on(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Turn APP_RESTART_ENABLED on and catch the self-stop instead of doing it."""
    monkeypatch.setenv("APP_RESTART_ENABLED", "true")
    get_settings.cache_clear()
    stops: list[float] = []
    monkeypatch.setattr(restart, "schedule_stop", lambda delay=1.0: stops.append(delay))
    yield stops
    get_settings.cache_clear()


async def test_restart_is_off_by_default(world: World) -> None:
    assert (await world.ada.post(RESTART)).status_code == 403
    status = (await world.root.get(RESTART)).json()
    assert status["enabled"] is False
    resp = await world.root.post(RESTART)
    assert resp.status_code == 409
    assert "restart_off" in resp.text


async def test_restart_records_and_stops(
    world: World, db_session: AsyncSession, restart_on: list[float]
) -> None:
    assert (await world.root.get(RESTART)).json()["enabled"] is True
    resp = await world.root.post(RESTART)
    assert resp.status_code == 202, resp.text
    assert restart_on == [restart.STOP_DELAY_SECONDS]

    rows = (await db_session.execute(select(RestartRequest))).scalars().all()
    assert len(rows) == 1
    assert rows[0].requested_by_id == world.root_id
    action = (
        await db_session.execute(
            select(AuditEvent.action).where(AuditEvent.action == "app.restart_requested")
        )
    ).scalar_one()
    assert action == "app.restart_requested"

    # A worker that started before the request restarts; one started after doesn't.
    before = datetime.now(UTC) - timedelta(hours=1)
    after = datetime.now(UTC) + timedelta(hours=1)
    assert await restart.restart_due(db_session, started_at=before) is True
    assert await restart.restart_due(db_session, started_at=after) is False


async def test_restart_due_with_no_requests(db_session: AsyncSession) -> None:
    assert await restart.restart_due(db_session) is False


def test_worker_gets_the_restart_check_only_when_on(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    assert CORE_NAMESPACE not in core_blueprints() or not any(
        name.endswith(restart.RESTART_CHECK_TASK)
        for name in core_blueprints()[CORE_NAMESPACE].tasks
    )
    monkeypatch.setenv("APP_RESTART_ENABLED", "true")
    get_settings.cache_clear()
    try:
        tasks = core_blueprints()[CORE_NAMESPACE].tasks
        assert restart.RESTART_CHECK_TASK in tasks
    finally:
        get_settings.cache_clear()
