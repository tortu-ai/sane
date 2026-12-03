"""Multi-tenant isolation fixtures (build spec D7).

Promotes CF's ``isolation`` marker + mytheon's per-account ``client_factory``
dependency-override into one substrate harness:

  * A tiny ``ScopedThing`` model (built on ``TenantScopedMixin``) stands in for
    any app's tenant-scoped table.
  * Tenants/personas/user_active_persona + a couple of ScopedThing rows are
    seeded per test on the shared in-memory engine from the top-level conftest.
  * ``client_factory(tenant, persona, user)`` returns an ``AsyncClient`` bound to
    a fresh app whose ``TenancyMiddleware`` is driven by the header-shim
    principal source — the substrate analogue of CF's header-driven firewall
    tests — so a test can act as any (tenant, user) borrowing any persona.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from fastapi import APIRouter, FastAPI, Request
from httpx import ASGITransport, AsyncClient
from sqlalchemy import String, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, get_db
from sane_core.tenancy import (
    Persona,
    Principal,
    TenancyMiddleware,
    Tenant,
    TenantScopeDep,
    TenantScopedMixin,
    UserActivePersona,
    build_tenancy_admin_router,
    header_shim_principal_source,
    scope_to_tenant,
)
from sane_core.tenancy.models import _new_uuid

SCOPED_PREFIX = "/scoped"

# --- Admin account-switch (P4) fixture constants ---------------------------
ADMIN_PREFIX = "/tenancy"
ADMIN_USER = "root"
ADMIN_TENANT = "ada"  # the admin's REAL tenant (its real persona is seeded below)
ADMIN_PERSONA = "ada-lovelace"  # seeded by tenancy_sessionmaker
ADMIN_ALT_PERSONA = "ada-alt"  # a second persona in the admin's own tenant


class ScopedThing(Base, TenantScopedMixin):
    """A minimal tenant-scoped table used only by the isolation suite."""

    __tablename__ = "test_scoped_things"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


# Seed data — two tenants, one persona + one row each. Tenant ids are kept
# short and readable here; real ones are UUIDs.
_SEED_TENANTS = ["ada", "acme"]
_SEED_PERSONAS = [
    {"persona_id": "ada-lovelace", "tenant_id": "ada"},
    {"persona_id": "acme-user", "tenant_id": "acme"},
]
_SEED_ACTIVE = [
    {"user_id": "ada", "active_persona_id": "ada-lovelace"},
    {"user_id": "acmeuser", "active_persona_id": "acme-user"},
]
_SEED_THINGS = [
    {"tenant_id": "ada", "persona_id": "ada-lovelace", "name": "ada-thing"},
    {"tenant_id": "acme", "persona_id": "acme-user", "name": "acme-thing"},
]


def _build_scoped_router() -> APIRouter:
    """A router mounted under SCOPED_PREFIX that reads the resolved scope."""
    router = APIRouter()

    @router.get(f"{SCOPED_PREFIX}/whoami")
    async def whoami(scope: TenantScopeDep) -> dict:
        return {
            "user_id": scope.user_id,
            "tenant_id": scope.tenant_id,
            "persona_id": scope.persona_id,
        }

    @router.get(f"{SCOPED_PREFIX}/things")
    async def things(request: Request, scope: TenantScopeDep) -> dict:
        maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
        async with maker() as session:
            stmt = scope_to_tenant(select(ScopedThing), ScopedThing, scope)
            result = await session.execute(stmt)
            return {"names": sorted(t.name for t in result.scalars().all())}

    return router


@pytest.fixture
async def tenancy_sessionmaker(db_engine) -> async_sessionmaker[AsyncSession]:
    """Session factory bound to the per-test engine, seeded with tenancy rows."""
    maker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        # Enforce foreign keys, as Postgres does (the test engine has one
        # shared connection, so this holds for the whole test).
        await session.execute(text("PRAGMA foreign_keys=ON"))
        session.add_all([Tenant(id=t, slug=t) for t in _SEED_TENANTS])
        await session.flush()
        session.add_all(
            [
                Persona(display_name=p["persona_id"], provenance="primary", **p)
                for p in _SEED_PERSONAS
            ]
        )
        await session.flush()
        session.add_all([UserActivePersona(**a) for a in _SEED_ACTIVE])
        session.add_all([ScopedThing(**t) for t in _SEED_THINGS])
        await session.commit()
    return maker


@pytest.fixture
async def client_factory(tenancy_sessionmaker):
    """Return ``factory(tenant, persona=None, user=None) -> AsyncClient``.

    Each client targets a fresh app whose firewall reads identity from the
    header-shim source and gates everything under ``/scoped``. ``persona`` sets
    the ``X-Active-Persona`` header (the borrow lever); omit it to exercise the
    stored ``user_active_persona`` row / persona-required path.
    """
    maker = tenancy_sessionmaker
    clients: list[AsyncClient] = []

    def _factory(tenant: str, persona: str | None = None, user: str | None = None) -> AsyncClient:
        app = FastAPI()
        app.add_middleware(
            TenancyMiddleware,
            principal_source=header_shim_principal_source(),
            active_persona_header="X-Active-Persona",
            scoped_prefixes=(SCOPED_PREFIX,),
            sessionmaker_provider=lambda: maker,
        )
        app.include_router(_build_scoped_router())
        app.state.sessionmaker = maker

        headers = {"X-Tenant-Id": tenant, "X-User-Id": user or f"{tenant}user"}
        if persona is not None:
            headers["X-Active-Persona"] = persona

        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers=headers,
        )
        clients.append(client)
        return client

    yield _factory

    for client in clients:
        await client.aclose()


@pytest.fixture
async def seeded_session(tenancy_sessionmaker) -> AsyncGenerator[AsyncSession, None]:
    """A plain session on the seeded engine, for direct filter-level tests."""
    async with tenancy_sessionmaker() as session:
        yield session


@pytest.fixture
async def admin_client_factory(tenancy_sessionmaker):
    """Return ``factory(*, is_admin=True, ...) -> AsyncClient`` for the P4 surface.

    Extends the isolation fixtures rather than duplicating them: it reuses
    ``tenancy_sessionmaker``'s seeded tenants/personas and just adds one more
    persona ('ada-alt') in the admin's own tenant so same-tenant switch and
    never-compounding paths have a target. Each client targets a fresh app that
    mounts the tenancy admin router under ``/tenancy`` behind a
    ``TenancyMiddleware`` driven by an ``is_sane_admin`` principal source, with
    ``get_db`` overridden onto the same seeded engine the firewall reads.
    """
    maker = tenancy_sessionmaker
    async with maker() as session:
        session.add(
            Persona(
                persona_id=ADMIN_ALT_PERSONA,
                tenant_id=ADMIN_TENANT,
                display_name="ada alt",
                provenance="primary",
            )
        )
        await session.commit()

    clients: list[AsyncClient] = []

    def _factory(
        *,
        is_admin: bool = True,
        user: str = ADMIN_USER,
        tenant: str = ADMIN_TENANT,
        persona: str = ADMIN_PERSONA,
    ) -> AsyncClient:
        async def _source(_request, _session) -> Principal:
            return Principal(
                user_id=user,
                tenant_id=tenant,
                email=f"{user}@example.com",
                is_sane_admin=is_admin,
            )

        async def _get_db_override() -> AsyncGenerator[AsyncSession, None]:
            async with maker() as session:
                try:
                    yield session
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise

        app = FastAPI()
        app.add_middleware(
            TenancyMiddleware,
            principal_source=_source,
            active_persona_header="X-Active-Persona",
            scoped_prefixes=(ADMIN_PREFIX,),
            sessionmaker_provider=lambda: maker,
        )
        app.include_router(build_tenancy_admin_router(), prefix=ADMIN_PREFIX)
        app.dependency_overrides[get_db] = _get_db_override

        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-Active-Persona": persona},
        )
        clients.append(client)
        return client

    yield _factory

    for client in clients:
        await client.aclose()
