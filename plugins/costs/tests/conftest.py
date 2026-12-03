"""Shared fixtures for the costs plugin tests."""

from __future__ import annotations

import os

# sane_core validates its settings on first use; give it test values before
# anything imports it (same defaults as sane-core's own test suite).
os.environ.setdefault("ENV", "test")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("SECRET_KEY", "a" * 64)
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("AUTH_PASSWORD_ENABLED", "true")
os.environ.setdefault("AUTH_GOOGLE_ENABLED", "false")
os.environ.setdefault("AUTH_MICROSOFT_ENABLED", "false")
os.environ.setdefault("AUTH_MAGIC_LINK_ENABLED", "false")
# The plugin must not pick up a pyproject from the machine running the tests.
os.environ.pop("SANE_PYPROJECT_PATH", None)

from collections.abc import AsyncIterator, Iterator

import pytest
from sane_core.access import reset_access_registry
from sane_core.config import get_settings
from sane_core.database import Base
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from sane_plugin_costs.access import register_costs_permission
from sane_plugin_costs.declaration import set_declared_costs


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    get_settings.cache_clear()
    # A fresh registry holding what importing the plugin registers.
    reset_access_registry()
    register_costs_permission()
    set_declared_costs(None)
    yield
    set_declared_costs(None)
    reset_access_registry()
    get_settings.cache_clear()


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """A fresh in-memory database with Sane's tables (service keys need them)."""
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def sessionmaker(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)
