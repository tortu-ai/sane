"""The ``[tool.sane]`` manifest: model, discovery, load/validate, write.

This module is the CLI's only manifest writer. ``init`` calls it to write the
full manifest at scaffold time; ``set-hostname`` calls it to rewrite only
``production_hostname`` (never ``sane_core_version`` — that pin stays a human
edit + commit, FR-003); ``upgrade`` and ``doctor`` only read. Writes are
tomlkit round-trips so human comments and formatting elsewhere in
``pyproject.toml`` survive.

Constitution II: this path carries the 100% coverage floor.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError

from sane_cli.semver import SemVer

#: Exactly these five keys at v0.1.0 (data-model §1). Unknown keys are a
#: doctor WARN; missing/ill-typed required keys are a doctor FAIL.
MANIFEST_KEYS: tuple[str, ...] = (
    "sane_core_version",
    "app_prefix",
    "production_hostname",
    "sane_cli_version",
    "scaffolded_at",
)

#: Recognized nested sub-tables under ``[tool.sane]`` beyond the five scalar
#: v0.1.0 keys. These are not scaffold-contract fields (never a doctor FAIL) but
#: are known optional descriptors, so they must NOT be reported as unknown keys
#: (which would self-flag the block on the ``manifest-schema`` doctor check).
#: ``persistence`` carries the durable app-state descriptor (persistence
#: standard; see sane-core docs/PERSISTENCE.md).
MANIFEST_SUBTABLES: tuple[str, ...] = ("persistence",)

#: Old key names still accepted on read. Apps scaffolded before the sane-base ->
#: sane-cli rename carry ``sane_base_version``; it is read as ``sane_cli_version``
#: and is never reported as an unknown key. New scaffolds write only the new name.
LEGACY_KEYS: dict[str, str] = {"sane_base_version": "sane_cli_version"}


def normalize_legacy_keys(data: Mapping) -> dict:
    """Return *data* with legacy key names mapped to their current names.

    The current name wins when both are present; the legacy key is dropped.
    """
    normalized = {str(key): data[key] for key in data}
    for legacy, current in LEGACY_KEYS.items():
        if legacy in normalized:
            value = normalized.pop(legacy)
            normalized.setdefault(current, value)
    return normalized


PREFIX_RE = re.compile(r"^[a-z][a-z0-9]{1,19}$")
PREFIX_RULE = "lowercase ASCII letters and digits, starting with a letter, 2-20 characters"

_HOSTNAME_LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
HOSTNAME_RULE = (
    "a lowercase RFC-1123 hostname with at least two labels and no scheme, port, or path "
    "(e.g. myapp.example.com)"
)


def is_valid_prefix(value: object) -> bool:
    """True when *value* is a valid app prefix (``^[a-z][a-z0-9]{1,19}$``)."""
    return isinstance(value, str) and PREFIX_RE.match(value) is not None


def is_valid_hostname(value: object) -> bool:
    """True when *value* is a plausible RFC-1123 hostname with >= 2 labels."""
    if not isinstance(value, str) or not (1 <= len(value) <= 253):
        return False
    labels = value.split(".")
    if len(labels) < 2:
        return False
    return all(_HOSTNAME_LABEL_RE.match(label) is not None for label in labels)


def _is_valid_scaffolded_at(value: str) -> bool:
    """True for an ISO 8601 datetime that carries a UTC offset."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None


@dataclass(frozen=True)
class Manifest:
    """The five v0.1.0 manifest fields (ADR_S0002 §1, data-model §1)."""

    sane_core_version: str
    app_prefix: str
    production_hostname: str
    sane_cli_version: str
    scaffolded_at: str

    def to_dict(self) -> dict[str, str]:
        return {key: getattr(self, key) for key in MANIFEST_KEYS}


@dataclass(frozen=True)
class ManifestError:
    """A single validation failure: field + problem + actionable remedy."""

    field: str
    problem: str
    remedy: str

    def __str__(self) -> str:
        return f"{self.field}: {self.problem} ({self.remedy})"


@dataclass(frozen=True)
class DiscoveredApp:
    """A located Sane app: its root directory and the manifest-bearing pyproject."""

    app_root: Path
    pyproject_path: Path


def _read_sane_table(pyproject_path: Path) -> Mapping | None:
    """Return the ``[tool.sane]`` mapping in *pyproject_path*, else None.

    Unreadable or unparseable files yield None — discovery treats them as
    "no manifest here"; load() reports the precise problem.
    """
    try:
        document = tomlkit.parse(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, TOMLKitError, UnicodeDecodeError):
        return None
    tool = document.get("tool")
    if not isinstance(tool, Mapping):
        return None
    sane = tool.get("sane")
    if not isinstance(sane, Mapping):
        return None
    return sane


def table_exists(pyproject_path: Path) -> bool:
    """True when *pyproject_path* is readable TOML containing a ``[tool.sane]`` table."""
    return _read_sane_table(pyproject_path) is not None


def discover(start: Path) -> DiscoveredApp | None:
    """Walk upward from *start* to the first directory holding a Sane manifest.

    The app root is the first directory containing ``backend/pyproject.toml``
    with a ``[tool.sane]`` table — or ``pyproject.toml`` with the table at the
    same level, tolerating invocation from inside ``backend/`` (FR-005).
    """
    current = start.resolve()
    for directory in (current, *current.parents):
        backend_pyproject = directory / "backend" / "pyproject.toml"
        if table_exists(backend_pyproject):
            return DiscoveredApp(app_root=directory, pyproject_path=backend_pyproject)
        local_pyproject = directory / "pyproject.toml"
        if table_exists(local_pyproject):
            root = directory.parent if directory.name == "backend" else directory
            return DiscoveredApp(app_root=root, pyproject_path=local_pyproject)
    return None


def validate(data: Mapping) -> list[ManifestError]:
    """Validate the five required fields; one ManifestError per violation."""
    data = normalize_legacy_keys(data)
    errors: list[ManifestError] = []
    checks = {
        "sane_core_version": (SemVer.is_valid, "must be a strict SemVer 2.0.0 version"),
        "app_prefix": (is_valid_prefix, f"must match {PREFIX_RULE}"),
        "production_hostname": (is_valid_hostname, f"must be {HOSTNAME_RULE}"),
        "sane_cli_version": (SemVer.is_valid, "must be a strict SemVer 2.0.0 version"),
        "scaffolded_at": (_is_valid_scaffolded_at, "must be an ISO 8601 datetime with offset"),
    }
    for key in MANIFEST_KEYS:
        rule_fn, rule_text = checks[key]
        if key not in data:
            errors.append(
                ManifestError(
                    field=key,
                    problem="required key is missing",
                    remedy=f"add '{key}' to [tool.sane] in backend/pyproject.toml",
                )
            )
        elif not isinstance(data[key], str):
            errors.append(
                ManifestError(
                    field=key,
                    problem=f"must be a string, got {type(data[key]).__name__}",
                    remedy=f"set '{key}' to a string value ({rule_text})",
                )
            )
        elif not rule_fn(data[key]):
            errors.append(
                ManifestError(
                    field=key,
                    problem=f"value {data[key]!r} is invalid: {rule_text}",
                    remedy=f"fix '{key}' in [tool.sane]",
                )
            )
    return errors


def unknown_keys(data: Mapping) -> list[str]:
    """Keys under ``[tool.sane]`` beyond the five v0.1.0 fields (doctor WARN).

    Recognized optional sub-tables (``MANIFEST_SUBTABLES`` — e.g. the
    ``persistence`` descriptor) are NOT unknown: they are known additions and
    must not self-flag the ``manifest-schema`` check.
    """
    return [
        key
        for key in data
        if key not in MANIFEST_KEYS and key not in MANIFEST_SUBTABLES and key not in LEGACY_KEYS
    ]


@dataclass(frozen=True)
class PersistenceDescriptor:
    """The ``[tool.sane.persistence]`` sub-table (persistence standard).

    All fields are optional at read time — the durability doctor check WARNs
    (never FAILs) when the descriptor is absent or incomplete. ``mode`` is one
    of ``durable-volume`` | ``managed-db`` | ``ephemeral``; ``mount`` is the
    absolute in-container mount of the named volume; ``url_env`` names the
    environment variable that carries the database URL.
    """

    mode: str | None
    mount: str | None
    url_env: str | None


def _opt_str(value: object) -> str | None:
    """Return *value* as a str when it is a string, else None."""
    return value if isinstance(value, str) else None


def read_persistence(pyproject_path: Path) -> PersistenceDescriptor | None:
    """Return the ``[tool.sane.persistence]`` descriptor, or None when absent.

    Reads off :func:`_read_sane_table`; an unreadable file, a missing
    ``[tool.sane]`` table, or a missing/ill-typed ``persistence`` sub-table all
    yield None (the caller treats that as "durability unverified").
    """
    sane = _read_sane_table(pyproject_path)
    if sane is None:
        return None
    persistence = sane.get("persistence")
    if not isinstance(persistence, Mapping):
        return None
    return PersistenceDescriptor(
        mode=_opt_str(persistence.get("mode")),
        mount=_opt_str(persistence.get("mount")),
        url_env=_opt_str(persistence.get("url_env")),
    )


def load(pyproject_path: Path) -> tuple[Manifest | None, list[ManifestError], list[str]]:
    """Load and validate the manifest at *pyproject_path*.

    Returns ``(manifest, errors, unknown_keys)``; ``manifest`` is None
    whenever ``errors`` is non-empty.
    """
    try:
        document = tomlkit.parse(pyproject_path.read_text(encoding="utf-8"))
    except OSError as exc:
        problem = ManifestError(
            field="[tool.sane]",
            problem=f"cannot read {pyproject_path}: {exc.__class__.__name__}",
            remedy="ensure the file exists and is readable",
        )
        return None, [problem], []
    except (TOMLKitError, UnicodeDecodeError) as exc:
        problem = ManifestError(
            field="[tool.sane]",
            problem=f"{pyproject_path} is not parseable TOML: {exc}",
            remedy="fix the TOML syntax in the file",
        )
        return None, [problem], []

    tool = document.get("tool")
    sane = tool.get("sane") if isinstance(tool, Mapping) else None
    if not isinstance(sane, Mapping):
        problem = ManifestError(
            field="[tool.sane]",
            problem=f"no [tool.sane] table found in {pyproject_path}",
            remedy="scaffolded apps carry it in backend/pyproject.toml; re-check the app root",
        )
        return None, [problem], []

    raw = {str(key): sane[key] for key in sane}
    extras = unknown_keys(raw)
    data = normalize_legacy_keys(raw)
    errors = validate(data)
    if errors:
        return None, errors, extras
    manifest = Manifest(**{key: str(data[key]) for key in MANIFEST_KEYS})
    return manifest, [], extras


def write(pyproject_path: Path, manifest: Manifest) -> None:
    """Write ``[tool.sane]`` into *pyproject_path*, preserving everything else.

    tomlkit round-trip: comments and formatting in the rest of the document
    are untouched. Creates the file when absent. ``init`` is the only caller
    in the CLI (data-model §1).
    """
    if pyproject_path.exists():
        document = tomlkit.parse(pyproject_path.read_text(encoding="utf-8"))
    else:
        document = tomlkit.document()

    if "tool" not in document or not isinstance(document["tool"], Mapping):
        document["tool"] = tomlkit.table(is_super_table=True)
    # Update the five scalar keys in place: replacing the whole table would wipe
    # every other key and sub-table under it ([tool.sane.persistence],
    # [tool.sane.plugins], ...).
    sane_table = document["tool"].get("sane")  # type: ignore[union-attr]
    if not isinstance(sane_table, Mapping):
        sane_table = tomlkit.table()
        document["tool"]["sane"] = sane_table  # type: ignore[index]
    for legacy in LEGACY_KEYS:
        if legacy in sane_table:
            del sane_table[legacy]  # superseded by the current name written below
    for key, value in manifest.to_dict().items():
        sane_table[key] = value

    pyproject_path.parent.mkdir(parents=True, exist_ok=True)
    pyproject_path.write_text(tomlkit.dumps(document), encoding="utf-8")
