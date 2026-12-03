# Implementation Plan: Socket Registry + Plugin Loader (Plugin Host)

**Branch**: `002-socket-registry-plugin-loader` | **Date**: 2026-07-04 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-socket-registry-plugin-loader/spec.md`

## Summary

Turn sane-core's in-tree builtin-plugin scaffold into the plugin **host** ADR_S0013
locked: entry-point discovery (`sane.plugins` group) gated by the consuming app's
`[tool.sane.plugins]` pin allow-list; named/typed/versioned sockets per ADR_S0003
(v1 catalog: `core/publish` + `core/aggregate`, both FANOUT); in-process crash
isolation at load, dispatch, route, and shutdown seams; the ADR_S0004 target
descriptors on the manifest; and an additively extended `GET /api/v1/plugins`
reporting every discovered plugin's status. The workspace publisher/aggregator
become the first socket consumers; Design Agent and a new `blog-targets` builtin
(wrapping the existing Ghost/Substack/Medium adapters) become the first fulfillers,
registered through the same discovery path the future `sane-plugins` packages will
use. Zero new runtime dependencies (`importlib.metadata`, `tomllib`,
`typing.Protocol` — all stdlib). No schema/Alembic changes. Technical decisions
resolved in [research.md](./research.md) R1–R10.

## Technical Context

**Language/Version**: Python 3.11 (backend); TypeScript strict / React 19 (frontend
— one small filter change on the plugin listing consumer)

**Primary Dependencies**: FastAPI, Pydantic v2, httpx (existing). New: none —
`importlib.metadata`, `tomllib`, `typing.Protocol`/`runtime_checkable`,
`dataclasses`, `inspect` are stdlib (Constitution V holds without an ADR)

**Storage**: N/A — all host state is in-process; no tables, no migrations

**Testing**: pytest + pytest-asyncio, `COVERAGE_CORE=sysmon`; ≥80% on all touched
modules (no auth code touched); loader tested via an injectable entry-point seam
(research R1) — no fixture wheels needed

**Target Platform**: Docker (linux), self-hosted; dev on macOS; requires the project
installed in the venv (`uv sync` — already the standard flow)

**Project Type**: Web application (backend-centric; minimal frontend touch)

**Performance Goals**: discovery + pin-gate + registration < 100 ms at ~10 plugins
(SC-008); fan-out latency unchanged (same `asyncio.gather` concurrency as today)

**Constraints**: `register()`/`_REGISTRY` semantics unchanged (ADR_S0013 Neutral);
Design Agent routes/manifest identity unchanged; `GET /api/v1/plugins` extension
strictly additive; error summaries secret-free; socket Protocols are MAJOR-bump
surface once shipped (ADR_S0001 §1)

**Scale/Scope**: 2 sockets; 2 builtin plugins re-homed onto discovery; 1 extended
endpoint; ~6 new backend modules, ~8 modified; ~10 new/extended test modules

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| I. Phase-Gated Delivery | ✅ PASS | Full spec → plan → tasks → implement cycle; ships only with green tests, clean Docker build, CI, QAE approval. |
| II. Tests Are the Definition of Done | ✅ PASS | No auth code touched (80%+ floor applies); every story phase in tasks.md carries test tasks written before implementation; loader/socket/dispatch matrices are unit-testable via the injectable seams (research R1, R5). |
| III. Security Baseline Is Non-Negotiable | ✅ PASS (HITL required) | No auth/session/credential-storage change. New rules enforced: captured error summaries never contain secrets (FR-015 — plugins handle decrypted credentials); route boundary never leaks stack traces; isolation limits disclosed in `docs/SECURITY.md` → Deploy-Time Decisions (FR-016, mirroring the per-worker-limiter disclosure). **Public API surface changes (`GET /api/v1/plugins` extension + host-mounted plugin routes) ⇒ SEC + QAE review and a HITL gate before merge.** |
| IV. Contract-Driven Integration | ✅ PASS | All extended endpoints return Pydantic v2 models (no naked dicts); plugin-route failures surface as `HTTPException` `{"detail": ...}` with no trace leak; sockets are typed, structurally validated Protocols — this feature is Principle IV mechanized. Sane App Contract untouched. |
| V. Stack Discipline | ✅ PASS | Zero new runtime dependencies (stdlib only — no ADR needed beyond the already-Accepted S0013/S0003/S0004 that define these interfaces); no schema change, so UUID/`updated_at` rules are moot; interface changes ride Accepted ADRs + SemVer per S0001 (this release is a MINOR: additive sockets, manifest fields, endpoint fields). |

**Workflow gates triggered** (Constitution, Development Workflow & Quality Gates):
public API endpoint changes → HITL; change will exceed 10 files → HITL. Both gates
open at review, not as blockers to planning.

**Post-design re-check (after Phase 1)**: ✅ PASS — data model adds no storage, the
API contract is additive, and research resolved all mechanism questions inside
stdlib. No Complexity Tracking entries needed.

## Project Structure

### Documentation (this feature)

```text
specs/002-socket-registry-plugin-loader/
├── plan.md                     # This file
├── research.md                 # Phase 0 output — R1–R10
├── data-model.md               # Phase 1 output — SocketSpec/bindings/manifest/states
├── quickstart.md               # Phase 1 output — 7 validation scenarios
├── contracts/
│   ├── plugins-api.md          # HTTP surface (GET /api/v1/plugins + boundaries)
│   └── socket-protocols.md     # Python Protocols + host API + author contract
├── checklists/
│   └── requirements.md         # Spec quality checklist (complete)
└── tasks.md                    # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml                          # MODIFY: [project.entry-points."sane.plugins"] for built-ins
├── app/
│   ├── config.py                           # MODIFY: plugins_disabled, sane_pyproject_path
│   ├── main.py                             # MODIFY: run loader in create_sane_app (pre-router);
│   │                                       #         shutdown hooks in lifespan teardown
│   ├── api/v1/router.py                    # MODIFY: drop builtin side-effect import + manual
│   │                                       #         design_agent_router mount (host mounts it)
│   ├── plugins/
│   │   ├── base.py                         # MODIFY: fulfills/targets/api_router/api_prefix/shutdown;
│   │   │                                   #         TargetDescriptor, Modality, Maturity;
│   │   │                                   #         capabilities marked Deprecated
│   │   ├── registry.py                     # MODIFY (minimal): clear_for_testing delegates to host reset
│   │   ├── loader.py                       # NEW: discovery, pin gate (tomllib), opt-outs, statuses,
│   │   │                                   #      per-plugin load boundary, route mounting, determinism
│   │   ├── router.py                       # MODIFY: list every discovered plugin + status/fulfills/targets
│   │   ├── schemas.py                      # MODIFY: SocketBindingPublic, TargetDescriptorPublic,
│   │   │                                   #         PluginStatusPublic, extended PluginManifestPublic
│   │   ├── sockets/
│   │   │   ├── __init__.py                 # NEW: re-exports (host, SocketSpec, Cardinality, SocketBinding)
│   │   │   ├── base.py                     # NEW: SocketSpec, Cardinality, SocketBinding,
│   │   │   │                               #      FulfillerContext, FulfillerOutcome, version-compat rule
│   │   │   ├── host.py                     # NEW: register_socket, bind, resolve, dispatch_fanout,
│   │   │   │                               #      reset_for_testing
│   │   │   ├── publish.py                  # NEW: PublishTarget, PublishPayload, PublishResult, PUBLISH
│   │   │   ├── aggregate.py                # NEW: StatsSource, PlatformStats, AGGREGATE
│   │   │   └── testing.py                  # NEW: assert_fulfills
│   │   └── builtin/
│   │       ├── __init__.py                 # MODIFY: remove import-side-effect registration
│   │       ├── design_agent.py             # MODIFY: drop @register; add api_router/api_prefix ClassVars
│   │       └── blog_targets.py             # NEW: BlogTargetsPlugin — targets + 6 socket bindings
│   └── workspace/
│       ├── adapters/__init__.py            # MODIFY: delete _ADAPTER_REGISTRY / get_adapter_class /
│       │                                   #         build_adapter (superseded by socket resolution)
│       ├── publisher.py                    # MODIFY: Tier-3 branch via host.dispatch_fanout(PUBLISH, ...)
│       └── aggregator.py                   # MODIFY: Tier-3 branch via host.dispatch_fanout(AGGREGATE, ...)
├── docs/SECURITY.md                        # MODIFY: Deploy-Time Decisions — in-process isolation limits
└── tests/
    ├── plugins/
    │   ├── fixtures.py                     # NEW: synthetic entry points, broken/incompatible/dup plugins,
    │   │                                   #      fixture SINGLETON socket
    │   ├── test_loader.py                  # NEW: pin gate, skip/missing/disabled, determinism, dup ids
    │   ├── test_loader_isolation.py        # NEW: load boundary, route boundary, shutdown isolation
    │   ├── test_sockets_base.py            # NEW: spec registry, binding validation, version compat
    │   ├── test_sockets_dispatch.py        # NEW: resolve order, fan-out boundary, SINGLETON enforcement
    │   └── test_sockets_testing.py         # NEW: assert_fulfills pass/fail matrix
    ├── test_plugins.py                     # MODIFY: manifest/targets/fulfills exposure, status rows
    ├── test_workspace_publisher.py         # MODIFY: socket-resolved path, behavior parity
    ├── test_workspace_aggregator.py        # MODIFY: socket-resolved path, behavior parity
    ├── test_workspace_adapters.py          # MODIFY: drop registry-dict tests; adapters conform via
    │                                       #         assert_fulfills
    └── test_main_lifespan.py               # MODIFY: shutdown hooks called + isolated

frontend/
└── (plugin listing consumer)               # MODIFY: filter sidebar/nav rendering to status.state=="loaded"
```

**Structure Decision**: Everything lands inside the existing `backend/app/plugins/`
package — sockets at `app/plugins/sockets/` per ADR_S0003 §2's corrected canonical
path (the backlog's `services/sockets/` is explicitly superseded). Workspace
consumers are modified in place; adapter code does not move (extraction is backlog
1.3). New tests live in a `tests/plugins/` sub-package mirroring the source split.

## Complexity Tracking

> No Constitution Check violations — table intentionally empty.
