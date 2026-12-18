import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from backend.agents.orchestrator import orchestrate
from backend.schemas.agents import OrchestrationResult
from backend.schemas.runs import (
    AgentRun,
    RuntimeDiagnostic,
    RuntimeDiagnosticCreate,
)


class AgentRunRepository(Protocol):
    async def create(self, owner_id: str, prompt: str) -> AgentRun: ...

    async def complete(
        self, run_id: UUID, result: OrchestrationResult
    ) -> AgentRun: ...

    async def fail(self, run_id: UUID, error_code: str) -> AgentRun: ...

    async def get_owned(self, run_id: UUID, owner_id: str) -> AgentRun | None: ...


class DiagnosticRepository(Protocol):
    async def create(
        self, app_id: str, body: RuntimeDiagnosticCreate
    ) -> RuntimeDiagnostic: ...

    async def list_for_app(
        self, app_id: str, limit: int = 100
    ) -> list[RuntimeDiagnostic]: ...


@dataclass
class _Run:
    record: AgentRun
    owner_id: str


class InMemoryAgentRunRepository:
    def __init__(self) -> None:
        self._runs: dict[UUID, _Run] = {}
        self._lock = asyncio.Lock()

    async def create(self, owner_id: str, prompt: str) -> AgentRun:
        run = AgentRun(
            run_id=uuid4(),
            status="running",
            prompt=prompt,
            created_at=datetime.now(timezone.utc),
        )
        async with self._lock:
            self._runs[run.run_id] = _Run(record=run, owner_id=owner_id)
        return run

    async def complete(
        self, run_id: UUID, result: OrchestrationResult
    ) -> AgentRun:
        async with self._lock:
            record = self._get(run_id)
            record.record = record.record.model_copy(
                update={
                    "status": "completed",
                    "result": result,
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            return record.record

    async def fail(self, run_id: UUID, error_code: str) -> AgentRun:
        async with self._lock:
            record = self._get(run_id)
            record.record = record.record.model_copy(
                update={
                    "status": "failed",
                    "error_code": error_code,
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            return record.record

    async def get_owned(self, run_id: UUID, owner_id: str) -> AgentRun | None:
        async with self._lock:
            run = self._runs.get(run_id)
            if run is None or run.owner_id != owner_id:
                return None
            return run.record.model_copy(deep=True)

    def _get(self, run_id: UUID) -> _Run:
        record = self._runs.get(run_id)
        if record is None:
            raise KeyError(f"No agent run exists with ID '{run_id}'.")
        return record


class InMemoryDiagnosticRepository:
    def __init__(self) -> None:
        self._diagnostics: dict[str, list[RuntimeDiagnostic]] = {}
        self._lock = asyncio.Lock()

    async def create(
        self, app_id: str, body: RuntimeDiagnosticCreate
    ) -> RuntimeDiagnostic:
        diagnostic = RuntimeDiagnostic(
            diagnostic_id=uuid4(),
            app_id=app_id,
            app_version=body.app_version,
            category=body.category,
            message=body.message,
            resolved=False,
            created_at=datetime.now(timezone.utc),
        )
        async with self._lock:
            self._diagnostics.setdefault(app_id, []).append(diagnostic)
        return diagnostic

    async def list_for_app(
        self, app_id: str, limit: int = 100
    ) -> list[RuntimeDiagnostic]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        async with self._lock:
            entries = self._diagnostics.get(app_id, [])
            return [
                item.model_copy(deep=True)
                for item in reversed(entries[-limit:])
            ]


class AgentRunService:
    def __init__(self, repository: AgentRunRepository | None = None) -> None:
        self._repository = repository or InMemoryAgentRunRepository()

    async def execute(self, owner_id: str, prompt: str) -> AgentRun:
        run = await self._repository.create(owner_id, prompt)
        try:
            result = await orchestrate(prompt)
        except Exception:
            await self._repository.fail(run.run_id, "AGENT_EXECUTION_FAILED")
            raise
        return await self._repository.complete(run.run_id, result)

    async def get_owned(self, run_id: UUID, owner_id: str) -> AgentRun:
        run = await self._repository.get_owned(run_id, owner_id)
        if run is None:
            raise KeyError(f"No agent run exists with ID '{run_id}'.")
        return run


class DiagnosticService:
    def __init__(
        self,
        repository: DiagnosticRepository | None = None,
    ) -> None:
        self._repository = repository or InMemoryDiagnosticRepository()

    async def create(
        self, app_id: str, body: RuntimeDiagnosticCreate
    ) -> RuntimeDiagnostic:
        return await self._repository.create(app_id, body)

    async def list_for_app(
        self, app_id: str, limit: int = 100
    ) -> list[RuntimeDiagnostic]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        return await self._repository.list_for_app(app_id, limit)
