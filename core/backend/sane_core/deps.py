"""Shared FastAPI dependencies.

Currently exposes only the database session. Auth dependencies land in
``sane_core.auth.deps`` (Commit 3). Connection/plugin dependencies land in Phase 2+.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.database import get_db

# ``scope="function"`` runs get_db's commit before the response is sent. With
# FastAPI's default (request) scope, the commit runs after the response, so a
# failed commit reached the client as 2xx and the write was silently lost.
DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]
"""Type alias: inject an async DB session into a route handler."""
