"""Sane refuses to start when the app's manifest names another sane-core."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest

from sane_core import version_check
from sane_core.main import create_sane_app
from sane_core.version_check import (
    SaneVersionError,
    check_sane_version,
    installed_sane_version,
    required_sane_version,
)


def _manifest(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text(f'[project]\nname = "demo-backend"\n\n[tool.sane]\napp_prefix = "demo"\n{body}')
    return path


@pytest.mark.parametrize(
    ("required", "installed"),
    [
        ("1.0.0", "1.0.0"),
        ("1.0", "1.0.0"),  # the same release, written short
        (">=1.0,<2", "1.4.2"),
        ("~=1.2", "1.9.0"),
        (">=1.0", "1.1.0rc1"),  # a release candidate is still checked, not refused
    ],
)
def test_a_matching_install_starts(tmp_path: Path, required: str, installed: str) -> None:
    check_sane_version(_manifest(tmp_path, f'sane_core_version = "{required}"'), installed)


@pytest.mark.parametrize(
    ("required", "installed"),
    [("1.0.0", "1.0.1"), ("2.0.0", "1.0.0"), (">=1.0,<2", "2.0.0"), ("~=1.2", "1.1.0")],
)
def test_a_mismatched_install_is_refused(tmp_path: Path, required: str, installed: str) -> None:
    path = _manifest(tmp_path, f'sane_core_version = "{required}"')
    with pytest.raises(SaneVersionError) as caught:
        check_sane_version(path, installed)
    message = str(caught.value)
    assert f"needs sane-core {required}" in message
    assert f"sane-core {installed} is installed" in message
    assert str(path) in message


@pytest.mark.parametrize("value", ["1", '""', '"not a version"', '">>1"', "true"])
def test_an_unreadable_requirement_is_refused(tmp_path: Path, value: str) -> None:
    with pytest.raises(SaneVersionError, match="sane_core_version"):
        check_sane_version(_manifest(tmp_path, f"sane_core_version = {value}"), "1.0.0")


def test_no_requirement_means_no_check(tmp_path: Path) -> None:
    assert required_sane_version(_manifest(tmp_path, "")) is None
    no_table = tmp_path / "other.toml"
    no_table.write_text('[project]\nname = "x"\n')
    assert required_sane_version(no_table) is None
    check_sane_version(no_table, "0.0.1")


def test_the_manifest_is_found_by_walking_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manifest(tmp_path, 'sane_core_version = "9.9.9"')
    (tmp_path / "app").mkdir()
    monkeypatch.chdir(tmp_path / "app")
    assert required_sane_version() == (tmp_path / "pyproject.toml", "9.9.9")
    with pytest.raises(SaneVersionError):
        check_sane_version(installed="1.0.0")


def test_installed_version_comes_from_package_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    assert installed_sane_version() == importlib.metadata.version("sane-core")

    def missing(_name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(_name)

    monkeypatch.setattr(version_check.importlib.metadata, "version", missing)
    assert installed_sane_version() == version_check.__version__


def test_create_sane_app_refuses_a_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _manifest(tmp_path, 'sane_core_version = "0.0.1"')
    monkeypatch.setenv("SANE_PYPROJECT_PATH", str(path))
    with pytest.raises(SaneVersionError, match=r"needs sane-core 0\.0\.1"):
        create_sane_app()


def test_create_sane_app_starts_on_a_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _manifest(tmp_path, f'sane_core_version = "{installed_sane_version()}"')
    monkeypatch.setenv("SANE_PYPROJECT_PATH", str(path))
    assert create_sane_app().title == "Sane"


def test_no_manifest_anywhere_means_no_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(version_check, "_find_pyproject_with_sane_table", lambda: None)
    assert required_sane_version() is None
