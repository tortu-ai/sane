# Research: Frontend Page-Delivery Socket (`core/page-view`)

**Feature**: 006-page-view-socket | **Date**: 2026-07-10

Unlike spec 002 (R1–R10, ten open mechanism questions), this feature has exactly
one open question — ADR_S0016 already resolved the hard design fork (server-driven
schema vs. JS bundle vs. npm companion, the page-delivery ruling). This document closes the one
thing plan.md's Constitution Check flagged as pending: how `Prose` sanitization
(spec.md FR-004) is actually implemented, and whether it requires a new dependency.

## R1 — How does `Prose` sanitization actually work?

**Question**: FR-004 requires `Prose` Markdown to render with raw HTML/`<script>`
stripped. Does this need a new backend dependency (a Python HTML sanitizer,
breaking the stdlib-only discipline Constitution V defaults to), a new frontend
dependency, or neither?

**Finding**: Neither backend package search (`backend/pyproject.toml`) nor frontend
package search (`frontend/package.json`) turns up an existing Markdown or
sanitization library in the tree — this is a genuinely new capability, not a reuse
case.

**Decision: frontend-only, via `react-markdown` with raw HTML rendering left
disabled (its default).**

`react-markdown` parses Markdown to an AST (via `remark`) and renders it *directly
to React elements* — it never constructs an HTML string and never calls
`dangerouslySetInnerHTML`. Raw HTML embedded in the source Markdown is only
rendered if the consumer opts in with the `rehype-raw` plugin; **`<SchemaRenderer>`
must not add `rehype-raw`.** This means the injection vector FR-004 worries about
(a `<script>` or `onerror=` handler smuggled through `Prose.markdown`) doesn't need
to be stripped after the fact by a sanitizer — it's structurally impossible to
reach the DOM as raw markup in the first place, because there is no HTML-string
step in the pipeline to sanitize. This is a stronger guarantee than
"sanitize-then-inject" (a sanitizer bug is a bypass; no injection step has no bypass
to have).

**Why this over a sanitizer library** (e.g. `bleach` on the backend, `DOMPurify` on
the frontend): both are legitimate, well-known choices, but both presuppose an
HTML-string intermediate — construct HTML, then scrub it. `react-markdown`'s
AST→React path skips that intermediate entirely, which is a smaller trust surface
and, concretely, zero new *backend* dependency. It also composes naturally with the
rest of `<SchemaRenderer>`, which is already producing React elements for every
other block type (`Heading`, `Card`, etc.) — `Prose` becomes one more block that
renders to React elements, not a special HTML-handling case.

**Consequence for plan.md's Constitution Check**: the flagged "one new dependency,
narrow security-motivated exception" concern is **resolved smaller than expected** —
this is a frontend-only addition (`react-markdown` + its `remark`/`unified`
transitive deps, all widely-used, zero-config-needed for the safe default), and the
backend stays fully stdlib-only, exactly like spec 002. Constitution V's Post-design
re-check (plan.md) can flip to a clean ✅ PASS with this resolved.

**Residual work this still leaves for tasks.md**: a link-target guard in
`<SchemaRenderer>`'s `Prose` renderer (or a shared helper used by `Prose`, `Button`,
and `EmbedRoute` alike) that classifies a link/route as internal-substrate vs.
external and applies FR-005's "visibly external, never auto-followed" treatment —
`react-markdown` renders anchor tags from Markdown links, but does not itself know
which of your app's routes are "internal."

## R2 — Reserved substrate prefixes (input to `bind_routed`'s collision table)

**Question**: data-model.md's `RouteTableEntry` section names a pre-seeded list of
reserved substrate paths a `ROUTED` plugin may never claim. Where does that list
come from, concretely?

**Finding**: enumerated directly from `frontend/app/(app)/` during this planning
pass: `dashboard`, `workspace` (+ `workspace/analytics`), `content` (+
`content/compose`, `content/published`, `content/analytics`), `connections`,
`registry`, `quarry` (+ `quarry/library`, `quarry/sources`, `quarry/jobs`),
`design-agent`, `themes`, `ledger`, `settings`, `account`, plus `auth`/`login`
outside the `(app)` group. `register_reserved_prefixes` (contracts/page-view-protocol.md)
takes this as a literal, hand-maintained list at host startup — no attempt to
introspect the Next.js route tree from the Python backend (cross-language
reflection here would be more machinery than the problem deserves; the list is
short and changes rarely, alongside `(app)/` route additions, which are already a
reviewed, infrequent change).

**Decision**: a small constant tuple in `backend/app/plugins/sockets/host.py` (or a
sibling module), reviewed/updated whenever a new top-level `(app)/` route is added —
called out explicitly in tasks.md so it isn't a silent drift risk.

## Resolved — no further open questions

Both items above close plan.md's Constitution Check "pending" re-check.
Post-design: ✅ PASS — no storage/migration introduced (data-model.md), the wire
contract is additive (data-model.md "Compatibility & versioning summary"), and the
one dependency question resolves to a frontend-only, zero-backend-dependency
answer. `tasks.md` can proceed.
