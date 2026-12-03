"""C1 regression: in session mode the tenant comes from the server, not headers.

Before the fix, ``session_principal_source`` read the tenant from a client
``X-Tenant-Id`` header, so any signed-in user could send ``X-Tenant-Id: victim``
plus ``X-Active-Persona: <victim persona>`` and act inside the victim's tenant.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.service import create_session, create_user
from sane_core.tenancy import Persona, TenancyMiddleware, session_principal_source

from .conftest import SCOPED_PREFIX, _build_scoped_router


async def _signed_in(maker) -> tuple[str, str]:
    """Create a user + session; return (user_id, raw session token)."""
    async with maker() as session:
        user = await create_user(session, email="mallory@example.com", password="x" * 12)
        _, token = await create_session(session, user=user)
        # The user's own tenant is their user id: give them one persona there,
        # plus an inactive one.
        session.add_all(
            [
                Persona(
                    persona_id="mallory",
                    tenant_id=user.id,
                    display_name="mallory",
                    provenance="primary",
                ),
                Persona(
                    persona_id="mallory-old",
                    tenant_id=user.id,
                    display_name="mallory old",
                    provenance="primary",
                    active=False,
                ),
            ]
        )
        await session.commit()
        return user.id, token


def _client(maker, token: str, headers: dict[str, str], **source_kwargs) -> AsyncClient:
    app = FastAPI()
    app.add_middleware(
        TenancyMiddleware,
        principal_source=session_principal_source(**source_kwargs),
        active_persona_header="X-Active-Persona",
        scoped_prefixes=(SCOPED_PREFIX,),
        sessionmaker_provider=lambda: maker,
    )
    app.include_router(_build_scoped_router())
    app.state.sessionmaker = maker
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
        cookies={SESSION_COOKIE_NAME: token},
    )


@pytest.mark.isolation
async def test_tenant_header_cannot_borrow_foreign_persona(tenancy_sessionmaker):
    """A signed-in user claiming another tenant by header is refused."""
    _, token = await _signed_in(tenancy_sessionmaker)
    client = _client(
        tenancy_sessionmaker,
        token,
        {"X-Tenant-Id": "ada", "X-Active-Persona": "ada-lovelace"},
    )
    resp = await client.get(f"{SCOPED_PREFIX}/things")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"


@pytest.mark.isolation
async def test_tenant_comes_from_session_user(tenancy_sessionmaker):
    """The user's own persona works, and the header tenant is ignored."""
    user_id, token = await _signed_in(tenancy_sessionmaker)
    client = _client(
        tenancy_sessionmaker,
        token,
        {"X-Tenant-Id": "ada", "X-Active-Persona": "mallory"},
    )
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == user_id
    assert resp.json()["persona_id"] == "mallory"


@pytest.mark.isolation
async def test_default_tenant_is_server_side(tenancy_sessionmaker):
    """With default_tenant set, every user is in that tenant, header or not."""
    _, token = await _signed_in(tenancy_sessionmaker)
    client = _client(
        tenancy_sessionmaker,
        token,
        {"X-Tenant-Id": "ada", "X-Active-Persona": "acme-user"},
        default_tenant="acme",
    )
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == "acme"
    borrow = await client.get(
        f"{SCOPED_PREFIX}/whoami", headers={"X-Active-Persona": "ada-lovelace"}
    )
    await client.aclose()
    assert borrow.status_code == 403


@pytest.mark.isolation
async def test_inactive_persona_refused(tenancy_sessionmaker):
    """A deactivated persona can't be activated by header."""
    _, token = await _signed_in(tenancy_sessionmaker)
    client = _client(tenancy_sessionmaker, token, {"X-Active-Persona": "mallory-old"})
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"
