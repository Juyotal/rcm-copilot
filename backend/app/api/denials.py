"""POST /api/v1/denials/explain — the Denial Decoder endpoint.

Routing-layer concerns only. All orchestration lives in DenialService:
this module validates input, hands off, and maps service exceptions to
HTTP status codes.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_denial_service
from app.api.rate_limit import DENIALS_EXPLAIN_LIMIT, limiter
from app.auth.deps import get_current_user
from app.auth.users import User
from app.llm.gateway import LLMUnavailableError
from app.services.denial_schemas import DenialExplainRequest, DenialExplainResponse
from app.services.denial_service import DenialService, MalformedLLMOutputError

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1/denials", tags=["denials"])


@router.post(
    "/explain",
    response_model=DenialExplainResponse,
    responses={
        400: {"description": "Invalid request"},
        401: {"description": "Missing or invalid bearer token"},
        429: {"description": "Rate limit exceeded"},
        502: {"description": "Upstream LLM failure"},
    },
)
@limiter.limit(DENIALS_EXPLAIN_LIMIT)
async def explain_denial(
    request: Request,  # slowapi inspects this for the client IP — must stay first
    payload: DenialExplainRequest,
    service: DenialService = Depends(get_denial_service),
    user: User = Depends(get_current_user),
) -> DenialExplainResponse:
    # Expose user_id on request.state so the slowapi key_func can switch
    # from IP-based to user-based limiting for this request.
    request.state.user_id = str(user.id)
    try:
        return await service.explain(payload, user_id=str(user.id))
    except MalformedLLMOutputError as exc:
        # 502: we reached the LLM but it returned something unusable.
        # Surface a generic message; the underlying parse error is logged
        # but never echoed back (could include PHI from claim_context).
        log.warning("denials.malformed_llm_output", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="LLM returned a malformed response. Please retry.",
        ) from exc
    except LLMUnavailableError as exc:
        log.error("denials.llm_unavailable", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream language model is unavailable. Please retry shortly.",
        ) from exc
