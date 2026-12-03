"""The user-typed link checker (sane_core.net.links)."""

from __future__ import annotations

import pytest
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from sane_core.net import InvalidLinkError, SafeLink, UnsafeURLError, check_outbound_url
from sane_core.net.links import MAX_LINK_LENGTH, validate_link


@pytest.mark.parametrize(
    "link",
    [
        "https://example.com",
        "http://example.com:8080/path?q=1#frag",
        "HTTPS://Example.com/",
        "https://[2001:db8::1]/",
    ],
)
def test_accepts_web_links(link: str) -> None:
    assert validate_link(link) == link


def test_strips_surrounding_spaces() -> None:
    assert validate_link("  https://example.com/  ") == "https://example.com/"


@pytest.mark.asvs("V1.2.2")
@pytest.mark.parametrize(
    ("link", "reason"),
    [
        ("", "empty"),
        ("   ", "empty"),
        ("javascript:alert(1)", "http and https"),
        ("data:text/html,<b>x</b>", "http and https"),
        ("ftp://example.com/", "http and https"),
        ("//example.com/", "http and https"),
        ("example.com", "http and https"),
        ("https://", "no host"),
        ("https://user:pw@example.com/", "user name or password"),
        ("https://user@example.com/", "user name or password"),
        ("https://exa mple.com/", "spaces"),
        ("https://example.com/\x00", "control"),
        ("https://example.com:99999/", "port"),
        ("https://[::1/", "host or port"),
        ("https://example.com/" + "a" * MAX_LINK_LENGTH, "too long"),
    ],
)
def test_refuses_other_links(link: str, reason: str) -> None:
    with pytest.raises(InvalidLinkError, match=reason):
        validate_link(link)


def test_custom_length_cap() -> None:
    with pytest.raises(InvalidLinkError, match="at most 20"):
        validate_link("https://example.com/long-path", max_length=20)


def test_safe_link_field_type() -> None:
    class Profile(BaseModel):
        website: SafeLink | None = None

    assert Profile(website=" https://example.com ").website == "https://example.com"
    with pytest.raises(PydanticValidationError, match="http and https"):
        Profile(website="javascript:alert(1)")


async def test_outbound_guard_reuses_the_link_rules() -> None:
    with pytest.raises(UnsafeURLError, match="user name or password"):
        await check_outbound_url("https://user:pw@example.com/")
