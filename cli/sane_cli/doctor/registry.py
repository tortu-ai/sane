"""Doctor check registry: Check, CheckResult, CheckContext, ordered run-all.

All rows always render; checks 2-5 are skipped with FAIL propagation only
when check 1 (manifest-present) fails (data-model §3). Checks never mutate
anything.
"""

from __future__ import annotations

import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sane_cli import __version__
from sane_cli.manifest import Manifest, ManifestError
from sane_cli.paths import sane_home


class Status:
    OK = "OK"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True)
class CheckResult:
    status: str
    detail: str
    remedy: str | None = None  # required when status != OK


def default_resolver(hostname: str) -> list[str]:
    """Resolve *hostname* to IP addresses; empty list when resolution fails."""
    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError:
        return []
    return [info[4][0] for info in infos]


@dataclass
class CheckContext:
    """Read-only context shared by all checks."""

    app_root: Path
    pyproject_path: Path
    manifest: Manifest | None
    errors: list[ManifestError]
    unknown_keys: list[str]
    table_found: bool
    raw_keys: list[str]
    cli_version: str = __version__
    resolver: Callable[[str], list[str]] = default_resolver
    home: Path = field(default_factory=sane_home)


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    explain: str
    run: Callable[[CheckContext], CheckResult]


def registry() -> list[Check]:
    """The v0.1.0 registry, in execution order (data-model §3)."""
    from sane_cli.doctor.checks import devserver, manifest, persistence, plugins, secrets

    return [
        Check(
            "manifest-present",
            "Manifest present",
            "[tool.sane] table found at the app root",
            manifest.manifest_present,
        ),
        Check(
            "manifest-schema",
            "Manifest schema",
            "required keys present, types + formats valid",
            manifest.manifest_schema,
        ),
        Check(
            "manifest-contract",
            "Manifest contract",
            "no v0.1.0 field removed or renamed since scaffold",
            manifest.manifest_contract,
        ),
        Check(
            "plugin-compat",
            "Plugin compatibility",
            "installed plugins' ranges include the pin",
            plugins.plugin_compat,
        ),
        Check(
            "dev-server",
            "Dev server",
            "<prefix>.localhost resolves to loopback",
            devserver.dev_server,
        ),
        Check(
            "persistence-durable",
            "Durable persistence",
            "app state persists to a durable, container-external location",
            persistence.persistence_durable,
        ),
        Check(
            "secrets-template",
            "Secrets template",
            ".env.example at the app root; .env, if present, names a known provider",
            secrets.secrets_template,
        ),
    ]


def run_all(ctx: CheckContext) -> list[tuple[Check, CheckResult]]:
    """Execute every registered check; never short-circuits (FR-026..028)."""
    results: list[tuple[Check, CheckResult]] = []
    manifest_missing = False
    for index, check in enumerate(registry()):
        if index > 0 and manifest_missing:
            results.append(
                (
                    check,
                    CheckResult(
                        Status.FAIL,
                        "skipped: no manifest",
                        remedy="fix the manifest-present failure first",
                    ),
                )
            )
            continue
        result = check.run(ctx)
        if index == 0 and result.status == Status.FAIL:
            manifest_missing = True
        results.append((check, result))
    return results
