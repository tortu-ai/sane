"""secrets-template: ``.env.example`` at the app root, and a sane ``.env`` if present.

The template lists every key the app reads; ``.env`` (git-ignored) is the
local copy, whose ``SECRETS_PROVIDER`` switch picks where values come from
(``env`` or ``1password``; scaffold/secrets.py), or a secrets provider plugin
pinned in the app's ``[tool.sane.secrets]`` table (docs/SECRETS_PROVIDERS.md).
Apps scaffolded before sane-cli 0.1.0 keep the template at
``config/env.example``: a WARN, never a FAIL.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from sane_cli.doctor.registry import CheckContext, CheckResult, Status
from sane_cli.scaffold.secrets import ENV_NAME, PROVIDERS, TEMPLATE_NAME, parse_template

LEGACY_TEMPLATE = "config/env.example"


def _ignores_env(app_root: Path) -> bool | None:
    """True/False from the app's own .gitignore; None when it has none."""
    gitignore = app_root / ".gitignore"
    if not gitignore.is_file():
        return None
    lines = {line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()}
    return bool(lines & {".env", "/.env", ".env*", "*.env"})


def _pinned_providers(app_root: Path) -> set[str]:
    """Provider names pinned in ``[tool.sane.secrets]`` (root or backend pyproject)."""
    for candidate in (app_root / "pyproject.toml", app_root / "backend" / "pyproject.toml"):
        if not candidate.is_file():
            continue
        try:
            data = tomllib.loads(candidate.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError:
            continue
        table = data.get("tool", {}).get("sane", {}).get("secrets")
        if isinstance(table, dict):
            return set(table)
    return set()


def secrets_template(ctx: CheckContext) -> CheckResult:
    root = ctx.app_root
    template = root / TEMPLATE_NAME
    if not template.is_file():
        if (root / LEGACY_TEMPLATE).is_file():
            return CheckResult(
                Status.WARN,
                f"secrets template is at {LEGACY_TEMPLATE}; it now lives at the app root",
                remedy=f"git mv {LEGACY_TEMPLATE} {TEMPLATE_NAME}",
            )
        return CheckResult(
            Status.WARN,
            f"no {TEMPLATE_NAME} at the app root",
            remedy=f"add {TEMPLATE_NAME} listing every key the app reads, values empty",
        )

    if _ignores_env(root) is False:
        return CheckResult(
            Status.WARN,
            f"{ENV_NAME} is not listed in the app's .gitignore",
            remedy=f"add a line '{ENV_NAME}' to .gitignore so secrets are never committed",
        )

    env_file = root / ENV_NAME
    if not env_file.is_file():
        return CheckResult(Status.OK, f"{TEMPLATE_NAME} present; no {ENV_NAME} here yet")

    values = {entry.key: entry.value for entry in parse_template(env_file.read_text("utf-8"))}
    provider = values.get("SECRETS_PROVIDER") or "env"
    custom = root / "scripts" / "secrets" / "providers" / f"{provider}.py"
    if provider not in PROVIDERS and not custom.is_file():
        if provider in _pinned_providers(root):
            return CheckResult(
                Status.OK,
                f"{TEMPLATE_NAME} present; {ENV_NAME} uses the pinned {provider} plugin "
                "(scripts/with-secrets.sh --check tests it)",
            )
        return CheckResult(
            Status.WARN,
            f"{ENV_NAME} asks for SECRETS_PROVIDER={provider}, which isn't known",
            remedy=(
                "use env or 1password, pin a secrets plugin in [tool.sane.secrets], "
                "or add scripts/secrets/providers/<name>.py"
            ),
        )
    if provider == "1password" and not values.get("OP_VAULT"):
        return CheckResult(
            Status.WARN,
            f"SECRETS_PROVIDER=1password but OP_VAULT is empty in {ENV_NAME}",
            remedy="set OP_VAULT to the vault's ID (op vault list)",
        )
    return CheckResult(Status.OK, f"{TEMPLATE_NAME} present; {ENV_NAME} uses {provider}")
