# SPDX-License-Identifier: Apache-2.0
"""auth providers: nullable hashed_password + external_identities + magic_link_tokens

Revision ID: fee5648aabcb
Revises: 8e4c2d1fa039
Create Date: 2026-06-17 16:52:28.074473+00:00

Feature: 001-auth-providers (Phase 2 — T005).

Three changes, all related to the multi-provider login feature:

1. ``users.hashed_password`` becomes nullable — OAuth- and magic-link-born
   accounts have no password. Service-layer code (T006) refuses password
   login on NULL hashes with the standard neutral 401.

2. New ``external_identities`` table — keys (provider, subject) to user_id
   so one operator may hold both Google and Microsoft identities pointing
   at the same User row. ``tenant_id`` is Microsoft-only (nullable) and
   stores the ID-token ``tid`` claim per :setting:`AUTH_MICROSOFT_ACCOUNT_TYPES`
   enforcement (research.md R3).

3. New ``magic_link_tokens`` table — token_hash unique-indexed for atomic
   claim. ``email`` is NOT a foreign key: the user account may not exist
   at issue time (created on consumption per research.md R5).

Downgrade restores ``users.hashed_password`` to NOT NULL — safe only if no
NULL-password rows exist (i.e., no OAuth/magic-link-born users yet).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fee5648aabcb"
down_revision: str | Sequence[str] | None = "8e4c2d1fa039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply the auth-providers schema changes."""
    op.create_table(
        "magic_link_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_link_tokens")),
    )
    with op.batch_alter_table("magic_link_tokens", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_magic_link_tokens_email"), ["email"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_magic_link_tokens_token_hash"), ["token_hash"], unique=True
        )

    op.create_table(
        "external_identities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email_at_link", sa.String(length=255), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_external_identities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_external_identities")),
        sa.UniqueConstraint(
            "provider", "subject", name="uq_external_identities_provider_subject"
        ),
    )
    with op.batch_alter_table("external_identities", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_external_identities_user_id"), ["user_id"], unique=False
        )

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "hashed_password",
            existing_type=sa.VARCHAR(length=255),
            nullable=True,
        )


def downgrade() -> None:
    """Revert: re-tighten ``users.hashed_password`` and drop the two new tables.

    WARNING: ``hashed_password`` NOT NULL is only safe if no OAuth/magic-link-
    born accounts exist in the DB (i.e., zero rows with hashed_password IS
    NULL). The downgrade does NOT auto-purge such rows — operators must
    decide what to do with them before running ``alembic downgrade``.
    """
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "hashed_password",
            existing_type=sa.VARCHAR(length=255),
            nullable=False,
        )

    with op.batch_alter_table("external_identities", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_external_identities_user_id"))

    op.drop_table("external_identities")
    with op.batch_alter_table("magic_link_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_magic_link_tokens_token_hash"))
        batch_op.drop_index(batch_op.f("ix_magic_link_tokens_email"))

    op.drop_table("magic_link_tokens")
