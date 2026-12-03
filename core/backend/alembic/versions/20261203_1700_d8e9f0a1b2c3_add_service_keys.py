"""add service_keys: hashed API keys owned by the app or a group

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
Create Date: 2026-12-03 17:00:00.000000+00:00

A new table, so existing data is untouched. Only a SHA-256 hash of each key
is stored, with a short prefix to find and show it.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd8e9f0a1b2c3'
down_revision: str | Sequence[str] | None = 'c7d8e9f0a1b2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('service_keys',
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('owner_kind', sa.String(length=16), nullable=False),
    sa.Column('owner_id', sa.String(length=100), nullable=False),
    sa.Column('prefix', sa.String(length=16), nullable=False),
    sa.Column('key_hash', sa.String(length=64), nullable=False),
    sa.Column('permissions', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("owner_kind IN ('app', 'group')", name=op.f('ck_service_keys_owner_kind')),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_service_keys_created_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_service_keys')),
    sa.UniqueConstraint('key_hash', name=op.f('uq_service_keys_key_hash')),
    sa.UniqueConstraint('prefix', name=op.f('uq_service_keys_prefix'))
    )
    with op.batch_alter_table('service_keys', schema=None) as batch_op:
        batch_op.create_index('ix_service_keys_owner_kind_owner_id', ['owner_kind', 'owner_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('service_keys', schema=None) as batch_op:
        batch_op.drop_index('ix_service_keys_owner_kind_owner_id')

    op.drop_table('service_keys')
