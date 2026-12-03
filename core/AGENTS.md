# AGENTS.md — sane-core

Repo-scoped agent guidance only. The portfolio agent roster (role codes,
behavioral contracts, permission model) moved to **tortu-squad**
(`tortu-tools/tortu-squad/agents/AGENTS.md`) per HPO ruling `sane/3` Q3
(2026-07-05) — a substrate repo does not carry the portfolio's operating
model.

## Working in this repo

- **Canon**: this repo derives from the Tortu Root Constitution, pinned via
  `charter/sane-core-definition.yaml` (`derived_from`). Read
  `.specify/memory/constitution.md` before making decisions.
- **Doctrine**: substrate purity — the code must not care what derives from
  it. Product references belong in distributions; Helm appears here only as
  an exemplar pointer in the README.
- **Decisions**: ADRs live in `sane-dev/adr/` (S-series). Immutable once
  Accepted; revisions require a superseding ADR. Open questions go through
  the review queue, not ad-hoc choices.
- **Specs**: spec-kit cycles in `specs/` (001 auth, 002 plugin host,
  003 extraction wave 1, …). Follow the house exemplars.
- **Releases**: SemVer per ADR_S0001; every release updates `CHANGELOG.md`;
  breaking pre-1.0 releases ship upgrade notes in `sane-dev/upgrades/`.
- **Gates**: backend `uv run pytest --cov=sane_core` (backend/), frontend
  `pnpm build` (frontend/) — or the build-MCP profiles `test` / `fe-build`.
  Merges to `main` are HITL-gated.

## Related

- `CLAUDE.md` — repo context for coding agents
- `docs/BUILDING_ON_SANE.md` / `docs/REFACTORING_ONTO_SANE.md` — how apps
  derive from this substrate
