"""The user profile migration adds three nullable columns, and drops them again."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.test_migration_app_type import _alembic, _insert_filled


def _columns(db: Path, table: str) -> set[str]:
    conn = sqlite3.connect(db)
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    conn.close()
    return cols


def test_user_profile_columns_upgrade_and_downgrade(tmp_path: Path) -> None:
    db = tmp_path / "u.db"
    _alembic(db, "upgrade", "a5b6c7d8e9f0")
    conn = sqlite3.connect(db)
    _insert_filled(conn, "users", {"id": "u1", "email": "a@example.com"})
    conn.commit()
    conn.close()

    _alembic(db, "upgrade", "b6c7d8e9f0a1")
    assert {"display_name", "preferred_language", "deleted_at"} <= _columns(db, "users")
    conn = sqlite3.connect(db)
    row = conn.execute(
        "SELECT email, display_name, preferred_language, deleted_at FROM users"
    ).fetchone()
    conn.execute("UPDATE users SET display_name = 'A', deleted_at = '2026-12-03 00:00:00'")
    conn.commit()
    conn.close()
    assert row == ("a@example.com", None, None, None)  # existing rows need no backfill

    _alembic(db, "downgrade", "a5b6c7d8e9f0")
    assert not {"display_name", "preferred_language", "deleted_at"} & _columns(db, "users")
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT email FROM users").fetchall() == [("a@example.com",)]
    conn.close()
