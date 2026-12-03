"""sane_core.security.html.sanitize_html against known XSS payloads."""

from __future__ import annotations

import pytest

from sane_core.security.html import LINK_REL, sanitize_html

pytestmark = pytest.mark.asvs("V1.3.1")

REL = f'rel="{LINK_REL}"'

# Payloads whose output must keep no tag, attribute or URL that can run script.
PAYLOADS = [
    "<script>alert(1)</script>",
    "<ScRiPt>alert(1)</sCrIpT>",
    "<script src=https://evil.example/x.js></script>",
    "<img src=x onerror=alert(1)>",
    "<IMG SRC=x OnErRoR=alert(1)>",
    "<body onload=alert(1)>",
    "<p onclick=alert(1)>x</p>",
    '<a href="https://ok.example" onmouseover="alert(1)">x</a>',
    "<svg onload=alert(1)>",
    "<svg><script>alert(1)</script></svg>",
    "<svg><a xlink:href='javascript:alert(1)'><text>x</text></a></svg>",
    "<math><mtext><table><mglyph><style><img src=x onerror=alert(1)>",
    '<noscript><p title="</noscript><img src=x onerror=alert(1)>">',
    "<iframe src=javascript:alert(1)></iframe>",
    "<object data=javascript:alert(1)></object>",
    "<embed src=javascript:alert(1)>",
    "<form action=javascript:alert(1)><button>x</button></form>",
    "<details open ontoggle=alert(1)>",
    "<style>@import 'javascript:alert(1)';</style>",
    '<p style="background:url(javascript:alert(1))">x</p>',
    "<base href=javascript:alert(1)//>",
    '<meta http-equiv="refresh" content="0;url=javascript:alert(1)">',
    "<!--<img src=x onerror=alert(1)>-->",
    "<scr<script>ipt>alert(1)</script>",
]

BAD_MARKERS = ("<script", "onerror", "onload", "onclick", "onmouseover", "ontoggle", "javascript:")


@pytest.mark.parametrize("payload", PAYLOADS)
def test_payload_is_neutralised(payload: str) -> None:
    out = sanitize_html(payload).lower()
    for marker in BAD_MARKERS:
        assert marker not in out, (payload, out)
    for tag in ("<svg", "<iframe", "<object", "<embed", "<form", "<style", "<img", "<meta"):
        assert tag not in out, (payload, out)


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        " javascript:alert(1)",
        "jav&#x09;ascript:alert(1)",
        "jav&#x0A;ascript:alert(1)",
        "&#106;avascript:alert(1)",
        "&#x6A;&#x61;&#x76;&#x61;&#x73;&#x63;&#x72;&#x69;&#x70;&#x74;&#x3A;alert(1)",
        "javascript&colon;alert(1)",
        "vbscript:msgbox(1)",
        "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
        "DATA:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "/relative/path",
        "//evil.example/x",
        "ftp://example.com",
    ],
)
def test_link_with_a_bad_url_loses_its_href(href: str) -> None:
    assert sanitize_html(f'<a href="{href}">x</a>') == f"<a {REL}>x</a>"


@pytest.mark.parametrize(
    "href",
    [
        "https://example.com/a?b=c",
        "http://example.com",
        "HTTPS://EXAMPLE.COM",
        "mailto:a@b.example",
    ],
)
def test_link_with_an_allowed_scheme_is_kept(href: str) -> None:
    out = sanitize_html(f'<a href="{href}" title="t" target="_blank" rel="opener">x</a>')
    assert out == f'<a href="{href}" title="t" {REL}>x</a>'


def test_basic_formatting_survives() -> None:
    html = (
        "<h2>Title</h2><p>Some <strong>bold</strong>, <em>italic</em>, <u>u</u>, <s>s</s>, "
        "<code>c</code> and x<sup>2</sup>.</p><blockquote>q</blockquote>"
        "<ul><li>one</li></ul><ol><li>two</li></ol><pre>pre</pre><hr><br>"
    )
    assert sanitize_html(html) == html


def test_style_class_id_and_unknown_tags_are_dropped() -> None:
    out = sanitize_html('<p style="color:red" class="x" id="y">a<span>b</span><mark>c</mark></p>')
    assert out == "<p>abc</p>"


def test_script_and_style_content_is_removed_not_just_the_tag() -> None:
    assert sanitize_html("a<script>alert(1)</script>b<style>p{}</style>c") == "abc"


def test_text_entities_stay_escaped() -> None:
    assert sanitize_html("&lt;script&gt;alert(1)&lt;/script&gt;") == (
        "&lt;script&gt;alert(1)&lt;/script&gt;"
    )
    assert sanitize_html("1 < 2 & 3 > 2") == "1 &lt; 2 &amp; 3 &gt; 2"


def test_images_are_dropped_by_default() -> None:
    assert sanitize_html('<p>a<img src="https://img.example/a.png" alt="x">b</p>') == "<p>ab</p>"


def test_https_image_kept_when_allowed() -> None:
    html = '<img src="https://img.example/a.png" alt="a" title="t" width="10" height="5">'
    assert sanitize_html(html, allow_images=True) == html


def test_image_event_handler_dropped_when_allowed() -> None:
    out = sanitize_html(
        '<img src="https://img.example/a.png" onerror="alert(1)">', allow_images=True
    )
    assert out == '<img src="https://img.example/a.png">'


@pytest.mark.parametrize(
    "src",
    [
        "http://img.example/a.png",
        "//img.example/a.png",
        "/a.png",
        "data:image/svg+xml;base64,PHN2Zy8+",
        "javascript:alert(1)",
        "JAVASCRIPT:alert(1)",
    ],
)
def test_non_https_image_loses_its_src(src: str) -> None:
    assert sanitize_html(f'<img src="{src}">', allow_images=True) == "<img>"


def test_allow_images_does_not_widen_links() -> None:
    out = sanitize_html('<a href="data:text/html,x">x</a>', allow_images=True)
    assert out == f"<a {REL}>x</a>"


def test_empty_input() -> None:
    assert sanitize_html("") == ""


@pytest.mark.parametrize("payload", [*PAYLOADS, '<a href="https://e.example">x</a><p>y</p>'])
def test_idempotent(payload: str) -> None:
    once = sanitize_html(payload)
    assert sanitize_html(once) == once
