"""Socket host — spec registry, binding validation, resolution, fan-out dispatch.

All state is in-process (no tables, no migrations). Sockets are registered
by substrate code only; bindings arrive from the plugin loader; consumers
(``workspace.publisher`` / ``workspace.aggregator``) resolve and dispatch.

Error boundaries (ADR_S0013 §4): one fulfiller raising — in its factory or
in the dispatched call — yields ``FulfillerOutcome(ok=False)`` and never
aborts its siblings.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass

from sane_core.plugins.sockets.aggregate import AGGREGATE
from sane_core.plugins.sockets.base import (
    Cardinality,
    FulfillerContext,
    FulfillerOutcome,
    SocketBinding,
    SocketConfigurationError,
    SocketSpec,
    format_error_summary,
    is_compatible,
)
from sane_core.plugins.sockets.page_view import PAGE_VIEW
from sane_core.plugins.sockets.publish import PUBLISH

logger = logging.getLogger(__name__)

# Compat states computed at registration (data-model.md):
COMPAT_BOUND = "bound"
COMPAT_INCOMPATIBLE = "incompatible"
COMPAT_INVALID = "invalid"


@dataclass(eq=False)
class BindingRecord:
    """Host-held record for one declared binding (identity-hashed).

    ``compat`` is computed at registration: ``bound`` records resolve;
    ``incompatible`` / ``invalid`` records are excluded but surfaced on
    ``GET /api/v1/plugins`` (visible degradation, not an error).
    """

    plugin_id: str
    binding: SocketBinding
    compat: str
    detail: str = ""

    @property
    def impl_ref(self) -> str:
        """``module:Class`` reference string — pure data, never the object."""
        impl = self.binding.impl
        module = getattr(impl, "__module__", "?")
        qualname = getattr(impl, "__qualname__", repr(impl))
        return f"{module}:{qualname}"


class RouteCollisionError(SocketConfigurationError):
    """Two ROUTED bindings claim overlapping prefixes, or a plugin claims a
    substrate-reserved prefix. Deterministic startup error — never a silent
    first-registered-wins (ADR_S0016 §2 / FR-009)."""


@dataclass(eq=False)
class RouteTableEntry:
    """Host-internal route-table row for one bound ROUTED binding.

    ``prefix`` is normalized (leading slash, no trailing slash). Built once
    at load time from every ``bound`` ROUTED binding.
    """

    prefix: str
    plugin_id: str
    binding: BindingRecord


# Substrate-reserved top-level route prefixes a ROUTED plugin may never
# claim. SOURCE OF TRUTH: frontend/app/(app)/ top-level segments (plus
# auth/login outside the (app) group). UPDATE THIS whenever a new top-level
# (app)/ route lands (research.md R2) — a short, hand-maintained list, not
# introspected from the Next.js tree.
RESERVED_SUBSTRATE_PREFIXES: tuple[str, ...] = (
    "/dashboard",
    "/workspace",
    "/content",
    "/connections",
    "/registry",
    "/quarry",
    "/design-agent",
    "/themes",
    "/ledger",
    "/settings",
    "/account",
    "/auth",
    "/login",
)


_SOCKETS: dict[str, SocketSpec] = {}
_BINDINGS: dict[str, list[BindingRecord]] = {}
_DEFAULTS: dict[str, BindingRecord] = {}
# ROUTED route table: normalized prefix -> entry. Reserved prefixes seed the
# collision-check namespace so a plugin can never shadow a substrate route.
_ROUTE_TABLE: dict[str, RouteTableEntry] = {}
_RESERVED_PREFIXES: set[str] = set()


def register_socket(spec: SocketSpec) -> None:
    """Register a socket spec. Substrate-only; duplicate names raise."""
    if spec.name in _SOCKETS:
        msg = f"Socket {spec.name!r} is already registered (programming error)"
        raise SocketConfigurationError(msg)
    _SOCKETS[spec.name] = spec


def get_socket(name: str) -> SocketSpec | None:
    """Return the registered spec for this socket name, or None."""
    return _SOCKETS.get(name)


def register_default(spec: SocketSpec, binding: SocketBinding) -> BindingRecord:
    """Register the substrate default fulfiller for a SINGLETON socket.

    Resolved only when no plugin binding overrides it.
    """
    record = BindingRecord(plugin_id="sane-core", binding=binding, compat=COMPAT_BOUND)
    _DEFAULTS[spec.name] = record
    return record


def _append(socket_name: str, record: BindingRecord) -> None:
    """Append a binding record under its socket name (registration order)."""
    _BINDINGS.setdefault(socket_name, []).append(record)


def _classify_binding(plugin_id: str, binding: SocketBinding, spec: SocketSpec) -> BindingRecord:
    """Compute the compat state for one binding against a known spec.

    Version before structure — an impl built against a future socket MAJOR
    legitimately may not match today's protocol, so version skew is the
    truthful signal. Returns the record; never appends and never raises the
    SINGLETON/ROUTED cardinality errors (those are the caller's concern).
    """
    try:
        compatible = is_compatible(spec.version, binding.socket_version)
    except ValueError as exc:
        return BindingRecord(plugin_id, binding, COMPAT_INVALID, str(exc))

    if not compatible:
        # Structural check skipped entirely: an impl built against a future
        # socket MAJOR legitimately may not match today's protocol — version
        # skew is the truthful signal.
        return BindingRecord(
            plugin_id,
            binding,
            COMPAT_INCOMPATIBLE,
            detail=(
                f"built against socket version {binding.socket_version}, "
                f"host provides {spec.version}"
            ),
        )

    structurally_ok = False
    structural_detail = ""
    try:
        structurally_ok = isinstance(binding.impl, type) and issubclass(binding.impl, spec.protocol)
        if not structurally_ok:
            structural_detail = (
                f"{binding.impl!r} does not satisfy protocol {spec.protocol.__name__!r}"
            )
    except TypeError as exc:
        structural_detail = f"structural check failed: {exc}"

    if not structurally_ok:
        return BindingRecord(plugin_id, binding, COMPAT_INVALID, structural_detail)

    return BindingRecord(plugin_id, binding, COMPAT_BOUND)


def bind(plugin_id: str, binding: SocketBinding) -> BindingRecord:
    """Validate + record one manifest ``fulfills`` entry.

    Classification order (version before structure):

    - unknown socket name              -> compat="invalid", excluded, surfaced
    - unparseable ``socket_version``   -> compat="invalid", excluded, surfaced
    - version incompatible (R8)        -> compat="incompatible", excluded,
      surfaced (structural check skipped entirely)
    - failed ``issubclass`` structural -> compat="invalid", excluded, surfaced
    - SINGLETON second compatible      -> SocketConfigurationError (startup error)
    - otherwise                        -> compat="bound"

    ROUTED sockets take the :func:`bind_routed` path (the loader dispatches
    on ``spec.cardinality``) — this function's SINGLETON/FANOUT logic is
    unchanged.
    """
    spec = _SOCKETS.get(binding.socket)
    if spec is None:
        record = BindingRecord(
            plugin_id=plugin_id,
            binding=binding,
            compat=COMPAT_INVALID,
            detail=f"unknown socket {binding.socket!r}",
        )
        _append(binding.socket, record)
        return record

    record = _classify_binding(plugin_id, binding, spec)

    if record.compat == COMPAT_BOUND and spec.cardinality is Cardinality.SINGLETON:
        existing = [r for r in _BINDINGS.get(spec.name, []) if r.compat == COMPAT_BOUND]
        if existing:
            msg = (
                f"Socket {spec.name!r} is SINGLETON: already fulfilled by plugin "
                f"{existing[0].plugin_id!r}; second compatible fulfiller from "
                f"plugin {plugin_id!r} is a startup error"
            )
            raise SocketConfigurationError(msg)

    _append(spec.name, record)
    return record


# ---------------------------------------------------------------------------
# ROUTED cardinality — route table build / collision-check / resolve
# (ADR_S0016 §2, contracts/page-view-protocol.md)
# ---------------------------------------------------------------------------


def _normalize_prefix(prefix: str) -> str:
    """Normalize to a leading slash, no trailing slash (``/showroom``)."""
    p = prefix.strip()
    if not p.startswith("/"):
        p = "/" + p
    if len(p) > 1 and p.endswith("/"):
        p = p.rstrip("/")
    return p


def _overlaps(a: str, b: str) -> bool:
    """True when one prefix is a path-segment prefix of the other.

    ``/a`` overlaps ``/a`` and ``/a/b`` but not ``/ab`` — segment
    boundaries only.
    """
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def register_reserved_prefixes(prefixes: Iterable[str]) -> None:
    """Seed the collision-check namespace with substrate-owned prefixes.

    Substrate-only. Idempotent (set union). A ROUTED binding overlapping any
    reserved prefix is a startup error (ADR_S0016 §2).
    """
    for prefix in prefixes:
        _RESERVED_PREFIXES.add(_normalize_prefix(prefix))


def bind_routed(plugin_id: str, binding: SocketBinding) -> BindingRecord:
    """Bind one ROUTED ``fulfills`` entry and insert it into the route table.

    - route_prefix is None                 -> compat="invalid", excluded, surfaced
    - version/structure invalid             -> classified exactly as :func:`bind`
    - prefix collides with another bound
      ROUTED prefix, or a reserved prefix   -> RouteCollisionError (startup error)
    - otherwise                             -> compat="bound"; inserted under prefix

    A new branch, not a rewrite of :func:`bind`'s SINGLETON/FANOUT paths.
    """
    spec = _SOCKETS.get(binding.socket)
    if spec is None:
        record = BindingRecord(
            plugin_id=plugin_id,
            binding=binding,
            compat=COMPAT_INVALID,
            detail=f"unknown socket {binding.socket!r}",
        )
        _append(binding.socket, record)
        return record

    record = _classify_binding(plugin_id, binding, spec)
    if record.compat != COMPAT_BOUND:
        _append(spec.name, record)
        return record

    if binding.route_prefix is None:
        record = BindingRecord(
            plugin_id=plugin_id,
            binding=binding,
            compat=COMPAT_INVALID,
            detail="ROUTED binding requires a route_prefix (ADR_S0016 §2)",
        )
        _append(spec.name, record)
        return record

    prefix = _normalize_prefix(binding.route_prefix)

    for reserved in sorted(_RESERVED_PREFIXES):
        if _overlaps(prefix, reserved):
            msg = (
                f"Plugin {plugin_id!r} claims route_prefix {prefix!r} which collides "
                f"with substrate-reserved prefix {reserved!r} — never a plugin route "
                f"shadowing a substrate route (ADR_S0016 §2)"
            )
            raise RouteCollisionError(msg)

    for existing_prefix, entry in _ROUTE_TABLE.items():
        if _overlaps(prefix, existing_prefix):
            msg = (
                f"Plugin {plugin_id!r} claims route_prefix {prefix!r} which overlaps "
                f"prefix {existing_prefix!r} already owned by plugin "
                f"{entry.plugin_id!r} — overlapping prefixes are a startup error, "
                f"never a silent first-registered-wins (ADR_S0016 §2)"
            )
            raise RouteCollisionError(msg)

    _append(spec.name, record)
    _ROUTE_TABLE[prefix] = RouteTableEntry(prefix=prefix, plugin_id=plugin_id, binding=record)
    return record


def resolve_page_view(path: str) -> RouteTableEntry | None:
    """Longest-matching-prefix lookup against the route table.

    Returns None when no plugin claims ``path`` (the frontend catch-all
    falls through to normal not-found handling, FR-013). Bindings from
    disabled/failed/incompatible plugins are absent by construction — they
    never reach the ``bound`` state that inserts a route-table entry (FR-011).
    """
    if not path:
        return None
    normalized = _normalize_prefix(path)
    best: RouteTableEntry | None = None
    for prefix, entry in _ROUTE_TABLE.items():
        matches = normalized == prefix or normalized.startswith(prefix + "/")
        if matches and (best is None or len(prefix) > len(best.prefix)):
            best = entry
    return best


def resolve(spec: SocketSpec) -> list[BindingRecord]:
    """Return the resolvable bindings for this socket.

    FANOUT: all ``bound`` bindings, deterministic order (plugin id, then
    target id). SINGLETON: the single bound fulfiller, or the substrate
    default when no plugin overrides. Excluded (incompatible / invalid)
    bindings never appear.
    """
    records = [r for r in _BINDINGS.get(spec.name, []) if r.compat == COMPAT_BOUND]
    records.sort(key=lambda r: (r.plugin_id, r.binding.target_id or ""))

    if spec.cardinality is Cardinality.SINGLETON:
        if len(records) > 1:
            plugin_ids = ", ".join(r.plugin_id for r in records)
            msg = (
                f"Socket {spec.name!r} is SINGLETON but has multiple bound fulfillers: {plugin_ids}"
            )
            raise SocketConfigurationError(msg)
        if not records:
            default = _DEFAULTS.get(spec.name)
            return [default] if default is not None else []
    return records


def records_for_plugin(plugin_id: str) -> list[BindingRecord]:
    """All binding records (any compat state) declared by one plugin."""
    out: list[BindingRecord] = []
    for records in _BINDINGS.values():
        out.extend(r for r in records if r.plugin_id == plugin_id)
    out.sort(key=lambda r: (r.binding.socket, r.binding.target_id or ""))
    return out


def resolve_for_connection_type(spec: SocketSpec, connection_type: object) -> BindingRecord | None:
    """Map a ConnectionType to the bound binding whose target declares it.

    v1 enablement rule (research R6): a target is enabled ⟺ a Connection
    of one of its ``connection_types`` exists — the caller holds the
    Connection; this helper finds the binding for its type.
    """
    from sane_core.plugins import registry  # noqa: PLC0415 — local import avoids a module cycle

    for record in resolve(spec):
        plugin_cls = registry.get(record.plugin_id)
        if plugin_cls is None:
            continue
        for target in getattr(plugin_cls, "targets", []):
            if target.id == record.binding.target_id and connection_type in target.connection_types:
                return record
    return None


async def dispatch_fanout(
    spec: SocketSpec,
    call: Callable[[object], Awaitable[object]],
    *,
    contexts: Mapping[BindingRecord, FulfillerContext] | None = None,
) -> list[FulfillerOutcome]:
    """Build each fulfiller via its binding factory and await ``call`` concurrently.

    Each fulfiller runs inside the error boundary (ADR_S0013 §4): one
    fulfiller raising (constructor or call) yields
    ``FulfillerOutcome(ok=False, error=...)`` and never aborts the others.
    Outcome order matches :func:`resolve` order.

    When ``contexts`` is provided, only the records present in it are
    dispatched (the consumer selects its enabled targets); otherwise every
    resolvable binding is dispatched with an empty context.
    """
    records = resolve(spec)
    if contexts is not None:
        records = [r for r in records if r in contexts]

    async def _run(record: BindingRecord) -> FulfillerOutcome:
        ctx = contexts[record] if contexts is not None else FulfillerContext()
        try:
            fulfiller = record.binding.build(ctx)
            result = await call(fulfiller)
        except Exception as exc:
            logger.warning(
                "socket.fulfiller_failed socket=%s plugin=%s target=%s reason=%s",
                spec.name,
                record.plugin_id,
                record.binding.target_id,
                type(exc).__name__,
            )
            return FulfillerOutcome(
                plugin_id=record.plugin_id,
                target_id=record.binding.target_id,
                ok=False,
                error=format_error_summary(exc),
            )
        return FulfillerOutcome(
            plugin_id=record.plugin_id,
            target_id=record.binding.target_id,
            ok=True,
            result=result,
        )

    if not records:
        return []
    return list(await asyncio.gather(*(_run(r) for r in records)))


def reset_for_testing() -> None:
    """Reset host state: bindings, defaults, route table, and socket specs.

    The core socket catalog (``core/publish`` + ``core/aggregate`` +
    ``core/page-view``) is re-registered and the reserved-prefix namespace
    re-seeded so the substrate surface survives a reset.
    """
    _BINDINGS.clear()
    _DEFAULTS.clear()
    _SOCKETS.clear()
    _ROUTE_TABLE.clear()
    _RESERVED_PREFIXES.clear()
    register_socket(PUBLISH)
    register_socket(AGGREGATE)
    register_socket(PAGE_VIEW)
    register_reserved_prefixes(RESERVED_SUBSTRATE_PREFIXES)
