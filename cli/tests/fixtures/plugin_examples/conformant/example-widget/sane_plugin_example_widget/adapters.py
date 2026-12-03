"""Fulfiller adapters — the classes that satisfy a substrate socket Protocol.

``ExampleWidgetAdapter`` fulfills sane-core's ``core/publish`` socket
(``sane_core.plugins.sockets.publish.PublishTarget``). ``tests/test_conformance.py``
verifies it against that Protocol with the substrate's own ``assert_fulfills``
helper, so drift is caught in your suite — not at a user's boot.

Replace this stub with your capability's real fulfiller. Keep credentials OUT of
the class: the substrate decrypts the Connection and hands them in per-dispatch
via ``FulfillerContext`` (the default binding factory calls
``impl(credentials, http_client=...)``). Reach trust boundaries only through the
substrate gates you inherit — never author your own (Conformance Contract B3).
"""

from __future__ import annotations

from sane_core.plugins.sockets.publish import PublishPayload, PublishResult


class ExampleWidgetAdapter:
    """A stub ``core/publish`` fulfiller — reports success without publishing."""

    def __init__(self, credentials: dict | None = None, *, http_client=None) -> None:
        # The substrate owns secret decryption AND the egress client (B-axis
        # gates). A fulfiller RECEIVES them; it never reads secrets itself nor
        # opens its own client of record.
        self._credentials = credentials or {}
        self._http_client = http_client

    async def publish(self, payload: PublishPayload) -> PublishResult:
        """Fulfill ``core/publish``. Replace with your real implementation."""
        return PublishResult(
            ok=True,
            external_id=payload.id,
            detail="stub fulfiller — example-widget did not actually publish",
        )
