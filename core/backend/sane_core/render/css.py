"""Theme-CSS validation + the ``SafeCssTokens`` gate type.

Structural half of the render gate for theme tokens (audit F3 — theme token
injection). Theme values reach the browser as CSS custom properties, so an
attacker-controlled value is a CSS-injection / UI-redress / data-exfil vector
(``expression()``, ``url(//evil)`` exfil, ``@import``, ``javascript:`` on a
property that later feeds a URL, or breaking out of the declaration with
``;``/``{``).

The validator is *allowlist-first*: a value must match a tight character class
(letters, digits, whitespace, and the punctuation OKLCH/rgb/hsl/length values
need — ``# % . , ( ) / _ -``). That character class alone excludes ``:`` (kills
every ``scheme:`` URL), ``@`` (kills ``@import``), ``;`` / ``{`` / ``}`` (kills
declaration break-out), and ``< > " ' \\`` (kills markup / quote escapes).
A short denylist then rejects the dangerous *function names* that survive the
character class (``url(``, ``expression``, ``image-set``, ``-binding``).

A ``SafeCssTokens`` field re-runs this validation on every model construction,
so any response model carrying theme tokens is gated by type.
"""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator

# Keys: CSS custom properties only.
_VALID_KEY = re.compile(r"^--[a-z0-9][a-z0-9-]*$")

# Values: allowlisted character class. Note the deliberate ABSENCE of
# ``: ; { } @ < > " ' \`` — each of those is an injection primitive.
_VALID_VALUE = re.compile(r"^[A-Za-z0-9 #%.,()/_-]+$")

_MAX_VALUE_LEN = 200

# Function names / tokens that are inside the allowed character class yet remain
# dangerous. Compared against a whitespace-stripped, lower-cased copy of the
# value so ``URL ( //evil )`` and ``EXPRESSION`` are both caught.
_DENY_SUBSTRINGS: tuple[str, ...] = (
    "url(",
    "expression",
    "image-set",
    "-binding",
    "javascript",
    "vbscript",
)


class InvalidCssToken(ValueError):
    """Raised when a theme token key or value fails the allowlist."""


def validate_css_token(key: str, value: str) -> None:
    """Raise :class:`InvalidCssToken` unless ``key``/``value`` are safe.

    Pure predicate — does not transform the value (valid CSS round-trips
    byte-for-byte, which the theme round-trip tests rely on).
    """
    if not _VALID_KEY.match(key):
        raise InvalidCssToken(f"Invalid token key {key!r}: must match --[a-z0-9][a-z0-9-]*")
    if not isinstance(value, str):
        raise InvalidCssToken(f"Token value for {key!r} must be a string")
    if len(value) > _MAX_VALUE_LEN:
        raise InvalidCssToken(f"Token value for {key!r} exceeds {_MAX_VALUE_LEN} characters")
    if not _VALID_VALUE.match(value):
        raise InvalidCssToken(
            f"Token value for {key!r} contains disallowed characters. Allowed: "
            "letters, digits, whitespace and # % . , ( ) / _ - "
            "(no ':', ';', '{', '}', '@', '<', '>', quotes or backslash)."
        )
    collapsed = value.replace(" ", "").lower()
    for bad in _DENY_SUBSTRINGS:
        if bad in collapsed:
            raise InvalidCssToken(
                f"Token value for {key!r} contains a disallowed CSS construct: {bad!r}"
            )


def validate_css_tokens(tokens: dict[str, str]) -> dict[str, str]:
    """Validate an entire token map; return it unchanged if every entry passes."""
    for key, value in tokens.items():
        validate_css_token(key, value)
    return tokens


# A ``dict[str, str]`` whose every entry is validated on model construction.
# Typing a field ``SafeCssTokens`` makes the theme-CSS gate structural: the
# value cannot be serialized into a response without passing validation.
SafeCssTokens = Annotated[dict[str, str], AfterValidator(validate_css_tokens)]
