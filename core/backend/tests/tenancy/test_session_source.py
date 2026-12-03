"""In session mode the group comes from the server, never from headers.

C1 regression: before the fix, ``session_principal_source`` read the tenant
from a client ``X-Tenant-Id`` header, so any signed-in user could send
``X-Tenant-Id: victim`` plus ``X-Active-Persona: <victim persona>`` and act
inside the victim's tenant.

The group is the session's active group (if the user is still an approved
member), else the user's only group; otherwise scoped routes answer
``group_required``.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import User
from sane_core.auth.service import create_session, create_user, get_session_by_token
from sane_core.tenancy import (
    Membership,
    MembershipStatus,
    Persona,
    TenancyMiddleware,
    create_group,
    remove_member,
    session_principal_source,
    set_active_group,
)

from .conftest import SCOPED_PREFIX, _build_scoped_router


async def _signed_in(maker) -> tuple[str, str, str]:
    """Create a user in one group with a session; return (user_id, token, group_id)."""
    async with maker() as session:
        user = await create_user(session, email="mallory@example.com", password="x" * 12)
        _, token = await create_session(session, user=user)
        group = await create_group(session, owner=user, slug="mallory-team")
        # One persona in the user's group, plus an inactive one.
        session.add_all(
            [
                Persona(
                    persona_id="mallory",
                    tenant_id=group.id,
                    display_name="mallory",
                    provenance="primary",
                ),
                Persona(
                    persona_id="mallory-old",
                    tenant_id=group.id,
                    display_name="mallory old",
                    provenance="primary",
                    active=False,
                ),
            ]
        )
        await session.commit()
        return user.id, token, group.id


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
    _, token, _ = await _signed_in(tenancy_sessionmaker)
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
    _, token, group_id = await _signed_in(tenancy_sessionmaker)
    client = _client(
        tenancy_sessionmaker,
        token,
        {"X-Tenant-Id": "ada", "X-Active-Persona": "mallory"},
    )
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == group_id
    assert resp.json()["persona_id"] == "mallory"


@pytest.mark.isolation
async def test_default_tenant_is_server_side(tenancy_sessionmaker):
    """With default_tenant set, every user is in that tenant, header or not."""
    _, token, _ = await _signed_in(tenancy_sessionmaker)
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
    _, token, _ = await _signed_in(tenancy_sessionmaker)
    client = _client(tenancy_sessionmaker, token, {"X-Active-Persona": "mallory-old"})
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"


async def _second_group(maker, user_id: str) -> str:
    """Put the user in a second group with its own persona; return its id."""
    async with maker() as session:
        user = await session.get(User, user_id)
        group = await create_group(session, owner=user, slug="mallory-two")
        session.add(
            Persona(
                persona_id="mallory-two",
                tenant_id=group.id,
                display_name="mallory two",
                provenance="primary",
            )
        )
        await session.commit()
        return group.id


@pytest.mark.isolation
async def test_two_groups_and_none_picked_needs_a_group(tenancy_sessionmaker):
    user_id, token, _ = await _signed_in(tenancy_sessionmaker)
    await _second_group(tenancy_sessionmaker, user_id)
    client = _client(tenancy_sessionmaker, token, {"X-Active-Persona": "mallory"})
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    assert resp.status_code == 403
    assert resp.json()["error"] == "group_required"


@pytest.mark.isolation
async def test_active_group_picks_between_groups(tenancy_sessionmaker):
    user_id, token, _ = await _signed_in(tenancy_sessionmaker)
    second = await _second_group(tenancy_sessionmaker, user_id)
    async with tenancy_sessionmaker() as session:
        db_session = await get_session_by_token(session, token)
        await set_active_group(
            session, db_session=db_session, user=db_session.user, tenant_id=second
        )
        await session.commit()
    client = _client(tenancy_sessionmaker, token, {"X-Active-Persona": "mallory-two"})
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    # The other group's persona is now a foreign borrow.
    other = await client.get(f"{SCOPED_PREFIX}/whoami", headers={"X-Active-Persona": "mallory"})
    await client.aclose()
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == second
    assert other.status_code == 403
    assert other.json()["error"] == "persona_forbidden"


@pytest.mark.isolation
async def test_removed_member_loses_the_active_group(tenancy_sessionmaker):
    """Removal takes effect on the next request, even with the group active."""
    user_id, token, group_id = await _signed_in(tenancy_sessionmaker)
    second = await _second_group(tenancy_sessionmaker, user_id)
    async with tenancy_sessionmaker() as session:
        db_session = await get_session_by_token(session, token)
        await set_active_group(
            session, db_session=db_session, user=db_session.user, tenant_id=group_id
        )
        # Someone else becomes admin so mallory can be removed.
        other = await create_user(session, email="trent@example.com", password="x" * 12)
        session.add(
            Membership(
                user_id=other.id,
                tenant_id=group_id,
                role_key="admin",
                status=MembershipStatus.APPROVED,
            )
        )
        await session.flush()
        await remove_member(session, tenant_id=group_id, user_id=user_id)
        await session.commit()
    client = _client(tenancy_sessionmaker, token, {"X-Active-Persona": "mallory"})
    resp = await client.get(f"{SCOPED_PREFIX}/whoami")
    await client.aclose()
    # Only the second group is left, and "mallory" isn't in it.
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_forbidden"
    assert second


@pytest.mark.isolation
async def test_no_group_still_reaches_exempt_routes(tenancy_sessionmaker):
    async with tenancy_sessionmaker() as session:
        user = await create_user(session, email="newbie@example.com", password="x" * 12)
        _, token = await create_session(session, user=user)
        await session.commit()
    app = FastAPI()
    app.add_middleware(
        TenancyMiddleware,
        principal_source=session_principal_source(),
        scoped_prefixes=(SCOPED_PREFIX,),
        exempt_prefixes=(f"{SCOPED_PREFIX}/open",),
        sessionmaker_provider=lambda: tenancy_sessionmaker,
    )

    @app.get(f"{SCOPED_PREFIX}/open")
    async def open_route() -> dict:
        return {"ok": True}

    @app.get(f"{SCOPED_PREFIX}/closed")
    async def closed_route() -> dict:  # pragma: no cover - never reached
        return {"ok": True}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={SESSION_COOKIE_NAME: token},
    ) as client:
        assert (await client.get(f"{SCOPED_PREFIX}/open")).status_code == 200
        closed = await client.get(f"{SCOPED_PREFIX}/closed")
    assert closed.status_code == 403
    assert closed.json()["error"] == "group_required"
