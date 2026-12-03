# sane-core — SEC forms pass (XSS / injection / validation)

**Author:** Fable-ORC (SEC review) · **Date:** 2026-07-16
**Scope:** Form + user-input surface across both tiers — FastAPI/SQLAlchemy/Pydantic backend and Next.js/React/zod frontend.
**Verdict:** **STRONG posture.** XSS and SQLi are prevented *structurally*, not by scrubbing. One latent stored-XSS landmine (`body_html`) and two low-severity hardening gaps. No exploitable finding today. Current tooling would NOT catch the landmine.
**Status:** proposals only — nothing committed. SEC-touching → HITL gate even though sane-core is push=auto.

---

## What holds up (verified in code, not just docs)

- **No raw-HTML sink anywhere.** Whole-repo search for `dangerouslySetInnerHTML` → 0 hits. The XSS sink does not exist.
- **Plugin pages render through a fixed component vocabulary.** `SchemaRenderer.tsx` maps a server-driven schema onto substrate-owned React components. Plugin data never becomes browser code (ADR_S0016 §5).
- **Markdown is safe by construction.** `ProseBlock.tsx` uses react-markdown with `rehype-raw` deliberately **not** installed → raw `<script>` in markdown is unreachable, not sanitized after the fact.
- **SQLi is structural.** Every query is SQLAlchemy ORM `select()` with bound params (`content/service.py`, `auth/service.py`, all modules). Search for `execute(text` → 0 hits. Backend runs bandit via ruff `S` rules.
- **Validation is layered.** Email validated by Pydantic `EmailStr` (backend) **and** zod `.email()` (frontend) — defense in depth. Email normalized `.strip().lower()` before every store/lookup (dedup + anti-enumeration). Passwords length-bounded, bcrypt cost-12, never logged/returned. Magic-link token pattern-locked `^[0-9a-f]{64}$`. Slugs `^[a-z0-9][a-z0-9_-]*$`. Tags lowercased/deduped. Every field carries an explicit `max_length`.

---

## Findings

### F1 — `body_html` latent stored-XSS landmine  ·  severity: HIGH (latent, currently inert)
`content/schemas.py` `PostCreate`/`PostUpdate` accept up to **400KB of raw HTML** in `body_html`; `service.py` stores it verbatim; `PostPublic` returns it verbatim. No server-side sanitizer in the dependency set (no `nh3`/`bleach`).
- **Inert today** only because `content/compose` and `content/published` pages are "coming soon" placeholders — nothing renders it.
- **Arms the moment** anyone builds the viewer and writes `dangerouslySetInnerHTML={{__html: post.body_html}}` → stored XSS across every viewer, cross-tenant.
- **Fix:** decide before the compose editor ships — either (a) render posts **only** from `body_markdown` via the existing safe react-markdown path and drop `body_html`, or (b) sanitize on write with `nh3` **and** render through a sanitizing pipeline. Prefer (a) unless rich-HTML authoring is a hard requirement.

### F2 — external-href scheme classification  ·  severity: LOW
`lib/plugin-page/links.ts` `isExternalHref` treats **any** URL scheme — including `javascript:`, `data:`, `vbscript:` — as "external" and renders it as a real `<a href>`. React does not sanitize href. A markdown/plugin link `[x](javascript:…)` becomes a clickable script anchor (executes on click in many browsers).
- **Fix:** allowlist `http` / `https` / `mailto` for the external branch; render any other scheme inert (plain text or `#`).

### F3 — theme token injection  ·  severity: LOW
`lib/theme-injector.ts` writes arbitrary CSS custom properties from theme / Design-Agent input with no key/value validation. Not script-exec in modern browsers, but a CSS-injection / UI-redress / data-exfil vector **if themes ever become shareable across tenants**.
- **Fix:** constrain keys to `--[a-z0-9-]+`, values to a color/length allowlist.

### F4 — media URL / image src have no scheme or MIME allowlist  ·  severity: LOW
`MediaCreate.url` and the `image` block `src` carry length caps but no scheme/MIME validation. Low today (`<img src>` doesn't execute JS); validate to http(s) + a MIME allowlist when media rendering/linking ships.

### Not applicable — phone
There is **no phone field anywhere** in sane-core (0 hits, both tiers). Nothing validates phones because nothing collects them. Forward guidance: when the first profile/contact form lands, add E.164 normalization + validation; there is no shared helper today.

---

## Tooling coverage — the important gap

| Class | Covered by | Status |
|---|---|---|
| Dependency CVEs | `pip-audit` + `pnpm audit` (CI + weekly, fail HIGH/CRIT) | ✅ |
| Secrets | streetcred-secrets | ✅ |
| Supply-chain / posture | streetcred-openssf / provenance / sbom | ✅ |
| Backend SAST (incl. SQLi) | ruff bandit `S` rules | ✅ |
| **Frontend XSS / DOM-sink taint** | — nothing — | ❌ |

The one real landmine (F1) is exactly the class **no current check would catch.** Close it with a deterministic lint gate — see roadmap items below.

---

## Roadmap intake (filed pending-vetting, SEC-gated)

1. **F1 — `body_html` sanitize-or-drop decision** (before compose editor ships).
2. **F2 — external-href scheme allowlist** (`links.ts`).
3. **XSS lint gate** — eslint `react/no-danger` + a streetcred/semgrep rule banning `dangerouslySetInnerHTML` and `rehype-raw`, plus a written contract that any `*_html` field must pass a server-side sanitizer. Deterministic; forecloses the whole class.

*(F3 / F4 tracked as lower-priority hardening under the same initiative.)*

---

## Files reviewed
`backend/sane_core/content/{schemas,service,router}.py` · `backend/sane_core/auth/{schemas,service}.py` · `frontend/components/plugin-page/SchemaRenderer.tsx` · `frontend/components/plugin-page/blocks/ProseBlock.tsx` · `frontend/lib/plugin-page/links.ts` · `frontend/lib/theme-injector.ts` · `frontend/app/login/page.tsx` · `docs/SECURITY.md`
