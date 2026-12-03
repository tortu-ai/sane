# Quickstart: Validating Extraction Wave 1

**Feature**: 003-extraction-wave-1 | **Date**: 2026-07-04

Validation guide — proves the two-repo cutover end to end. Mechanism decisions
live in [research.md](./research.md); task detail in [tasks.md](./tasks.md).

## Prerequisites

- Sibling checkouts: `<parent>/sane-core` and `<parent>/sane-plugins`.
- `SP`: `cd sane-plugins && uv sync` (workspace: both packages + editable
  sane-core).
- `SC`: `cd sane-core/backend && uv lock && uv sync` (default groups — installs
  the two plugin packages editable via `[tool.uv.sources]`).
- Backend running: `uv run uvicorn app.main:app --reload`; an authenticated
  session; optional Ghost connection for Scenario 2.

## Scenario 1 — Packages load from their own distributions (US1, SC-003)

```bash
curl -s -b "$SESSION_COOKIE" localhost:8000/api/v1/plugins | \
  jq '.[] | {id, distribution: .status.distribution // .distribution, state: .status.state}'
```

1. Expect exactly: `design-agent` (dist `sane-core`), `publish`
   (dist `sane-plugin-publish` 0.1.0), `aggregate` (dist
   `sane-plugin-aggregate` 0.1.0) — all `loaded`. No `blog-targets` row.
2. `publish` shows 3 targets (ghost `real`, substack/medium `stub`) and 3 `bound`
   `core/publish` bindings; `aggregate` shows 3 `bound` `core/aggregate` bindings.
3. Grep check (SC-002):
   `grep -rn "workspace.adapters\|blog_targets" backend/app backend/tests` → empty.

## Scenario 2 — Behavior parity (US1, SC-006)

1. With a Ghost connection configured, publish a post → `PublicationAttempt`
   success row with external id/url, exactly as v0.4.0.
2. Publish to Ghost + Substack → Substack stub records FAILED, Ghost succeeds.
3. Select a github-pat connection as destination → SKIPPED row, same detail text.
4. Pull the stats roll-up → per-source rows via the aggregate fulfillers;
   registered-app rows unchanged.

## Scenario 3 — Bare substrate degrades visibly (US2)

Boot with an empty pin table (e.g. `SANE_PYPROJECT_PATH=/tmp/bare/pyproject.toml`
pointing at a pyproject with `[tool.sane]` and no plugins table, or a venv without
the `plugins` dependency-group AND no pins):

1. Startup completes; plugin listing shows `design-agent` only.
2. Publish to a platform connection → SKIPPED/no-fulfiller detail, request 200.
3. Stats roll-up → degradation detail rows; other sources still report.
4. Now pin `sane-plugin-publish = "0.1.0"` in a pyproject visible to the loader
   WITHOUT the package installed → boot fails loudly with `plugin.missing`
   naming the distribution (US2.4). Remove the pin → boots clean.

## Scenario 4 — Standalone plugin suites (US3, SC-004)

```bash
cd sane-plugins
./scripts/test.sh
# expect: sane-plugin-publish suite green (adapters + conformance 3×2 matrix +
# manifest shape), sane-plugin-aggregate suite green; coverage ≥80% each
```

## Scenario 5 — Wheel consumption without the monorepo (SC-005)

```bash
cd sane-plugins
uv build --package sane-plugin-publish && uv build --package sane-plugin-aggregate
python -m venv /tmp/w1 && /tmp/w1/bin/pip install \
  -e ../sane-core/backend dist/sane_plugin_publish-0.1.0-*.whl \
  dist/sane_plugin_aggregate-0.1.0-*.whl
/tmp/w1/bin/python -c "from importlib.metadata import entry_points; \
print(sorted(ep.name for ep in entry_points(group='sane.plugins')))"
# expect: ['aggregate', 'design-agent', 'publish']
```

## Scenario 6 — Quality gates

- Profile `test` (sane-core backend pytest + coverage) — green, ≥80% touched
  modules.
- Profile `fe-build` (frontend typecheck + build) — green, zero frontend diffs.
- `uv run ruff check . && uv run ruff format --check .` in `sane-core/backend`;
  ruff clean across the sane-plugins workspace.
