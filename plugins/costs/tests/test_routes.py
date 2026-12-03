"""The plugin loads through Sane's real plugin host and serves its route to service keys."""

from __future__ import annotations

import importlib
import importlib.metadata
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from sane_core.access import get_access_registry, reset_access_registry
from sane_core.auth.deps import get_current_user
from sane_core.config import get_settings
from sane_core.database import get_db
from sane_core.errors import register_exception_handlers
from sane_core.plugins import loader
from sane_core.service_keys import (
    ServiceKeyOwner,
    issue_service_key,
    list_service_keys,
    revoke_service_key,
)
from sane_core.tenancy.models import Tenant
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import sane_plugin_costs.plugin as plugin_module
from sane_plugin_costs import COSTS_READ, load_declared_costs
from sane_plugin_costs.plugin import CostsPlugin
from tests.helpers import write_pyproject

URL = "/api/v1/plugins/costs"
HELM = ServiceKeyOwner.app("helm")


def _costs_entry_points() -> list:
    return [
        ep
        for ep in importlib.metadata.entry_points(group=loader.ENTRY_POINT_GROUP)
        if ep.name == "costs"
    ]


@pytest.fixture
def host() -> Iterator[None]:
    loader.reset_for_testing()
    yield
    loader.reset_for_testing()


def _app(
    pyproject: Path,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
    *,
    disabled: list[str] | None = None,
    entry_points=_costs_entry_points,
) -> tuple[FastAPI, list[loader.PluginStatus]]:
    api = APIRouter()
    statuses = loader.load_plugins(
        api,
        entry_points_provider=entry_points,
        pyproject_path=pyproject,
        disabled=disabled or [],
    )
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(api, prefix="/api/v1")
    if sessionmaker is not None:

        async def _db() -> AsyncIterator[AsyncSession]:
            async with sessionmaker() as session:
                try:
                    yield session
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise

        app.dependency_overrides[get_db] = _db
    return app, statuses


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client(tmp_path, host, sessionmaker) -> AsyncIterator[httpx.AsyncClient]:
    pyproject = write_pyproject(tmp_path)
    load_declared_costs(pyproject)
    app, _ = _app(pyproject, sessionmaker)
    async with _client(app) as c:
        yield c


async def _key(sessionmaker, owner=HELM, permissions=(COSTS_READ,)) -> str:
    async with sessionmaker() as session:
        issued = await issue_service_key(
            session, owner=owner, name="Helm costs", permissions=permissions
        )
        await session.commit()
        return issued.raw_key


def _bearer(raw_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw_key}"}


# -- loading -------------------------------------------------------------------


def test_loads_when_pinned_and_fills_no_socket(tmp_path, host) -> None:
    _, statuses = _app(write_pyproject(tmp_path))
    [status] = statuses
    assert status.state is loader.PluginState.LOADED
    assert status.manifest is not None
    assert status.manifest.id == "costs"
    assert status.manifest.fulfills == []
    assert get_access_registry().has_permission(COSTS_READ)


def test_skipped_when_not_pinned(tmp_path, host) -> None:
    _, statuses = _app(write_pyproject(tmp_path, pinned=False))
    assert statuses[0].state is loader.PluginState.SKIPPED
    assert statuses[0].reason == "not_pinned"


async def test_switched_off_has_no_routes(tmp_path, host, sessionmaker) -> None:
    app, statuses = _app(write_pyproject(tmp_path), sessionmaker, disabled=["costs"])
    assert statuses[0].state is loader.PluginState.SKIPPED
    assert statuses[0].reason == "disabled"
    raw = await _key(sessionmaker)
    async with _client(app) as c:
        assert (await c.get(URL, headers=_bearer(raw))).status_code == 404


async def test_a_bad_declaration_fails_the_plugin_at_load(tmp_path, host, monkeypatch) -> None:
    bad = write_pyproject(
        tmp_path,
        costs='[[tool.sane.costs.fixed]]\nname = "Db"\nprovider = "Neon"\n'
        'amount = -5\ncurrency = "USD"\nperiod = "monthly"\n',
    )
    monkeypatch.setenv("SANE_PYPROJECT_PATH", str(bad))
    get_settings.cache_clear()

    class _ReloadingEntryPoint:
        """The real entry point, but importing the plugin module afresh (as at boot)."""

        name = "costs"
        dist = SimpleNamespace(name="sane-plugin-costs", version="0.1.0")

        def load(self) -> type:
            return importlib.reload(plugin_module).CostsPlugin

    try:
        app, statuses = _app(bad, entry_points=lambda: [_ReloadingEntryPoint()])
        [status] = statuses
        assert status.state is loader.PluginState.FAILED
        assert "CostsDeclarationError" in status.error
        assert "fixed.0.amount: Input should be greater than or equal to 0" in status.error
        async with _client(app) as c:
            assert (await c.get(URL)).status_code == 404
    finally:
        monkeypatch.delenv("SANE_PYPROJECT_PATH")
        get_settings.cache_clear()
        importlib.reload(plugin_module)


async def test_lifecycle_hooks() -> None:
    plugin = CostsPlugin()
    await plugin.initialize()
    await plugin.shutdown()


# -- the route -------------------------------------------------------------------


async def test_an_app_key_with_costs_read_gets_the_costs(client, sessionmaker) -> None:
    raw = await _key(sessionmaker)
    response = await client.get(URL, headers=_bearer(raw))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["monthly_totals"] == {"EUR": "4.51", "USD": "19.87"}
    assert body["fixed"] == [
        {
            "name": "Database",
            "provider": "Neon",
            "amount": "19",
            "currency": "USD",
            "period": "monthly",
            "monthly_amount": "19.00",
            "note": None,
            "billing_url": "https://console.neon.tech/app/billing",
        },
        {
            "name": "Domain",
            "provider": "Cloudflare",
            "amount": "10.44",
            "currency": "USD",
            "period": "yearly",
            "monthly_amount": "0.87",
            "note": "bugout.report",
            "billing_url": None,
        },
        {
            "name": "Server",
            "provider": "Hetzner",
            "amount": "4.51",
            "currency": "EUR",
            "period": "monthly",
            "monthly_amount": "4.51",
            "note": None,
            "billing_url": None,
        },
    ]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer "},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer sane_0123456789ab_nope"},
        {"Cookie": "sane_session=whatever"},
    ],
)
async def test_no_valid_key_is_a_401(client, headers) -> None:
    response = await client.get(URL, headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "service_key_invalid"


async def test_a_signed_in_session_is_not_enough(tmp_path, host, sessionmaker) -> None:
    pyproject = write_pyproject(tmp_path)
    app, _ = _app(pyproject, sessionmaker)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="user-1")
    async with _client(app) as c:
        assert (await c.get(URL)).status_code == 401


async def test_a_key_without_costs_read_is_a_403(client, sessionmaker) -> None:
    raw = await _key(sessionmaker, permissions=("group.view",))
    response = await client.get(URL, headers=_bearer(raw))
    assert response.status_code == 403
    assert "costs.read" in response.json()["message"]


async def test_a_groups_key_is_a_403(client, sessionmaker) -> None:
    async with sessionmaker() as session:
        group = Tenant(slug="family")
        session.add(group)
        await session.commit()
        group_id = group.id
    raw = await _key(sessionmaker, owner=ServiceKeyOwner.group(group_id))
    response = await client.get(URL, headers=_bearer(raw))
    assert response.status_code == 403
    assert "app-owned service key" in response.json()["message"]


async def test_a_revoked_key_is_a_401(client, sessionmaker) -> None:
    raw = await _key(sessionmaker)
    async with sessionmaker() as session:
        [key] = await list_service_keys(session, owner=HELM)
        await revoke_service_key(session, owner=HELM, key_id=key.id)
        await session.commit()
    assert (await client.get(URL, headers=_bearer(raw))).status_code == 401


async def test_still_works_when_the_app_replaces_its_access_registry(client, sessionmaker) -> None:
    raw = await _key(sessionmaker)
    reset_access_registry()
    assert not get_access_registry().has_permission(COSTS_READ)
    response = await client.get(URL, headers=_bearer(raw))
    assert response.status_code == 200
    assert get_access_registry().has_permission(COSTS_READ)


async def test_no_declared_costs(tmp_path, host, sessionmaker) -> None:
    pyproject = write_pyproject(tmp_path, costs="")
    load_declared_costs(pyproject)
    app, _ = _app(pyproject, sessionmaker)
    raw = await _key(sessionmaker)
    async with _client(app) as c:
        response = await c.get(URL, headers=_bearer(raw))
    assert response.json() == {"fixed": [], "monthly_totals": {}}
