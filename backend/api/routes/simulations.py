from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.core.auth import Principal, require_principal
from backend.services.math_solver import solve_math_step_by_step
from backend.services.model_library import MODEL_CACHE_DIR
from backend.services.simulation_engine import (
    SimulationResult,
    execute_simulation_operation,
    list_registered_operations,
)

router = APIRouter(tags=["simulations"])


class ExecuteSimulationRequest(BaseModel):
    operation: str = Field(min_length=1, max_length=120)
    inputs: dict[str, Any] = Field(default_factory=dict)


@router.get("/api/v1/simulations/operations")
async def get_operations(
    principal: Principal = Depends(require_principal),
) -> dict[str, list[str]]:
    return {"operations": list_registered_operations()}


@router.post("/api/v1/simulations/execute", response_model=SimulationResult)
async def run_simulation(
    body: ExecuteSimulationRequest,
    principal: Principal = Depends(require_principal),
) -> SimulationResult:
    try:
        return execute_simulation_operation(body.operation, body.inputs)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/api/v1/canvas/models/{filename}")
async def get_cached_3d_model(filename: str) -> FileResponse:
    """Serve cached real .glb models directly to Three.js / React Three Fiber."""
    safe_name = Path(filename).name
    if not safe_name.endswith(".glb"):
        raise HTTPException(status_code=400, detail="Only .glb models are supported.")
    target = (MODEL_CACHE_DIR / safe_name).resolve()
    if not target.is_file() or target.parent != MODEL_CACHE_DIR.resolve():
        raise HTTPException(status_code=404, detail="3D model not found in cache.")
    return FileResponse(
        path=target,
        media_type="model/gltf-binary",
        headers={"Access-Control-Allow-Origin": "*"},
    )


class SolveMathRequest(BaseModel):
    mode: str = Field(default="equation", max_length=32)
    expr: str = Field(min_length=1, max_length=400)
    a: float = 0.0
    b: float = 12.0


@router.post("/api/v1/canvas/solve-math")
async def solve_canvas_math(body: SolveMathRequest) -> dict[str, Any]:
    """Compute real symbolic & step-by-step derivations using SymPy."""
    try:
        return solve_math_step_by_step(body.mode, body.expr, body.a, body.b)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
