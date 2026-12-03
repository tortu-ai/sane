"""add the optional profile picture to users

Revision ID: 25d76222d6fc
Revises: 7b1e2c3d4f50
Create Date: 2026-12-03 22:00:00.000000+00:00

``sane.users`` gains two nullable columns, ``picture_id`` and
``picture_small_id``: the media-store ids of a user's cleaned picture (512
and 128 px WebP). The bytes live in the media store (MEDIA_STORE_DIR), never
in the database. Existing users have no picture (NULL), so nothing is
backfilled. The downgrade drops the columns; picture files already in the
media store are left there (remove MEDIA_STORE_DIR's files by hand if you
mean to throw them away).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '25d76222d6fc'
down_revision: str | Sequence[str] | None = '7b1e2c3d4f50'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('users', sa.Column('picture_id', sa.String(length=32), nullable=True), schema='sane')
    op.add_column('users', sa.Column('picture_small_id', sa.String(length=32), nullable=True), schema='sane')


def downgrade() -> None:
    op.drop_column('users', 'picture_small_id', schema='sane')
    op.drop_column('users', 'picture_id', schema='sane')
