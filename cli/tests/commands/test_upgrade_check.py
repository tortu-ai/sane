"""CLI tests for upgrade --check (T029): every contract row + manifest byte-identity."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from typer.testing import CliRunner

from sane_cli.cli import app
from sane_cli.paths import releases_cache_path
from sane_cli.upgrade.releases import Release, ReleaseDelta
from tests.conftest import combined_output, manifest_fields

runner = CliRunner()


def _bytes(root):
    return (root / "backend" / "pyproject.toml").read_bytes()


def invoke_and_assert_no_mutation(root, args, expected_exit):
    before = _bytes(root)
    result = runner.invoke(app, args)
    assert result.exit_code == expected_exit, combined_output(result)
    assert _bytes(root) == before, "manifest must be byte-identical (SC-004)"
    return result


def _patch_delta(monkeypatch, delta: ReleaseDelta):
    monkeypatch.setattr("sane_cli.upgrade.releases.get_delta", lambda pinned, **kwargs: delta)


def test_pin_current(make_app, monkeypatch):
    root = make_app("current")
    monkeypatch.chdir(root)
    _patch_delta(monkeypatch, ReleaseDelta(pinned="0.1.0", status="current", latest="0.1.0"))
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 0)
    assert "sane-core 0.1.0 is current" in result.output


def test_newer_release_renders_delta_with_breaking_and_security(make_app, monkeypatch):
    root = make_app("behind")
    monkeypatch.chdir(root)
    delta = ReleaseDelta(
        pinned="0.1.0",
        status="behind",
        latest="0.2.0",
        releases=(
            Release(
                version="0.2.0",
                published_at="2026-08-01",
                sections={
                    "BREAKING": ["Socket signature changed"],
                    "Added": ["registry poller"],
                    "Security": ["patched token leak"],
                },
                breaking=True,
                security=True,
            ),
        ),
    )
    _patch_delta(monkeypatch, delta)
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 0)
    output = result.output
    assert "sane-core 0.2.0 available" in output
    assert "pinned: 0.1.0" in output
    assert "⚠" in output
    assert "Socket signature changed" in output
    assert "SECURITY" in output
    assert "patched token leak" in output


def test_pin_ahead_of_feed_treated_as_current(make_app, monkeypatch):
    root = make_app("ahead", pin="0.9.0")
    monkeypatch.chdir(root)
    _patch_delta(monkeypatch, ReleaseDelta(pinned="0.9.0", status="ahead", latest="0.1.0"))
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 0)
    assert "ahead" in result.output


def test_feed_unreachable_warns_but_exits_zero(make_app, monkeypatch):
    root = make_app("offline")
    monkeypatch.chdir(root)
    _patch_delta(
        monkeypatch,
        ReleaseDelta(
            pinned="0.1.0",
            status="unknown",
            reason="GitHub API rate limit or access denied (HTTP 403). "
            "Set GITHUB_TOKEN to raise the unauthenticated rate limit.",
        ),
    )
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 0)
    output = result.output
    assert "best-effort" in output
    assert "GITHUB_TOKEN" in output


def test_empty_changelog_release_says_so(make_app, monkeypatch):
    root = make_app("emptybody")
    monkeypatch.chdir(root)
    delta = ReleaseDelta(
        pinned="0.1.0",
        status="behind",
        latest="0.2.0",
        releases=(Release(version="0.2.0", published_at="2026-08-01"),),
    )
    _patch_delta(monkeypatch, delta)
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 0)
    assert "could not be parsed" in result.output


def test_outside_app_exits_one(tmp_path, monkeypatch):
    lonely = tmp_path / "lonely"
    lonely.mkdir()
    monkeypatch.chdir(lonely)
    result = runner.invoke(app, ["upgrade", "--check"])
    assert result.exit_code == 1
    assert "No Sane app found" in combined_output(result)


def test_invalid_manifest_exits_one_pointing_at_doctor(make_app, monkeypatch):
    root = make_app("invalid", fields=manifest_fields(pin="not-semver"))
    monkeypatch.chdir(root)
    result = invoke_and_assert_no_mutation(root, ["upgrade", "--check"], 1)
    assert "doctor" in combined_output(result)


# --- ambient hint (research R3) --------------------------------------------------


def _write_fresh_cache(releases):
    path = releases_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "releases": releases,
            }
        )
    )


def test_ambient_hint_prints_one_line_when_behind(make_app, monkeypatch, capsys):
    from sane_cli.hint import maybe_print_release_hint

    root = make_app("hinted")
    _write_fresh_cache([{"tag_name": "core/v0.2.0", "draft": False}])
    maybe_print_release_hint(root)
    output = capsys.readouterr().out
    assert "sane-core 0.2.0 is available (pinned: 0.1.0)" in output
    assert "upgrade --check" in output


def test_ambient_hint_silent_outside_app(tmp_path, capsys):
    from sane_cli.hint import maybe_print_release_hint

    maybe_print_release_hint(tmp_path)
    assert capsys.readouterr().out == ""


def test_ambient_hint_silent_without_cache(make_app, capsys):
    from sane_cli.hint import maybe_print_release_hint

    root = make_app("nocache")
    maybe_print_release_hint(root)
    assert capsys.readouterr().out == ""


def test_ambient_hint_silent_when_current(make_app, capsys):
    from sane_cli.hint import maybe_print_release_hint

    root = make_app("uptodate")
    _write_fresh_cache([{"tag_name": "core/v0.1.0", "draft": False}])
    maybe_print_release_hint(root)
    assert capsys.readouterr().out == ""


def test_ambient_hint_ignores_other_components_and_prereleases(make_app, capsys):
    """H7: the monorepo feed carries cli/ tags, bare v-tags and -rc pre-releases."""
    from sane_cli.hint import maybe_print_release_hint

    root = make_app("monorepo")
    _write_fresh_cache(
        [
            {"tag_name": "cli/v9.0.0", "draft": False},
            {"tag_name": "v9.0.0", "draft": False},
            {"tag_name": "core/v0.2.0", "draft": False, "prerelease": True},
            {"tag_name": "core/v0.1.0", "draft": False},
        ]
    )
    maybe_print_release_hint(root)
    assert capsys.readouterr().out == ""


def test_ambient_hint_swallows_all_failures(make_app, monkeypatch, capsys):
    from sane_cli import hint

    root = make_app("explodes")
    monkeypatch.setattr(
        "sane_cli.upgrade.releases.load_cache",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    hint.maybe_print_release_hint(root)  # must not raise
    assert capsys.readouterr().out == ""
