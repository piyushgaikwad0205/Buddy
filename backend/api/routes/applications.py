import logging
import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.core.auth import Principal, require_principal
from backend.core.idempotency import reserve_request
from backend.core.runtime import RuntimeServices
from backend.schemas.agents import AgentRole, AppSpec, StateValueType
from backend.schemas.api import AgentRequest
from backend.schemas.mutation import (
    MutationRequest,
    MutationResult,
    MutationRollbackRequest,
    MutationSnapshot,
)
from backend.schemas.repair import RepairExecutionRequest, RepairExecutionResult
from backend.schemas.state import (
    StateEvent,
    StateSnapshot,
    StateSyncRequest,
    StateSyncResult,
    StateUpdateSource,
)
from backend.services.errors import MutationConflictError
from backend.services.mutation_service import MutationService, MutationValidationError
from backend.services.repair_service import (
    RepairConfirmationRequired,
    RepairService,
)

from backend.a2a.client import invoke_specialist

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/apps", tags=["applications"])


async def _get_owned_snapshot(
    mutations: MutationService, app_id: str, owner_id: str
) -> MutationSnapshot:
    try:
        snapshot = await mutations.get_snapshot(app_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc

    if await mutations.get_owner_id(app_id) != owner_id:
        raise HTTPException(status_code=404, detail="Application not found.")
    return snapshot


@router.post("", response_model=MutationSnapshot, status_code=201)
async def create_application(
    request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> MutationSnapshot:
    runtime: RuntimeServices = request.app.state.runtime
    await reserve_request(request, principal, "create-application")
    try:
        result = await invoke_specialist(AgentRole.COMPILER, body.prompt)
        if not isinstance(result, AppSpec):
            raise RuntimeError("Compiler specialist returned an unexpected output.")
        app_id = uuid.uuid4().hex
        snapshot = await runtime.mutations.register(
            app_id,
            result,
            owner_id=principal.subject,
        )
        await runtime.states.initialize(app_id, result)
        return snapshot
    except Exception as exc:
        logger.exception("Application creation failed")
        raise HTTPException(
            status_code=502,
            detail=f"Application creation failed: {exc}",
        ) from exc


@router.get("", response_model=list[MutationSnapshot])
async def list_applications(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_principal),
) -> list[MutationSnapshot]:
    runtime: RuntimeServices = request.app.state.runtime
    return await runtime.mutations.list_owned(principal.subject, limit, offset)


@router.get("/{app_id}", response_model=MutationSnapshot)
async def get_application(
    request: Request,
    app_id: str,
    principal: Principal = Depends(require_principal),
) -> MutationSnapshot:
    runtime: RuntimeServices = request.app.state.runtime
    return await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)


@router.get("/{app_id}/state", response_model=StateSnapshot)
async def get_application_state(
    request: Request,
    app_id: str,
    principal: Principal = Depends(require_principal),
) -> StateSnapshot:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    try:
        return await runtime.states.get_snapshot(app_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application state not found.") from exc


@router.put("/{app_id}/state", response_model=StateSyncResult)
async def update_application_state(
    request: Request,
    app_id: str,
    body: StateSyncRequest,
    principal: Principal = Depends(require_principal),
) -> StateSyncResult:
    runtime: RuntimeServices = request.app.state.runtime
    snapshot = await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if body.app_id != app_id:
        raise HTTPException(status_code=422, detail="App ID does not match the URL.")
    if body.source != StateUpdateSource.DOM:
        raise HTTPException(
            status_code=422,
            detail="Client state updates must use the DOM source.",
        )

    fields = {field.path: field for field in snapshot.app_spec.state.fields}
    for change in body.changes:
        state_field = fields.get(change.path)
        if state_field is None:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown state path '{change.path}'.",
            )
        value = change.value
        valid = {
            StateValueType.STRING: lambda item: isinstance(item, str),
            StateValueType.NUMBER: lambda item: (
                (
                    isinstance(item, int)
                    and not isinstance(item, bool)
                )
                or (isinstance(item, float) and math.isfinite(item))
            ),
            StateValueType.BOOLEAN: lambda item: isinstance(item, bool),
            StateValueType.ARRAY: lambda item: isinstance(item, list),
            StateValueType.OBJECT: lambda item: isinstance(item, dict),
        }[state_field.value_type](value)
        if not valid:
            raise HTTPException(
                status_code=422,
                detail=f"Value for '{change.path}' does not match "
                f"{state_field.value_type.value}.",
            )

    try:
        return await runtime.states.synchronize(body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application state not found.") from exc


@router.get("/{app_id}/state/events", response_model=list[StateEvent])
async def get_state_events(
    request: Request,
    app_id: str,
    after_version: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_principal),
) -> list[StateEvent]:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    try:
        return await runtime.states.get_events(app_id, after_version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application state not found.") from exc


@router.post("/{app_id}/mutations", response_model=MutationResult)
async def mutate_application(
    request: Request,
    app_id: str,
    body: MutationRequest,
    principal: Principal = Depends(require_principal),
) -> MutationResult:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if body.app_id != app_id:
        raise HTTPException(status_code=422, detail="App ID does not match the URL.")
    try:
        return await runtime.mutations.apply(body)
    except MutationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MutationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc


@router.post("/{app_id}/rollback", response_model=MutationResult)
async def rollback_application(
    request: Request,
    app_id: str,
    body: MutationRollbackRequest,
    principal: Principal = Depends(require_principal),
) -> MutationResult:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if body.app_id != app_id:
        raise HTTPException(status_code=422, detail="App ID does not match the URL.")
    try:
        return await runtime.mutations.rollback(body)
    except MutationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc


@router.post("/{app_id}/repair", response_model=RepairExecutionResult)
async def execute_repair(
    request: Request,
    app_id: str,
    body: RepairExecutionRequest,
    principal: Principal = Depends(require_principal),
) -> RepairExecutionResult:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if body.proposal.app_id != app_id:
        raise HTTPException(status_code=422, detail="App ID does not match the URL.")
    try:
        return await RepairService(runtime.mutations).execute(body)
    except RepairConfirmationRequired as exc:
        raise HTTPException(status_code=428, detail=str(exc)) from exc
    except MutationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MutationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc
