from dataclasses import dataclass, field

from backend.core.coordination import RedisCoordination
from backend.core.settings import get_artifact_bucket
from backend.db.repositories import (
    SQLAlchemyAgentRunRepository,
    SQLAlchemyDiagnosticRepository,
    SQLAlchemyMutationRepository,
    SQLAlchemyStateRepository,
)
from backend.db.notebook_repositories import (
    InMemoryNotebookRepository,
    SQLAlchemyNotebookRepository,
)
from backend.db.session import Database
from backend.services.artifact_service import S3ArtifactStore
from backend.services.mutation_service import MutationService
from backend.services.notebook_rag import (
    BedrockKnowledgeBaseService,
    S3NotebookSourceStore,
)
from backend.services.notebook_service import NotebookService
from backend.services.run_service import AgentRunService, DiagnosticService
from backend.services.state_service import StateService


@dataclass
class RuntimeServices:
    database: Database | None
    coordination: RedisCoordination | None
    mutations: MutationService
    states: StateService
    artifacts: S3ArtifactStore | None
    notebooks: NotebookService
    runs: AgentRunService
    diagnostics: DiagnosticService
    local_source_texts: dict[str, str] = field(default_factory=dict)

    @classmethod
    def create(cls) -> "RuntimeServices":
        database = Database.from_environment()
        if database is None:
            mutations = MutationService()
            states = StateService()
            runs = AgentRunService()
            diagnostics = DiagnosticService()
            notebook_repository = InMemoryNotebookRepository()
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
            notebook_repository = SQLAlchemyNotebookRepository(database.sessions)

        bucket = get_artifact_bucket()
        artifacts = S3ArtifactStore(bucket) if bucket else None
        notebooks = NotebookService(
            repository=notebook_repository,
            source_store=S3NotebookSourceStore.from_environment(),
            knowledge_base=BedrockKnowledgeBaseService.from_environment(),
        )
        return cls(
            database=database,
            coordination=RedisCoordination.from_environment(),
            mutations=mutations,
            states=states,
            artifacts=artifacts,
            notebooks=notebooks,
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
