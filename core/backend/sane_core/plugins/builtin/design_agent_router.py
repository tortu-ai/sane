"""Router for the Design Agent plugin — /api/v1/plugins/design-agent/*."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from sane_core.auth.deps import CurrentUser
from sane_core.plugins.builtin.design_agent import ThemeTokensProposal, build_agent

logger = logging.getLogger(__name__)

router = APIRouter()


class ChatRequest(BaseModel):
    """POST /api/v1/plugins/design-agent/chat body."""

    prompt: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    """Response wrapping the agent's structured output."""

    proposal: ThemeTokensProposal


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Generate a theme proposal from a natural-language prompt",
)
async def chat(payload: ChatRequest, _user: CurrentUser) -> ChatResponse:
    """Run the Design Agent on the operator's prompt.

    Returns a validated :class:`ThemeTokensProposal`. The frontend uses it
    to preview + optionally POST /api/v1/themes with the same tokens.
    """
    try:
        agent = build_agent()
    except ValueError as exc:
        # Unknown SANE_MODEL_PROVIDER — 503 gives operator an actionable hint.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    try:
        result = await agent.run(payload.prompt)
    except Exception as exc:
        logger.warning("design_agent.run_failed reason=%s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Agent call failed: {type(exc).__name__}",
        ) from exc

    return ChatResponse(proposal=result.output)
