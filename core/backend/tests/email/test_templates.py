"""Email templates: language fallback, escaping, errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from sane_core.email import EmailTemplateError, render_template
from sane_core.email.templates import BUILTIN_TEMPLATES, language_candidates

CONTEXT = {"title": "Fire nearby", "message": "A new fire was reported."}


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_sample_template_ships_in_three_languages(language: str) -> None:
    rendered = render_template("notification", CONTEXT, language=language)
    assert rendered.language == language
    assert rendered.subject == "Fire nearby"
    assert "A new fire was reported." in rendered.text
    assert "<p>A new fire was reported.</p>" in rendered.html
    assert f'<html lang="{language}">' in rendered.html


@pytest.mark.parametrize("language", ["es", "fr"])
def test_machine_translation_comments_are_dropped(language: str) -> None:
    for part in ("subject.txt", "body.txt", "body.html"):
        source = (BUILTIN_TEMPLATES / "notification" / language / part).read_text("utf-8")
        assert "## Machine translation" in source
    rendered = render_template("notification", CONTEXT, language=language)
    assert "##" not in rendered.subject + rendered.text + rendered.html


@pytest.mark.parametrize(
    ("asked", "used"),
    [("es-MX", "es"), ("fr-CA", "fr"), ("de", "en"), ("pt-BR", "en"), (None, "en"), ("", "en")],
)
def test_language_falls_back_to_base_then_english(asked: str | None, used: str) -> None:
    assert render_template("notification", CONTEXT, language=asked).language == used


def test_language_candidates() -> None:
    assert language_candidates("es-MX") == ["es-MX", "es", "en"]
    assert language_candidates("en") == ["en"]
    assert language_candidates("not a tag!") == ["en"]


def test_html_body_escapes_values_and_text_does_not() -> None:
    rendered = render_template(
        "notification",
        {"title": "<script>x</script>", "message": 'Tom & "Jerry" <b>'},
        language="en",
    )
    assert "<script>" not in rendered.html
    assert "&lt;script&gt;x&lt;/script&gt;" in rendered.html
    assert "Tom &amp; &quot;Jerry&quot; &lt;b&gt;" in rendered.html
    assert 'Tom & "Jerry" <b>' in rendered.text
    assert rendered.subject == "<script>x</script>"


def test_subject_is_folded_onto_one_line() -> None:
    rendered = render_template(
        "notification", {"title": "One\r\nBcc: x@evil.test", "message": "m"}, language="en"
    )
    assert rendered.subject == "One Bcc: x@evil.test"
    assert "\n" not in rendered.subject


def test_missing_value_is_a_template_error() -> None:
    with pytest.raises(EmailTemplateError, match="'message'"):
        render_template("notification", {"title": "t"}, language="en")


def test_unknown_template_is_a_template_error() -> None:
    with pytest.raises(EmailTemplateError, match="No email template 'nope'"):
        render_template("nope", CONTEXT)


@pytest.mark.parametrize("name", ["../notification", "Notification", "", "a/b"])
def test_template_name_cannot_leave_the_folder(name: str) -> None:
    with pytest.raises(EmailTemplateError, match="Invalid email template name"):
        render_template(name, CONTEXT)


def _write(root: Path, name: str, language: str, subject: str, body: str = "$x") -> None:
    folder = root / name / language
    folder.mkdir(parents=True)
    (folder / "subject.txt").write_text(subject, "utf-8")
    (folder / "body.txt").write_text(body, "utf-8")
    (folder / "body.html").write_text(f"<p>{body}</p>", "utf-8")


def test_app_templates_come_first_and_add_new_ones(tmp_path: Path) -> None:
    _write(tmp_path, "notification", "en", "App's own $title", body="$message")
    _write(tmp_path, "welcome", "en", "Welcome")
    _write(tmp_path, "welcome", "es", "Bienvenida")

    overridden = render_template("notification", CONTEXT, template_dirs=[tmp_path])
    assert overridden.subject == "App's own Fire nearby"
    # The app has no French notification, so Sane's own French one is used.
    french = render_template("notification", CONTEXT, language="fr", template_dirs=[tmp_path])
    assert french.language == "fr"
    assert french.subject == "Fire nearby"

    welcome = render_template("welcome", {"x": "1"}, language="es-AR", template_dirs=[tmp_path])
    assert (welcome.subject, welcome.text, welcome.html) == ("Bienvenida", "1", "<p>1</p>")


def test_template_missing_a_part_is_skipped(tmp_path: Path) -> None:
    _write(tmp_path, "partial", "es", "Hola")
    (tmp_path / "partial" / "es" / "body.html").unlink()
    _write(tmp_path, "partial", "en", "Hello")
    assert (
        render_template("partial", {"x": "1"}, language="es", template_dirs=[tmp_path]).language
        == "en"
    )


def test_malformed_placeholder_is_a_template_error(tmp_path: Path) -> None:
    _write(tmp_path, "broken", "en", "Price: $")
    with pytest.raises(EmailTemplateError, match="malformed placeholder"):
        render_template("broken", {"x": "1"}, template_dirs=[tmp_path])
