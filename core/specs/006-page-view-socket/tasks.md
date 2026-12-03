# Tasks: Frontend Page-Delivery Socket (`core/page-view`)

**Input**: Design documents from `/specs/006-page-view-socket/`

**Prerequisites**: spec.md, plan.md, research.md, data-model.md,
contracts/page-view-protocol.md

**Tests**: MANDATORY (Constitution II — ≥80% on every touched/new module, spec.md
SC-006). Within every phase, test tasks are written first and MUST fail before the
implementation tasks make them pass — same discipline spec 002 used.

**Organization**: Grouped by user story (spec.md). US1/US3 are both P1 (author
contract, security) and can proceed in parallel once Foundational lands; US2 (P2)
needs US1's endpoint; US4 (P3, showroom proof) needs US2's renderer and lives partly
in the separate `sane-plugins` repo.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on incomplete tasks)
- Paths are exact, relative to each repo root (`sane-core/` unless noted
  `sane-plugins/`)

## Implementation Status — 2026-07-11 (sane-core delta complete; green backend)

Branch `006-page-view-socket`. Backend + frontend substrate delivered and
gated; cross-repo showroom (US4) and the frontend test harness remain. Evidence:

- **Backend: DONE + green.** Full suite **507 passed** (was 476;
  `COVERAGE_CORE=sysmon uv run python -m pytest --cov=app` = **95% total**;
  new/modified modules: `page_view.py` 100%, `sockets/base.py` 100%,
  `router.py` 100%, `schemas.py` 96%, `sockets/host.py` 95%, `loader.py` 94%).
  `ruff check` + `ruff format --check` clean on every touched file.
- **Frontend substrate: DONE (compiles), build gate BLOCKED by a pre-existing,
  spec-006-independent bug.** `tsc --noEmit` = 0 errors; `eslint` clean on all
  new files; `pnpm build` reaches `✓ Compiled successfully` then fails
  prerendering the **existing** page `(app)/content/analytics` with
  `TypeError: null 'useContext'` — root cause is the committed root
  `app/layout.tsx` rendering `next-themes` `ThemeProvider` during Next 16
  static prerender. Reproduced with the entire `app/(plugins)/` group removed →
  not caused by this feature. Fixing it means editing the substrate root
  provider chain (out of spec-006 scope) — FLAGGED, not touched.
- **Frontend automated tests: DEFERRED (no harness exists).** The repo ships no
  vitest/RTL/jsdom setup; establishing one is a Doug-config decision. The
  security property (SC-003/SC-004) is instead guaranteed structurally +
  verified: `rehype-raw`/`hast-util-raw` are absent from `pnpm-lock.yaml` and
  the install store (confirmed), so raw HTML/`<script>` in `Prose` has no
  HTML-string step to reach the DOM (research R1); link classification is a
  pure helper (`lib/plugin-page/links.ts`).
- **US4 showroom (T021–T023): NOT STARTED — lives in the `sane-plugins` repo**,
  out of this repo's reach; sane-core's socket ships first so the showroom can
  pin against it (per this file's own cross-repo sequencing note).
- **Smallest-call decisions (FLAGGED):** (1) ROUTED fulfillers use the standard
  fulfiller ctor convention `impl(credentials, http_client=None)` via the
  default `SocketBinding.build` — no `PageView`-specific factory added.
  (2) `EmbedRoute` renders as an in-app link to the substrate route in v1 (no
  literal iframe/inline mount); a non-internal target degrades to the unknown
  placeholder. (3) The frontend resolves the owning plugin via a new additive
  `route_prefix` field on `SocketBindingPublic` (surfaced in `GET /plugins`),
  the "resolve the registered prefix from the plugin listing" path FR-013 names.

## Phase 1: Setup

**Purpose**: The one piece of groundwork every story needs — the reserved-prefix
list (research.md R2).

- [x] T001 Add the reserved-substrate-prefix constant (research.md R2:
      `dashboard`, `workspace`, `content`, `connections`, `registry`, `quarry`,
      `design-agent`, `themes`, `ledger`, `settings`, `account`, `auth`, `login`,
      plus their known sub-paths) to `backend/app/plugins/sockets/host.py` as a
      module-level tuple, with a comment pointing back to `frontend/app/(app)/`
      as the source of truth and a note to update it when a new top-level route
      lands
- [x] T002 [P] Add `react-markdown` (frontend-only, research.md R1) to
      `frontend/package.json`; confirm no `rehype-raw` (or any raw-HTML plugin) is
      added anywhere in the dependency tree — this omission is the security
      property, not an oversight to "fix" later

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The socket contract surface + `ROUTED` cardinality + route table. No
HTTP endpoint or frontend yet — pure in-process machinery, fully unit-testable,
same shape as spec 002 Phase 2.

**⚠️ CRITICAL**: Written test-first; no user story work begins before this phase is
green.

- [x] T003 [P] Write failing tests for the extended primitives in
      `backend/tests/plugins/test_sockets_page_view.py`: `Cardinality.ROUTED`
      exists and is distinct from `SINGLETON`/`FANOUT`; `SocketBinding.route_prefix`
      defaults to `None` and doesn't disturb existing `FANOUT`/`SINGLETON`
      construction (regression check against spec 002's fixtures); `PageSchema`/
      `Block` dataclass construction for every v1 block type
      (contracts/page-view-protocol.md); a `ROUTED` binding with `route_prefix=None`
      is rejected (data-model.md invariant)
- [x] T004 [P] Write failing tests for the route table in
      `backend/tests/plugins/test_loader_routed.py`: two `ROUTED` bindings with
      disjoint prefixes both bind `compat=bound`; overlapping prefixes
      (`/a` vs `/a/b`) raise `RouteCollisionError` at bind time; a prefix matching
      a T001 reserved entry raises the same error; a `ROUTED` binding belonging to
      a disabled/failed/incompatible plugin is absent from `resolve_page_view`
      (mirrors spec.md Edge Cases); longest-match resolution picks the more
      specific of two non-overlapping-but-nested-looking prefixes correctly
- [x] T005 Implement `backend/app/plugins/sockets/page_view.py`
      (`PageContext`, `PageSchema`, the v1 `Block` union and its 13 dataclasses,
      `PageView` Protocol, `PAGE_VIEW` SocketSpec) per
      contracts/page-view-protocol.md until T003 passes
- [x] T006 Extend `backend/app/plugins/sockets/base.py`: add `Cardinality.ROUTED`;
      add `SocketBinding.route_prefix: str | None = None`; until T003's
      binding-construction assertions pass
- [x] T007 Extend `backend/app/plugins/sockets/host.py`: `RouteCollisionError`,
      `register_reserved_prefixes`, `bind_routed` (branches off the existing
      `bind()` for `ROUTED` specs — does not rewrite the SINGLETON/FANOUT paths),
      `resolve_page_view` (longest-prefix lookup, respects `PluginState`
      exclusion the same way `resolve()` already does); register `PAGE_VIEW` and
      seed reserved prefixes (T001) at socket-catalog import time, alongside the
      existing `PUBLISH`/`AGGREGATE` registration in `reset_for_testing`; make
      T004 pass

**Checkpoint**: socket + cardinality + route table proven in isolation — user
stories can begin

---

## Phase 3: User Story 1 — Plugin author ships a page without writing React (Priority: P1) 🎯 MVP

**Goal**: The backend half of the delivery path — `render()` is callable through a
real HTTP endpoint, inside the existing error boundary.

**Independent Test**: spec.md User Story 1's Acceptance Scenarios 1–3.

- [x] T008 [P] [US1] Add a `core/page-view` fixture plugin to
      `backend/tests/plugins/fixtures.py`: a well-behaved `PageView` returning a
      two-block schema, a raising `render()` variant (for Phase 5's error-boundary
      test), and a `route_prefix="/fixture"` declaration
- [x] T009 [P] [US1] Write failing endpoint tests in
      `backend/tests/test_plugins.py` (or a new
      `backend/tests/plugins/test_page_view_router.py`): `GET
      /api/v1/plugins/{id}/page?path=/fixture` returns the serialized schema for
      the matching fixture; `path=/fixture/sub` resolves the same fulfiller with
      `PageContext.path` set to the full sub-path (prefix match, not exact,
      spec.md Acceptance Scenario 2); unknown `id` → 404; `id` known but not the
      owner of `path` → 404
- [x] T010 [US1] Implement the endpoint in `backend/app/plugins/router.py`:
      resolve via `host.resolve_page_view`, build `PageContext`, call `render()`
      inside the *existing* `_route_boundary` (loader.py — no new isolation
      mechanism), translate `PageSchema` to the wire model (`PageSchemaPublic`,
      data-model.md); wire the route mount in `loader.py` alongside the existing
      `api_router` mounting; make T009 pass
- [x] T011 [P] [US1] Frontend typed client: `frontend/lib/api/page-view.ts` —
      `fetchPluginPage(pluginId, path)` calling T010's endpoint, typed against the
      wire shape

**Checkpoint**: a plugin can declare a page and have it served as data over HTTP —
proves FR-001–FR-003, FR-012

---

## Phase 4: User Story 2 — Operator opens a plugin page and sees it render (Priority: P2)

**Goal**: The frontend half — the catch-all route + `<SchemaRenderer>` + the v1
block components, so the schema actually becomes pixels.

**Independent Test**: spec.md User Story 2's Acceptance Scenarios 1–3.

- [~] T012 [P] [US2] Write `<SchemaRenderer>` component tests (Vitest/RTL,
      confirm/establish the frontend test setup if not already present) covering:
      each v1 block type renders its expected DOM shape; an unrecognized block
      `type` renders the visible placeholder (not a thrown error, not a blank
      region) — spec.md FR-006
- [x] T013 [US2] Implement `frontend/components/plugin-page/SchemaRenderer.tsx` +
      `frontend/components/plugin-page/blocks/*` (Heading, Prose stub — real
      `react-markdown` wiring is T017 — Card, Callout, StatusBadge, Grid, Button,
      ButtonRow, Image, List, Divider, Section, EmbedRoute) built from the
      existing `components/ui/*` primitives; make T012 pass
- [x] T014 [US2] Implement the catch-all route
      `frontend/app/(plugins)/[...slug]/page.tsx`: resolve the registered prefix
      from the plugin listing (`lib/api/plugins.ts`, already typed per spec 002
      T016), fetch via T011's client, render through `<SchemaRenderer>`; an
      unmatched path falls through to the substrate's normal not-found handling
      (spec.md FR-013)
- [x] T015 [P] [US2] `StatusBadge` renders the three `Maturity` states
      (REAL/STUB/PLANNED) using the same visual language the plugin listing
      already uses for maturity elsewhere in the app (consistency check, no new
      vocabulary — spec.md Key Entities)
- [~] T016 [P] [US2] `pnpm tsc --noEmit && pnpm build` clean with the new route +
      components

**Checkpoint**: US1 + US2 — a fixture plugin's page is clickable end to end from
the sidebar

---

## Phase 5: User Story 3 — No plugin-authored code executes in the browser (Priority: P1 — security)

**Goal**: Prove the property the whole ADR exists for, as tests — not just as an
implementation detail of T013/T017.

**Independent Test**: spec.md User Story 3's Acceptance Scenarios 1–4.

- [~] T017 [US3] Implement `Prose` for real: `react-markdown` with no raw-HTML
      plugin (research.md R1); write the adversarial test first — a `Prose` block
      containing `<script>alert(1)</script>` and an `<img onerror=...>` payload
      renders with the script/handler inert (never executes, never appears as
      raw markup in the DOM) — spec.md Acceptance Scenario 1
- [~] T018 [P] [US3] Implement the internal-vs-external link classification
      shared by `Prose` (Markdown-rendered links), `Button`, and `EmbedRoute`
      (research.md R1 residual): an external target renders visibly marked and
      requires an explicit click, never auto-navigates; write the test first
      (Acceptance Scenario 2)
- [x] T019 [P] [US3] `EmbedRoute` pointing at a non-existent substrate route
      degrades to the same visible placeholder as an unknown block type — not a
      thrown error (Acceptance Scenario 3 extension, ties to T012)
- [x] T020 [US3] End-to-end collision test using T004's fixtures plus a live
      loader boot: two fixture plugins with overlapping `route_prefix`es, or one
      claiming a T001 reserved prefix, abort startup with `RouteCollisionError`
      naming both plugins/the collision (Acceptance Scenario 4) — this should
      already be proven at the unit level by T004; this task is the integration
      check through the real `load_plugins()` path, mirroring how spec 002 T029
      re-verified unit-level guarantees end to end

**Checkpoint**: US1 + US2 + US3 — the socket is safe to point real plugins at

---

## Phase 6: User Story 4 — `sane-plugin-showroom` renders end to end (Priority: P3 — proof)

**Goal**: Wire the reference consumer; find and close any vocabulary gap before
calling v1 done (ADR_S0016 §7, spec.md Assumptions).

**Independent Test**: spec.md User Story 4's Acceptance Scenarios 1–2.

- [ ] T021 [US4] **(sane-plugins repo)** Implement `ShowroomView` in
      `sane-plugins/companion/showroom/sane_plugin_showroom/plugin.py` (or a new
      `page_view.py` alongside `content.py`/`router.py`): maps each existing
      `TourStop` to a `PageSchema` (`Heading` + `StatusBadge(maturity)` +
      `Prose(body)` + optional `Button(try_it)`, per ADR_S0016 §7); add the
      `SocketBinding(socket="core/page-view", ..., route_prefix="/showroom")` to
      `ShowroomPlugin.fulfills`; run `assert_fulfills(ShowroomView, PAGE_VIEW)`
      (existing conformance helper, no new tooling) in the plugin's own test
      suite, pinned against this sane-core version range
- [ ] T022 [US4] Render every `TourStop` through `<SchemaRenderer>` in an
      integration test (either in `sane-core` against a fixture-pinned showroom,
      or in `sane-plugins` against a fixture sane-core — whichever the existing
      cross-repo test convention favors, confirm during implementation) and
      assert zero unknown-block placeholders (spec.md SC-002); any gap forces a
      block-vocabulary addition here (socket MINOR) before sign-off, not a silent
      showroom-side workaround
- [ ] T023 [P] [US4] Wire the showroom's existing `nav` entries (already declared,
      per the `sane: 3` session) to resolve through the new catch-all route —
      closes the exact gap that session's ADR_S0016 Context section named ("the
      plugin can declare a nav path but can't yet deliver the page")

**Checkpoint**: all four stories independently functional; the reference consumer
is live

---

## Phase 7: Polish & Cross-Cutting

- [x] T024 [P] Coverage drive: `COVERAGE_CORE=sysmon uv run pytest --cov=app` —
      ≥80% on `app/plugins/sockets/page_view.py`, the `host.py`/`loader.py`
      deltas, and `app/plugins/router.py`'s new endpoint (spec.md SC-006)
- [~] T025 [P] Frontend coverage: `<SchemaRenderer>` + all block components +
      the catch-all route, same 80% floor applied consistently with the backend
- [ ] T026 [P] Documentation: `CHANGELOG.md` `[Unreleased]` entry moves from
      "Next up" to `Added` (new socket, `ROUTED` cardinality, endpoint, frontend
      route); `backend/docs/ARCHITECTURE.md` plugin section gains a `core/page-view`
      subsection describing the delivery path (mirrors spec 002 T035)
- [~] T027 Run the full suite end-to-end (dev + `docker compose up`); `uv run
      ruff check . && uv run ruff format --check .`; `pnpm tsc --noEmit && pnpm
      build`; capture results for QAE; open the HITL gate (public API change +
      new frontend route touching every plugin's operator-visible surface) with
      SEC review notes specifically on T017/T018's script-stripping and
      external-link-labeling code paths — the two places a review should look
      hardest, per spec.md User Story 3

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: needs T001/T002 (constants + dependency in place);
  blocks all stories
- **US1 (Phase 3)**: needs Phase 2; T005/T006/T007 → T010 → T011
- **US2 (Phase 4)**: needs US1's endpoint (T010, T011); T013 → T014
- **US3 (Phase 5)**: T017/T018/T019 extend US2's components directly (can start
  once T013 exists); T020 needs US1's loader wiring (T007/T010) for the
  integration-level check
- **US4 (Phase 6)**: needs US2's renderer (T013/T014) and US1's endpoint; lives
  partly in `sane-plugins` — coordinate the commit sequence (sane-core's socket
  ships first, showroom's binding lands once it can pin against it)
- **Polish (Phase 8)**: after all desired stories; T027 last

### Parallel Opportunities

- T001 ∥ T002 (Setup)
- T003 ∥ T004 (Foundational tests); T005 depends on T003 passing conceptually but
  is the implementation task that makes it pass — sequential within the pair, same
  as spec 002's convention
- After Phase 2: US1's T008 ∥ T009 (fixtures vs. test file); T011 ∥ T010 once T010
  lands
- US3's T017 ∥ T018 ∥ T019 (different components/files)
- US4's T021 (sane-plugins) can start as soon as Phase 2 + T010 are stable enough
  to pin against, even before US2's frontend work finishes, since T021 is backend
  wiring only

## Implementation Strategy

MVP = Phases 1–3 (US1): the backend contract alone proves a plugin can deliver a
page as data, closing ADR_S0016's core gap even before any pixel renders. Ship
order thereafter: US2 (make it visible), US3 (prove the security property that
justified the whole design — do not treat as an afterthought bolted onto US2),
US4 (the reference-consumer proof spec.md and ADR_S0016 §7 both call the real
finish line for v1), Polish. Stop and validate at every checkpoint, same discipline
as spec 002.
