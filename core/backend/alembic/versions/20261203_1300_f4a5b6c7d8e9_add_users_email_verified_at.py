"""add users.email_verified_at

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
Create Date: 2026-12-03 13:00:00.000000+00:00

Records when an identity provider or a magic link proved a user owns their
email. Password signups leave it NULL; a later verified login onto such a row
wipes its password and sessions (pre-account-takeover fix).

Backfill: accounts with no password (born from OAuth or a magic link) or with
a linked external identity are marked verified at their creation time.
Password-only accounts stay NULL, because nothing ever proved their email.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f4a5b6c7d8e9"
down_revision: str | Sequence[str] | None = "e3f4a5b6c7d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)
        )
    op.execute(
        "UPDATE users SET email_verified_at = created_at "
        "WHERE hashed_password IS NULL "
        "OR id IN (SELECT user_id FROM external_identities)"
    )


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("email_verified_at")
