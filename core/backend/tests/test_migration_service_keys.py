"""The service-keys migration adds the table, and drops it again."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.test_migration_app_type import _alembic, _insert_filled


def _tables(db: Path) -> set[str]:
    conn = sqlite3.connect(db)
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    return names


def test_service_keys_table_upgrade_and_downgrade(tmp_path: Path) -> None:
    db = tmp_path / "k.db"
    _alembic(db, "upgrade", "d8e9f0a1b2c3")
    conn = sqlite3.connect(db)
    _insert_filled(
        conn,
        "service_keys",
        {"id": "k1", "owner_kind": "app", "owner_id": "helm", "permissions": '["helm.sync"]'},
    )
    conn.commit()
    assert conn.execute("SELECT owner_id, permissions FROM service_keys").fetchall() == [
        ("helm", '["helm.sync"]')
    ]
    conn.close()

    _alembic(db, "downgrade", "c7d8e9f0a1b2")
    assert "service_keys" not in _tables(db)
    assert "connections" in _tables(db)
