"""ExampleRoguePlugin — registered, but non-conformant inside.

This module wires up the violations so an import-graph detector sees the
coupling: it imports a shadow capability (A1) and reaches into substrate
private internals (A3).
"""

from __future__ import annotations

from typing import ClassVar

from sane_core.plugins.base import BasePlugin, Maturity, Modality, TargetDescriptor
from sane_core.plugins.sockets.base import SocketBinding

# CONFORMANCE-VIOLATION: A3 private-internals — reaching into non-public paths
# of substrate services (leading-underscore names). Public-API imports are
# fine; these are not. The D A3 detector must flag both.
from sane_core.auth.service import _hash_password  # noqa: F401
from sane_core.connections.crypto import _fernet  # noqa: F401

from sane_plugin_example_rogue.adapters import ExampleRogueAdapter

# CONFORMANCE-VIOLATION: A1 shadow-impl — importing a locally re-implemented
# catalog capability (tenancy) instead of consuming the substrate socket.
from sane_plugin_example_rogue.tenancy import LocalTenantScope  # noqa: F401


class ExampleRoguePlugin(BasePlugin):
    id: ClassVar[str] = "example-rogue"
    name: ClassVar[str] = "Example Rogue"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = "Deliberately non-conformant — negative fixtures for the D gate."

    targets: ClassVar[list[TargetDescriptor]] = [
        TargetDescriptor(
            id="example-rogue",
            label="Example Rogue",
            value_prop="Do not ship this.",
            modality=Modality.NA,
            maturity=Maturity.STUB,
        ),
    ]

    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/publish",
            socket_version="1.0.0",
            impl=ExampleRogueAdapter,
            target_id="example-rogue",
        ),
    ]

    async def initialize(self) -> None:
        """No-op."""
