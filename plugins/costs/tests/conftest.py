"""Shared fixtures for the costs plugin tests."""

from __future__ import annotations

import os

# sane_core validates its settings on first use; give it test values before
# anything imports it (same defaults as sane-core's own test suite).
os.environ.setdefault("ENV", "test")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("SECRET_KEY", "a" * 64)
# Sane runs only on Postgres. The service-key tests get a fresh database on
# this server (see db_engine); the rest never open one.
os.environ.setdefault(
    "TEST_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/sane_test"
)
os.environ.setdefault("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("AUTH_PASSWORD_ENABLED", "true")
os.environ.setdefault("AUTH_GOOGLE_ENABLED", "false")
os.environ.setdefault("AUTH_MICROSOFT_ENABLED", "false")
os.environ.setdefault("AUTH_MAGIC_LINK_ENABLED", "false")
# The plugin must not pick up a pyproject from the machine running the tests.
os.environ.pop("SANE_PYPROJECT_PATH", None)

import uuid
from collections.abc import AsyncIterator, Iterator

import asyncpg
import pytest
from sane_core.access import reset_access_registry
from sane_core.config import get_settings
from sane_core.database import Base
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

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


_SERVER = make_url(os.environ["TEST_DATABASE_URL"])


async def _admin(sql: str) -> None:
    """Run one statement on the test server's ``postgres`` database."""
    dsn = _SERVER.set(drivername="postgresql", database="postgres")
    conn = await asyncpg.connect(dsn.render_as_string(hide_password=False))
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """A fresh Postgres database with Sane's tables (service keys need them)."""
    name = f"{_SERVER.database or 'sane_test'}_costs_{uuid.uuid4().hex[:12]}"
    await _admin(f'CREATE DATABASE "{name}"')
    url = _SERVER.set(database=name).render_as_string(hide_password=False)
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS sane"))
            await conn.run_sync(Base.metadata.create_all)
        yield engine
    finally:
        await engine.dispose()
        await _admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def sessionmaker(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)
