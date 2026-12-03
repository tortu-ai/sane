"""Pydantic schemas for the publisher + analytics routes."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from sane_core.workspace.models import PublicationStatus


class PublishDestination(BaseModel):
    """One destination in a publish request.

    Exactly one of ``connection_id`` or ``registered_app_id`` must be set.
    The service rejects rows that violate this.
    """

    connection_id: str | None = Field(default=None, max_length=36)
    registered_app_id: str | None = Field(default=None, max_length=36)


class PublishRequest(BaseModel):
    """POST /api/v1/workspace/publish body."""

    post_id: str = Field(min_length=36, max_length=36)
    destinations: list[PublishDestination] = Field(min_length=1)


class PublicationAttemptPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    post_id: str
    connection_id: str | None
    registered_app_id: str | None
    status: PublicationStatus
    external_id: str | None
    external_url: str | None
    detail: str
    attempted_at: datetime


class PublishResponse(BaseModel):
    """POST /api/v1/workspace/publish response."""

    post_id: str
    attempts: list[PublicationAttemptPublic]


class PlatformStatsPublic(BaseModel):
    """One row of the analytics aggregator response."""

    source: str
    label: str
    views: int | None = None
    subscribers: int | None = None
    engagement: float | None = None
    detail: str = ""


class AnalyticsResponse(BaseModel):
    """GET /api/v1/workspace/analytics response."""

    rows: list[PlatformStatsPublic]
