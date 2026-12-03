"""Adversarial isolation tests (verifier #533).

These try to REFUTE the tenancy keystone's isolation guarantees rather than
demonstrate the happy path. Each test encodes a specific attack:

  * within-tenant cross-persona read leak (would catch a filter that only
    scoped ``tenant_id`` and forgot ``persona_id``);
  * null / empty persona in the scope leaking rows;
  * foreign-tenant persona borrow slipping past on a *data* route (not just
    ``/whoami``) or on an *exempt* route;
  * fail-closed gating when no scoped_prefixes are configured;
  * admin identity bypassing the tenant filter or the firewall.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from sane_core.tenancy import (
    Persona,
    Principal,
    TenancyMiddleware,
    TenantScope,
    header_shim_principal_source,
    scope_to_tenant,
)
from tests.tenancy.conftest import SCOPED_PREFIX, ScopedThing, _build_scoped_router

# ---------------------------------------------------------------------------
# Filter layer — scope_to_tenant must filter BOTH tenant_id AND persona_id
# ---------------------------------------------------------------------------


@pytest.mark.asvs("V8.2.2")
@pytest.mark.isolation
async def test_cross_persona_same_tenant_is_absent(seeded_session):
    """Two personas in the SAME tenant must not see each other's rows.

    This is the test that fails if scope_to_tenant ever drops the persona_id
    predicate and scopes on tenant_id alone. Both rows share tenant 'ada';
    only the row matching the *persona* may come back.
    """
    session = seeded_session
    session.add(
        Persona(persona_id="ada-alt", tenant_id="ada", display_name="alt", provenance="primary")
    )
    session.add(ScopedThing(tenant_id="ada", persona_id="ada-alt", name="ada-alt-thing"))
    await session.commit()

    primary = TenantScope(user_id="ada", tenant_id="ada", persona_id="ada-lovelace")
    result = await session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, primary))
    names = sorted(t.name for t in result.scalars().all())
    assert names == ["ada-thing"]  # NOT ada-alt-thing — persona_id is enforced

    alt = TenantScope(user_id="ada", tenant_id="ada", persona_id="ada-alt")
    result = await session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, alt))
    names = sorted(t.name for t in result.scalars().all())
    assert names == ["ada-alt-thing"]


@pytest.mark.isolation
@pytest.mark.parametrize("bad_persona", [None, ""])
async def test_null_or_empty_persona_returns_zero_rows(seeded_session, bad_persona):
    """A scope carrying no real persona narrows to zero rows, never leaks."""
    scope = TenantScope(user_id="ada", tenant_id="ada", persona_id=bad_persona)  # type: ignore[arg-type]
    result = await seeded_session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, scope))
    assert list(result.scalars().all()) == []


@pytest.mark.isolation
async def test_right_persona_wrong_tenant_is_absent(seeded_session):
    """persona_id right, tenant_id foreign → still zero rows (tenant enforced)."""
    scope = TenantScope(user_id="x", tenant_id="acme", persona_id="ada-lovelace")
    result = await seeded_session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, scope))
    assert list(result.scalars().all()) == []


# ---------------------------------------------------------------------------
# Firewall — the foreign-tenant borrow 403 must fire on EVERY scoped path
# ---------------------------------------------------------------------------


@pytest.mark.isolation
async def test_foreign_borrow_forbidden_on_data_route(client_factory):
    """Borrow is blocked on the /things DATA route, not only on /whoami."""
    client = client_factory(tenant="acme", user="acmeuser", persona="ada-lovelace")
    resp = await client.get(f"{SCOPED_PREFIX}/things")
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"


def _app_with(**mw_kwargs) -> tuple[FastAPI, async_sessionmaker]:
    """Build a fresh app + router around the given middleware kwargs."""
    app = FastAPI()
    app.add_middleware(TenancyMiddleware, **mw_kwargs)
    app.include_router(_build_scoped_router())
    return app


def _client(app, maker, headers) -> AsyncClient:
    app.state.sessionmaker = maker
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers)


@pytest.mark.isolation
async def test_exempt_path_still_forbids_foreign_borrow(tenancy_sessionmaker):
    """Spec D4: a foreign-tenant borrow is refused even on an EXEMPT path."""
    maker = tenancy_sessionmaker
    app = _app_with(
        principal_source=header_shim_principal_source(),
        active_persona_header="X-Active-Persona",
        scoped_prefixes=(SCOPED_PREFIX,),
        exempt_prefixes=(SCOPED_PREFIX,),  # whole scoped tree is exempt
        sessionmaker_provider=lambda: maker,
    )
    client = _client(
        app,
        maker,
        {
            "X-Tenant-Id": "acme",
            "X-User-Id": "acmeuser",
            "X-Active-Persona": "ada-lovelace",
        },
    )
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"


# ---------------------------------------------------------------------------
# Fail-closed: no scoped_prefixes configured → EVERYTHING gated
# ---------------------------------------------------------------------------


@pytest.mark.isolation
async def test_failclosed_gates_unlisted_path(tenancy_sessionmaker):
    """scoped_prefixes=None gates an arbitrary path with no principal (403)."""
    maker = tenancy_sessionmaker
    app = _app_with(
        principal_source=header_shim_principal_source(),  # no headers → principal None
        scoped_prefixes=None,
        sessionmaker_provider=lambda: maker,
    )
    client = _client(app, maker, {})  # send nothing
    resp = await client.get("/anything/at/all")
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_required"
    # OPTIONS preflight still passes straight through (not gated).
    opts = await client.options("/anything/at/all")
    await client.aclose()
    assert opts.status_code != 403


# ---------------------------------------------------------------------------
# Admin never bypasses tenant isolation
# ---------------------------------------------------------------------------


@pytest.mark.isolation
async def test_admin_flag_does_not_widen_filter(seeded_session):
    """is_sane_admin=True must NOT widen scope_to_tenant across tenants."""
    admin = TenantScope(
        user_id="root", tenant_id="ada", persona_id="ada-lovelace", is_sane_admin=True
    )
    result = await seeded_session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, admin))
    names = sorted(t.name for t in result.scalars().all())
    assert names == ["ada-thing"]  # admin sees ONLY its own tenant's row


@pytest.mark.isolation
async def test_admin_principal_still_blocked_on_foreign_borrow(tenancy_sessionmaker):
    """An is_sane_admin principal borrowing a foreign persona is still 403'd."""
    maker = tenancy_sessionmaker

    async def _admin_source(request, session) -> Principal:
        return Principal(user_id="root", tenant_id="acme", is_sane_admin=True)

    app = _app_with(
        principal_source=_admin_source,
        active_persona_header="X-Active-Persona",
        scoped_prefixes=(SCOPED_PREFIX,),
        sessionmaker_provider=lambda: maker,
    )
    client = _client(app, maker, {"X-Active-Persona": "ada-lovelace"})  # foreign persona
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"
