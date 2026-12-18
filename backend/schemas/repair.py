from uuid import UUID, uuid4

from pydantic import Field

from backend.schemas.mutation import MutationPatch, MutationResult
from backend.schemas.state import APP_ID_PATTERN
from backend.schemas.agents import StrictModel


class RepairProposal(StrictModel):
    proposal_id: UUID = Field(default_factory=uuid4)
    app_id: str = Field(pattern=APP_ID_PATTERN)
    expected_version: int = Field(ge=0)
    diagnosis: str = Field(min_length=1, max_length=1000)
    changes: list[MutationPatch] = Field(min_length=1, max_length=25)


class RepairExecutionRequest(StrictModel):
    proposal: RepairProposal
    confirmed: bool = False


class RepairExecutionResult(StrictModel):
    proposal_id: UUID
    mutation: MutationResult
