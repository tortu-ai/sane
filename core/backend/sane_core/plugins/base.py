"""BasePlugin ABC + shared schemas.

Extended by feature 002 (plugin host): target descriptors (ADR_S0004),
socket bindings (ADR_S0003), optional plugin routers, and a shutdown hook
(ADR_S0013). All additions are optional/defaulted — existing plugins are
unaffected (sane-core MINOR).
"""

from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar

from sane_core.connections.models import ConnectionType
from sane_core.plugins.sockets.base import SocketBinding

if TYPE_CHECKING:
    from fastapi import APIRouter
    from procrastinate import Blueprint

    from sane_core.demo.registry import DemoSeeder


@dataclass(frozen=True)
class PluginNavItem:
    label: str
    path: str
    icon: str | None = None


class Modality(enum.StrEnum):
    """Where a target runs (ADR_S0004 §3). Cloud targets MUST declare connection_types."""

    LOCAL = "local"
    CLOUD = "cloud"
    NA = "na"


class Maturity(enum.StrEnum):
    """Honest labeling so UIs can gray out stubs (ADR_S0004 §3)."""

    REAL = "real"
    STUB = "stub"
    PLANNED = "planned"


@dataclass(frozen=True)
class TargetDescriptor:
    """One destination/source a capability plugin exposes (ADR_S0004 §3).

    ``id`` is stable lowercase-kebab; removing/renaming it is plugin MAJOR
    (ADR_S0004 §5). ``connection_types`` names the substrate Connection
    types whose credentials the target consumes — **v1 enablement rule**:
    target enabled ⟺ a Connection of one of these types exists. Declared
    ≠ enabled.
    """

    id: str
    label: str
    value_prop: str
    modality: Modality
    connection_types: list[ConnectionType] = field(default_factory=list)
    maturity: Maturity = Maturity.REAL


@dataclass(frozen=True)
class PluginManifest:
    """Public manifest for a registered plugin.

    Exposed via GET /api/v1/plugins — used by the frontend to render the
    sidebar entry + capability introspection.

    ``capabilities`` is **Deprecated** (removal at 1.0, ADR_S0013 §3) —
    socket ``fulfills`` and ``targets`` supersede it.
    """

    id: str
    name: str
    version: str
    description: str
    required_connections: list[ConnectionType] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    nav: list[PluginNavItem] = field(default_factory=list)
    fulfills: list[SocketBinding] = field(default_factory=list)
    targets: list[TargetDescriptor] = field(default_factory=list)


class BasePlugin(ABC):
    """Abstract base class every Tier 4 plugin subclasses.

    Subclasses set ``id`` / ``name`` / ``version`` / ``required_connections`` /
    ``capabilities`` / ``nav`` / ``fulfills`` / ``targets`` as ClassVars. The
    registry introspects these to build the manifest response; the plugin is
    instantiated lazily via :meth:`initialize` when a route first handles a
    request for it.

    Optional host hooks (feature 002):
    - ``api_router`` — mounted by the host inside a route error boundary
      (research R7); ``api_prefix`` empty ⇒ ``/api/v1/plugins/{id}``.
    - ``fulfills`` — socket bindings, validated + bound by the loader.
    - ``shutdown()`` — called on app teardown, per-plugin error-isolated.
    - ``job_blueprint()`` — background tasks and periodic tasks, added to
      Sane's job app under the plugin's id (``sane_core.jobs``).
    - ``demo_seeder()`` — fake rows for demo mode, seeded and wiped with
      Sane's demo data (``sane_core.demo``).
    """

    id: ClassVar[str]
    name: ClassVar[str]
    version: ClassVar[str]
    description: ClassVar[str] = ""
    required_connections: ClassVar[list[ConnectionType]] = []
    # Deprecated (removal at 1.0, ADR_S0013 §3): use ``fulfills``/``targets``.
    capabilities: ClassVar[list[str]] = []
    nav: ClassVar[list[PluginNavItem]] = []
    fulfills: ClassVar[list[SocketBinding]] = []
    targets: ClassVar[list[TargetDescriptor]] = []
    api_router: ClassVar[APIRouter | None] = None
    api_prefix: ClassVar[str] = ""

    @classmethod
    def manifest(cls) -> PluginManifest:
        """Return the public manifest for this plugin."""
        return PluginManifest(
            id=cls.id,
            name=cls.name,
            version=cls.version,
            description=cls.description,
            required_connections=list(cls.required_connections),
            capabilities=list(cls.capabilities),
            nav=list(cls.nav),
            fulfills=list(cls.fulfills),
            targets=list(cls.targets),
        )

    @abstractmethod
    async def initialize(self) -> None:
        """Per-request initialization hook.

        Plugins that need setup (DB lookups, HTTP client creation) do it here
        rather than in ``__init__`` so the registry stays cheap.
        """
        raise NotImplementedError

    @classmethod
    def job_blueprint(cls) -> Blueprint | None:
        """Return this plugin's background tasks, or None (the default) for none.

        Build a fresh procrastinate ``Blueprint`` on each call: a blueprint can
        join only one job app. Its tasks are named ``<plugin id>:<task>``.
        """
        return None

    @classmethod
    def demo_seeder(cls) -> DemoSeeder | None:
        """Return this plugin's demo seeder, or None (the default) for none.

        Used only with ``DEMO`` on: the demo seed calls it after Sane's own
        demo rows exist, and the reset calls its ``wipe`` first. See
        docs/DEMO.md.
        """
        return None

    async def shutdown(self) -> None:  # noqa: B027 — deliberate no-op default, not abstract
        """App-teardown hook. Default no-op.

        Called by the host in load order during lifespan teardown; a raising
        hook is logged and never blocks the remaining hooks (ADR_S0013 §5).
        """
