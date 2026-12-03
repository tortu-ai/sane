# API Contract: Plugin Host HTTP Surface

**Feature**: 002-socket-registry-plugin-loader | **Base**: `/api/v1` | **Date**: 2026-07-04

All responses are Pydantic v2 models; errors are `HTTPException` `{"detail": "..."}`
with no stack traces (Constitution IV). This feature **extends one existing endpoint
additively** (sane-core MINOR per ADR_S0001 §1) and adds the plugin-route error
boundary contract. No endpoint is removed or renamed.

## GET /plugins  (extended — ADR_S0013 §5, ADR_S0004 §3)

Authenticated (`CurrentUser`, unchanged). Lists **every discovered plugin** —
loaded, failed, skipped, and incompatible — where today only successfully registered
plugins appear. A failed plugin is now visible, not silently absent.

**200** `list[PluginManifestPublic]`:

```json
[
  {
    "id": "design-agent",
    "name": "Design Agent",
    "version": "0.1.0",
    "description": "Conversational theme generator backed by PydanticAI. ...",
    "required_connections": ["llm-anthropic", "llm-openai", "llm-ollama"],
    "capabilities": ["theme-generation"],
    "nav": [{"label": "Design Agent", "path": "/design", "icon": "palette"}],
    "fulfills": [],
    "targets": [],
    "status": {"state": "loaded", "reason": null, "error": null}
  },
  {
    "id": "blog-targets",
    "name": "Blog Targets",
    "version": "0.1.0",
    "description": "Publishing + stats target adapters for Ghost, Substack, Medium.",
    "required_connections": [],
    "capabilities": [],
    "nav": [],
    "fulfills": [
      {"socket": "core/publish",   "socket_version": "1.0.0", "compat": "bound",
       "target_id": "ghost",    "impl": "app.workspace.adapters.ghost:GhostAdapter"},
      {"socket": "core/aggregate", "socket_version": "1.0.0", "compat": "bound",
       "target_id": "ghost",    "impl": "app.workspace.adapters.ghost:GhostAdapter"},
      {"socket": "core/publish",   "socket_version": "1.0.0", "compat": "bound",
       "target_id": "substack", "impl": "app.workspace.adapters.substack:SubstackAdapter"},
      {"socket": "core/aggregate", "socket_version": "1.0.0", "compat": "bound",
       "target_id": "substack", "impl": "app.workspace.adapters.substack:SubstackAdapter"},
      {"socket": "core/publish",   "socket_version": "1.0.0", "compat": "bound",
       "target_id": "medium",   "impl": "app.workspace.adapters.medium:MediumAdapter"},
      {"socket": "core/aggregate", "socket_version": "1.0.0", "compat": "bound",
       "target_id": "medium",   "impl": "app.workspace.adapters.medium:MediumAdapter"}
    ],
    "targets": [
      {"id": "ghost", "label": "Ghost", "modality": "cloud", "maturity": "real",
       "value_prop": "Publish to your self-hosted or Ghost(Pro) blog via the Admin API.",
       "connection_types": ["platform-ghost"]},
      {"id": "substack", "label": "Substack", "modality": "cloud", "maturity": "stub",
       "value_prop": "Substack publishing is planned; the adapter interface is in place.",
       "connection_types": ["platform-substack"]},
      {"id": "medium", "label": "Medium", "modality": "cloud", "maturity": "stub",
       "value_prop": "Medium publishing is planned; the adapter interface is in place.",
       "connection_types": ["platform-medium"]}
    ],
    "status": {"state": "loaded", "reason": null, "error": null}
  },
  {
    "id": "sane-plugin-broken",
    "name": "sane-plugin-broken",
    "version": "0.0.0",
    "description": "",
    "required_connections": [],
    "capabilities": [],
    "nav": [],
    "fulfills": [],
    "targets": [],
    "status": {
      "state": "failed",
      "reason": null,
      "error": "ImportError: cannot import name 'missing' (sane_plugin_broken/plugin.py:3)"
    }
  }
]
```

### Field semantics

| Field | Notes |
|---|---|
| existing fields | Unchanged shape and meaning. `capabilities` is **Deprecated** (documented; removed at 1.0). |
| `fulfills[].compat` | `bound` (resolvable) \| `incompatible` (version mismatch, excluded) \| `invalid` (failed structural check or unknown socket, excluded). |
| `fulfills[].impl` | `module:Class` reference string — pure data, never a live object. |
| `targets[]` | Declared targets, stubs honestly labeled. **Declared ≠ enabled** — enablement is app config (v1: a matching Connection exists); this endpoint reports declaration only. |
| `status.state` | `loaded` \| `failed` \| `skipped` \| `incompatible` (ADR_S0013 §5). |
| `status.reason` | Only for `skipped`: `not_pinned` \| `disabled`. |
| `status.error` | Secret-free summary (load traceback / binding issues). Full traceback goes to server logs only. |

For plugins that never loaded far enough to produce a manifest (`failed`/`skipped`),
identity fields are backfilled from the entry point + distribution metadata
(`id` = entry-point name, `version` = distribution version or `"0.0.0"`), so every
row is schema-complete.

### Compatibility statement

- Additive only: existing consumers reading `id/name/version/description/
  required_connections/capabilities/nav` are unaffected → **sane-core MINOR**.
- New rows (failed/skipped plugins) appear in the list. Consumers that iterate the
  list to render nav entries MUST filter on `status.state == "loaded"`; sane-core's
  own frontend is updated in this feature. Flagged in CHANGELOG under `Changed`.
- Public API surface change ⇒ HITL gate + SEC/QAE review before merge
  (Constitution, Development Workflow).

## Plugin route error boundary (cross-cutting contract — ADR_S0013 §4)

Any router a plugin exposes (`BasePlugin.api_router`) is mounted by the host wrapped
in an error boundary:

- Unhandled exception in the plugin route ⇒ **500**
  `{"detail": "Plugin 'blog-targets' failed to handle the request"}` — plugin id
  attributed, no stack trace, no secret values.
- Plugin `initialize()` failure ⇒ **503**
  `{"detail": "Plugin 'design-agent' is unavailable"}` (existing behavior,
  unchanged).
- Host and other plugins keep serving in all cases.

## Startup failure contract (not HTTP — process exit)

| Condition | Behavior |
|---|---|
| Pin names an uninstalled plugin | Startup aborts; log `plugin.missing name=<dist> pinned=<version>`. |
| Malformed pin value | Startup aborts; log names the offending `[tool.sane.plugins]` entry. |
| sane-core's own dist metadata unavailable | Startup aborts; log `plugin.host.metadata_missing`. |
| Second compatible SINGLETON fulfiller | Startup aborts; log names socket + both plugin ids. |
| Plugin raises at load/register | Startup **continues**; status `failed`; log `plugin.load_failed id=<id>`. |
| Unpinned entry point | Startup continues; status `skipped`; log `plugin.skipped reason=not_pinned id=<id>`. |
| Disabled plugin id | Startup continues; status `skipped`; log `plugin.skipped reason=disabled id=<id>`. |
