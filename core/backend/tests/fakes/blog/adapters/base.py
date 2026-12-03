"""Adapter ABC + data shapes for the fake blog fulfillers.

Restored from the pre-extraction ``app.workspace.adapters.base`` (commit
bbda598^) so the socket tests have a concrete fulfiller to bind. The
shapes mirror the ``core/publish`` / ``core/aggregate`` catalog dataclasses
field for field.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

import httpx

from sane_core.connections.models import ConnectionType


@dataclass(frozen=True)
class SaneContent:
    """Input shape every adapter receives."""

    id: str
    slug: str
    title: str
    summary: str | None
    body_markdown: str
    body_html: str
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PublishResult:
    """Return from ``adapter.publish()``."""

    ok: bool
    external_id: str | None = None
    external_url: str | None = None
    detail: str = ""


@dataclass(frozen=True)
class PlatformStats:
    """Normalized stats shape returned by ``adapter.get_stats()``."""

    source: str
    views: int | None = None
    subscribers: int | None = None
    engagement: float | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    detail: str = ""


class PlatformAdapter(ABC):
    """Base class for the fake Tier 3 adapters."""

    connection_type: ClassVar[ConnectionType]
    capabilities: ClassVar[list[str]] = []

    def __init__(self, credentials: dict, http_client: httpx.AsyncClient | None = None):
        self.credentials = credentials
        self._http_client = http_client

    @abstractmethod
    async def publish(self, payload: SaneContent) -> PublishResult:
        raise NotImplementedError

    @abstractmethod
    async def get_stats(self) -> PlatformStats:
        raise NotImplementedError
