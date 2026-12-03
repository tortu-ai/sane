"""The translations migration adds translation_overrides, and drops it again."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tests.test_migration_app_type import _alembic, _insert_filled


def _tables(db: Path) -> set[str]:
    conn = sqlite3.connect(db)
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    return names


def test_translation_overrides_upgrade_and_downgrade(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    _alembic(db, "upgrade", "f0a1b2c3d4e5")
    conn = sqlite3.connect(db)
    row = {"id": "o1", "language": "es", "key": "sane.login.title", "text": "Hola"}
    _insert_filled(conn, "translation_overrides", row)
    conn.commit()
    assert conn.execute("SELECT language, key, text FROM translation_overrides").fetchall() == [
        ("es", "sane.login.title", "Hola")
    ]
    # One override per language and key.
    with pytest.raises(sqlite3.IntegrityError):
        _insert_filled(conn, "translation_overrides", {**row, "id": "o2"})
    conn.close()

    _alembic(db, "downgrade", "e9f0a1b2c3d4")
    assert "translation_overrides" not in _tables(db)
    assert "audit_events" in _tables(db)
