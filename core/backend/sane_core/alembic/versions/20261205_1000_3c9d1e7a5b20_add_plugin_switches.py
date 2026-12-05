"""add plugin switches

Revision ID: 3c9d1e7a5b20
Revises: 25d76222d6fc
Create Date: 2026-12-05 10:00:00.000000+00:00

``sane.plugin_switches`` keeps which plugins an admin switched on or off at
/admin/plugins: one row per plugin someone switched, ``is_on``, when and by
whom. A plugin with no row is on, so existing installs change nothing. The
downgrade drops the table, which switches every plugin back on.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '3c9d1e7a5b20'
down_revision: str | Sequence[str] | None = '25d76222d6fc'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'plugin_switches',
        sa.Column('plugin_id', sa.String(length=64), nullable=False),
        sa.Column('is_on', sa.Boolean(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('changed_by', sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ['changed_by'], ['sane.users.id'],
            name=op.f('fk_plugin_switches_changed_by_users'), ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('plugin_id', name=op.f('pk_plugin_switches')),
        schema='sane',
    )


def downgrade() -> None:
    op.drop_table('plugin_switches', schema='sane')
