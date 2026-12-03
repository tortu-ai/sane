"""Alembic environment for demo-app.

The database URL comes from ``DEMO_DATABASE_URL`` (falling back
to a local SQLite file). The chain begins as a snapshot of sane-core
1.0.0's foundational migrations (ADR_S0001 §3).
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Your app's own tables live in the "demo" Postgres schema, never in
# Sane's "sane" schema or in "public" (sane-core docs/DATA_MODEL.md, rule 4).
# When the app grows its own tables, declare them on
# sane_core.migrations.schema_metadata("demo") and make this file
# run_track(schema="demo", target_metadata=...) from
# sane_core.migrations: its own track, version table in its own schema.
target_metadata = None


def _database_url() -> str:
    url = os.environ.get("DEMO_DATABASE_URL", "sqlite:///./demo.db")
    # Alembic runs sync: strip async driver suffixes if present.
    return url.replace("+aiosqlite", "").replace("+asyncpg", "")


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
