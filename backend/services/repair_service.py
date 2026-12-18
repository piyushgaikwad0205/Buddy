from backend.schemas.mutation import MutationRequest
from backend.schemas.repair import (
    RepairExecutionRequest,
    RepairExecutionResult,
)
from backend.services.mutation_service import MutationService


class RepairConfirmationRequired(PermissionError):
    pass


class RepairService:
    def __init__(self, mutation_service: MutationService) -> None:
        self._mutation_service = mutation_service

    async def execute(
        self, request: RepairExecutionRequest
    ) -> RepairExecutionResult:
        proposal = request.proposal
        if not request.confirmed:
            raise RepairConfirmationRequired(
                f"Repair proposal '{proposal.proposal_id}' requires confirmation."
            )

        mutation = await self._mutation_service.apply(
            MutationRequest(
                app_id=proposal.app_id,
                expected_version=proposal.expected_version,
                changes=proposal.changes,
            )
        )
        return RepairExecutionResult(
            proposal_id=proposal.proposal_id,
            mutation=mutation,
        )
