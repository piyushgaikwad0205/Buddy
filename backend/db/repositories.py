import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.models import (
    AppStateRecord,
    AgentRunRecord,
    ApplicationRecord,
    MutationSnapshotRecord,
    RuntimeDiagnosticRecord,
    StateEventRecord,
)
from backend.schemas.agents import AppSpec
from backend.schemas.agents import OrchestrationResult
from backend.schemas.mutation import (
    MutationSnapshot,
)
from backend.schemas.state import (
    StateConflict,
    StateEvent,
    StateSnapshot,
    StateSyncRequest,
    StateSyncResult,
)
from backend.schemas.runs import AgentRun, RuntimeDiagnostic, RuntimeDiagnosticCreate
from backend.services.errors import MutationConflictError


class MutationRepository(Protocol):
    async def register(
        self, app_id: str, owner_id: str, app_spec: AppSpec
    ) -> MutationSnapshot: ...

    async def get_snapshot(self, app_id: str) -> MutationSnapshot | None: ...

    async def get_snapshot_at(
        self, app_id: str, version: int
    ) -> AppSpec | None: ...

    async def save(
        self, app_id: str, expected_version: int, app_spec: AppSpec
    ) -> MutationSnapshot: ...

    async def get_owner_id(self, app_id: str) -> str | None: ...

    async def list_owned(
        self, owner_id: str, limit: int = 50, offset: int = 0
    ) -> list[MutationSnapshot]: ...


@dataclass
class _MemoryApp:
    owner_id: str
    version: int
    app_spec: AppSpec
    history: dict[int, AppSpec] = field(default_factory=dict)


class InMemoryMutationRepository:
    def __init__(self) -> None:
        self._apps: dict[str, _MemoryApp] = {}
        self._lock = asyncio.Lock()

    async def register(
        self, app_id: str, owner_id: str, app_spec: AppSpec
    ) -> MutationSnapshot:
        async with self._lock:
            if app_id in self._apps:
                raise ValueError(f"App '{app_id}' is already registered.")
            stored = app_spec.model_copy(deep=True)
            app = _MemoryApp(
                owner_id=owner_id,
                version=0,
                app_spec=stored,
                history={0: stored.model_copy(deep=True)},
            )
            self._apps[app_id] = app
            return self._snapshot(app_id, app)

    async def get_snapshot(self, app_id: str) -> MutationSnapshot | None:
        async with self._lock:
            app = self._apps.get(app_id)
            return None if app is None else self._snapshot(app_id, app)

    async def get_snapshot_at(self, app_id: str, version: int) -> AppSpec | None:
        async with self._lock:
            app = self._apps.get(app_id)
            if app is None or version not in app.history:
                return None
            return app.history[version].model_copy(deep=True)

    async def save(
        self, app_id: str, expected_version: int, app_spec: AppSpec
    ) -> MutationSnapshot:
        async with self._lock:
            app = self._apps.get(app_id)
            if app is None:
                raise KeyError(f"No app is registered with id '{app_id}'.")
            if app.version != expected_version:
                raise MutationConflictError(expected_version, app.version)
            app.version += 1
            app.app_spec = app_spec.model_copy(deep=True)
            app.history[app.version] = app.app_spec.model_copy(deep=True)
            oldest_version = app.version - 20
            for version in list(app.history):
                if version < oldest_version:
                    del app.history[version]
            return self._snapshot(app_id, app)

    async def get_owner_id(self, app_id: str) -> str | None:
        async with self._lock:
            app = self._apps.get(app_id)
            return None if app is None else app.owner_id

    async def list_owned(
        self, owner_id: str, limit: int = 50, offset: int = 0
    ) -> list[MutationSnapshot]:
        async with self._lock:
            owned = [
                (app_id, app)
                for app_id, app in self._apps.items()
                if app.owner_id == owner_id
            ]
            return [
                self._snapshot(app_id, app)
                for app_id, app in owned[offset : offset + limit]
            ]

    @staticmethod
    def _snapshot(app_id: str, app: _MemoryApp) -> MutationSnapshot:
        return MutationSnapshot(
            app_id=app_id,
            version=app.version,
            app_spec=app.app_spec.model_copy(deep=True),
        )


class SQLAlchemyMutationRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def register(
        self, app_id: str, owner_id: str, app_spec: AppSpec
    ) -> MutationSnapshot:
        values = {
            field.path: deepcopy(field.initial_value)
            for field in app_spec.state.fields
            if field.initial_value is not None
        }
        field_versions = {path: 0 for path in values}
        async with self._sessions() as session, session.begin():
            if await session.get(ApplicationRecord, app_id) is not None:
                raise ValueError(f"App '{app_id}' is already registered.")
            row = ApplicationRecord(
                app_id=app_id,
                owner_id=owner_id,
                title=app_spec.title,
                app_spec=app_spec.model_dump(mode="json"),
                version=0,
            )
            session.add(row)
            session.add(
                AppStateRecord(
                    app_id=app_id,
                    version=0,
                    values=values,
                    field_versions=field_versions,
                )
            )
            session.add(
                MutationSnapshotRecord(
                    app_id=app_id,
                    version=0,
                    app_spec=app_spec.model_dump(mode="json"),
                )
            )
        return MutationSnapshot(app_id=app_id, version=0, app_spec=app_spec)

    async def get_snapshot(self, app_id: str) -> MutationSnapshot | None:
        async with self._sessions() as session:
            row = await session.get(ApplicationRecord, app_id)
            if row is None:
                return None
            return MutationSnapshot(
                app_id=row.app_id,
                version=row.version,
                app_spec=AppSpec.model_validate(row.app_spec),
            )

    async def get_snapshot_at(self, app_id: str, version: int) -> AppSpec | None:
        async with self._sessions() as session:
            record = await session.get(MutationSnapshotRecord, (app_id, version))
            return (
                None
                if record is None
                else AppSpec.model_validate(record.app_spec)
            )

    async def save(
        self, app_id: str, expected_version: int, app_spec: AppSpec
    ) -> MutationSnapshot:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(ApplicationRecord)
                .where(
                    ApplicationRecord.app_id == app_id,
                    ApplicationRecord.version == expected_version,
                )
                .values(
                    app_spec=app_spec.model_dump(mode="json"),
                    title=app_spec.title,
                    version=ApplicationRecord.version + 1,
                    updated_at=func.now(),
                )
                .returning(ApplicationRecord.version)
            )
            new_version = result.scalar_one_or_none()
            if new_version is None:
                current_version = await session.scalar(
                    select(ApplicationRecord.version).where(
                        ApplicationRecord.app_id == app_id
                    )
                )
                if current_version is None:
                    raise KeyError(f"No app is registered with id '{app_id}'.")
                raise MutationConflictError(expected_version, current_version)

            session.add(
                MutationSnapshotRecord(
                    app_id=app_id,
                    version=new_version,
                    app_spec=app_spec.model_dump(mode="json"),
                )
            )
            await session.execute(
                delete(MutationSnapshotRecord).where(
                    MutationSnapshotRecord.app_id == app_id,
                    MutationSnapshotRecord.version < new_version - 20,
                )
            )
        return MutationSnapshot(
            app_id=app_id,
            version=new_version,
            app_spec=app_spec.model_copy(deep=True),
        )

    async def get_owner_id(self, app_id: str) -> str | None:
        async with self._sessions() as session:
            return await session.scalar(
                select(ApplicationRecord.owner_id).where(
                    ApplicationRecord.app_id == app_id
                )
            )

    async def list_owned(
        self, owner_id: str, limit: int = 50, offset: int = 0
    ) -> list[MutationSnapshot]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(ApplicationRecord)
                    .where(ApplicationRecord.owner_id == owner_id)
                    .order_by(ApplicationRecord.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
            return [
                MutationSnapshot(
                    app_id=row.app_id,
                    version=row.version,
                    app_spec=AppSpec.model_validate(row.app_spec),
                )
                for row in rows
            ]


class SQLAlchemyStateRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def initialize(self, app_id: str, app_spec: AppSpec) -> None:
        async with self._sessions() as session:
            if await session.get(AppStateRecord, app_id) is None:
                raise KeyError(f"No state was initialized for app '{app_id}'.")

    async def apply(self, request: StateSyncRequest) -> StateSyncResult:
        conflicts: list[StateConflict] = []
        events: list[StateEvent] = []
        applied_paths: list[str] = []

        async with self._sessions() as session, session.begin():
            state = await session.scalar(
                select(AppStateRecord)
                .where(AppStateRecord.app_id == request.app_id)
                .with_for_update()
            )
            if state is None:
                raise KeyError(f"No state exists for app '{request.app_id}'.")

            values = deepcopy(state.values)
            field_versions = deepcopy(state.field_versions)
            version = state.version
            for change in request.changes:
                current_version = field_versions.get(change.path, 0)
                if change.base_version != current_version:
                    conflicts.append(
                        StateConflict(
                            path=change.path,
                            expected_version=change.base_version,
                            current_version=current_version,
                        )
                    )
                    continue

                version += 1
                value = deepcopy(change.value)
                values[change.path] = value
                field_versions[change.path] = version
                created_at = datetime.now(timezone.utc)
                event = StateEvent(
                    app_id=request.app_id,
                    version=version,
                    path=change.path,
                    base_version=change.base_version,
                    source=request.source,
                    value=value,
                    created_at=created_at,
                )
                session.add(
                    StateEventRecord(
                        app_id=event.app_id,
                        version=event.version,
                        path=event.path,
                        base_version=event.base_version,
                        source=event.source.value,
                        value=event.value,
                        created_at=event.created_at,
                    )
                )
                events.append(event)
                applied_paths.append(change.path)

            state.version = version
            state.values = values
            state.field_versions = field_versions

        return StateSyncResult(
            snapshot=StateSnapshot(
                app_id=request.app_id,
                version=version,
                values=values,
                field_versions=field_versions,
            ),
            applied_paths=applied_paths,
            conflicts=conflicts,
            events=events,
        )

    async def get_snapshot(self, app_id: str) -> StateSnapshot | None:
        async with self._sessions() as session:
            row = await session.get(AppStateRecord, app_id)
            if row is None:
                return None
            return StateSnapshot(
                app_id=app_id,
                version=row.version,
                values=deepcopy(row.values),
                field_versions=deepcopy(row.field_versions),
            )

    async def get_events(
        self, app_id: str, after_version: int, limit: int = 1000
    ) -> list[StateEvent]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(StateEventRecord)
                    .where(
                        StateEventRecord.app_id == app_id,
                        StateEventRecord.version > after_version,
                    )
                    .order_by(StateEventRecord.version)
                    .limit(limit)
                )
            ).all()
            from backend.schemas.state import StateUpdateSource

            return [
                StateEvent(
                    app_id=row.app_id,
                    version=row.version,
                    path=row.path,
                    base_version=row.base_version,
                    source=StateUpdateSource(row.source),
                    value=row.value,
                    created_at=row.created_at,
                )
                for row in rows
            ]


class SQLAlchemyAgentRunRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create(self, owner_id: str, prompt: str) -> AgentRun:
        run_id = uuid4()
        created_at = datetime.now(timezone.utc)
        async with self._sessions() as session, session.begin():
            session.add(
                AgentRunRecord(
                    run_id=str(run_id),
                    owner_id=owner_id,
                    status="running",
                    request={"prompt": prompt},
                )
            )
        return AgentRun(
            run_id=run_id,
            status="running",
            prompt=prompt,
            created_at=created_at,
        )

    async def complete(
        self, run_id: UUID, result: OrchestrationResult
    ) -> AgentRun:
        completed_at = datetime.now(timezone.utc)
        async with self._sessions() as session, session.begin():
            row = await session.get(AgentRunRecord, str(run_id))
            if row is None:
                raise KeyError(f"No agent run exists with ID '{run_id}'.")
            row.status = "completed"
            row.result = result.model_dump(mode="json")
            row.completed_at = completed_at
            prompt = row.request["prompt"]
            created_at = row.created_at or completed_at
        return AgentRun(
            run_id=run_id,
            status="completed",
            prompt=prompt,
            result=result,
            created_at=created_at,
            completed_at=completed_at,
        )

    async def fail(self, run_id: UUID, error_code: str) -> AgentRun:
        completed_at = datetime.now(timezone.utc)
        async with self._sessions() as session, session.begin():
            row = await session.get(AgentRunRecord, str(run_id))
            if row is None:
                raise KeyError(f"No agent run exists with ID '{run_id}'.")
            row.status = "failed"
            row.error_code = error_code
            row.completed_at = completed_at
            prompt = row.request["prompt"]
            created_at = row.created_at or completed_at
        return AgentRun(
            run_id=run_id,
            status="failed",
            prompt=prompt,
            error_code=error_code,
            created_at=created_at,
            completed_at=completed_at,
        )

    async def get_owned(self, run_id: UUID, owner_id: str) -> AgentRun | None:
        async with self._sessions() as session:
            row = await session.get(AgentRunRecord, str(run_id))
            if row is None or row.owner_id != owner_id:
                return None
            result = (
                OrchestrationResult.model_validate(row.result)
                if row.result is not None
                else None
            )
            return AgentRun(
                run_id=UUID(row.run_id),
                status=row.status,
                prompt=row.request["prompt"],
                result=result,
                error_code=row.error_code,
                created_at=row.created_at,
                completed_at=row.completed_at,
            )


class SQLAlchemyDiagnosticRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create(
        self, app_id: str, body: RuntimeDiagnosticCreate
    ) -> RuntimeDiagnostic:
        diagnostic_id = uuid4()
        async with self._sessions() as session, session.begin():
            row = RuntimeDiagnosticRecord(
                diagnostic_id=str(diagnostic_id),
                app_id=app_id,
                app_version=body.app_version,
                category=body.category,
                message=body.message,
                resolved=False,
            )
            session.add(row)
            await session.flush()
            return RuntimeDiagnostic(
                diagnostic_id=diagnostic_id,
                app_id=app_id,
                app_version=body.app_version,
                category=body.category,
                message=body.message,
                resolved=False,
                created_at=row.created_at or datetime.now(timezone.utc),
            )

    async def list_for_app(
        self, app_id: str, limit: int = 100
    ) -> list[RuntimeDiagnostic]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(RuntimeDiagnosticRecord)
                    .where(RuntimeDiagnosticRecord.app_id == app_id)
                    .order_by(RuntimeDiagnosticRecord.created_at.desc())
                    .limit(limit)
                )
            ).all()
            return [
                RuntimeDiagnostic(
                    diagnostic_id=UUID(row.diagnostic_id),
                    app_id=row.app_id,
                    app_version=row.app_version,
                    category=row.category,
                    message=row.message,
                    resolved=row.resolved,
                    created_at=row.created_at,
                )
                for row in rows
            ]


def build_initial_state(app_spec: AppSpec) -> tuple[dict, dict]:
    values = {
        state_field.path: deepcopy(state_field.initial_value)
        for state_field in app_spec.state.fields
        if state_field.initial_value is not None
    }
    return values, {path: 0 for path in values}
