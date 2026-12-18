from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from backend.schemas.agents import OrchestrationResult, StrictModel


class AgentRunRequest(StrictModel):
    prompt: str = Field(min_length=1, max_length=4000)


class AgentRun(StrictModel):
    run_id: UUID
    status: Literal["running", "completed", "failed"]
    prompt: str
    result: OrchestrationResult | None = None
    error_code: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class RuntimeDiagnosticCreate(StrictModel):
    category: Literal[
        "runtime_error",
        "render_error",
        "state_conflict",
        "validation_error",
        "other",
    ]
    message: str = Field(min_length=1, max_length=4000)
    app_version: int = Field(ge=0)


class RuntimeDiagnostic(StrictModel):
    diagnostic_id: UUID
    app_id: str
    app_version: int
    category: str
    message: str
    resolved: bool
    created_at: datetime
