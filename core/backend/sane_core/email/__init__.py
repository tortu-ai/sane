# SPDX-License-Identifier: Apache-2.0
"""Send email from a Sane app through a connection.

    from sane_core.email import send_email

    await send_email(
        db,
        to=user,  # or "a@example.com"
        template="notification",
        context={"title": "Fire nearby", "message": "A new fire was reported."},
    )

The email goes out through the app's ``smtp`` or ``resend`` connection
(owner ``app:<APP_ID>``), or a group's when ``group_id`` is given. Templates
are per language (``en``, ``es``, ``fr``) with English as the fallback; see
:mod:`sane_core.email.templates`. ``EMAIL_BACKEND=console`` logs messages
instead of sending them.

Sign-in mail (magic links, invites) still goes through
:mod:`sane_core.auth.email` and its ``MAGIC_LINK_PROVIDER`` settings.
"""

from __future__ import annotations

from sane_core.email.backends import ConsoleEmail, clear_console_outbox, console_outbox
from sane_core.email.errors import (
    EmailConnectionAmbiguousError,
    EmailConnectionMissingError,
    EmailSendError,
    EmailTemplateError,
)
from sane_core.email.service import SentEmail, find_email_connection, send_email
from sane_core.email.templates import RenderedEmail, render_template

__all__ = [
    "ConsoleEmail",
    "EmailConnectionAmbiguousError",
    "EmailConnectionMissingError",
    "EmailSendError",
    "EmailTemplateError",
    "RenderedEmail",
    "SentEmail",
    "clear_console_outbox",
    "console_outbox",
    "find_email_connection",
    "render_template",
    "send_email",
]
