"""Pydantic schemas for the themes router.

Theme token validation is delegated to the render gate
(``sane_core.render.SafeCssTokens``) so the *same* allowlist guards input
(ThemeCreate / ThemeUpdate), the Design Agent's proposal, and output
(ThemePublic). See the F3 finding in the SEC forms pass.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from sane_core.render import SafeCssTokens


class ThemeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    description: str = Field(default="", max_length=500)
    tokens: SafeCssTokens = Field(min_length=1)


class ThemeUpdate(BaseModel):
    name: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$"
    )
    description: str | None = Field(default=None, max_length=500)
    tokens: SafeCssTokens | None = None


class ThemePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    # Structural render gate: tokens re-validated on every model_validate,
    # so no theme response can carry an injection-bearing CSS value (audit F3).
    tokens: SafeCssTokens
    is_active: bool
    created_at: datetime
    updated_at: datetime
