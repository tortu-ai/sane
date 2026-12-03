"""The audit migration adds audit_events, and drops it again."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.test_migration_app_type import _alembic, _insert_filled


def _tables(db: Path) -> set[str]:
    conn = sqlite3.connect(db)
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    return names


def test_audit_events_table_upgrade_and_downgrade(tmp_path: Path) -> None:
    db = tmp_path / "a.db"
    _alembic(db, "upgrade", "e9f0a1b2c3d4")
    conn = sqlite3.connect(db)
    _insert_filled(
        conn, "audit_events", {"id": "e1", "action": "user.delete", "details": '{"n": 1}'}
    )
    conn.commit()
    assert conn.execute("SELECT action, details FROM audit_events").fetchall() == [
        ("user.delete", '{"n": 1}')
    ]
    conn.close()

    _alembic(db, "downgrade", "d8e9f0a1b2c3")
    assert "audit_events" not in _tables(db)
    assert "service_keys" in _tables(db)
