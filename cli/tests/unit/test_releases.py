"""Releases client + delta tests, respx-mocked GitHub API (T027)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from sane_cli.paths import releases_cache_path
from sane_cli.upgrade import releases as r

NOW = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)

BODY_020 = """\
## [0.2.0] — 2026-08-01

### BREAKING

- Socket Protocol signature changed for theme providers

### Added

- New registry poller

### Security

- Patched token leak in delegated sessions
"""


def feed(*entries):
    return [
        {
            "tag_name": tag,
            "published_at": published,
            "body": body,
            "draft": draft,
        }
        for tag, published, body, draft in entries
    ]


@pytest.fixture
def mocked_api():
    with respx.mock(assert_all_called=False) as mock:
        yield mock


def test_newer_versions_selected_ascending(mocked_api):
    payload = feed(
        ("core/v0.3.0", "2026-09-01T00:00:00Z", "### Added\n- three", False),
        ("core/v0.1.0", "2026-06-12T00:00:00Z", "### Added\n- one", False),
        ("core/v0.2.0", "2026-08-01T00:00:00Z", BODY_020, False),
    )
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "behind"
    assert delta.latest == "0.3.0"
    assert [release.version for release in delta.releases] == ["0.2.0", "0.3.0"]


def test_keep_a_changelog_sections_parsed_with_classification(mocked_api):
    payload = feed(("core/v0.2.0", "2026-08-01T00:00:00Z", BODY_020, False))
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    (release,) = delta.releases
    assert release.breaking is True
    assert release.security is True
    assert "Added" in release.sections
    assert release.sections["Security"] == ["Patched token leak in delegated sessions"]
    assert release.published_at == "2026-08-01"


def test_empty_body_falls_back_to_version_metadata(mocked_api):
    payload = feed(("core/v0.2.0", "2026-08-01T00:00:00Z", "", False))
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    (release,) = delta.releases
    assert release.sections == {}
    assert release.breaking is False and release.security is False


def test_drafts_and_non_semver_tags_ignored(mocked_api):
    payload = feed(
        ("core/v9.9.9", "2026-09-01T00:00:00Z", "", True),  # draft
        ("nightly-build", "2026-09-01T00:00:00Z", "", False),
        ("core/v0.1.0", "2026-06-12T00:00:00Z", "", False),
    )
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "current"


def test_only_core_tags_count_in_the_monorepo_feed(mocked_api):
    """H7: tortu-community/sane releases cli/, plugin and core/ tags in one feed; a bare
    v-tag is not sane-core's either."""
    payload = feed(
        ("cli/v9.0.0", "2026-09-03T00:00:00Z", "### Added\n- cli", False),
        ("plugins/quarry/v5.0.0", "2026-09-02T00:00:00Z", "", False),
        ("v8.0.0", "2026-09-01T00:00:00Z", "", False),
        ("core/v0.2.0", "2026-08-01T00:00:00Z", BODY_020, False),
        ("core/v0.1.0", "2026-06-12T00:00:00Z", "", False),
    )
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "behind"
    assert delta.latest == "0.2.0"
    assert [release.version for release in delta.releases] == ["0.2.0"]


def test_prereleases_are_not_offered(mocked_api):
    payload = feed(("core/v0.1.0", "2026-06-12T00:00:00Z", "", False))
    payload.append(
        {
            "tag_name": "core/v0.2.0",
            "published_at": "2026-08-01T00:00:00Z",
            "body": "",
            "draft": False,
            "prerelease": True,
        }
    )
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    assert r.get_delta("0.1.0", now=NOW).status == "current"


def test_feed_asks_for_100_per_page_and_follows_link_pagination(mocked_api):
    """H7/M3: other components' releases fill page 1; older core ones are on page 2."""
    assert "per_page=100" in r.RELEASES_URL
    page2_url = "https://api.github.com/repositories/1/releases?per_page=100&page=2"
    page1 = feed(("cli/v2.0.0", "2026-09-01T00:00:00Z", "", False))
    page2 = feed(("core/v0.2.0", "2026-08-01T00:00:00Z", BODY_020, False))
    first = mocked_api.get(r.RELEASES_URL).mock(
        return_value=httpx.Response(200, json=page1, headers={"Link": f'<{page2_url}>; rel="next"'})
    )
    second = mocked_api.get(page2_url).mock(return_value=httpx.Response(200, json=page2))
    delta = r.get_delta("0.1.0", now=NOW)
    assert first.call_count == 1 and second.call_count == 1
    assert delta.status == "behind"
    assert delta.latest == "0.2.0"


def test_pin_ahead_of_feed(mocked_api):
    payload = feed(("core/v0.1.0", "2026-06-12T00:00:00Z", "", False))
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.9.0", now=NOW)
    assert delta.status == "ahead"
    assert delta.latest == "0.1.0"


def test_timeout_yields_unknown_with_reason(mocked_api):
    mocked_api.get(r.RELEASES_URL).mock(side_effect=httpx.ConnectTimeout("boom"))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "unknown"
    assert "network error" in (delta.reason or "")


def test_rate_limit_403_mentions_github_token(mocked_api):
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(403, json={}))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "unknown"
    assert "GITHUB_TOKEN" in (delta.reason or "")


def test_unparseable_payload_yields_unknown(mocked_api):
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, text="not json"))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "unknown"


def test_non_list_payload_yields_unknown(mocked_api):
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json={"odd": 1}))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "unknown"


def test_http_500_yields_unknown(mocked_api):
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(500))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "unknown"
    assert "500" in (delta.reason or "")


def test_github_token_header_passed_through(mocked_api, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "sekret")
    route = mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=[]))
    r.get_delta("0.1.0", now=NOW)
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer sekret"


def test_one_retry_on_transport_error(mocked_api):
    route = mocked_api.get(r.RELEASES_URL)
    route.side_effect = [httpx.ConnectError("first"), httpx.Response(200, json=[])]
    delta = r.get_delta("0.1.0", now=NOW)
    assert route.call_count == 2
    assert delta.status == "unknown"  # empty feed -> no parseable releases


# --- cache ---------------------------------------------------------------------


def test_cache_written_on_success_and_used_on_failure(mocked_api):
    payload = feed(("core/v0.2.0", "2026-08-01T00:00:00Z", BODY_020, False))
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    delta = r.get_delta("0.1.0", now=NOW)
    assert delta.status == "behind"
    assert releases_cache_path().is_file()

    mocked_api.get(r.RELEASES_URL).mock(side_effect=httpx.ConnectError("offline"))
    cached_delta = r.get_delta("0.1.0", now=NOW + timedelta(hours=1))
    assert cached_delta.status == "behind"
    assert cached_delta.latest == "0.2.0"


def test_stale_cache_not_used(mocked_api):
    payload = feed(("core/v0.2.0", "2026-08-01T00:00:00Z", "", False))
    mocked_api.get(r.RELEASES_URL).mock(return_value=httpx.Response(200, json=payload))
    r.get_delta("0.1.0", now=NOW)

    mocked_api.get(r.RELEASES_URL).mock(side_effect=httpx.ConnectError("offline"))
    delta = r.get_delta("0.1.0", now=NOW + timedelta(hours=25))
    assert delta.status == "unknown"


def test_corrupt_cache_ignored(mocked_api):
    path = releases_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{broken", encoding="utf-8")
    assert r.load_cache(NOW) is None
    path.write_text(json.dumps({"fetched_at": NOW.isoformat(), "releases": "nope"}))
    assert r.load_cache(NOW) is None


def test_parse_changelog_body_none():
    sections, breaking, security = r.parse_changelog_body(None)
    assert sections == {} and not breaking and not security


def test_parse_changelog_breaking_inline_entry():
    sections, breaking, _ = r.parse_changelog_body("### Changed\n- BREAKING: renamed a route\n")
    assert breaking is True
    assert sections["Changed"] == ["BREAKING: renamed a route"]
