import logging

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.a2a.client import invoke_specialist
from backend.agents.orchestrator import orchestrate
from backend.core.auth import Principal, require_principal
from backend.core.idempotency import reserve_request
from backend.schemas.agents import AgentRole, AppSpec, OrchestrationResult
from backend.schemas.api import AgentRequest

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/v1/agent/generate", response_model=AppSpec, include_in_schema=False)
@router.post("/api/v1/agent/generate", response_model=AppSpec)
async def generate(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> AppSpec:
    await reserve_request(http_request, principal, "agent-generate")
    try:
        result = await invoke_specialist(AgentRole.COMPILER, body.prompt)
        if not isinstance(result, AppSpec):
            raise RuntimeError("Compiler specialist returned an unexpected output type.")
        return result
    except Exception as exc:
        logger.exception("A2A compiler invocation failed")
        raise HTTPException(
            status_code=502,
            detail=f"A2A compiler invocation failed: {exc}",
        ) from exc


@router.post(
    "/v1/orchestrator/execute",
    response_model=OrchestrationResult,
    include_in_schema=False,
)
@router.post("/api/v1/orchestrator/execute", response_model=OrchestrationResult)
async def execute(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> OrchestrationResult:
    await reserve_request(http_request, principal, "orchestrator-execute")
    try:
        return await orchestrate(body.prompt)
    except Exception as exc:
        logger.exception("Root orchestrator execution failed")
        raise HTTPException(
            status_code=502,
            detail=f"Root orchestrator execution failed: {exc}",
        ) from exc
