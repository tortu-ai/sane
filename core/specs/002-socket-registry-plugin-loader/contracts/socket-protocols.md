# Contract: Socket Protocols + Host Python API

**Feature**: 002-socket-registry-plugin-loader | **Date**: 2026-07-04

This is the substrate-contract surface plugins pin against. Per ADR_S0001 §1:
changing any Protocol signature below, removing/renaming a socket, or changing a
cardinality is sane-core **MAJOR** (pre-1.0: 0.x minor + CHANGELOG `BREAKING` +
upgrade note in `sane-dev/upgrades/`). Adding a socket, or an optional
field/manifest member, is **MINOR**.

All contracts are Protocols, never ABCs (ADR_S0003 §3). Optional ABC helpers may be
exported for plumbing convenience; conformance is judged against the Protocol only.
Substrate code never imports plugin code.

## Module layout (ADR_S0003 §2 — canonical path)

```text
backend/app/plugins/
├── base.py            # BasePlugin + PluginManifest (+ fulfills/targets/api_router/shutdown)
├── registry.py        # plugin registry (register() unchanged)
├── loader.py          # NEW — entry-point discovery, pin gate, statuses, route mounting
├── router.py          # GET /api/v1/plugins (extended)
├── schemas.py         # public Pydantic schemas (extended)
├── sockets/
│   ├── __init__.py    # re-exports: host, SocketSpec, Cardinality, SocketBinding
│   ├── base.py        # SocketSpec, Cardinality, SocketBinding, FulfillerContext/Outcome
│   ├── host.py        # socket registry + resolve() + dispatch_fanout()
│   ├── publish.py     # core/publish — PublishTarget, PublishPayload, PublishResult, PUBLISH
│   ├── aggregate.py   # core/aggregate — StatsSource, PlatformStats, AGGREGATE
│   └── testing.py     # assert_fulfills conformance helper
└── builtin/
    ├── design_agent.py    # entry-point exposed (decorator registration removed)
    └── blog_targets.py    # NEW — capability plugin wrapping the workspace adapters
```

## Socket `core/publish` v1.0.0 — FANOUT

```python
# backend/app/plugins/sockets/publish.py  (sane-core owns this)
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from app.plugins.sockets.base import Cardinality, SocketSpec


@dataclass(frozen=True)
class PublishPayload:
    """Superset content shape — SaneContent's fields verbatim (research R10)."""

    id: str
    slug: str
    title: str
    summary: str | None
    body_markdown: str
    body_html: str
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    external_id: str | None = None
    external_url: str | None = None
    detail: str = ""


@runtime_checkable
class PublishTarget(Protocol):
    """One destination content can fan out to."""

    async def publish(self, payload: PublishPayload) -> PublishResult: ...


PUBLISH = SocketSpec(
    name="core/publish",
    version="1.0.0",
    cardinality=Cardinality.FANOUT,
    protocol=PublishTarget,
)
```

## Socket `core/aggregate` v1.0.0 — FANOUT

```python
# backend/app/plugins/sockets/aggregate.py  (sane-core owns this)
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from app.plugins.sockets.base import Cardinality, SocketSpec


@dataclass(frozen=True)
class PlatformStats:
    """Normalized stats. Missing metrics stay None — 'no data' != 'zero'."""

    source: str
    views: int | None = None
    subscribers: int | None = None
    engagement: float | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    detail: str = ""


@runtime_checkable
class StatsSource(Protocol):
    """One platform stats can be pulled from."""

    async def get_stats(self) -> PlatformStats: ...


AGGREGATE = SocketSpec(
    name="core/aggregate",
    version="1.0.0",
    cardinality=Cardinality.FANOUT,
    protocol=StatsSource,
)
```

## Host resolution API (`backend/app/plugins/sockets/host.py`)

```python
def register_socket(spec: SocketSpec) -> None
    # Substrate-only. Duplicate socket name -> raise (programming error).

def bind(plugin_id: str, binding: SocketBinding) -> BindingRecord
    # Called by the loader for each manifest `fulfills` entry.
    # - unknown socket name          -> record compat="invalid", exclude, surface
    # - issubclass(impl, protocol) fails -> compat="invalid", exclude, surface
    # - version incompatible (R8)    -> compat="incompatible", exclude, surface
    # - SINGLETON second compatible fulfiller -> startup error
    # - otherwise                    -> compat="bound"

def resolve(spec: SocketSpec) -> list[BindingRecord]
    # FANOUT: all `bound` bindings, deterministic order (plugin id, then target id).
    # SINGLETON: the single bound fulfiller, or the substrate default if registered
    # and no plugin overrides; raises SocketConfigurationError on duplicates.
    # Bindings from disabled/failed/skipped plugins never appear.

async def dispatch_fanout(
    spec: SocketSpec,
    call: Callable[[object], Awaitable[object]],   # e.g. lambda t: t.publish(payload)
    *,
    contexts: Mapping[BindingRecord, FulfillerContext] | None = None,
) -> list[FulfillerOutcome]
    # Builds each fulfiller via binding.factory(ctx), awaits `call(fulfiller)`
    # concurrently, each inside the error boundary (ADR_S0013 §4): one fulfiller
    # raising (constructor or call) yields FulfillerOutcome(ok=False, error=...)
    # and never aborts the others. Outcome order matches resolve() order.
```

Consumer usage (the shape ADR_S0003 §6 fixes):

```python
from app.plugins.sockets import host
from app.plugins.sockets.publish import PUBLISH, PublishPayload

outcomes = await host.dispatch_fanout(
    PUBLISH, lambda t: t.publish(payload), contexts=ctx_by_binding
)
```

`PublicationAttempt`-style outcome persistence stays with the consumer
(publisher.py); the boundary itself is host machinery.

## Conformance helper (`backend/app/plugins/sockets/testing.py`)

```python
def assert_fulfills(impl: type, spec: SocketSpec) -> None
    # 1. issubclass(impl, spec.protocol)  — presence (what the host checks at runtime)
    # 2. inspect.signature comparison per Protocol method — parameter names, kinds,
    #    and async-ness must match (what runtime_checkable CANNOT see, ADR_S0003 §3)
    # Raises AssertionError with a precise diff on mismatch.
```

Plugin authors run this in their own suites against their pinned sane-core; sane-core
runs it against every builtin fulfiller.

## Plugin-side declaration contract

Entry point (in the plugin package's own `pyproject.toml` — ADR_S0013 §2):

```toml
[project.entry-points."sane.plugins"]
socials = "sane_plugin_socials.plugin:SocialsPlugin"
```

sane-core's own built-ins use the identical mechanism (this feature adds them):

```toml
# sane-core backend/pyproject.toml
[project.entry-points."sane.plugins"]
design-agent = "app.plugins.builtin.design_agent:DesignAgentPlugin"
blog-targets = "app.plugins.builtin.blog_targets:BlogTargetsPlugin"
```

Fulfillment + target declaration (on the `BasePlugin` subclass):

```python
class BlogTargetsPlugin(BasePlugin):
    id = "blog-targets"
    ...
    targets = [
        TargetDescriptor(id="ghost", label="Ghost", modality=Modality.CLOUD,
                         maturity=Maturity.REAL,
                         value_prop="Publish to your self-hosted or Ghost(Pro) blog via the Admin API.",
                         connection_types=[ConnectionType.PLATFORM_GHOST]),
        # substack (STUB), medium (STUB) ...
    ]
    fulfills = [
        SocketBinding(socket="core/publish",   socket_version="1.0.0",
                      impl=GhostAdapter, target_id="ghost"),
        SocketBinding(socket="core/aggregate", socket_version="1.0.0",
                      impl=GhostAdapter, target_id="ghost"),
        # ... one publish + one aggregate binding per target
    ]
```

Rules restated from the ADRs (binding on implementers):

- The Protocol is the contract; subclassing any exported ABC helper is optional and
  never checked (ADR_S0003 §3).
- Fulfillers are the **targets**; the fan-out engine is the **consumer** — the
  publisher resolves the socket, it does not fulfill it (ADR_S0003 §5).
- One fulfiller per enabled target on FANOUT sockets; SINGLETON plugins fulfill once
  and route internally (ADR_S0004 §3).
- Credentials are never an adapter's concern to store: they arrive decrypted in the
  `FulfillerContext` from the substrate's Connections service (ADR_S0004 §4).
