"""Sane secrets provider ``sops``: an encrypted file, opened with SOPS and age.

The app's keys live in one file, ``secrets.enc.env`` by default, encrypted
with SOPS (https://getsops.io, MPL-2.0). The key names stay readable and each
value is encrypted, so the file can be committed. The age private key that
opens it stays outside the repo, in SOPS's usual place or wherever
``SOPS_AGE_KEY_FILE`` points (``SOPS_AGE_KEY`` or ``SOPS_AGE_KEY_CMD`` also
work, as SOPS reads them itself).

When a command starts, the runner asks SOPS to decrypt the file into a pipe,
keeps only the keys ``.env.example`` lists, and hands them to the command in
its environment. No plain value touches the disk or a command line.

Settings, in ``.env`` or the environment:

    SOPS_FILE   the encrypted file, relative to the app root
                (default secrets.enc.env)

Standard library only, so the runner can load it under any python3.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

__version__ = "0.1.0"

DEFAULT_FILE = "secrets.enc.env"


def _sops_age_key_file(environ) -> Path:
    """Where SOPS looks for the age key when nothing overrides it."""
    if environ.get("SOPS_AGE_KEY_FILE"):
        return Path(environ["SOPS_AGE_KEY_FILE"]).expanduser()
    if environ.get("XDG_CONFIG_HOME"):
        return Path(environ["XDG_CONFIG_HOME"]) / "sops" / "age" / "keys.txt"
    home = Path(environ.get("HOME") or Path.home())
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "sops" / "age" / "keys.txt"
    if sys.platform == "win32":
        return Path(environ.get("APPDATA", home)) / "sops" / "age" / "keys.txt"
    return home / ".config" / "sops" / "age" / "keys.txt"


def _parse_dotenv(text: str) -> dict[str, str]:
    """KEY=value lines as SOPS writes them (no quoting, one per line)."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value
    return values


class SopsProvider:
    name = "sops"
    api = 1
    # Values are encrypted at rest; only names are readable in the file.
    writes_to_disk = False
    settings_keys = ("SOPS_FILE",)

    def __init__(self, *, which=shutil.which, run=subprocess.run, environ=None):
        self._which = which
        self._run = run
        self._environ = environ

    # --- helpers ---------------------------------------------------------------------

    @property
    def environ(self):
        return os.environ if self._environ is None else self._environ

    def path(self, settings) -> Path:
        name = settings.get("SOPS_FILE") or DEFAULT_FILE
        path = Path(name).expanduser()
        if not path.is_absolute():
            path = Path(settings.get("SECRETS_ROOT") or ".") / path
        return path

    def _names(self, path: Path) -> list[str]:
        """Key names in the encrypted file, read without decrypting it."""
        names = []
        for line in path.read_text(encoding="utf-8").splitlines():
            key = line.partition("=")[0].strip()
            if "=" in line and key and not key.startswith(("#", "sops_")):
                names.append(key)
        return names

    def _decrypt(self, path: Path) -> dict[str, str] | None:
        """All values, in memory; None if SOPS can't open the file."""
        done = self._run(
            ["sops", "decrypt", "--output-type", "dotenv", str(path)],
            capture_output=True,
            text=True,
            check=False,
            env=dict(self.environ),
        )
        if done.returncode != 0:
            return None
        return _parse_dotenv(done.stdout)

    # --- interface version 1 ---------------------------------------------------------

    def references(self, keys, settings):
        path = self.path(settings)
        return {e.key: f"{path}#{e.key}" for e in keys}

    def check(self, keys, settings):
        path = self.path(settings)
        root = Path(settings.get("SECRETS_ROOT") or ".").resolve()
        if not self._which("sops"):
            return ["the sops CLI isn't on PATH (https://getsops.io/docs/#download)"]
        if not path.is_file():
            return [f"no encrypted file at {path}; create it with: sops edit {path.name}"]
        text = path.read_text(encoding="utf-8", errors="replace")
        if "sops_version" not in text and '"sops"' not in text and "\nsops:" not in text:
            return [f"{path.name} isn't encrypted by SOPS; encrypt it before using it"]

        problems = []
        uses_age = "sops_age" in text or "age1" in text
        env = self.environ
        if uses_age and not (env.get("SOPS_AGE_KEY") or env.get("SOPS_AGE_KEY_CMD")):
            key_file = _sops_age_key_file(env)
            if not key_file.is_file():
                problems.append(f"no age key at {key_file}: set SOPS_AGE_KEY_FILE or restore it")
            else:
                if key_file.resolve().is_relative_to(root):
                    problems.append(
                        f"the age key {key_file} is inside the app folder; move it out "
                        "(anyone with the repo and that file can read every secret)"
                    )
                if os.name == "posix" and key_file.stat().st_mode & 0o077:
                    problems.append(f"the age key {key_file} is readable by others: chmod 600")

        names = set(self._names(path))
        missing = [e.key for e in keys if not e.optional and e.key not in names]
        if missing:
            problems.append(f"not in {path.name}: {', '.join(missing)}")
        if not problems and self._decrypt(path) is None:
            problems.append(
                f"sops couldn't decrypt {path.name}: is this machine's age key a recipient?"
            )
        return problems

    def launch(self, keys, settings, command):
        path = self.path(settings)
        if not self._which("sops"):
            raise SystemExit("secrets: SECRETS_PROVIDER=sops needs the sops CLI on PATH")
        if not path.is_file():
            raise SystemExit(f"secrets: SECRETS_PROVIDER=sops but there's no {path}")
        values = self._decrypt(path)
        if values is None:
            raise SystemExit(
                f"secrets: sops couldn't decrypt {path.name}; check the age key "
                "(scripts/with-secrets.sh --check)"
            )
        env = {e.key: values[e.key] for e in keys if values.get(e.key)}
        missing = [e.key for e in keys if not e.optional and e.key not in env]
        if missing:
            print(f"secrets: empty in {path.name}: {', '.join(missing)}", file=sys.stderr)
        return env, list(command)

    def resolve(self, refs, settings):
        values = self._decrypt(self.path(settings)) or {}
        return {key: values[key] for key in refs if key in values}

    def list(self, settings):
        path = self.path(settings)
        if not path.is_file():
            return []
        updated = path.stat().st_mtime
        return [{"name": name, "updated": updated} for name in self._names(path)]

    def store(self, name, value, settings):
        """Set one key; the value reaches sops on stdin, never as an argument."""
        path = self.path(settings)
        done = self._run(
            ["sops", "set", "--value-stdin", str(path), json.dumps([name])],
            input=json.dumps(value),
            capture_output=True,
            text=True,
            check=False,
            env=dict(self.environ),
        )
        if done.returncode != 0:
            raise RuntimeError(f"sops couldn't set {name} in {path.name}")
