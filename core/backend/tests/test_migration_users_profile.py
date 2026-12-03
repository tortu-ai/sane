"""The user profile migration adds three nullable columns, and drops them again."""

from __future__ import annotations

from tests.test_migration_app_type import _alembic, _columns, _execute, _insert_filled, _rows


async def test_user_profile_columns_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "a5b6c7d8e9f0")
    await _insert_filled(db, "users", {"id": "u1", "email": "a@example.com"})

    _alembic(db, "upgrade", "b6c7d8e9f0a1")
    assert {"display_name", "preferred_language", "deleted_at"} <= await _columns(db, "users")
    row = await _rows(db, "SELECT email, display_name, preferred_language, deleted_at FROM users")
    await _execute(db, "UPDATE users SET display_name = 'A', deleted_at = '2026-12-03 00:00:00'")
    assert row == [("a@example.com", None, None, None)]  # existing rows need no backfill

    _alembic(db, "downgrade", "a5b6c7d8e9f0")
    assert not {"display_name", "preferred_language", "deleted_at"} & await _columns(db, "users")
    assert await _rows(db, "SELECT email FROM users") == [("a@example.com",)]
