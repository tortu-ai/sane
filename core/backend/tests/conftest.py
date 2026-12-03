"""Pytest fixtures — isolated in-memory SQLite per test.

Every test gets a fresh in-memory DB and a fresh FastAPI app bound to it.
This is slower than sharing state but guarantees zero cross-test pollution.
Per KICKOFF §Testing: 'Fresh DB per test via fixture — no shared state.'
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# CRITICAL: Set test env BEFORE any import from `app.*` fires.
#
# `sane_core.main` runs `app = create_app()` at module import time, which calls
# `get_settings()` and validates that SECRET_KEY is present. If we let that
# happen before these env vars are set, import-time validation fails and
# every test breaks.
#
# setdefault means a caller passing explicit env vars still wins.
# ---------------------------------------------------------------------------
import os

os.environ.setdefault("ENV", "test")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("SECRET_KEY", "a" * 64)
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite+aiosqlite:///file:sane_test?mode=memory&cache=shared&uri=true",
)
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
# Disable the registry health poller during tests — the lifespan would
# otherwise spawn a background task that hits the real DB.
os.environ.setdefault("REGISTRY_HEALTH_INTERVAL_SECONDS", "0")
# Same for the translation-override reload loop.
os.environ.setdefault("I18N_OVERRIDES_REFRESH_SECONDS", "0")
# Registry tests use made-up *.example.com hosts behind httpx.MockTransport;
# skip the DNS-based private-address check so they never need real DNS. The
# SSRF tests turn it back on explicitly.
os.environ.setdefault("REGISTRY_ALLOW_PRIVATE_URLS", "true")

# Auth-providers feature: keep test defaults quiet. Each method-flag tests
# its own behavior by setting AUTH_*_ENABLED + credentials explicitly. The
# baseline here keeps password on (no creds required) and turns OAuth +
# magic-link off so Settings() doesn't emit RuntimeWarnings that pytest
# (filterwarnings = ["error"]) would promote to failures.
os.environ.setdefault("AUTH_PASSWORD_ENABLED", "true")
os.environ.setdefault("AUTH_GOOGLE_ENABLED", "false")
os.environ.setdefault("AUTH_MICROSOFT_ENABLED", "false")
os.environ.setdefault("AUTH_MAGIC_LINK_ENABLED", "false")

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from sane_core.config import get_settings
from sane_core.database import Base, get_db, reset_engine
from sane_core.main import create_app
from sane_core.security import reset_rate_limits


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> AsyncGenerator[None, None]:
    """Clear Settings cache around every test so per-test env overrides apply."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_app_rate_limits() -> AsyncGenerator[None, None]:
    """Start every test with empty rate-limit counters (memory storage)."""
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
async def db_engine() -> AsyncGenerator:
    """Return a fresh async engine with schema created."""
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        future=True,
        connect_args={"check_same_thread": False, "uri": True},
        # Name the pool SQLAlchemy has been picking for in-memory SQLite;
        # relying on the implicit choice is deprecated.
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Return an async session bound to the per-test engine."""
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessionmaker() as session:
        yield session


@pytest.fixture
async def app(db_engine):
    """FastAPI app with DB dependency overridden to the per-test engine."""
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    fastapi_app = create_app()
    fastapi_app.dependency_overrides[get_db] = _get_test_db
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()
    await reset_engine()


@pytest.fixture
async def client(app) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client bound to the test app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def fake_blog_plugins(tmp_path):
    """Boot the plugin host with the test-only publish/aggregate fulfillers.

    The real ``sane-plugin-publish`` / ``sane-plugin-aggregate`` packages
    were never built; ``tests.fakes.blog`` stands in for them, loaded
    through the real loader (pin gate, registry, socket host). Host state
    is restored afterwards. Yields the loader's status rows.
    """
    from tests.fakes.blog import (  # noqa: PLC0415 — keep the fakes out of unrelated tests
        load_with_fake_blog_plugins,
        preserved_host_state,
    )

    with preserved_host_state():
        yield load_with_fake_blog_plugins(tmp_path)
