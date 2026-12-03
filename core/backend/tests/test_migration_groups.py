"""The groups migration moves persona tenant slugs to real tenant ids, and back."""

from __future__ import annotations

from tests.test_migration_app_type import _alembic, _insert_filled, _rows


async def test_persona_slugs_become_tenant_ids(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "f4a5b6c7d8e9")
    await _insert_filled(db, "tenants", {"id": "t-acme", "slug": "acme"})
    await _insert_filled(db, "tenants", {"id": "t-kept", "slug": "kept"})
    for persona, tenant in [("p1", "acme"), ("p2", "solo"), ("p3", "t-kept")]:
        await _insert_filled(db, "personas", {"persona_id": persona, "tenant_id": tenant})

    _alembic(db, "upgrade", "head")
    tenants = dict(await _rows(db, "SELECT slug, id FROM sane.tenants"))
    personas = dict(await _rows(db, "SELECT persona_id, tenant_id FROM sane.personas"))
    roles = {key for (key,) in await _rows(db, "SELECT key FROM sane.roles WHERE owner = 'sane'")}
    assert personas == {"p1": "t-acme", "p2": tenants["solo"], "p3": "t-kept"}
    assert len(tenants["solo"]) == 36  # a new tenant was made for the unknown slug
    assert roles == {"admin", "member", "viewer"}

    _alembic(db, "downgrade", "f4a5b6c7d8e9")
    personas = dict(await _rows(db, "SELECT persona_id, tenant_id FROM personas"))
    assert personas == {"p1": "acme", "p2": "solo", "p3": "kept"}


def test_models_match_migrations(empty_database_url: str) -> None:
    """``alembic check`` passes: the models and the migrations agree."""
    _alembic(empty_database_url, "upgrade", "head")
    _alembic(empty_database_url, "check")
