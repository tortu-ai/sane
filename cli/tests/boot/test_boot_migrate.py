"""First-class MIGRATE path: a real legacy-layout app is MOVED into the sane
layout + REWIRED to inherit the substrate, then run through the closing-step.

This is the path CareerForge rides in W3 — the test drives a fake CF-shaped app
(websites/prime/poc/{backend,frontend}) all the way through boot().
"""

from __future__ import annotations

import pytest

from sane_cli.boot import interview as interview_mod
from sane_cli.boot import migrate as migrate_mod
from sane_cli.boot.orchestrator import boot
from sane_cli.errors import MigrationSourceMissingError

# ---------------------------------------------------------------------------
# Item 2 — substring→AST detection fix (the silent-skip P1). `create_sane_app`
# appearing ONLY in a comment / string literal must NOT count as "wired": it
# false-greened under substring matching (rewire silently skipped; boot-verify
# passed a bare shell). AST parsing counts only a real import/call NODE.
# ---------------------------------------------------------------------------

# create_sane_app present ONLY in a comment AND a string literal (never a node).
_COMMENT_STRING_MAIN = """\
# TODO: adopt create_sane_app() as the substrate entry point later.
from fastapi import FastAPI

NOTE = "create_sane_app() is how sane apps boot on the substrate"

app = FastAPI(title="orca legacy")
"""

# A genuine substrate adopt: a real import + call node.
_GENUINE_ADOPT_MAIN = """\
from sane_core.main import create_sane_app

app = create_sane_app(title="orca")
"""

_ORCA_MANIFEST_PYPROJECT = """\
[project]
name = "orca-backend"
version = "0.1.0"

[tool.hatch.build.targets.wheel]
packages = ["orca"]

[tool.sane]
sane_core_version = "1.0.0"
app_prefix = "orca"
production_hostname = "orca.example.com"
sane_cli_version = "1.0.0"
scaffolded_at = "2026-07-03T12:00:00+00:00"
"""


def _make_backend(target, main_src, *, pkg="orca"):
    """Build backend/<pkg>/main.py + a manifest pyproject; return target."""
    pkg_dir = target / "backend" / pkg
    pkg_dir.mkdir(parents=True)
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "main.py").write_text(main_src, encoding="utf-8")
    (target / "backend" / "pyproject.toml").write_text(_ORCA_MANIFEST_PYPROJECT, encoding="utf-8")
    return target


def test_references_create_sane_app_ignores_comment_and_string():
    from sane_cli.boot.entrypoint import references_create_sane_app

    # comment + string literal only → NOT wired.
    assert references_create_sane_app(_COMMENT_STRING_MAIN) is False
    # a genuine import + call node → wired.
    assert references_create_sane_app(_GENUINE_ADOPT_MAIN) is True


def test_rewire_backend_not_fooled_by_comment_string_occurrence(tmp_path):
    """The silent-skip P1: a comment/string mention of create_sane_app must NOT
    be read as 'already adopts' — the backend is genuinely rewired instead."""
    from sane_cli.boot.entrypoint import references_create_sane_app

    target = _make_backend(tmp_path / "sane", _COMMENT_STRING_MAIN)
    ctx = {"app_name": "orca", "app_prefix": "orca"}

    result = migrate_mod._rewire_backend(target, ctx)

    # NOT a silent skip — the app was actually rewired onto the substrate.
    assert result.rewired is True
    new_main = (target / "backend" / "orca" / "main.py").read_text()
    assert references_create_sane_app(new_main) is True
    # the legacy (non-substrate) main was preserved beside it.
    legacy = (target / "backend" / "orca" / "main_legacy.py").read_text()
    assert 'FastAPI(title="orca legacy")' in legacy


def test_rewire_backend_leaves_genuine_adopt_untouched(tmp_path):
    """A real import+call adopt is detected and left as-is (nothing carried)."""
    target = _make_backend(tmp_path / "sane", _GENUINE_ADOPT_MAIN)
    ctx = {"app_name": "orca", "app_prefix": "orca"}

    result = migrate_mod._rewire_backend(target, ctx)

    assert result.rewired is False
    # untouched: no legacy backup written, source preserved verbatim.
    assert not (target / "backend" / "orca" / "main_legacy.py").exists()
    assert (target / "backend" / "orca" / "main.py").read_text() == _GENUINE_ADOPT_MAIN


def test_boot_verify_rejects_comment_string_only_main(tmp_path):
    """boot-verify no longer false-greens a main that only mentions create_sane_app
    in a comment/string — it raises rather than passing a bare shell."""
    from sane_cli.boot.verify import boot_verify
    from sane_cli.errors import BootVerifyError

    target = _make_backend(tmp_path / "sane", _COMMENT_STRING_MAIN)
    with pytest.raises(BootVerifyError):
        boot_verify(target)


def test_boot_verify_accepts_genuine_adopt(tmp_path):
    """A real import+call adopt passes boot-verify (adopts_substrate True)."""
    from sane_cli.boot.verify import boot_verify

    target = _make_backend(tmp_path / "sane", _GENUINE_ADOPT_MAIN)
    report = boot_verify(target)
    assert report.adopts_substrate is True
    assert report.manifest_ok is True


def _migrate_request(container, legacy):
    return interview_mod.from_options(
        app_name="careerforge",
        app_path=str(container),
        prefix="cf",
        hostname="cf.example.com",
        placement="tortu-apps",
        owner_agent="fable",
        migrate_from=str(legacy),
    )


def test_migrate_moves_and_rewires_then_closes(tmp_path, boot_deps, make_legacy_app):
    container, legacy = make_legacy_app("careerforge")
    request = _migrate_request(container, legacy)

    report = boot(request, boot_deps)
    target = report.target

    # 1. MOVED: legacy poc/{backend,frontend} now live under the sane layout,
    #    and the legacy location is gone (a move, not a copy).
    assert target == container / "sane"
    assert (target / "backend" / "app" / "main.py").is_file()
    assert (target / "frontend" / "package.json").is_file()
    assert not (legacy / "backend").exists()

    # 2. REWIRED to the substrate: the entry point boots via create_sane_app,
    #    and the legacy non-substrate main was preserved beside it.
    main_text = (target / "backend" / "app" / "main.py").read_text()
    assert "create_sane_app" in main_text
    legacy_main = (target / "backend" / "app" / "main_legacy.py").read_text()
    assert "FastAPI(title='careerforge legacy')" in legacy_main

    # 3. STAMPED: the app is now a discoverable sane app (manifest present).
    pyproject = (target / "backend" / "pyproject.toml").read_text()
    assert "[tool.sane]" in pyproject
    assert 'app_prefix = "cf"' in pyproject

    # migration proof surfaced on the report.
    m = report.migration
    assert m is not None
    assert "backend" in m.moved and "frontend" in m.moved
    assert m.rewired is True
    assert m.manifest_stamped is True
    assert report.mode == "migrate"

    # register + closing-step still run for migration.
    assert boot_deps.registry.is_registered("careerforge")
    assert report.closing.boot_verified
    assert report.closing.lease_released
    assert report.closing.conformance_confirmed
    assert not boot_deps.lease.is_held("careerforge")

    # conform DURING produced the single spec-kit baseline (gap-filled).
    assert (target / ".specify" / "memory" / "constitution.md").is_file()
    assert (target / "docs" / "planning" / "conformance.md").is_file()


def test_migrate_emits_durable_persistence(tmp_path, boot_deps, make_legacy_app):
    """The adopt-legacy path brings the migrated app up to the persistence standard:
    a durable dev-compose (named volume at /data + absolute DATABASE_URL) and a
    [tool.sane.persistence] descriptor — none of which the wholesale move emits."""
    from sane_cli import manifest as manifest_mod
    from sane_cli.doctor.checks.persistence import persistence_durable
    from sane_cli.doctor.registry import CheckContext, Status

    container, legacy = make_legacy_app("careerforge")
    report = boot(_migrate_request(container, legacy), boot_deps)
    target = report.target

    # migration proof surfaced on the report.
    assert report.migration.persistence_ensured is True

    # 1. Durable dev-compose: named volume cf_db mounted at the absolute /data,
    #    with an ABSOLUTE DATABASE_URL (four slashes) — never relative.
    compose = (target / "deploy" / "docker-compose.dev.yml").read_text()
    assert "cf_db:/data" in compose
    assert "sqlite+aiosqlite:////data/cf.db" in compose
    assert "sqlite+aiosqlite:///./" not in compose
    assert "\nvolumes:\n" in compose

    # 2. Persistence descriptor stamped into the adopted backend pyproject.
    pyproject = target / "backend" / "pyproject.toml"
    text = pyproject.read_text()
    assert "[tool.sane.persistence]" in text
    assert 'mode = "durable-volume"' in text
    assert 'mount = "/data"' in text
    desc = manifest_mod.read_persistence(pyproject)
    assert desc is not None and desc.mode == "durable-volume" and desc.mount == "/data"

    # 3. End-to-end: the migrated app now PASSES the durability doctor check.
    loaded, errors, unknown = manifest_mod.load(pyproject)
    ctx = CheckContext(
        app_root=target,
        pyproject_path=pyproject,
        manifest=loaded,
        errors=errors,
        unknown_keys=unknown,
        table_found=True,
        raw_keys=[str(k) for k in manifest_mod._read_sane_table(pyproject)],
    )
    assert persistence_durable(ctx).status == Status.OK
    # ...and the persistence descriptor does not self-flag as an unknown key.
    assert unknown == []


def test_migrate_preserves_preexisting_legacy_specify(tmp_path, boot_deps, make_legacy_app):
    container, legacy = make_legacy_app("careerforge")
    # Legacy repo carried its OWN spec-kit baseline.
    old_specify = legacy / ".specify" / "memory"
    old_specify.mkdir(parents=True)
    (old_specify / "constitution.md").write_text("legacy canon", encoding="utf-8")

    request = _migrate_request(container, legacy)
    report = boot(request, boot_deps)
    target = report.target

    # merge rule #2: the legacy baseline is preserved (not clobbered/duplicated),
    # and the single canonical baseline is the freshly gap-filled one.
    assert report.migration.legacy_specify_preserved is True
    assert (target / ".specify.legacy" / "memory" / "constitution.md").read_text() == "legacy canon"
    assert (target / ".specify" / "memory" / "constitution.md").is_file()
    # exactly one live baseline
    assert (target / ".specify" / "memory" / "constitution.md").read_text() != "legacy canon"


def test_migrate_missing_source_raises(tmp_path, boot_deps):
    container = tmp_path / "cf" / "websites" / "prime"
    container.mkdir(parents=True)
    request = interview_mod.from_options(
        app_name="careerforge",
        app_path=str(container),
        prefix="cf",
        hostname="cf.example.com",
        migrate_from=str(tmp_path / "does-not-exist"),
    )
    with pytest.raises(MigrationSourceMissingError):
        boot(request, boot_deps)
    # lease not stranded on the early failure.
    assert not boot_deps.lease.is_held("careerforge")


# ---------------------------------------------------------------------------
# Item 1 — migrate merge-guard (the scribe precondition). A real legacy adopt
# (Orca's multi-service "scribe" backend) already carries its own dev compose;
# _ensure_durable_persistence must MERGE the durable pieces in, preserving every
# existing service/key — never clobber. Greenfield/no-compose still lays fresh.
# ---------------------------------------------------------------------------

# A real-adopt dev compose: backend (with a RELATIVE sqlite URL) + a worker and a
# redis service the merge must leave untouched.
_MULTISERVICE_COMPOSE = """\
# orca (scribe) — pre-existing development compose carried in by the legacy adopt.
services:
  backend:
    build:
      context: ../backend
    environment:
      - ORCA_DATABASE_URL=sqlite+aiosqlite:///./orca.db
      - ORCA_LOG_LEVEL=debug
    ports:
      - "8000:8000"
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000
  worker:
    build:
      context: ../backend
    environment:
      - ORCA_WORKER_CONCURRENCY=4
    command: python -m app.worker
  redis:
    image: redis:7
    ports:
      - "6379:6379"
"""


def _persist_ctx():
    return {"app_name": "orca", "app_prefix": "orca", "env_prefix": "ORCA"}


def _write_compose(target, text):
    deploy = target / "deploy"
    deploy.mkdir(parents=True, exist_ok=True)
    (deploy / "docker-compose.dev.yml").write_text(text, encoding="utf-8")


def test_ensure_persistence_merges_into_existing_multiservice_compose(tmp_path):
    """Real adopt: a pre-existing multi-service compose gets the durable pieces
    INJECTED (named volume + backend mount + absolute DATABASE_URL) while every
    other service (worker, redis) and unrelated backend keys survive untouched."""
    from sane_cli import manifest as manifest_mod
    from sane_cli.doctor.checks.persistence import persistence_durable
    from sane_cli.doctor.registry import CheckContext, Status

    target = tmp_path / "sane"
    _write_compose(target, _MULTISERVICE_COMPOSE)

    wrote = migrate_mod._ensure_durable_persistence(target, _persist_ctx())
    assert wrote is True

    compose = (target / "deploy" / "docker-compose.dev.yml").read_text()

    # (a) durable pieces INJECTED.
    assert "orca_db:/data" in compose  # backend named-volume mount
    assert "sqlite+aiosqlite:////data/orca.db" in compose  # absolute (four slashes)
    assert "\nvolumes:\n" in compose  # top-level volumes block
    assert "orca_db:" in compose  # named volume declared
    assert "name: orca_db" in compose
    # the RELATIVE url was UPDATED, not appended alongside.
    assert "sqlite+aiosqlite:///./orca.db" not in compose
    assert compose.count("ORCA_DATABASE_URL") == 1

    # (b) every unrelated service + key SURVIVES untouched.
    assert "worker:" in compose
    assert "ORCA_WORKER_CONCURRENCY=4" in compose
    assert "python -m app.worker" in compose
    assert "redis:" in compose
    assert "image: redis:7" in compose
    assert "ORCA_LOG_LEVEL=debug" in compose  # unrelated backend env key kept
    assert '- "6379:6379"' in compose

    # (c) end-to-end: the merged app now PASSES the durability doctor check.
    pyproject = target / "backend" / "pyproject.toml"
    loaded, errors, unknown = manifest_mod.load(pyproject)
    ctx = CheckContext(
        app_root=target,
        pyproject_path=pyproject,
        manifest=loaded,
        errors=errors,
        unknown_keys=unknown,
        table_found=loaded is not None,
        raw_keys=[str(k) for k in manifest_mod._read_sane_table(pyproject)],
    )
    assert persistence_durable(ctx).status == Status.OK


def test_ensure_persistence_greenfield_lays_fresh_compose(tmp_path):
    """No pre-existing compose → the fresh durable compose is laid down."""
    target = tmp_path / "sane"
    wrote = migrate_mod._ensure_durable_persistence(target, _persist_ctx())
    assert wrote is True

    compose = (target / "deploy" / "docker-compose.dev.yml").read_text()
    assert "orca_db:/data" in compose
    assert "sqlite+aiosqlite:////data/orca.db" in compose
    assert "\nvolumes:\n" in compose
    assert "name: orca_db" in compose


def test_ensure_persistence_merge_is_idempotent(tmp_path):
    """Running twice over a pre-existing compose makes no further change."""
    target = tmp_path / "sane"
    _write_compose(target, _MULTISERVICE_COMPOSE)

    assert migrate_mod._ensure_durable_persistence(target, _persist_ctx()) is True
    after_first = (target / "deploy" / "docker-compose.dev.yml").read_text()

    # second run: nothing left to write, byte-for-byte identical compose.
    assert migrate_mod._ensure_durable_persistence(target, _persist_ctx()) is False
    after_second = (target / "deploy" / "docker-compose.dev.yml").read_text()
    assert after_second == after_first


def test_plan_migration_maps_legacy_to_sane_layout(tmp_path, make_legacy_app):
    container, legacy = make_legacy_app("careerforge")
    plan = migrate_mod.plan_migration(legacy, container)
    assert plan.target_root == container / "sane"
    names = {src.name for src, _ in plan.moves}
    assert {"backend", "frontend"} <= names
