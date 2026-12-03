"""H4 regression: the helm->sane rename must rewrite app_type by member NAME.

``registered_apps.app_type`` is a non-native Enum, which stores member names
(``'HELM_APP'``). The 0.3.0 migration once updated by value (``'helm-app'``),
so upgraded rows kept ``'HELM_APP'`` and failed to load.

This module also holds the helpers the other migration tests share: each test
gets an empty Postgres database (the ``empty_database_url`` fixture), runs
Alembic against it in a subprocess, and reads or seeds rows with asyncpg.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]


def _alembic(url: str, *args: str) -> None:
    env = {
        **os.environ,
        "DATABASE_URL": url,
        "ENV": "test",
        "SECRET_KEY": "a" * 64,
    }
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
    )


async def _connect(url: str) -> asyncpg.Connection:
    dsn = make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)
    return await asyncpg.connect(dsn)


async def _execute(url: str, sql: str, *args: object) -> None:
    conn = await _connect(url)
    try:
        await conn.execute(sql, *args)
    finally:
        await conn.close()


async def _rows(url: str, sql: str, *args: object) -> list[tuple]:
    conn = await _connect(url)
    try:
        return [tuple(row) for row in await conn.fetch(sql, *args)]
    finally:
        await conn.close()


async def _tables(url: str, schema: str = "public") -> set[str]:
    """Table names in ``schema``: ``public`` before Sane's tables moved, ``sane`` after."""
    rows = await _rows(url, "SELECT tablename FROM pg_tables WHERE schemaname = $1", schema)
    return {name for (name,) in rows}


async def _columns(url: str, table: str, schema: str = "public") -> set[str]:
    rows = await _rows(
        url,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = $1 AND table_name = $2",
        schema,
        table,
    )
    return {name for (name,) in rows}


# Values for NOT NULL columns a test doesn't set, by Postgres data type.
_DUMMIES: dict[str, object] = {
    "boolean": False,
    "smallint": 0,
    "integer": 0,
    "bigint": 0,
    "json": "{}",
    "jsonb": "{}",
    "date": date(2026, 1, 1),
    "timestamp with time zone": datetime(2026, 1, 1, tzinfo=UTC),
    "timestamp without time zone": datetime(2026, 1, 1),  # the column has no zone
}


def _dummy(name: str, data_type: str, max_length: int | None) -> object:
    """A value of the right Python type for a NOT NULL column the test doesn't set."""
    if data_type in _DUMMIES:
        return _DUMMIES[data_type]
    value = f"x-{name}"
    return value[:max_length] if max_length else value


async def _insert_filled(url: str, table: str, values: dict) -> None:
    """Insert a row, filling any other NOT NULL column with a dummy value."""
    columns = await _rows(
        url,
        "SELECT column_name, data_type, is_nullable, column_default, character_maximum_length "
        "FROM information_schema.columns WHERE table_schema = 'public' AND table_name = $1",
        table,
    )
    row = dict(values)
    for name, data_type, nullable, default, max_length in columns:
        if name in row or nullable == "YES" or default is not None:
            continue
        row[name] = _dummy(name, data_type, max_length)
    cols = ", ".join(row)
    marks = ", ".join(f"${i}" for i in range(1, len(row) + 1))
    sql = f"INSERT INTO {table} ({cols}) VALUES ({marks})"  # noqa: S608 - test fixture
    await _execute(url, sql, *row.values())


@pytest.mark.parametrize("stuck", [False, True])
async def test_upgrade_rewrites_helm_app_type(empty_database_url: str, stuck: bool) -> None:
    db = empty_database_url
    # Stop just before the rename (or just after it, to model a database that
    # ran the old broken version and needs the repair migration).
    _alembic(db, "upgrade", "fee5648aabcb")
    await _insert_filled(db, "users", {"id": "u1", "email": "a@example.com"})
    await _insert_filled(
        db,
        "registered_apps",
        {
            "id": "a1",
            "owner_id": "u1",
            "manifest_id": "m1",
            "name": "app",
            "base_url": "https://app.example.com",
            "app_type": "HELM_APP",
            "status": "UNKNOWN",
            "manifest": "{}",
        },
    )
    if stuck:
        # Model the old broken rename: schema moved on, row kept HELM_APP.
        _alembic(db, "upgrade", "d2e3f4a5b6c7")
        await _execute(db, "UPDATE registered_apps SET app_type='HELM_APP'")

    _alembic(db, "upgrade", "head")

    assert await _rows(db, "SELECT app_type FROM sane.registered_apps") == [("SANE_APP",)]
