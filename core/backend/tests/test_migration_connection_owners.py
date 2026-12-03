"""The connection-owner migration makes existing rows user-owned, key version 1."""

from __future__ import annotations

import sqlite3
import subprocess
from pathlib import Path

import pytest

from tests.test_migration_app_type import _alembic, _insert_filled

BEFORE, AFTER = "b6c7d8e9f0a1", "c7d8e9f0a1b2"


def _seed(db: Path) -> None:
    _alembic(db, "upgrade", BEFORE)
    conn = sqlite3.connect(db)
    _insert_filled(conn, "users", {"id": "u1", "email": "a@example.com"})
    for cid, owner in [("c1", "u1"), ("c2", "gone")]:
        _insert_filled(
            conn,
            "connections",
            {
                "id": cid,
                "owner_id": owner,
                "provider_type": "GITHUB_PAT",
                "name": cid,
                "health_status": "UNKNOWN",
            },
        )
    conn.commit()
    conn.close()


def _rows(db: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(db)
    rows = conn.execute(sql).fetchall()
    conn.close()
    return rows


def test_existing_connections_become_user_owned(tmp_path: Path) -> None:
    db = tmp_path / "c.db"
    _seed(db)
    _alembic(db, "upgrade", AFTER)
    assert _rows(
        db, "SELECT id, owner_kind, owner_id, key_version FROM connections ORDER BY id"
    ) == [
        ("c1", "user", "u1", 1),
        ("c2", "user", "gone", 1),
    ]

    _alembic(db, "downgrade", BEFORE)
    cols = {row[1] for row in _rows(db, "PRAGMA table_info(connections)")}
    assert not {"owner_kind", "key_version"} & cols
    # A row whose user is gone would have been deleted by the old foreign key.
    assert _rows(db, "SELECT id, owner_id FROM connections") == [("c1", "u1")]


@pytest.mark.parametrize("change", ["owner_kind = 'group'", "key_version = 2"])
def test_downgrade_refuses_rows_the_old_schema_cannot_hold(tmp_path: Path, change: str) -> None:
    db = tmp_path / "d.db"
    _seed(db)
    _alembic(db, "upgrade", AFTER)
    conn = sqlite3.connect(db)
    conn.execute(f"UPDATE connections SET {change} WHERE id = 'c1'")  # noqa: S608 - test-only
    conn.commit()
    conn.close()
    with pytest.raises(subprocess.CalledProcessError) as err:
        _alembic(db, "downgrade", BEFORE)
    assert b"previous schema can't hold them" in err.value.stderr
