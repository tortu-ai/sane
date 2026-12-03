"""Socket ``core/aggregate`` v1.0.0 — FANOUT (contracts/socket-protocols.md).

Changing the Protocol signature, removing/renaming the socket, or changing
its cardinality is sane-core MAJOR (pre-1.0: 0.x minor + CHANGELOG
``BREAKING`` + upgrade note). New stats fields land
optional-with-default only (socket MINOR).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from sane_core.plugins.sockets.base import Cardinality, SocketSpec


@dataclass(frozen=True)
class PlatformStats:
    """Normalized stats. Missing metrics stay None — 'no data' != 'zero'."""

    source: str
    views: int | None = None
    subscribers: int | None = None
    engagement: float | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    detail: str = ""


@runtime_checkable
class StatsSource(Protocol):
    """One platform stats can be pulled from."""

    async def get_stats(self) -> PlatformStats: ...


AGGREGATE = SocketSpec(
    name="core/aggregate",
    version="1.0.0",
    cardinality=Cardinality.FANOUT,
    protocol=StatsSource,
)
