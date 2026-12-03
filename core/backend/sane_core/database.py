"""Async SQLAlchemy engine and session factory.

All models inherit from :class:`Base`. Sessions are provided via :func:`get_db`
as a FastAPI dependency.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any, NoReturn, TypeVar

from sqlalchemy import JSON, DateTime, MetaData, Select, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, QueryableAttribute, mapped_column
from sqlalchemy.orm.properties import MappedColumn

from sane_core.config import get_settings

# -----------------------------------------------------------------------------
# Naming convention — consistent constraint names for predictable Alembic diffs
# -----------------------------------------------------------------------------

# ``ix`` names the table and column, not the column's label: a label carries
# the schema (``sane_users_email``), and index names stay as they were before
# Sane's tables moved into the ``sane`` schema.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# A JSON document column: JSONB on Postgres (indexable, compact). Sane runs
# only on Postgres; the plain-JSON base type is kept so the column type the
# existing migrations render stays the same. Use it for every new JSON column;
# see docs/DATA_MODEL.md.
JSONDocument = JSON().with_variant(JSONB(), "postgresql")


# Sane's own tables live in this Postgres schema (docs/DATA_MODEL.md,
# decision 1). An app's or plugin's tables live in a schema of their own and
# are migrated as their own Alembic track (``sane_core.migrations``).
SANE_SCHEMA = "sane"


class Base(DeclarativeBase):
    """Declarative base for Sane's own ORM models.

    Its metadata puts every table, and every foreign key that names a table
    without a schema, in the ``sane`` schema. Apps and plugins don't build on
    this base: they use :func:`sane_core.migrations.schema_metadata` for a
    metadata in their own schema.
    """

    metadata = MetaData(schema=SANE_SCHEMA, naming_convention=NAMING_CONVENTION)


def timestamp_column(*, server_default_now: bool = True) -> MappedColumn[datetime]:
    """Return a timezone-aware DateTime column with sensible defaults.

    Used for ``created_at`` and ``updated_at`` across every model per
    architecture doc §Implementation Rules → Database.
    """
    kwargs: dict = {"nullable": False}
    if server_default_now:
        kwargs["default"] = lambda: datetime.now(UTC)
    return mapped_column(DateTime(timezone=True), **kwargs)


def uuid7() -> uuid.UUID:
    """A UUIDv7 (RFC 9562): a 48-bit Unix millisecond timestamp, then 74 random bits.

    Ids sort by creation time, which keeps primary-key indexes compact, and the
    random part makes them unguessable. Python adds ``uuid.uuid7`` only in 3.14,
    so Sane makes its own. Ids are not secrets: never use one as a token.
    """
    unix_ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")  # 80 bits; 74 are kept
    value = (unix_ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76  # version 7
    value |= ((rand >> 62) & 0xFFF) << 64  # rand_a, 12 bits
    value |= 0b10 << 62  # RFC 9562 variant
    value |= rand & ((1 << 62) - 1)  # rand_b, 62 bits
    return uuid.UUID(int=value)


def new_uuid() -> str:
    """Return a fresh UUIDv7 string: the ``String(36)`` primary-key convention."""
    return str(uuid7())


# -----------------------------------------------------------------------------
# Shared declarative mixins (P6 — consolidated onto the substrate)
# -----------------------------------------------------------------------------
# One canonical definition of the column conventions that were previously
# hand-rolled per model (and per app — CF + mytheon both grew their own copies).
# Models compose the mixins they need; the columns they emit are byte-for-byte
# what the ad-hoc definitions produced, so schemas + Alembic diffs are unchanged.


class UUIDMixin:
    """A surrogate ``id`` primary key: ``String(36)`` defaulting to a UUIDv7 string."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    """``created_at`` + ``updated_at`` (timezone-aware, ``updated_at`` auto-bumps)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class SoftDeleteMixin:
    """Sane's one soft-delete rule: a nullable ``deleted_at`` marker.

    A row is live while ``deleted_at`` is ``None``. Deleting it sets
    ``deleted_at`` (:meth:`soft_delete`) and keeps the row, so whatever points
    at it stays attributable. Reads leave deleted rows out:
    :func:`sane_core.tenancy.filter.scope_to_tenant` does it for group-owned
    tables, and :func:`exclude_deleted` does it for any other query. See the
    table rules in ``docs/DATA_MODEL.md``.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    @property
    def is_deleted(self) -> bool:
        """True once the row has been soft-deleted."""
        return self.deleted_at is not None

    def soft_delete(self, *, now: datetime | None = None) -> bool:
        """Mark the row deleted; returns False (and changes nothing) if it already was."""
        if self.deleted_at is not None:
            return False
        self.deleted_at = now or datetime.now(UTC)
        return True


_S = TypeVar("_S", bound=Select[Any])


def is_soft_deletable(model: type) -> bool:
    """True if ``model`` follows the soft-delete rule (it has a ``deleted_at`` column)."""
    return isinstance(getattr(model, "deleted_at", None), QueryableAttribute)


def exclude_deleted(stmt: _S, model: type) -> _S:
    """Leave soft-deleted rows of ``model`` out of ``stmt``.

    A no-op for a table without ``deleted_at``, so a shared query helper can
    call it on any model.
    """
    if not is_soft_deletable(model):
        return stmt
    return stmt.where(model.deleted_at.is_(None))  # type: ignore[attr-defined]


class ProvenanceMixin:
    """A short ``provenance`` tag recording how a row came to exist."""

    provenance: Mapped[str] = mapped_column(String(20), nullable=False)


# -----------------------------------------------------------------------------
# Engine + session factory
# -----------------------------------------------------------------------------


class _EngineState:
    """Container for the lazy-initialized engine + session factory.

    Using a class attribute avoids the ``global`` statement lint warning while
    preserving the lazy-initialization behavior we want for tests.
    """

    engine: AsyncEngine | None = None
    sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _init_engine() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        echo=settings.debug and not settings.is_test,
        future=True,
    )
    sessionmaker = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, sessionmaker


def get_engine() -> AsyncEngine:
    """Return the process-wide async engine, initializing on first call."""
    if _EngineState.engine is None:
        _EngineState.engine, _EngineState.sessionmaker = _init_engine()
    return _EngineState.engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the process-wide async session factory, initializing on first call."""
    if _EngineState.sessionmaker is None:
        _EngineState.engine, _EngineState.sessionmaker = _init_engine()
    return _EngineState.sessionmaker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a transactional async session.

    Commits on success; rolls back on any exception. Always closes.

    Commit-before-raise convention (P6)
    -----------------------------------
    Because this dependency rolls back on *any* propagating exception, a handler
    that must BOTH persist a write (an audit row, a state transition) AND then
    signal an error to the client cannot simply ``raise`` — the raise would
    discard the write. Two supported patterns keep the write durable:

    * Return an error *response* object instead of raising (the firewall/admin
      surfaces do this — see :func:`sane_core.tenancy.errors.error_response`);
      returning is not an exception, so the commit still runs.
    * When you genuinely need to raise, call :func:`commit_before_raise` to
      flush the durable work first, then raise.
    """
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def commit_before_raise(session: AsyncSession, exc: BaseException) -> NoReturn:
    """Commit ``session``'s pending work, THEN raise ``exc``.

    The escape hatch for the commit-before-raise convention documented on
    :func:`get_db`: use it when a route has performed a write that must survive
    even though the request is about to end in an error. Committing first means
    :func:`get_db`'s rollback-on-exception never reaches the durable rows.
    """
    await session.commit()
    raise exc


async def reset_engine() -> None:
    """Dispose the engine and clear the module-level singletons.

    Used in test teardown so tests can swap DATABASE_URL per run.
    """
    if _EngineState.engine is not None:
        await _EngineState.engine.dispose()
    _EngineState.engine = None
    _EngineState.sessionmaker = None
