"""Transaction tests: staged abort, guarded rollback, residue (T010, SC-002)."""

from __future__ import annotations

import pytest

from sane_cli.errors import ScaffoldError, StagingResidueError, TargetNotEmptyError
from sane_cli.scaffold.transaction import (
    Phase,
    ScaffoldTransaction,
    check_target,
    find_residue,
)


def _render_ok(staging):
    (staging / "backend").mkdir()
    (staging / "backend" / "pyproject.toml").write_text("x", encoding="utf-8")
    (staging / "README.md").write_text("hello", encoding="utf-8")


# --- pre-write refusals -------------------------------------------------------


def test_non_empty_target_refused_before_any_write(tmp_path):
    target = tmp_path / "busy"
    target.mkdir()
    keep = target / "keep.txt"
    keep.write_text("mine", encoding="utf-8")
    with pytest.raises(TargetNotEmptyError):
        check_target(target)
    assert keep.read_text(encoding="utf-8") == "mine"


def test_target_path_is_a_file_refused(tmp_path):
    target = tmp_path / "afile"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(TargetNotEmptyError):
        check_target(target)


def test_leftover_staging_residue_detected(tmp_path):
    target = tmp_path / "myapp"
    residue = tmp_path / ".myapp.sane-staging-deadbeef"
    residue.mkdir()
    assert find_residue(target) == residue
    with pytest.raises(StagingResidueError) as excinfo:
        check_target(target)
    assert str(residue) in excinfo.value.message


def test_empty_existing_target_is_allowed(tmp_path):
    target = tmp_path / "empty"
    target.mkdir()
    check_target(target)  # no raise


# --- Stage A ------------------------------------------------------------------


def test_stage_a_failure_deletes_staging_and_leaves_target_absent(tmp_path):
    target = tmp_path / "app"
    tx = ScaffoldTransaction(target)

    def boom(staging):
        (staging / "partial.txt").write_text("x", encoding="utf-8")
        raise ScaffoldError("render", "template exploded")

    with pytest.raises(ScaffoldError):
        tx.run_stage_a(boom)
    assert not target.exists()
    assert list(tmp_path.glob(".app.sane-staging-*")) == []


def test_stage_a_failure_with_preexisting_empty_target_keeps_it_empty(tmp_path):
    target = tmp_path / "app"
    target.mkdir()
    tx = ScaffoldTransaction(target)
    with pytest.raises(ScaffoldError):
        tx.run_stage_a(lambda s: (_ for _ in ()).throw(ScaffoldError("render", "no")))
    assert target.exists()
    assert list(target.iterdir()) == []
    assert list(tmp_path.glob(".app.sane-staging-*")) == []


def test_stage_a_success_promotes_atomically(tmp_path):
    target = tmp_path / "app"
    tx = ScaffoldTransaction(target)
    tx.run_stage_a(_render_ok)
    assert (target / "backend" / "pyproject.toml").is_file()
    assert (target / "README.md").is_file()
    assert list(tmp_path.glob(".app.sane-staging-*")) == []


def test_stage_a_promotes_into_preexisting_empty_target(tmp_path):
    target = tmp_path / "app"
    target.mkdir()
    tx = ScaffoldTransaction(target)
    tx.run_stage_a(_render_ok)
    assert (target / "README.md").is_file()


# --- Stage B ------------------------------------------------------------------


def _scaffolded(tmp_path, preexisting: bool = False):
    target = tmp_path / "app"
    if preexisting:
        target.mkdir()
    tx = ScaffoldTransaction(target)
    tx.run_stage_a(_render_ok)
    return tx, target


def test_stage_b_failure_empties_created_target(tmp_path):
    tx, target = _scaffolded(tmp_path)
    with pytest.raises(ScaffoldError) as excinfo:
        tx.run_stage_b(
            [
                Phase("git-init", lambda: None),
                Phase("install-backend", lambda: (_ for _ in ()).throw(RuntimeError("net down"))),
            ]
        )
    assert excinfo.value.phase == "install-backend"
    assert not target.exists() or list(target.iterdir()) == []


def test_stage_b_failure_with_preexisting_target_leaves_it_empty(tmp_path):
    tx, target = _scaffolded(tmp_path, preexisting=True)
    with pytest.raises(ScaffoldError):
        tx.run_stage_b([Phase("install-backend", lambda: (_ for _ in ()).throw(OSError("x")))])
    assert target.exists()
    assert list(target.iterdir()) == []


def test_stage_b_scaffold_error_keeps_phase_name(tmp_path):
    tx, target = _scaffolded(tmp_path)

    def failing():
        raise ScaffoldError("hello-world", "backend never answered")

    with pytest.raises(ScaffoldError) as excinfo:
        tx.run_stage_b([Phase("hello-world", failing)])
    assert excinfo.value.phase == "hello-world"
    assert not target.exists() or list(target.iterdir()) == []


def test_sigint_during_stage_b_triggers_rollback(tmp_path):
    """KeyboardInterrupt (Ctrl-C / SIGINT default handler) rolls back + re-raises."""
    tx, target = _scaffolded(tmp_path)

    def interrupted():
        raise KeyboardInterrupt

    with pytest.raises(ScaffoldError) as excinfo:
        tx.run_stage_b([Phase("install-frontend", interrupted)])
    assert "Interrupted" in excinfo.value.message
    assert not target.exists() or list(target.iterdir()) == []


def test_stage_b_success_keeps_the_tree(tmp_path):
    tx, target = _scaffolded(tmp_path)
    ran: list[str] = []
    tx.run_stage_b([Phase("git-init", lambda: ran.append("git"))])
    assert ran == ["git"]
    assert (target / "README.md").is_file()
