"""The tenant isolation suite: two groups and the people around them.

Everything in this folder is marked ``isolation`` (CI runs ``pytest -m
isolation`` as its own job, "Tenant isolation"), so a cross-group leak fails a
small, named job instead of hiding in the full suite.

The world, built straight through the service layer (no password hashing, so
it is quick to make per test):

* **alpha** (group A): ``ada`` is its admin. ``ivy`` holds an open invite.
  Rows that must stay hidden: ``frank`` was removed, ``gina``'s invite was
  revoked, ``henry``'s join request was declined.
* **bravo** (group B): ``bob`` is its admin and ``carol`` a member. ``dave``
  has asked to join (pending), ``erin`` holds an open invite, ``kate`` was
  removed, and ``liam`` is an approved member whose account is soft-deleted
  (his old session token is kept to show it no longer works).

Every probe acts against bravo from outside it and checks three things: the
request is refused, nothing of bravo's shows in the answer, and bravo's rows
are exactly as they were.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.audit.models import AuditEvent
from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import Session, User
from sane_core.auth.service import create_session, create_user
from sane_core.config import get_settings
from sane_core.database import get_db
from sane_core.main import create_app
from sane_core.security import reset_rate_limits
from sane_core.service_keys import ServiceKeyOwner, issue_service_key
from sane_core.service_keys.models import ServiceKey, ServiceKeyOwnerKind
from sane_core.tenancy import (
    Invite,
    Membership,
    Tenant,
    accept_invite,
    create_group,
    create_invite,
    remove_member,
    revoke_invite,
)
from sane_core.tenancy.groups import decline_join_request, request_to_join

HERE = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark every test in this folder ``isolation``, so none can drop out of the job."""
    for item in items:
        if HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.isolation)


# -- the world -------------------------------------------------------------------


@dataclass
class World:
    alpha: Tenant
    bravo: Tenant
    users: dict[str, User]
    tokens: dict[str, str]  # session tokens by user name
    bravo_invite: Invite
    bravo_invite_token: str
    alpha_revoked_invite: Invite
    alpha_key: str  # a service key owned by alpha
    bravo_key: ServiceKey  # a service key owned by bravo
    maker: async_sessionmaker[AsyncSession]

    def uid(self, name: str) -> str:
        return self.users[name].id

    def email(self, name: str) -> str:
        return self.users[name].email

    def bravo_markers(self) -> set[str]:
        """Strings that identify bravo's rows; none may reach an outsider."""
        names = ("bob", "carol", "dave", "erin", "kate", "liam")
        return {
            self.bravo.id,
            self.bravo.slug,
            self.bravo.display_name or "",
            self.bravo_invite.id,
            self.bravo_key.id,
            self.bravo_key.name,
            self.bravo_key.prefix,
            *(self.uid(n) for n in names if n in self.users),
            *(f"{n}@example.com" for n in names),
        }

    def alpha_hidden_markers(self) -> set[str]:
        """alpha's removed, revoked and declined rows: hidden even from alpha."""
        return {
            self.uid("frank"),
            self.email("frank"),
            self.email("gina"),
            self.alpha_revoked_invite.id,
            self.uid("henry"),
            self.email("henry"),
        }

    async def snapshot(self, tenant_id: str) -> dict[str, Any]:
        """Everything a group owns, to compare before and after a probe."""
        async with self.maker() as db:
            group = await db.get(Tenant, tenant_id)
            members = await db.execute(
                select(Membership.user_id, Membership.role_key, Membership.status)
                .where(Membership.tenant_id == tenant_id)
                .order_by(Membership.user_id)
            )
            invites = await db.execute(
                select(
                    Invite.id,
                    Invite.email,
                    Invite.role_key,
                    Invite.accepted_at,
                    Invite.revoked_at,
                )
                .where(Invite.tenant_id == tenant_id)
                .order_by(Invite.id)
            )
            keys = await db.execute(
                select(ServiceKey.id, ServiceKey.name, ServiceKey.revoked_at)
                .where(
                    ServiceKey.owner_kind == ServiceKeyOwnerKind.GROUP,
                    ServiceKey.owner_id == tenant_id,
                )
                .order_by(ServiceKey.id)
            )
            audits = await db.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.tenant_id == tenant_id)
            )
            return {
                "group": (group.slug, group.display_name) if group else None,
                "members": [tuple(r) for r in members.all()],
                "invites": [tuple(r) for r in invites.all()],
                "service_keys": [tuple(r) for r in keys.all()],
                "audit_rows": audits.scalar_one(),
            }

    async def active_group(self, name: str) -> str | None:
        """The active group of *name*'s session, read from the database."""
        async with self.maker() as db:
            result = await db.execute(
                select(Session.active_tenant_id).where(Session.user_id == self.uid(name))
            )
            return result.scalar_one_or_none()


async def _member(
    db: AsyncSession, group: Tenant, owner: User, user: User, role: str = "member"
) -> None:
    issued = await create_invite(
        db, tenant_id=group.id, email=user.email, role_key=role, invited_by=owner
    )
    await accept_invite(db, raw_token=issued.raw_token, user=user)


async def build_world(maker: async_sessionmaker[AsyncSession]) -> World:
    names = (
        "ada",
        "frank",
        "gina",
        "henry",
        "bob",
        "carol",
        "dave",
        "erin",
        "kate",
        "liam",
    )
    async with maker() as db:
        users = {n: await create_user(db, email=f"{n}@example.com") for n in names}
        tokens = {}
        for n in ("ada", "bob", "carol", "dave", "kate", "liam", "frank"):
            _, tokens[n] = await create_session(db, user=users[n])

        alpha = await create_group(db, owner=users["ada"], slug="alpha", display_name="Alpha")
        await _member(db, alpha, users["ada"], users["frank"])
        await remove_member(db, tenant_id=alpha.id, user_id=users["frank"].id)
        revoked = await create_invite(
            db,
            tenant_id=alpha.id,
            email="gina@example.com",
            role_key="member",
            invited_by=users["ada"],
        )
        await revoke_invite(db, tenant_id=alpha.id, invite_id=revoked.invite.id)
        await request_to_join(db, user=users["henry"], tenant_id=alpha.id)
        await decline_join_request(
            db, tenant_id=alpha.id, user_id=users["henry"].id, declined_by=users["ada"]
        )
        await create_invite(
            db,
            tenant_id=alpha.id,
            email="ivy@example.com",
            role_key="member",
            invited_by=users["ada"],
        )

        bravo = await create_group(db, owner=users["bob"], slug="bravo", display_name="Bravo")
        await _member(db, bravo, users["bob"], users["carol"])
        await _member(db, bravo, users["bob"], users["kate"], role="admin")
        await remove_member(db, tenant_id=bravo.id, user_id=users["kate"].id)
        await _member(db, bravo, users["bob"], users["liam"], role="admin")
        await request_to_join(db, user=users["dave"], tenant_id=bravo.id)
        bravo_invite = await create_invite(
            db,
            tenant_id=bravo.id,
            email="erin@example.com",
            role_key="admin",
            invited_by=users["bob"],
        )
        # liam's account is soft-deleted but his session row is left in place,
        # to show the backstop (a deleted user's token never authenticates).
        users["liam"].deleted_at = datetime.now(UTC)

        alpha_key = await issue_service_key(
            db,
            owner=ServiceKeyOwner.group(alpha.id),
            name="alpha sync",
            permissions=["group.view", "members.view", "members.manage", "members.invite"],
        )
        bravo_key = await issue_service_key(
            db,
            owner=ServiceKeyOwner.group(bravo.id),
            name="bravo deploy",
            permissions=["group.view"],
        )
        await db.commit()

    return World(
        alpha=alpha,
        bravo=bravo,
        users=users,
        tokens=tokens,
        bravo_invite=bravo_invite.invite,
        bravo_invite_token=bravo_invite.raw_token,
        alpha_revoked_invite=revoked.invite,
        alpha_key=alpha_key.raw_key,
        bravo_key=bravo_key.key,
        maker=maker,
    )


# -- the app, with and without the tenancy firewall ----------------------------

#: How the app runs: plain (tenancy off, the default) or behind the firewall,
#: fail-closed, with only sign-in and the groups API exempt.
APP_MODES = ("plain", "firewall")


@pytest.fixture
async def world(db_engine) -> World:
    maker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    return await build_world(maker)


MakeApp = Callable[[str], Any]


@pytest.fixture
def make_app(world: World, monkeypatch: pytest.MonkeyPatch) -> MakeApp:
    """``make_app(mode)`` -> the Sane app, its database pointed at the world."""

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with world.maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    def _make(mode: str):
        if mode == "firewall":
            monkeypatch.setenv("TENANCY_SCOPED_PREFIXES", "")
            monkeypatch.setenv("TENANCY_EXEMPT_PREFIXES", "/api/v1/auth,/api/v1/groups")
            monkeypatch.setattr(
                "sane_core.tenancy.middleware.get_sessionmaker", lambda: world.maker
            )
        get_settings.cache_clear()
        app = create_app(enable_tenancy=mode == "firewall")
        app.dependency_overrides[get_db] = _get_test_db
        return app

    return _make


@pytest.fixture
async def as_actor(world: World) -> AsyncGenerator[Callable[[Any, str | None], AsyncClient], None]:
    """``as_actor(app, name)`` -> a client signed in as *name*.

    ``name`` may also be ``"alpha-key"`` (alpha's service key, no session) or
    ``None`` (nobody).
    """
    clients: list[AsyncClient] = []

    def _client(app, name: str | None) -> AsyncClient:
        cookies = {}
        headers = {}
        if name == "alpha-key":
            headers["Authorization"] = f"Bearer {world.alpha_key}"
        elif name is not None:
            cookies[SESSION_COOKIE_NAME] = world.tokens[name]
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies=cookies,
            headers=headers,
        )
        clients.append(client)
        return client

    yield _client
    for client in clients:
        await client.aclose()


async def send(
    client: AsyncClient,
    method: str,
    url: str,
    *,
    json: Any = None,
    headers: dict[str, str] | None = None,
) -> Response:
    """One request with fresh rate-limit counters (probes repeat calls a lot)."""
    reset_rate_limits()
    return await client.request(method, url, json=json, headers=headers)


def leaked(response: Response, markers: set[str], *, sent: str = "") -> set[str]:
    """Which *markers* show in *response*, ignoring what the request itself sent."""
    body = response.text
    return {m for m in markers if m and m in body and m not in sent}


#: Headers a caller might use to pick a group, pose as someone, or pass as a
#: trusted address. None of them may change what a session user can reach.
def spoof_headers(world: World) -> dict[str, dict[str, str]]:
    return {
        "plain": {},
        "x-sane-group-own": {"X-Sane-Group": world.alpha.id},
        "x-sane-group-target": {"X-Sane-Group": world.bravo.id},
        "tenant-and-user-headers": {
            "X-Tenant-Id": world.bravo.id,
            "X-User-Id": world.uid("bob"),
            "X-User-Email": "bob@example.com",
        },
        "forwarded-for": {
            "X-Forwarded-For": "127.0.0.1",
            "X-Real-IP": "127.0.0.1",
            "Forwarded": "for=127.0.0.1",
        },
    }
