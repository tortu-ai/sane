"""add the procrastinate schema: tables for background jobs and the scheduler

Revision ID: d24ca4ea7cc2
Revises: 68c07f783a8b
Create Date: 2026-12-03 19:00:00.000000+00:00

Creates procrastinate 3.12.0's tables, types and functions (sane_core.jobs)
in a Postgres schema of their own, ``procrastinate``, from a copy of that
version's ``schema.sql`` kept beside the migrations (sane_core/alembic/sql/). The copy
never changes, so this migration doesn't either when procrastinate is
upgraded; an upgrade gets a migration of its own (see docs/JOBS.md).

procrastinate writes its SQL without a schema name, so the script runs with
``search_path`` set to ``procrastinate``, and sane_core.jobs connects with the
same ``search_path``. Nothing else touches Sane's tables. Downgrade drops the
schema and every job in it.

Self-contained on purpose: it creates and drops only the ``procrastinate``
schema, so it can sit anywhere in the chain.
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import context, op
from sqlalchemy import text
from sqlalchemy.util import await_only

# revision identifiers, used by Alembic.
revision: str = 'd24ca4ea7cc2'
down_revision: str | Sequence[str] | None = '68c07f783a8b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "procrastinate"
SCHEMA_SQL = Path(__file__).resolve().parents[1] / "sql" / "procrastinate_3.12.0_schema.sql"


def _run_script(sql: str) -> None:
    """Run a multi-statement SQL script inside the migration's transaction.

    SQLAlchemy's asyncpg driver prepares every statement, and a prepared
    statement holds only one command, so online the script goes straight to
    the asyncpg connection (same connection, same transaction).
    """
    if context.is_offline_mode():
        op.execute(sql)
        return
    driver_connection = op.get_bind().connection.driver_connection
    await_only(driver_connection.execute(sql))


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA {SCHEMA}")
    if context.is_offline_mode():
        op.execute(f"SET LOCAL search_path TO {SCHEMA}")
        _run_script(SCHEMA_SQL.read_text(encoding="utf-8"))
        op.execute("RESET search_path")
        return
    bind = op.get_bind()
    previous = bind.execute(text("SELECT current_setting('search_path')")).scalar_one()
    bind.execute(text(f"SELECT set_config('search_path', '{SCHEMA}', true)"))
    try:
        _run_script(SCHEMA_SQL.read_text(encoding="utf-8"))
    finally:
        # The later migrations in this run share the transaction: put the
        # search_path back so their tables land where they always did.
        bind.execute(text("SELECT set_config('search_path', :value, true)"), {"value": previous})


def downgrade() -> None:
    op.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
