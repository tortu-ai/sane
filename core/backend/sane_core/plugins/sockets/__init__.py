"""Socket registry package (ADR_S0003 §2 — canonical path).

Importing this package registers the substrate socket catalog
(``core/publish`` + ``core/aggregate``) with the host.

Re-exports the contract surface plugins and consumers import:
``host``, :class:`SocketSpec`, :class:`Cardinality`,
:class:`SocketBinding`, :class:`FulfillerContext`,
:class:`FulfillerOutcome`, :class:`SocketConfigurationError`.
"""

from __future__ import annotations

from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.aggregate import AGGREGATE
from sane_core.plugins.sockets.base import (
    Cardinality,
    FulfillerContext,
    FulfillerOutcome,
    SocketBinding,
    SocketConfigurationError,
    SocketSpec,
)
from sane_core.plugins.sockets.page_view import PAGE_VIEW
from sane_core.plugins.sockets.publish import PUBLISH

__all__ = [
    "AGGREGATE",
    "PAGE_VIEW",
    "PUBLISH",
    "Cardinality",
    "FulfillerContext",
    "FulfillerOutcome",
    "SocketBinding",
    "SocketConfigurationError",
    "SocketSpec",
    "host",
]

# Register the v1 catalog at import (tasks.md T007). Guarded so a re-import
# after host.reset_for_testing() (which re-registers the core specs itself)
# never double-registers.
if host.get_socket(PUBLISH.name) is None:
    host.register_socket(PUBLISH)
if host.get_socket(AGGREGATE.name) is None:
    host.register_socket(AGGREGATE)
if host.get_socket(PAGE_VIEW.name) is None:
    host.register_socket(PAGE_VIEW)
# Seed the reserved-prefix collision namespace (research.md R2). Idempotent.
host.register_reserved_prefixes(host.RESERVED_SUBSTRATE_PREFIXES)
