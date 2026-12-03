---
status: >
  DRAFT — HITL-gated public-API change, per docket sane-plugins/3
  (socket_module_path=yes, table_form_blocks=propose_now)
---

# Contract Proposal: `core/acquire` socket module

**Target file (sane-core)**: `backend/app/plugins/sockets/acquire.py`
**Proposed version**: `1.0.0` (new socket — first landing)
**Cardinality**: `SINGLETON` (one fulfiller per app instance; S0004)
**Source of truth for this draft**: `sane-plugins/quarry` — `_vendor/acquire_socket.py` (working vendored stub, built and unit-tested against), `_vendor/sane_core_stubs.py` (`assert_fulfills`, `SocketSpec`, `Cardinality`), and `specs/001-quarry-v0/{spec.md,plan.md}` (FR-004, FR-009, SC-006).
**Reviewer**: Doug (HITL gate — public-API/socket-module addition, per Constitution Check in `plan.md`: "public-API additions (`core/acquire` socket module in sane-core, block MINORs) are HITL-gated substrate changes").

This is a draft PR spec, not a PR. It is written to be implementable verbatim: copy the module body below into `backend/app/plugins/sockets/acquire.py`, run sane-core's socket-conformance suite, done.

---

## 1. Why this lands now, and why Quarry is both fulfiller and consumer

S0003's consumer-first rule for new sockets: a socket module should not land in sane-core speculatively — it lands paired with the first real fulfiller, so the shape is proven against actual call sites rather than guessed. `core/acquire` has exactly one candidate fulfiller today (`sane-plugin-quarry`, `001-quarry-v0`) and exactly one candidate consumer of its handoff contract (Foundry, via a stub in v0 — see `specs/001-quarry-v0/spec.md` User Story 5, FR-009, SC-006). Both sides — the fulfiller (Quarry's engine) and the first live shape-check (Foundry's stub consumer, `assert_fulfills` in Quarry's own test suite) — land in the same feature branch. This satisfies the consumer-first gate cleanly: nothing in sane-core is added without a caller that immediately exercises every field.

Concretely: Quarry has been developed against a vendored copy of this exact module (`sane_plugin_quarry/_vendor/acquire_socket.py`) so implementation and tests are not blocked on this PR merging first. Once merged, Quarry's migration is a one-line import swap (§5).

## 2. Proposed module source

```python
# backend/app/plugins/sockets/acquire.py
"""core/acquire — SINGLETON socket for content-acquisition fulfillers.

One implementation per app instance accepts an AcquirePayload (a target to
acquire) and returns an AcquireResult (the frozen, versioned handoff envelope
consumers page through via cursor). See ADR_S0003 (socket-module pattern),
ADR_S0004 (SINGLETON cardinality rule), ADR_S0013 (Connections-only secrets),
ADR_S0016 (PageSchema — n/a to this socket, referenced for cross-socket
consistency of docstring conventions only).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from app.plugins.sockets._base import Cardinality, SocketSpec


@dataclass(frozen=True)
class AcquirePayload:
    """Request to acquire content for a target.

    Fields are a deliberate superset of what any single fulfiller needs today;
    a fulfiller reads what applies to its adapters and ignores the rest. This
    is the socket-module "superset-shape" discipline (S0003): the payload
    shape is owned by the socket, not by whichever plugin fulfills it first,
    so a second fulfiller (e.g. a future non-Quarry acquisition engine) is not
    forced into Quarry-specific assumptions.

    - `target`: URL, seed-entry id, or other adapter-specific locator. The
      only required field — every fulfiller must be able to resolve *something*
      from a bare locator string.
    - `context`: adapter-routing hints (e.g. which source/adapter to use, rung
      ceiling override, force-refetch flag). Free-form and fulfiller-defined;
      the socket does not constrain its keys because routing hints are
      inherently fulfiller-specific and would otherwise churn the socket
      version on every new adapter.
    """

    target: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AttributionEnvelope:
    """Attribution slice of an AcquireResult.

    Mirrors Quarry's FR-004 attribution record field-for-field, because FR-004
    was itself derived from this socket's design intent (attribution complete
    enough that a downstream citation can be generated from the envelope
    alone, per spec.md User Story 4 Acceptance Scenario 3). A fulfiller that
    cannot determine a given field MUST still populate it — with the literal
    string `"unknown"` for string fields — rather than omit it, so consumers
    never have to special-case a missing key.

    - `canonical_url`: normalized URL when the target is web content; `None`
      for non-URL targets (e.g. a manual file upload with no canonical
      location).
    - `source_ref`: `"{job_id}:{source_id}"` — always present, always
      resolvable back to the fulfiller's own Job/Source bookkeeping. This is
      the one field every conceivable fulfiller has by construction (nothing
      is acquired without *some* job/source pairing), so it is not optional.
    - `author` / `publisher`: best-effort; `"unknown"` when not detected.
      Kept as two fields (not one `"creator"` field) because the two are
      frequently both known and distinct for syndicated content (a wire-service
      publisher, a bylined author) — collapsing them would lose a citation
      component FR-004 explicitly asks for.
    - `retrieved_at`: UTC capture timestamp. Always known (it is "now" at
      capture time) — never `"unknown"`.
    - `license_observed`: e.g. `"unknown"`, `"cc-by-4.0"`, `"all-rights-reserved"`.
      Free-text rather than an enum: the license/terms space a general
      acquisition socket must describe is open-ended (per-site ToS variants),
      and an enum would force a socket MINOR every time a new fulfiller meets
      a new license string.
    - `posture`: the politeness/compliance posture in force at capture (e.g.
      `"allowed"`, `"blocked (robots)"`, `"manual"`). Free-text for the same
      reason as `license_observed`.
    - `capture_rung`: integer rung at which this capture was made (0 = manual/
      no-fetch, 1 = robots-aware fetch, 2+ reserved/guarded). Present on every
      envelope because "how was this obtained" is a acquisition-socket-wide
      question, not a Quarry-only one.
    - `content_hash`: `sha256:<hex>` (or bare hex — see §3 MAJOR note) of the
      raw captured bytes. Always computable at write time.
    - `guardrail_profile`: name of the guardrail/compliance profile applied
      (e.g. site-specific ToS handling); `"none"` is the v0 default and a
      legitimate value, not a placeholder for "not implemented yet".
    """

    canonical_url: str | None
    source_ref: str
    author: str
    publisher: str
    retrieved_at: datetime
    license_observed: str
    posture: str
    capture_rung: int
    content_hash: str
    guardrail_profile: str


@dataclass(frozen=True)
class AcquireResult:
    """The frozen, versioned handoff envelope.

    Consumers (Foundry and future consumers) page through these via
    `core/acquire`'s cursor-paged handoff endpoint. Nothing in an already-
    issued envelope is ever mutated — read-with-cursor, idempotent (Quarry
    spec FR-009: "a stub consumer pages through the handoff endpoint twice
    with the same cursor and gets identical results").

    - `item_id`: fulfiller-scoped stable id for the captured item.
    - `item_type`: MIME-derived or fulfiller-defined type string (e.g.
      `"text/html"`, `"application/pdf"`). Free-text, not an enum, for the
      same open-vocabulary reason as `license_observed` above.
    - `extracted_text`: plain-text extraction when available; `None` when
      extraction was not attempted or failed. A `None` here is distinct from
      an empty string — callers must not conflate "no extraction" with
      "extraction ran and found nothing" (Quarry spec's `extraction_failed`
      edge case is carried as fulfiller-side metadata, not in this envelope,
      to keep the socket shape stable across fulfillers with different
      failure-flagging conventions).
    - `raw_ref`: content-addressed reference to the raw captured bytes, e.g.
      `"sha256:<hex>"`. A ref, never the bytes themselves — the envelope is
      metadata-sized regardless of item size, so cursor pages stay cheap.
    - `attribution`: the `AttributionEnvelope` for this specific capture. Note
      one Item may be deduplicated across multiple captures (Quarry's
      exact-duplicate-by-hash rule); this field is the attribution for *this*
      capture event, and a consumer that sees the same `item_id` twice with
      different `attribution.source_ref` values is seeing two provenance
      records for one deduplicated Item, both retained (per spec.md Edge
      Cases).
    - `cursor`: opaque paging position for this item. Fulfiller-defined
      encoding; consumers must treat it as an opaque token, never parse it.
    """

    item_id: str
    item_type: str
    extracted_text: str | None
    raw_ref: str
    attribution: AttributionEnvelope
    cursor: str


@runtime_checkable
class AcquireSource(Protocol):
    """Structural contract every core/acquire fulfiller must satisfy."""

    async def acquire(self, payload: AcquirePayload) -> AcquireResult:
        ...


ACQUIRE = SocketSpec(
    name="core/acquire",
    version="1.0.0",
    cardinality=Cardinality.SINGLETON,
    protocol=AcquireSource,
)
```

Notes on adapting from the vendored copy:

- Import of `Cardinality`/`SocketSpec` changes from `sane_plugin_quarry._vendor.sane_core_stubs` to sane-core's real base module (path assumed `app.plugins.sockets._base`; adjust to match sane-core's actual internal layout — the vendored stub's own docstring flags this path is "not authoritative").
- No behavioral change from the vendored version; this PR is a straight lift plus the docstring expansion in §0 justifying each field (requested so a maintainer unfamiliar with Quarry can review the shape without reading `spec.md`).

## 3. SemVer notes

`core/acquire` is a new socket, so this PR itself carries no compatibility obligation — it establishes `1.0.0`. These notes are for the *next* change to this module, so future PRs against it are scoped correctly without re-litigating the question:

**Would be MINOR (`1.x.0`)** — additive, non-breaking for existing fulfillers/consumers:
- Adding a new optional field to `AcquirePayload.context` conventions (context is already a free-form dict; no schema change needed, so this is usually not even a version bump).
- Adding a new field to `AttributionEnvelope` or `AcquireResult` **with a default value**, so existing fulfillers that construct these dataclasses positionally... — note: because these are frozen dataclasses with no defaults on most fields, adding *any* new required field is actually a **breaking change for fulfillers** even if additive for consumers (existing fulfiller code fails to construct the dataclass). Any new field added under MINOR must therefore carry a default.
- Adding a new method to `AcquireSource` is **not** MINOR-safe by structural-Protocol rules — see MAJOR below.
- Widening `capture_rung`'s accepted range (it's already a bare `int`, so this is a no-op) or adding new recognized (but not required) `posture`/`license_observed` string values (both are free-text already).

**Would be MAJOR (`2.0.0`)** — breaking:
- Adding a new field to `AttributionEnvelope`/`AcquireResult`/`AcquirePayload` **without** a default (forces every existing fulfiller to update its construction call sites).
- Removing or renaming any field.
- Changing `content_hash`'s format convention (e.g. dropping the `sha256:` prefix or switching hash algorithms) — this is a silent semantic break even though the field's Python type (`str`) doesn't change, so it must be treated as MAJOR despite type-checking clean.
- Adding a new required method to `AcquireSource` (every existing fulfiller stops structurally satisfying the Protocol, and — per §4 — stops passing `assert_fulfills`'s arity/async checks even where `isinstance` might have let a coincidental match through).
- Changing `acquire`'s signature (parameter count, parameter types, or async-ness) — caught explicitly by the improved `assert_fulfills` (§4), which is the point of that helper.
- Changing `Cardinality` from `SINGLETON` to `FANOUT`/`ROUTED` (changes how sane-core resolves which fulfiller's `acquire` is called for a given app).

## 4. `assert_fulfills` signature-checking improvement

The vendored stub (`_vendor/sane_core_stubs.py`) includes a hardened `assert_fulfills` that this PR proposes carrying into sane-core's real test-helper module (not the socket module itself — `assert_fulfills` lives in sane-core's plugin-testing utilities, referenced here because Quarry's contract tests depend on its behavior matching what's proposed).

**Problem it fixes**: `isinstance(binding.impl, socket.protocol)` against a `@runtime_checkable` Protocol only checks *attribute presence* — same-named, callable. It does not check:
1. That a method declared `async def` in the Protocol is actually a coroutine function on the implementation. A plain `def acquire(self, payload): return AcquireResult(...)` satisfies `isinstance` today, and then breaks every caller that does `await plugin.acquire(...)` at runtime — a failure mode that only surfaces when a consumer actually calls it, not at bind time.
2. That parameter arity matches. A fulfiller with `async def acquire(self, payload, *, force=False)` still satisfies `isinstance`, which is fine (extra defaulted kwargs are compatible), but an `acquire(self)` with the wrong arity entirely also satisfies naive `isinstance` and only fails at the first real call.

**Fix**: `assert_fulfills` walks every public method the protocol declares (`_protocol_method_names`, using `vars(protocol)` to enumerate non-dunder callables declared directly in the Protocol body) and, for each, on the bound impl:
- asserts present + callable,
- asserts `inspect.iscoroutinefunction(impl_method) == inspect.iscoroutinefunction(proto_method)`,
- asserts `len(impl_params) == len(proto_params)` (protocol params with `self` dropped, impl params taken as already bound).

This turns a class of "passed `assert_fulfills`, breaks in production the first time a consumer awaits it" bugs into a bind-time test failure. For `core/acquire` specifically, this matters because `AcquireSource.acquire` is the *only* method on the Protocol and it is always awaited by consumers (Foundry's handoff paging) — a sync-instead-of-async mistake here would previously pass conformance checks silently.

Proposed home: sane-core's plugin-conformance test module (wherever `assert_fulfills` is currently defined for other sockets); this PR's diff should replace the existing `isinstance`-only version with the vendored one verbatim, since it is a strict superset of the current guarantees (nothing that passed before regresses; some things that wrongly passed before now correctly fail).

## 5. Migration note for Quarry

Once this module merges into sane-core and Quarry pins the sane-core version that includes it:

1. Delete `src/sane_plugin_quarry/_vendor/acquire_socket.py`.
2. Repoint every `from sane_plugin_quarry._vendor.acquire_socket import ...` to `from app.plugins.sockets.acquire import ...` (exact import path per §2, to be confirmed against sane-core's actual module layout at merge time).
3. `_vendor/sane_core_stubs.py` is shared by both this socket and the `core/page-view` vendored stub (see `ui-extension.md`); it is only fully removable once **both** dockets land. Until then, remove only the `acquire`-specific re-exports if `sane_core_stubs.py` is split, or leave the file in place with a narrowed comment if not.
4. No code changes needed beyond the import swap — Quarry's `QuarryPlugin.acquire()` implementation was written against this exact shape and is not expected to need edits (confirmed by the fact that Quarry's own `assert_fulfills(QuarryPlugin, ACQUIRE)` contract test already passes against the vendored copy).
5. Delete the "VENDORED STUB" header comment block from any file that stops being a stub as a result of this migration.
