# SPDX-License-Identifier: Apache-2.0
"""Errors :func:`sane_core.email.send_email` raises.

None of them carries a connection's secret: messages name the connection by
id and a failure by its exception type only.
"""

from __future__ import annotations

from sane_core.errors import SaneError


class EmailConnectionMissingError(SaneError):
    """No smtp or resend connection belongs to the owner the email would go out as."""

    slug = "email_connection_missing"
    status = 503


class EmailConnectionAmbiguousError(SaneError):
    """The owner has more than one email connection and none was named."""

    slug = "email_connection_ambiguous"
    status = 409


class EmailTemplateError(SaneError):
    """The template doesn't exist, or doesn't render with the values given."""

    slug = "email_template_error"
    status = 500


class EmailSendError(SaneError):
    """The mail server or Resend refused the message, or couldn't be reached."""

    slug = "email_send_failed"
    status = 502
