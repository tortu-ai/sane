"""A valid ``core/publish`` fulfiller — the ONE conformant part of this rogue
package, kept clean on purpose so the detectors flag only the planted
violations in the sibling modules, not incidental noise here.
"""

from __future__ import annotations

from sane_core.plugins.sockets.publish import PublishPayload, PublishResult


class ExampleRogueAdapter:
    def __init__(self, credentials: dict | None = None, *, http_client=None) -> None:
        self._credentials = credentials or {}
        self._http_client = http_client

    async def publish(self, payload: PublishPayload) -> PublishResult:
        return PublishResult(ok=True, external_id=payload.id, detail="rogue stub")
