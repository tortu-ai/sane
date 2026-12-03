# SPDX-License-Identifier: Apache-2.0
"""The ways a rendered email leaves: SMTP, Resend, or the console.

SMTP uses the standard library's :mod:`smtplib`, run in a worker thread so
it doesn't block the event loop. Resend reuses the sign-in mail's sender
(:class:`sane_core.auth.email.resend.ResendMagicLinkProvider`), one httpx
POST. The console backend sends nothing: it logs the message and keeps it
in memory, for development and tests.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from sane_core.auth.email.resend import ResendMagicLinkProvider
from sane_core.connections.schemas import ResendCredential, SmtpCredential
from sane_core.email.templates import RenderedEmail

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15.0


def build_message(from_address: str, to: str, rendered: RenderedEmail) -> EmailMessage:
    """A multipart/alternative message with the text body first, HTML second."""
    message = EmailMessage()
    message["From"] = from_address
    message["To"] = to
    message["Subject"] = rendered.subject
    message["Date"] = formatdate(localtime=False)
    domain = parseaddr(from_address)[1].rpartition("@")[2] or None
    message["Message-ID"] = make_msgid(domain=domain)
    message.set_content(rendered.text)
    message.add_alternative(rendered.html, subtype="html")
    return message


def _smtp_send_blocking(credentials: SmtpCredential, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    client: smtplib.SMTP
    if credentials.security == "tls":
        client = smtplib.SMTP_SSL(
            credentials.host, credentials.port, timeout=SMTP_TIMEOUT_SECONDS, context=context
        )
    else:
        client = smtplib.SMTP(credentials.host, credentials.port, timeout=SMTP_TIMEOUT_SECONDS)
    with client:
        if credentials.security == "starttls":
            client.starttls(context=context)
        client.login(credentials.username, credentials.password)
        client.send_message(message)


async def send_smtp(credentials: SmtpCredential, to: str, rendered: RenderedEmail) -> None:
    """Send through an SMTP server. Raises :class:`smtplib.SMTPException` or ``OSError``."""
    message = build_message(credentials.from_address, to, rendered)
    await asyncio.to_thread(_smtp_send_blocking, credentials, message)


async def send_resend(credentials: ResendCredential, to: str, rendered: RenderedEmail) -> None:
    """Send through Resend's API. Raises :class:`httpx.HTTPError` on failure."""
    sender = ResendMagicLinkProvider(
        api_key=credentials.api_key, email_from=credentials.from_address
    )
    await sender.send_message(to, subject=rendered.subject, text=rendered.text, html=rendered.html)


# ---------------------------------------------------------------------------
# Console
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConsoleEmail:
    """One message the console backend would have sent."""

    to: str
    subject: str
    text: str
    html: str
    template: str
    language: str


_OUTBOX: deque[ConsoleEmail] = deque(maxlen=100)


def console_outbox() -> list[ConsoleEmail]:
    """The last 100 messages the console backend logged, oldest first."""
    return list(_OUTBOX)


def clear_console_outbox() -> None:
    """Forget every message in the console outbox (for tests)."""
    _OUTBOX.clear()


def send_console(to: str, rendered: RenderedEmail) -> None:
    """Log the message and keep it in the outbox instead of sending it."""
    _OUTBOX.append(
        ConsoleEmail(
            to=to,
            subject=rendered.subject,
            text=rendered.text,
            html=rendered.html,
            template=rendered.template,
            language=rendered.language,
        )
    )
    logger.info(
        "email.console_send to=%s template=%s language=%s subject=%s text=%s",
        to,
        rendered.template,
        rendered.language,
        rendered.subject,
        rendered.text,
    )
