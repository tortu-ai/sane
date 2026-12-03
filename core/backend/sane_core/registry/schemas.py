"""Pydantic schemas for Registry — manifest shape + API request/response."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from sane_core.registry.models import AppStatus, AppType

# ---------------------------------------------------------------------------
# Manifest shape (matches the Sane App Contract in docs/APP_CONTRACT.md)
# ---------------------------------------------------------------------------


class ManifestAuth(BaseModel):
    """The ``auth`` block of a remote manifest."""

    type: str = Field(min_length=1, max_length=50)
    public_key_endpoint: HttpUrl | None = None


class ManifestNavItem(BaseModel):
    """Individual nav entry a remote app contributes to the hub shell."""

    label: str = Field(min_length=1, max_length=100)
    path: str = Field(min_length=1, max_length=200)
    icon: str | None = None


class ManifestSchema(BaseModel):
    """Validates the structure of a fetched ``/.well-known/sane-manifest.json``.

    Unknown fields are preserved in ``extras`` so we never drop data a Tier 1
    app may have added for capability negotiation in later phases.
    """

    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=50)
    type: AppType
    base_url: HttpUrl
    capabilities: list[str] = Field(default_factory=list)
    nav: list[ManifestNavItem] = Field(default_factory=list)
    sane_api: dict[str, str] = Field(default_factory=dict)
    required_connections: list[str] = Field(default_factory=list)
    auth: ManifestAuth


# ---------------------------------------------------------------------------
# API request / response schemas
# ---------------------------------------------------------------------------


class RegistrationRequest(BaseModel):
    """POST /api/v1/registry/register body.

    The operator supplies just the base URL; the hub fetches the manifest from
    ``{base_url}/.well-known/sane-manifest.json`` and stores the normalized
    record.
    """

    base_url: HttpUrl


class RegisteredAppPublic(BaseModel):
    """Public-facing view of a registered app row."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    manifest_id: str
    name: str
    base_url: str
    app_type: AppType
    status: AppStatus
    manifest: dict[str, Any]
    last_health_ok: bool | None
    last_health_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
