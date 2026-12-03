"""Unit tests for installer preflight/subprocess phases, devserver, smoke (T017/T018)."""

from __future__ import annotations

import pytest

from sane_cli.errors import PreflightError, ScaffoldError
from sane_cli.scaffold import devserver, installer, smoke

CTX = {
    "app_name": "demoapp",
    "sane_core_version": "0.1.0",
    "sane_cli_version": "0.1.0",
}


# --- preflight -----------------------------------------------------------------


def test_preflight_all_present_reports_optional_tools():
    result = installer.preflight(which=lambda name: f"/usr/bin/{name}")
    assert result == {"mkcert": True}


def test_preflight_missing_tool_named_with_hint():
    def which(name):
        return None if name == "pnpm" else f"/usr/bin/{name}"

    with pytest.raises(PreflightError) as excinfo:
        installer.preflight(which=which)
    assert "pnpm" in excinfo.value.message
    assert "pnpm.io" in excinfo.value.message


def test_preflight_mkcert_absence_is_not_a_failure():
    def which(name):
        return None if name == "mkcert" else f"/usr/bin/{name}"

    assert installer.preflight(which=which) == {"mkcert": False}


# --- git init -------------------------------------------------------------------


def test_git_init_happy_path(fake_runner, tmp_path):
    installer.git_init(tmp_path, CTX, runner=fake_runner)
    joined = [" ".join(call[:2]) for call in fake_runner.calls]
    assert joined == ["git init", "git add", "git commit"]
    assert "sane init demoapp" in fake_runner.calls[-1][-1]


def test_git_init_commit_retries_with_identity(fake_runner, tmp_path):
    fake_runner.queue("git commit", returncode=1, stderr="who are you?")
    installer.git_init(tmp_path, CTX, runner=fake_runner)
    last = fake_runner.calls[-1]
    assert "user.name=sane-cli" in last
    assert last[0] == "git"


def test_git_init_failure_raises_scaffold_error(fake_runner, tmp_path):
    fake_runner.queue("git init", returncode=128, stderr="fatal: nope")
    with pytest.raises(ScaffoldError) as excinfo:
        installer.git_init(tmp_path, CTX, runner=fake_runner)
    assert excinfo.value.phase == "git-init"
    assert "fatal: nope" in excinfo.value.message


def test_uv_sync_failure_surfaces_output(fake_runner, tmp_path):
    fake_runner.queue("uv sync", returncode=1, stderr="No solution found")
    with pytest.raises(ScaffoldError) as excinfo:
        installer.uv_sync(tmp_path, runner=fake_runner)
    assert excinfo.value.phase == "install-backend"
    assert "No solution found" in excinfo.value.message


def test_pnpm_install_failure(fake_runner, tmp_path):
    fake_runner.queue("pnpm install", returncode=1, stdout="ERR_PNPM")
    with pytest.raises(ScaffoldError) as excinfo:
        installer.pnpm_install(tmp_path, runner=fake_runner)
    assert excinfo.value.phase == "install-frontend"


def test_installs_run_in_the_right_directories(fake_runner, tmp_path):
    installer.uv_sync(tmp_path, runner=fake_runner)
    installer.pnpm_install(tmp_path, runner=fake_runner)
    assert fake_runner.calls == [["uv", "sync"], ["pnpm", "install"]]


# --- devserver --------------------------------------------------------------------


def test_devserver_no_mkcert_http_fallback_notice(tmp_path):
    result = devserver.configure(tmp_path, "demo", has_mkcert=False)
    assert result.https is False
    assert "http://demo.localhost" in result.notice


def test_devserver_mkcert_success(fake_runner, tmp_path):
    result = devserver.configure(tmp_path, "demo", has_mkcert=True, runner=fake_runner)
    assert result.https is True
    assert (tmp_path / ".dev-certs").is_dir()
    assert fake_runner.calls[0][0] == "mkcert"


def test_devserver_mkcert_failure_falls_back(fake_runner, tmp_path):
    fake_runner.queue("mkcert -cert-file", returncode=1, stderr="no CA")
    result = devserver.configure(tmp_path, "demo", has_mkcert=True, runner=fake_runner)
    assert result.https is False
    assert "best-effort" in result.notice


def test_devserver_mkcert_exception_falls_back(tmp_path):
    def runner(args, *, cwd=None, timeout=None):
        raise OSError("mkcert vanished")

    result = devserver.configure(tmp_path, "demo", has_mkcert=True, runner=runner)
    assert result.https is False


# --- smoke ---------------------------------------------------------------------------


class FakeProcess:
    def __init__(self):
        self.pid = 4242
        self.killed = False

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def _popen_factory(started: list):
    def popen(args, *, cwd, env=None):
        process = FakeProcess()
        started.append((args, cwd, process))
        return process

    return popen


def _instant_clock():
    ticks = {"now": 0.0}

    def clock():
        ticks["now"] += 1.0
        return ticks["now"]

    return clock


def test_smoke_success(tmp_path):
    started: list = []
    responses = {
        "health": (200, '{"status": "ok"}'),
        "landing": (200, 'x data-sane-prefix="demo" y'),
    }

    def get(url):
        return responses["health"] if "/api/v1/health" in url else responses["landing"]

    smoke.run_smoke(
        tmp_path,
        "demo",
        popen=_popen_factory(started),
        get=get,
        clock=_instant_clock(),
        sleep=lambda s: None,
    )
    assert len(started) == 2
    assert all(process.killed for _, _, process in (started[0], started[1]))


def test_smoke_backend_never_healthy_raises_and_tears_down(tmp_path):
    started: list = []
    with pytest.raises(ScaffoldError) as excinfo:
        smoke.run_smoke(
            tmp_path,
            "demo",
            popen=_popen_factory(started),
            get=lambda url: (500, ""),
            backend_timeout=3,
            clock=_instant_clock(),
            sleep=lambda s: None,
        )
    assert excinfo.value.phase == "hello-world"
    assert "health" in excinfo.value.message
    assert started[0][2].killed  # backend torn down


def test_smoke_frontend_missing_marker_fails(tmp_path):
    started: list = []

    def get(url):
        if "/api/v1/health" in url:
            return (200, "ok")
        return (200, "a page without the marker")

    with pytest.raises(ScaffoldError) as excinfo:
        smoke.run_smoke(
            tmp_path,
            "demo",
            popen=_popen_factory(started),
            get=get,
            frontend_timeout=3,
            clock=_instant_clock(),
            sleep=lambda s: None,
        )
    assert "marker" in excinfo.value.message
    assert all(process.killed for _, _, process in started)


def test_smoke_get_exceptions_treated_as_not_ready(tmp_path):
    started: list = []

    def get(url):
        raise ConnectionError("not up yet")

    with pytest.raises(ScaffoldError):
        smoke.run_smoke(
            tmp_path,
            "demo",
            popen=_popen_factory(started),
            get=get,
            backend_timeout=2,
            clock=_instant_clock(),
            sleep=lambda s: None,
        )


def test_smoke_passes_backend_env_to_backend_only(tmp_path):
    """H1: the backend needs SECRET_KEY at import time, before .env exists."""
    envs: list = []

    def popen(args, *, cwd, env=None):
        envs.append(env)
        return FakeProcess()

    smoke.run_smoke(
        tmp_path,
        "demo",
        popen=popen,
        get=lambda url: (200, 'data-sane-prefix="demo"'),
        clock=_instant_clock(),
        sleep=lambda s: None,
        backend_env={"SECRET_KEY": "k" * 64},
    )
    assert envs[0] == {"SECRET_KEY": "k" * 64}
    assert "SECRET_KEY" not in envs[1]


def test_ephemeral_port_is_bindable():
    port = smoke.ephemeral_port()
    assert 1024 <= port <= 65535
