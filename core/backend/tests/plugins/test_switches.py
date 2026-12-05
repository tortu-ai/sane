"""Plugin switches: skipped at boot, routes and jobs stop at once, built-ins exempt."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.plugins import loader, registry, switches
from sane_core.plugins.loader import PluginState, PluginStatus
from sane_core.plugins.router import switch_view
from sane_core.plugins.sockets import host
from tests.plugins.fixtures import (
    CORE_DIST,
    EXTERNAL_DIST,
    EXTERNAL_DIST_NAME,
    EXTERNAL_DIST_VERSION,
    FIXTURE_FANOUT,
    FakeEntryPoint,
    RouteBearingPlugin,
    write_pyproject,
)


@pytest.fixture(autouse=True)
def _fresh_switches() -> Iterator[None]:
    switches.reset_for_testing()
    yield
    switches.reset_for_testing()


def _load(eps, tmp_path: Path, *, off=(), api_router: APIRouter | None = None):
    loader.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    external = any(ep.dist is EXTERNAL_DIST for ep in eps)
    pins = {EXTERNAL_DIST_NAME: EXTERNAL_DIST_VERSION} if external else {}
    pyproject = write_pyproject(tmp_path, pins)
    return loader.load_plugins(
        api_router,
        entry_points_provider=lambda: list(eps),
        pyproject_path=pyproject,
        disabled=[],
        dist_version_lookup=lambda name: None,
        switched_off=list(off),
    )


# -- at boot ------------------------------------------------------------------


def test_switched_off_plugin_is_skipped_and_never_imported(tmp_path: Path) -> None:
    # Loading this entry point would fail; skipped, it is never loaded.
    ep = FakeEntryPoint(
        "fixture-routes", dist=EXTERNAL_DIST, load_exc=RuntimeError("imported anyway")
    )
    statuses = _load([ep], tmp_path, off=["fixture-routes"])
    assert statuses[0].state is PluginState.SKIPPED
    assert statuses[0].reason == "switched_off"
    assert registry.get("fixture-routes") is None


def test_built_in_ignores_a_stray_switch(tmp_path: Path) -> None:
    ep = FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=CORE_DIST)
    statuses = _load([ep], tmp_path, off=["fixture-routes"])
    assert statuses[0].state is PluginState.LOADED


def test_loader_reads_switches_from_the_database_when_not_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def fake_read(url: str) -> frozenset[str]:
        seen.append(url)
        return frozenset({"fixture-routes"})

    monkeypatch.setattr(switches, "switched_off_ids_sync", fake_read)
    loader.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    pyproject = write_pyproject(tmp_path, {EXTERNAL_DIST_NAME: EXTERNAL_DIST_VERSION})
    statuses = loader.load_plugins(
        None,
        entry_points_provider=lambda: [
            FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=EXTERNAL_DIST)
        ],
        pyproject_path=pyproject,
        disabled=[],
        dist_version_lookup=lambda name: None,
    )
    assert seen, "the loader read the switches"
    assert statuses[0].reason == "switched_off"


# -- at once: routes ----------------------------------------------------------


async def _get_ok(api_router: APIRouter) -> tuple[int, dict]:
    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/v1/plugins/fixture-routes/ok")
    return resp.status_code, resp.json()


async def test_routes_answer_plugin_off_at_once_and_come_back(tmp_path: Path) -> None:
    api_router = APIRouter()
    _load(
        [FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=EXTERNAL_DIST)],
        tmp_path,
        api_router=api_router,
    )
    switches.reset_for_testing(off=frozenset())
    assert (await _get_ok(api_router))[0] == 200

    switches.reset_for_testing(off=frozenset({"fixture-routes"}))
    code, body = await _get_ok(api_router)
    assert code == 404
    assert body["detail"].startswith("plugin_off")

    switches.reset_for_testing(off=frozenset())
    assert (await _get_ok(api_router))[0] == 200


async def test_built_in_routes_ignore_the_switch(tmp_path: Path) -> None:
    api_router = APIRouter()
    _load(
        [FakeEntryPoint("fixture-routes", RouteBearingPlugin, dist=CORE_DIST)],
        tmp_path,
        api_router=api_router,
    )
    switches.reset_for_testing(off=frozenset({"fixture-routes"}))
    assert (await _get_ok(api_router))[0] == 200


# -- at once: jobs --------------------------------------------------------------


async def test_async_job_does_nothing_while_off() -> None:
    calls: list[int] = []

    async def job(n: int) -> int:
        calls.append(n)
        return n

    guarded = switches.guard_task("fixture-routes", job)
    switches.reset_for_testing(off=frozenset({"fixture-routes"}))
    assert await guarded(1) is None
    switches.reset_for_testing(off=frozenset())
    assert await guarded(2) == 2
    assert calls == [2]


def test_sync_job_does_nothing_while_off() -> None:
    calls: list[int] = []

    def job(n: int) -> int:
        calls.append(n)
        return n

    guarded = switches.guard_task("fixture-routes", job)
    switches.reset_for_testing(off=frozenset({"fixture-routes"}))
    assert guarded(1) is None
    switches.reset_for_testing(off=frozenset())
    assert guarded(2) == 2
    assert calls == [2]


def test_guarding_twice_wraps_once() -> None:
    async def job() -> None:
        return None

    once = switches.guard_task("x", job)
    assert switches.guard_task("x", once) is once


# -- what the screens show -----------------------------------------------------


def _status(state: PluginState, *, dist: str = EXTERNAL_DIST_NAME, reason=None) -> PluginStatus:
    return PluginStatus(plugin_id="p", distribution=dist, state=state, reason=reason)


@pytest.mark.parametrize(
    ("state", "reason", "off", "on", "restart"),
    [
        (PluginState.LOADED, None, set(), True, False),
        (PluginState.LOADED, None, {"p"}, False, True),  # code stays loaded until restart
        (PluginState.SKIPPED, "switched_off", {"p"}, False, False),
        (PluginState.SKIPPED, "switched_off", set(), True, True),  # loads after restart
        (PluginState.SKIPPED, "not_pinned", set(), True, False),
    ],
)
def test_switch_view(state, reason, off, on, restart) -> None:
    view = switch_view(_status(state, reason=reason), frozenset(off))
    assert (view.on, view.switchable, view.restart_needed) == (on, True, restart)


def test_switch_view_built_in() -> None:
    view = switch_view(_status(PluginState.LOADED, dist="sane-core"), frozenset({"p"}))
    assert (view.on, view.switchable, view.restart_needed) == (True, False, False)


# -- the database ---------------------------------------------------------------


async def test_set_switch_then_read_it_back(db_session: AsyncSession) -> None:
    await switches.set_switch(db_session, plugin_id="maps", enabled=False, changed_by_id=None)
    await db_session.commit()
    assert await switches.switched_off_ids(db_session) == frozenset({"maps"})

    await switches.set_switch(db_session, plugin_id="maps", enabled=True, changed_by_id=None)
    await db_session.commit()
    assert await switches.switched_off_ids(db_session) == frozenset()


async def test_unreadable_switches_keep_the_last_answer(db_session: AsyncSession) -> None:
    switches.reset_for_testing(off=frozenset({"maps"}))
    switches.forget_cache()

    class Broken:
        async def execute(self, *_a, **_k):
            raise RuntimeError("down")

    assert await switches.switched_off_ids(Broken()) == frozenset({"maps"})  # type: ignore[arg-type]


def test_sync_read_without_a_database_answers_empty() -> None:
    url = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none"
    assert switches.switched_off_ids_sync(url) == frozenset()
