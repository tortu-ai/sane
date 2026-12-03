"""Strict Semantic Versioning 2.0.0 parse + compare (research R7).

The manifest pins and sane-core release tags are SemVer per ADR_S0001.
``packaging.version`` implements PEP 440 (which accepts/normalizes strings
SemVer rejects — and rejects ``1.0.0-alpha.1``), so a small internal parser
is used instead of a dependency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import total_ordering
from typing import Any

# The official semver.org 2.0.0 regex.
_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<build>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


@total_ordering
@dataclass(frozen=True)
class SemVer:
    """A parsed, comparable SemVer 2.0.0 version.

    Precedence follows the spec: build metadata is ignored; a prerelease
    sorts below the corresponding release; prerelease identifiers compare
    numerically when both numeric, else ASCII-lexically, numeric < alpha.
    """

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = field(default=(), compare=False)

    @classmethod
    def parse(cls, value: str) -> SemVer:
        """Parse a strict SemVer string; raise ValueError on anything else."""
        if not isinstance(value, str):
            raise ValueError(f"not a SemVer string: {value!r}")
        match = _SEMVER_RE.match(value)
        if match is None:
            raise ValueError(f"not a valid SemVer 2.0.0 version: {value!r}")
        prerelease = match["prerelease"]
        build = match["build"]
        return cls(
            major=int(match["major"]),
            minor=int(match["minor"]),
            patch=int(match["patch"]),
            prerelease=tuple(prerelease.split(".")) if prerelease else (),
            build=tuple(build.split(".")) if build else (),
        )

    @staticmethod
    def is_valid(value: object) -> bool:
        """True when *value* is a strict SemVer 2.0.0 string."""
        return isinstance(value, str) and _SEMVER_RE.match(value) is not None

    def _precedence_key(self) -> tuple[Any, ...]:
        # Release (no prerelease) sorts above any prerelease of the same core.
        if not self.prerelease:
            pre_key: tuple[Any, ...] = (1,)
        else:
            parts: list[tuple[int, Any]] = []
            for ident in self.prerelease:
                if ident.isdigit():
                    parts.append((0, int(ident)))  # numeric identifiers rank below alpha
                else:
                    parts.append((1, ident))
            pre_key = (0, tuple(parts))
        return (self.major, self.minor, self.patch, pre_key)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._precedence_key() == other._precedence_key()

    def __hash__(self) -> int:
        return hash(self._precedence_key())

    def __lt__(self, other: SemVer) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        a, b = self._precedence_key(), other._precedence_key()
        if a[:3] != b[:3]:
            return a[:3] < b[:3]
        a_pre, b_pre = a[3], b[3]
        if a_pre[0] != b_pre[0]:
            return a_pre[0] < b_pre[0]
        if a_pre[0] == 1:  # both releases, equal core
            return False
        # Both prereleases: element-wise; shorter list sorts first when prefix-equal.
        for ai, bi in zip(a_pre[1], b_pre[1], strict=False):
            if ai != bi:
                if ai[0] != bi[0]:
                    return ai[0] < bi[0]
                return ai[1] < bi[1]
        return len(a_pre[1]) < len(b_pre[1])

    def __str__(self) -> str:
        out = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            out += "-" + ".".join(self.prerelease)
        if self.build:
            out += "+" + ".".join(self.build)
        return out
