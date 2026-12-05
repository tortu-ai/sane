"""Pydantic schemas for the Connections Hub API.

The public-facing ``ConnectionPublic`` model never exposes ``encrypted_credentials``.
Credential payload shapes are provider-specific and validated on write.
"""

from __future__ import annotations

from datetime import datetime
from email.utils import parseaddr
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl

from sane_core.connections.models import ConnectionType, HealthStatus

# ---------------------------------------------------------------------------
# Credential payload shapes (per provider)
#
# These are discriminated on ``type`` so clients send exactly one variant.
# The server stores the validated JSON payload encrypted under Fernet.
# ---------------------------------------------------------------------------


class GoogleOAuthCredential(BaseModel):
    type: Literal[ConnectionType.GOOGLE_OAUTH] = ConnectionType.GOOGLE_OAUTH
    client_id: str = Field(min_length=1, max_length=500)
    client_secret: str = Field(min_length=1, max_length=500)
    refresh_token: str = Field(min_length=1, max_length=2000)


class GithubPatCredential(BaseModel):
    type: Literal[ConnectionType.GITHUB_PAT] = ConnectionType.GITHUB_PAT
    token: str = Field(min_length=10, max_length=500)


class WordPressApiCredential(BaseModel):
    type: Literal[ConnectionType.WORDPRESS_API] = ConnectionType.WORDPRESS_API
    site_url: HttpUrl
    username: str = Field(min_length=1, max_length=200)
    application_password: str = Field(min_length=1, max_length=500)


class LlmCredential(BaseModel):
    """API key for Anthropic / OpenAI / Ollama (local — key optional)."""

    type: Literal[
        ConnectionType.LLM_ANTHROPIC,
        ConnectionType.LLM_OPENAI,
        ConnectionType.LLM_OLLAMA,
    ]
    api_key: str = Field(default="", max_length=500)
    base_url: str | None = Field(default=None, max_length=500)


class S3Credential(BaseModel):
    type: Literal[ConnectionType.STORAGE_S3] = ConnectionType.STORAGE_S3
    access_key_id: str = Field(min_length=1, max_length=200)
    secret_access_key: str = Field(min_length=1, max_length=500)
    region: str = Field(default="us-east-1", max_length=50)
    bucket: str | None = Field(default=None, max_length=200)
    endpoint_url: str | None = Field(default=None, max_length=500)  # for S3-compat (Backblaze, R2)


class CustomApiKeyCredential(BaseModel):
    type: Literal[ConnectionType.CUSTOM_API_KEY] = ConnectionType.CUSTOM_API_KEY
    api_key: str = Field(min_length=1, max_length=2000)
    base_url: str | None = Field(default=None, max_length=500)
    extra: dict[str, str] = Field(default_factory=dict)


class GhostCredential(BaseModel):
    """Ghost Admin API — split key in id:secret form."""

    type: Literal[ConnectionType.PLATFORM_GHOST] = ConnectionType.PLATFORM_GHOST
    admin_api_url: HttpUrl
    admin_api_key: str = Field(
        min_length=20,
        max_length=200,
        pattern=r"^[0-9a-fA-F]+:[0-9a-fA-F]+$",
        description="Ghost admin API key in `id:secret` hex form.",
    )


class SubstackCredential(BaseModel):
    """Substack — no public API. Stores the publication URL + session cookie for stub use."""

    type: Literal[ConnectionType.PLATFORM_SUBSTACK] = ConnectionType.PLATFORM_SUBSTACK
    publication_url: HttpUrl
    session_cookie: str = Field(default="", max_length=4000)


class MediumCredential(BaseModel):
    """Medium integration token (legacy; API is deprecated)."""

    type: Literal[ConnectionType.PLATFORM_MEDIUM] = ConnectionType.PLATFORM_MEDIUM
    integration_token: str = Field(min_length=1, max_length=500)


def check_email_address(value: str) -> str:
    """Accept ``a@example.com`` or ``Name <a@example.com>``; refuse line breaks.

    A line break in a header value would let it add headers of its own.
    """
    value = value.strip()
    _name, address = parseaddr(value)
    if "\r" in value or "\n" in value or "@" not in address:
        msg = "Must be an email address, optionally with a name: Name <a@example.com>."
        raise ValueError(msg)
    return value


EmailAddress = Annotated[
    str, Field(min_length=3, max_length=320), AfterValidator(check_email_address)
]


class SmtpCredential(BaseModel):
    """An SMTP server to send email through (``sane_core.email``)."""

    type: Literal[ConnectionType.SMTP] = ConnectionType.SMTP
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1000)
    from_address: EmailAddress
    # starttls: plain connection upgraded with STARTTLS (usually port 587).
    # tls: TLS from the first byte (usually port 465).
    security: Literal["starttls", "tls"] = "starttls"


class ResendCredential(BaseModel):
    """A Resend API key to send email through (``sane_core.email``)."""

    type: Literal[ConnectionType.RESEND] = ConnectionType.RESEND
    api_key: str = Field(min_length=1, max_length=500)
    from_address: EmailAddress


class ImapCredential(BaseModel):
    """An IMAP mailbox to read mail from, for providers without OAuth.

    Prefer a ``google-oauth`` connection for Gmail. For other providers use an
    app password where the provider offers one, not the account password.
    """

    type: Literal[ConnectionType.IMAP] = ConnectionType.IMAP
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=993, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1000)
    # tls: TLS from the first byte (usually port 993).
    # starttls: plain connection upgraded with STARTTLS (usually port 143).
    security: Literal["tls", "starttls"] = "tls"


# Discriminated union: the ``type`` field selects the variant.
CredentialPayload = Annotated[
    GoogleOAuthCredential
    | GithubPatCredential
    | WordPressApiCredential
    | LlmCredential
    | S3Credential
    | CustomApiKeyCredential
    | GhostCredential
    | SubstackCredential
    | MediumCredential
    | SmtpCredential
    | ResendCredential
    | ImapCredential,
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# API request / response schemas
# ---------------------------------------------------------------------------


class ConnectionCreate(BaseModel):
    """POST /api/v1/connections body."""

    name: str = Field(min_length=1, max_length=200)
    scope: str = Field(default="*", min_length=1, max_length=500)
    credentials: CredentialPayload


class ConnectionUpdate(BaseModel):
    """PATCH /api/v1/connections/{id} body.

    Only name / scope / credentials can be updated. Provider type is immutable
    — create a new connection instead.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    scope: str | None = Field(default=None, min_length=1, max_length=500)
    credentials: CredentialPayload | None = None


class ConnectionPublic(BaseModel):
    """Public-facing view. Never includes encrypted_credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    provider_type: ConnectionType
    name: str
    scope: str
    health_status: HealthStatus
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConnectionTestResult(BaseModel):
    """POST /api/v1/connections/{id}/test response."""

    ok: bool
    detail: str
    checked_at: datetime


# ---------------------------------------------------------------------------
# Delegation (Phase 2 Commit 2)
# ---------------------------------------------------------------------------


class DelegateRequest(BaseModel):
    """POST /api/v1/connections/{id}/delegate body.

    requesting_app_id identifies which Tier 1 app is asking for the token.
    None means "local caller" and only succeeds when scope is '*'.
    """

    requesting_app_id: str | None = Field(default=None, max_length=36)
    expire_hours: int = Field(default=1, ge=1, le=24)


class DelegateResponse(BaseModel):
    """Issued delegated-token payload.

    The raw ``token`` is returned ONCE; Sane stores only its SHA-256. The
    decrypted credentials are deliberately NOT included: delegation must not
    hand third-party secrets to whoever holds a user session.
    """

    token: str
    expires_at: datetime
    provider_type: ConnectionType
