"""Health check endpoint.

Implements the Sane App Contract ``/api/v1/health`` endpoint. Sane satellites
poll this on a configurable interval; the Registry flags offline connections
but does not break.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from sane_core import __version__

router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response shape (per Sane App Contract)."""

    status: str
    version: str


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health() -> HealthResponse:
    """Return liveness signal + current version.

    Used by:
    - Sane Registry for polling satellite apps
    - Container orchestrators (Docker health checks)
    - Monitoring dashboards
    """
    return HealthResponse(status="ok", version=__version__)
