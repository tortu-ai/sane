"""add translation_overrides: admin wording fixes that win over the string files

Revision ID: f0a1b2c3d4e5
Revises: f1a2b3c4d5e6
Create Date: 2026-12-03 19:00:00.000000+00:00

A new table, so existing data is untouched. One row per (language, key).
Created in the ``sane`` schema with Sane's other tables (migration
68c07f783a8b moved them there).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f0a1b2c3d4e5'
down_revision: str | Sequence[str] | None = 'f1a2b3c4d5e6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('translation_overrides',
    sa.Column('language', sa.String(length=35), nullable=False),
    sa.Column('key', sa.String(length=200), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('updated_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['updated_by_id'], ['sane.users.id'], name=op.f('fk_translation_overrides_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_translation_overrides')),
    sa.UniqueConstraint('language', 'key', name=op.f('uq_translation_overrides_language')),
    schema='sane'
    )
    op.create_index(op.f('ix_translation_overrides_key'), 'translation_overrides', ['key'], unique=False, schema='sane')


def downgrade() -> None:
    op.drop_index(op.f('ix_translation_overrides_key'), table_name='translation_overrides', schema='sane')
    op.drop_table('translation_overrides', schema='sane')
