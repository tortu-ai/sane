"""Provider `1password`: each key comes from 1Password through the op CLI.

Every key becomes a secret reference in the environment, and the command runs
under `op run`, which swaps each reference for its value in memory. No value is
written to disk.

Item names follow the standard: <app>-<env>-<name>, field `credential`, so
SECRET_KEY for an app called demo, in prod, is
op://<vault-id>/demo-prod-secret-key/credential.
A template hint `# op: google-oauth/username` names a different item suffix or
field. A key marked `# optional` is only fetched when its item exists.

Needs: the op CLI signed in (laptop) or OP_SERVICE_ACCOUNT_TOKEN set (droplet),
and OP_VAULT set to the vault's ID (a reference can't hold the colon in the
vault's name can hold characters a reference can't).
"""

from __future__ import annotations

import json
import shutil
import subprocess

name = "1password"
api = 1
# op run swaps references for values in memory; nothing is written to disk.
writes_to_disk = False


def reference(entry, settings) -> tuple[str, str]:
    """Return (item title, op:// reference) for one template entry."""
    suffix, _, fld = entry.op_hint.partition("/")
    suffix = suffix or entry.key.lower().replace("_", "-")
    fld = fld or "credential"
    item = f"{settings['SECRETS_APP']}-{settings['APP_ENV']}-{suffix}"
    return item, f"op://{settings['OP_VAULT']}/{item}/{fld}"


def existing_items(vault: str) -> set[str]:
    out = subprocess.run(
        ["op", "item", "list", "--vault", vault, "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return {i.get("title", "") for i in json.loads(out or "[]")}


def _missing_settings(settings) -> list[str]:
    return [need for need in ("SECRETS_APP", "APP_ENV", "OP_VAULT") if not settings.get(need)]


def references(keys, settings):
    """Map each key to its op:// reference. No network, no values."""
    if _missing_settings(settings):
        return {e.key: "" for e in keys}
    return {e.key: reference(e, settings)[1] for e in keys}


def check(keys, settings, *, list_items=existing_items, which=shutil.which):
    """op on PATH, signed in, the vault readable, and which required items are missing."""
    problems = [
        f"SECRETS_PROVIDER=1password needs {need} in .env" for need in _missing_settings(settings)
    ]
    if problems:
        return problems
    if not which("op"):
        return ["the op CLI isn't on PATH"]
    try:
        have = list_items(settings["OP_VAULT"])
    except (subprocess.CalledProcessError, OSError, ValueError):
        return ["couldn't list the vault: is op signed in (or OP_SERVICE_ACCOUNT_TOKEN set)?"]
    missing = [
        item
        for item, _ in (reference(e, settings) for e in keys if not e.optional)
        if item not in have
    ]
    return [f"not in the vault: {', '.join(missing)}"] if missing else []


def prepare(keys, settings, command, *, list_items=existing_items, which=shutil.which):
    for need in _missing_settings(settings):
        raise SystemExit(f"secrets: SECRETS_PROVIDER=1password needs {need} in .env")
    if not which("op"):
        raise SystemExit("secrets: SECRETS_PROVIDER=1password needs the op CLI on PATH")

    refs = {e.key: reference(e, settings) for e in keys}
    if any(e.optional for e in keys):
        have = list_items(settings["OP_VAULT"])
        refs = {e.key: refs[e.key] for e in keys if not e.optional or refs[e.key][0] in have}
    env = {key: ref for key, (_, ref) in refs.items()}
    return env, ["op", "run", "--", *command]


launch = prepare
