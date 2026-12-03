"""GitHub Releases client + CHANGELOG delta assembly (research R3).

Failure semantics: explicit ``upgrade --check`` reports failures but never
exits non-zero (best-effort flag phase); the ambient hint is literally
silent. Responses are cached at ``~/.sane/cache/releases.json`` (24h TTL)
so repeated invocations don't burn rate limit.

sane-core is released from the Sane monorepo, whose feed also carries other
components' releases (``cli/v*``, plugins). Only ``core/v<X.Y.Z>`` tags count,
and the feed is read 100 per page, following GitHub's ``Link`` pagination.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from sane_cli.paths import releases_cache_path
from sane_cli.pin import SANE_CORE_REPO, version_from_tag
from sane_cli.semver import SemVer

RELEASES_URL = f"https://api.github.com/repos/{SANE_CORE_REPO}/releases?per_page=100"
#: Pages followed at most (100 releases each) before the feed is cut short.
MAX_PAGES = 10
TIMEOUT_SECONDS = 5.0
CACHE_TTL = timedelta(hours=24)

_SECTION_RE = re.compile(r"^#{2,4}\s+(?P<name>.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(?P<text>.+)$")


class FeedError(Exception):
    """The release feed could not be used; carries a human-readable reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Release:
    version: str
    published_at: str
    sections: dict[str, list[str]] = field(default_factory=dict)
    breaking: bool = False
    security: bool = False


@dataclass(frozen=True)
class ReleaseDelta:
    pinned: str
    status: str  # current | behind | ahead | unknown
    latest: str | None = None
    releases: tuple[Release, ...] = ()
    reason: str | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def load_cache(now: datetime | None = None) -> list[dict[str, Any]] | None:
    """The cached raw releases payload, when fresh (24h TTL); else None."""
    path = releases_cache_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(payload["fetched_at"])
        if (now or _now()) - fetched_at > CACHE_TTL:
            return None
        releases = payload["releases"]
        if not isinstance(releases, list):
            return None
        return releases
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_cache(releases: list[dict[str, Any]], now: datetime | None = None) -> None:
    """Persist the raw payload; best-effort (failures are swallowed)."""
    path = releases_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"fetched_at": (now or _now()).isoformat(), "releases": releases}
        path.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass


def _fetch_page(
    client: httpx.Client, url: str, headers: dict[str, str]
) -> tuple[list[dict[str, Any]], str | None]:
    """GET one feed page (one retry); return its releases and the next page's URL."""
    last_error: Exception | None = None
    for _attempt in range(2):  # one retry
        try:
            response = client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            last_error = exc
            continue
        if response.status_code == 403:
            raise FeedError(
                "GitHub API rate limit or access denied (HTTP 403). "
                "Set GITHUB_TOKEN to raise the unauthenticated rate limit."
            )
        if response.status_code != 200:
            raise FeedError(f"release feed answered HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise FeedError(f"release feed payload is not JSON: {exc}") from exc
        if not isinstance(data, list):
            raise FeedError("release feed payload has an unexpected shape")
        return data, response.links.get("next", {}).get("url")
    raise FeedError(f"network error reaching the release feed: {last_error}")


def fetch_releases(client: httpx.Client | None = None) -> list[dict[str, Any]]:
    """GET the releases feed (5s timeout, one retry, GITHUB_TOKEN honored).

    Follows ``Link: rel="next"`` pagination (100 per page, at most
    :data:`MAX_PAGES` pages), so other components' releases in the monorepo
    can't push older core releases out of view.
    """
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=TIMEOUT_SECONDS)
    try:
        releases: list[dict[str, Any]] = []
        url: str | None = RELEASES_URL
        for _page in range(MAX_PAGES):
            if url is None:
                break
            page, url = _fetch_page(client, url, headers)
            releases.extend(page)
        return releases
    finally:
        if own_client:
            client.close()


def parse_changelog_body(body: str | None) -> tuple[dict[str, list[str]], bool, bool]:
    """Parse Keep-a-Changelog sections out of a release body.

    Returns (sections, breaking, security). Empty/unparseable bodies yield
    empty sections — the renderer says the changelog could not be parsed.
    """
    sections: dict[str, list[str]] = {}
    if not body or not body.strip():
        return sections, False, False
    current: str | None = None
    for line in body.splitlines():
        heading = _SECTION_RE.match(line)
        if heading:
            current = heading["name"].strip()
            sections.setdefault(current, [])
            continue
        bullet = _BULLET_RE.match(line)
        if bullet and current is not None:
            sections[current].append(bullet["text"].strip())
    sections = {name: entries for name, entries in sections.items() if entries}
    breaking = any("BREAKING" in name.upper() for name in sections) or any(
        "BREAKING" in entry for entries in sections.values() for entry in entries
    )
    security = any(name.strip().lower() == "security" for name in sections)
    return sections, breaking, security


def core_releases(raw: list[dict[str, Any]]) -> list[tuple[SemVer, dict[str, Any]]]:
    """The published sane-core releases in a raw feed, with their versions.

    Keeps only ``core/v<SemVer>`` tags (the monorepo feed lists other components
    too) and skips drafts and pre-releases, so an ``-rc`` is never offered as an
    upgrade.
    """
    parsed: list[tuple[SemVer, dict[str, Any]]] = []
    for entry in raw:
        if not isinstance(entry, dict) or entry.get("draft") or entry.get("prerelease"):
            continue
        version = version_from_tag(entry.get("tag_name"))
        if version is not None and SemVer.is_valid(version):
            parsed.append((SemVer.parse(version), entry))
    return parsed


def build_delta(pinned: str, raw: list[dict[str, Any]]) -> ReleaseDelta:
    """Compare the pin against the raw feed payload."""
    pin = SemVer.parse(pinned)
    parsed = core_releases(raw)
    if not parsed:
        return ReleaseDelta(
            pinned=pinned,
            status="unknown",
            reason="the release feed contains no parseable SemVer releases",
        )
    latest = max(version for version, _ in parsed)
    if latest == pin:
        return ReleaseDelta(pinned=pinned, status="current", latest=str(latest))
    if pin > latest:
        return ReleaseDelta(pinned=pinned, status="ahead", latest=str(latest))
    newer = sorted(
        ((version, entry) for version, entry in parsed if version > pin),
        key=lambda pair: pair[0],
    )
    releases = []
    for version, entry in newer:
        sections, breaking, security = parse_changelog_body(entry.get("body"))
        releases.append(
            Release(
                version=str(version),
                published_at=str(entry.get("published_at") or "")[:10],
                sections=sections,
                breaking=breaking,
                security=security,
            )
        )
    return ReleaseDelta(
        pinned=pinned, status="behind", latest=str(latest), releases=tuple(releases)
    )


def get_delta(
    pinned: str,
    *,
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> ReleaseDelta:
    """Fetch (or fall back to fresh cache) and build the delta for *pinned*."""
    try:
        raw = fetch_releases(client)
        save_cache(raw, now)
    except FeedError as exc:
        cached = load_cache(now)
        if cached is None:
            return ReleaseDelta(pinned=pinned, status="unknown", reason=exc.reason)
        raw = cached
    return build_delta(pinned, raw)
