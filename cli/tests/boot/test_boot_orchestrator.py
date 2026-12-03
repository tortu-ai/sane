"""Happy-path: interview -> init(greenfield) -> register -> conform -> closing-step."""

from __future__ import annotations

from pathlib import Path

import pytest

from sane_cli.boot import interview as interview_mod
from sane_cli.boot.orchestrator import boot
from sane_cli.errors import LeaseHeldError


def _request(tmp_path: Path):
    return interview_mod.from_options(
        app_name="MonkeyShines",
        app_path=str(tmp_path / "monkeyshines"),
        prefix="ms",
        hostname="ms.example.com",
        placement="tortu-apps",
        owner_agent="fable",
    )


def test_greenfield_full_flow(tmp_path, boot_deps):
    request = _request(tmp_path)
    report = boot(request, boot_deps)

    # greenfield converged on the sane layout with a substrate-adopting entry point.
    main = report.target / "backend" / "app" / "main.py"
    assert main.is_file()
    assert "create_sane_app" in main.read_text()
    assert report.mode == "greenfield"

    # step 3 — registration landed with derived tier (tortu-apps -> app) + hitl push.
    assert boot_deps.registry.is_registered("monkeyshines")
    assert request.tier == "app"
    assert request.push == "hitl"

    # step 4 — single spec-kit baseline + conformance record (merge rule #2).
    assert (report.target / ".specify" / "memory" / "constitution.md").is_file()
    assert (report.target / "docs" / "planning" / "conformance.md").is_file()
    assert not (report.target / ".specify.legacy").exists()

    # closing-step (capstone) — all four legs ran, in order, and passed.
    assert report.closing.boot_verified
    assert report.closing.registration_confirmed
    assert report.closing.lease_released
    assert report.closing.conformance_confirmed

    # lease acquired for the build (Principle 116) and released at the close.
    assert not boot_deps.lease.is_held("monkeyshines")

    # branding is a deferred stage-2 stub; brand/ stays lazy (#6).
    assert report.branding.applied is False
    assert not (report.target / "brand").exists()


def test_monorepo_container_nests_under_sane_slug(tmp_path, boot_deps):
    container = tmp_path / "cf" / "websites" / "prime"
    container.mkdir(parents=True)
    request = interview_mod.from_options(
        app_name="careerforge",
        app_path=str(container),
        prefix="cf",
        hostname="cf.example.com",
    )
    report = boot(request, boot_deps)
    # #524 placement inherited via init's resolve_scaffold_target.
    assert report.target == container / "sane"
    assert (container / "sane" / "backend" / "pyproject.toml").is_file()
    assert not (container / "backend").exists()


def test_founding_docs_land_in_repo_local_inbox(tmp_path, boot_deps):
    docs = tmp_path / "founding"
    docs.mkdir()
    (docs / "vision.md").write_text("the pitch", encoding="utf-8")
    request = _request(tmp_path)
    request.founding_docs = str(docs)
    report = boot(request, boot_deps)
    assert (report.target / "_inbox" / "vision.md").read_text() == "the pitch"


def test_lease_released_even_when_a_step_fails(tmp_path, boot_deps):
    request = _request(tmp_path)

    def boom(entry):
        raise RuntimeError("registry down")

    boot_deps.registry.register = boom  # type: ignore[assignment]
    with pytest.raises(RuntimeError):
        boot(request, boot_deps)
    # Principle 116: a failed build never strands the lease.
    assert not boot_deps.lease.is_held("monkeyshines")


def test_second_holder_is_refused_the_lease(tmp_path, boot_deps):
    boot_deps.lease.acquire("monkeyshines", holder="someone-else")
    request = _request(tmp_path)  # owner_agent=fable
    with pytest.raises(LeaseHeldError):
        boot(request, boot_deps)
