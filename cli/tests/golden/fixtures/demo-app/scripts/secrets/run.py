"""Run a command with the app's secrets, from the source that .env picks.

    scripts/with-secrets.sh <command> [args...]
    scripts/with-secrets.sh --check          # is the provider ready? no values shown

`.env.example` (committed) lists every key the app needs, with empty
placeholders. `.env` (git-ignored) is a copy of it. Its SECRETS_PROVIDER switch
says where values come from:

    env        the values written in .env itself
    1password  1Password, through the op CLI; .env holds only the switch
    <other>    a secrets provider plugin, pinned in [tool.sane.secrets]

Where a provider is found, first match wins:

1. a module in providers/ (env and 1password ship here; a one-off custom
   provider can too);
2. a plugin: an installed distribution with a `sane.secrets` entry point of
   that name, pinned to its exact version in the app's pyproject.toml:

       [tool.sane.secrets]
       sops = "0.1.0"

   Installed is not switched on: an unpinned or mismatched plugin stops the
   runner. Plugins are looked for in $SANE_SECRETS_PATH, then .sane/secrets
   (git-ignored; `pip install --target .sane/secrets ...`), then the app's
   .venv and backend/.venv, then this Python's own path.

A provider (interface version 1, docs/SECRETS_PROVIDERS.md) has `name`,
`api = 1`, `writes_to_disk`, and `references`, `launch` and `check`; it may
also have `resolve`, `list`, `store` and `retire`. A module that only has the
older `prepare(keys, settings, command)` still works as its `launch`.

A template key with a value is a setting, not a secret: the value is its
default and it is never fetched. Lines can carry hints in a trailing comment:
    RESEND_API_KEY=   # optional
    AUTH_GOOGLE_ID=   # op: google-oauth/username
    SANE_HUB_URL=     # setting; optional    (empty, but still not a secret)
A provider reads its own hints the same way (`# bws: <secret id>`).

Precedence, highest first: the calling environment, then .env, then the
template's own default (settings only).

No value is ever printed, logged or put on a command line by this runner.
Standard library only, so it runs anywhere python3 does (dev laptop, droplet).
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# The provider's own settings: always settings, even when empty.
SETTINGS = ("SECRETS_PROVIDER", "SECRETS_APP", "APP_ENV", "OP_VAULT")
PROVIDERS_DIR = Path(__file__).resolve().parent / "providers"
# Switch values whose module name can't be spelt as written.
ALIASES = {"1password": "onepassword"}
# Interface versions this runner can drive.
SUPPORTED_API = 1
ENTRY_POINT_GROUP = "sane.secrets"
OPTIONAL_MEMBERS = ("resolve", "list", "store", "retire")
# settings[ROOT_SETTING] is the app root, for providers that read a file.
ROOT_SETTING = "SECRETS_ROOT"
_PIN_RE = re.compile(r"\d+(\.\d+){0,2}([.+-][0-9A-Za-z.+-]*)?")


@dataclass
class Entry:
    key: str
    value: str = ""
    optional: bool = False
    setting: bool = False
    op_hint: str = ""  # "<item suffix>/<field>" for the 1Password provider
    hints: list[str] = field(default_factory=list)

    def hint(self, prefix: str) -> str:
        """The text after `<prefix>:` in this key's hints, or ""."""
        for h in self.hints:
            name, sep, rest = h.partition(":")
            if sep and name.strip() == prefix:
                return rest.strip()
        return ""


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


# --- providers ------------------------------------------------------------------------


class ProviderError(SystemExit):
    """Stops the runner with one secret-free line."""

    def __init__(self, message: str):
        super().__init__(f"secrets: {message}")


class Provider:
    """One provider, module or plugin, behind interface version 1.

    Wraps whatever was found so the runner, `--check` and the conformance kit
    call the same members. Missing optional members read as "not supported".
    """

    def __init__(self, impl, origin: str):
        self.impl = impl
        self.origin = origin  # "module providers/<file>" or "plugin <dist> <version>"
        self.name = getattr(impl, "name", "")
        self.api = getattr(impl, "api", 1)
        self.writes_to_disk = getattr(impl, "writes_to_disk", None)
        self.settings_keys = tuple(getattr(impl, "settings_keys", ()))
        if not isinstance(self.api, int) or self.api > SUPPORTED_API:
            raise ProviderError(
                f"provider {self.name or origin!r} is built for interface {self.api!r}; "
                f"this runner drives up to {SUPPORTED_API}. Update scripts/secrets/."
            )
        launch = getattr(impl, "launch", None) or getattr(impl, "prepare", None)
        if not callable(launch):
            raise ProviderError(f"provider {self.name or origin!r} has no launch()")
        self._launch = launch

    def supports(self, member: str) -> bool:
        return callable(getattr(self.impl, member, None))

    def launch(self, keys, settings, command):
        return self._launch(keys=keys, settings=settings, command=command)

    def references(self, keys, settings) -> dict[str, str]:
        if not self.supports("references"):
            return {e.key: "" for e in keys}
        return dict(self.impl.references(keys=keys, settings=settings))

    def check(self, keys, settings) -> list[str]:
        if not self.supports("check"):
            return []
        return [str(p) for p in self.impl.check(keys=keys, settings=settings)]


def _module_provider(name: str) -> Provider | None:
    module_name = ALIASES.get(name, name).replace("-", "_")
    path = PROVIDERS_DIR / f"{module_name}.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(f"secret_provider_{module_name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not getattr(module, "name", ""):
        module.name = name
    return Provider(module, f"module providers/{path.name}")


def _pyproject_pins(root: Path) -> tuple[dict[str, str], Path | None]:
    """The `[tool.sane.secrets]` pins from the app's pyproject.toml, and its path."""
    for candidate in (root / "pyproject.toml", root / "backend" / "pyproject.toml"):
        if not candidate.is_file():
            continue
        try:
            data = tomllib.loads(candidate.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, OSError) as exc:
            raise ProviderError(f"can't read {candidate}: {exc.__class__.__name__}") from None
        table = data.get("tool", {}).get("sane", {}).get("secrets")
        if table is None:
            continue
        if not isinstance(table, dict):
            raise ProviderError(f"[tool.sane.secrets] in {candidate} is not a table")
        pins = {}
        for key, value in table.items():
            if not isinstance(value, str) or not _PIN_RE.fullmatch(value):
                raise ProviderError(
                    f"[tool.sane.secrets] {key} = {value!r} in {candidate}: "
                    'pin an exact version, e.g. "0.1.0"'
                )
            pins[key] = value
        return pins, candidate
    return {}, None


def search_path(root: Path, environ: dict[str, str]) -> list[str]:
    """Where plugins are looked for, in order."""
    paths: list[str] = []
    paths += [p for p in environ.get("SANE_SECRETS_PATH", "").split(os.pathsep) if p]
    paths.append(str(root / ".sane" / "secrets"))
    for venv in (root / ".venv", root / "backend" / ".venv"):
        paths += sorted(str(p) for p in venv.glob("lib/python3*/site-packages"))
        paths += [str(p) for p in (venv / "Lib" / "site-packages",) if p.is_dir()]
    paths += [p for p in sys.path if p]
    seen: set[str] = set()
    return [p for p in paths if not (p in seen or seen.add(p))]


def _plugin_provider(name: str, root: Path, environ: dict[str, str]) -> Provider | None:
    pins, pyproject = _pyproject_pins(root)
    found = []
    for path in search_path(root, environ):
        if not Path(path).is_dir():
            continue
        for dist in importlib.metadata.distributions(path=[path]):
            for ep in dist.entry_points:
                if ep.group == ENTRY_POINT_GROUP and ep.name == name:
                    found.append((path, dist, ep))
    pin = pins.get(name)
    where = pyproject or root / "backend" / "pyproject.toml"
    if not found:
        if pin:
            raise ProviderError(
                f"SECRETS_PROVIDER={name} is pinned to {pin} in {where}, but no plugin "
                f"named {name} is installed. Install it, e.g. "
                f"python3 -m pip install --target .sane/secrets <its package>=={pin}"
            )
        return None
    if pin is None:
        raise ProviderError(
            f"the {name} secrets plugin is installed but not switched on. Pin it in "
            f'{where}:\n  [tool.sane.secrets]\n  {name} = "{found[0][1].version}"'
        )
    for path, dist, ep in found:
        if dist.version == pin:
            break
    else:
        versions = ", ".join(sorted({d.version for _, d, _ in found}))
        raise ProviderError(
            f"the {name} secrets plugin is pinned to {pin} in {where}, but installed is {versions}"
        )
    if path not in sys.path:
        sys.path.insert(0, path)
    try:
        target = ep.load()
    except Exception as exc:  # noqa: BLE001 - any failure, reported without its text
        raise ProviderError(
            f"the {name} secrets plugin failed to load ({exc.__class__.__name__})"
        ) from None
    impl = target() if isinstance(target, type) else target
    provider = Provider(impl, f"plugin {dist.metadata['Name']} {dist.version}")
    if provider.name != name:
        raise ProviderError(f"plugin {name} calls itself {provider.name!r}; names must match")
    return provider


def known_providers(root: Path, environ: dict[str, str]) -> list[str]:
    back = {v: k for k, v in ALIASES.items()}
    names = {back.get(p.stem, p.stem) for p in PROVIDERS_DIR.glob("*.py")}
    names |= set(_pyproject_pins(root)[0])
    return sorted(names)


def load_provider(name: str, root: Path | None = None, environ: dict[str, str] | None = None):
    root = root or PROVIDERS_DIR.parent.parent.parent
    environ = dict(os.environ) if environ is None else environ
    provider = _module_provider(name) or _plugin_provider(name, root, environ)
    if provider is None:
        known = ", ".join(known_providers(root, environ))
        raise ProviderError(f"unknown SECRETS_PROVIDER {name!r}; known: {known}")
    return provider


# --- the run --------------------------------------------------------------------------


def plan(root: Path, environ: dict[str, str]):
    """Return (provider, settings, keys still to fetch, values already given)."""
    template = parse(root / ".env.example")
    if not template:
        raise ProviderError(f"no {root / '.env.example'} to read the key list from")
    local = {e.key: e.value for e in parse(root / ".env")}

    settings: dict[str, str] = {}
    for e in template:
        if e.setting:
            settings[e.key] = environ.get(e.key) or local.get(e.key) or e.value
    settings.setdefault("SECRETS_PROVIDER", "env")
    settings["SECRETS_PROVIDER"] = settings["SECRETS_PROVIDER"] or "env"
    # For the provider only (relative paths); never passed to the command.
    settings[ROOT_SETTING] = str(root.resolve())

    provider = load_provider(settings["SECRETS_PROVIDER"], root, environ)
    # The provider's own settings (SOPS_FILE, BWS_PROJECT_ID ...) are settings
    # wherever they're written, never secrets to fetch.
    for key in provider.settings_keys:
        settings[key] = environ.get(key) or local.get(key) or settings.get(key, "")

    keys = [e for e in secrets(template) if e.key not in provider.settings_keys]
    # Anything already set (in the environment or in .env) is used as is.
    given = {e.key: environ.get(e.key) or local.get(e.key, "") for e in keys}
    given = {k: v for k, v in given.items() if v}
    return provider, settings, [e for e in keys if e.key not in given], given


def build(root: Path, command: list[str], environ: dict[str, str]):
    """Return (environment, command) to exec. Pure apart from the provider's lookups."""
    provider, settings, keys, given = plan(root, environ)
    extra, command = provider.launch(keys=keys, settings=settings, command=command)
    env = dict(environ)
    env.update({k: v for k, v in settings.items() if v and k != ROOT_SETTING})
    env.update(given)
    env.update(extra)
    return env, list(command)


def check(root: Path, environ: dict[str, str]) -> tuple[Provider, list[str]]:
    """Is the provider ready to start the app? Problems are secret-free lines."""
    provider, settings, keys, _ = plan(root, environ)
    return provider, provider.check(keys=keys, settings=settings)


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[2] == "--check":
        provider, problems = check(Path(argv[1]), dict(os.environ))
        supported = [m for m in OPTIONAL_MEMBERS if provider.supports(m)]
        disk = {True: "yes", False: "no", None: "unknown"}[provider.writes_to_disk]
        print(f"secrets: provider {provider.name} ({provider.origin})")
        print(f"secrets: plain text on disk: {disk}; also: {', '.join(supported) or 'none'}")
        if not provider.supports("check"):
            print("secrets: this provider has no check(); nothing more to report")
        for problem in problems:
            print(f"secrets: problem: {problem}", file=sys.stderr)
        print("secrets: ready" if not problems else f"secrets: {len(problems)} problem(s)")
        return 1 if problems else 0
    if len(argv) < 3 or "--" not in argv:
        print("usage: run.py <app root> -- <command> [args...]", file=sys.stderr)
        print("       run.py <app root> --check", file=sys.stderr)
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
