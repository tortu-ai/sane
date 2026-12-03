# aggregate

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/aggregate/` is the **default aggregate-socket fulfiller** — the analytics roll-up engine that pulls stats from registered satellites and Tier 3 platforms into one normalized dashboard view. The mirror of `plugins/publish/`: where publish fans content out, aggregate pulls metrics in. Locked in by triage decision D7 as a separate hub-install-only plugin.

## What it does

- Fulfills sane-core's `aggregate-socket` — the abstract "pull metrics from many sources" contract
- Provides the **analytics aggregator** (current `sane-core/backend/app/workspace/aggregator.py`):
  - Parallel pulls via `asyncio.gather` with per-call timeout (currently 15s)
  - Per-source try/except so one failure never blocks others
  - Normalizes per-platform metrics into a `PlatformStatsPublic` shape (source, label, views, subscribers, engagement, detail)
- Handles **two source shapes**:
  - **Tier 3 Connections** — calls `adapter.get_stats()` on platform adapters from capability plugins (`plugins/blog-publish/`, etc.)
  - **Tier 1 / Tier 2 RegisteredApps** — GETs `/api/v1/helm/analytics` (or the path the manifest advertises) from the satellite
- Surfaces aggregated stats to operator dashboards
- Logs aggregation summaries for operator visibility

## Architecture

**Socket**: `core/aggregate` — defined in sane-core today (`sane_core/plugins/sockets/aggregate.py`)
**Auto-install**: yes — but conditional on hub mode
**Hub-install-only**: **YES** — loaded only when `SANE_HUB_ENABLED=true`. Spokes never install this.

```
aggregate/
├── engine.py             # asyncio.gather over Connections + RegisteredApps
├── normalize.py          # per-platform metrics → PlatformStatsPublic shape
├── schemas.py            # PlatformStatsPublic
├── sane-plugin.json
└── README.md
```

Like publish, aggregate does NOT own the per-platform adapter implementations — capability plugins (`plugins/blog-publish/`, future social plugins) ship those, and aggregate calls into them.

## Source references

- `sane-core/backend/app/workspace/aggregator.py` — canonical aggregator implementation (133 LOC, asyncio.gather pattern over Connection.get_stats() + RegisteredApp.GET).
- `sane-core/backend/app/workspace/schemas.py` — `PlatformStatsPublic` shape moves with the engine.
- `sane-core/KICKOFF.md` Phase 3 — Workspace + Analytics design context.
- Triage decision **D7** — separate plugin (NOT folded into publish).

## Open questions for the Spec-Kit run

1. Does aggregate own a time-series cache for historical metrics, or only surface point-in-time pulls?
2. Pull policy — on-demand only, or scheduled background polls feeding a cache?
3. Granularity normalization — how does aggregate handle platforms reporting different time windows (daily vs. all-time)?
4. Does this plugin expose its own API endpoints, or only render through dashboard widgets registered by other plugins?
5. Manifest field for declaring hub-install-only constraint — pending S0003.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
