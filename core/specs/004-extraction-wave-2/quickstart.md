# Quickstart: Validating Extraction Wave 2

**Feature**: 004-extraction-wave-2 | **Date**: 2026-07-04

Validation guide — proves the two-repo cutover end to end. Mechanism
decisions live in [research.md](./research.md); the model-ownership boundary
in [data-model.md](./data-model.md); task detail in [tasks.md](./tasks.md).

## Prerequisites

- Sibling checkouts: `<parent>/sane-core` and `<parent>/sane-plugins`.
- `SP`: `cd sane-plugins && uv sync` (workspace: four packages + editable
  sane-core).
- `SC`: `cd sane-core/backend && uv lock && uv sync` (default groups —
  installs all four plugin packages editable via `[tool.uv.sources]`).
- Backend running: `uv run uvicorn app.main:app --reload`; an authenticated
  session; a second reachable Sane instance (or the dev seed app) for
  Scenario 2's registration.

## Scenario 1 — Five plugins load from their own distributions (US1, SC-003)

```bash
curl -s -b "$SESSION_COOKIE" localhost:8000/api/v1/plugins | \
  jq '.[] | {id, distribution: .status.distribution // .distribution, state: .status.state}'
```

1. Expect exactly five rows, all `loaded`: `design-agent` (dist `sane-core`),
   `publish` (0.1.1), `aggregate` (0.1.1), `app-registry`
   (`sane-plugin-app-registry` 0.1.0), `theming` (`sane-plugin-theming`
   0.1.0).
2. `app-registry` and `theming` show `fulfills: []` and no targets — they are
   route/service plugins (research R7).
3. Grep check (SC-002):
   `grep -rn "registry.service\|registry.poller\|themes.service\|themes.defaults" backend/app backend/tests`
   → empty.

## Scenario 2 — Registry parity (US1, SC-004/SC-006)

1. `POST /api/v1/registry/register` with a reachable base URL → 201, body
   identical in shape to v0.5.0 (manifest persisted, status `unknown`).
2. Same URL again → 409 with the duplicate detail text; an unreachable URL →
   400 naming the manifest fetch failure.
3. With `REGISTRY_HEALTH_INTERVAL_SECONDS` small (e.g. 15), wait a tick →
   `GET /api/v1/registry` shows `status` transitioned (`healthy`/`offline`),
   `last_health_at` fresh — the poller now runs from the plugin's
   `startup()` hook.
4. `DELETE /api/v1/registry/{id}` → 204, idempotent on repeat.
5. OpenAPI parity (SC-004): the `(method, path)` set under `/api/v1/registry`
   and `/api/v1/themes` in `/openapi.json` matches the pre-wave capture
   (`tests/plugins/route_parity_wave2.json`).

## Scenario 3 — Theming parity (US1, SC-006)

1. Fresh operator: `GET /api/v1/themes` → neutral + dark defaults seeded,
   neutral active — identical rows to v0.5.0.
2. Create / rename-conflict (409) / update / activate (exclusivity: old
   active flips off) / delete → same codes and details as v0.5.0.
3. The frontend Themes and Registry pages work unchanged (zero frontend
   diffs this wave — FR-014).

## Scenario 4 — Bare substrate degrades visibly (US2)

Boot with an empty pin table (`SANE_PYPROJECT_PATH=/tmp/bare/pyproject.toml`
pointing at a pyproject with `[tool.sane]` and no plugins table):

1. Startup completes; plugin listing shows `design-agent` only; no poller
   task exists.
2. `GET /api/v1/registry` and `GET /api/v1/themes` → 404 (routes absent) —
   no 500s.
3. With pre-existing `registered_apps` rows: publish/stats flows over
   registered apps behave exactly as before (substrate-owned model), but
   `last_health_at` stops advancing — the documented stale-health caveat.
4. Pin `sane-plugin-app-registry = "0.1.0"` WITHOUT installing it → boot
   fails loudly with `plugin.missing` naming the distribution (US2.4).
   Remove the pin → boots clean.
5. Break a `startup()` hook (dev seam / monkeypatched plugin): boot
   continues, the plugin's status carries the error, its routes still serve,
   `GET /api/v1/plugins` shows the failure (research R4 isolation).

## Scenario 5 — Standalone plugin suites (US3, SC-005)

```bash
cd sane-plugins
./scripts/test.sh
# expect: four suites green — publish, aggregate, app-registry (service/
# router/poller ports + plugin shape), theming (router port + plugin shape);
# coverage ≥80% each
```

## Scenario 6 — Wheel consumption without the monorepo (SC-005)

```bash
cd sane-plugins
for p in sane-plugin-publish sane-plugin-aggregate sane-plugin-app-registry sane-plugin-theming; do
  uv build --package "$p"
done
python -m venv /tmp/w2 && /tmp/w2/bin/pip install -e ../sane-core/backend dist/*.whl
/tmp/w2/bin/python -c "from importlib.metadata import entry_points; \
print(sorted(ep.name for ep in entry_points(group='sane.plugins')))"
# expect: ['aggregate', 'app-registry', 'design-agent', 'publish', 'theming']
```

## Scenario 7 — Quality gates

- Profile `test` (sane-core backend pytest + coverage) — green, ≥80% touched
  modules; route-parity test green.
- Profile `fe-build` (frontend typecheck + build) — green, zero frontend
  diffs.
- `uv run ruff check . && uv run ruff format --check .` in
  `sane-core/backend`; ruff clean across the sane-plugins workspace.
- Alembic check (SC-007): autogenerate against a migrated dev DB → empty
  diff; `alembic/versions/` untouched by the wave.
