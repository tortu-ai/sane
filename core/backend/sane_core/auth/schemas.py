# SPDX-License-Identifier: Apache-2.0
"""Pydantic request/response schemas for the auth module."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from sane_core.demo.banner import DemoInfo
from sane_core.users.languages import SUPPORTED_LANGUAGES, normalize_language_tag


class RegisterRequest(BaseModel):
    """POST /api/v1/auth/register body."""

    email: EmailStr
    password: str = Field(
        min_length=8,
        max_length=256,
        description="Plain-text password. Hashed immediately; never logged, never returned.",
    )
    invite_token: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description=(
            "The token from an invite sent to this email. When sign-ups are closed "
            "(SIGNUP_MODE allowlist or invite_only), a password sign-up needs it."
        ),
    )


class LoginRequest(BaseModel):
    """POST /api/v1/auth/login body."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserPublic(BaseModel):
    """User-facing shape for user records. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    created_at: datetime
    is_sane_admin: bool = False
    display_name: str | None = None
    preferred_language: str | None = None


class ProfileUpdate(BaseModel):
    """PATCH /api/v1/auth/me body. Send only the fields to change; ``null`` clears one."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(
        default=None,
        max_length=200,
        description="Name shown in the UI. Blank or null clears it (the email is shown).",
    )
    preferred_language: str | None = Field(
        default=None,
        max_length=35,
        description=(
            "BCP-47 tag such as 'en' or 'es-MX'. Its language must be one Sane ships: "
            + ", ".join(SUPPORTED_LANGUAGES)
            + ". Null clears it."
        ),
    )

    @field_validator("preferred_language")
    @classmethod
    def _check_language(cls, value: str | None) -> str | None:
        return None if value is None else normalize_language_tag(value)


class MagicLinkRequest(BaseModel):
    """POST /api/v1/auth/magic-link/request body."""

    email: EmailStr
    next: str = Field(
        default="/",
        max_length=512,
        description="Post-login redirect target (app-relative). Defaults to /.",
    )


class MagicLinkRequested(BaseModel):
    """202 response body — identical for success, rate-limited, delivery-failed."""

    detail: str = Field(description="Neutral confirmation — never reveals account state.")


class MagicLinkVerify(BaseModel):
    """POST /api/v1/auth/magic-link/verify body."""

    token: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
        description="64 hex chars — the raw token from the emailed link.",
    )


class ProvidersResponse(BaseModel):
    """GET /api/v1/auth/providers — login-page discovery of enabled methods.

    Only effectively-enabled methods appear (flag AND credentials present).
    The frontend renders buttons/forms strictly from this response — config
    change, no code change (SC-006).
    """

    password: bool = Field(description="Email + password method is enabled.")
    magic_link: bool = Field(description="Magic-link (passwordless email) method is enabled.")
    oauth: list[str] = Field(
        default_factory=list,
        description=(
            "OAuth provider IDs whose flag AND credentials are configured. "
            "Disabled providers are absent (not present with false)."
        ),
    )
    demo: DemoInfo | None = Field(
        default=None,
        description=(
            "Present only with DEMO on: the demo banner's facts. The login page then "
            "offers the one-click demo sign-in (POST /api/v1/auth/demo)."
        ),
    )
