"""The one HTML sanitizer and its two profiles (sane_core.security.html).

Pins what each profile keeps, so a change to either allowlist shows up here:
USER_HTML (``sanitize_html``, HTML a user typed) and POST_BODY
(``sane_core.render.SafeHtml`` / ``sane_core.render.sanitize_html``, post
bodies). The differences between them are tested one by one.
"""

from __future__ import annotations

import pytest

from sane_core import render
from sane_core.security import html
from sane_core.security.html import (
    LINK_REL,
    POST_BODY,
    USER_HTML,
    USER_HTML_WITH_IMAGES,
    HtmlProfile,
    sanitize,
    sanitize_html,
    url_allowed,
)
from tests.test_security_html import BAD_MARKERS, PAYLOADS

pytestmark = pytest.mark.asvs("V1.3.1")

REL = f'rel="{LINK_REL}"'

USER_TAGS = {
    "a", "b", "blockquote", "br", "code", "del", "em", "h1", "h2", "h3", "h4", "h5", "h6",
    "hr", "i", "li", "ol", "p", "pre", "s", "strong", "sub", "sup", "u", "ul",
}  # fmt: skip
POST_ONLY_TAGS = {
    "abbr", "div", "figcaption", "figure", "img", "mark", "small", "span",
    "table", "tbody", "td", "th", "thead", "tr",
}  # fmt: skip


def post(value: str) -> str:
    return sanitize(value, POST_BODY)


# ---------------------------------------------------------------------------
# The allowlists, pinned
# ---------------------------------------------------------------------------


def test_user_html_allowlist() -> None:
    assert USER_HTML.tags == USER_TAGS
    assert dict(USER_HTML.attributes) == {"a": {"href", "title"}}
    assert USER_HTML.link_schemes == {"http", "https", "mailto"}
    assert USER_HTML.image_schemes == frozenset()
    assert USER_HTML.relative_urls is False


def test_user_html_with_images_allowlist() -> None:
    assert USER_HTML_WITH_IMAGES.tags == USER_TAGS | {"img"}
    assert dict(USER_HTML_WITH_IMAGES.attributes) == {
        "a": {"href", "title"},
        "img": {"src", "alt", "title", "width", "height"},
    }
    assert USER_HTML_WITH_IMAGES.link_schemes == {"http", "https", "mailto"}
    assert USER_HTML_WITH_IMAGES.image_schemes == {"https"}
    assert USER_HTML_WITH_IMAGES.relative_urls is False


def test_post_body_allowlist() -> None:
    assert POST_BODY.tags == USER_TAGS | POST_ONLY_TAGS
    assert dict(POST_BODY.attributes) == {
        "a": {"href", "title"},
        "img": {"src", "alt", "title", "width", "height"},
        "td": {"colspan", "rowspan"},
        "th": {"colspan", "rowspan", "scope"},
    }
    assert POST_BODY.link_schemes == {"http", "https", "mailto"}
    assert POST_BODY.image_schemes == {"http", "https", "mailto"}
    assert POST_BODY.relative_urls is True


def test_render_names_come_from_the_post_body_profile() -> None:
    assert POST_BODY.tags == render.ALLOWED_TAGS
    assert POST_BODY.attributes == render.ALLOWED_ATTRIBUTES
    assert {"http", "https", "mailto"} == render.ALLOWED_URL_SCHEMES
    sample = '<p>a<img src="/a.png"><a href="//e.example">x</a><script>y</script></p>'
    assert render.sanitize_html(sample) == post(sample)
    assert render.SafeHtml(sample) == post(sample)


def test_user_html_names_come_from_the_user_profile() -> None:
    assert USER_HTML.tags == html.ALLOWED_TAGS
    assert USER_HTML.attributes == html.ALLOWED_ATTRIBUTES


def test_allowlists_are_read_only() -> None:
    with pytest.raises(TypeError):
        POST_BODY.attributes["a"] = frozenset({"onclick"})  # type: ignore[index]
    with pytest.raises(AttributeError):
        POST_BODY.tags.add("script")  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Tags: post bodies keep more
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tag", sorted(POST_ONLY_TAGS - {"img", "table", "tbody", "td", "th", "thead", "tr"})
)
def test_post_only_tag_kept_in_post_body_dropped_in_user_html(tag: str) -> None:
    value = f"<{tag}>x</{tag}>"
    assert post(value) == value
    assert sanitize_html(value) == "x"


def test_table_kept_in_post_body_flattened_in_user_html() -> None:
    table = (
        '<table><thead><tr><th scope="col" colspan="2" rowspan="1">h</th></tr></thead>'
        '<tbody><tr><td colspan="2" rowspan="3">d</td></tr></tbody></table>'
    )
    assert post(table) == table
    assert sanitize_html(table) == "hd"


@pytest.mark.parametrize("tag", sorted(USER_TAGS - {"a", "br", "hr"}))
def test_shared_tags_kept_by_both(tag: str) -> None:
    value = f"<{tag}>x</{tag}>"
    assert post(value) == value
    assert sanitize_html(value) == value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("<script>x</script>", ""),
        ("<style>p{}</style>", ""),
        ("<svg><b>x</b></svg>", "<b>x</b>"),
        ("<iframe>x</iframe>", "x"),
        ("<form><input>x</form>", "x"),
        ("<video>x</video>", "x"),
        ("<details><summary>x</summary></details>", "x"),
        ("<q>x</q>", "x"),
        ("<font>x</font>", "x"),
    ],
)
def test_tags_neither_profile_keeps(value: str, expected: str) -> None:
    assert post(value) == expected
    assert sanitize_html(value, allow_images=True) == expected


# ---------------------------------------------------------------------------
# Attributes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tag", ["p", "h2", "a", "li"])
def test_title_and_lang_kept_on_every_tag_in_both(tag: str) -> None:
    # nh3 keeps title and lang on every allowed tag; it has no switch for it.
    out_post = post(f'<{tag} title="t" lang="en">x</{tag}>')
    out_user = sanitize_html(f'<{tag} title="t" lang="en">x</{tag}>')
    for out in (out_post, out_user):
        assert 'title="t"' in out
        assert 'lang="en"' in out


@pytest.mark.parametrize(
    "attribute",
    [
        'style="color:red"',
        'class="c"',
        'id="i"',
        'onclick="alert(1)"',
        'dir="rtl"',
        'data-x="1"',
        'name="n"',
        'target="_blank"',
        'cite="https://e.example"',
    ],
)
def test_attributes_neither_profile_keeps(attribute: str) -> None:
    assert post(f"<p {attribute}>x</p>") == "<p>x</p>"
    assert sanitize_html(f"<p {attribute}>x</p>") == "<p>x</p>"
    assert post(f"<div {attribute}>x</div>") == "<div>x</div>"


def test_table_cell_attributes_in_post_body() -> None:
    cell = '<table><tbody><tr><td colspan="2" rowspan="2" scope="x">a</td></tr></tbody></table>'
    assert post(cell) == (
        '<table><tbody><tr><td colspan="2" rowspan="2">a</td></tr></tbody></table>'
    )


def test_both_force_rel_and_drop_target() -> None:
    value = '<a href="https://e.example" target="_blank" rel="opener">x</a>'
    expected = f'<a href="https://e.example" {REL}>x</a>'
    assert post(value) == expected
    assert sanitize_html(value) == expected


def test_both_drop_comments() -> None:
    assert post("<!-- c --><p>a</p>") == "<p>a</p>"
    assert sanitize_html("<!-- c --><p>a</p>") == "<p>a</p>"


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("href", ["/path", "page/2", "../up", "?q=1", "#section", ""])
def test_relative_link_kept_in_post_body_dropped_in_user_html(href: str) -> None:
    value = f'<a href="{href}">x</a>'
    assert post(value) == f'<a href="{href}" {REL}>x</a>'
    assert sanitize_html(value) == f"<a {REL}>x</a>"


@pytest.mark.asvs("V1.2.2")
@pytest.mark.parametrize(
    "href",
    [
        "//evil.example/x",
        "///evil.example",
        " //evil.example",
        "/\\evil.example",
        "\\\\evil.example",
        "\\/evil.example",
        "/&#x5c;evil.example",
        "/\t/evil.example",
        "\t//evil.example",
        "/\n/evil.example",
    ],
)
def test_link_that_leaves_the_site_dropped_in_both(href: str) -> None:
    # Post bodies kept these before one sanitizer; a browser follows each of
    # them to evil.example although it reads as a relative link.
    value = f'<a href="{href}">x</a>'
    assert post(value) == f"<a {REL}>x</a>"
    assert sanitize_html(value) == f"<a {REL}>x</a>"


@pytest.mark.parametrize(
    "href",
    ["https://e.example/a?b=c", "http://e.example", "HTTPS://E.EXAMPLE", "mailto:a@b.example"],
)
def test_absolute_link_kept_in_both(href: str) -> None:
    value = f'<a href="{href}">x</a>'
    assert post(value) == f'<a href="{href}" {REL}>x</a>'
    assert sanitize_html(value) == f'<a href="{href}" {REL}>x</a>'


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "&#106;avascript:alert(1)",
        "jav&#x09;ascript:alert(1)",
        "vbscript:x",
        "data:text/html,x",
        "ftp://e.example",
        "tel:123",
        "file:///etc/passwd",
    ],
)
def test_other_link_schemes_dropped_in_both(href: str) -> None:
    value = f'<a href="{href}">x</a>'
    assert post(value) == f"<a {REL}>x</a>"
    assert sanitize_html(value) == f"<a {REL}>x</a>"


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------


def test_images_dropped_by_user_html_kept_by_post_body() -> None:
    value = '<p>a<img src="https://i.example/a.png" alt="x" width="1" height="2">b</p>'
    assert post(value) == value
    assert sanitize_html(value) == "<p>ab</p>"


@pytest.mark.parametrize("src", ["http://i.example/a.png", "/a.png", "a.png", "mailto:a@b"])
def test_image_source_kept_in_post_body_only(src: str) -> None:
    value = f'<img src="{src}">'
    assert post(value) == value
    assert sanitize_html(value, allow_images=True) == "<img>"


@pytest.mark.parametrize(
    "src",
    [
        "//i.example/a.png",
        "/\\i.example/a.png",
        "data:image/png;base64,AA",
        "javascript:alert(1)",
        "ftp://i.example/a.png",
    ],
)
def test_image_source_dropped_in_both(src: str) -> None:
    value = f'<img src="{src}">'
    assert post(value) == "<img>"
    assert sanitize_html(value, allow_images=True) == "<img>"


def test_https_image_kept_in_both() -> None:
    value = '<img src="https://i.example/a.png" alt="a" title="t" width="1" height="2">'
    assert post(value) == value
    assert sanitize_html(value, allow_images=True) == value


def test_image_extra_url_attributes_dropped_in_both() -> None:
    value = '<img src="https://i.example/a.png" srcset="javascript:x 1x" longdesc="javascript:x">'
    assert post(value) == '<img src="https://i.example/a.png">'
    assert sanitize_html(value, allow_images=True) == '<img src="https://i.example/a.png">'


# ---------------------------------------------------------------------------
# Known XSS payloads through the post-body profile
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("payload", PAYLOADS)
def test_post_body_neutralises_payload(payload: str) -> None:
    out = post(payload).lower()
    for marker in BAD_MARKERS:
        assert marker not in out, (payload, out)
    for tag in ("<svg", "<iframe", "<object", "<embed", "<form", "<style", "<meta"):
        assert tag not in out, (payload, out)


@pytest.mark.parametrize("payload", [*PAYLOADS, '<a href="/x">y</a><img src="/a.png">'])
def test_post_body_idempotent(payload: str) -> None:
    once = post(payload)
    assert post(once) == once


def test_empty_input() -> None:
    assert post("") == ""


# ---------------------------------------------------------------------------
# url_allowed and profile checks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "relative", "expected"),
    [
        ("https://e.example", False, True),
        ("HTTPS://e.example", False, True),
        ("  https://e.example", False, True),
        ("ftp://e.example", True, False),
        ("/path", True, True),
        ("/path", False, False),
        ("/a:b", True, True),
        ("/a:b", False, False),
        ("ht\ttps://e.example", False, False),
        ("//e.example", True, False),
        ("\\\\e.example", True, False),
        ("\x01//e.example", True, False),
    ],
)
def test_url_allowed(url: str, relative: bool, expected: bool) -> None:
    schemes = frozenset({"http", "https"})
    assert url_allowed(url, schemes, relative=relative) is expected


def test_profile_refuses_attributes_for_a_dropped_tag() -> None:
    with pytest.raises(ValueError, match="tags it drops"):
        HtmlProfile(
            name="bad",
            tags=frozenset({"p"}),
            attributes={"img": frozenset({"src"})},
            link_schemes=frozenset(),
        )


def test_profile_refuses_rel_on_links() -> None:
    with pytest.raises(ValueError, match="rel"):
        HtmlProfile(
            name="bad",
            tags=frozenset({"a"}),
            attributes={"a": frozenset({"href", "rel"})},
            link_schemes=frozenset({"https"}),
        )


def test_profile_refuses_images_without_a_scheme() -> None:
    with pytest.raises(ValueError, match="image scheme"):
        HtmlProfile(
            name="bad",
            tags=frozenset({"img"}),
            attributes={"img": frozenset({"src"})},
            link_schemes=frozenset(),
        )
