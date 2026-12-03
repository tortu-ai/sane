"""The groups migration moves persona tenant slugs to real tenant ids, and back."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.test_migration_app_type import _alembic, _insert_filled


def test_persona_slugs_become_tenant_ids(tmp_path: Path) -> None:
    db = tmp_path / "g.db"
    _alembic(db, "upgrade", "f4a5b6c7d8e9")
    conn = sqlite3.connect(db)
    _insert_filled(conn, "tenants", {"id": "t-acme", "slug": "acme"})
    _insert_filled(conn, "tenants", {"id": "t-kept", "slug": "kept"})
    for persona, tenant in [("p1", "acme"), ("p2", "solo"), ("p3", "t-kept")]:
        _insert_filled(conn, "personas", {"persona_id": persona, "tenant_id": tenant})
    conn.commit()
    conn.close()

    _alembic(db, "upgrade", "head")
    conn = sqlite3.connect(db)
    tenants = dict(conn.execute("SELECT slug, id FROM tenants"))
    personas = dict(conn.execute("SELECT persona_id, tenant_id FROM personas"))
    roles = {row[0] for row in conn.execute("SELECT key FROM roles WHERE owner = 'sane'")}
    conn.close()
    assert personas == {"p1": "t-acme", "p2": tenants["solo"], "p3": "t-kept"}
    assert len(tenants["solo"]) == 36  # a new tenant was made for the unknown slug
    assert roles == {"admin", "member", "viewer"}

    _alembic(db, "downgrade", "f4a5b6c7d8e9")
    conn = sqlite3.connect(db)
    personas = dict(conn.execute("SELECT persona_id, tenant_id FROM personas"))
    conn.close()
    assert personas == {"p1": "acme", "p2": "solo", "p3": "kept"}


def test_models_match_migrations(tmp_path: Path) -> None:
    """``alembic check`` passes: the models and the migrations agree."""
    db = tmp_path / "c.db"
    _alembic(db, "upgrade", "head")
    _alembic(db, "check")
