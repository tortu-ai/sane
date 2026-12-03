"""Run a command with the app's secrets, from the source that .env picks.

    scripts/with-secrets.sh <command> [args...]

`.env.example` (committed) lists every key the app needs, with empty
placeholders. `.env` (git-ignored) is a copy of it. Its SECRETS_PROVIDER switch
says where values come from:

    env        the values written in .env itself
    1password  1Password, through the op CLI; .env holds only the switch

Each provider is one module in providers/ with a `prepare` function. To add a
password manager, add a module there; nothing else changes.

A template key with a value is a setting, not a secret: the value is its
default and it is never fetched. Lines can carry hints in a trailing comment:
    RESEND_API_KEY=   # optional
    AUTH_GOOGLE_ID=   # op: google-oauth/username
    SANE_HUB_URL=     # setting; optional    (empty, but still not a secret)

Precedence, highest first: the calling environment, then .env, then the
template's own default (settings only).

Standard library only, so it runs anywhere python3 does (dev laptop, droplet).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

# The provider's own settings: always settings, even when empty.
SETTINGS = ("SECRETS_PROVIDER", "SECRETS_APP", "APP_ENV", "OP_VAULT")
PROVIDERS_DIR = Path(__file__).resolve().parent / "providers"
# Switch values whose module name can't be spelt as written.
ALIASES = {"1password": "onepassword"}


@dataclass
class Entry:
    key: str
    value: str = ""
    optional: bool = False
    setting: bool = False
    op_hint: str = ""  # "<item suffix>/<field>" for the 1Password provider
    hints: list[str] = field(default_factory=list)


def parse(path: Path) -> list[Entry]:
    """Read KEY=value lines; ignore blanks and comment lines."""
    entries: list[Entry] = []
    if not path.is_file():
        return entries
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, rest = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value, comment = rest, ""
        if rest.lstrip()[:1] in ("'", '"'):
            q = rest.lstrip()[0]
            body = rest.lstrip()[1:]
            end = body.find(q)
            value = body[:end] if end >= 0 else body
            comment = body[end + 1 :] if end >= 0 else ""
        elif " #" in rest or "\t#" in rest:
            cut = min(i for i in (rest.find(" #"), rest.find("\t#")) if i >= 0)
            value, comment = rest[:cut], rest[cut:]
        e = Entry(key=key, value=value.strip())
        for hint in comment.strip().lstrip("#").split(";"):
            hint = hint.strip()
            if hint == "optional":
                e.optional = True
            elif hint == "setting":
                e.setting = True
            elif hint.startswith("op:"):
                e.op_hint = hint[3:].strip()
            if hint:
                e.hints.append(hint)
        e.setting = e.setting or bool(e.value) or e.key in SETTINGS
        entries.append(e)
    return entries


def secrets(template: list[Entry]) -> list[Entry]:
    """The template's secrets: every key that isn't a setting."""
    return [e for e in template if not e.setting]


def load_provider(name: str):
    module_name = ALIASES.get(name, name).replace("-", "_")
    path = PROVIDERS_DIR / f"{module_name}.py"
    if not path.is_file():
        back = {v: k for k, v in ALIASES.items()}
        known = sorted(back.get(p.stem, p.stem) for p in PROVIDERS_DIR.glob("*.py"))
        raise SystemExit(f"secrets: unknown SECRETS_PROVIDER {name!r}; known: {', '.join(known)}")
    spec = importlib.util.spec_from_file_location(f"secret_provider_{module_name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(root: Path, command: list[str], environ: dict[str, str]):
    """Return (environment, command) to exec. Pure apart from the provider's lookups."""
    template = parse(root / ".env.example")
    if not template:
        raise SystemExit(f"secrets: no {root / '.env.example'} to read the key list from")
    local = {e.key: e.value for e in parse(root / ".env")}

    settings: dict[str, str] = {}
    for e in template:
        if e.setting:
            settings[e.key] = environ.get(e.key) or local.get(e.key) or e.value
    settings.setdefault("SECRETS_PROVIDER", "env")
    settings["SECRETS_PROVIDER"] = settings["SECRETS_PROVIDER"] or "env"

    keys = secrets(template)
    # Anything already set (in the environment or in .env) is used as is.
    given = {e.key: environ.get(e.key) or local.get(e.key, "") for e in keys}
    given = {k: v for k, v in given.items() if v}

    provider = load_provider(settings["SECRETS_PROVIDER"])
    extra, command = provider.prepare(
        keys=[e for e in keys if e.key not in given], settings=settings, command=command
    )
    env = dict(environ)
    env.update({k: v for k, v in settings.items() if v})
    env.update(given)
    env.update(extra)
    return env, command


def main(argv: list[str]) -> int:
    if len(argv) < 3 or "--" not in argv:
        print("usage: run.py <app root> -- <command> [args...]", file=sys.stderr)
        return 2
    root = Path(argv[1])
    command = argv[argv.index("--") + 1 :]
    if not command:
        print("secrets: no command to run", file=sys.stderr)
        return 2
    env, command = build(root, command, dict(os.environ))
    # Runs the developer's own command with the secrets added to its
    # environment, which is this script's whole job (Semgrep flags it as
    # an exec with tainted env).
    os.execvpe(command[0], command, env)  # nosemgrep
    return 0  # not reached


if __name__ == "__main__":
    sys.exit(main(sys.argv))
