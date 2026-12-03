"""add users.display_name, users.preferred_language and users.deleted_at

Revision ID: b6c7d8e9f0a1
Revises: a5b6c7d8e9f0
Create Date: 2026-12-03 15:00:00.000000+00:00

Three nullable columns on users, so existing rows need no backfill:
display_name (shown in the UI), preferred_language (a BCP-47 tag) and
deleted_at (soft delete: the row is kept, sign-in is refused).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b6c7d8e9f0a1'
down_revision: str | Sequence[str] | None = 'a5b6c7d8e9f0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('display_name', sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column('preferred_language', sa.String(length=35), nullable=True))
        batch_op.add_column(sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('deleted_at')
        batch_op.drop_column('preferred_language')
        batch_op.drop_column('display_name')
