"""The audit migration adds audit_events, and drops it again."""

from __future__ import annotations

from tests.test_migration_app_type import _alembic, _insert_filled, _rows, _tables


async def test_audit_events_table_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "e9f0a1b2c3d4")
    await _insert_filled(
        db, "audit_events", {"id": "e1", "action": "user.delete", "details": '{"n": 1}'}
    )
    assert await _rows(db, "SELECT action, details FROM audit_events") == [
        ("user.delete", '{"n": 1}')
    ]

    _alembic(db, "downgrade", "d8e9f0a1b2c3")
    assert "audit_events" not in await _tables(db)
    assert "service_keys" in await _tables(db)
