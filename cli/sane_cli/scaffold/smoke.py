"""Hello-world smoke check: transient backend + frontend boots (FR-013).

Boots the scaffolded backend on an ephemeral port and polls its health
endpoint for HTTP 200; boots the frontend dev server and polls ``/`` for a
200 containing the app-prefix marker. Bounded timeouts; processes are torn
down (process-group kill) in all outcomes.

The process factory and HTTP getter are injectable for unit tests; the
integration tier runs the real thing.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from sane_cli.errors import ScaffoldError

PopenFactory = Callable[..., "subprocess.Popen"]
HttpGet = Callable[[str], "tuple[int, str]"]

BACKEND_TIMEOUT = 60.0
FRONTEND_TIMEOUT = 120.0
POLL_INTERVAL = 0.5


def ephemeral_port() -> int:
    """Ask the OS for a free port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def default_popen(
    args, *, cwd: Path, env: dict[str, str] | None = None
) -> subprocess.Popen:  # pragma: no cover - integration tier
    return subprocess.Popen(
        args,
        cwd=str(cwd),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,  # own process group for teardown
        env={**os.environ, **env} if env else None,
    )


def default_get(url: str) -> tuple[int, str]:  # pragma: no cover - integration tier
    response = httpx.get(url, timeout=2.0)
    return response.status_code, response.text


def _terminate(process: subprocess.Popen) -> None:
    """Process-group kill; falls back to plain kill."""
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            process.kill()
        except Exception:
            pass
    try:
        process.wait(timeout=10)
    except Exception:
        pass


def _poll(
    url: str,
    *,
    timeout: float,
    get: HttpGet,
    expect_text: str | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    deadline = clock() + timeout
    while clock() < deadline:
        try:
            status, body = get(url)
        except Exception:
            status, body = 0, ""
        if status == 200 and (expect_text is None or expect_text in body):
            return True
        sleep(POLL_INTERVAL)
    return False


def run_smoke(
    target: Path,
    prefix: str,
    *,
    popen: PopenFactory = default_popen,
    get: HttpGet = default_get,
    backend_timeout: float = BACKEND_TIMEOUT,
    frontend_timeout: float = FRONTEND_TIMEOUT,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    backend_env: dict[str, str] | None = None,
) -> None:
    """Prove hello-world: backend health 200, frontend landing page with prefix marker.

    *backend_env* carries the secrets the backend needs at import time
    (sane-core validates ``SECRET_KEY`` when ``app.main`` loads). The smoke runs
    before ``.env`` exists, so ``sane init`` passes the keys it generated here.
    """
    backend_port = ephemeral_port()
    frontend_port = ephemeral_port()
    backend = popen(
        ["uv", "run", "uvicorn", "app.main:app", "--port", str(backend_port)],
        cwd=target / "backend",
        env=dict(backend_env) if backend_env else None,
    )
    frontend = None
    try:
        health_url = f"http://127.0.0.1:{backend_port}/api/v1/health"
        if not _poll(health_url, timeout=backend_timeout, get=get, clock=clock, sleep=sleep):
            raise ScaffoldError(
                "hello-world",
                f"Backend health endpoint did not answer 200 at {health_url} within "
                f"{backend_timeout:.0f}s.",
                remedy="Re-run 'sane init'; check 'uv run uvicorn app.main:app' manually.",
            )
        # Force NODE_ENV=development: operator shells that export
        # NODE_ENV=production break `next dev` (PostCSS/Tailwind is not
        # applied and every request 500s) — the smoke must be env-proof.
        frontend = popen(
            ["pnpm", "dev", "--port", str(frontend_port)],
            cwd=target / "frontend",
            env={"NODE_ENV": "development"},
        )
        landing_url = f"http://127.0.0.1:{frontend_port}/"
        if not _poll(
            landing_url,
            timeout=frontend_timeout,
            get=get,
            expect_text=f'data-sane-prefix="{prefix}"',
            clock=clock,
            sleep=sleep,
        ):
            raise ScaffoldError(
                "hello-world",
                f"Frontend landing page did not answer 200 with the '{prefix}' marker at "
                f"{landing_url} within {frontend_timeout:.0f}s.",
                remedy="Re-run 'sane init'; check 'pnpm dev' in frontend/ manually.",
            )
    finally:
        if frontend is not None:
            _terminate(frontend)
        _terminate(backend)
