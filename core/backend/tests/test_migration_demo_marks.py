"""The demo migration adds demo_marks, and drops it again."""

from __future__ import annotations

import asyncpg
import pytest

from tests.test_migration_app_type import _alembic, _execute, _rows, _tables


async def test_demo_marks_table_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "f1a2b3c4d5e6")
    insert = (
        "INSERT INTO sane.demo_marks (id, kind, target_id, created_at) "
        "VALUES ($1, 'user', 'u1', now())"
    )
    await _execute(db, insert, "m1")
    assert await _rows(db, "SELECT kind, target_id FROM sane.demo_marks") == [("user", "u1")]
    with pytest.raises(asyncpg.UniqueViolationError):
        await _execute(db, insert, "m2")

    _alembic(db, "downgrade", "d24ca4ea7cc2")
    assert "demo_marks" not in await _tables(db, "sane")
    assert "audit_events" in await _tables(db, "sane")
