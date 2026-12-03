"""Fleet registration (core step 3, open-question #1).

The live Bridge / tortu-MCP registry isn't reachable from a build/test context,
so ``~/.tortu/repos.toml`` — the on-disk fleet registry the service mirrors — is
the honest local source of truth this step writes. ``RegistryClient`` is a
protocol so a networked Bridge client (and, eventually, Helm) drops in unchanged.

The registry entry carries the ``repo_list`` schema fields the live registry
requires per repo: ``path``, ``push``, ``protected``, ``owner_agent``, ``tier``
(open-question #1 — derived defaults, overridable at interview).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from sane_cli.boot.request import BootRequest

DEFAULT_REPOS_TOML = Path("~/.tortu/repos.toml").expanduser()


@dataclass
class RepoEntry:
    """One ``[repos.<name>]`` block."""

    name: str
    path: str
    push: str = "hitl"
    owner_agent: str = "operator"
    tier: str = "app"
    protected: tuple[str, ...] = ("main",)

    @classmethod
    def from_request(cls, request: BootRequest) -> RepoEntry:
        return cls(
            name=request.repo_name,
            path=str(request.app_path),
            push=request.push,
            owner_agent=request.owner_agent,
            tier=request.tier or "app",
        )

    def to_toml_block(self) -> str:
        protected = ", ".join(f'"{b}"' for b in self.protected)
        return (
            f"\n[repos.{self.name}]\n"
            f'path        = "{self.path}"\n'
            f'owner_agent = "{self.owner_agent}"\n'
            f'tier        = "{self.tier}"\n'
            f'push        = "{self.push}"\n'
            f"protected   = [{protected}]\n"
            f"# registered by sane boot (#548)\n"
        )


class RegistryClient(Protocol):
    def register(self, entry: RepoEntry) -> None: ...

    def is_registered(self, name: str) -> bool: ...


class TomlRegistryClient:
    """Append/confirm ``[repos.<name>]`` in a ``repos.toml`` (path injectable)."""

    def __init__(self, toml_path: Path | str = DEFAULT_REPOS_TOML) -> None:
        self.toml_path = Path(toml_path).expanduser()

    def _load(self) -> dict:
        if not self.toml_path.exists():
            return {}
        try:
            return tomllib.loads(self.toml_path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, OSError):
            return {}

    def is_registered(self, name: str) -> bool:
        return name in self._load().get("repos", {})

    def register(self, entry: RepoEntry) -> None:
        """Append the entry block; idempotent (skip if already registered)."""
        if self.is_registered(entry.name):
            return
        self.toml_path.parent.mkdir(parents=True, exist_ok=True)
        with self.toml_path.open("a", encoding="utf-8") as fh:
            fh.write(entry.to_toml_block())
