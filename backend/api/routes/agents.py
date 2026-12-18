import logging

from fastapi import APIRouter, HTTPException

from backend.a2a.client import invoke_specialist
from backend.agents.orchestrator import orchestrate
from backend.schemas.agents import AgentRole, AppSpec, OrchestrationResult
from backend.schemas.api import AgentRequest

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/v1/agent/generate", response_model=AppSpec, include_in_schema=False)
@router.post("/api/v1/agent/generate", response_model=AppSpec)
async def generate(request: AgentRequest) -> AppSpec:
    try:
        result = await invoke_specialist(AgentRole.COMPILER, request.prompt)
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
async def execute(request: AgentRequest) -> OrchestrationResult:
    try:
        return await orchestrate(request.prompt)
    except Exception as exc:
        logger.exception("Root orchestrator execution failed")
        raise HTTPException(
            status_code=502,
            detail=f"Root orchestrator execution failed: {exc}",
        ) from exc
