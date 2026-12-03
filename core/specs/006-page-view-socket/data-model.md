# Data Model: Frontend Page-Delivery Socket (`core/page-view`)

**Feature**: 006-page-view-socket | **Date**: 2026-07-10

No database tables are added or modified by this feature — every entity below is
in-process host state (frozen dataclasses / enums), exactly like the
`core/publish`/`core/aggregate` sockets spec 002 shipped. Alembic is untouched.

## Extended socket primitives (`backend/app/plugins/sockets/base.py`)

### `Cardinality` (enum) — gains one value

| Value | Meaning |
|---|---|
| `SINGLETON` | *(unchanged)* At most one fulfiller resolves; second compatible fulfiller is a startup error. |
| `FANOUT` | *(unchanged)* Many fulfillers; consumers call all of them, each inside the host error boundary. |
| `ROUTED` | **New.** Many fulfillers, each claiming one or more path prefixes; a request resolves to the single fulfiller whose prefix matches (longest-match). Two fulfillers claiming overlapping prefixes, or a fulfiller claiming a substrate-reserved prefix, is a startup error — the same class of failure as a SINGLETON duplicate. |

### `SocketBinding` (frozen dataclass) — gains one optional field

| Field | Type | Notes |
|---|---|---|
| `socket` | `str` | *(unchanged)* |
| `socket_version` | `str` | *(unchanged)* |
| `impl` | `type` | *(unchanged)* |
| `target_id` | `str \| None` | *(unchanged)* |
| `factory` | `Callable[[FulfillerContext], object] \| None` | *(unchanged)* |
| `route_prefix` | `str \| None` | **New, default `None`.** Required (non-`None`) for any binding on a `ROUTED` socket; ignored for `FANOUT`/`SINGLETON` bindings. Additive field — every existing `core/publish`/`core/aggregate` binding is unaffected (sane-core MINOR). |

Invariant (new, `ROUTED`-only): at bind time, a `ROUTED` binding with
`route_prefix=None` is `invalid` (excluded, surfaced) — a `ROUTED` fulfiller MUST
declare what it owns.

## `core/page-view` v1.0.0 — `ROUTED` (`backend/app/plugins/sockets/page_view.py`)

### `PageContext` (dataclass)

| Field | Type | Notes |
|---|---|---|
| `plugin_id` | `str` | The resolved fulfiller's plugin id. |
| `path` | `str` | The full matched request path (e.g. `/showroom/publish`), not just the prefix. |
| `query` | `dict[str, str]` | Query params, verbatim. |
| `principal` | `Principal \| None` | The authenticated principal, reusing whatever the substrate's existing auth dependency already produces — no new auth model (spec.md Assumptions). |

Carries no credentials; safe to log with `path`/`plugin_id` only (never `query` or
`principal` wholesale, mirroring `FulfillerContext`'s existing never-logged
discipline for anything that might carry sensitive values).

### `PageSchema` (frozen dataclass) — the versioned wire shape

| Field | Type | Notes |
|---|---|---|
| `schema_version` | `str` | `"1.0"` for this spec. Independent of the socket's own SemVer (`core/page-view` version), same separation `SocketSpec.version` already keeps from `sane-core`'s own version. |
| `title` | `str` | Page title (nav breadcrumb / `<title>` tag source). |
| `blocks` | `list[Block]` | Ordered top-level block tree. |

Superset discipline (ADR_S0003 §1): new optional fields land as socket MINOR;
removing/renaming `schema_version`/`title`/`blocks` or narrowing their meaning is
socket MAJOR = sane-core MAJOR (ADR_S0001 §1).

### `Block` — the v1 vocabulary (frozen dataclasses, closed allow-list)

| Block | Key fields | Notes |
|---|---|---|
| `Section` | `blocks: list[Block]` | Groups child blocks; purely structural. |
| `Heading` | `text: str`, `level: int = 2` | |
| `Prose` | `markdown: str` | **Sanitized on render** — raw HTML/script stripped (FR-004); this dataclass carries the *source* Markdown, sanitization happens in the renderer, not at construction, so the contract stays "plugin ships data" not "plugin ships pre-sanitized data" (trusting a plugin's own sanitization would defeat the point). |
| `Card` | `title: str \| None`, `blocks: list[Block]` | |
| `Callout` | `tone: Literal["info","warn","success","error"]`, `blocks: list[Block]` | |
| `StatusBadge` | `maturity: Maturity` | Renders the *existing* `Maturity` enum (`app.plugins.base.Maturity` — REAL/STUB/PLANNED, ADR_S0004 §3) — no new enum, this block is a view onto data the substrate already models. |
| `Grid` | `columns: int`, `blocks: list[Block]` | |
| `Button` | `label: str`, `href: str`, `external: bool = False` | Internal route link by default; `external=True` renders visibly external (FR-005) and is never auto-followed. |
| `ButtonRow` | `buttons: list[Button]` | |
| `Image` | `src: str`, `alt: str` | By URL or a substrate asset id — resolution rule TBD in research.md if asset-id form is needed for v1; URL form is sufficient for the showroom (User Story 4). |
| `List` | `items: list[str]`, `ordered: bool = False` | |
| `Divider` | *(no fields)* | |
| `EmbedRoute` | `route: str` | Mounts an **existing substrate route** inline — the escape hatch (ADR_S0016 §3) for "reuse `/workspace` or `/connections`" without reimplementing them. `route` MUST resolve to a real substrate route; an unresolvable one degrades like an unknown block (FR-006), never a blank screen. |

Any `type` outside this table is *unknown* by definition — the renderer's
responsibility (frontend, not this data model) is to degrade it to a visible
placeholder rather than fail the whole page (FR-006).

### `PageView` (Protocol)

```python
async def render(self, ctx: PageContext) -> PageSchema: ...
```

One method. Structurally validated by the *existing* `host.bind()` machinery
exactly like `PublishTarget.publish` / `StatsSource.get_stats` — no new validation
path.

### `PAGE_VIEW` (`SocketSpec` constant)

`SocketSpec(name="core/page-view", version="1.0.0", cardinality=Cardinality.ROUTED,
protocol=PageView)`.

## Host route table (`backend/app/plugins/sockets/host.py` — extended)

### `RouteTableEntry` (new, host-internal)

| Field | Type | Notes |
|---|---|---|
| `prefix` | `str` | Normalized (leading slash, no trailing slash) path prefix a plugin owns. |
| `plugin_id` | `str` | Owning plugin. |
| `binding` | `BindingRecord` | The bound `core/page-view` binding for this prefix. |

Built once at load time (alongside the existing per-binding `bind()` calls) from
every `compat="bound"` `ROUTED` binding. Reserved substrate paths (`/workspace`,
`/connections`, `/dashboard`, `/account`, `/settings`, `/registry`, `/quarry`,
`/themes`, `/design-agent`, `/ledger`, `/content`, `/auth`, `/login` — the existing
`app/(app)/*` top-level segments, confirmed against the frontend tree read during
this planning pass) are pre-seeded into the collision-check namespace so a plugin
can never claim one, per ADR_S0016 §2.

### Resolution rule

`resolve_page_view(path: str) -> RouteTableEntry | None` — longest-matching-prefix
lookup; returns `None` when no plugin claims the path (frontend falls through to
normal not-found handling, FR-013). Bindings from disabled/failed/incompatible
plugins are absent from the table by construction (they never reach the `bound`
compat state, same rule as every other socket's resolution — no special-casing
needed, spec.md FR-011).

## Wire contract (`GET /api/v1/plugins/{id}/page?path=<route>`)

Request: `id` (plugin id, path param), `path` (the matched route, query param —
carried so the host can build an accurate `PageContext.path` even though the
endpoint itself is namespaced under `{id}`).

Response: the serialized `PageSchema` — a Pydantic v2 wire model
(`PageSchemaPublic`) mirroring the internal frozen-dataclass shape field-for-field
(same "internal dataclass, Pydantic at the wire boundary" split ADR_S0003 §1
already establishes for every other socket's public exposure). Full shape:
[contracts/page-view-protocol.md](./contracts/page-view-protocol.md).

Error cases: unknown `id` → 404 (existing plugin-lookup behavior); `id` known but
not a `core/page-view` fulfiller for the given `path` → 404 (path not owned by this
plugin); `render()` raises → 500 via the *existing* `_route_boundary`, scoped to
the plugin id, no stack trace leaked (spec.md Edge Cases).

## Compatibility & versioning summary

| Change | Classification |
|---|---|
| Add `Cardinality.ROUTED` | Additive enum value — sane-core MINOR |
| Add `SocketBinding.route_prefix` (optional, default `None`) | Additive field — sane-core MINOR |
| Add `core/page-view` v1.0.0 socket | New socket — sane-core MINOR (no existing socket touched) |
| Add v1 block vocabulary | New, closed for v1 — future additions are socket MINOR; removing/renaming a block is socket MAJOR |
| Add `GET /api/v1/plugins/{id}/page` | New endpoint — additive to the public API surface, same MINOR classification spec 002 used for extending `GET /api/v1/plugins` |
