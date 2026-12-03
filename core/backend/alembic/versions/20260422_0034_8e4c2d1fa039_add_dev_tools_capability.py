"""add dev tools capability (ADR-0008)

Revision ID: 8e4c2d1fa039
Revises: 3f3b48989332
Create Date: 2026-04-22 00:34:00.000000+00:00

Adds:
- users.is_helm_admin (bool, default false) — gates the DevTools capability
- helm_config singleton table — holds developer_tools_enabled state
- dev_audit_log table — append-only record of every /api/v1/dev/* call

Seeds helm_config row id=1 with developer_tools_enabled=false.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e4c2d1fa039"
down_revision: str | Sequence[str] | None = "3f3b48989332"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. users.is_helm_admin — non-null, default false.
    #    sa.false() renders correctly on both SQLite and PostgreSQL.
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_helm_admin",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    # 2. helm_config — single-row table.
    op.create_table(
        "helm_config",
        sa.Column("id", sa.Integer(), nullable=False, autoincrement=False),
        sa.Column(
            "developer_tools_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "developer_tools_enabled_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column(
            "developer_tools_enabled_by_user_id", sa.String(length=36), nullable=True
        ),
        sa.ForeignKeyConstraint(
            ["developer_tools_enabled_by_user_id"],
            ["users.id"],
            name=op.f("fk_helm_config_developer_tools_enabled_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_helm_config")),
        sa.CheckConstraint("id = 1", name="helm_config_singleton"),
    )
    # Seed the one row.
    op.bulk_insert(
        sa.table(
            "helm_config",
            sa.column("id", sa.Integer),
            sa.column("developer_tools_enabled", sa.Boolean),
        ),
        [{"id": 1, "developer_tools_enabled": False}],
    )

    # 3. dev_audit_log — append-only, indexed by actor.
    op.create_table(
        "dev_audit_log",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=False),
        sa.Column("route", sa.String(length=255), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("request_params", sa.JSON(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("target_user_id", sa.String(length=36), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_dev_audit_log_actor_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            name=op.f("fk_dev_audit_log_target_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_audit_log")),
    )
    with op.batch_alter_table("dev_audit_log", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_dev_audit_log_actor_user_id"),
            ["actor_user_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("dev_audit_log", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dev_audit_log_actor_user_id"))
    op.drop_table("dev_audit_log")
    op.drop_table("helm_config")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("is_helm_admin")
