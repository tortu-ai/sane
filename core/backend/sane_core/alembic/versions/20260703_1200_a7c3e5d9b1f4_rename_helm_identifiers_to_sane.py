"""rename helm identifiers to sane (v0.3.0 hard cut)

Revision ID: a7c3e5d9b1f4
Revises: fee5648aabcb
Create Date: 2026-07-03 12:00:00.000000+00:00

Part of the v0.3.0 substrate rename (helm -> sane). One additive migration,
fully reversible. Historical migrations are untouched.

Changes:
- ``registered_apps.app_type``: stored member name ``'HELM_APP'`` -> ``'SANE_APP'``
  (String-backed non-native enum, length=20 — a data UPDATE, no type surgery;
  SQLite-safe).
- ``registered_apps.manifest`` JSON: key ``helm_api`` -> ``sane_api``,
  ``type: "helm-app"`` -> ``"sane-app"``, ``auth.type: "helm-sso"`` ->
  ``"sane-sso"`` (Python-side rewrite, DB-agnostic).
- ``users.is_helm_admin`` -> ``users.is_sane_admin`` (batch_op for SQLite).
- Table ``helm_config`` -> ``sane_config``, including constraint names
  (``pk_sane_config``, ``sane_config_singleton`` CHECK, FK name). Implemented
  as create-new/copy/drop-old so constraint names are correct on SQLite too.

Operational consequences (also recorded in CHANGELOG 0.3.0):
- The session cookie is renamed ``helm_session`` -> ``sane_session`` at the
  application layer in the same release. Existing browser cookies are ignored
  after upgrade, so ALL active operator sessions are invalidated — every
  operator must log in again. Session rows in the DB are untouched; they
  simply age out.
- This migration does not rename the database file itself; the default dev
  DATABASE_URL moved from ./helm.db to ./sane.db in config — copy the file
  or set DATABASE_URL explicitly.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3e5d9b1f4"
down_revision: str | Sequence[str] | None = "fee5648aabcb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Lightweight table constructs so JSON values bind with the correct dialect
# serialization (raw text() params would need explicit casts on PostgreSQL).
_registered_apps = sa.table(
    "registered_apps",
    sa.column("id", sa.String(36)),
    sa.column("manifest", sa.JSON()),
)


def _rewrite_manifests(old_to_new: dict[str, str], api_key_from: str, api_key_to: str) -> None:
    """Rewrite stored manifest JSON blobs in registered_apps."""
    conn = op.get_bind()
    rows = conn.execute(sa.select(_registered_apps.c.id, _registered_apps.c.manifest)).fetchall()
    for row_id, manifest_raw in rows:
        if manifest_raw is None:
            continue
        manifest = json.loads(manifest_raw) if isinstance(manifest_raw, str) else dict(manifest_raw)
        changed = False
        if api_key_from in manifest:
            manifest[api_key_to] = manifest.pop(api_key_from)
            changed = True
        if manifest.get("type") in old_to_new:
            manifest["type"] = old_to_new[manifest["type"]]
            changed = True
        auth = manifest.get("auth")
        if isinstance(auth, dict) and auth.get("type") in old_to_new:
            auth["type"] = old_to_new[auth["type"]]
            changed = True
        if changed:
            conn.execute(
                sa.update(_registered_apps)
                .where(_registered_apps.c.id == row_id)
                .values(manifest=manifest)
            )


def _create_config_table(name: str) -> None:
    """Create the singleton config table with names derived from ``name``."""
    op.create_table(
        name,
        sa.Column("id", sa.Integer(), nullable=False, autoincrement=False),
        sa.Column(
            "developer_tools_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("developer_tools_enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("developer_tools_enabled_by_user_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ["developer_tools_enabled_by_user_id"],
            ["users.id"],
            name=op.f(f"fk_{name}_developer_tools_enabled_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")),
        sa.CheckConstraint("id = 1", name=f"{name}_singleton"),
    )


def _copy_config_rows(src: str, dst: str) -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            f"INSERT INTO {dst} "  # noqa: S608 — table names are literals above
            "(id, developer_tools_enabled, developer_tools_enabled_at, "
            "developer_tools_enabled_by_user_id) "
            "SELECT id, developer_tools_enabled, developer_tools_enabled_at, "
            f"developer_tools_enabled_by_user_id FROM {src}"
        )
    )


def upgrade() -> None:
    # 1. registered_apps.app_type data rewrite. The non-native Enum column
    # stores member NAMES ('HELM_APP'), not values ('helm-app').
    op.execute("UPDATE registered_apps SET app_type = 'SANE_APP' WHERE app_type = 'HELM_APP'")

    # 2. Stored manifest JSON rewrite.
    _rewrite_manifests(
        {"helm-app": "sane-app", "helm-sso": "sane-sso"}, "helm_api", "sane_api"
    )

    # 3. users.is_helm_admin -> is_sane_admin.
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column("is_helm_admin", new_column_name="is_sane_admin")

    # 4. helm_config -> sane_config (rebuild so constraint names are renamed too).
    _create_config_table("sane_config")
    _copy_config_rows("helm_config", "sane_config")
    op.drop_table("helm_config")


def downgrade() -> None:
    # 4. sane_config -> helm_config.
    _create_config_table("helm_config")
    _copy_config_rows("sane_config", "helm_config")
    op.drop_table("sane_config")

    # 3. users.is_sane_admin -> is_helm_admin.
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column("is_sane_admin", new_column_name="is_helm_admin")

    # 2. Stored manifest JSON rewrite (reverse).
    _rewrite_manifests(
        {"sane-app": "helm-app", "sane-sso": "helm-sso"}, "sane_api", "helm_api"
    )

    # 1. registered_apps.app_type data rewrite (reverse), by member NAME.
    op.execute("UPDATE registered_apps SET app_type = 'HELM_APP' WHERE app_type = 'SANE_APP'")
