# Research: Socket Registry + Plugin Loader (Plugin Host)

**Feature**: 002-socket-registry-plugin-loader | **Date**: 2026-07-04

All decisions below operate inside the boundaries locked by ADR_S0013 (host
mechanics), ADR_S0003 (socket authoring), ADR_S0004 (targets), and ADR_S0001 §1
(SemVer). Items marked **[scope decision]** are calls this spec makes where the ADRs
are silent; they are implementation-level and do not amend any ADR.

## R1 — Entry-point iteration API

**Decision**: `importlib.metadata.entry_points(group="sane.plugins")` (the selectable
API, stable since 3.10; the repo floor is Python 3.11). For each `EntryPoint`, the
owning distribution and its version come from `ep.dist.name` / `ep.dist.version`
(`EntryPoint.dist` is populated when entry points are obtained via
`entry_points()`). The loader lives in `backend/app/plugins/loader.py` and takes an
injectable enumeration seam (default: the real `entry_points` call) so tests can feed
synthetic entry points without installing fixture distributions.

**Rationale**: stdlib-only (Constitution V: zero new dependencies), the idiomatic
mechanism ADR_S0013 §2 names, and `ep.dist` avoids a second reverse-lookup pass
(`packages_distributions()`) that is both slower and ambiguous for namespace
packages. The injectable seam is the difference between testing the loader at 80%+
coverage cheaply and needing to build/install wheel fixtures in CI.

**Alternatives considered**: `pkg_resources.iter_entry_points` (deprecated,
setuptools-only); building fixture wheels and pip-installing them in test setup
(slow, pollutes the venv, and still doesn't cover the missing-pin/hard-error matrix
as directly); scanning `site-packages` for a marker file (a path-scan variant of
ADR_S0013's rejected Alternative A).

## R2 — Reading the pin allow-list (`[tool.sane.plugins]`)

**Decision**: Parse the consuming app's `pyproject.toml` with stdlib `tomllib` at
loader startup. Location: a new setting `sane_pyproject_path` (env
`SANE_PYPROJECT_PATH`); when unset, the loader searches from the current working
directory upward for the nearest `pyproject.toml` containing a `[tool.sane]` table.
No `[tool.sane]`/`[tool.sane.plugins]` table (bare sane-core boot) ⇒ empty allow-list
⇒ built-ins only, which is normal, not an error. Pin value forms accepted:

- exact version string (`"0.3.1"`) — compatible iff the installed distribution's
  version string is equal;
- a `git+…@vX.Y.Z` requirement string (pre-PyPI posture per ADR_S0013 §1 /
  ADR_S0001) — gated by distribution name; the installed version is logged for
  audit, since pip does not preserve the git ref in metadata reliably.

Any other/unparseable value is a hard startup error naming the entry (a typo must
not silently drop a plugin). Built-ins are implicitly allowed by distribution
identity: any entry point whose `ep.dist.name == "sane-core"` bypasses the pin gate
(ADR_S0013 §2).

**Rationale**: `tomllib` is stdlib (3.11+). The pin table is *consuming-app config*
— it belongs to the app's own manifest file, exactly where ADR_S0001 already puts
`[tool.sane].sane_core_version`. The walk-up default makes `uv run uvicorn` from
`backend/` and Docker (`WORKDIR /app`) both work without configuration; the env
override keeps tests and unusual layouts deterministic.

**Alternatives considered**: mirroring pins into env vars (drifts from the manifest,
two sources of truth); reading installed-package metadata only and trusting whatever
pip installed (precisely the "installed ⇒ active" behavior S0013 forbids); a
database-backed plugin table (runtime install machinery — explicitly out of scope
v1).

## R3 — Crash-isolation mechanism

**Decision**: In-process error boundaries at three seams, per ADR_S0013 §4:

1. **Load boundary** — each `(entry_point.load() + register())` pair wrapped in its
   own `try/except Exception`; on failure the loader records
   `PluginStatus(state=FAILED, error=<summary>)` and continues. The summary is
   produced by a dedicated formatter: exception class + message + the last in-app
   frame (`traceback.extract_tb`), capped at 500 chars, **never** the full local
   variables (plugins hold decrypted credentials — FR-015 / Constitution III).
2. **Dispatch boundary** — `host.dispatch_fanout(spec, call)` runs fulfillers
   concurrently (`asyncio.gather` over per-fulfiller wrappers), each wrapper
   catching `Exception` into a `FulfillerOutcome(ok=False, error=<summary>,
   plugin_id, target_id)`; healthy fulfillers are unaffected. This generalizes what
   `publisher.py` does today by hand with per-destination try/except.
3. **Route boundary** — plugin-owned routers are mounted by the host wrapped in a
   boundary (an APIRoute-level `route_class` / dependency wrapper) that converts an
   unhandled exception into `HTTPException(500, detail="Plugin '<id>' failed to
   handle the request")`, logs the full traceback server-side attributed to the
   plugin id, and leaks nothing to the client (Constitution IV).

`initialize()` failures keep today's lazy, scoped-503 behavior unchanged. The
shutdown hook loop wraps each plugin's `shutdown()` in `try/except` + log.

**Rationale**: matches the ADR's chosen v1 boundary exactly; every mechanism is
stdlib + FastAPI primitives already in the stack. Subprocess/WASM isolation was
already rejected for v1 by ADR_S0013 Alternative C — restating: the threat model is
buggy vetted code, not hostile code.

**Alternatives considered**: a global FastAPI exception handler keyed by path prefix
(too coarse — cannot attribute to plugin id reliably and catches host bugs too);
`anyio` task groups with cancellation semantics for fan-out (changes the
one-failure-cancels-siblings semantics we explicitly do not want).

## R4 — Config surface: load order + opt-out flags

**Decision**:

- **Load order is not operator-configurable.** ADR_S0013 §2 fixes it: deterministic,
  sorted by plugin id. The backlog row's "load order" requirement is satisfied by
  determinism, not by a priority knob — a knob would let two apps with identical
  pins behave differently, which the ADR's reproducibility posture exists to
  prevent. Resolution order for socket fulfillers inherits the same sort (ADR_S0003
  §6).
- **Opt-out flags**: new setting `plugins_disabled: list[str]` (env
  `SANE_PLUGINS_DISABLED`, comma-separated plugin ids). A matching discovered plugin
  is recorded `skipped` (reason `disabled`) before load: not registered, routes not
  mounted, bindings not resolvable. Works for built-ins too. Unknown ids in the
  flag are logged as warnings (not fatal — the flag may outlive an uninstall).
- **Test seam**: the existing `clear_for_testing()` posture extends to the whole
  host (see R5); no "disable discovery" env flag is added — tests construct the app
  with an injected entry-point seam instead (R1).

**Rationale**: one small, typed setting in `app/config.py` (the single
config-reading module per repo convention); disabled-but-visible satisfies the
constitution's no-silent-failure rule where a hypothetical "just don't load it"
approach would not.

**Alternatives considered**: per-plugin `enabled` keys inside `[tool.sane.plugins]`
(conflates the *supply-chain* decision (pin) with the *operational* toggle; also
unavailable for built-ins, which have no pin entry); a DB-backed toggle (runtime
lifecycle machinery, out of scope v1).

## R5 — Back-compat with the existing builtin registry

**Decision**: `register()` / `_REGISTRY` in `app/plugins/registry.py` are unchanged
(ADR_S0013: "only what feeds it changes"). The migration is:

1. **sane-core's own `pyproject.toml` gains** `[project.entry-points."sane.plugins"]`
   entries for the built-ins: `design-agent = app.plugins.builtin.design_agent:DesignAgentPlugin`
   and `blog-targets = app.plugins.builtin.blog_targets:BlogTargetsPlugin` (new
   module, see R6). Built-ins are implicitly pin-allowed (R2).
2. **The `@register` decorator comes off `DesignAgentPlugin`** and the side-effect
   import (`from app.plugins import builtin  # noqa: F401`) is deleted from
   `app/api/v1/router.py`, along with the re-export shim in
   `app/plugins/builtin/__init__.py`. The loader is now the only writer to the
   registry. (Leaving the decorator would double-register: once at import, once at
   entry-point load.)
3. **Loader invocation point**: inside `create_sane_app()` in `app/main.py`,
   *before* the API router is included — FastAPI routes must exist at app
   construction, so lifespan is too late for route mounting. Shutdown hooks run
   from the existing `lifespan` teardown.
4. **Duplicate ids**: `register()` still raises `ValueError`; the loader's load
   boundary (R3) catches it and records the *later* plugin (deterministic order) as
   `failed` with the conflict message — visible at startup per the registry's
   original intent, without aborting the boot.
5. **Test reset**: a host-level `reset_for_testing()` clears `_REGISTRY`, the
   socket-binding registry, and the status table together; existing
   `clear_for_testing()` remains and delegates.
6. **Editable-install requirement**: entry points are only enumerable when
   sane-core is installed as a distribution. `uv sync` / the Docker build already
   install the project; if sane-core's own distribution metadata is missing at
   startup, the loader fails loudly (`plugin.host.metadata_missing`) rather than
   silently booting without built-ins.

**Rationale**: keeps ADR_S0013's "Neutral: register()/_REGISTRY unchanged" promise
literally true; the design_agent behavioral contract (routes, manifest identity) is
untouched, so `test_plugins.py` / `test_design_agent.py` changes are mechanical.

**Alternatives considered**: keeping the import side-effect as a fallback path when
metadata is missing (re-creates the second loader path S0013 §1 explicitly kills);
registering built-ins directly in `create_sane_app` (same objection).

## R6 — Fulfiller declaration, structural validation, and per-target instantiation **[scope decision]**

**Problem**: ADR_S0013 §3 validates fulfillers at registration with `isinstance`
against the runtime-checkable Protocol, but the real publish fulfillers (platform
adapters) can only be instantiated *per request* — they need a Connection's
decrypted credentials and an `httpx` client. Registration-time instantiation is
impossible without side effects.

**Decision**: `SocketBinding` declares `socket` (name), `socket_version` (the version
built against), `impl` (the implementation **class**), an optional `target_id`
(links the binding to a manifest `TargetDescriptor` per ADR_S0004 §3), and a
`factory(ctx: FulfillerContext) -> impl` (default: `impl(**ctx)`-style construction
matching the `PlatformAdapter(credentials, http_client=...)` convention).
Validation at registration runs `issubclass(binding.impl, spec.protocol)` — legal
because both v1 Protocols are method-only (non-data) runtime-checkable Protocols.
Instantiation happens at dispatch: the consumer supplies a `FulfillerContext`
(credentials, http_client) per enabled target; `dispatch_fanout` builds the instance
via the binding's factory inside the error boundary (a raising constructor is a
captured per-fulfiller failure, not a crash).

"Enabled target" in v1 = the operator has a Connection whose type appears in the
target's `connection_types` (ADR_S0004: enablement is app config; sane-core's
existing config for platform targets *is* the Connections table). The publisher maps
each destination Connection to the binding whose target declares that connection
type — replacing `_ADAPTER_REGISTRY`'s `ConnectionType → adapter class` dict with
socket-registry lookup.

The built-in fulfiller plugin is **`blog-targets`**
(`app/plugins/builtin/blog_targets.py`): a capability plugin in ADR_S0004's shape
declaring targets `ghost` (real), `substack` (stub), `medium` (stub), and six
bindings — each target bound once to `core/publish` and once to `core/aggregate`,
with the existing adapter classes as `impl`. Adapter code itself does not move
(extraction is 1.3).

**Rationale**: preserves registration-time validation (the class carries the
methods; presence is checkable without instantiation) and the ADR_S0004 rule "one
fulfiller per enabled target" without inventing runtime plugin state. The factory
indirection is exactly ADR_S0013 §3's "a factory returning the implementation
object."

**Alternatives considered**: instantiating one long-lived fulfiller per target at
startup (adapters would hold stale credentials and an unbounded client; credentials
are Fernet-decrypted per use today by design); making each Connection a dynamic
sub-plugin (ADR_S0004 Alternative C, already rejected); validating with
`isinstance` on a factory-built probe instance (requires fake credentials at
startup, side-effect-prone).

## R7 — Plugin route mounting + attribution **[scope decision]**

**Decision**: `BasePlugin` gains two optional ClassVars: `api_router:
ClassVar[APIRouter | None] = None` and `api_prefix: ClassVar[str] = ""`. When a
plugin loads, the host mounts `api_router` at `api_prefix` (defaulting to
`/plugins/{plugin.id}` under `/api/v1` when empty), wrapped in the R3 route
boundary. The Design Agent's existing router migrates onto this hook **keeping its
current mount prefix** via `api_prefix`, so no client-visible path changes. A
disabled/failed/skipped plugin's router is never mounted.

**Rationale**: ADR_S0013 §4 requires host-attributed 5xx for plugin routes, which
implies the host — not hand-edited `api/v1/router.py` lines — mounts them; an
external pip-installed plugin has no other way to expose routes. Declaring the
router on the plugin class keeps the manifest a pure-data object (it must remain
JSON-serializable for `GET /api/v1/plugins`).

**Alternatives considered**: a `routers` field on `PluginManifest` (breaks manifest
serializability); keeping manual mounts in `api/v1/router.py` (works only in-tree —
forecloses external plugin routes, the point of the host); mounting all plugins
under a forced uniform prefix (breaks the Design Agent's existing public paths — a
gratuitous MAJOR-shaped break).

## R8 — Socket version compatibility semantics **[scope decision]**

**Decision**: A binding declares the exact socket version it was built against
(`socket_version: str`, e.g. `"1.0.0"`). Compatibility rule (caret semantics,
implemented with a ~15-line stdlib SemVer parse — no new dependency):

- compatible ⟺ same MAJOR **and** host socket MINOR ≥ binding MINOR;
- while sockets are 0.x: same MAJOR.MINOR required (0.x minors may break, per
  ADR_S0001's pre-1.0 posture applied at socket granularity).

Incompatible ⇒ binding marked `incompatible`, excluded from resolution, surfaced in
`GET /api/v1/plugins` (ADR_S0013 §3 / ADR_S0003 §4: visible degradation, not an
error). Plugin-level `status.state` reports `incompatible` when the plugin loaded
but at least one binding is incompatible (its remaining compatible bindings still
resolve); the `error` field enumerates the affected bindings. **[scope decision:
plugin-level `incompatible` semantics — S0013 names the state but not its trigger.]**

**Rationale**: declaring an exact built-against version is what a plugin author
actually knows (they imported that Protocol from that pinned sane-core); range
grammars (`>=1,<2`) would drag in `packaging` as a dependency or a hand-rolled
grammar for expressiveness nobody needs at a two-socket catalog.

**Alternatives considered**: PEP 440 specifier ranges via `packaging` (new runtime
dependency → ADR required, disproportionate); no version check until 1.0 (throws
away the visible-degradation machinery the ADR already specified and would have to
be retrofitted as a behavior change).

## R9 — Manifest/API surface evolution

**Decision**: `PluginManifest` (frozen dataclass) gains `fulfills:
list[SocketBinding]` and `targets: list[TargetDescriptor]`, both
default-empty — every existing manifest keeps working. `capabilities` stays,
docstring-marked **Deprecated (removal at 1.0)**. The public Pydantic schema
(`PluginManifestPublic`) adds `fulfills` (serialized as name/version/compat/target,
never the impl object), `targets`, and `status`; `GET /api/v1/plugins` now lists
*every discovered plugin* (loaded + failed + skipped + incompatible) rather than
only registry members. This is additive → sane-core **MINOR** (ADR_S0001 §1), but it
is a public API change → HITL + SEC/QAE review per the constitution's workflow
gates.

**Rationale**: direct execution of ADR_S0013 §5 and ADR_S0004 §3; serializing
binding impls by reference (module:class string) keeps the endpoint pure data for
Helm to render.

**Alternatives considered**: a separate `/api/v1/plugins/status` endpoint (splits
one manifest into two round trips for Helm's sidebar; S0013 puts status on the same
response); exposing full tracebacks in the API (leaks internals — summary only,
full trace in server logs).

## R10 — Stale-name reconciliation (ADR text vs current code)

**Finding, recorded for the implementer**: ADR_S0003 §4 says "`PublishPayload`
starts as today's **`HelmContent`** verbatim." Post-v0.3.0 rename the class is
**`SaneContent`** (`app/workspace/adapters/base.py`) with exactly the fields the ADR
lists (id, slug, title, summary, body_markdown, body_html, tags). Same staleness
family as the `services/sockets/` path the ADR itself corrects. No decision needed —
`PublishPayload` copies `SaneContent`'s fields verbatim; treat the ADR's `HelmContent`
mention as the pre-rename name of the same shape.
