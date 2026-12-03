"""Socket contract primitives — SocketSpec, bindings, fulfiller shapes.

Sockets are named, typed, versioned extension points (ADR_S0003). The
substrate registers :class:`SocketSpec`s; plugins declare
:class:`SocketBinding`s in ``BasePlugin.fulfills``; the host validates and
resolves them (``sane_core.plugins.sockets.host``).

Everything here is stdlib-only (Constitution V): frozen dataclasses, enums,
``typing.Protocol`` classes live in the per-socket catalog modules.
"""

from __future__ import annotations

import enum
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import httpx


class SocketConfigurationError(RuntimeError):
    """Raised for socket misconfiguration that must abort startup.

    Duplicate socket names, or a second compatible fulfiller on a
    SINGLETON socket (contracts/plugins-api.md startup-failure table).
    """


class Cardinality(enum.Enum):
    """How many fulfillers a socket admits.

    SINGLETON — at most one fulfiller resolves; a second compatible
    fulfiller is a startup error; the substrate default resolves when no
    plugin overrides.
    FANOUT — many fulfillers; consumers call all of them, each inside the
    host error boundary.
    ROUTED — many fulfillers, each claiming one or more path prefixes; a
    request resolves to the single fulfiller whose prefix matches
    (longest-match). Two fulfillers claiming overlapping prefixes, or a
    fulfiller claiming a substrate-reserved prefix, is a startup error —
    the same class of failure as a SINGLETON duplicate (ADR_S0016 §2).
    """

    SINGLETON = "singleton"
    FANOUT = "fanout"
    ROUTED = "routed"


@dataclass(frozen=True)
class SocketSpec:
    """One named, typed, versioned extension point.

    ``name`` is namespaced lowercase-kebab (``core/<noun>`` for substrate
    sockets: ``core`` names sane-core, the package that defines them, not a
    plugin folder) and stable forever — rename = MAJOR (ADR_S0001 §1).
    ``version`` is the socket's own SemVer, independent of sane-core's.
    ``protocol`` is the ``@runtime_checkable`` ``typing.Protocol``
    fulfillers must satisfy.
    """

    name: str
    version: str
    cardinality: Cardinality
    protocol: type


@dataclass
class FulfillerContext:
    """Consumer-supplied construction context for one dispatch.

    Carries no host state; never persisted; never logged (it holds
    decrypted credentials).
    """

    credentials: dict = field(default_factory=dict)
    http_client: httpx.AsyncClient | None = None
    target_id: str | None = None


@dataclass(frozen=True)
class SocketBinding:
    """One plugin-declared fulfillment of a socket (``BasePlugin.fulfills``).

    ``impl`` is the implementation class — validated at registration via
    ``issubclass(impl, spec.protocol)`` (research R6). ``factory`` builds
    the fulfiller instance at dispatch time; the default constructs
    ``impl(credentials, http_client=...)`` (the ``PlatformAdapter``
    convention). ``target_id`` links the binding to one of the plugin's
    ``TargetDescriptor``s (ADR_S0004 §3); ``None`` for target-less
    fulfillers.
    """

    socket: str
    socket_version: str
    impl: type
    target_id: str | None = None
    factory: Callable[[FulfillerContext], object] | None = None
    # Required (non-None) for ROUTED bindings; ignored for FANOUT/SINGLETON.
    # Additive, default None — every existing core/publish / core/aggregate
    # binding is unaffected (sane-core MINOR, ADR_S0016 §2 / FR-008).
    route_prefix: str | None = None

    def build(self, ctx: FulfillerContext) -> object:
        """Instantiate the fulfiller for one dispatch."""
        if self.factory is not None:
            return self.factory(ctx)
        return self.impl(ctx.credentials, http_client=ctx.http_client)


@dataclass(frozen=True)
class FulfillerOutcome:
    """Per-fulfiller result returned by ``host.dispatch_fanout``."""

    plugin_id: str
    target_id: str | None
    ok: bool
    result: Any | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# SemVer parse + compatibility rule (research R8 — caret semantics, stdlib)
# ---------------------------------------------------------------------------


def parse_semver(version: str) -> tuple[int, int, int]:
    """Parse ``MAJOR.MINOR.PATCH`` (pre-release/build metadata ignored).

    Raises ValueError on anything that isn't three dot-separated integers.
    """
    core = version.strip().split("+", 1)[0].split("-", 1)[0]
    parts = core.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        msg = f"Invalid SemVer string: {version!r}"
        raise ValueError(msg)
    return int(parts[0]), int(parts[1]), int(parts[2])


def is_compatible(host_version: str, binding_version: str) -> bool:
    """Caret-semantics compatibility (research R8).

    - compatible ⟺ same MAJOR and host socket MINOR ≥ binding MINOR;
    - while sockets are 0.x: same MAJOR.MINOR required.
    """
    h_major, h_minor, _ = parse_semver(host_version)
    b_major, b_minor, _ = parse_semver(binding_version)
    if h_major != b_major:
        return False
    if h_major == 0:
        return h_minor == b_minor
    return h_minor >= b_minor


# ---------------------------------------------------------------------------
# Secret-free error summary (research R3 — FR-015)
# ---------------------------------------------------------------------------

_MAX_SUMMARY_CHARS = 500


def format_error_summary(exc: BaseException) -> str:
    """Exception class + message + last frame, capped at 500 chars.

    Never includes local variables — plugin code handles decrypted
    credentials (FR-015 / Constitution III). Full tracebacks belong in
    server logs only, never in API responses or stored status rows.
    """
    frames = traceback.extract_tb(exc.__traceback__)
    location = ""
    if frames:
        last = frames[-1]
        location = f" ({Path(last.filename).name}:{last.lineno})"
    summary = f"{type(exc).__name__}: {exc}{location}"
    return summary[:_MAX_SUMMARY_CHARS]
