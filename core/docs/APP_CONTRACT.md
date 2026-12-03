# Sane App Contract

> Specification for Tier 1 (Sane App) and Tier 2 (WordPress via bridge plugin) connections. If your app implements this contract, it becomes a first-class citizen in any Sane instance.

> **Status: Live.** This contract is implemented and served by sane-core as of 0.3.0 (namespace rename) and 0.4.0. The Sane app starter template ships in Phase 5.

> **v0.3.0 rename (hard cut):** this contract carried a distribution-branded name and endpoint namespace before sane-core v0.3.0. The namespace is now `sane-*` only — no legacy aliases are served. See CHANGELOG.md for the mapping.

> **Persistence:** every app's state MUST persist to a durable, container-external location — see [PERSISTENCE.md](./PERSISTENCE.md) for the normative contract.

---

## Required Endpoints

Every app that connects to a Sane instance must serve:

### 1. Manifest

```
GET /.well-known/sane-manifest.json
```

Returns the app's identity, capabilities, nav, and API map. Fetched by the hub at registration time and cached.

```json
{
  "id": "open-parcels",
  "name": "Open Parcels",
  "version": "1.0.0",
  "type": "sane-app",
  "base_url": "https://openparcels.io",
  "capabilities": ["content", "analytics"],
  "nav": [
    { "label": "Dashboard", "path": "/dashboard", "icon": "layout-dashboard" },
    { "label": "Listings", "path": "/listings", "icon": "map-pin" }
  ],
  "sane_api": {
    "base": "/api/v1/sane",
    "content": "/api/v1/sane/content",
    "analytics": "/api/v1/sane/analytics",
    "health": "/api/v1/health"
  },
  "required_connections": [],
  "auth": {
    "type": "sane-sso",
    "public_key_endpoint": "https://your-sane-instance.example/.well-known/sane-public-key"
  }
}
```

### 2. Health

```
GET /api/v1/health
```

Returns a health signal the hub can poll on a schedule (default: 5min).

```json
{ "status": "ok", "version": "1.0.0" }
```

### 3. Content (capability-gated)

Only required if `capabilities` includes `"content"`.

```
GET  /api/v1/sane/content          # List content items
POST /api/v1/sane/content          # Create/publish content
```

Content schema spec TBD — will align with `backend/sane_core/content/schemas.py` once Phase 3 lands.

### 4. Analytics (capability-gated)

Only required if `capabilities` includes `"analytics"`.

```
GET /api/v1/sane/analytics         # Return PlatformStats summary
```

Stats schema spec TBD — will align with `backend/sane_core/workspace/aggregator.py` once Phase 3 lands.

---

## Authentication

Tier 1 apps use **Sane SSO** — the hub issues RS256-signed JWTs with scoped claims (user id, email, roles). The app validates via the hub's public key endpoint (`/.well-known/sane-public-key`). No per-request callback needed.

Tier 2 (WordPress) uses an API key stored in the hub's Connections Hub. The Sane connect plugin consumes it on the WP side.

Phase 2 will finalize the SSO flow.

---

## Component Library Guidance (for the Sane app template, Phase 5)

The default Sane app template ships **shadcn/ui + Tailwind 4** on **Next.js 15 App Router**, matching sane-core. This keeps the AI-codegen pipeline and Design Agent (Phase 4) working end-to-end.

### Per-app swap recipes (Phase 5 target)

Apps with batteries-included needs (rich data grids, date pickers, dropzones) can swap the primitive library. Swap paths supported by the template:

| Target | Effort | When to choose |
|---|---|---|
| shadcn/ui (default) | n/a | AI-codegen priority, custom brand, deep theming, consistent with the Sane ecosystem |
| Mantine | ~1 day | Need DataGrid + DatePicker + RichText out of box |
| MUI | ~2-3 days | Google Material aesthetic for enterprise clients |
| Chakra | ~1-2 days | Content-editor / CMS-heavy apps |
| Ant Design | ~1 day | Admin-panel speed with opinionated defaults |

**Preferred: stay on shadcn + extended registries.** Before swapping, check:
1. `originui.com` — 400+ shadcn-style components (DataTable, DatePicker, FileUpload, Dropzone)
2. `tremor.so` — dashboard + chart components
3. `aceternity/ui` — motion-heavy components
4. `shadcn blocks` — full-page patterns

Swapping wholesale is supported but loses: (a) Design Agent component generation, (b) visual consistency with sane-core, (c) AI-codegen fidelity. Use when the tradeoff is explicitly worth it.

---

## What You Give Up vs. Standalone

Going Tier 1 (satellite mode) means:
- The hub owns your user identity via SSO — logout from the hub logs out from the app
- The hub manages your external service credentials — the app requests delegated tokens, not raw creds
- The hub can publish content to your app from the Workspace editor
- The hub shows your app in the operator's global nav

You keep:
- Your own database and domain models
- Your own routes, business logic, frontend
- The ability to detach (see `docs/SETUP.md` → satellite→standalone migration, Phase 5)

---

## Sane App Starter Template (Phase 5)

The `sane-cli` scaffolder ships this contract pre-implemented. Scaffold a new app, pick local or satellite mode, and you have a running authenticated app that passes Sane App Contract validation.

---

*Full contract specification finalizes in Phase 2 (Registry). Content + analytics schemas finalize in Phase 3.*
