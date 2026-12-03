"""Fixtures for sane boot tests.

The live Bridge/tortu-MCP registry and repo-lease service aren't reachable here,
so we point the REAL file-backed clients (``TomlRegistryClient``,
``FileLeaseManager``) at tmp dirs — the honest local stand-in the services
mirror — and inject a template-render scaffolder so greenfield exercises the
real sane templates without network installs. These are the documented mocks.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from sane_cli.boot.greenfield import target_for
from sane_cli.boot.lease import FileLeaseManager
from sane_cli.boot.orchestrator import BootDeps
from sane_cli.boot.registry import TomlRegistryClient
from sane_cli.boot.request import BootRequest
from sane_cli.scaffold import render

FIXED_NOW = datetime(2026, 7, 15, 12, 0, 0, tzinfo=timezone.utc)


class TemplateRenderScaffolder:
    """Greenfield scaffolder that renders the real sane templates (no installs)."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def scaffold(self, request: BootRequest, ctx: dict) -> Path:
        target = target_for(request)
        render.render_tree("app", target, ctx)
        render.render_tree("speckit", target / ".specify", ctx)
        self.calls.append(request.app_name)
        return target


@pytest.fixture
def boot_deps(tmp_path):
    """Real file-backed registry + lease pointed at tmp; render scaffolder."""
    registry = TomlRegistryClient(toml_path=tmp_path / "repos.toml")
    lease = FileLeaseManager(base_dir=tmp_path / "leases", clock=lambda: FIXED_NOW)
    scaffolder = TemplateRenderScaffolder()
    deps = BootDeps(
        scaffolder=scaffolder,
        registry=registry,
        lease=lease,
        clock=lambda: FIXED_NOW,
    )
    return deps


@pytest.fixture
def make_legacy_app(tmp_path):
    """Build a fake existing non-sane app in the CareerForge legacy layout:

    ``<repo>/websites/prime/poc/{backend,frontend}`` — no [tool.sane] manifest,
    a legacy (non-substrate) main.py. Returns (container_path, legacy_root).
    """

    def _make(repo: str = "careerforge") -> tuple[Path, Path]:
        container = tmp_path / repo / "websites" / "prime"
        legacy = container / "poc"
        backend_app = legacy / "backend" / "app"
        backend_app.mkdir(parents=True)
        (backend_app / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        # Legacy entry point that re-implements its own app (NOT on the substrate).
        (backend_app / "main.py").write_text(
            "from fastapi import FastAPI\n\napp = FastAPI(title='careerforge legacy')\n",
            encoding="utf-8",
        )
        (legacy / "backend" / "pyproject.toml").write_text(
            '[project]\nname = "cf-backend"\nversion = "0.1.0"\n', encoding="utf-8"
        )
        frontend = legacy / "frontend"
        frontend.mkdir(parents=True)
        (frontend / "package.json").write_text('{"name": "cf-frontend"}\n', encoding="utf-8")
        return container, legacy

    return _make
