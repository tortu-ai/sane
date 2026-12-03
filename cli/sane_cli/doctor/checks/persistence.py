"""persistence-durable: app state persists to a durable, container-external home.

The persistence standard (sane-core ``docs/PERSISTENCE.md``) requires app state
to live on a durable location that outlives the container. The dev-tier
canonical is SQLite on a *named volume* mounted at an absolute path, with an
absolute ``DATABASE_URL``. In-container (relative) storage is non-conformant.

This check reads the ``[tool.sane.persistence]`` descriptor (mode / mount /
url_env) and the dev compose (``deploy/docker-compose.dev.yml``) as its oracle.
It is WARN-only — it never FAILs (mirrors ``dev-server``'s cert WARN): a
durability gap is a loud notice with a remedy, not a hard doctor failure.
"""

from __future__ import annotations

import re
from pathlib import Path

from sane_cli.doctor.registry import CheckContext, CheckResult, Status
from sane_cli.manifest import read_persistence

DEV_COMPOSE_RELPATH = ("deploy", "docker-compose.dev.yml")

# A service volume mount `- <name>:/<mount>[:opts]`. The name must start with a
# letter/underscore (excludes bind mounts `./x:/y` and quoted `"8000:8000"`
# ports); the mount path is absolute (starts with `/`).
_MOUNT_RE = re.compile(r"^\s*-\s*([A-Za-z_][\w.-]*):(/[^\s:]+)")


def _read_dev_compose(app_root: Path) -> str | None:
    """Return the dev compose text, or None when it is absent/unreadable."""
    path = app_root.joinpath(*DEV_COMPOSE_RELPATH)
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _resolve_url(compose_text: str, url_env: str) -> str | None:
    """Resolve the value assigned to *url_env* in the compose environment.

    Handles both compose environment forms: list (``- NAME=value``) and map
    (``NAME: value``). Returns the (unquoted) value, or None when not present.
    """
    for raw in compose_text.splitlines():
        line = raw.strip()
        if line.startswith("- "):
            line = line[2:].strip()
        if line.startswith(f"{url_env}="):
            return line[len(url_env) + 1 :].strip().strip("'\"")
        if line.startswith(f"{url_env}:"):
            return line[len(url_env) + 1 :].strip().strip("'\"")
    return None


def _top_level_volume_names(compose_text: str) -> set[str]:
    """Collect the names declared under a top-level ``volumes:`` block."""
    names: set[str] = set()
    lines = compose_text.splitlines()
    i, n = 0, len(lines)
    while i < n:
        if lines[i].rstrip() == "volumes:" and not lines[i][:1].isspace():
            i += 1
            child_indent: int | None = None
            while i < n:
                line = lines[i]
                if line.strip() == "":
                    i += 1
                    continue
                indent = len(line) - len(line.lstrip())
                if indent == 0:
                    break
                if child_indent is None:
                    child_indent = indent
                if indent == child_indent and line.rstrip().endswith(":"):
                    names.add(line.strip().rstrip(":").strip())
                i += 1
            continue
        i += 1
    return names


def _has_named_volume_mount(compose_text: str, mount: str) -> bool:
    """True when a declared named volume is mounted at *mount* by a service."""
    declared = _top_level_volume_names(compose_text)
    if not declared:
        return False
    target = mount.rstrip("/") or "/"
    for raw in compose_text.splitlines():
        match = _MOUNT_RE.match(raw)
        if match is None:
            continue
        name, path = match.group(1), match.group(2).rstrip("/") or "/"
        if path == target and name in declared:
            return True
    return False


def _sqlite_path_kind(url: str) -> str | None:
    """Classify a sqlite URL's path as ``absolute`` | ``relative``; None if not sqlite.

    SQLAlchemy sqlite URLs use three slashes for a relative path
    (``sqlite:///rel.db``) and four for an absolute one
    (``sqlite:////data/app.db``).
    """
    if not url.lower().startswith("sqlite"):
        return None
    marker = ":///"
    idx = url.find(marker)
    if idx == -1:
        return "relative"
    rest = url[idx + len(marker) :]
    return "absolute" if rest.startswith("/") else "relative"


def _sqlite_abs_path(url: str) -> str | None:
    """The absolute filesystem path a four-slash sqlite URL points at, else None."""
    if _sqlite_path_kind(url) != "absolute":
        return None
    rest = url[url.find(":///") + len(":///") :]
    return rest  # e.g. '/data/demo.db'


def persistence_durable(ctx: CheckContext) -> CheckResult:
    """WARN unless app state has a durable, container-external home (never FAIL)."""
    desc = read_persistence(ctx.pyproject_path)
    if desc is None:
        return CheckResult(
            Status.WARN,
            "no [tool.sane.persistence] descriptor — app-state durability is unverified",
            remedy="add a [tool.sane.persistence] block (mode/mount/url_env); see "
            "sane-core docs/PERSISTENCE.md",
        )

    mode = (desc.mode or "durable-volume").strip()
    mount = (desc.mount or "/data").strip()
    url_env = (desc.url_env or "DATABASE_URL").strip()

    if mode == "ephemeral":
        return CheckResult(
            Status.WARN,
            "persistence mode is 'ephemeral' — app state is NOT durable "
            "(explicit non-conformant opt-out)",
            remedy=f"switch mode to 'durable-volume' and mount a named volume at {mount}",
        )

    compose_text = _read_dev_compose(ctx.app_root)
    url = _resolve_url(compose_text, url_env) if compose_text is not None else None

    # A relative sqlite path lives inside the container and is lost on rebuild.
    if url is not None and _sqlite_path_kind(url) == "relative":
        return CheckResult(
            Status.WARN,
            f"{url_env} is a relative sqlite path ({url}) — the database lives inside the "
            "container and is lost on rebuild",
            remedy=f"use an absolute path under {mount} backed by a named volume: "
            f"sqlite+aiosqlite:///{mount}/<app>.db",
        )

    if mode == "managed-db":
        if url is not None and _sqlite_path_kind(url) is None:
            return CheckResult(
                Status.OK,
                f"mode 'managed-db' with a non-file {url_env} — app state is external and durable",
            )
        return CheckResult(
            Status.WARN,
            f"mode 'managed-db' but {url_env} still looks file-based ({url or 'unset'})",
            remedy=f"point {url_env} at the managed database (e.g. postgresql+asyncpg://...)",
        )

    # mode == 'durable-volume' (dev-tier canonical): need an absolute URL under
    # the declared mount AND a named-volume mount at that mount point.
    has_volume = compose_text is not None and _has_named_volume_mount(compose_text, mount)
    if not has_volume:
        where = "deploy/docker-compose.dev.yml" if compose_text is not None else "(no dev compose)"
        return CheckResult(
            Status.WARN,
            f"{where} has no named-volume mount at {mount} — app state is ephemeral in-container",
            remedy=f"declare a top-level named volume and mount it at {mount} in "
            "deploy/docker-compose.dev.yml",
        )

    abs_path = _sqlite_abs_path(url) if url is not None else None
    mount_bare = mount.rstrip("/")
    under_mount = abs_path is not None and (
        abs_path == mount_bare or abs_path.startswith(mount_bare + "/")
    )
    if under_mount:
        return CheckResult(
            Status.OK,
            f"{url_env} is absolute under {mount} on a named volume — app state is durable",
        )
    if url is None:
        return CheckResult(
            Status.WARN,
            f"could not resolve {url_env} from deploy/docker-compose.dev.yml to confirm an "
            f"absolute path under {mount}",
            remedy=f"set {url_env} to an absolute sqlite path under {mount}",
        )
    return CheckResult(
        Status.WARN,
        f"{url_env} ({url}) is not an absolute path under the declared mount {mount}",
        remedy=f"point {url_env} at an absolute path under {mount}",
    )
