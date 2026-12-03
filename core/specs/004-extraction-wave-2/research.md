# Research: Extraction Wave 2 — App Registry + Theming to sane-plugins

**Feature**: 004-extraction-wave-2 | **Date**: 2026-07-04

Phase 0 output. Wave 1's research (spec 003 R1–R9) is the packaging doctrine;
this document does **not** re-derive it. R1–R10 below resolve only what is new
in Wave 2: model ownership across the extraction boundary, plugin background
tasks, route parity, the no-sockets call, the frontend deferral, and the
Wave-1 re-release ripple. Bias unchanged: boring, uv-native, zero new
dependencies.

---

## R1 — Package identity (doctrine application, no new decisions)

**Decision**: Straight application of Wave 1 R1/R7:

| | app-registry | theming |
|---|---|---|
| Directory | `sane-plugins/core/app-registry/` | `sane-plugins/core/theming/` |
| Distribution | `sane-plugin-app-registry` 0.1.0 | `sane-plugin-theming` 0.1.0 |
| Import package | `sane_plugin_app_registry` | `sane_plugin_theming` |
| Entry point | `app-registry = "sane_plugin_app_registry.plugin:AppRegistryPlugin"` | `theming = "sane_plugin_theming.plugin:ThemingPlugin"` |
| Plugin id | `app-registry` | `theming` |
| Release tag | `app-registry-v0.1.0` | `theming-v0.1.0` |

Hatchling, flat layout, `requires-python = ">=3.11,<3.13"`, Apache-2.0 —
identical to the Wave-1 pyprojects. Dependencies: both depend on
`sane-core>=0.6.0,<0.7`; app-registry additionally declares `httpx>=0.28.0`
explicitly (it makes its own HTTP calls — manifest fetch + poller — and must
not rely on it transitively). theming has no dependency beyond sane-core.
Entry-point names may contain hyphens (packaging spec permits; the loader
sorts by ep name, so `app-registry` loads before `design-agent` — order is
deterministic and order-independent by design, no issue).

**Rationale**: id = entry-point name = `core/<id>` directory keeps the Wave-1
congruence rule. Unlike Wave 1 there is no id *rename* (the modules being
extracted never had plugin ids), so no operator-migration flag is needed.

## R2 — Model ownership: SQLAlchemy models stay in sane-core (Complication 1)

**Decision**: **The ORM models do not move.** `app/registry/models.py`
(`RegisteredApp`, `AppStatus`, `AppType`) and `app/themes/models.py`
(`Theme`) stay in sane-core at their current import paths; `app/registry/`
and `app/themes/` shrink to `__init__.py` + `models.py`. The plugins import
the model classes from the substrate (`from app.registry.models import
RegisteredApp`, etc.) exactly as they import `ConnectionType` today. The
`registered_apps` and `themes` tables and every migration touching them stay
in sane-core's Alembic chain. The full boundary is drawn in
[data-model.md](./data-model.md).

**Rationale** (each point independently sufficient):

1. **ADR_S0001 A-half names these tables.** Strategy A applies to
   "foundational substrate schemas — the **auth, theme, and registry**
   tables" (S0001, verbatim). The ORM class is the code expression of the
   table; a class whose table lives in sane-core's chain must version with
   that chain, or model and migration drift across two repos' release
   cadences.
2. **The substrate itself consumes `RegisteredApp`.**
   `app/workspace/publisher.py`, `aggregator.py`, and `workspace/router.py`
   import it for Tier-1/2 dispatch and registered-app stats rows;
   `app/connections/tokens.py` scopes delegated tokens by RegisteredApp ids.
   If the model moved to the plugin, the substrate would import from a
   plugin — an inverted dependency forbidden by both constitutions
   (substrate never depends on plugins) and physically broken on a bare
   install (US2.3 would crash instead of working).
3. **`Base.metadata` must be complete without plugins.** Alembic
   autogenerate, `create_all`-based tests, and FK resolution
   (`publication_attempts.registered_app_id` → `registered_apps.id`,
   `users.id` FKs) all require the model classes importable on a bare
   substrate. A plugin-side model would make schema tooling depend on which
   plugins happen to be installed — the exact cross-repo ordering hazard
   Inventory v2 retired.
4. **ADR_S0003's substrate-owns-shapes discipline.** The host owns the data
   shapes plugins program against (socket payloads there; foundational ORM
   shapes here). Plugins consume shapes; they don't own shapes the substrate
   also consumes.

`Theme` has no substrate *code* consumer today, but points 1 and 3 apply in
full, and S0001 names the theme table explicitly — same ruling. This is the
per-table A-half-vs-strategy-C ruling Inventory v2 asked spec 004 to make:
**both tables A-half.** Corollary: relocating *existing, shipped* migrations
is never on the table — strategy C ("plugin-authored, copied at install")
applies only to **new** tables introduced by plugins, of which this wave has
none.

**Alternatives**: move models to the plugin, re-export from substrate
(rejected — inverts the dependency; the re-export shim would make sane-core
import plugin code); duplicate model definitions both sides (rejected —
two definitions of one table is drift by construction); move models with
tables via plugin-owned migrations (rejected — contradicts Accepted S0001
A-half and would rewrite deployed migration history).

**Consequence**: extracted code that imported sibling modules relatively now
imports models from substrate: `sane_plugin_app_registry.service` does
`from app.registry.models import AppStatus, RegisteredApp`. The pydantic
DTOs (`ManifestSchema`, `RegisteredAppPublic`, `ThemePublic`, …) are NOT
substrate-consumed and move with the routers/services (plugin-side plumbing,
same reasoning that moved `PlatformAdapter` in Wave 1 R8).

## R3 — The sanctioned plugin import surface widens (and gets named)

**Decision**: Wave 1 R3 defined the public plugin surface as
`app.plugins.base`, `app.plugins.sockets.*`, and
`app.connections.models.ConnectionType`. Router/service plugins need more;
Wave 2 extends the sanctioned list to:

- `app.registry.models`, `app.themes.models` — substrate-owned data shapes
  (R2);
- `app.deps.DbSession`, `app.auth.deps.CurrentUser` — the FastAPI dependency
  aliases every substrate router already uses (a plugin router that
  re-implemented session/auth wiring would fork the security baseline —
  Constitution III says don't);
- `app.auth.models.User` — as a *type* for service signatures (ownership
  scoping), not for auth logic;
- `app.database.get_sessionmaker` — for background tasks that outlive a
  request (the poller opens its own sessions per tick).

This list is documented in `docs/PLUGIN_DEV.md` as the "router/service plugin
surface", alongside Wave 1's fulfiller surface. Anything not on the combined
list remains a substrate-internal reach-in (sane-plugins Constitution I).

**Rationale**: The alternative — freezing the W1 list — would force the
plugins to duplicate auth dependencies and session plumbing, which is worse
on every axis (security, drift, size). The surface is still small, already
public in behavior (every route in the app flows through these), and listing
it explicitly is what keeps "public surface" from decaying into "whatever
plugins happen to import".

**⚠ HPO flag (ratify, low risk)**: this widening is a doctrine statement
future plugins will cite. It rides this spec rather than an ADR amendment
because it names *instances* of surfaces S0013 already implies (plugins get
routers and DB access by design); flag it to Doug at review so the PLUGIN_DEV
wording carries his sign-off.

## R4 — Plugin lifecycle tasks: add the missing `startup()` hook (Complication 2)

**Question**: The registry poller is a background asyncio task, today spawned
by `main.py`'s lifespan. `BasePlugin` has `initialize()` (lazy, per-request)
and `shutdown()` (teardown) — **is that sufficient?**

**Answer: no.** Inventory v2's note that "the mechanism now exists
(ADR_S0013 §5)" is half right: §5's lifecycle
(`discover → load → register → (lazy) initialize → shutdown`) has a teardown
hook but **no startup counterpart**. `initialize()` is unsuitable (it fires
on first request — a poller must run on a request-less instance);
route-mount time is unsuitable (no running event loop guarantees; loader is
synchronous by design).

**Decision**: Add the symmetric hook, additively:

1. `BasePlugin.startup()` — optional `async def`, default no-op (mirroring
   `shutdown()`'s shape exactly, including the "existing plugins unaffected"
   property).
2. `plugin_loader.startup_plugins()` — called from the app lifespan
   immediately after settings/engine are available and **before** `yield`;
   iterates loaded plugins in load order; each hook wrapped per-plugin in
   try/except — a raising hook is logged
   (`plugin.startup_failed id=…`), recorded on that plugin's status
   (surfaced in `GET /api/v1/plugins`), and never aborts boot or the
   remaining hooks (ADR_S0013 §4 discipline applied to one more edge).
3. **Task ownership rule**: a plugin that spawns asyncio tasks in `startup()`
   owns them and MUST cancel/await them in `shutdown()`. The host does not
   track plugin tasks in v1 (keeps the host boring; revisit only if a real
   leak shows up).
4. `AppRegistryPlugin.startup()` reads its settings (R5), and when
   `interval > 0` spawns `run_poll_loop(get_sessionmaker(), …)` exactly as
   `main.py` does today; `shutdown()` cancels and awaits the task.
   `main.py`'s lifespan drops all poller knowledge and gains the single
   `await plugin_loader.startup_plugins()` call.

**Rationale**: startup/shutdown symmetry is the smallest change that makes
background-task plugins possible, it reuses the exact error-isolation
pattern `shutdown_plugins()` already implements, and it is **additive**
substrate surface (new optional hook + new manifest-status detail = MINOR
per ADR_S0001 §1) shipping inside the 0.6.0 release. Every later plugin with
a loop (quarry pollers, comms outboxes) inherits the pattern.

**Alternatives**: keep the poller in substrate lifespan (rejected — leaves
sane-core importing plugin code, defeating the extraction); FastAPI
sub-app/router lifespans (rejected — mounted-router lifespans don't
compose reliably and would fork the plugin lifecycle across two
mechanisms); a host-managed task registry (`plugin.spawn(...)`) (rejected
for v1 — speculative machinery; the ownership rule is enough at n=1).

**⚠ HPO flag**: this is a `BasePlugin` contract addition. Recommendation:
record it as a dated annotation on ADR_S0013 §5 ("startup hook added by spec
004, additive") rather than a new ADR — same treatment as prior §-level
elaborations. **Needs Doug's nod before implementation.**

## R5 — Poller configuration ownership

**Decision**: The two Settings fields `registry_health_interval_seconds` and
`registry_health_timeout_seconds` leave substrate `Settings` and become
plugin-local configuration (a small pydantic-settings model inside
`sane_plugin_app_registry`), reading the **same env var names**
(`REGISTRY_HEALTH_INTERVAL_SECONDS`, `REGISTRY_HEALTH_TIMEOUT_SECONDS`) with
the same defaults and bounds (300/0–3600; 10.0/1.0–60.0). Operator-invisible;
`.env` files keep working; tests keep using the env seam.

**Rationale**: config follows code — a substrate `Settings` field for a
capability the substrate no longer ships is a dangling knob (and Settings is
substrate contract surface; carrying dead fields forever is worse than one
clean BREAKING note). Inventory v2's config-split row only reaches LLM
fields at W3; this is the same principle applied one wave early to two
fields whose owner is leaving — recorded here as the justification, and in
the 0.6.0 CHANGELOG as a `BREAKING` line (code that imported
`settings.registry_health_*` breaks; env-level operators are unaffected).

## R6 — Route extraction: `api_prefix` parity mounts (Complication 3)

**Decision**: Both routers move into their plugin packages unchanged and are
mounted by the host via the spec-002 ClassVar mechanism with **explicit
prefixes preserving today's URLs**:

```python
class AppRegistryPlugin(BasePlugin):
    api_router = _registry_router   # the moved router object
    api_prefix = "/registry"        # host mounts under /api/v1 → /api/v1/registry/*

class ThemingPlugin(BasePlugin):
    api_router = _themes_router
    api_prefix = "/themes"          # → /api/v1/themes/*
```

Precedent: design-agent sets `api_prefix = "/plugins/design-agent"` — the
override knob exists precisely so a plugin can claim a stable URL space. The
two `include_router` lines (and their imports) leave `app/api/v1/router.py`.
Parity oracle: the OpenAPI `(method, path)` set under both prefixes is
byte-identical pre/post (spec SC-004). Consequence worth naming: the routes
now sit inside the host's per-plugin **route error boundary** — an unhandled
exception becomes a scoped 5xx attributed to the plugin id instead of a raw
traceback. That is a strict improvement and behavior-neutral for every
tested path.

**Sane App Contract overlap check (verified against the tree)**: the
contract surface is `/.well-known/sane-manifest.json` +
`/.well-known/sane-public-key` (`api/v1/well_known.py`) and
`/api/v1/sane/content*` (`SANE_CONTRACT_PREFIX = "/sane"`). All stay
substrate. No path intersects `/api/v1/registry` or `/api/v1/themes`. The
relationship is client/server, not overlap: `well_known.py` **serves this
instance's own manifest**; the app-registry plugin **fetches and stores
other instances' manifests**. The plugin keeps the substrate's contract
constant conceptually (`/.well-known/sane-manifest.json` is hard-coded in
`service.py`'s `MANIFEST_PATH`) — it moves as data, not as a route.

**Alternatives**: default prefix `/plugins/app-registry/*` (rejected — breaks
every frontend call site and the URL contract for zero benefit; would force
the frontend work R8 defers); keeping thin substrate routers that delegate to
plugin services (rejected — substrate importing plugin code, inverted
dependency again).

## R7 — Sockets: none this wave (Complication 4)

**Question**: Do app-registry/theming need socket contracts, or are they
router+service plugins that don't fulfill sockets?

**Decision**: **No sockets. Both plugins ship with `fulfills = []`.** The
socket catalog stays exactly `core/publish` + `core/aggregate`.

**Justification against ADR_S0003 §5** (the consumer-first rule: "a socket
lands only when its host-side consumer is wired to it… an unconsumed
contract is documentation wearing a costume"):

- **app-registry**: the only substrate code touching registry data is the
  workspace engines and the token layer — and they consume the
  **`RegisteredApp` rows via the substrate-owned model** (R2), not a runtime
  capability call. There is no call site anywhere in the substrate shaped
  like `resolve("core/app-registry")`. Defining that socket now would be
  speculative MAJOR-bump surface with zero consumers.
- **theming**: themes are consumed by the **frontend over HTTP** and by
  nothing in the backend substrate. Same verdict.
- S0003 itself deferred both socket definitions at acceptance (the v1
  catalog is deliberately the two sockets with running consumers); the stub
  READMEs' `app-registry-socket`/`theming-socket` framing predates that rule
  and is superseded — Wave 1 set the precedent for correcting stub READMEs
  from the inventory (FR-013).
- The host explicitly supports socket-less plugins: `fulfills` defaults to
  `[]` on `BasePlugin`, and **design-agent already runs in production as a
  router-only plugin**. Route/service plugins are a first-class shape, not a
  degenerate case.

**Deferral triggers, recorded**: (a) if spec 005 folds design-agent into
theming, a theme-*generation* target socket may earn a consumer (the themes
UI dispatching to LLM/preset/Figma generators — that is the ADR_S0004
capability-plugin pattern and would be decided there); (b) if a future wave
makes registry lookup pluggable for the publisher's Tier-1/2 path (multiple
registry backends), that consumer would justify an app-registry socket.
Neither exists today.

## R8 — Frontend: defer to Wave 3; Wave 2 is backend-only (Complication 5)

**Decision**: `app/(app)/registry/page.tsx`, `app/(app)/themes/page.tsx`,
`lib/api/registry.ts`, `lib/api/themes.ts` **stay in-tree and untouched**.
Inventory v2's W2 EXTRACT rows for these four files are re-scoped to W3 —
recorded as an inventory delta by this spec. `fe-build` is a regression gate
only (zero diffs expected), exactly Wave 1's posture.

**Rationale**:

1. **The delivery mechanism is undecided.** Inventory v2 itself marks the
   frontend destination "TBD in spec 004 — plugin-shipped page vs
   distribution template copy per D17". That is a fleet-wide doctrine call
   (how does ANY plugin ship UI?) tangled with W3's shell/distribution split
   and the D17 `@sane/ui` question. Deciding it here, piecemeal, for two
   pages would prejudge the Wave-3 design with the least information we'll
   ever have.
2. **URL parity makes deferral free.** Because R6 preserves every endpoint,
   the in-tree pages work against the plugin-served backend with zero
   changes. Nothing is blocked, nothing drifts.
3. **One-wave-one-mechanism.** Wave 2's new mechanism budget is spent on the
   startup hook + model-boundary doctrine. Adding a frontend-delivery
   mechanism to the same wave violates the "boring, repeatable" property
   that made Wave 1 land clean.

Degradation note (feeds US2): on a bare substrate the registry/themes pages
render their error states (their API calls 404). No boot-time global
dependency exists — `lib/theme-injector.ts` is a page-local utility (applied
by the Themes page and design-agent preview), not an app-mount fetch, so a
missing theming plugin cannot break app boot or other pages. Verified
against the tree.

## R9 — Ripple: Wave-1 packages must re-release for sane-core 0.6

**Finding (new obligation not in the input scope)**: `sane-plugin-publish`
and `sane-plugin-aggregate` 0.1.0 declare `sane-core>=0.5.0,<0.6` (Wave 1 R3
capped on purpose: "each sane-core minor bump is a deliberate plugin
re-release"). sane-core 0.6.0 therefore **cannot resolve them** — `uv sync`
in sane-core's dev environment breaks the moment the version flips.

**Decision**: Ship `sane-plugin-publish 0.1.1` and `sane-plugin-aggregate
0.1.1` in this wave: the only change is the dependency range widening to
`sane-core>=0.5.0,<0.7` (verified: their imports — plugin surface +
`ConnectionType` — are untouched by Wave 2). Tags `publish-v0.1.1`,
`aggregate-v0.1.1`; sane-core's `[dependency-groups] plugins` and
`[tool.sane.plugins]` pins bump to 0.1.1. CHANGELOG entries note "no code
change; sane-core 0.6 compatibility re-release" — this IS the deliberate
re-release event S0001/W1-R3 designed for, happening for the first time.

**Alternatives**: pin-widen to `>=0.6.0,<0.7` only (rejected — needlessly
drops 0.5.x consumers of a package that works fine there); loosen to
`>=0.5.0` uncapped (rejected — abandons the deliberate-re-release
discipline).

## R10 — Release mechanics & shape

**Decision**:

- **sane-core 0.6.0** — MINOR with a `BREAKING` CHANGELOG section (permitted
  pre-1.0 per S0001): registry + theming code leaves the tree; their routes
  404 unless the packages are pinned + installed; `Settings` loses the
  `registry_health_*` fields (env vars unchanged, R5); upgrade note includes
  the exact pin TOML and `git+…@<id>-v0.1.0#subdirectory=core/<id>` forms.
  `Added`: plugin `startup()` lifecycle hook (R4). No schema change (SC-007).
- **sane-plugins releases** — `sane-plugin-app-registry 0.1.0`
  (`app-registry-v0.1.0`), `sane-plugin-theming 0.1.0` (`theming-v0.1.0`),
  `sane-plugin-publish 0.1.1` (`publish-v0.1.1`), `sane-plugin-aggregate
  0.1.1` (`aggregate-v0.1.1`). Workspace `members` grows to four; the
  monorepo itself stays unversioned.
- **Order of operations** (extends Wave 1 R7 for the multi-package case):
  (1) tag the Wave-1 0.1.1 re-releases, (2) tag the two new 0.1.0s,
  (3) release sane-core 0.6.0 whose pins reference all four — landed in one
  coordinated session since sane-core's suite gates on all four resolving.

**No new HPO flags here** — tag convention and pin posture were ruled in
Wave 1 (R7); this applies them.
