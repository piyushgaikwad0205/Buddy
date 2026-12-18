import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.core.auth import Principal, require_principal
from backend.core.idempotency import reserve_request
from backend.core.runtime import RuntimeServices
from backend.schemas.runs import (
    AgentRun,
    AgentRunRequest,
    RuntimeDiagnostic,
    RuntimeDiagnosticCreate,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent-runs", "diagnostics"])


@router.post("/api/v1/runs", response_model=AgentRun, status_code=201)
async def execute_run(
    request: Request,
    body: AgentRunRequest,
    principal: Principal = Depends(require_principal),
) -> AgentRun:
    runtime: RuntimeServices = request.app.state.runtime
    await reserve_request(request, principal, "agent-run")
    try:
        return await runtime.runs.execute(principal.subject, body.prompt)
    except Exception as exc:
        logger.exception("Agent run failed")
        raise HTTPException(
            status_code=502,
            detail="Agent execution failed. Inspect the run and service logs.",
        ) from exc


@router.get("/api/v1/runs/{run_id}", response_model=AgentRun)
async def get_run(
    run_id: UUID,
    request: Request,
    principal: Principal = Depends(require_principal),
) -> AgentRun:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        return await runtime.runs.get_owned(run_id, principal.subject)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Agent run not found.") from exc


@router.post(
    "/api/v1/apps/{app_id}/diagnostics",
    response_model=RuntimeDiagnostic,
    status_code=201,
)
async def create_diagnostic(
    app_id: str,
    request: Request,
    body: RuntimeDiagnosticCreate,
    principal: Principal = Depends(require_principal),
) -> RuntimeDiagnostic:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        snapshot = await runtime.mutations.get_snapshot(app_id)
        if await runtime.mutations.get_owner_id(app_id) != principal.subject:
            raise KeyError(app_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc
    if snapshot.version != body.app_version:
        raise HTTPException(
            status_code=409,
            detail=f"Diagnostic app_version {body.app_version} is stale; "
            f"current version is {snapshot.version}.",
        )
    return await runtime.diagnostics.create(app_id, body)


@router.get(
    "/api/v1/apps/{app_id}/diagnostics",
    response_model=list[RuntimeDiagnostic],
)
async def list_diagnostics(
    app_id: str,
    request: Request,
    limit: int = Query(default=100, ge=1, le=100),
    principal: Principal = Depends(require_principal),
) -> list[RuntimeDiagnostic]:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        await runtime.mutations.get_snapshot(app_id)
        if await runtime.mutations.get_owner_id(app_id) != principal.subject:
            raise KeyError(app_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc
    return await runtime.diagnostics.list_for_app(app_id, limit)
