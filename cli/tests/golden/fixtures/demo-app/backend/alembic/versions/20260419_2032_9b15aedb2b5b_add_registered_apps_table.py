"""add registered_apps table

Revision ID: 9b15aedb2b5b
Revises: be7e41240616
Create Date: 2026-04-19 20:32:38.049626+00:00

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Snapshotted from sane-core 0.1.0 by sane-cli (A-half of the A+C hybrid,
# ADR_S0001 §3). Chain re-linked to the foundational subset at snapshot time.
# Tracks sane-core 0.4.0: the app_type enum value is SANE_APP per the Sane App
# Contract rename. Revision ids unchanged — this file is a snapshot, not a new
# migration.
# revision identifiers, used by Alembic.
revision: str = '9b15aedb2b5b'
down_revision: str | Sequence[str] | None = '6412c203e301'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('registered_apps',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.Column('manifest_id', sa.String(length=100), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('base_url', sa.String(length=500), nullable=False),
    sa.Column('app_type', sa.Enum('SANE_APP', 'WORDPRESS', name='apptype', native_enum=False, length=20), nullable=False),
    sa.Column('manifest', sa.JSON(), nullable=False),
    sa.Column('status', sa.Enum('UNKNOWN', 'HEALTHY', 'DEGRADED', 'OFFLINE', name='appstatus', native_enum=False, length=16), nullable=False),
    sa.Column('last_health_ok', sa.Boolean(), nullable=True),
    sa.Column('last_health_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_registered_apps_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_registered_apps'))
    )
    with op.batch_alter_table('registered_apps', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_registered_apps_base_url'), ['base_url'], unique=True)
        batch_op.create_index(batch_op.f('ix_registered_apps_manifest_id'), ['manifest_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_registered_apps_owner_id'), ['owner_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('registered_apps', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_registered_apps_owner_id'))
        batch_op.drop_index(batch_op.f('ix_registered_apps_manifest_id'))
        batch_op.drop_index(batch_op.f('ix_registered_apps_base_url'))

    op.drop_table('registered_apps')
