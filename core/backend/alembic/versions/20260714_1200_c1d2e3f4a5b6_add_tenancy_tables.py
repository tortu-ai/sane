"""add tenancy tables (tenants, personas, user_active_persona)

Revision ID: c1d2e3f4a5b6
Revises: a7c3e5d9b1f4
Create Date: 2026-07-14 12:00:00.000000+00:00

Feature 533 (tenancy keystone). Additive only: the three tables live under the
shared Base.metadata + NAMING_CONVENTION and are inert unless an app enables
tenancy (create_sane_app(enable_tenancy=True) / settings.tenancy_enabled).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c1d2e3f4a5b6'
down_revision: str | Sequence[str] | None = 'a7c3e5d9b1f4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'tenants',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('slug', sa.String(length=100), nullable=False),
        sa.Column('display_name', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_tenants')),
    )
    with op.batch_alter_table('tenants', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tenants_slug'), ['slug'], unique=True)

    op.create_table(
        'personas',
        sa.Column('persona_id', sa.String(length=100), nullable=False),
        sa.Column('tenant_id', sa.String(length=100), nullable=False),
        sa.Column('display_name', sa.String(length=200), nullable=False),
        sa.Column('provenance', sa.String(length=20), nullable=False),
        sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('persona_id', name=op.f('pk_personas')),
        sa.UniqueConstraint('tenant_id', 'persona_id', name='uq_personas_tenant_id'),
    )
    with op.batch_alter_table('personas', schema=None) as batch_op:
        batch_op.create_index('ix_personas_tenant_id', ['tenant_id'], unique=False)

    op.create_table(
        'user_active_persona',
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('active_persona_id', sa.String(length=100), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['active_persona_id'],
            ['personas.persona_id'],
            name=op.f('fk_user_active_persona_active_persona_id_personas'),
        ),
        sa.PrimaryKeyConstraint('user_id', name=op.f('pk_user_active_persona')),
    )


def downgrade() -> None:
    op.drop_table('user_active_persona')
    with op.batch_alter_table('personas', schema=None) as batch_op:
        batch_op.drop_index('ix_personas_tenant_id')
    op.drop_table('personas')
    with op.batch_alter_table('tenants', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_tenants_slug'))
    op.drop_table('tenants')
