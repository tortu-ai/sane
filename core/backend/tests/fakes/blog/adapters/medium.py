"""Medium adapter — STUB (fake fulfiller, restored from bbda598^)."""

from __future__ import annotations

from typing import ClassVar

from sane_core.connections.models import ConnectionType
from tests.fakes.blog.adapters.base import (
    PlatformAdapter,
    PlatformStats,
    PublishResult,
    SaneContent,
)


class MediumAdapter(PlatformAdapter):
    connection_type: ClassVar[ConnectionType] = ConnectionType.PLATFORM_MEDIUM

    async def publish(self, payload: SaneContent) -> PublishResult:
        return PublishResult(ok=False, detail="Medium publish is a stub.")

    async def get_stats(self) -> PlatformStats:
        return PlatformStats(source=self.connection_type.value, detail="Medium stats are a stub.")
