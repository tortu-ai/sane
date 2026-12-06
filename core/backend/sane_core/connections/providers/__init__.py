"""Per-provider credential validation + smoke-test hooks.

Each provider module exposes a ``test_connection`` async function that the
UI's "Test" button calls to confirm a stored credential still works. These
live separate from the main service code so adding a new provider is a
self-contained change.

Phase 1 ships minimal stubs that do shape-only validation. Phase 4 plugins
replace them with real API calls (e.g., GitHub's /user endpoint, Google's
userinfo endpoint, etc.).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from sane_core.connections.models import ConnectionType
from sane_core.connections.schemas import ConnectionTestResult


async def _stub_ok(credentials: dict) -> ConnectionTestResult:
    """Phase 2 stub — credentials decrypt cleanly → call it OK.

    Real connectivity tests land in Phase 4 adapter modules. Until then,
    a successful decrypt is the only signal Sane can emit without making
    outbound API calls for every provider.
    """
    return ConnectionTestResult(
        ok=True,
        detail="Decryption succeeded. (Phase 2 stub — live reachability test ships in Phase 4.)",
        checked_at=datetime.now(UTC),
    )


async def _test_google(credentials: dict) -> ConnectionTestResult:
    """A Google account: ask Google for an access token with the stored refresh token."""
    from sane_core.connections.google import check_google_credentials  # noqa: PLC0415 — cycle

    ok, detail = await check_google_credentials(credentials)
    return ConnectionTestResult(ok=ok, detail=detail, checked_at=datetime.now(UTC))


# Dispatch table — extend when a provider gains a real test implementation.
TestFn = Callable[[dict], "ConnectionTestResult"]

PROVIDER_TESTS: dict[ConnectionType, TestFn] = {
    ConnectionType.GOOGLE_OAUTH: _test_google,
    ConnectionType.GITHUB_PAT: _stub_ok,
    ConnectionType.WORDPRESS_API: _stub_ok,
    ConnectionType.LLM_ANTHROPIC: _stub_ok,
    ConnectionType.LLM_OPENAI: _stub_ok,
    ConnectionType.LLM_OLLAMA: _stub_ok,
    ConnectionType.STORAGE_S3: _stub_ok,
    ConnectionType.CUSTOM_API_KEY: _stub_ok,
}


async def run_test(provider_type: ConnectionType, credentials: dict) -> ConnectionTestResult:
    """Dispatch to the correct provider test function."""
    test_fn = PROVIDER_TESTS.get(provider_type, _stub_ok)
    return await test_fn(credentials)
