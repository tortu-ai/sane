"""Alembic migration environment — async SQLAlchemy compatible.

Reads DATABASE_URL from Sane's Settings (so all overrides apply) and uses the
async engine for online migrations. Offline migrations fall back to SQL
emission as usual.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Import all models so Alembic's autogenerate sees them.
# Add imports here as modules land:
from sane_core.audit import models as _audit_models  # noqa: F401
from sane_core.auth import models as _auth_models  # noqa: F401
from sane_core.config import get_settings
from sane_core.connections import models as _conn_models  # noqa: F401
from sane_core.connections import tokens as _delegated_token_model  # noqa: F401
from sane_core.content import models as _content_models  # noqa: F401
from sane_core.database import Base
from sane_core.dev import models as _dev_models  # noqa: F401
from sane_core.i18n import models as _i18n_models  # noqa: F401
from sane_core.registry import models as _registry_models  # noqa: F401
from sane_core.service_keys import models as _service_key_models  # noqa: F401
from sane_core.tenancy import models as _tenancy_models  # noqa: F401
from sane_core.themes import models as _themes_models  # noqa: F401
from sane_core.workspace import models as _workspace_models  # noqa: F401

# -----------------------------------------------------------------------------
# Alembic config
# -----------------------------------------------------------------------------

config = context.config

# Inject Sane's configured DB URL so this file honors env overrides.
config.set_main_option("sqlalchemy.url", get_settings().database_url)

# Configure logging from alembic.ini if present.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


# -----------------------------------------------------------------------------
# Offline migrations (SQL emission only)
# -----------------------------------------------------------------------------


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode — emits SQL without connecting."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# -----------------------------------------------------------------------------
# Online migrations (async, via AsyncEngine)
# -----------------------------------------------------------------------------


def _do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode against an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
