"""add admin_acting_persona table (account-switch overlay)

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-07-14 13:00:00.000000+00:00

P4 (admin account-switch surface). Additive only: a single table recording a
sane-admin's active "acting-as" persona, keyed by the admin's REAL user id so
switches are relative-to-real and never compound. Inert unless an app enables
tenancy and mounts the admin surface.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd2e3f4a5b6c7'
down_revision: str | Sequence[str] | None = 'c1d2e3f4a5b6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'admin_acting_persona',
        sa.Column('real_user_id', sa.String(length=36), nullable=False),
        sa.Column('acting_persona_id', sa.String(length=100), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['acting_persona_id'],
            ['personas.persona_id'],
            name=op.f('fk_admin_acting_persona_acting_persona_id_personas'),
        ),
        sa.PrimaryKeyConstraint('real_user_id', name=op.f('pk_admin_acting_persona')),
    )


def downgrade() -> None:
    op.drop_table('admin_acting_persona')
