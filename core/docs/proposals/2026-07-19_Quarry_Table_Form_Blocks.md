---
status: >
  DRAFT — HITL-gated public-API change, per docket sane-plugins/3
  (socket_module_path=yes, table_form_blocks=propose_now)
---

# Contract Proposal: `Table` and `Form` blocks for `core/page-view` (socket MINOR, v1.1)

**Target socket**: `core/page-view` (`ROUTED` cardinality; unchanged)
**Version change**: `1.0.0` → `1.1.0` (MINOR — additive block vocabulary only; no existing block, field, or Protocol method changes)
**Source of truth for this draft**: `sane-plugin-quarry` — `_vendor/page_view_stubs.py` (working vendored `Block`/`PageSchema`/`PageViewSource` v1.0 shapes Quarry currently builds against), `specs/001-quarry-v0/spec.md` (User Story 4, FR-007) and `plan.md` (Assumptions: "`Table`/`Form` PageSchema blocks may not exist yet; stock UI ships on the v1 block vocabulary (List/Card/Grid) and upgrades when the socket MINOR lands").
**Reviewer**: Doug (HITL gate).

This PR proposes exactly two new `Block.kind` values — `"table"` and `"form"` — recognized by `core/page-view` fulfillers/renderers. It changes nothing about `PageSchema`, `PageViewSource`, or existing block kinds. A renderer that has not yet adopted v1.1 degrades per the existing S0016 contract (§4) rather than erroring — that degrade guarantee is what makes this a MINOR, not a MAJOR.

---

## 1. `Table` block

**Purpose**: render tabular data with named columns, optionally clickable rows, in place of forcing tabular data through repeated `"card"` or `"list"` blocks (see §5 for why that substitution is lossy for Quarry's screens).

**`kind`**: `"table"`

**`props` shape**:

```python
{
    "columns": [
        {
            "key": str,            # required — matches a key in each row's cell-value map
            "label": str,          # required — column header text
            "align": str | None,   # optional — one of "left" | "center" | "right"; default "left"
            "width": str | None,   # optional — CSS-length hint (e.g. "8rem", "20%"); renderer may ignore
        },
        ...
    ],
    "rows": [
        {
            # one entry per column.key present in `columns`; value is a
            # renderer-primitive (str | int | float | bool | None) — never a
            # nested Block. A cell that needs rich content (e.g. a status
            # pill) uses a plain string value and the *existing* rung/status
            # vocabulary already rendered elsewhere on the page, not inline
            # markup — Table stays a data grid, not a layout container.
            "<column.key>": <cell-value>,
            ...
            "_row_link": str | None,  # optional, see below
        },
        ...
    ],
    "empty_state": str,        # required — text shown when rows == []
    "max_rows": int | None,    # optional — truncation cap; None = unbounded
    "truncated": bool,         # required if max_rows is set and rows were cut;
                               # renderer shows a truncation indicator ("showing
                               # first N of M — refine filters") using this flag
                               # plus a total-count hint the fulfiller supplies
                               # via PageSchema.meta (e.g. meta["table_total_<id>"])
}
```

Field-by-field:

- `columns[].key` / `label`: required. `key` is the join key into each row's cell map; `label` is display text. Kept separate (not `{"name": ...}` doing double duty) because sortable/filterable future work needs a stable machine key independent of a human-editable label — this PR does not add sorting, but the split avoids a MAJOR later to retrofit it.
- `columns[].align` / `width`: both optional, both layout hints a renderer MAY ignore entirely (e.g. a plain-text/degraded renderer). Never load-bearing for correctness — a renderer that drops them still shows correct data, just less prettily.
- `rows`: cell-values keyed by column `key`. Deliberately *not* a positional array (`["val1", "val2"]`) — keying by `column.key` means a row dict is self-describing and safe to build independent of column ordering, which matters once Quarry's Library table gains user-configurable column order (not in this PR, but the shape shouldn't block it).
- `rows[]._row_link`: **optional**, and constrained to **internal routes only** — a path understood by the *same app's* `core/page-view` routing (e.g. `/quarry/library/item/{id}`), never an external URL and never a cross-plugin route the current plugin doesn't own. This mirrors the existing closed-vocabulary/internal-only posture of the v1.0 block set (§4) and is why `_row_link` is a route string, not an `href` — the naming signals "this is page-view routing, not a browser navigation primitive."
- `empty_state`: required (not optional) — every Table must specify its own empty-state copy because "no rows" is a normal, expected state for a Sources/Jobs/Library-style screen (a fresh install has zero Jobs) and a generic fallback ("No data") is exactly the kind of ux-copy smell S0016's screens are meant to avoid. (Quarry's own `ui/pages/*.py` supplies copy like "No sources connected yet — add one from Sources.")
- `max_rows` / `truncated`: pagination is explicitly **not** in this PR's scope (that's a larger `core/page-view` capability, likely its own future MINOR/MAJOR). `max_rows` + `truncated` is the minimal truncation-indicator contract so a fulfiller that caps a table at, say, 200 rows for render-cost reasons can say so honestly instead of silently hiding rows. A renderer MUST show a truncation indicator whenever `truncated` is `true`; a fulfiller MUST set `truncated=true` whenever it caps rows below the true count.

## 2. `Form` block

**Purpose**: render a data-entry form (e.g. Quarry's "connect a Source" / "add a manual Item" flows) that posts back to the fulfilling plugin's own API, in place of forcing every input flow to be modeled as external app chrome outside PageSchema.

**`kind`**: `"form"`

**`props` shape**:

```python
{
    "fields": [
        {
            "name": str,                     # required — form-field key, becomes the POST body key
            "label": str,                     # required — display label
            "kind": str,                       # required — one of: "text" | "textarea" | "select" | "checkbox" | "hidden"
            "options": list[dict] | None,      # required iff kind == "select"; each {"value": str, "label": str}
            "required": bool,                  # optional, default False
            "placeholder": str | None,         # optional, "text"/"textarea" only
            "default": Any | None,             # optional initial value
        },
        ...
    ],
    "submit_action": {
        "method": "POST",                     # fixed; no other method is in v1.1 scope
        "path": str,                          # required — see constraint below
    },
    "validation_errors": dict[str, str] | None,  # see redisplay contract below
}
```

Field-by-field:

- `fields[].kind` is a **closed vocabulary**: `"text" | "textarea" | "select" | "checkbox" | "hidden"`. No `"file"` and no rich/WYSIWYG kinds in this PR — Quarry's manual-upload flow (spec.md User Story 3) needs file upload, but that is deliberately deferred to a follow-on proposal once a substrate-side upload-storage contract exists; shipping a `"file"` kind now would imply a multipart-encoding and storage contract this PR doesn't define. Quarry's stock UI keeps file upload as a plain (non-PageSchema) route until that lands.
- `fields[].options`: required when `kind == "select"`, each option is `{"value", "label"}` — same key-vs-label split rationale as Table columns.
- `fields[].required` / `placeholder` / `default`: standard HTML-form-equivalent semantics; a renderer maps these to native form-control attributes.
- **`submit_action.path` constraint (hard requirement, not a convention)**: the path MUST resolve to the **submitting plugin's own** `/api/v1/plugins/{id}` router path — e.g. Quarry's "connect Signal source" form posts only to something under `/api/v1/plugins/quarry/...`. A Form block's `submit_action.path` MUST NOT target another plugin's API namespace, and MUST NOT be an absolute external URL. This is the single most important security property of this block (§3) — it is what keeps a page-view fulfiller from being able to author a form that, once rendered by the substrate, submits credentials or data into a *different* plugin's or the *core* app's endpoints. The renderer (substrate-side) is expected to validate this constraint at render time and refuse (degrade, §4) any Form whose `submit_action.path` fails the same-plugin-prefix check — a misbehaving or compromised fulfiller cannot rely on the renderer trusting its own claimed path.
- **CSRF**: Form-block submissions are same-origin POSTs from substrate-rendered HTML (never plugin-authored JS — see §3), so the substrate applies its existing CSRF-token mechanism (session-scoped double-submit or synchronizer token, whichever sane-core's app-level POST handling already uses for other substrate-rendered forms) transparently; this PR does not introduce a new CSRF mechanism, it only asserts that Form-block submissions go through the same one every other substrate POST does. A fulfiller never sees or handles the CSRF token — that is entirely a substrate/renderer concern, by design (a fulfiller that had to manage its own CSRF token would be one plugin bug away from a cross-site vulnerability in every plugin that used Form).
- **Validation-error redisplay contract**: on submit, if the plugin's own POST handler rejects the input, the plugin's `render()` (the `PageViewSource.render(route, params)` call — same Protocol method, no signature change) is invoked again for the same route, and the fulfiller returns a `PageSchema` whose `Form` block sets `validation_errors` to a `{field_name: message}` map and sets each affected field's `default` to the value the user submitted (echoing input back, never silently clearing the form). The renderer displays each message adjacent to its field. This is a *contract*, not a new mechanism — it reuses the existing render-on-GET path with the addition of one optional prop; no new socket method, no new HTTP verb, no session-side form-state storage is introduced.

## 3. Security analysis (mirrors the existing closed-vocabulary posture)

`core/page-view`'s v1.0 posture (visible in `_vendor/page_view_stubs.py`) is: blocks are a **closed, substrate-interpreted vocabulary** (`"list"`, `"card"`, `"grid"`, `"status_badge"`, `"text"`, `"link"`); a fulfiller never ships its own JavaScript or arbitrary HTML — it ships data (`props`/`children`), and the substrate's renderer is the only thing that turns that data into DOM/markup. This is what makes PageSchema "data, never a side channel" (plan.md: "stock UI is PageSchema data"). `Table` and `Form` extend the vocabulary; they do **not** relax this posture:

1. **No plugin JS.** Table and Form add no scripting hook of any kind — no `onSubmit` handler, no client-side validation callback, no custom cell renderer. All interactivity (form submission, row-link navigation) is expressed as *data* (`submit_action`, `_row_link`) that the substrate's own fixed renderer interprets, exactly like `"link"` blocks already do in v1.0.
2. **Substrate renders.** The mapping from `Table`/`Form` props to actual `<table>`/`<form>` markup is owned entirely by the substrate's renderer implementation, not by the fulfiller. A fulfiller cannot inject markup through any field — every field in both blocks' `props` is a plain scalar, string, or a list of plain scalar dicts; there is no field anywhere in either shape that accepts HTML or a template string.
3. **Internal-route-only targets.** Both of the new interactive surfaces are constrained to internal routing:
   - `Table._row_link` must be a page-view route (not an external URL, not a raw API endpoint).
   - `Form.submit_action.path` must be under the *submitting plugin's own* `/api/v1/plugins/{id}` prefix (not another plugin's, not core's, not external).
   This closes off the two obvious escalation paths a naive Table/Form design would open: exfiltrating data by linking out, or submitting into another plugin's write surface by spoofing its API path. Both constraints are renderer-enforced (the renderer validates the prefix/route class before rendering the interactive element), not merely a documented convention fulfillers are trusted to follow — consistent with v1.0's treatment of `"link"` blocks, which are already understood to be internal-route-scoped in the existing stock UI.
4. **No new data channel.** `validation_errors` and field `default` echo only round-trips data the user themselves just submitted to the plugin's own endpoint — it is not a channel for the fulfiller to surface anything it didn't just receive from that same user in that same request.

Net: `Table`/`Form` are strictly more capable than `List`/`Card`/`Grid` in expressive power (tabular alignment, form input collection) but introduce **zero** new categories of trust the substrate has to extend to a fulfiller. The trust boundary (fulfiller supplies data; substrate supplies rendering and all navigation/submission mechanics) is unchanged.

## 4. Degrade behavior on older substrates (S0016)

Per the existing S0016 contract already implemented in v1.0 (`_vendor/page_view_stubs.py`'s `Block` docstring: "Renderers that don't recognize a kind should degrade to a text summary, not error"), an older substrate that has not adopted 1.1 and receives a `PageSchema` containing a `"table"` or `"form"` block:

- MUST NOT error, crash, or drop the block silently.
- MUST render a **visible placeholder** in that block's position — a text summary sufficient to tell the operator something is there and unrendered (e.g. "This section requires a newer version of the app to display [Table: N rows]" / "[Form: <n> fields — update required to submit]"), not a blank gap.
- The rest of the page (all recognized blocks) renders normally around the placeholder — one unrecognized block does not fail the whole `PageSchema`.

This is why the version bump is MINOR and not MAJOR: an old renderer talking to a new-block-emitting fulfiller degrades gracefully (visible, non-erroring placeholder) rather than breaking, and a new renderer talking to an old fulfiller sees nothing different at all (no old fulfiller emits `"table"`/`"form"` kinds, so there's nothing to degrade). Both directions of the compatibility matrix hold without any coordinated upgrade — the textbook MINOR case.

Quarry's own stock UI (per `plan.md`'s Assumptions) ships v0 on the pure v1.0 vocabulary (List/Card/Grid) specifically *because* Table/Form cannot be assumed to exist yet at build time; Quarry upgrades its Sources/Jobs/Library pages to consume Table/Form only after this socket MINOR merges, and until then a Quarry install running against a pre-1.1 sane-core continues to render correctly on List/Card.

## 5. Why List/Card is insufficient for Quarry's Library / add-source screens

Concrete cases from `specs/001-quarry-v0/spec.md` User Story 4 and `plan.md`'s UI structure (`ui/pages/{sources,jobs,library,item_detail}.py`):

- **Library browse (a list of Items)**: each Item has ~6-8 comparable attributes an operator scans across rows to decide what to open — type, capture-rung, retrieved-at, hash (truncated), review flags, source. A `Card` per Item forces every attribute into a fixed vertical stack per card; scanning "which items are Rung 1 vs Rung 0" or "which items are still flagged `extraction_failed`" across dozens of Items means visually re-parsing N separate card layouts instead of scanning one column. A `List` block (v1.0) is worse for this — it's fundamentally single-column, so multi-attribute comparison across rows isn't representable at all without concatenating fields into one string per row, which is exactly the "positional string-mashing" a proper Table avoids. This is the literal SC-002 verification surface (100% of Items have complete attribution) — an operator eyeballing attribution completeness needs a column-aligned view to spot a gap at all.
- **Jobs screen (queued/running/done with rung + outcome)**: spec.md User Story 4 explicitly describes this as columnar ("Jobs: queued/running/done with rung + outcome"). Representing state+rung+outcome as three separate Card fields per Job, repeated across every Job, makes "which Jobs are stuck in `running`" a per-card reading task instead of a glanceable column scan — directly working against the "bone-stock UI is the proof of the API" discipline (ADR_S0018 §3) if the proof-surface itself is harder to read than the data it's proving.
- **Add-source / connect-Signal flow (User Story 1's "operator connects the Signal source")**: this is a data-entry flow (daemon socket path, group selection, sync schedule) — there is no `List`/`Card`/`Grid` equivalent at all; v1.0's block vocabulary has no input-collection primitive. Without `Form`, this flow cannot be expressed as PageSchema at all and would have to live outside the page-view socket entirely (defeating FR-007's requirement that the stock UI render *via* `core/page-view`), or be faked as a `"card"` containing static instructional text with no actual submission path — which fails User Story 1's acceptance scenario that approving a seed-list subset actually creates Jobs, since there'd be no in-schema way to submit the approval.
- **Seed-list approval (User Story 1 Acceptance Scenario 2)**: "operator approves a subset" of mined URLs is inherently a multi-row selection + submit action — a `Form` with checkbox fields per seed entry, submitting to Quarry's own `/api/v1/plugins/quarry/seeds/approve`. `List`/`Card` have no submit/selection concept at all; today, absent Form, this flow is necessarily implemented as a plain (non-PageSchema) route, which is precisely the gap this proposal exists to close and which `plan.md`'s Assumptions section flags as the reason v0 "upgrades when the socket MINOR lands."

In short: List/Card/Grid can *display* single-entity summaries reasonably; they cannot (a) present multi-attribute tabular comparison at a glance, or (b) collect structured operator input at all. Quarry's three highest-value stock screens (Library, Jobs, seed-approval/add-source) each need one or the other, which is why this MINOR is proposed alongside the v0 build rather than as a someday nice-to-have.
