# Implementation Plan: Frontend Page-Delivery Socket (`core/page-view`)

**Branch**: `006-page-view-socket` | **Date**: 2026-07-10 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/006-page-view-socket/spec.md`

## Summary

Add one new substrate socket, `core/page-view` (v1.0.0), and one new `Cardinality`
value, `ROUTED`, so an out-of-tree pip plugin can deliver a page as declarative
data instead of shipping React (ADR_S0016, Accepted 2026-07-07). Ship the
substrate-side consumer in the same release — a generic `<SchemaRenderer>` plus a
catch-all App-Router route — because ADR_S0003 §5's consumer-first rule requires a
real consumer to land with the socket. `sane-plugin-showroom` becomes the first
`ROUTED` fulfiller, proving the v1 block vocabulary against real content
(`content.py`'s `TourStop` data). Zero new runtime dependencies: the backend addition
is stdlib dataclasses/Protocol riding the existing socket machinery
(`sockets/base.py`, `sockets/host.py`, `loader.py`) exactly as `core/publish` /
`core/aggregate` do; the frontend addition is one new route + block-renderer
components built from the shadcn/ui primitives already in `frontend/components/ui/`
— no new npm package.

## Technical Context

**Language/Version**: Python 3.11 (backend); TypeScript strict / React 19 / Next.js
16 App Router (frontend)

**Primary Dependencies**: FastAPI, Pydantic v2 (existing, for the wire schema at
the `GET /api/v1/plugins/{id}/page` boundary — internal `PageSchema` stays a
frozen dataclass per socket-module convention, ADR_S0003 §1). Backend: no new
dependency — resolved in research.md R1: `Prose` sanitization (FR-004) is a
frontend-only concern. New on the frontend: `react-markdown` (+ its `remark`
transitive deps) for `Prose`, used with raw-HTML rendering left disabled (its
default) so Markdown renders straight to React elements with no HTML-string
intermediate to sanitize (research.md R1). Everything else frontend-side is the
existing shadcn/ui + Tailwind component set.

**Storage**: N/A — route table and socket bindings are in-process host state,
identical in kind to the existing socket registry; no tables, no migrations.

**Testing**: pytest + pytest-asyncio (existing pattern, `backend/tests/plugins/`);
≥80% on all touched/added modules (spec SC-006). Frontend: existing `pnpm tsc
--noEmit && pnpm build` gate; a `<SchemaRenderer>` unit-test suite (Vitest/RTL if
already in the frontend tree — confirm during Phase 0) covering the sanitization
and unknown-block-placeholder behavior from spec User Story 3.

**Target Platform**: Docker (linux), self-hosted; dev on macOS — same as every
prior sane-core feature.

**Project Type**: Web application (backend socket + frontend renderer + one
catch-all route).

**Performance Goals**: Route-table construction happens once at load, alongside
existing socket binding (no new startup-cost budget beyond the existing ~100ms/10
plugins figure, spec 002 SC-008) — a `ROUTED` binding is validated exactly like any
other `SocketBinding`, plus one dict insert per declared prefix.

**Constraints**: No existing socket, `Cardinality` value, or `SocketBinding` field
changes meaning (FR-015); `route_prefix` is additive-optional so `core/publish`/
`core/aggregate` bindings are untouched; `render()` runs inside the *existing*
route error boundary — no new isolation mechanism is invented; public-API surface
changes (`GET /api/v1/plugins/{id}/page` is new) trigger the same SEC/QAE + HITL
review pattern spec 002 established for `GET /api/v1/plugins`'s extension.

**Scale/Scope**: 1 new socket module; 1 new `Cardinality` value + 1 new
`SocketBinding` field (both additive, small diffs to existing files); 1 new host
route-table concept in `loader.py`; 1 new backend endpoint; 1 new frontend
catch-all route + `<SchemaRenderer>` + ~13 block components (v1 vocabulary,
spec.md FR-002); `sane-plugin-showroom`'s `ShowroomView` fulfiller (in
`sane-plugins`, a separate repo — tracked as this spec's User Story 4, landed as a
coordinated but separately-committed change since `sane-plugins` and `sane-core`
are different pip distributions).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| I. Phase-Gated Delivery | ✅ PASS | This document is the plan half of spec → plan → tasks → implement; `tasks.md` and the actual code change are the next cycle, gated on this plan's review — ships only with green tests, clean Docker build, CI, QAE approval, matching spec 002's own gate. |
| II. Tests Are the Definition of Done | ✅ PASS (pending tasks.md) | ≥80% floor applies (spec SC-006); route-collision detection, sanitization, and unknown-block-placeholder behavior are exactly the kind of matrix spec 002's `test_sockets_*` suites already prove out for `FANOUT`/`SINGLETON` — `ROUTED` gets the same treatment. |
| III. Security Baseline Is Non-Negotiable | ✅ PASS (HITL required) | This is the feature's whole reason to exist: no plugin JS in the browser (ADR_S0016 §5). New rules to enforce in code, not just docs: `Prose` sanitization (FR-004), external-link labeling (FR-005), closed block vocabulary with safe unknown-type degradation (FR-006). **New public endpoint (`GET /api/v1/plugins/{id}/page`) + new frontend route ⇒ SEC + QAE review and a HITL gate before merge**, same pattern spec 002 §Constitution Check used for the `GET /api/v1/plugins` extension. |
| IV. Contract-Driven Integration | ✅ PASS | `core/page-view` is a typed, versioned, `@runtime_checkable` Protocol under `plugins/sockets/`, structurally validated at bind time by the *existing* `host.bind()` machinery — no new validation path invented, `ROUTED` bindings flow through the same compat states (`bound`/`incompatible`/`invalid`) as `FANOUT`/`SINGLETON`. |
| V. Stack Discipline | ✅ PASS | Backend: stdlib only, same as spec 002 — zero new dependency (research.md R1). Frontend: one new package, `react-markdown`, used in its safest mode (no raw-HTML plugin) so there's no HTML-string sanitization step to get wrong — narrower trust surface than a sanitizer library would have been, and the only new frontend dependency this feature introduces. |

**Workflow gates triggered** (same class as spec 002): public API endpoint
addition → HITL; new frontend route + renderer touching every plugin's
operator-visible surface → design review (Constitution "design review P88" per the
canon). Both gates open at review, not as blockers to planning.

**Post-design re-check (after Phase 1)**: ✅ PASS — data-model.md confirms no
storage/migration is introduced and the wire contract is purely additive; research.md
R1/R2 close the one open dependency question (frontend-only, no backend
dependency) and name the reserved-prefix source concretely. No Complexity
Tracking entries needed, mirroring spec 002's own re-check outcome.

## Project Structure

### Documentation (this feature)

```text
specs/006-page-view-socket/
├── plan.md                       # This file
├── spec.md                       # Feature spec (already written)
├── data-model.md                 # Phase 1 output — PageSchema/route table/entities
├── contracts/
│   └── page-view-protocol.md     # Python Protocol + host route-table API
└── tasks.md                      # Phase 2 output (/speckit-tasks) — NOT this cycle
```

(`research.md` — R1 Prose sanitization, R2 reserved-prefix source — is now
written; `quickstart.md` and `checklists/requirements.md` remain follow-up before
implementation starts, same low-risk residual spec 002/003/004 also left for their
own polish phases.)

### Source Code (repository root)

```text
backend/
├── app/
│   ├── plugins/
│   │   ├── base.py                          # UNCHANGED (nav/api_router/shutdown
│   │   │                                    #   already exist; this feature adds
│   │   │                                    #   nothing new to BasePlugin itself)
│   │   ├── loader.py                        # MODIFY: build the ROUTED route table
│   │   │                                    #   at load (alongside existing
│   │   │                                    #   host.bind() calls); mount the new
│   │   │                                    #   GET /api/v1/plugins/{id}/page route
│   │   ├── sockets/
│   │   │   ├── base.py                      # MODIFY: Cardinality.ROUTED;
│   │   │   │                                #   SocketBinding.route_prefix
│   │   │   │                                #   (optional, default None)
│   │   │   ├── host.py                      # MODIFY: route-table build +
│   │   │   │                                #   prefix-collision detection at
│   │   │   │                                #   bind()/load time (ROUTED-specific
│   │   │   │                                #   branch, parallel to the existing
│   │   │   │                                #   SINGLETON-duplicate check)
│   │   │   └── page_view.py                 # NEW: PageContext, PageSchema, the
│   │   │                                    #   v1 Block vocabulary (frozen
│   │   │                                    #   dataclasses), PageView Protocol,
│   │   │                                    #   PAGE_VIEW SocketSpec
│   │   └── router.py                        # MODIFY: GET /api/v1/plugins/{id}/page
│   │                                        #   endpoint — resolves via the route
│   │                                        #   table, calls render() inside the
│   │                                        #   existing _route_boundary
│   └── (Prose sanitizer dependency, if needed — landing spot TBD in research.md)
└── tests/
    └── plugins/
        ├── test_sockets_page_view.py         # NEW: PageSchema/Block construction,
        │                                     #   sanitization, unknown-block
        │                                     #   placeholder behavior
        └── test_loader_routed.py             # NEW: route-table build, prefix
                                              #   collision (plugin-vs-plugin and
                                              #   plugin-vs-substrate-reserved),
                                              #   disabled/failed plugin exclusion

frontend/
└── app/
    └── (plugins)/
        └── [...slug]/
            └── page.tsx                      # NEW: catch-all route — resolve
                                              #   registered prefix, fetch schema,
                                              #   render via <SchemaRenderer>
└── components/
    └── plugin-page/                          # NEW
        ├── SchemaRenderer.tsx                 # NEW: block-tree -> React, closed
        │                                      #   vocabulary dispatch, unknown-type
        │                                      #   placeholder
        └── blocks/                            # NEW: one component per v1 block
            ├── Heading.tsx
            ├── Prose.tsx                       # sanitized Markdown render
            ├── StatusBadge.tsx                 # renders Maturity (existing enum)
            ├── Button.tsx                      # internal-route link; external
            │                                   # variant visibly labeled
            ├── EmbedRoute.tsx                   # mounts an existing substrate route
            └── ... (Card, Callout, Grid, Image, List, Divider, Section, ButtonRow)
└── lib/
    └── api/
        └── page-view.ts                        # NEW: typed client for
                                                 #   GET /api/v1/plugins/{id}/page
```

**Structure Decision**: Everything backend lands inside the existing
`backend/app/plugins/` package, following spec 002's precedent exactly —
`page_view.py` sits beside `publish.py`/`aggregate.py` in `sockets/`, per ADR_S0003
§2's canonical path; `ROUTED` is a `Cardinality` value, not a parallel mechanism.
Frontend lands in a new `(plugins)` route group so it's visibly separate from the
hand-written `(app)` built-in pages, and a new `components/plugin-page/` directory
so the block-renderer vocabulary is a clearly bounded, reviewable surface (it's
load-bearing substrate per ADR_S0016 Consequences — Negative — "must stay
compatible forever").

## Complexity Tracking

> No Constitution Check violations requiring justification. The one open item
> (Prose sanitizer dependency) is a Stack Discipline *clarification*, not a
> violation — stdlib-only remains the default and this is the narrow,
> security-motivated exception the principle itself anticipates, to be resolved in
> research.md before `/speckit-tasks`.
