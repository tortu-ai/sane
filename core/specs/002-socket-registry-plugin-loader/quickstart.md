# Quickstart: Validating the Plugin Host

**Feature**: 002-socket-registry-plugin-loader | **Date**: 2026-07-04

Validation guide — proves the host end-to-end. Shapes live in
[data-model.md](./data-model.md) and [contracts/](./contracts/); implementation
detail lives in tasks.md.

## Prerequisites

- Backend running from an installed checkout (`uv sync` then `uv run uvicorn
  app.main:app --reload`) — entry points require the project to be installed, which
  `uv sync` does.
- An authenticated session (any login method) — `GET /api/v1/plugins` requires auth.
- Optional for Scenario 5: a Ghost connection configured in the Connections hub.

## Scenario 1 — Built-ins load through discovery (US1, SC-005)

```bash
curl -s -b "$SESSION_COOKIE" localhost:8000/api/v1/plugins | jq '.[].id, .[].status'
# expect: "design-agent" and "blog-targets", both status.state == "loaded"
```

1. Confirm `blog-targets.fulfills` shows six `bound` bindings (publish + aggregate ×
   ghost/substack/medium) and `targets` labels Ghost `real`, Substack/Medium `stub`.
2. Confirm the Design Agent's routes and sidebar nav behave exactly as before this
   feature (no path or manifest identity change).
3. Grep check: `grep -rn "from app.plugins import builtin" backend/app/` returns
   nothing — the import side-effect path is gone.

## Scenario 2 — Broken plugin degrades visibly, not fatally (US2, SC-001/SC-002)

Using the test-fixture broken plugin (see `backend/tests/plugins/fixtures.py`), or
any local package whose entry point raises on import:

1. Pin + install it, boot the backend.
2. Expect: startup **completes**; log shows `plugin.load_failed id=...`;
   `GET /api/v1/plugins` includes the plugin with `status.state == "failed"` and a
   short error summary (no secrets, no full traceback in the API).
3. Confirm design-agent and blog-targets still show `loaded` and their routes work.

## Scenario 3 — Pin gate (US1)

1. Install a plugin package **without** adding it to `[tool.sane.plugins]` → boot →
   status `skipped`, `reason: "not_pinned"`, log `plugin.skipped reason=not_pinned`.
2. Add a pin for a distribution that is **not installed** → boot fails loudly with
   `plugin.missing` naming the distribution. Remove the pin → boots clean.
3. Boot twice with the same pins → `jq '[.[].id]'` output is identical both times
   (SC-003).

## Scenario 4 — Opt-out flag (US5, SC-006)

```bash
SANE_PLUGINS_DISABLED=design-agent uv run uvicorn app.main:app
```

1. Expect: `GET /api/v1/plugins` shows design-agent `skipped` / `reason: "disabled"`;
   its API routes return 404; blog-targets unaffected.
2. Restart without the flag → design-agent fully restored.

## Scenario 5 — Publish/stats fan out through sockets (US3, SC-004)

1. With a Ghost connection configured, publish a post to it from the workspace →
   expect a `PublicationAttempt` success row, exactly as before.
2. Publish to Ghost + Substack together → Substack (stub) records its failure row,
   Ghost still succeeds — one target never blocks another.
3. Pull the stats roll-up → per-source rows appear, error rows for raising sources.
4. Code check: `grep -rn "_ADAPTER_REGISTRY" backend/app/` returns nothing — the
   hand-maintained dispatch dict is gone; publisher/aggregator go through
   `host.dispatch_fanout`.

## Scenario 6 — Author tooling (US4, SC-007)

```python
from app.plugins.sockets.publish import PUBLISH
from app.plugins.sockets.testing import assert_fulfills
from app.workspace.adapters.ghost import GhostAdapter

assert_fulfills(GhostAdapter, PUBLISH)          # passes

class Wrong:
    async def publish(self, wrong_name):        # wrong parameter name
        ...

assert_fulfills(Wrong, PUBLISH)                 # AssertionError with a signature diff
```

Also verify the incompatible-version path: a fixture binding declaring
`socket_version="9.0.0"` loads its plugin with `status.state == "incompatible"`, the
binding shows `compat: "incompatible"`, and it never appears in fan-out.

## Scenario 7 — Quality gates

```bash
cd backend
uv run ruff check . && uv run ruff format --check .
COVERAGE_CORE=sysmon uv run pytest --cov=app
# expect: full suite green; >=80% on app/plugins/** (loader, sockets, builtin)
```

Startup timing sanity: discovery adds < 100 ms with the built-ins + fixtures
(SC-008) — check the startup log timestamps.
