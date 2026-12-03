"""add demo_marks: which users and groups are demo data

Revision ID: f1a2b3c4d5e6
Revises: d24ca4ea7cc2
Create Date: 2026-12-03 20:00:00.000000+00:00

A new table, so existing data is untouched. The demo seed (sane_core.demo)
marks each user and group it makes, and the demo reset deletes exactly the
marked ones. target_id points at users or tenants depending on kind, so it is
a plain string, not a foreign key. Created in the ``sane`` schema, beside
the tables it marks (migration 68c07f783a8b moved them there).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f1a2b3c4d5e6'
down_revision: str | Sequence[str] | None = 'd24ca4ea7cc2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('demo_marks',
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('target_id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_demo_marks')),
    sa.UniqueConstraint('kind', 'target_id', name='uq_demo_marks_kind_target_id'),
    schema='sane'
    )


def downgrade() -> None:
    op.drop_table('demo_marks', schema='sane')
