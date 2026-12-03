# SPDX-License-Identifier: Apache-2.0
"""Alembic tracks: one for Sane's own tables, one per app and per plugin.

Every Sane database holds Sane's tables in the ``sane`` Postgres schema and
each app's or plugin's tables in a schema of its own (``bugout``, ``maps``).
Each schema is migrated by its own Alembic track: its own ``versions/``
folder, and its own ``alembic_version`` table inside that schema, so the
histories never mix (docs/DATA_MODEL.md, decisions 1 and 3).

An app or plugin keeps its models on a metadata from :func:`schema_metadata`
and makes its ``alembic/env.py`` this::

    from sane_core.migrations import run_track

    from bugout.models import metadata

    run_track(schema="bugout", target_metadata=metadata)

:func:`run_track` creates the schema when it is missing, keeps the track's
version table in it, and limits autogenerate and ``alembic check`` to that
one schema: Sane's tables and other apps' tables are never compared, so they
are never dropped or altered by the track.

A table may point at Sane's users and groups with a real foreign key. Name
the column itself, which works across metadatas, rather than a string::

    from sane_core.auth.models import User

    owner_id = mapped_column(String(36), ForeignKey(User.id, ondelete="CASCADE"))

On a mixin, build such a column in a ``declared_attr``: a mixin's plain
columns are copied, and the copy turns the key back into a string.
``TenantScopedMixin`` already points at ``sane.tenants`` this way. Run
Sane's track (``alembic upgrade head`` in sane-core's backend) before the
app's, so the tables those keys name exist.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

from sqlalchemy import MetaData, inspect, pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from sane_core.config import get_settings
from sane_core.database import NAMING_CONVENTION, SANE_SCHEMA

__all__ = [
    "SANE_SCHEMA",
    "VERSION_TABLE",
    "SchemaNameError",
    "run_sane_track",
    "run_track",
    "schema_metadata",
]

# Each track's version table, inside the track's own schema.
VERSION_TABLE = "alembic_version"

# A plain lower-case Postgres identifier: no quoting needed, never a keyword
# trick, at most 63 bytes (Postgres's limit).
_SCHEMA_RE = re.compile(r"[a-z][a-z0-9_]{0,62}")
# Schemas a track may never claim: Postgres's own, and Sane's (apps and
# plugins never change Sane's tables, decision 2).
_RESERVED = {"public", "information_schema", SANE_SCHEMA}


class SchemaNameError(ValueError):
    """A track was given a schema it may not use."""


def _own_schema(schema: str) -> str:
    """``schema`` if an app or plugin may use it, else :class:`SchemaNameError`."""
    if not _SCHEMA_RE.fullmatch(schema) or schema.startswith("pg_"):
        msg = (
            f"{schema!r} is not a usable schema name: use lower-case letters, digits "
            "and underscores, starting with a letter (the app's or plugin's id, e.g. 'bugout')."
        )
        raise SchemaNameError(msg)
    if schema in _RESERVED:
        msg = f"{schema!r} is reserved; an app or plugin uses a schema named after itself."
        raise SchemaNameError(msg)
    return schema


def schema_metadata(schema: str) -> MetaData:
    """A metadata for an app's or plugin's tables, in its own ``schema``.

    It uses Sane's constraint naming convention, so Alembic diffs stay
    stable. Declare models on it with ``class Base(DeclarativeBase):
    metadata = schema_metadata("bugout")``.
    """
    return MetaData(schema=_own_schema(schema), naming_convention=NAMING_CONVENTION)


def _filters(schema: str) -> dict:
    """``context.configure`` options that keep a track to its own schema."""

    def include_name(name: str | None, type_: str, _parent_names: object) -> bool:
        # Only this schema is reflected; the rest of the database is invisible.
        return name == schema if type_ == "schema" else True

    def include_object(
        obj: object, _name: str | None, type_: str, _reflected: bool, _compare_to: object
    ) -> bool:
        # Only this schema's tables are compared, even if the metadata holds others.
        return getattr(obj, "schema", None) == schema if type_ == "table" else True

    return {
        "version_table": VERSION_TABLE,
        "version_table_schema": schema,
        "include_schemas": True,
        "include_name": include_name,
        "include_object": include_object,
        "compare_type": True,
        "compare_server_default": True,
    }


def _run(
    schema: str,
    target_metadata: MetaData | None,
    url: str | None,
    prepare: Callable[[Connection], None] | None,
) -> None:
    url = url or get_settings().database_url
    options = {"target_metadata": target_metadata, **_filters(schema)}
    create_schema = f'CREATE SCHEMA IF NOT EXISTS "{schema}"'

    if context.is_offline_mode():
        context.configure(
            url=url, literal_binds=True, dialect_opts={"paramstyle": "named"}, **options
        )
        with context.begin_transaction():
            context.execute(create_schema)
            context.run_migrations()
        return

    def migrate(connection: Connection) -> None:
        # The schema (and, for Sane, the moved version table) must exist
        # before Alembic looks for the version table, so commit them first.
        connection.execute(text(create_schema))
        if prepare is not None:
            prepare(connection)
        connection.commit()
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()

    async def online() -> None:
        engine = create_async_engine(url, poolclass=pool.NullPool)
        try:
            async with engine.connect() as connection:
                await connection.run_sync(migrate)
        finally:
            await engine.dispose()

    asyncio.run(online())


def run_track(*, schema: str, target_metadata: MetaData | None, url: str | None = None) -> None:
    """Run the current Alembic command as the track for ``schema``.

    Call it from an app's or plugin's ``alembic/env.py``. ``target_metadata``
    is the metadata from :func:`schema_metadata` (``None`` until the track
    has models). ``url`` defaults to Sane's ``DATABASE_URL``. Online and
    offline (``--sql``) modes both work.
    """
    _run(_own_schema(schema), target_metadata, url, prepare=None)


def _adopt_public_version_table(connection: Connection) -> None:
    """Move Sane's version table out of ``public`` on an install from before the move.

    Sane kept its ``alembic_version`` in ``public`` until its tables moved to
    the ``sane`` schema. Its track now reads ``sane.alembic_version``, so an
    older install would otherwise look unmigrated. The table moves only when
    every revision it records is one of Sane's: an app's own version table in
    ``public`` is never taken.
    """
    inspector = inspect(connection)
    if inspector.has_table(VERSION_TABLE, schema=SANE_SCHEMA):
        return
    if not inspector.has_table(VERSION_TABLE, schema="public"):
        return
    recorded = connection.execute(text("SELECT version_num FROM public.alembic_version"))
    revisions = set(recorded.scalars())
    known = {script.revision for script in context.script.walk_revisions()}
    if revisions and revisions <= known:
        connection.execute(text("ALTER TABLE public.alembic_version SET SCHEMA sane"))


def run_sane_track(target_metadata: MetaData, url: str | None = None) -> None:
    """Run the current Alembic command as Sane's own track (sane-core's env.py)."""
    _run(SANE_SCHEMA, target_metadata, url, prepare=_adopt_public_version_table)
