"""add themes table

Revision ID: 3f3b48989332
Revises: d75eb9fb2af0
Create Date: 2026-04-19 22:27:30.758849+00:00

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Snapshotted from sane-core 0.1.0 by sane-cli (A-half of the A+C hybrid,
# ADR_S0001 §3). Chain re-linked to the foundational subset at snapshot time.
# revision identifiers, used by Alembic.
revision: str = '3f3b48989332'
down_revision: str | Sequence[str] | None = '9b15aedb2b5b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('themes',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('description', sa.String(length=500), nullable=False),
    sa.Column('tokens', sa.JSON(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_themes_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_themes')),
    sa.UniqueConstraint('owner_id', 'name', name='uq_themes_owner_name')
    )
    with op.batch_alter_table('themes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_themes_is_active'), ['is_active'], unique=False)
        batch_op.create_index(batch_op.f('ix_themes_owner_id'), ['owner_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('themes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_themes_owner_id'))
        batch_op.drop_index(batch_op.f('ix_themes_is_active'))

    op.drop_table('themes')
