"""Fake publish + aggregate plugins (shape of bbda598^ ``blog_targets.py``).

The v0.4.0 ``blog-targets`` built-in split into two plugins: ``publish``
binds the three adapters to ``core/publish`` and ``aggregate`` binds them
to ``core/aggregate``. Both declare the same three targets, because the
host maps a connection type to a binding through the owning plugin's
targets.
"""

from __future__ import annotations

from typing import ClassVar

from sane_core.connections.models import ConnectionType
from sane_core.plugins.base import BasePlugin, Maturity, Modality, TargetDescriptor
from sane_core.plugins.sockets.base import SocketBinding
from tests.fakes.blog.adapters.ghost import GhostAdapter
from tests.fakes.blog.adapters.medium import MediumAdapter
from tests.fakes.blog.adapters.substack import SubstackAdapter

_SOCKET_VERSION = "1.0.0"
_ADAPTERS = {"ghost": GhostAdapter, "substack": SubstackAdapter, "medium": MediumAdapter}

TARGETS: list[TargetDescriptor] = [
    TargetDescriptor(
        id="ghost",
        label="Ghost",
        modality=Modality.CLOUD,
        maturity=Maturity.REAL,
        value_prop="Publish to a Ghost blog via the Admin API.",
        connection_types=[ConnectionType.PLATFORM_GHOST],
    ),
    TargetDescriptor(
        id="substack",
        label="Substack",
        modality=Modality.CLOUD,
        maturity=Maturity.STUB,
        value_prop="Substack publishing stub.",
        connection_types=[ConnectionType.PLATFORM_SUBSTACK],
    ),
    TargetDescriptor(
        id="medium",
        label="Medium",
        modality=Modality.CLOUD,
        maturity=Maturity.STUB,
        value_prop="Medium publishing stub.",
        connection_types=[ConnectionType.PLATFORM_MEDIUM],
    ),
]


def _bindings(socket: str) -> list[SocketBinding]:
    return [
        SocketBinding(socket=socket, socket_version=_SOCKET_VERSION, impl=impl, target_id=tid)
        for tid, impl in _ADAPTERS.items()
    ]


class PublishPlugin(BasePlugin):
    id: ClassVar[str] = "publish"
    name: ClassVar[str] = "Publish (test fake)"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = "Test-only core/publish fulfiller for Ghost, Substack, Medium."
    targets: ClassVar[list[TargetDescriptor]] = TARGETS
    fulfills: ClassVar[list[SocketBinding]] = _bindings("core/publish")

    async def initialize(self) -> None:
        return None


class AggregatePlugin(BasePlugin):
    id: ClassVar[str] = "aggregate"
    name: ClassVar[str] = "Aggregate (test fake)"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = "Test-only core/aggregate fulfiller for Ghost, Substack, Medium."
    targets: ClassVar[list[TargetDescriptor]] = TARGETS
    fulfills: ClassVar[list[SocketBinding]] = _bindings("core/aggregate")

    async def initialize(self) -> None:
        return None
