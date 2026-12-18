from dataclasses import dataclass

from backend.core.coordination import RedisCoordination
from backend.core.settings import get_artifact_bucket
from backend.db.repositories import (
    SQLAlchemyAgentRunRepository,
    SQLAlchemyDiagnosticRepository,
    SQLAlchemyMutationRepository,
    SQLAlchemyStateRepository,
)
from backend.db.session import Database
from backend.services.artifact_service import S3ArtifactStore
from backend.services.mutation_service import MutationService
from backend.services.run_service import AgentRunService, DiagnosticService
from backend.services.state_service import StateService


@dataclass
class RuntimeServices:
    database: Database | None
    coordination: RedisCoordination | None
    mutations: MutationService
    states: StateService
    artifacts: S3ArtifactStore | None
    runs: AgentRunService
    diagnostics: DiagnosticService

    @classmethod
    def create(cls) -> "RuntimeServices":
        database = Database.from_environment()
        if database is None:
            mutations = MutationService()
            states = StateService()
            runs = AgentRunService()
            diagnostics = DiagnosticService()
        else:
            mutations = MutationService(
                SQLAlchemyMutationRepository(database.sessions)
            )
            states = StateService(SQLAlchemyStateRepository(database.sessions))
            runs = AgentRunService(
                SQLAlchemyAgentRunRepository(database.sessions)
            )
            diagnostics = DiagnosticService(
                SQLAlchemyDiagnosticRepository(database.sessions)
            )

        bucket = get_artifact_bucket()
        artifacts = S3ArtifactStore(bucket) if bucket else None
        return cls(
            database=database,
            coordination=RedisCoordination.from_environment(),
            mutations=mutations,
            states=states,
            artifacts=artifacts,
            runs=runs,
            diagnostics=diagnostics,
        )

    async def close(self) -> None:
        if self.coordination is not None:
            await self.coordination.close()
        if self.database is not None:
            await self.database.close()

    async def check_dependencies(self) -> dict[str, str]:
        statuses: dict[str, str] = {}
        if self.database is not None:
            await self.database.check()
            statuses["postgresql"] = "ready"
        else:
            statuses["postgresql"] = "disabled"
        if self.coordination is not None:
            await self.coordination.check()
            statuses["redis"] = "ready"
        else:
            statuses["redis"] = "disabled"
        return statuses
