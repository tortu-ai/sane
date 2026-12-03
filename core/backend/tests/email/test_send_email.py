"""send_email: connection choice, SMTP and Resend (network mocked), console, errors."""

from __future__ import annotations

import json
import logging
import smtplib
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.config import Settings, get_settings
from sane_core.connections import crypto
from sane_core.connections.models import Connection, ConnectionType, HealthStatus
from sane_core.connections.schemas import (
    ConnectionCreate,
    GithubPatCredential,
    ResendCredential,
    SmtpCredential,
)
from sane_core.connections.service import ConnectionOwner, create_connection
from sane_core.email import (
    EmailConnectionAmbiguousError,
    EmailConnectionMissingError,
    EmailSendError,
    clear_console_outbox,
    console_outbox,
    send_email,
)
from sane_core.errors import ValidationError
from sane_core.tenancy.models import Tenant

SMTP_PASSWORD = "smtp-pass-do-not-leak-1234"
RESEND_KEY = "re_secret_do_not_leak_5678"
CONTEXT = {"title": "Fire nearby", "message": "A new fire was reported."}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("APP_ID", "bugout")
    get_settings.cache_clear()
    crypto.reset_cache()
    clear_console_outbox()
    yield
    crypto.reset_cache()
    clear_console_outbox()


def _smtp(**overrides: object) -> SmtpCredential:
    fields: dict[str, object] = {
        "host": "smtp.example.com",
        "port": 587,
        "username": "mailer",
        "password": SMTP_PASSWORD,
        "from_address": "Bugout <alerts@bugout.example>",
    }
    fields.update(overrides)
    return SmtpCredential(**fields)  # type: ignore[arg-type]


def _resend() -> ResendCredential:
    return ResendCredential(api_key=RESEND_KEY, from_address="alerts@bugout.example")


async def _connect(
    db: AsyncSession,
    credentials: SmtpCredential | ResendCredential | GithubPatCredential,
    owner: ConnectionOwner | None = None,
    name: str = "mail",
) -> Connection:
    connection = await create_connection(
        db,
        owner=owner or ConnectionOwner.app("bugout"),
        payload=ConnectionCreate(name=name, credentials=credentials),
    )
    await db.commit()
    return connection


class FakeSMTP:
    """Stands in for smtplib.SMTP and SMTP_SSL; records what was called."""

    calls: list[FakeSMTP]
    fail_login = False

    def __init__(self, host: str, port: int, timeout: float, context: object = None) -> None:
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.events: list[str] = []
        self.sent: list[EmailMessage] = []
        type(self).calls.append(self)

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: object) -> None:
        self.events.append("quit")

    def starttls(self, context: object = None) -> None:
        self.events.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.events.append(f"login:{username}:{password}")
        if self.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed")

    def send_message(self, message: EmailMessage) -> None:
        self.events.append("send")
        self.sent.append(message)


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> dict[str, type[FakeSMTP]]:
    class Plain(FakeSMTP):
        calls: list[FakeSMTP] = []  # noqa: RUF012

    class Ssl(FakeSMTP):
        calls: list[FakeSMTP] = []  # noqa: RUF012

    monkeypatch.setattr("sane_core.email.backends.smtplib.SMTP", Plain)
    monkeypatch.setattr("sane_core.email.backends.smtplib.SMTP_SSL", Ssl)
    return {"plain": Plain, "ssl": Ssl}


def _mock_resend(monkeypatch: pytest.MonkeyPatch, status: int = 200) -> dict[str, object]:
    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.read())
        return httpx.Response(status, json={"id": "re_msg_1"})

    transport = httpx.MockTransport(_handler)

    class _PatchedClient(httpx.AsyncClient):
        def __init__(self, *args: object, **kwargs: object) -> None:
            kwargs["transport"] = transport  # type: ignore[assignment]
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("sane_core.auth.email.resend.httpx.AsyncClient", _PatchedClient)
    return captured


# ---------------------------------------------------------------------------
# SMTP
# ---------------------------------------------------------------------------


async def test_smtp_starttls_sends_text_and_html(
    db_session: AsyncSession, fake_smtp: dict[str, type[FakeSMTP]]
) -> None:
    connection = await _connect(db_session, _smtp())

    sent = await send_email(
        db_session, to="ana@example.com", template="notification", context=CONTEXT
    )

    assert (sent.backend, sent.connection_id, sent.language) == ("smtp", connection.id, "en")
    [client] = fake_smtp["plain"].calls
    assert fake_smtp["ssl"].calls == []
    assert (client.host, client.port) == ("smtp.example.com", 587)
    assert client.events == ["starttls", f"login:mailer:{SMTP_PASSWORD}", "send", "quit"]
    [message] = client.sent
    assert message["From"] == "Bugout <alerts@bugout.example>"
    assert message["To"] == "ana@example.com"
    assert message["Subject"] == "Fire nearby"
    assert message["Message-ID"].endswith("@bugout.example>")
    text = message.get_body(preferencelist=("plain",))
    html = message.get_body(preferencelist=("html",))
    assert text is not None
    assert html is not None
    assert "A new fire was reported." in text.get_content()
    assert "<p>A new fire was reported.</p>" in html.get_content()

    await db_session.refresh(connection)
    assert connection.health_status == HealthStatus.OK
    assert connection.last_used_at is not None


async def test_smtp_tls_connects_with_ssl_and_skips_starttls(
    db_session: AsyncSession, fake_smtp: dict[str, type[FakeSMTP]]
) -> None:
    await _connect(db_session, _smtp(port=465, security="tls"))

    await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)

    assert fake_smtp["plain"].calls == []
    [client] = fake_smtp["ssl"].calls
    assert client.port == 465
    assert client.context is not None
    assert client.events == [f"login:mailer:{SMTP_PASSWORD}", "send", "quit"]


async def test_smtp_failure_marks_connection_failed_without_leaking_the_password(
    db_session: AsyncSession,
    fake_smtp: dict[str, type[FakeSMTP]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_smtp["plain"].fail_login = True
    connection = await _connect(db_session, _smtp())

    with caplog.at_level(logging.DEBUG), pytest.raises(EmailSendError) as info:
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)

    assert "SMTPAuthenticationError" in str(info.value)
    assert SMTP_PASSWORD not in str(info.value)
    assert info.value.__cause__ is None
    assert info.value.__suppress_context__ is True
    assert SMTP_PASSWORD not in caplog.text
    assert info.value.status == 502
    await db_session.refresh(connection)
    assert connection.health_status == HealthStatus.FAILED
    assert connection.last_used_at is not None


async def test_unreachable_smtp_server_is_a_send_error(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _refuse(*_args: object, **_kwargs: object) -> None:
        raise ConnectionRefusedError(111, "Connection refused")

    monkeypatch.setattr("sane_core.email.backends.smtplib.SMTP", _refuse)
    await _connect(db_session, _smtp())

    with pytest.raises(EmailSendError, match="ConnectionRefusedError"):
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)


# ---------------------------------------------------------------------------
# Resend
# ---------------------------------------------------------------------------


async def test_resend_posts_the_rendered_message(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured = _mock_resend(monkeypatch)
    connection = await _connect(db_session, _resend())

    sent = await send_email(
        db_session, to="ana@example.com", template="notification", context=CONTEXT
    )

    assert (sent.backend, sent.connection_id) == ("resend", connection.id)
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["auth"] == f"Bearer {RESEND_KEY}"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["from"] == "alerts@bugout.example"
    assert body["to"] == ["ana@example.com"]
    assert body["subject"] == "Fire nearby"
    assert "A new fire was reported." in body["text"]
    assert "<p>A new fire was reported.</p>" in body["html"]
    await db_session.refresh(connection)
    assert connection.health_status == HealthStatus.OK


async def test_resend_failure_marks_connection_failed_without_leaking_the_key(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _mock_resend(monkeypatch, status=401)
    connection = await _connect(db_session, _resend())

    with caplog.at_level(logging.DEBUG), pytest.raises(EmailSendError) as info:
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)

    assert "HTTPStatusError" in str(info.value)
    assert RESEND_KEY not in str(info.value)
    assert RESEND_KEY not in caplog.text
    await db_session.refresh(connection)
    assert connection.health_status == HealthStatus.FAILED


async def test_undecryptable_credentials_are_a_send_error(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = await _connect(db_session, _resend())
    # A different key can't read the stored secret.
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()

    with pytest.raises(EmailSendError, match="CredentialTamperError"):
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)
    await db_session.refresh(connection)
    assert connection.health_status == HealthStatus.FAILED


# ---------------------------------------------------------------------------
# Choosing the connection
# ---------------------------------------------------------------------------


async def test_group_connection_is_used_when_a_group_is_given(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured = _mock_resend(monkeypatch)
    group = Tenant(slug="family")
    db_session.add(group)
    await db_session.flush()
    await _connect(db_session, _smtp())  # the app's, not used here
    ours = await _connect(db_session, _resend(), owner=ConnectionOwner.group(group.id))

    sent = await send_email(
        db_session,
        to="ana@example.com",
        template="notification",
        context=CONTEXT,
        group_id=group.id,
    )

    assert sent.connection_id == ours.id
    assert captured["auth"] == f"Bearer {RESEND_KEY}"


async def test_group_without_an_email_connection_is_missing(db_session: AsyncSession) -> None:
    await _connect(db_session, _resend())  # the app has one; the group doesn't
    with pytest.raises(EmailConnectionMissingError, match="group"):
        await send_email(
            db_session,
            to="ana@example.com",
            template="notification",
            context=CONTEXT,
            group_id="g1",
        )


async def test_missing_app_connection_is_an_error(db_session: AsyncSession) -> None:
    # A connection of another type doesn't count.
    await _connect(db_session, GithubPatCredential(token="ghp_example_1234567890"))
    with pytest.raises(EmailConnectionMissingError) as info:
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)
    assert info.value.status == 503
    assert "app:bugout" in str(info.value)


async def test_no_app_id_is_an_error(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ID", "")
    get_settings.cache_clear()
    with pytest.raises(EmailConnectionMissingError, match="No app id") as info:
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)
    assert info.value.hint == "Set APP_ID, or pass app_id or group_id."


async def test_app_id_argument_overrides_the_setting(
    db_session: AsyncSession, fake_smtp: dict[str, type[FakeSMTP]]
) -> None:
    other = await _connect(db_session, _smtp(), owner=ConnectionOwner.app("stax"))
    sent = await send_email(
        db_session, to="ana@example.com", template="notification", context=CONTEXT, app_id="stax"
    )
    assert sent.connection_id == other.id


async def test_several_connections_need_a_name(
    db_session: AsyncSession, fake_smtp: dict[str, type[FakeSMTP]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _mock_resend(monkeypatch)
    await _connect(db_session, _smtp(), name="smtp")
    resend = await _connect(db_session, _resend(), name="resend")

    with pytest.raises(EmailConnectionAmbiguousError):
        await send_email(db_session, to="ana@example.com", template="notification", context=CONTEXT)

    sent = await send_email(
        db_session,
        to="ana@example.com",
        template="notification",
        context=CONTEXT,
        connection_name="resend",
    )
    assert sent.connection_id == resend.id
    with pytest.raises(EmailConnectionMissingError, match="called 'nope'"):
        await send_email(
            db_session,
            to="ana@example.com",
            template="notification",
            context=CONTEXT,
            connection_name="nope",
        )


# ---------------------------------------------------------------------------
# Recipient and language
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("preferred", "expected"), [("es-MX", "es"), ("fr", "fr"), (None, "en"), ("en", "en")]
)
async def test_language_follows_the_users_preference(
    db_session: AsyncSession,
    fake_smtp: dict[str, type[FakeSMTP]],
    preferred: str | None,
    expected: str,
) -> None:
    user = await create_user(db_session, email="ana@example.com", password="password123!")
    user.preferred_language = preferred
    await _connect(db_session, _smtp())

    sent = await send_email(db_session, to=user, template="notification", context=CONTEXT)

    assert sent.language == expected
    [client] = fake_smtp["plain"].calls
    assert client.sent[0]["To"] == "ana@example.com"


async def test_explicit_language_wins_over_the_preference(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EMAIL_BACKEND", "console")
    get_settings.cache_clear()
    user = await create_user(db_session, email="ana@example.com", password="password123!")
    user.preferred_language = "es"
    sent = await send_email(
        db_session, to=user, template="notification", context=CONTEXT, language="fr"
    )
    assert sent.language == "fr"


@pytest.mark.parametrize("bad", ["not-an-address", "a@example.com\r\nBcc: x@evil.test", ""])
async def test_bad_recipient_is_refused(db_session: AsyncSession, bad: str) -> None:
    with pytest.raises(ValidationError, match="not a valid email address"):
        await send_email(db_session, to=bad, template="notification", context=CONTEXT)


# ---------------------------------------------------------------------------
# Console backend
# ---------------------------------------------------------------------------


async def test_console_backend_needs_no_connection_and_sends_nothing(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    fake_smtp: dict[str, type[FakeSMTP]],
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("EMAIL_BACKEND", "console")
    get_settings.cache_clear()

    with caplog.at_level(logging.INFO, logger="sane_core.email.backends"):
        sent = await send_email(
            db_session,
            to="ana@example.com",
            template="notification",
            context={"title": "<Hi>", "message": "m"},
            language="es",
        )

    assert (sent.backend, sent.connection_id, sent.language) == ("console", None, "es")
    assert fake_smtp["plain"].calls == []
    [message] = console_outbox()
    assert (message.to, message.subject, message.template) == (
        "ana@example.com",
        "<Hi>",
        "notification",
    )
    assert "<h1>&lt;Hi&gt;</h1>" in message.html
    assert "email.console_send to=ana@example.com" in caplog.text
    clear_console_outbox()
    assert console_outbox() == []


def test_console_backend_is_refused_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://sane.example")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("EMAIL_BACKEND", "console")
    with pytest.raises(Exception, match="EMAIL_BACKEND=console"):
        Settings(_env_file=None)  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# Credential shapes
# ---------------------------------------------------------------------------


def test_email_credentials_are_connection_types() -> None:
    assert _smtp().type is ConnectionType.SMTP
    assert _resend().type is ConnectionType.RESEND
    assert _smtp().security == "starttls"


@pytest.mark.parametrize("bad", ["nobody", "a@example.com\nBcc: x@evil.test", "Name <nobody>"])
def test_from_address_must_be_an_address(bad: str) -> None:
    with pytest.raises(ValueError, match="Must be an email address"):
        _smtp(from_address=bad)


def test_connection_repr_and_api_never_show_email_secrets() -> None:
    dumped = ConnectionCreate(name="mail", credentials=_smtp()).model_dump_json()
    # The payload holds the secret (it is encrypted before storage); the
    # stored row's repr never does.
    assert SMTP_PASSWORD in dumped
    row = Connection(
        id="c1",
        owner_kind="app",
        owner_id="bugout",
        provider_type=ConnectionType.SMTP,
        name="mail",
        encrypted_credentials=crypto.encrypt(dumped),
    )
    assert SMTP_PASSWORD not in repr(row)
