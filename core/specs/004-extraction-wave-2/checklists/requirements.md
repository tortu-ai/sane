# Specification Quality Checklist: Extraction Wave 2 — App Registry + Theming to sane-plugins

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-07-04
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Implementation-shaped vocabulary in the spec — `sane-plugin-<id>` dists,
  the `sane.plugins` entry-point group, `[tool.sane.plugins]` pins,
  `api_prefix`, model/table names, Alembic A-half — is **ratified contract
  vocabulary from Accepted ADRs** (S0013 §1–§5, S0005 §3, S0003 §5, S0001
  §1 + A-half) and the shipped spec 002/003 surfaces, mirroring the
  003-checklist precedent. FRs restate those contracts at requirements
  level.
- Zero [NEEDS CLARIFICATION] markers, but **two explicit HPO flags** are
  carried in research.md and gate implementation (not planning): R3
  sanctioned-import-surface wording (ratify), R4 `startup()` lifecycle hook
  + ADR_S0013 §5 annotation treatment. Plus one **finding requiring
  acknowledgment**: R9 — the Wave-1 packages must re-release as 0.1.1
  (sane-core range `<0.6` cap) or 0.6.0 cannot resolve them. These are
  policy calls/findings, not spec ambiguities.
- The per-table A-half ruling Inventory v2 delegated to this spec is made
  and grounded: **both `registered_apps` and `themes` are A-half**
  (ADR_S0001 strategy A names the registry and theme tables verbatim;
  research R2 adds the dependency-direction and metadata-completeness
  arguments). data-model.md pins the resulting model-ownership boundary —
  this spec HAS a data-model.md despite zero schema change, inverting Wave
  1's R9 justification, with the reason recorded there.
- Scope boundaries explicit in Assumptions: Wave 3 (spec 005 —
  design-agent/content/workspace split) is a follow-up; **frontend
  extraction deferred to Wave 3** (research R8, recorded as an Inventory v2
  delta); **Settings page split is Wave 3 per Doug's Q2 ruling (sane/3)**;
  sockets/`ConnectionType`/schema/Sane App Contract all frozen this wave.
- SC-002/SC-004/SC-005/SC-007 are mechanically verifiable (grep; OpenAPI
  route-set diff; wheel + entry-point probe; autogenerate empty-diff);
  SC-001/SC-003/SC-006 via the test gates and quickstart Scenarios 1–7.
- All items pass — ready for `/speckit-plan` output review and, after the
  two HPO rulings + R9 acknowledgment, implementation (HITL-gated: two
  repos, >10 files, BREAKING release).
