"""The service-keys migration adds the table, and drops it again."""

from __future__ import annotations

from tests.test_migration_app_type import _alembic, _insert_filled, _rows, _tables


async def test_service_keys_table_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "d8e9f0a1b2c3")
    await _insert_filled(
        db,
        "service_keys",
        {"id": "k1", "owner_kind": "app", "owner_id": "helm", "permissions": '["helm.sync"]'},
    )
    assert await _rows(db, "SELECT owner_id, permissions FROM service_keys") == [
        ("helm", '["helm.sync"]')
    ]

    _alembic(db, "downgrade", "c7d8e9f0a1b2")
    assert "service_keys" not in await _tables(db)
    assert "connections" in await _tables(db)
