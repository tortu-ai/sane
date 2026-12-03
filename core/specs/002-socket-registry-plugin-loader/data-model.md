# Data Model: Socket Registry + Plugin Loader (Plugin Host)

**Feature**: 002-socket-registry-plugin-loader | **Date**: 2026-07-04

No database tables are added or modified by this feature — every entity below is
in-process host state (frozen dataclasses / enums) plus one TOML-sourced config
shape. Alembic is untouched.

## Socket contract entities (`backend/app/plugins/sockets/base.py`)

### `Cardinality` (enum)

| Value | Meaning |
|---|---|
| `SINGLETON` | At most one fulfiller resolves; a second compatible fulfiller is a startup error; substrate default returned when no plugin overrides. |
| `FANOUT` | Many fulfillers; consumers call all of them, each inside the host error boundary. |

### `SocketSpec` (frozen dataclass)

| Field | Type | Notes |
|---|---|---|
| `name` | `str` | Namespaced, lowercase-kebab, `core/<noun>` for substrate sockets. Stable forever (rename = MAJOR, ADR_S0001 §1). |
| `version` | `str` | The socket's own SemVer, independent of sane-core's version. |
| `cardinality` | `Cardinality` | See above. |
| `protocol` | `type` | The `@runtime_checkable` `typing.Protocol` fulfillers must satisfy. |

Invariants: `name` unique in the socket registry; registering two specs with the
same name is a programming error (raise immediately — sockets are substrate code,
not plugin input).

### `SocketBinding` (frozen dataclass — declared by plugins in `PluginManifest.fulfills`)

| Field | Type | Notes |
|---|---|---|
| `socket` | `str` | Socket name the plugin fulfills (e.g. `"core/publish"`). |
| `socket_version` | `str` | Exact socket version the implementation was built against (research R8 compatibility rule). |
| `impl` | `type` | Implementation class; validated via `issubclass(impl, spec.protocol)` at registration (research R6). |
| `target_id` | `str \| None` | Links the binding to one of the plugin's `TargetDescriptor`s (FANOUT per-target fulfillers, ADR_S0004 §3). `None` for target-less fulfillers. |
| `factory` | `Callable[[FulfillerContext], object]` | Builds the fulfiller instance at dispatch time. Default factory constructs `impl(credentials, http_client=...)` (the `PlatformAdapter` convention). |

Computed at registration (held by the host, not the frozen binding):

| State | Trigger |
|---|---|
| `bound` | Version compatible AND structural check passed → included in resolution. |
| `incompatible` | Version check failed → excluded, surfaced (visible degradation). Checked before structure — an impl built against a future socket MAJOR legitimately may not match today's protocol, so the structural check is skipped; version skew is the truthful signal. |
| `invalid` | Unknown socket name, unparseable `socket_version`, or structural check failed (missing Protocol method) → excluded, surfaced. |

### `FulfillerContext` (dataclass)

Consumer-supplied construction context for one dispatch: `credentials: dict`,
`http_client: httpx.AsyncClient | None`, `target_id: str | None`. Carries no host
state; never persisted; never logged.

### `FulfillerOutcome` (frozen dataclass — returned by `dispatch_fanout`)

| Field | Type | Notes |
|---|---|---|
| `plugin_id` | `str` | Attribution. |
| `target_id` | `str \| None` | Attribution. |
| `ok` | `bool` | |
| `result` | `object \| None` | The Protocol call's return value on success (e.g. `PublishResult`). |
| `error` | `str \| None` | Secret-free summary on failure (research R3 formatter). |

## Socket data shapes

### `core/publish` (`backend/app/plugins/sockets/publish.py`)

`PublishPayload` — field-for-field copy of today's `SaneContent`
(`app/workspace/adapters/base.py`; ADR_S0003 §4, research R10):

| Field | Type |
|---|---|
| `id` | `str` |
| `slug` | `str` |
| `title` | `str` |
| `summary` | `str \| None` |
| `body_markdown` | `str` |
| `body_html` | `str` |
| `tags` | `list[str]` (default `[]`) |

`PublishResult` — moves verbatim from `adapters/base.py`: `ok: bool`,
`external_id: str | None`, `external_url: str | None`, `detail: str = ""`.

Spec constant: `PUBLISH = SocketSpec(name="core/publish", version="1.0.0",
cardinality=FANOUT, protocol=PublishTarget)`.

### `core/aggregate` (`backend/app/plugins/sockets/aggregate.py`)

`PlatformStats` — moves verbatim from `adapters/base.py`: `source: str`,
`views: int | None`, `subscribers: int | None`, `engagement: float | None`,
`period_start/period_end: datetime | None`, `detail: str = ""`. Missing metrics stay
`None` — "no data" ≠ "zero".

Spec constant: `AGGREGATE = SocketSpec(name="core/aggregate", version="1.0.0",
cardinality=FANOUT, protocol=StatsSource)`.

Superset discipline (both shapes): new fields land optional-with-default only
(socket MINOR); repurposing or removing a field is socket MAJOR ⇒ sane-core MAJOR
(pre-1.0: 0.x minor + CHANGELOG `BREAKING` + upgrade note).

## Plugin entities (`backend/app/plugins/base.py` — extended)

### `Modality` / `Maturity` (enums, ADR_S0004 §3)

`Modality ∈ {LOCAL, CLOUD, NA}` — cloud targets MUST declare `connection_types`;
`Maturity ∈ {REAL, STUB, PLANNED}` — honestly labeled so UIs can gray out stubs.

### `TargetDescriptor` (frozen dataclass)

| Field | Type | Notes |
|---|---|---|
| `id` | `str` | Stable, lowercase-kebab (`"ghost"`). Removing/renaming = plugin MAJOR (ADR_S0004 §5). |
| `label` | `str` | `"Ghost"`. |
| `value_prop` | `str` | One-line trade-off statement (ADR_S0004 §4; plugin-owned copy). |
| `modality` | `Modality` | |
| `connection_types` | `list[ConnectionType]` | Credentials consumed via the substrate's Connections; **v1 enablement rule**: target enabled ⟺ a Connection of one of these types exists. |
| `maturity` | `Maturity` | |

### `PluginManifest` (extended — additive, sane-core MINOR)

| Field | Status | Notes |
|---|---|---|
| `id`, `name`, `version`, `description`, `required_connections`, `nav` | unchanged | |
| `capabilities: list[str]` | **Deprecated** | Retained through 0.x; removed at 1.0 (ADR_S0013 §3). |
| `fulfills: list[SocketBinding]` | **new** | Default `[]`. |
| `targets: list[TargetDescriptor]` | **new** | Default `[]`. Declared ≠ enabled. |

### `BasePlugin` (extended — all additions optional/defaulted; existing plugins unaffected)

| Member | Status | Notes |
|---|---|---|
| `fulfills`, `targets` ClassVars | new, default `[]` | Feed the manifest. |
| `api_router: ClassVar[APIRouter \| None]` | new, default `None` | Host mounts it inside the route boundary (research R7). |
| `api_prefix: ClassVar[str]` | new, default `""` | Empty ⇒ `/api/v1/plugins/{id}`. Design Agent sets its current prefix — no path break. |
| `async def shutdown(self) -> None` | new, default no-op | Called on app teardown, per-plugin error-isolated (ADR_S0013 §5). |
| `initialize()` | unchanged | Lazy, per-request, scoped-503 on failure. |

## Host status entities (`backend/app/plugins/loader.py`)

### `PluginState` (enum) and `PluginStatus` (dataclass)

```
                         ┌────────────────────────────────────────────┐
 entry point discovered  │              (per plugin, at boot)         │
          │              └────────────────────────────────────────────┘
          ├─ id in SANE_PLUGINS_DISABLED ──────────► SKIPPED (reason=disabled)
          ├─ external + not in pin allow-list ─────► SKIPPED (reason=not_pinned)
          ├─ load()/register() raised ─────────────► FAILED  (error summary)
          ├─ ≥1 binding incompatible/invalid ──────► INCOMPATIBLE
          │                                          (compatible bindings still resolve)
          └─ otherwise ────────────────────────────► LOADED
                                                        │ lazy initialize (unchanged)
                                                        ▼
                                                     shutdown hook on app teardown

 pin names an uninstalled distribution ────────────► HARD STARTUP ERROR (plugin.missing)
 malformed pin value ──────────────────────────────► HARD STARTUP ERROR
```

| `PluginStatus` field | Type | Notes |
|---|---|---|
| `plugin_id` | `str` | Falls back to the entry-point name when the class never loaded. |
| `distribution` | `str` | Owning dist name (`sane-core`, `sane-plugin-socials`, …). |
| `state` | `PluginState` | `LOADED \| FAILED \| SKIPPED \| INCOMPATIBLE` (ADR_S0013 §5). |
| `reason` | `str \| None` | For SKIPPED: `not_pinned` \| `disabled`. |
| `error` | `str \| None` | Secret-free load-traceback / binding-issue summary. |
| `manifest` | `PluginManifest \| None` | Present when the class loaded far enough to produce one. |

Terminal for the process lifetime — states never transition after boot (no runtime
lifecycle in v1). `reset_for_testing()` clears statuses + plugin registry + socket
bindings together (research R5).

## Pin allow-list (config shape, not code)

```toml
# consuming app's pyproject.toml
[tool.sane]
sane_core_version = "0.4.0"

[tool.sane.plugins]
# The host loads ONLY what is listed here (built-ins implicitly allowed).
"sane-plugin-socials"  = "0.3.1"
"helm-plugin-agent-po" = "git+https://github.com/Tortu-Sane/helm-plugins@v0.1.0"
```

Parsed via `tomllib` at boot (research R2). Absent table ⇒ built-ins only.

## New settings (`backend/app/config.py`)

| Setting | Env | Default | Purpose |
|---|---|---|---|
| `plugins_disabled` | `SANE_PLUGINS_DISABLED` | `[]` | Comma-separated plugin ids to skip (opt-out flags). |
| `sane_pyproject_path` | `SANE_PYPROJECT_PATH` | unset (walk-up search) | Explicit location of the pin-bearing `pyproject.toml`. |

## Public API schema additions (`backend/app/plugins/schemas.py`)

`PluginManifestPublic` gains `fulfills: list[SocketBindingPublic]`
(`socket`, `socket_version`, `compat ∈ {bound, incompatible, invalid}`,
`target_id`, `impl` as a `module:Class` string — never the object), `targets:
list[TargetDescriptorPublic]`, and `status: PluginStatusPublic` (`state`, `reason`,
`error`). Existing fields unchanged. Full wire contract:
[contracts/plugins-api.md](./contracts/plugins-api.md).
