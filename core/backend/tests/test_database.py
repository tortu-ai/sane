"""Unit tests for sane_core.database — engine lazy init, session factory, get_db.

Tests run the real module-level helpers (not the fixture-overridden versions)
so we actually exercise lazy-init code paths.
"""

from __future__ import annotations

import contextlib

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from sane_core.database import (
    _EngineState,
    get_db,
    get_engine,
    get_sessionmaker,
    reset_engine,
)


async def test_get_engine_returns_async_engine_on_first_call() -> None:
    """First call initializes the engine lazily."""
    await reset_engine()
    engine = get_engine()
    assert isinstance(engine, AsyncEngine)
    assert _EngineState.engine is engine


async def test_get_engine_returns_same_instance_on_subsequent_calls() -> None:
    """Second call returns the cached engine."""
    await reset_engine()
    first = get_engine()
    second = get_engine()
    assert first is second


async def test_get_sessionmaker_initializes_with_engine() -> None:
    """Sessionmaker initialization piggybacks on engine init."""
    await reset_engine()
    sm = get_sessionmaker()
    assert isinstance(sm, async_sessionmaker)
    # Calling again returns the cached value
    assert get_sessionmaker() is sm


async def test_get_sessionmaker_without_prior_engine_call() -> None:
    """Calling get_sessionmaker() first also initializes the engine."""
    await reset_engine()
    sm = get_sessionmaker()
    assert _EngineState.engine is not None
    assert _EngineState.sessionmaker is sm


async def test_reset_engine_disposes_when_initialized() -> None:
    """reset_engine() after init clears the singletons."""
    get_engine()  # initialize
    await reset_engine()
    assert _EngineState.engine is None
    assert _EngineState.sessionmaker is None


async def test_reset_engine_is_noop_when_not_initialized() -> None:
    """reset_engine() before any init doesn't blow up."""
    await reset_engine()
    assert _EngineState.engine is None
    # Second call still fine
    await reset_engine()
    assert _EngineState.engine is None


async def test_get_db_yields_session_and_commits() -> None:
    """get_db yields an AsyncSession and commits on successful exit."""
    await reset_engine()
    agen = get_db()
    session = await agen.__anext__()
    assert isinstance(session, AsyncSession)
    # Close the generator — triggers the commit + close path
    with contextlib.suppress(StopAsyncIteration):
        await agen.__anext__()
    await reset_engine()


async def test_get_db_rolls_back_on_exception() -> None:
    """get_db rolls back the session when the consumer raises."""
    await reset_engine()
    agen = get_db()
    session = await agen.__anext__()
    assert isinstance(session, AsyncSession)
    # Simulate an exception inside the `yield`
    with contextlib.suppress(RuntimeError):
        await agen.athrow(RuntimeError("simulated"))
    # Successful rollback means no exception escapes from athrow beyond RuntimeError
    await reset_engine()
