# blog-publish

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/blog-publish/` is a **capability plugin for blog destinations** locked in by triage decision D10. It ships target adapters for blog-style platforms (Ghost, Substack, Medium, WordPress) so any Sane app can publish to one or many of them via the substrate's publish socket. This is the canonical example of D10's lock: **one plugin per modality (blog publishing), many targets inside** — NOT one plugin per platform.

The substrate's `plugins/publish/` fan-out engine dispatches *to* the target adapters this plugin provides. The adapters implement the `PlatformAdapter` ABC (currently `sane-core/app/workspace/adapters/base.py`): `publish()` + `get_stats()` + connection credential consumption.

## What it does

- Ships **target adapters** for blog publishing platforms:
  - **Ghost** — real implementation (Admin API, JWT auth, posts + tags) — current `sane-core/app/workspace/adapters/ghost.py`
  - **Substack** — stubbed adapter shape; needs design pass on what API surface Substack offers (current `substack.py` is a stub)
  - **Medium** — stubbed; Medium's legacy publishing API is partial / deprecated; needs research
  - **WordPress** — planned; couples with `plugins/api-key-connect/`'s WordPress target adapter for credentials
- Provides per-target stats normalization for `plugins/aggregate/` consumption
- Provides setup UI per target (connection picker, default-blog selection, scheduling options where applicable)
- Surfaces capability declaration to the publish socket: "this target supports immediate publish / scheduled publish / draft / etc."

## Architecture

**Socket**: none directly — this plugin REGISTERS targets that `plugins/publish/` and `plugins/aggregate/` dispatch into (opt-in)
**Auto-install**: no — opt-in
**Hub-install-only**: no

```
blog-publish/
├── adapters/
│   ├── ghost.py
│   ├── substack.py
│   ├── medium.py
│   └── wordpress.py
├── base.py               # PlatformAdapter ABC + HelmContent + PublishResult + PlatformStats shapes
├── sane-plugin.json
├── ui/                   # per-target setup
└── README.md
```

The credentials come from `plugins/oauth-connect/` (if the target supports OAuth) or `plugins/api-key-connect/` (e.g., Ghost Admin API key, WordPress App Password). This plugin doesn't store secrets — it consumes Connections.

## Source references

- `sane-core/backend/app/workspace/adapters/ghost.py` — real Ghost Admin API integration that becomes this plugin's Ghost target.
- `sane-core/backend/app/workspace/adapters/substack.py` — current stub.
- `sane-core/backend/app/workspace/adapters/medium.py` — current stub.
- `sane-core/backend/app/workspace/adapters/base.py` — `PlatformAdapter` ABC + `HelmContent` + `PublishResult` + `PlatformStats` shapes. The base may stay in substrate as a socket contract, or move into this plugin — pending S0003.
- Triage decision **D10** — modality-grouped (one blog-publish plugin, many targets) — NOT one plugin per platform.

## Open questions for the Spec-Kit run

1. Where does the `PlatformAdapter` ABC live — in sane-core as the canonical publish socket contract, or in this plugin as the modality's local contract? (Probably substrate, pending S0003.)
2. Substack — does the modern Substack API allow programmatic publishing, or is the adapter limited to RSS-only consumption?
3. Medium — is the legacy publishing API viable, or is this a "you can read stats but not publish" adapter?
4. WordPress — coordinate with `plugins/api-key-connect/` (Application Passwords) for credential storage.
5. Does each blog target also implement a corresponding ingestion path for `plugins/quarry/`'s Acquire stage (read your own publishes back into the knowledge store)?
6. Manifest shape for target declaration — pending S0004.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
