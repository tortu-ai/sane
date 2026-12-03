# ADR_S0017 — HTML Sanitizer: nh3 (ammonia bindings)

**Status:** Accepted (2026-07-18 — render gate approved by Fable-ORC; dependency add gated on this ADR per Constitution §V)
**Date:** 2026-07-18
**Author:** Opus-ORC (Phase 0 security-build lane) — reviewed + approved by Fable-ORC (program owner)
**Related:**
- `docs/proposals/2026-07-16_Security_Forms_Pass.md` — SEC forms pass, finding **F1** (`body_html` latent stored-XSS) and **F3** (theme token injection); tooling-gap note (no frontend XSS/DOM-sink coverage)
- `ADR_S0009_OAuth_Client_Authlib.md` (`sane-dev/adr/`) — precedent: a new sane-core runtime dependency landing via ADR under Constitution §V (this ADR follows its format + S-series numbering)
- `ADR_S0016_Frontend_Page_Delivery_Socket.md` — SchemaRenderer / fixed component vocabulary (§5) that keeps plugin data out of the DOM; the render gate is the backend complement
- `_research/Sane_Portfolio_Constitution_260612.md` — Principle V (stack discipline — new deps via ADR), Principle VIII (secrets, security, and privacy)
- Branch `feat/sane-core-render-gate` — the render gate implementation this dependency serves (`backend/sane_core/render/`)

> **Registry note.** The canonical S-series ADR registry lives in `sane-dev/adr/` (per `MIGRATION.md` Addendum 2026-06-09). This ADR is filed on the `feat/sane-core-render-gate` branch in `sane-core/docs/adr/` so it lands atomically with the code + lockfile it gates (one bless, one push). Mirror to `sane-dev/adr/ADR_S0017_*` at OPS discretion; number `0017` is the next free S-series slot after `S0016`.

---

## Context

The SEC forms pass (2026-07-16) rated sane-core's input-handling posture STRONG — XSS and SQLi are prevented *structurally*, not by scrubbing — but flagged one HIGH-severity latent landmine (**F1**): `content/schemas.py` accepts up to 400 KB of raw HTML in `body_html`, `service.py` stores it verbatim, and `PostPublic` returns it verbatim. It is inert only because no viewer renders it yet; it arms the instant anyone writes `dangerouslySetInnerHTML={{__html: post.body_html}}`, at which point it is stored XSS across every viewer, cross-tenant. The audit's fix directive: decide before the compose editor ships — either render posts **only** from `body_markdown` via the existing safe react-markdown path and drop `body_html`, **or** sanitize on write with a real sanitizer **and** render through a sanitizing pipeline.

The `feat/sane-core-render-gate` branch implements the second option as a structurally un-bypassable **render gate**: a `SafeHtml` type whose value cannot exist unless it has passed a sanitizer, wired as the type of every response field that carries authored HTML. That gate needs a sanitizer. Two hard constraints shape the choice:

1. **It must be a vetted allowlist sanitizer, not hand-rolled regex.** HTML sanitization is a notorious footgun — mutation-XSS, namespace confusion (SVG/MathML), attribute-splitting, malformed-tag recovery, and charset tricks defeat naive stripping. This is the same class of "catastrophic-and-subtle failure modes" that drove the Authlib decision (ADR_S0009): sanitization correctness is a continuous engineering cost we should not carry ourselves.
2. **The sanitizer must be safe *by construction* under an allowlist, and cheap enough to run at the render boundary** (potentially on every content read), so sanitize-at-render is not a performance regression.

Constitution §V requires new runtime dependencies to land via ADR. Adding a sanitizer is a new dependency for `sane-core/backend/`. This ADR records that decision.

---

## Decision

We will use **nh3** (`nh3>=0.2.18`, resolved to `0.3.6` in `uv.lock`) — the Python bindings to the Rust **ammonia** HTML sanitizer — as sane-core's HTML sanitizer, invoked exclusively from the render gate (`backend/sane_core/render/sanitizer.py`).

nh3 is called through a single wrapper, `sanitize_html(raw) -> str`, configured with an explicit **allowlist**:

- **Tags:** a fixed formatting/structure set (headings, lists, tables, `a`, `img`, inline emphasis, `code`/`pre`). No `<script>`, `<style>`, `<iframe>`, `<object>`, `<embed>`, or `<form>`.
- **Attributes:** per-tag allowlist (`a`: `href`/`title`; `img`: `src`/`alt`/`title`/`width`/`height`; table span/scope). Everything else — including every `on*` event handler and inline `style` — is dropped. (`rel` is managed by nh3's `link_rel`, not listed, per nh3's contract.)
- **URL schemes:** `http`, `https`, `mailto` only — neutralizing `javascript:`, `data:`, `vbscript:`, `file:` on `href`/`src`.
- **Comments stripped;** `rel="noopener noreferrer nofollow"` forced on surviving anchors.

The wrapper is idempotent (sanitizing sanitized HTML is a no-op) and is embedded in `SafeHtml.__new__` and in the `SafeHtml` Pydantic core schema, so the sanitizer runs on **every** validated construction — the dependency is load-bearing for the gate's structural guarantee, not an optional utility.

**Version pin:** `nh3>=0.2.18` in `backend/pyproject.toml`; `uv.lock` pins `0.3.6`. The `>=0.2.18` floor guarantees the modern `nh3.clean(..., url_schemes=..., link_rel=...)` keyword surface the gate relies on. A future nh3 major bump is a deliberate flag→verify→adopt event (per S0001 dependency discipline), not an automatic upgrade.

---

## Consequences

### Positive

- **F1 closed at the substrate source.** Authored HTML is sanitized before it can leave sane-core in any response (`PostPublic.body_html`) or off-box egress (the publisher's `PublishPayload`). Every downstream distribution and any future viewer inherits sanitized HTML — the fix protects consumers that do not yet exist.
- **Vetted, allowlist-based, memory-safe.** ammonia is the de-facto Rust HTML sanitizer (used widely across the Rust ecosystem), built on the `html5ever` spec-compliant parser — it recovers from malformed markup the way a browser does, which is exactly where hand-rolled sanitizers fail. nh3 is the maintained successor to Python's `bleach` (whose maintainers explicitly recommended nh3 when bleach was deprecated).
- **Fast enough for sanitize-at-render.** The Rust core is markedly faster than pure-Python sanitizers, so running it on the read path (not just on write) is affordable — which is what makes the gate's "intrinsic to render" property practical.
- **Zero Python dependency footprint.** nh3 is a compiled wheel with **no transitive Python runtime dependencies** — the `uv.lock` delta is a single package entry, minimizing supply-chain surface and audit load.
- **Prebuilt wheels** for macOS (universal2), Linux (manylinux + musllinux, incl. aarch64), and Windows, matching the dev + Docker + CI targets — no Rust toolchain required to install.

### Negative

- **A new runtime dependency in `sane-core/backend/`,** and specifically a **native (Rust-compiled) extension.** If a target platform ever lacks a prebuilt wheel, installation needs a Rust toolchain. Mitigated: the abi3 wheels cover all current targets; `pip-audit` (already required by Constitution §VIII.7) now also watches nh3.
- **Allowlist is our responsibility.** nh3 makes the mechanism safe; the *policy* (which tags/attrs/schemes are allowed) is ours to keep tight. The allowlist lives in one file (`render/sanitizer.py`) and is covered by tests asserting `<script>`/`onerror`/`javascript:` are neutralized.
- **Sanitize-at-render is lossy for authored intent.** Content outside the allowlist is silently dropped, not escaped. This is the intended security posture, but authors using disallowed markup will see it disappear; documented behavior, not a bug.

### Neutral

- **License:** nh3 is MIT; ammonia is MIT/Apache-2.0. Compatible with sane-core's Apache-2.0 licensing.
- **Relationship to markdown:** `body_markdown` continues to render through the existing safe react-markdown path (no `rehype-raw`). nh3 governs the `body_html` field specifically; it does not replace the markdown pipeline.
- **Frontend twin still owed.** nh3 hardens the backend egress; the audit's frontend items (F2 external-href allowlist, the `no-dangerouslySetInnerHTML` / `no rehype-raw` lint from roadmap item #3) remain separate work. The backend gate means the frontend receives already-sanitized HTML regardless.

---

## Alternatives Considered

### Alternative A — `bleach`

**What it is:** The long-standing Python HTML-sanitization library (Mozilla-originated), built on `html5lib`.

**Why rejected:** `bleach` is **deprecated** — its maintainers stopped active development and, in their own deprecation notice, pointed users toward `nh3` as the recommended replacement. Adopting a deprecated library for security-critical substrate would be a knowing regression. `bleach` is also pure-Python and materially slower, which undercuts running it on the render (read) path. nh3 offers the same allowlist model with active maintenance, a spec-compliant Rust parser, and better performance.

### Alternative B — Hand-rolled regex / string stripping

**What it is:** Strip or escape dangerous tags/attributes with our own regex or a small parser.

**Why rejected:** Explicitly ruled out by the render-gate objective ("do not hand-roll regex") and by hard experience across the industry. HTML is not a regular language; mutation-XSS, malformed-tag recovery, SVG/MathML foreign-content, and attribute-splitting routinely defeat regex sanitizers. This is the "catastrophic-and-subtle" class ADR_S0009 declined to own for OAuth, applied to sanitization.

### Alternative C — Drop `body_html` entirely; render only from `body_markdown` (the audit's option (a))

**What it is:** Remove the raw-HTML field and render posts exclusively through the existing safe react-markdown path.

**Why rejected (for now):** A legitimate and simpler option the audit preferred *unless rich-HTML authoring is a hard requirement*. It is not adopted here because `body_html` already exists in the schema, the model, the publisher payload, and the Sane App Contract content shape; removing it is a contract/MAJOR change with cross-repo blast radius, whereas the render gate neutralizes the risk without a breaking change and keeps rich-HTML authoring open. If a later decision drops `body_html`, nh3 simply stops being invoked — it adds no lock-in. Recorded as the fallback if rich-HTML authoring is abandoned.

### Alternative D — Frontend-only sanitization (e.g., DOMPurify at the React boundary)

**What it is:** Leave the backend as-is and sanitize in the browser with DOMPurify before `dangerouslySetInnerHTML`.

**Why rejected:** sane-core is a substrate consumed by multiple distributions and satellite apps; a browser-only guard protects only the one frontend that remembers to apply it and leaves the stored/served value dangerous for every other consumer (and the off-box publisher egress). Sanitizing at the substrate's response boundary is the structurally correct location. DOMPurify remains reasonable as defense-in-depth in the frontend, additive to — not a replacement for — the backend gate.

---

## References

- **Internal:**
  - `docs/proposals/2026-07-16_Security_Forms_Pass.md` — F1/F3 findings + tooling gap
  - `sane-core/backend/sane_core/render/` — render gate (`sanitizer.py` wraps nh3; `SafeHtml`, `SafeCssTokens`, `render_html`, `SecurityHeadersMiddleware`)
  - `sane-core/backend/tests/test_render_gate.py` — proves `<script>`/`onerror` neutralized through the render path
  - `ADR_S0009_OAuth_Client_Authlib.md` — dependency-via-ADR precedent + the "don't reinvent catastrophic-and-subtle security plumbing" principle
  - `_research/Sane_Portfolio_Constitution_260612.md` — Principle V, Principle VIII
- **External:**
  - [nh3 (PyPI / docs)](https://nh3.readthedocs.io/) — Python bindings to ammonia
  - [ammonia](https://github.com/rust-ammonia/ammonia) — Rust HTML sanitizer built on `html5ever`
  - [bleach deprecation notice](https://github.com/mozilla/bleach) — recommends nh3 as the successor
  - [OWASP XSS Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)
- **Downstream:**
  - `backend/pyproject.toml` (`nh3>=0.2.18`) + `backend/uv.lock` (`nh3==0.3.6`) — the dependency this ADR gates

---

*ADR_S0017 — Accepted 2026-07-18. Immutable once Accepted; revisions require a superseding ADR. S-prefix + number per `MIGRATION.md` Addendum 2026-06-09; filed in `sane-core/docs/adr/` to land atomically with the render-gate branch, mirror to `sane-dev/adr/` at OPS discretion.*
