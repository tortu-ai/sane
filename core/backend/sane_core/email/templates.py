# SPDX-License-Identifier: Apache-2.0
"""Email templates: one folder per template, one folder per language in it.

A template ``notification`` in English is three files::

    <templates dir>/notification/en/subject.txt
    <templates dir>/notification/en/body.txt
    <templates dir>/notification/en/body.html

They are rendered with the standard library's :class:`string.Template`
(``$name`` or ``${name}``; ``$$`` is a literal dollar sign). Jinja2 is not a
dependency of sane-core, so no new library is needed. Every value is escaped
with :func:`html.escape` before it goes into ``body.html``; the subject and
the text body get the value as given, and the subject is folded onto one
line. A line that starts with ``##`` is a comment and is dropped.

The language is the first of these that has the template: the tag asked for
(``es-MX``), its base language (``es``), then English.
"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from string import Template

from sane_core.email.errors import EmailTemplateError

BUILTIN_TEMPLATES = Path(__file__).parent / "templates"
FALLBACK_LANGUAGE = "en"

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,99}$")
_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
_PARTS = ("subject.txt", "body.txt", "body.html")


@dataclass(frozen=True)
class RenderedEmail:
    """A template rendered for one recipient."""

    template: str
    language: str
    subject: str
    text: str
    html: str


def language_candidates(language: str | None) -> list[str]:
    """The languages to try, most specific first, always ending in English."""
    candidates: list[str] = []
    if language and _LANGUAGE_RE.match(language):
        candidates.append(language)
        base = language.split("-", 1)[0].lower()
        candidates.append(base)
    candidates.append(FALLBACK_LANGUAGE)
    return list(dict.fromkeys(candidates))


def _find(name: str, language: str | None, dirs: Sequence[Path]) -> tuple[str, Path]:
    for candidate in language_candidates(language):
        for root in dirs:
            folder = root / name / candidate
            if all((folder / part).is_file() for part in _PARTS):
                return candidate, folder
    msg = f"No email template {name!r} (looked for {language or FALLBACK_LANGUAGE} and English)."
    raise EmailTemplateError(msg)


def _read(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(line for line in lines if not line.startswith("##"))


def _substitute(source: str, values: Mapping[str, str], *, name: str, part: str) -> str:
    try:
        return Template(source).substitute(values)
    except KeyError as exc:
        msg = f"Email template {name!r} ({part}) needs a value for {exc.args[0]!r}."
        raise EmailTemplateError(msg) from None
    except ValueError:
        msg = f"Email template {name!r} ({part}) has a malformed placeholder."
        raise EmailTemplateError(msg) from None


def render_template(
    name: str,
    context: Mapping[str, object] | None = None,
    *,
    language: str | None = None,
    template_dirs: Sequence[Path] = (),
) -> RenderedEmail:
    """Render template *name* in the best language available for *language*.

    *template_dirs* are searched before Sane's own templates, so an app can
    add templates and override Sane's. Raises :class:`EmailTemplateError`
    when the template is missing or a placeholder has no value.
    """
    if not _NAME_RE.match(name):
        msg = f"Invalid email template name {name!r}."
        raise EmailTemplateError(msg)
    chosen, folder = _find(name, language, [*map(Path, template_dirs), BUILTIN_TEMPLATES])
    plain = {key: str(value) for key, value in (context or {}).items()}
    escaped = {key: html.escape(value, quote=True) for key, value in plain.items()}
    subject = _substitute(_read(folder / "subject.txt"), plain, name=name, part="subject")
    return RenderedEmail(
        template=name,
        language=chosen,
        subject=" ".join(subject.split()),
        text=_substitute(_read(folder / "body.txt"), plain, name=name, part="body.txt"),
        html=_substitute(_read(folder / "body.html"), escaped, name=name, part="body.html"),
    )
