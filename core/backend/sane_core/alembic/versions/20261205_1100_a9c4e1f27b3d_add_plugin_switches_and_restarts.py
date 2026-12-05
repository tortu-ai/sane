"""add plugin switches and restart requests

Revision ID: a9c4e1f27b3d
Revises: 25d76222d6fc
Create Date: 2026-12-05 11:00:00.000000+00:00

Two new tables in the ``sane`` schema, both empty to start:

* ``plugin_switches``: one row per plugin an admin switched on or off in
  settings (``sane_core.plugins.switches``). No row means on, so every
  installed plugin stays as it was.
* ``restart_requests``: one row each time an admin pressed Restart
  (``sane_core.admin.restart``); the job worker reads it to restart too.

The downgrade drops both tables, which turns every switched-off plugin back on
at the next boot.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a9c4e1f27b3d'
down_revision: str | Sequence[str] | None = '25d76222d6fc'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'plugin_switches',
        sa.Column('plugin_id', sa.String(length=100), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('changed_by_id', sa.String(length=36), nullable=True),
        sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['changed_by_id'], ['sane.users.id'], name=op.f('fk_plugin_switches_changed_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('plugin_id', name=op.f('pk_plugin_switches')),
        schema='sane',
    )
    op.create_table(
        'restart_requests',
        sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('requested_by_id', sa.String(length=36), nullable=True),
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(['requested_by_id'], ['sane.users.id'], name=op.f('fk_restart_requests_requested_by_id_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_restart_requests')),
        schema='sane',
    )
    op.create_index(op.f('ix_restart_requests_requested_at'), 'restart_requests', ['requested_at'], unique=False, schema='sane')


def downgrade() -> None:
    op.drop_index(op.f('ix_restart_requests_requested_at'), table_name='restart_requests', schema='sane')
    op.drop_table('restart_requests', schema='sane')
    op.drop_table('plugin_switches', schema='sane')
