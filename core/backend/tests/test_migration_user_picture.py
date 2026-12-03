"""The profile picture migration adds two nullable columns to users, and drops them again."""

from __future__ import annotations

from tests.test_migration_app_type import _alembic, _columns, _execute, _rows

BEFORE = "7b1e2c3d4f50"
AFTER = "25d76222d6fc"
COLUMNS = {"picture_id", "picture_small_id"}


async def test_user_picture_columns_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", BEFORE)
    await _execute(
        db,
        "INSERT INTO sane.users (id, email, is_sane_admin, created_at, updated_at) "
        "VALUES ('u1', 'a@example.com', false, now(), now())",
    )

    _alembic(db, "upgrade", AFTER)
    assert await _columns(db, "users", "sane") >= COLUMNS
    # Existing users have no picture; nothing is backfilled.
    assert await _rows(db, "SELECT picture_id, picture_small_id FROM sane.users") == [(None, None)]
    await _execute(db, "UPDATE sane.users SET picture_id = $1", "a" * 32)

    _alembic(db, "downgrade", BEFORE)
    assert not COLUMNS & await _columns(db, "users", "sane")
    assert await _rows(db, "SELECT email FROM sane.users") == [("a@example.com",)]
