# Contract: `core/page-view` Protocol + Host Route-Table API

**Feature**: 006-page-view-socket | **Date**: 2026-07-10

Per ADR_S0001 §1: changing `PageView`'s signature, removing/renaming a v1 block, or
changing `ROUTED`'s resolution semantics is sane-core **MAJOR** (pre-1.0: 0.x minor
+ CHANGELOG `BREAKING` + upgrade note in `sane-dev/upgrades/`). Adding an optional
block, an optional `PageSchema`/`Block` field, is **MINOR**. This contract is a
Protocol, never an ABC (ADR_S0003 §3) — conformance is judged structurally
(`issubclass`) plus, for authors, via the substrate's `assert_fulfills` helper
(already shipped, spec 002 T028) unchanged.

## Module layout (ADR_S0003 §2 canonical path — additions only)

```text
backend/app/plugins/
├── sockets/
│   ├── base.py            # MODIFY: + Cardinality.ROUTED, + SocketBinding.route_prefix
│   ├── host.py             # MODIFY: + route table build/collision-check/resolve
│   └── page_view.py        # NEW — this contract
├── loader.py               # MODIFY: mount GET /api/v1/plugins/{id}/page
└── router.py                # MODIFY: the endpoint handler
```

## Socket `core/page-view` v1.0.0 — `ROUTED`

```python
# backend/app/plugins/sockets/page_view.py  (sane-core owns this)
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from app.plugins.base import Maturity
from app.plugins.sockets.base import Cardinality, SocketSpec


# ---------------------------------------------------------------------------
# Request context
# ---------------------------------------------------------------------------


@dataclass
class PageContext:
    """Per-request resolution context. Never logged wholesale (may carry a
    request-scoped principal — no credentials, unlike FulfillerContext)."""

    plugin_id: str
    path: str
    query: dict[str, str] = field(default_factory=dict)
    principal: object | None = None  # substrate's existing authenticated-principal type


# ---------------------------------------------------------------------------
# v1 block vocabulary — closed allow-list (FR-002, data-model.md)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Heading:
    text: str
    level: int = 2


@dataclass(frozen=True)
class Prose:
    """Sanitized on render (FR-004) — this dataclass carries source Markdown;
    the renderer strips raw HTML/script, never the plugin."""

    markdown: str


@dataclass(frozen=True)
class StatusBadge:
    """Renders the existing Maturity enum (app.plugins.base) — no new vocabulary."""

    maturity: Maturity


@dataclass(frozen=True)
class Button:
    label: str
    href: str
    external: bool = False  # externally-labeled, never auto-navigated (FR-005)


@dataclass(frozen=True)
class ButtonRow:
    buttons: list[Button] = field(default_factory=list)


@dataclass(frozen=True)
class Image:
    src: str
    alt: str


@dataclass(frozen=True)
class List:
    items: list[str] = field(default_factory=list)
    ordered: bool = False


@dataclass(frozen=True)
class Divider:
    pass


@dataclass(frozen=True)
class EmbedRoute:
    """Mounts an existing SUBSTRATE route inline (ADR_S0016 §3 escape hatch).
    Never a plugin-served page — an unresolvable route degrades like an
    unknown block (FR-006)."""

    route: str


@dataclass(frozen=True)
class Callout:
    tone: Literal["info", "warn", "success", "error"]
    blocks: list["Block"] = field(default_factory=list)


@dataclass(frozen=True)
class Card:
    title: str | None = None
    blocks: list["Block"] = field(default_factory=list)


@dataclass(frozen=True)
class Grid:
    columns: int
    blocks: list["Block"] = field(default_factory=list)


@dataclass(frozen=True)
class Section:
    blocks: list["Block"] = field(default_factory=list)


Block = (
    Section | Heading | Prose | Card | Callout | StatusBadge | Grid | Button
    | ButtonRow | Image | List | Divider | EmbedRoute
)


# ---------------------------------------------------------------------------
# The page itself
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PageSchema:
    """Superset data shape (ADR_S0003 §1) — new fields land optional-with-default
    (socket MINOR); narrowing/removing a field is socket MAJOR."""

    schema_version: str
    title: str
    blocks: list[Block] = field(default_factory=list)


@runtime_checkable
class PageView(Protocol):
    """Renders one plugin-owned route to a declarative PageSchema. Returns
    data, never markup — the property that keeps plugin code out of the
    browser (ADR_S0016 §5)."""

    async def render(self, ctx: PageContext) -> PageSchema: ...


PAGE_VIEW = SocketSpec(
    name="core/page-view",
    version="1.0.0",
    cardinality=Cardinality.ROUTED,
    protocol=PageView,
)
```

## Extended `Cardinality` + `SocketBinding` (`sockets/base.py`)

```python
class Cardinality(enum.Enum):
    SINGLETON = "singleton"
    FANOUT = "fanout"
    ROUTED = "routed"  # NEW — see host route-table API below


@dataclass(frozen=True)
class SocketBinding:
    socket: str
    socket_version: str
    impl: type
    target_id: str | None = None
    factory: Callable[[FulfillerContext], object] | None = None
    route_prefix: str | None = None  # NEW — required (non-None) for ROUTED bindings
```

## Host route-table API (`backend/app/plugins/sockets/host.py` — additions)

```python
class RouteCollisionError(SocketConfigurationError):
    """Two ROUTED bindings claim overlapping prefixes, or a plugin claims a
    substrate-reserved prefix. Deterministic startup error — never a silent
    first-registered-wins (FR-009)."""


def register_reserved_prefixes(prefixes: Iterable[str]) -> None:
    """Substrate-only. Seeds the collision-check namespace with the app's own
    top-level route segments (e.g. /workspace, /connections, /dashboard) so a
    ROUTED binding can never shadow a substrate route."""


def bind_routed(plugin_id: str, binding: SocketBinding) -> BindingRecord:
    """Extends bind() for ROUTED sockets:
    - route_prefix is None                 -> compat="invalid", excluded, surfaced
    - route_prefix collides with another
      bound ROUTED binding's prefix, or a
      reserved substrate prefix             -> raise RouteCollisionError (startup
                                                error, like SINGLETON duplicate)
    - otherwise                            -> compat="bound"; inserted into the
                                                route table under its prefix
    Called by the loader in place of bind() when spec.cardinality is ROUTED;
    non-ROUTED sockets are unaffected — this is a new branch, not a rewrite of
    bind()'s existing SINGLETON/FANOUT paths.
    """


def resolve_page_view(path: str) -> RouteTableEntry | None:
    """Longest-matching-prefix lookup against the route table built by
    bind_routed(). Returns None when no plugin claims `path` (the frontend
    catch-all falls through to normal not-found handling, FR-013). Bindings
    from disabled/failed/incompatible plugins are absent by construction —
    same rule as resolve() for every other cardinality (FR-011)."""
```

Consumer usage (the new shape this feature fixes, mirroring ADR_S0003 §6's
existing `dispatch_fanout` usage pattern for `core/publish`):

```python
# backend/app/plugins/router.py  (new endpoint)
from app.plugins.sockets import host
from app.plugins.sockets.page_view import PageContext

@router.get("/plugins/{plugin_id}/page")
async def get_plugin_page(plugin_id: str, path: str, principal=Depends(current_principal)):
    entry = host.resolve_page_view(path)
    if entry is None or entry.plugin_id != plugin_id:
        raise HTTPException(status_code=404, detail="No page registered for this path")
    ctx = PageContext(plugin_id=plugin_id, path=path, principal=principal)
    fulfiller = entry.binding.binding.build(FulfillerContext())  # ROUTED impls take no credentials by default
    schema = await fulfiller.render(ctx)  # runs inside the EXISTING _route_boundary
    return PageSchemaPublic.from_internal(schema)
```

`PageSchemaPublic`-style wire translation stays with the router (data-model.md
"Wire contract"); the boundary itself is host machinery already proven by spec 002.

## Conformance

Plugin authors run the *existing* `assert_fulfills(ShowroomView, PAGE_VIEW)` helper
(`backend/app/plugins/sockets/testing.py`, shipped spec 002 T028) unchanged — it
already does presence + signature comparison for any Protocol, `PageView` included.
No new conformance tooling is needed for this feature.

## Plugin-side declaration contract

```python
# sane-plugins/companion/showroom/sane_plugin_showroom/plugin.py
class ShowroomPlugin(BasePlugin):
    id = "showroom"
    ...
    fulfills = [
        SocketBinding(
            socket="core/page-view", socket_version="1.0.0",
            impl=ShowroomView, route_prefix="/showroom",
        ),
    ]
```

Rules restated from ADR_S0016 (binding on implementers):

- `render()` returns data, never markup — a `PageView` implementation MUST NOT
  construct HTML strings; if it needs to compose text, it composes `Block`
  instances.
- One `route_prefix` claim per `ROUTED` binding; a plugin with multiple
  independent page trees declares multiple bindings, each with its own prefix.
- Credentials are not a `PageView`'s concern — `PageContext` carries a principal,
  never decrypted credentials (unlike `FulfillerContext`, which exists for
  `FANOUT` sockets like `core/publish` that do need them).
