"""plugin-compat: installed plugins' declared ranges include the pin."""

from __future__ import annotations

import json
from pathlib import Path

from sane_cli.doctor.registry import CheckContext, CheckResult, Status
from sane_cli.semver import SemVer

PLUGIN_MANIFEST = "sane-plugin.json"
_OPERATORS = (">=", "<=", "==", "!=", ">", "<")


def range_contains(range_spec: str, version: SemVer) -> bool:
    """True when *version* satisfies a comma-separated comparator range.

    Supports ``>= > <= < == !=`` clauses (e.g. ``>=0.1.0,<0.2.0``).
    Raises ValueError on an unparseable clause.
    """
    for clause in (part.strip() for part in range_spec.split(",")):
        if not clause:
            raise ValueError(f"empty clause in range {range_spec!r}")
        for op in _OPERATORS:
            if clause.startswith(op):
                bound = SemVer.parse(clause[len(op) :].strip())
                satisfied = {
                    ">=": version >= bound,
                    "<=": version <= bound,
                    "==": version == bound,
                    "!=": version != bound,
                    ">": version > bound,
                    "<": version < bound,
                }[op]
                if not satisfied:
                    return False
                break
        else:
            raise ValueError(f"unparseable clause {clause!r} in range {range_spec!r}")
    return True


def _plugin_dirs(app_root: Path) -> list[Path]:
    plugins_dir = app_root / "plugins"
    if not plugins_dir.is_dir():
        return []
    return sorted(entry for entry in plugins_dir.iterdir() if entry.is_dir())


def plugin_compat(ctx: CheckContext) -> CheckResult:
    """Every installed plugin's ``sane_core_compatibility`` range includes the pin."""
    plugin_dirs = _plugin_dirs(ctx.app_root)
    if not plugin_dirs:
        return CheckResult(Status.OK, "no plugins installed")

    pin = SemVer.parse(ctx.manifest.sane_core_version) if ctx.manifest else None
    if pin is None:
        return CheckResult(
            Status.WARN,
            "cannot evaluate plugin ranges: manifest pin is invalid",
            remedy="fix the manifest-schema failures first",
        )

    warnings: list[str] = []
    failures: list[str] = []
    for plugin_dir in plugin_dirs:
        name = plugin_dir.name
        manifest_path = plugin_dir / PLUGIN_MANIFEST
        if not manifest_path.is_file():
            warnings.append(f"{name}: no readable {PLUGIN_MANIFEST}")
            continue
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            range_spec = data["sane_core_compatibility"]
            if not range_contains(str(range_spec), pin):
                failures.append(f"{name}: requires {range_spec}, pin is {pin}")
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            warnings.append(f"{name}: cannot evaluate ({exc.__class__.__name__})")

    if failures:
        return CheckResult(
            Status.FAIL,
            "; ".join(failures),
            remedy="upgrade the plugin(s) or pin a compatible sane-core version",
        )
    if warnings:
        return CheckResult(
            Status.WARN,
            "; ".join(warnings),
            remedy=f"ensure each plugin ships a valid {PLUGIN_MANIFEST} with "
            "a sane_core_compatibility range",
        )
    count = len(plugin_dirs)
    return CheckResult(Status.OK, f"{count} plugin(s) compatible with pin {pin}")
