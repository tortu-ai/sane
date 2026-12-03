"""Manifest checks: manifest-present, manifest-schema, manifest-contract."""

from __future__ import annotations

from sane_cli.doctor.registry import CheckContext, CheckResult, Status
from sane_cli.manifest import LEGACY_KEYS, MANIFEST_KEYS
from sane_cli.semver import SemVer


def manifest_present(ctx: CheckContext) -> CheckResult:
    """The ``[tool.sane]`` table exists at the app root."""
    if ctx.table_found:
        return CheckResult(Status.OK, f"found in {ctx.pyproject_path.name}")
    detail = "; ".join(f"{e.field}: {e.problem}" for e in ctx.errors) or "no [tool.sane] table"
    return CheckResult(
        Status.FAIL,
        detail,
        remedy="scaffold apps with 'sane init'; the manifest lives in backend/pyproject.toml",
    )


def manifest_schema(ctx: CheckContext) -> CheckResult:
    """Required keys present, types correct, formats valid; unknown keys WARN."""
    if ctx.errors:
        detail = "; ".join(f"{e.field}: {e.problem}" for e in ctx.errors)
        remedy = " | ".join(f"{e.field}: {e.remedy}" for e in ctx.errors)
        return CheckResult(Status.FAIL, detail, remedy=remedy)
    if ctx.unknown_keys:
        keys = ", ".join(sorted(ctx.unknown_keys))
        return CheckResult(
            Status.WARN,
            f"unknown key(s) under [tool.sane]: {keys}",
            remedy="a newer sane-cli may have added optional fields; verify they are intended",
        )
    return CheckResult(Status.OK, "all five v0.1.0 fields valid")


def manifest_contract(ctx: CheckContext) -> CheckResult:
    """No v0.1.0 field removed/renamed relative to the scaffolding CLI's schema."""
    # A legacy key name (sane_base_version) stands in for its current name.
    present = set(ctx.raw_keys) | {
        current for legacy, current in LEGACY_KEYS.items() if legacy in ctx.raw_keys
    }
    missing = [key for key in MANIFEST_KEYS if key not in present]
    if missing:
        fields = ", ".join(missing)
        return CheckResult(
            Status.FAIL,
            f"required-at-scaffold-time field(s) absent or renamed: {fields}",
            remedy=f"restore {fields} under [tool.sane] (Constitution III: fields are never "
            "renamed, only added)",
        )
    # A version read from the legacy key (sane_base_version) was written by
    # sane-base, under its own numbering, so it isn't compared with this CLI.
    written_by_sane_cli = "sane_cli_version" in ctx.raw_keys
    if (
        written_by_sane_cli
        and ctx.manifest is not None
        and SemVer.is_valid(ctx.manifest.sane_cli_version)
    ):
        scaffolded_by = SemVer.parse(ctx.manifest.sane_cli_version)
        running = SemVer.parse(ctx.cli_version)
        if scaffolded_by > running:
            return CheckResult(
                Status.WARN,
                f"app was scaffolded by sane-cli {scaffolded_by}, newer than this CLI "
                f"({running}) — contract cannot be fully evaluated",
                remedy="upgrade sane-cli (pipx upgrade sane-cli)",
            )
    return CheckResult(Status.OK, "v0.1.0 contract intact")
