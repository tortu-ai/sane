# Feature Specification: Frontend Page-Delivery Socket (`core/page-view`)

**Feature Branch**: `006-page-view-socket`

**Created**: 2026-07-10

**Status**: Draft

**Input**: User description: "Implement ADR_S0016 (Accepted 2026-07-07): a new
substrate socket, `core/page-view`, through which a pure-Python plugin delivers a
page as declarative data (a versioned `PageSchema`) instead of shipping React. Add
the `ROUTED` cardinality (route-prefix-keyed fulfiller resolution). Ship the
substrate-side consumer in the same release: a generic `<SchemaRenderer>` plus a
catch-all App-Router route. First fulfiller: `sane-plugin-showroom`
(`sane-plugins/companion/showroom/`), whose `content.py` `TourStop` data already
maps one-to-one onto a `PageSchema`."

**Governing contracts**: `ADR_S0016_Frontend_Page_Delivery_Socket.md`
(binding — Accepted 2026-07-07; this spec elaborates it, re-decides nothing),
`ADR_S0013_Plugin_Host.md` (host contract this socket rides: `nav`, `api_router`,
error boundary, `GET /api/v1/plugins`), `ADR_S0003_Socket_Pattern.md` (socket
authoring contract — module location, Protocol+conformance, versioning,
consumer-first), `ADR_S0004_Capability_Plugins_Target_Adapters.md` (`Maturity`
vocabulary rendered by `StatusBadge`), `ADR_S0001` §1 (SemVer — this is a sane-core
MINOR: one new socket, one new `Cardinality` value, additive `SocketBinding` field,
no removed/renamed surface).

**Numbering note**: this is spec **006**, not 005 — the sane-core CHANGELOG's
`[Unreleased] / Next up` section already forecasts spec 005 for the Track C Wave 3
split (design-agent / content / workspace). That reservation is untouched; this
feature takes the next free number instead of colliding with it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Plugin author ships a page without writing React (Priority: P1)

A plugin author (e.g. the showroom author) implements a `PageView.render` method
that returns a `PageSchema` — a small tree of typed blocks (heading, prose, status
badge, buttons) — and declares the route prefix their plugin owns. They write zero
endpoint code and zero frontend code. Their plugin's `nav` entry (already supported
by the host) now points at a path that actually renders something, for the first
time.

**Why this priority**: This is the entire reason the socket exists — ADR_S0016
Context: "today a plugin can add a menu item that points at a page that does not
exist." Every other story is secondary to closing this specific gap.

**Independent Test**: Register a fixture plugin fulfilling `core/page-view` with
`route_prefix="/fixture"` and a `render()` that returns a two-block `PageSchema`
(`Heading` + `Prose`). Call the host's page-view resolution directly (no HTTP): the
correct fulfiller is resolved for `/fixture` and for `/fixture/sub-path`; a request
for an unclaimed prefix resolves to nothing (404 territory, Story 3).

**Acceptance Scenarios**:

1. **Given** a plugin declaring `fulfills=[SocketBinding(socket="core/page-view",
   ..., route_prefix="/fixture")]`, **When** the host loads plugins, **Then** the
   route table contains `/fixture -> (plugin_id, binding)` and the binding is
   `bound` (visible via the existing binding-compat surface, ADR_S0013 §5).
2. **Given** that registered prefix, **When** a request path is `/fixture/anything`,
   **Then** the same fulfiller resolves (prefix match, not exact match) and its
   `render(ctx)` is awaited with `ctx.path == "/fixture/anything"`.
3. **Given** the plugin's `render()` returns a `PageSchema`, **When** the schema is
   serialized over `GET /api/v1/plugins/{id}/page?path=<route>`, **Then** the
   response is the versioned schema JSON — no HTML, no markup, no plugin code
   executed anywhere but inside the host's own process.

---

### User Story 2 - Operator opens a plugin page and sees it render (Priority: P2)

An operator clicks a plugin's sidebar entry (the existing `nav` item). Instead of a
404 or a blank shell, sane-core's frontend fetches the plugin's page schema and
renders it using the substrate's own component vocabulary — same look, same theme
tokens, same shadcn/ui primitives as every built-in page.

**Why this priority**: Story 1 proves the backend contract; this is the
operator-visible payoff and the second half of the "delivery path, end to end"
ADR_S0016 §4 describes. Without it the socket is machinery nobody sees.

**Independent Test**: With the fixture plugin from Story 1 loaded, hit the
catch-all route for `/fixture` in a component/integration test: the page fetches
the schema and renders a heading + paragraph using `<SchemaRenderer>`; a `Maturity
= PLANNED` block anywhere in the tree renders a visibly muted `StatusBadge`.

**Acceptance Scenarios**:

1. **Given** the sidebar nav entry for a `core/page-view` plugin, **When** an
   operator navigates to its path, **Then** the catch-all route
   (`app/(plugins)/[...slug]/page.tsx`) resolves the owning plugin from the route
   table, fetches its schema, and `<SchemaRenderer>` draws it.
2. **Given** a schema containing a `StatusBadge` block with `maturity: "planned"`,
   **When** it renders, **Then** the operator sees an honest "planned" treatment
   (ADR_S0004 vocabulary) — never rendered as if it were live.
3. **Given** a schema containing a `Button` block pointing at an internal route,
   **When** clicked, **Then** in-app navigation occurs (no full page reload); a
   `Button`/`EmbedRoute` target that is an external URL is visibly labeled external
   and requires an explicit click — never auto-navigated.

---

### User Story 3 - The substrate never executes plugin-authored code in the browser (Priority: P1 — security)

The whole point of choosing server-driven schema over a JS bundle (ADR_S0016 §5,
Alternatives A/D) is that a plugin cannot put anything executable in front of an
operator's browser. This story is the security property, tested as a first-class
scenario rather than assumed.

**Why this priority**: This is the property the page-delivery ruling ruled on and the reason
Alternatives A/B/D were rejected. If this story doesn't hold, the ADR's central
trade-off is void.

**Independent Test**: A fixture `PageSchema` carrying a `Prose` block whose Markdown
contains raw `<script>`/`<img onerror=...>` content, and a `Button`/`EmbedRoute`
block targeting an external URL. Render it: script/HTML is stripped from `Prose`
output; the external target renders as a labeled external link, never followed
automatically; an unknown block type in the schema renders a visible placeholder,
not a blank screen and not a thrown error.

**Acceptance Scenarios**:

1. **Given** a `Prose` block containing `<script>alert(1)</script>`, **When**
   rendered, **Then** the script tag is stripped and never executes (sanitized
   Markdown, no raw HTML passthrough).
2. **Given** a `Button` or `EmbedRoute` block whose target is an external URL,
   **When** the schema renders, **Then** the link is visibly marked external and
   is never auto-navigated.
3. **Given** a block `type` the renderer's fixed vocabulary doesn't recognize,
   **When** it renders, **Then** the page shows a visible, non-fatal placeholder in
   that block's position — the rest of the page still renders, and no error
   boundary trips.
4. **Given** two plugins whose declared `route_prefix`es would overlap (or one
   collides with a reserved substrate path), **When** the host loads plugins,
   **Then** this is a deterministic startup error (like SINGLETON duplicate
   detection, ADR_S0013 §5) — never a silent shadowing of one plugin's pages by
   another's, and never a plugin route shadowing a substrate route.

---

### User Story 4 - `sane-plugin-showroom` renders end to end through the socket (Priority: P3 — proof)

The showroom's `content.py` `TourStop` data (slug, title, `Maturity`, teaching body,
optional `try_it` link) is wired to `PageView.render`, producing real `PageSchema`
pages for every tour stop — the live ones (Publish, Aggregate, Themes/Design Agent,
Connections) and the planned ones (Datamine, Lumen, Roadmap), the latter rendering
an honest `PLANNED` `StatusBadge`.

**Why this priority**: ADR_S0016 §7 names showroom as the reference consumer that
legitimizes the v1 block vocabulary (consumer-first, ADR_S0003 §5). If the
vocabulary from Story 1/2 can't cleanly render every `TourStop`, v1 isn't finished —
gaps found here feed back into this spec before it's called done.

**Independent Test**: Wire `ShowroomView.render` against the existing
`content.py` curriculum (no changes to that module's data shape); render every
`TourStop` through `<SchemaRenderer>` and confirm each one produces a non-degraded
page (no unknown-block placeholders) with the correct `StatusBadge` state.

**Acceptance Scenarios**:

1. **Given** every `TourStop` in `sane_plugin_showroom.content`, **When** each is
   rendered as a `PageSchema` (`Heading` + `StatusBadge(maturity)` + `Prose(body)` +
   optional `Button(try_it)`), **Then** none produce an unknown-block placeholder.
2. **Given** the showroom's nav entries (one per tour stop), **When** an operator
   clicks each, **Then** the catch-all route + `<SchemaRenderer>` renders that
   stop's page live, closing the loop the `sane: 3` session left open ("the plugin
   can declare a nav path but can't yet deliver the page").

---

### Edge Cases

- A plugin declares a `route_prefix` that is a substrate-reserved path (e.g.
  `/connections`, `/workspace`) → startup error naming the collision; a plugin can
  own `/showroom/*`, never shadow a substrate route (ADR_S0016 §2).
- Two plugins declare overlapping prefixes (e.g. `/a` and `/a/b`) → startup error,
  deterministic and loud, not a silent first-registered-wins.
- `render()` raises → the existing plugin-route error boundary (ADR_S0013 §4)
  returns a scoped 500 attributed to the plugin id; no stack trace leaked, no other
  plugin affected.
- `render()` is slow (calls a substrate service per ADR_S0016 §4 step 1) → the
  error boundary contains failures, not latency; this spec does not add caching
  (ADR_S0016 Consequences — Negative — explicitly a later spec-cycle concern).
- A disabled or failed plugin still has a `route_prefix` registered → its prefix
  MUST NOT resolve (matches the existing rule that disabled/failed plugins'
  bindings never resolve, ADR_S0013 §5 / data-model.md `PluginState`).
- A schema references a substrate route via `EmbedRoute` that itself doesn't exist
  → visible non-fatal placeholder, same as an unknown block type — never a blank
  screen.
- Socket version skew (a fulfiller built against a future `core/page-view` MAJOR) →
  handled by the existing version-compat rule (`is_compatible`, `sockets/base.py`)
  exactly like `core/publish`/`core/aggregate` — no special-casing needed, this is
  inherited machinery, not new surface.

## Requirements *(mandatory)*

### Functional Requirements

**The socket** (ADR_S0016 §1, §3)

- **FR-001**: The host MUST define `core/page-view` v1.0.0 as a new
  `SocketSpec` in `backend/app/plugins/sockets/page_view.py`, with a
  `@runtime_checkable` `PageView` Protocol (`async def render(self, ctx:
  PageContext) -> PageSchema`), per the module-location and Protocol-authoring
  rules of ADR_S0003 §2/§3.
- **FR-002**: `PageSchema` MUST be a frozen-dataclass tree (`schema_version`,
  `title`, `blocks: list[Block]`) built only from the v1 block vocabulary named in
  ADR_S0016 §3: `Section`, `Heading`, `Prose`, `Card`, `Callout`, `StatusBadge`,
  `Grid`, `Button`, `ButtonRow`, `Image`, `List`, `Divider`, `EmbedRoute`.
- **FR-003**: `PageContext` MUST carry the resolved plugin id, matched route,
  path/query params, and the authenticated principal, so `render` can produce
  per-user output; `render` MUST be `async` and MUST return data only — never
  markup, never a string of HTML.
- **FR-004**: `Prose` content MUST be sanitized Markdown — raw HTML and
  `<script>` content stripped before render, never passed through.
- **FR-005**: `Button` and `EmbedRoute` targets MUST be constrained to substrate
  routes by default; an external URL MUST render as visibly external and MUST NOT
  auto-navigate.
- **FR-006**: An unrecognized block `type` MUST degrade to a visible, non-fatal
  placeholder — never a blank screen, never an error-boundary trip for the whole
  page.

**`ROUTED` cardinality** (ADR_S0016 §2)

- **FR-007**: `Cardinality` (`backend/app/plugins/sockets/base.py`) MUST gain a
  third value, `ROUTED`: many fulfillers, each claiming one or more path prefixes;
  a request resolves to exactly the fulfiller owning the matched prefix. This is
  additive to the existing `SINGLETON`/`FANOUT` pair (sane-core MINOR).
- **FR-008**: `SocketBinding` MUST gain an optional `route_prefix: str | None =
  None` field (additive, default `None` — every existing `core/publish` /
  `core/aggregate` binding is unaffected).
- **FR-009**: At load time the host MUST build a `{route_prefix -> (plugin_id,
  BindingRecord)} `table from every `ROUTED` binding, reserving each plugin's
  prefixes under its own namespace. A prefix collision between two plugins, or a
  plugin prefix colliding with a reserved substrate path, MUST be a deterministic
  startup error — the same class of failure as a SINGLETON duplicate fulfiller
  (`SocketConfigurationError`).
- **FR-010**: Route resolution MUST be longest-matching-prefix — a plugin owns
  `/showroom` and everything under `/showroom/...`, and only that plugin.
- **FR-011**: A `ROUTED` binding belonging to a disabled, failed, or incompatible
  plugin MUST NOT resolve — its prefix is simply absent from the route table
  (consistent with existing `PluginState` handling, no special-casing required).

**Delivery path** (ADR_S0016 §4)

- **FR-012**: The host MUST expose one standard endpoint,
  `GET /api/v1/plugins/{id}/page?path=<route>`, that resolves the owning
  `ROUTED` fulfiller, calls `render(ctx)` inside the existing plugin route error
  boundary (ADR_S0013 §4 / `_route_boundary`), and returns the serialized
  `PageSchema`. This reuses the already-proven host-mounted-router machinery
  (`api_router`/`_route_boundary`) — no new error-boundary mechanism.
- **FR-013**: sane-core's frontend MUST ship a catch-all App-Router route,
  `frontend/app/(plugins)/[...slug]/page.tsx`, that — for any path matching a
  registered plugin prefix — fetches the schema via FR-012's endpoint and renders
  it through a substrate `<SchemaRenderer>` built from the existing shadcn/ui +
  theme-token components (`frontend/components/ui/`). An unmatched path (no
  plugin claims that prefix) MUST fall through to the substrate's normal
  not-found handling.
- **FR-014**: The existing `nav` mechanism (`BasePlugin.nav`,
  `PluginNavItem.path`) is UNCHANGED — `nav` supplies the sidebar link; this
  feature supplies what renders when that link is followed. No change to
  `GET /api/v1/plugins`'s existing `nav` field.

**Compatibility & versioning** (ADR_S0001 §1)

- **FR-015**: This feature MUST NOT change any existing socket (`core/publish`,
  `core/aggregate`), any existing `Cardinality` value's behavior, or any
  currently-shipped `SocketBinding` field's meaning — it is purely additive
  (sane-core MINOR).
- **FR-016**: Removing/renaming a v1 block or changing `PageView`'s signature is
  socket MAJOR = sane-core MAJOR (ADR_S0001 §1, ADR_S0016 §3); adding an optional
  block or field is socket MINOR. This spec ships v1.0.0 only.

### Key Entities

- **`PageView`**: The `core/page-view` Protocol — one `async render(ctx) ->
  PageSchema` method a `ROUTED` fulfiller implements.
- **`PageContext`**: Per-request resolution context — plugin id, matched path,
  path/query params, authenticated principal. Never persisted, never logged
  wholesale (may carry request-scoped identity, not credentials).
- **`PageSchema`**: The versioned block tree a `render()` call returns —
  `schema_version`, `title`, `blocks`.
- **`Block` (v1 vocabulary)**: `Section`, `Heading`, `Prose`, `Card`, `Callout`,
  `StatusBadge`, `Grid`, `Button`, `ButtonRow`, `Image`, `List`, `Divider`,
  `EmbedRoute` — the fixed, closed allow-list the renderer recognizes in v1.
- **`route_prefix`** (new `SocketBinding` field): the path namespace a `ROUTED`
  fulfiller owns; reserved exclusively to that plugin at load time.
- **Route table**: host-held `{route_prefix -> (plugin_id, BindingRecord)}`
  mapping, built once at load alongside the existing socket-binding machinery.
- **`<SchemaRenderer>`**: the substrate frontend component that turns a
  `PageSchema` into React output using only substrate-owned block components —
  the property that keeps plugin code out of the browser.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A plugin author can add a working page by writing one Python class
  (a `PageView` + a `route_prefix` declaration) — zero endpoint code, zero React,
  zero frontend build step.
- **SC-002**: Every `sane-plugin-showroom` `TourStop` renders through the socket
  with no unknown-block placeholders (User Story 4) — proving the v1 vocabulary is
  sufficient for the reference consumer it was designed against.
- **SC-003**: 100% of `Prose` content renders with zero executable script/HTML —
  demonstrated with an adversarial fixture (User Story 3).
- **SC-004**: Zero plugin-authored JavaScript executes in the browser at any point
  in the delivery path — the property the page-delivery ruling ruled on, verified by a test
  that a hostile schema (script tags, `onerror` handlers, non-substrate embed
  targets) cannot produce executable output.
- **SC-005**: A route-prefix collision between two plugins is caught at startup
  100% of the time, never silently resolved to "whichever loaded first."
- **SC-006**: Quality floor consistent with the codebase's existing gate: ≥80%
  coverage on all new/modified plugin-host modules (`sockets/page_view.py`,
  `sockets/base.py`, `sockets/host.py`, `loader.py` deltas); full backend suite
  green; `pnpm tsc --noEmit && pnpm build` clean on the frontend delta.

## Assumptions

- **Mechanism is not re-litigated.** The page-delivery ruling and ADR_S0016
  already chose server-driven schema over a JS bundle (Alt. A) or an npm companion
  (Alt. B); this spec implements that choice and does not reopen it.
- **Built-in pages are unaffected.** Design Agent, auth, and workspace pages stay
  hand-written in `frontend/app/(app)/` — this socket is the path for *out-of-tree*
  delivery, not a mandate to migrate in-tree pages (ADR_S0016 §6).
- **Caching is out of scope.** `render()` may be slow; the error boundary contains
  failures but not latency (ADR_S0016 Consequences — Negative). A caching layer, if
  needed, is a later spec cycle.
- **Auth/permissioning for plugin pages** rides the substrate's existing
  authenticated-principal mechanism (`PageContext.principal`) — no new auth model.
- **A future JS-bundle fulfiller kind** (Alternative A) can be added behind this
  same socket later if a plugin ever needs truly custom UI; this spec closes
  nothing off, it ships the v1 default only.
- **`sane-plugin-showroom`'s `content.py` shape is not renegotiated here** — this
  spec wires `ShowroomView.render` to the existing `TourStop` data as-is; any gap
  found while wiring it (ADR_S0016 §7) is fixed in this spec cycle before sign-off,
  not deferred silently.
- **tasks.md + implementation is a follow-on cycle.** This spec and its
  accompanying plan/data-model/contracts are the Phase 0/1 design output; task
  breakdown (`/speckit-tasks`) and the actual code change (with green tests, ruff,
  `pnpm build`, and the HITL gate this repo requires for public-API-surface
  changes — precedent: spec 002's T036) follow once this design is reviewed.
