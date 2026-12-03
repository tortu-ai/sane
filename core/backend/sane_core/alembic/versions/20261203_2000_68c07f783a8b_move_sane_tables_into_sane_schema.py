"""move Sane's tables into the sane schema

Revision ID: 68c07f783a8b
Revises: e9f0a1b2c3d4
Create Date: 2026-12-03 20:00:00.000000+00:00

Sane's tables move from ``public`` into their own ``sane`` Postgres schema
(docs/DATA_MODEL.md, decision 1), so each app's and plugin's tables can sit
in schemas of their own beside them. ``ALTER TABLE ... SET SCHEMA`` moves
each table with its rows, indexes, constraints and owned sequences; foreign
keys follow the tables they point at. Sane has no native enum types to move
(its enums are stored as strings).

The list is fixed: it names the tables Sane had at the revision before this
one. Tables an app keeps in ``public`` stay there. Migrations after this one
create their tables in ``sane`` directly.

The track's version table is moved by the track itself
(``sane_core.migrations.run_sane_track``), not here: Alembic writes it after
each step. The downgrade moves the tables back to ``public`` and leaves the
``sane`` schema (and the version table in it) in place.
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '68c07f783a8b'
down_revision: str | Sequence[str] | None = 'e9f0a1b2c3d4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SANE_TABLES = (
    "admin_acting_persona",
    "audit_events",
    "connections",
    "delegated_tokens",
    "dev_audit_log",
    "external_identities",
    "invites",
    "magic_link_tokens",
    "media",
    "memberships",
    "personas",
    "post_tags",
    "posts",
    "publication_attempts",
    "registered_apps",
    "role_permission_overrides",
    "roles",
    "sane_config",
    "service_keys",
    "sessions",
    "tags",
    "tenants",
    "themes",
    "user_active_persona",
    "users",
)


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS sane")
    for table in SANE_TABLES:
        op.execute(f"ALTER TABLE public.{table} SET SCHEMA sane")


def downgrade() -> None:
    for table in SANE_TABLES:
        op.execute(f"ALTER TABLE sane.{table} SET SCHEMA public")
