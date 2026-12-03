# Data Model: Extraction Wave 2 — The Model-Ownership Boundary

**Feature**: 004-extraction-wave-2 | **Date**: 2026-07-04

This wave changes **zero** tables, columns, enums, or migrations. This
document exists anyway — the inverse of Wave 1's "no data-model.md"
justification — because the extraction creates a **code boundary through two
data models**, and that boundary (research R2) must be pinned so waves 3+ and
plugin authors can cite it instead of re-litigating it.

## The rule

> **A FOUNDATIONAL table's SQLAlchemy model lives in sane-core, at a stable
> import path, versioned with sane-core's Alembic chain — even when every
> service, router, and task that operates on it extracts to a plugin.
> Plugins import the model; they never define it. Pydantic DTOs move with
> the code that serializes them.**

Grounding: ADR_S0001 A-half (strategy A covers "the auth, **theme**, and
**registry** tables", verbatim); ADR_S0003 substrate-owns-shapes; sane-core
Constitution I (substrate never depends on plugins).

## Entities (all pre-existing; ownership annotated)

### RegisteredApp — SUBSTRATE-OWNED (stays)

- **Module**: `backend/app/registry/models.py` (unchanged path)
- **Table**: `registered_apps` — sane-core Alembic chain
  (`20260419_2032_9b15aedb2b5b` + the 0.3.0 rename data migration); no
  migration moves.
- **Companion enums**: `AppStatus` (unknown/healthy/degraded/offline),
  `AppType` (sane-app/wordpress) — stay with the model (they type columns).
- **Why it cannot move** (research R2): inbound FK
  `publication_attempts.registered_app_id → registered_apps.id`; substrate
  importers `app/workspace/{publisher,aggregator,router}.py` (Tier-1/2
  dispatch + stats rows) and `app/connections/tokens.py` (delegated-token
  app allowlists); `Base.metadata` completeness for autogenerate on a bare
  substrate.
- **Plugin-side consumers** (new, sanctioned per research R3):
  `sane_plugin_app_registry.{service,poller,router}` import
  `RegisteredApp`, `AppStatus`, `AppType`.
- **Writers after the wave**: the plugin (registration/removal/poll
  updates). The substrate only reads — except `ON DELETE` cascades and the
  `SET NULL` on `publication_attempts`, which are schema-level and owner-
  agnostic. A bare substrate performs no writes; rows persist and remain
  readable (US2.3).

### Theme — SUBSTRATE-OWNED (stays)

- **Module**: `backend/app/themes/models.py` (unchanged path)
- **Table**: `themes` — sane-core Alembic chain
  (`20260419_2227_3f3b48989332`); no migration moves.
- **Why it cannot move**: named foundational by S0001 strategy A; metadata
  completeness (FK `themes.owner_id → users.id`); relocating a shipped
  migration would rewrite deployed history (strategy C is for NEW
  plugin-owned tables only — Inventory v2, retired risk).
- **Plugin-side consumers**: `sane_plugin_theming.{service,router}` import
  `Theme`.
- **Writers after the wave**: the plugin exclusively (CRUD, activation,
  default seeding on first access). Nothing in substrate startup touches
  the table; a bare substrate leaves it dormant.

### Pydantic DTOs — PLUGIN-OWNED (move)

Wire shapes move with the routers/services that serialize them (Wave 1 R8
reasoning — plugin-side plumbing; nothing substrate-side imports them after
the wave, verified by the SC-002 grep):

| DTO | From | To |
|---|---|---|
| `ManifestSchema`, `RegistrationRequest`, `RegisteredAppPublic` | `app/registry/schemas.py` | `sane_plugin_app_registry/schemas.py` |
| `ThemeCreate`, `ThemeUpdate`, `ThemePublic` | `app/themes/schemas.py` | `sane_plugin_theming/schemas.py` |
| `DEFAULT_THEMES` catalog | `app/themes/defaults.py` | `sane_plugin_theming/defaults.py` |

Their JSON serializations are frozen this wave (FR-002/FR-003 parity;
SC-004/SC-006 oracles) — moving a DTO is invisible on the wire.

**Test-fixture rule** (research R3 / FR-012): substrate tests needing
registry/theme rows construct them **directly via the substrate-owned
models** (plain ORM inserts with inline manifest dicts), never by importing
plugin services — this keeps the substrate suite green with or without the
plugins' internals and kills the last `app.registry.service` imports in
`tests/test_workspace_{publisher,aggregator}.py` and
`tests/plugins/test_no_blog_plugins.py`.

## Validation rules & state (unchanged, listed for the parity oracle)

- `registered_apps`: unique `manifest_id`, unique `base_url`, owner-scoped
  access; status transitions UNKNOWN → HEALTHY|OFFLINE by the poller (the
  poller writes HEALTHY/OFFLINE only; DEGRADED is reserved surface —
  preserve, don't "fix").
- `themes`: `uq_themes_owner_name`; at most one `is_active` per owner
  (service-enforced exclusivity on activate); defaults seeded idempotently
  (neutral active + dark) on first list/active access.

## Migration impact

**None.** No new revision, no moved revision, no autogenerate diff
(SC-007). The next schema-relevant decision is spec 005's (content tables,
per Inventory v2).
