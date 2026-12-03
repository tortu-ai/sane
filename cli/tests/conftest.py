"""Shared fixtures: isolated SANE_HOME, fixture-app builder, fake runner."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_sane_home(tmp_path_factory, monkeypatch):
    """Keep ~/.sane artifacts (cache, venvs) inside tmp for every test."""
    home = tmp_path_factory.mktemp("sane-home")
    monkeypatch.setenv("SANE_HOME", str(home))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    # No ambient proxy config may leak into httpx clients under test.
    for variable in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "NO_PROXY",
        "no_proxy",
    ):
        monkeypatch.delenv(variable, raising=False)
    return home


MANIFEST_TEMPLATE = """\
[project]
name = "{prefix}-backend"
version = "0.1.0"

# hand-written comment that must survive round-trips
[tool.other]
keep = "me"

[tool.sane]
{fields}
"""


def manifest_fields(
    *,
    pin: str = "0.1.0",
    prefix: str = "demo",
    hostname: str = "demo.example.com",
    sane_cli_version: str = "0.1.0",
    scaffolded_at: str = "2026-07-03T12:00:00+00:00",
    omit: tuple[str, ...] = (),
    extra: str = "",
    overrides: dict | None = None,
) -> str:
    values = {
        "sane_core_version": pin,
        "app_prefix": prefix,
        "production_hostname": hostname,
        "sane_cli_version": sane_cli_version,
        "scaffolded_at": scaffolded_at,
    }
    if overrides:
        values.update(overrides)
    lines = [f'{key} = "{value}"' for key, value in values.items() if key not in omit]
    if extra:
        lines.append(extra)
    return "\n".join(lines)


@pytest.fixture
def make_app(tmp_path):
    """Build a minimal fixture Sane app directory; returns its root path."""

    def _make(
        name: str = "demoapp",
        *,
        fields: str | None = None,
        parent: Path | None = None,
        **field_kwargs,
    ) -> Path:
        root = (parent or tmp_path) / name
        backend = root / "backend"
        backend.mkdir(parents=True)
        body = fields if fields is not None else manifest_fields(**field_kwargs)
        (backend / "pyproject.toml").write_text(
            MANIFEST_TEMPLATE.format(prefix="demo", fields=body), encoding="utf-8"
        )
        return root

    return _make


class FakeRunner:
    """Records subprocess invocations; returns queued or default results."""

    def __init__(self, default_returncode: int = 0):
        self.calls: list[list[str]] = []
        self.default_returncode = default_returncode
        self.results: dict[str, subprocess.CompletedProcess] = {}
        self.side_effects: dict[str, object] = {}

    def queue(self, key: str, *, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.results[key] = subprocess.CompletedProcess(
            args=[key], returncode=returncode, stdout=stdout, stderr=stderr
        )

    def __call__(self, args, *, cwd=None, timeout=None):
        args = list(args)
        self.calls.append(args)
        key = " ".join(args[:2])
        effect = self.side_effects.get(key)
        if callable(effect):
            effect(args, cwd)
        if key in self.results:
            return self.results[key]
        return subprocess.CompletedProcess(
            args=args, returncode=self.default_returncode, stdout="", stderr=""
        )


@pytest.fixture
def fake_runner():
    return FakeRunner()


def combined_output(result) -> str:
    """CliRunner stdout + stderr regardless of click version's separation."""
    output = result.output
    try:
        output += result.stderr
    except (ValueError, AttributeError):
        pass
    return output
