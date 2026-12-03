"""Greenfield scaffold seam — invoke ``sane init`` (core step 5).

Post-#537, ``sane init`` wires ``create_sane_app`` by default and (post-#524)
nests monorepo targets under the ``sane/`` slug — sane boot inherits both for
free by delegating here rather than re-scaffolding.

``Scaffolder`` is a protocol so the heavy real ``init`` (installs + hello-world
smoke) can be swapped for a template-only scaffolder in tests. The default
``SaneInitScaffolder`` calls the real ``init_command``; tests inject a renderer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from sane_cli.boot.request import BootRequest
from sane_cli.commands.init import resolve_scaffold_target
from sane_cli.errors import BootError


class Scaffolder(Protocol):
    def scaffold(self, request: BootRequest, ctx: dict) -> Path: ...


def target_for(request: BootRequest) -> Path:
    """Where the canonical tree lands — the same resolution ``init`` applies."""
    return resolve_scaffold_target(request.app_path_resolved)


class SaneInitScaffolder:
    """Default: invoke the real ``sane init`` (installs + smoke)."""

    def scaffold(self, request: BootRequest, ctx: dict) -> Path:
        import typer

        from sane_cli.commands.init import init_command

        try:
            init_command(
                app=str(request.app_path),
                prefix=request.prefix,
                hostname=request.hostname,
                name=request.app_name,
                secrets=None,
                op_vault=None,
            )
        except typer.Exit as exc:
            if exc.exit_code:
                raise BootError(
                    "sane-init",
                    f"'sane init' failed (exit {exc.exit_code}).",
                    remedy="Inspect the init output above and re-run 'sane boot'.",
                ) from exc
        return target_for(request)
