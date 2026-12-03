"""The connection-owner migration makes existing rows user-owned, key version 1."""

from __future__ import annotations

import subprocess

import pytest

from tests.test_migration_app_type import _alembic, _columns, _execute, _insert_filled, _rows

BEFORE, AFTER = "b6c7d8e9f0a1", "c7d8e9f0a1b2"


async def _connection(db: str, cid: str, owner: str) -> None:
    await _insert_filled(
        db,
        "connections",
        {
            "id": cid,
            "owner_id": owner,
            "provider_type": "GITHUB_PAT",
            "name": cid,
            "health_status": "UNKNOWN",
        },
    )


async def _seed(db: str) -> None:
    _alembic(db, "upgrade", BEFORE)
    await _insert_filled(db, "users", {"id": "u1", "email": "a@example.com"})
    await _connection(db, "c1", "u1")


async def test_existing_connections_become_user_owned(empty_database_url: str) -> None:
    db = empty_database_url
    await _seed(db)
    _alembic(db, "upgrade", AFTER)
    # The foreign key to users is gone, so a row can name a user that no
    # longer exists (the old schema would have deleted it with the user).
    await _connection(db, "c2", "gone")
    assert await _rows(
        db, "SELECT id, owner_kind, owner_id, key_version FROM connections ORDER BY id"
    ) == [
        ("c1", "user", "u1", 1),
        ("c2", "user", "gone", 1),
    ]

    _alembic(db, "downgrade", BEFORE)
    assert not {"owner_kind", "key_version"} & await _columns(db, "connections")
    # The downgrade drops the row whose user is gone, as the old foreign key would have.
    assert await _rows(db, "SELECT id, owner_id FROM connections") == [("c1", "u1")]


@pytest.mark.parametrize("change", ["owner_kind = 'group'", "key_version = 2"])
async def test_downgrade_refuses_rows_the_old_schema_cannot_hold(
    empty_database_url: str, change: str
) -> None:
    db = empty_database_url
    await _seed(db)
    _alembic(db, "upgrade", AFTER)
    await _execute(db, f"UPDATE connections SET {change} WHERE id = 'c1'")  # noqa: S608 - test-only
    with pytest.raises(subprocess.CalledProcessError) as err:
        _alembic(db, "downgrade", BEFORE)
    assert b"previous schema can't hold them" in err.value.stderr
