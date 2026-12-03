"""The translations migration adds translation_overrides, and drops it again."""

from __future__ import annotations

import asyncpg
import pytest

from tests.test_migration_app_type import _alembic, _execute, _rows, _tables


async def test_translation_overrides_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "f0a1b2c3d4e5")
    insert = (
        "INSERT INTO sane.translation_overrides "
        "(id, language, key, text, created_at, updated_at) "
        "VALUES ($1, 'es', 'sane.login.title', 'Hola', now(), now())"
    )
    await _execute(db, insert, "o1")
    assert await _rows(db, "SELECT language, key, text FROM sane.translation_overrides") == [
        ("es", "sane.login.title", "Hola")
    ]
    # One override per language and key.
    with pytest.raises(asyncpg.UniqueViolationError):
        await _execute(db, insert, "o2")

    _alembic(db, "downgrade", "f1a2b3c4d5e6")
    assert "translation_overrides" not in await _tables(db, "sane")
    assert "audit_events" in await _tables(db, "sane")
