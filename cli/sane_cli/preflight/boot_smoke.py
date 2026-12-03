"""Runtime boot-smoke for the legacy-parity pre-flight (Fable #5).

Static carry-over can pass green while the migrated app still 500s at runtime —
the classic case being the tenancy STATE CONTRACT break: after a middleware swap
a route reads ``request.state.tenant_id`` / ``persona_id`` that nothing populates
anymore, so every request through it raises. Static analysis can't see that. This
module mirrors ``sane init``'s "verify hello-world boots" discipline: it BUILDS
the migrated app's ASGI app and issues sample requests THROUGH the substrate's
tenancy mechanism, asserting the responses are not 5xx. A failure becomes a
runtime GAP that blocks greenlight.

``starlette``/``httpx`` (the ASGI TestClient) are imported LAZILY, so the static
sweep never needs them. The smoke runs in the migrated app's own pre-flight
environment, where the app's deps (sane-core, fastapi, …) are installed.

Fable's LOCKED design decisions (blessed at review):

Q1 — probe target: NOT a bare health route. We synthesize a tenancy context the
     SUBSTRATE way — injecting ``sane_core.tenancy``'s header-shim principal
     headers (``X-Tenant-Id`` / ``X-User-Id`` / ``X-User-Email``, the
     ``header_shim_principal_source`` defaults) plus the active-persona header
     (``X-Active-Persona``, ``DEFAULT_ACTIVE_PERSONA_HEADER``) — and probe the
     representative CARRIED app routes (each carried router's include prefix)
     plus the base routes. Every probe carries the synthesized context so the
     request drives the tenancy path that reads ``request.state.tenant_id`` /
     ``persona_id`` — which is the whole point.

     GENERIC-SYNTHESIS LIMITATION (flagged, not faked): the substrate populates
     ``request.state.tenant_id`` / ``user_id`` from the header-shim BEFORE persona
     resolution, but ``persona_id`` is only set after a DB-backed ``Persona``
     lookup + tenant-match. So a fully-valid persona-scoped *2xx* cannot be
     synthesized generically without app-specific seed data (a real Persona row /
     session). What this smoke reliably catches is the break itself: if the
     carried route reads an UNPOPULATED ``request.state`` key (broken middleware
     swap) it 500s → hard fail. A healthy gated route instead returns 401/403
     (the firewall enforcing) → recorded as a soft signal (Q2), not a failure.
     Apps that use the default cookie ``session_principal_source`` (not the header
     shim) will 4xx under these headers — also a soft signal.

Q2 — verdict: 5xx (or exception / failed construction / import error) = hard
     fail, always. 2xx/3xx = pass. 4xx = boot-PASS but RECORDED — a 401/403 on a
     route given synthesized auth is a soft signal of a possible tenancy-context
     miss; it is annotated in the surface note but does NOT fail the smoke in v1.

Q3 — ordering: the smoke runs AFTER the static sweep, ALWAYS (never short-circuited
     by the static result). Overall greenlight = static AND boot-smoke (the smoke
     is folded into the report as one ``boot-smoke`` surface, GAP on failure).
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Always-reachable base probes (exercised in addition to carried routes).
BASE_PROBES: tuple[str, ...] = ("/", "/api/v1/health", "/openapi.json")

# Synthesized tenancy context — the substrate ``sane_core.tenancy`` header-shim
# principal headers + the active-persona header, at their DEFAULT names. Sent on
# every probe so a scoped carried route drives the request.state tenancy path.
TENANCY_HEADERS: dict[str, str] = {
    "X-Tenant-Id": "boot-smoke-tenant",
    "X-User-Id": "boot-smoke-user",
    "X-User-Email": "boot-smoke@preflight.local",
    "X-Active-Persona": "boot-smoke-persona",
}


@dataclass
class ProbeResult:
    """One probe request outcome."""

    path: str
    status: int | None  # HTTP status, or None if the request raised
    error: str | None = None


@dataclass
class BootSmokeResult:
    """Outcome of a runtime boot-smoke — folded into the coverage report."""

    passed: bool
    evidence: str
    note: str
    probes: list[ProbeResult] = field(default_factory=list)


def default_probes(manifest: dict) -> list[str]:
    """Base probes + each carried router's include prefix (a representative
    carried route to drive under the synthesized tenancy context, Q1)."""
    probes = list(BASE_PROBES)
    for router in manifest.get("carried_routers", []) or []:
        prefix = router.get("prefix") if isinstance(router, dict) else None
        if prefix and prefix not in probes:
            probes.append(prefix)
    return probes


def run_boot_smoke(app, *, probes=None, tenancy_headers=None) -> BootSmokeResult:
    """Boot *app* (an ASGI/FastAPI app) via TestClient and probe it under a
    synthesized tenancy context.

    Q2 verdict: passes when construction succeeds and no probe returns 5xx or
    raises. 4xx responses are recorded as soft signals (annotated, not failing).
    ``raise_server_exceptions=False`` so a handler/middleware exception is
    observed as a 500 — exactly the state-contract break we exist to catch.
    """
    paths = list(probes) if probes is not None else list(BASE_PROBES)
    headers = dict(TENANCY_HEADERS if tenancy_headers is None else tenancy_headers)

    try:
        from starlette.testclient import TestClient
    except Exception as exc:  # pragma: no cover - env without starlette/httpx
        return BootSmokeResult(
            False,
            f"ASGI TestClient unavailable: {exc!r}",
            "Boot-smoke could not run — the pre-flight environment lacks starlette/httpx.",
            [],
        )

    try:
        client = TestClient(app, raise_server_exceptions=False)
    except Exception as exc:
        return BootSmokeResult(
            False,
            f"ASGI app construction failed: {exc!r}",
            "Boot-smoke could not build the app (import/construction error) — a hard runtime GAP.",
            [],
        )

    results: list[ProbeResult] = []
    hard: list[str] = []  # 5xx / exceptions — fail
    soft: list[str] = []  # 4xx under synthesized auth — recorded, not failing (Q2)
    for path in paths:
        try:
            status = client.get(path, headers=headers).status_code
        except Exception as exc:
            results.append(ProbeResult(path, None, repr(exc)))
            hard.append(f"{path}: raised {type(exc).__name__}")
            continue
        results.append(ProbeResult(path, status))
        if status >= 500:
            hard.append(f"{path}: {status}")
        elif status >= 400:
            soft.append(f"{path}: {status}")

    passed = not hard
    summary = ", ".join(f"{r.path}->{r.status if r.status is not None else 'ERR'}" for r in results)
    if passed:
        note = "App boots; no probe returned 5xx (Q2: 2xx/3xx pass, 4xx recorded as soft signal)."
        if soft:
            note += (
                " 4xx under synthesized auth (possible tenancy-context miss / gate enforcing — "
                f"soft signal, not a v1 failure): {'; '.join(soft)}."
            )
        evidence = f"probed {len(results)} route(s) with synthesized tenancy context: {summary}"
    else:
        note = (
            "Runtime boot-smoke FAILED (5xx / exception) — likely a state-contract "
            "break (unpopulated request.state after a middleware swap). Confirm before waiving."
        )
        evidence = f"probed {len(results)} route(s): {summary}; FAIL: {'; '.join(hard)}"
        if soft:
            evidence += f"; soft-4xx: {'; '.join(soft)}"
    return BootSmokeResult(passed, evidence, note, results)


def smoke_import(import_spec: str, *, probes=None) -> BootSmokeResult:
    """Import ``"module:attr"`` and boot-smoke it; import errors → a failed result."""
    module_name, _, attr = import_spec.partition(":")
    attr = attr or "app"
    try:
        import importlib

        module = importlib.import_module(module_name)
        app = getattr(module, attr)
    except Exception as exc:
        return BootSmokeResult(
            False,
            f"import '{import_spec}' failed: {exc!r}",
            "Boot-smoke could not import the app entry point — a hard runtime GAP.",
            [],
        )
    return run_boot_smoke(app, probes=probes)
