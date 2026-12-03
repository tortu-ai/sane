"""ExampleWidgetPlugin — the registered plugin declaration.

Discovered by the plugin host via the ``sane.plugins`` entry point in
pyproject.toml (ADR_S0013); registered by ``sane_core.plugins.loader``. The
host introspects the ClassVars below to build the public manifest served at
``GET /api/v1/plugins``, and validates + binds ``fulfills`` against the
substrate socket at load time.

Everything imported from the substrate comes from sane-core's PUBLIC plugin
surface — ``sane_core.plugins.base`` and ``sane_core.plugins.sockets.*``. No
substrate reach-ins, no private paths (Conformance Contract A3).
"""

from __future__ import annotations

from typing import ClassVar

from sane_core.plugins.base import BasePlugin, Maturity, Modality, TargetDescriptor
from sane_core.plugins.sockets.base import SocketBinding

from sane_plugin_example_widget.adapters import ExampleWidgetAdapter


class ExampleWidgetPlugin(BasePlugin):
    id: ClassVar[str] = "example-widget"
    name: ClassVar[str] = "Example Widget"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = (
        "Example Widget — a registered Sane plugin scaffolded by "
        "`sane new-plugin`. Replace this stub capability with your own."
    )

    # Targets — the destinations/sources this plugin exposes (ADR_S0004 §3).
    # ``STUB`` maturity labels this honestly until you implement it.
    targets: ClassVar[list[TargetDescriptor]] = [
        TargetDescriptor(
            id="example-widget",
            label="Example Widget",
            value_prop="TODO: describe what this target does.",
            modality=Modality.NA,
            maturity=Maturity.STUB,
        ),
    ]

    # Socket bindings — how the substrate wires your fulfiller in. This stub
    # fulfills the substrate's ``core/publish`` socket so the conformance test
    # is green from the start; swap it for the socket your capability actually
    # implements (see CONFORMANCE.md → Axis A).
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/publish",
            socket_version="1.0.0",
            impl=ExampleWidgetAdapter,
            target_id="example-widget",
        ),
    ]

    async def initialize(self) -> None:
        """Per-request setup hook (DB lookups, HTTP client creation).

        Nothing to do for the stub — the registry stays cheap and this runs
        lazily before the first request the plugin handles.
        """
