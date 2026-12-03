"""First-class migration: MOVE an existing non-sane app into the sane layout and
REWIRE it to inherit the substrate (``create_sane_app``).

This is the path CareerForge rides in W3, so it is NOT greenfield-with-extra-
steps. Greenfield renders a fresh tree; migration takes a real app living in a
legacy layout — ``websites/<sub>/poc/{backend,frontend}`` — and:

1. MOVES ``poc/{backend,frontend,...}`` into the sane layout
   ``websites/<sub>/sane/{backend,frontend,...}`` (git-mv-aware: history is
   preserved when the source is a git repo, filesystem move otherwise);
2. REWIRES the backend entry point to boot on sane-core via ``create_sane_app``
   (adopt-not-rebuild), backing up any legacy ``main`` it replaces;
3. STAMPS the ``[tool.sane]`` manifest into ``backend/pyproject.toml`` so the
   migrated app is a discoverable sane app inheriting the pinned substrate;
4. PRESERVES any pre-existing legacy ``.specify/`` under ``.specify.legacy/`` so
   the single canonical baseline invariant (spec-kit merge rule #2) holds.

The result is a real app moved + wired to the substrate, ready for register ->
conform -> closing-step exactly like greenfield.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sane_cli.boot.carryover import CarryoverPlan, discover, render_carryover_block
from sane_cli.boot.entrypoint import (
    Entrypoint,
    references_create_sane_app,
    resolve_entrypoint,
)
from sane_cli.commands.init import resolve_scaffold_target
from sane_cli.errors import MigrationSourceMissingError

# Sane-native subsystems the substrate already provides (sane_core.*). A migrated
# app carrying its OWN copy of one of these is flagged not-yet-swapped for the
# legacy-parity sweep. Deterministic directory-presence heuristic — a review
# seam, not a verdict.
SANE_NATIVE_SUBSYSTEMS: tuple[str, ...] = (
    "auth",
    "tenancy",
    "personas",
    "persona",
    "connections",
    "registry",
    "plugins",
    "themes",
    "workspace",
)

# Sane-conventional on-disk home for the durable legacy-surface manifest (A2).
LEGACY_MANIFEST_RELPATH = "docs/planning/migration-legacy.json"

# Directories moved wholesale from the legacy app root into the sane layout.
MIGRATABLE_SUBDIRS = ("backend", "frontend", "config", "deploy", "docs", "charter", "alembic")

Mover = Callable[[Path, Path], None]


def git_aware_move(src: Path, dst: Path) -> None:
    """``git mv`` when *src* is tracked in a repo (history preserved); else move."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    repo = src.parent
    try:
        inside = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
        )
        if inside.returncode == 0 and inside.stdout.strip() == "true":
            moved = subprocess.run(
                ["git", "-C", str(repo), "mv", str(src), str(dst)],
                capture_output=True,
                text=True,
            )
            if moved.returncode == 0:
                return
    except (OSError, subprocess.SubprocessError):
        pass
    shutil.move(str(src), str(dst))


# The substrate import line for the migrated app. Assembled from parts so this
# CLI source never contains a literal top-level ``from sane_core`` import — the
# string below is rendered INTO the migrated app, it is not imported here
# (Constitution VI: the CLI never imports the substrate; guarded by test).
_SUBSTRATE_IMPORT = "from " + "sane_core.main import create_sane_app"

# The adopt shim written when a migrated backend has no create_sane_app entry.
_ADOPT_MAIN = '''"""{app_name} — FastAPI application shell (migrated onto sane-core by sane boot).

Adopt, don\'t rebuild (ADR_S0001): this app boots on the sane-core substrate via
``create_sane_app``, inheriting auth, config, the data layer, the plugin host,
CORS, and lifespan. Its OWN routers are auto-carried from ``main_legacy.py``
(sane boot P1 auto-carry-over) and mounted through ``extra_routers``. Any
pre-migration entry point was preserved next to this file as ``main_legacy.py``.

Route collisions with sane-native surfaces (if any) are recorded in
``docs/planning/migration-legacy.json`` for review — never silently resolved.
"""

from __future__ import annotations

{substrate_import}
{carryover_block}
app = create_sane_app(
    title="{app_name}",
    description="{app_name} — a Sane app on the sane-core substrate (migrated).",
{extra_routers_line}    # Tenancy is opt-in (roadmap #533); flip to True when {app_name} adopts it.
    enable_tenancy=False,
)
'''

_MANIFEST_BLOCK = """
# ---------------------------------------------------------------------------
# Sane manifest (ADR_S0002 §1) — stamped by sane boot migration (#548).
# ---------------------------------------------------------------------------
[tool.sane]
sane_core_version = "{sane_core_version}"
app_prefix = "{app_prefix}"
production_hostname = "{production_hostname}"
sane_cli_version = "{sane_cli_version}"
scaffolded_at = "{scaffolded_at}"
"""

# Durable app-state persistence for an ADOPTED legacy app (persistence standard;
# see sane-core docs/PERSISTENCE.md). The wholesale ``deploy/`` move emits no
# compose/volume/DATABASE_URL, so the adopt path writes the dev-tier canonical:
# SQLite on the named volume ``<prefix>_db`` mounted at the absolute path /data,
# with an absolute DATABASE_URL.
_DEV_COMPOSE = """\
# {app_name} — development compose (durable app-state persistence).
#
# Persistence standard (sane-core docs/PERSISTENCE.md): app state MUST live on a
# durable, container-external location. Dev-tier canonical: SQLite on the named
# volume {app_prefix}_db mounted at the absolute path /data, with an absolute
# DATABASE_URL. Written by sane boot migration when adopting a legacy app.
services:
  backend:
    build:
      context: ../backend
    environment:
      - {env_prefix}_DATABASE_URL=sqlite+aiosqlite:////data/{app_prefix}.db
    ports:
      - "8000:8000"
    volumes:
      # Durable app state — the named volume survives container rebuilds.
      - {app_prefix}_db:/data
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

volumes:
  # Named volume — the durable home for {app_name}'s SQLite database.
  {app_prefix}_db:
    name: {app_prefix}_db
"""

_PERSISTENCE_BLOCK = """
# ---------------------------------------------------------------------------
# Durable app-state persistence descriptor (persistence standard; stamped by
# sane boot migration). See sane-core docs/PERSISTENCE.md.
# ---------------------------------------------------------------------------
[tool.sane.persistence]
mode = "durable-volume"
mount = "/data"
url_env = "{env_prefix}_DATABASE_URL"
"""


@dataclass
class MigrationPlan:
    """What the migration will move + where it lands."""

    source_root: Path
    target_root: Path
    moves: list[tuple[Path, Path]] = field(default_factory=list)


@dataclass
class MigrationResult:
    """Proof of what the migration actually did (asserted by the closing-step)."""

    target_root: Path
    moved: list[str]
    rewired: bool
    manifest_stamped: bool
    legacy_specify_preserved: bool
    # Durable app-state persistence emitted for the adopted app (persistence
    # standard) — the durable dev-compose + [tool.sane.persistence] descriptor.
    persistence_ensured: bool = False
    # Auto-carry-over (A1) + durable legacy-surface manifest (A2).
    carried_routers: list[str] = field(default_factory=list)
    route_collisions: list[dict] = field(default_factory=list)
    not_yet_swapped: list[str] = field(default_factory=list)
    manifest_path: Path | None = None
    # Entrypoint discovery (P1 fix): the real backend package + run command.
    entrypoint_package: str | None = None
    entrypoint_located: bool = False
    run_command: str | None = None


def plan_migration(source_root: Path, container_path: Path, slug: str = "sane") -> MigrationPlan:
    """Map legacy ``<source>/*`` into ``<container>/<slug>/*`` (sane layout).

    ``container_path`` is the deployment container (e.g. ``websites/prime``);
    ``resolve_scaffold_target`` gives the nested sane target
    (``websites/prime/sane``), converging with the greenfield placement rule.
    """
    if not source_root.is_dir():
        raise MigrationSourceMissingError(source_root)
    target_root = resolve_scaffold_target(container_path, slug)
    moves: list[tuple[Path, Path]] = []
    for child in sorted(source_root.iterdir()):
        if child.name == ".git":
            continue
        moves.append((child, target_root / child.name))
    return MigrationPlan(source_root=source_root, target_root=target_root, moves=moves)


@dataclass
class RewireResult:
    """What ``_rewire_backend`` did — carries the located entrypoint (or None)."""

    rewired: bool
    plan: CarryoverPlan
    entrypoint: Entrypoint | None
    run_command: str | None


def _rewire_backend(target_root: Path, ctx: dict) -> RewireResult:
    """Discover the backend entrypoint, then boot it via ``create_sane_app`` and
    auto-carry the migrated app's own routers (Fable ruling ① + P1 fix).

    The entrypoint is NOT assumed to be ``backend/app/main.py`` — it is resolved
    from the app's pyproject (``app_prefix`` / hatch packages / scripts) with a
    FastAPI-defining scan fallback, so a named-package app (``backend/cf/main.py``)
    is handled. The legacy entry module is preserved as ``main_legacy.py`` IN ITS
    OWN PACKAGE DIR, discovered for routers, and the adopt shim is written back at
    that same path (run as ``uvicorn <package>.main:app``).

    Fails closed (FIX 2): if no entrypoint can be located, NO orphan shim is
    written — ``entrypoint`` is None and the caller records a blocking gap.
    """
    backend = target_root / "backend"
    entrypoint = resolve_entrypoint(backend, app_prefix=ctx.get("app_prefix"))
    if entrypoint is None:
        return RewireResult(rewired=False, plan=CarryoverPlan(), entrypoint=None, run_command=None)

    main = entrypoint.main_path
    if references_create_sane_app(main.read_text(encoding="utf-8")):
        # Already adopts the substrate — leave it (not a failure, nothing carried).
        # AST-detected (P1 fix): a `create_sane_app` in a comment/docstring/string
        # literal no longer false-greens into a silent skip of the rewire.
        return RewireResult(
            rewired=False,
            plan=CarryoverPlan(),
            entrypoint=entrypoint,
            run_command=entrypoint.run_command,
        )

    legacy_source = main.read_text(encoding="utf-8")
    (entrypoint.package_dir / "main_legacy.py").write_text(legacy_source, encoding="utf-8")
    # Discover routers from the preserved legacy main. The shim imports each
    # router's OWN source module (never main_legacy), so nothing here runs the
    # legacy app's module-level side effects.
    plan = discover(legacy_source)

    carryover_block = render_carryover_block(plan)
    extra_routers_line = "    extra_routers=[_carry],\n" if plan.has_routers else ""
    main.write_text(
        _ADOPT_MAIN.format(
            app_name=ctx["app_name"],
            substrate_import=_SUBSTRATE_IMPORT,
            carryover_block=("\n" + carryover_block) if carryover_block else "",
            extra_routers_line=extra_routers_line,
        ),
        encoding="utf-8",
    )
    return RewireResult(
        rewired=True, plan=plan, entrypoint=entrypoint, run_command=entrypoint.run_command
    )


def _detect_not_yet_swapped(package_dir: Path | None) -> list[str]:
    """Ad-hoc subsystems the migrated app still carries alongside ``sane_core.*``.

    Deterministic directory-presence heuristic: any top-level package under the
    app's ENTRYPOINT package dir whose name matches a sane-native subsystem the
    substrate already provides is a parity candidate. A review seam for the
    legacy-parity sweep — presence, not a verdict.
    """
    if package_dir is None or not package_dir.is_dir():
        return []
    found: list[str] = []
    for name in SANE_NATIVE_SUBSYSTEMS:
        sub = package_dir / name
        if sub.is_dir() and (sub / "__init__.py").exists():
            found.append(name)
    return sorted(found)


def _write_legacy_manifest(
    target_root: Path,
    ctx: dict,
    *,
    moved: list[str],
    rewired: bool,
    manifest_stamped: bool,
    legacy_specify_preserved: bool,
    plan: CarryoverPlan,
    not_yet_swapped: list[str],
    complete: bool,
    entrypoint: Entrypoint | None,
    run_command: str | None,
) -> Path:
    """Persist the durable legacy-surface manifest to disk (Fable ruling, A2).

    The deterministic input the legacy-parity eval-check reads + the migration
    audit trail. Records the discovered entrypoint package (or its absence — a
    blocking gap), everything moved, the preserved legacy surfaces, ad-hoc
    subsystems flagged not-yet-swapped, the auto-carried routers + collisions,
    the surfaced gaps, and a ``complete`` flag the sweep fails closed on.
    """
    legacy_main_rel: str | None = None
    if entrypoint is not None:
        legacy_main_file = entrypoint.package_dir / "main_legacy.py"
        if legacy_main_file.is_file():
            legacy_main_rel = legacy_main_file.relative_to(target_root).as_posix()

    manifest = {
        "schema": "sane boot/migration-legacy",
        "version": 3,
        "complete": complete,
        "app": ctx["app_name"],
        "generated_at": ctx["scaffolded_at"],
        "target_root": str(target_root),
        "moved": moved,
        "rewired": rewired,
        "manifest_stamped": manifest_stamped,
        "app_identified": plan.app_identified,
        "entrypoint_located": entrypoint is not None,
        "entrypoint_package": entrypoint.package if entrypoint is not None else None,
        "run_command": run_command,
        "legacy_surfaces": {
            "main_legacy": legacy_main_rel,
            "specify_legacy": ".specify.legacy/" if legacy_specify_preserved else None,
            "not_yet_swapped": not_yet_swapped,
        },
        "carried_routers": [
            {
                "ref": r.ref,
                "prefix": r.prefix,
                "kwargs": r.include_kwargs,
                "imports": r.imports,
                "loop_over": r.loop_over,
            }
            for r in plan.routers
        ],
        "route_collisions": [{"path": c.path, "source": c.source} for c in plan.collisions],
        "collision_unverifiable": plan.collision_unverifiable,
        "uncarried_targets": [{"ref": u.ref, "reason": u.reason} for u in plan.uncarried],
        "direct_app_routes": plan.direct_app_routes,
        "app_middleware": [{"ref": m.ref, "detail": m.detail} for m in plan.app_middleware],
    }
    dest = target_root / LEGACY_MANIFEST_RELPATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return dest


def _stamp_manifest(target_root: Path, ctx: dict) -> bool:
    """Append the ``[tool.sane]`` manifest to backend pyproject if absent."""
    backend = target_root / "backend"
    backend.mkdir(parents=True, exist_ok=True)
    pyproject = backend / "pyproject.toml"
    existing = pyproject.read_text(encoding="utf-8") if pyproject.is_file() else ""
    if "[tool.sane]" in existing:
        return False
    if not existing:
        existing = f'[project]\nname = "{ctx["app_prefix"]}-backend"\nversion = "0.1.0"\n'
    pyproject.write_text(existing + _MANIFEST_BLOCK.format(**ctx), encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
# Compose merge-or-guard (the scribe precondition). A REAL legacy adopt (e.g.
# Orca's multi-service "scribe" backend) already carries its own dev compose;
# writing _DEV_COMPOSE wholesale would clobber its services. So when a compose
# exists we INJECT the durable pieces via careful text manipulation, preserving
# every existing service/key — consistent with how doctor/checks/persistence.py
# parses compose by text scan (no PyYAML/ruamel; Constitution V forbids a new
# dep without an ADR). Greenfield/no-compose still lays the fresh durable file.
# ---------------------------------------------------------------------------


def _line_indent(line: str) -> int:
    """Leading-space count (compose uses spaces, never tabs)."""
    return len(line) - len(line.lstrip(" "))


def _top_key_index(lines: list[str], key: str) -> int:
    """Index of a top-level ``key:`` mapping (indent 0), or -1."""
    for i, line in enumerate(lines):
        if _line_indent(line) == 0 and line.strip() == f"{key}:":
            return i
    return -1


def _body_range(lines: list[str], header_idx: int) -> tuple[int, int]:
    """The block owned by ``lines[header_idx]``: [start, end) of its indented
    body, with trailing blank lines excluded (``end`` is the insertion point)."""
    header_indent = _line_indent(lines[header_idx])
    start = header_idx + 1
    end = start
    k = start
    while k < len(lines):
        line = lines[k]
        if line.strip() == "":
            k += 1
            continue
        if _line_indent(line) <= header_indent:
            break
        k += 1
        end = k
    return start, end


def _child_indent(lines: list[str], start: int, end: int, header_indent: int, default: int) -> int:
    """Indent of the first real child line in ``lines[start:end]`` (else default)."""
    for k in range(start, end):
        s = lines[k]
        if s.strip() == "" or s.lstrip().startswith("#"):
            continue
        if _line_indent(s) > header_indent:
            return _line_indent(s)
    return default


def _find_child_key(lines: list[str], header_idx: int, name: str) -> int:
    """Index of the ``name:`` child key directly under ``lines[header_idx]``, or -1."""
    header_indent = _line_indent(lines[header_idx])
    start, end = _body_range(lines, header_idx)
    cind = _child_indent(lines, start, end, header_indent, header_indent + 2)
    for k in range(start, end):
        s = lines[k]
        if s.strip() == "" or s.lstrip().startswith("#"):
            continue
        if _line_indent(s) == cind:
            stripped = s.strip()
            if stripped == f"{name}:" or stripped.startswith(f"{name}:"):
                return k
    return -1


def _ensure_backend_env_url(text: str, *, url_env: str, database_url: str) -> str:
    """Ensure the ``backend`` service carries an absolute ``url_env=database_url``,
    updating a relative/other value if present; guard (no-op) if no backend."""
    lines = text.split("\n")
    services = _top_key_index(lines, "services")
    if services == -1:
        return text
    backend = _find_child_key(lines, services, "backend")
    if backend == -1:
        return text
    b_indent = _line_indent(lines[backend])
    b_start, b_end = _body_range(lines, backend)
    body_indent = _child_indent(lines, b_start, b_end, b_indent, b_indent + 2)

    env = _find_child_key(lines, backend, "environment")
    if env == -1:
        insert = [
            f"{' ' * body_indent}environment:",
            f"{' ' * (body_indent + 2)}- {url_env}={database_url}",
        ]
        lines[b_end:b_end] = insert
        return "\n".join(lines)

    e_indent = _line_indent(lines[env])
    e_start, e_end = _body_range(lines, env)
    entry_indent = _child_indent(lines, e_start, e_end, e_indent, e_indent + 2)
    for k in range(e_start, e_end):
        stripped = lines[k].strip()
        is_list = stripped.startswith("- ")
        core = stripped[2:].strip() if is_list else stripped
        if core.startswith(f"{url_env}=") or core.startswith(f"{url_env}:"):
            sep = "=" if core.startswith(f"{url_env}=") else ":"
            current = core.split(sep, 1)[1].strip().strip("'\"")
            if current == database_url:
                return text  # already canonical — idempotent no-op
            prefix = "- " if is_list else ""
            pad = " " * _line_indent(lines[k])
            if sep == "=":
                lines[k] = f"{pad}{prefix}{url_env}={database_url}"
            else:
                lines[k] = f"{pad}{prefix}{url_env}: {database_url}"
            return "\n".join(lines)

    # Absent — append, matching the block's existing list/map form.
    list_form = True
    for k in range(e_start, e_end):
        st = lines[k].strip()
        if st and not st.startswith("#"):
            list_form = st.startswith("- ")
            break
    if list_form:
        entry = f"{' ' * entry_indent}- {url_env}={database_url}"
    else:
        entry = f"{' ' * entry_indent}{url_env}: {database_url}"
    lines[e_end:e_end] = [entry]
    return "\n".join(lines)


def _ensure_backend_volume_mount(text: str, *, volume_mount: str) -> str:
    """Ensure the ``backend`` service mounts ``- <volume_mount>``; guard if none."""
    lines = text.split("\n")
    services = _top_key_index(lines, "services")
    if services == -1:
        return text
    backend = _find_child_key(lines, services, "backend")
    if backend == -1:
        return text
    b_indent = _line_indent(lines[backend])
    b_start, b_end = _body_range(lines, backend)
    body_indent = _child_indent(lines, b_start, b_end, b_indent, b_indent + 2)

    vol = _find_child_key(lines, backend, "volumes")
    if vol == -1:
        insert = [
            f"{' ' * body_indent}volumes:",
            f"{' ' * (body_indent + 2)}- {volume_mount}",
        ]
        lines[b_end:b_end] = insert
        return "\n".join(lines)

    v_indent = _line_indent(lines[vol])
    v_start, v_end = _body_range(lines, vol)
    entry_indent = _child_indent(lines, v_start, v_end, v_indent, v_indent + 2)
    for k in range(v_start, v_end):
        if volume_mount in lines[k]:
            return text  # mount already present — idempotent no-op
    lines[v_end:v_end] = [f"{' ' * entry_indent}- {volume_mount}"]
    return "\n".join(lines)


def _ensure_top_level_volume(text: str, *, volume_name: str) -> str:
    """Ensure a top-level ``volumes:`` block declares the named ``volume_name``."""
    lines = text.split("\n")
    vol = _top_key_index(lines, "volumes")
    if vol == -1:
        while lines and lines[-1].strip() == "":
            lines.pop()
        lines.extend(["", "volumes:", f"  {volume_name}:", f"    name: {volume_name}", ""])
        return "\n".join(lines)

    v_indent = _line_indent(lines[vol])
    v_start, v_end = _body_range(lines, vol)
    cind = _child_indent(lines, v_start, v_end, v_indent, v_indent + 2)
    declared: set[str] = set()
    for k in range(v_start, v_end):
        s = lines[k]
        if s.strip() == "" or s.lstrip().startswith("#"):
            continue
        if _line_indent(s) == cind and s.rstrip().endswith(":"):
            declared.add(s.strip().rstrip(":").strip())
    if volume_name in declared:
        return text  # already declared — idempotent no-op
    insert = [f"{' ' * cind}{volume_name}:", f"{' ' * (cind + 2)}name: {volume_name}"]
    lines[v_end:v_end] = insert
    return "\n".join(lines)


def _merge_durable_compose(text: str, ctx: dict) -> str:
    """Inject the durable pieces into an EXISTING dev compose, preserving every
    service/key. Idempotent (running twice makes no further change)."""
    app_prefix = ctx["app_prefix"]
    env_prefix = ctx["env_prefix"]
    text = _ensure_backend_env_url(
        text,
        url_env=f"{env_prefix}_DATABASE_URL",
        database_url=f"sqlite+aiosqlite:////data/{app_prefix}.db",
    )
    text = _ensure_backend_volume_mount(text, volume_mount=f"{app_prefix}_db:/data")
    text = _ensure_top_level_volume(text, volume_name=f"{app_prefix}_db")
    return text


def _ensure_durable_persistence(target_root: Path, ctx: dict) -> bool:
    """Ensure the durable dev-compose + persistence descriptor for an adopted app.

    The adopt-legacy path moves ``deploy/`` wholesale and rewrites only
    ``main.py`` + the 5-key ``[tool.sane]`` — it emits NO compose/volume/
    DATABASE_URL, so a migrated app would default to ephemeral in-container
    storage. This step brings it up to the persistence standard:

    * NO dev compose exists → lay down the fresh durable compose (greenfield/
      no-compose path, unchanged behavior);
    * a dev compose ALREADY exists → MERGE the durable pieces in, PRESERVING
      every existing service/key (named volume ``<prefix>_db``, a
      ``- <prefix>_db:/data`` backend mount, and an absolute DATABASE_URL under
      the app's env-prefix var) — never clobbering the adopted app's services.

    Also stamps the ``[tool.sane.persistence]`` descriptor. Idempotent — a
    second run makes no further change. Returns True when it wrote anything.
    """
    wrote = False

    deploy = target_root / "deploy"
    compose = deploy / "docker-compose.dev.yml"
    if not compose.is_file():
        # Greenfield / no pre-existing compose: lay down the fresh durable file.
        deploy.mkdir(parents=True, exist_ok=True)
        compose.write_text(_DEV_COMPOSE.format(**ctx), encoding="utf-8")
        wrote = True
    else:
        # Real adopt with its own multi-service compose: merge, do not clobber.
        original = compose.read_text(encoding="utf-8")
        merged = _merge_durable_compose(original, ctx)
        if merged != original:
            compose.write_text(merged, encoding="utf-8")
            wrote = True

    backend = target_root / "backend"
    backend.mkdir(parents=True, exist_ok=True)
    pyproject = backend / "pyproject.toml"
    body = pyproject.read_text(encoding="utf-8") if pyproject.is_file() else ""
    if "[tool.sane.persistence]" not in body:
        pyproject.write_text(body + _PERSISTENCE_BLOCK.format(**ctx), encoding="utf-8")
        wrote = True

    return wrote


def _preserve_legacy_specify(target_root: Path) -> bool:
    """Move a carried-in ``.specify/`` to ``.specify.legacy/`` (merge rule #2)."""
    specify = target_root / ".specify"
    if not specify.exists():
        return False
    legacy = target_root / ".specify.legacy"
    if legacy.exists():
        shutil.rmtree(legacy, ignore_errors=True)
    shutil.move(str(specify), str(legacy))
    return True


def execute_migration(
    plan: MigrationPlan,
    ctx: dict,
    *,
    mover: Mover = git_aware_move,
) -> MigrationResult:
    """Perform the move + substrate rewiring; return proof of what happened.

    The legacy-surface manifest is written in a ``finally`` (#8): even a partial
    failure leaves the audit trail on disk, and the manifest's ``complete`` flag
    is True only when the whole migration finished — the sweep fails closed on an
    incomplete manifest.
    """
    plan.target_root.mkdir(parents=True, exist_ok=True)
    moved: list[str] = []
    rewired = False
    stamped = False
    legacy_specify = False
    not_yet_swapped: list[str] = []
    carryover = CarryoverPlan()
    entrypoint: Entrypoint | None = None
    run_command: str | None = None
    persistence_ensured = False
    completed = False
    manifest_path: Path | None = None
    try:
        for src, dst in plan.moves:
            if not src.exists():
                continue
            mover(src, dst)
            moved.append(src.name)
        legacy_specify = _preserve_legacy_specify(plan.target_root)
        rewire = _rewire_backend(plan.target_root, ctx)
        rewired, carryover, entrypoint, run_command = (
            rewire.rewired,
            rewire.plan,
            rewire.entrypoint,
            rewire.run_command,
        )
        stamped = _stamp_manifest(plan.target_root, ctx)
        persistence_ensured = _ensure_durable_persistence(plan.target_root, ctx)
        not_yet_swapped = _detect_not_yet_swapped(
            entrypoint.package_dir if entrypoint is not None else None
        )
        completed = True
    finally:
        try:
            manifest_path = _write_legacy_manifest(
                plan.target_root,
                ctx,
                moved=moved,
                rewired=rewired,
                manifest_stamped=stamped,
                legacy_specify_preserved=legacy_specify,
                plan=carryover,
                not_yet_swapped=not_yet_swapped,
                complete=completed,
                entrypoint=entrypoint,
                run_command=run_command,
            )
        except Exception:
            manifest_path = None
    return MigrationResult(
        target_root=plan.target_root,
        moved=moved,
        rewired=rewired,
        manifest_stamped=stamped,
        legacy_specify_preserved=legacy_specify,
        persistence_ensured=persistence_ensured,
        carried_routers=[r.label for r in carryover.routers],
        route_collisions=[{"path": c.path, "source": c.source} for c in carryover.collisions],
        not_yet_swapped=not_yet_swapped,
        manifest_path=manifest_path,
        entrypoint_package=entrypoint.package if entrypoint is not None else None,
        entrypoint_located=entrypoint is not None,
        run_command=run_command,
    )
