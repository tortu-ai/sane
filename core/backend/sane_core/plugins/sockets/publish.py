"""Socket ``core/publish`` v1.0.0 — FANOUT (contracts/socket-protocols.md).

Changing the Protocol signature, removing/renaming the socket, or changing
its cardinality is sane-core MAJOR (pre-1.0: 0.x minor + CHANGELOG
``BREAKING`` + upgrade note). New payload fields land
optional-with-default only (socket MINOR).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from sane_core.plugins.sockets.base import Cardinality, SocketSpec


@dataclass(frozen=True)
class PublishPayload:
    """Superset content shape — SaneContent's fields verbatim (research R10)."""

    id: str
    slug: str
    title: str
    summary: str | None
    body_markdown: str
    body_html: str
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    external_id: str | None = None
    external_url: str | None = None
    detail: str = ""


@runtime_checkable
class PublishTarget(Protocol):
    """One destination content can fan out to."""

    async def publish(self, payload: PublishPayload) -> PublishResult: ...


PUBLISH = SocketSpec(
    name="core/publish",
    version="1.0.0",
    cardinality=Cardinality.FANOUT,
    protocol=PublishTarget,
)
