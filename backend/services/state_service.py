import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from backend.schemas.agents import JSONValue
from backend.schemas.state import (
    StateConflict,
    StateEvent,
    StateSnapshot,
    StateSyncRequest,
    StateSyncResult,
)
from backend.schemas.agents import AppSpec


@dataclass
class _AppState:
    version: int = 0
    values: dict[str, JSONValue] = field(default_factory=dict)
    field_versions: dict[str, int] = field(default_factory=dict)
    events: list[StateEvent] = field(default_factory=list)


class StateRepository(Protocol):
    async def initialize(self, app_id: str, app_spec: AppSpec) -> None: ...

    async def apply(self, request: StateSyncRequest) -> StateSyncResult: ...

    async def get_snapshot(self, app_id: str) -> StateSnapshot | None: ...

    async def get_events(
        self, app_id: str, after_version: int
    ) -> list[StateEvent]: ...


class InMemoryStateRepository:
    def __init__(self) -> None:
        self._states: dict[str, _AppState] = {}
        self._lock = asyncio.Lock()

    async def initialize(self, app_id: str, app_spec: AppSpec) -> None:
        initial_values = {
            field.path: deepcopy(field.initial_value)
            for field in app_spec.state.fields
            if field.initial_value is not None
        }
        async with self._lock:
            if app_id in self._states:
                raise ValueError(f"State for app '{app_id}' is already initialized.")
            self._states[app_id] = _AppState(
                values=initial_values,
                field_versions={path: 0 for path in initial_values},
            )

    async def apply(self, request: StateSyncRequest) -> StateSyncResult:
        async with self._lock:
            app_state = self._states.setdefault(request.app_id, _AppState())
            applied_paths: list[str] = []
            conflicts: list[StateConflict] = []
            emitted_events: list[StateEvent] = []

            for change in request.changes:
                current_version = app_state.field_versions.get(change.path, 0)
                if change.base_version != current_version:
                    conflicts.append(
                        StateConflict(
                            path=change.path,
                            expected_version=change.base_version,
                            current_version=current_version,
                        )
                    )
                    continue

                app_state.version += 1
                value = deepcopy(change.value)
                app_state.values[change.path] = value
                app_state.field_versions[change.path] = app_state.version
                event = StateEvent(
                    app_id=request.app_id,
                    version=app_state.version,
                    path=change.path,
                    base_version=change.base_version,
                    source=request.source,
                    value=value,
                    created_at=datetime.now(timezone.utc),
                )
                app_state.events.append(event)
                emitted_events.append(event)
                applied_paths.append(change.path)

            return StateSyncResult(
                snapshot=self._snapshot(request.app_id, app_state),
                applied_paths=applied_paths,
                conflicts=conflicts,
                events=emitted_events,
            )

    async def get_snapshot(self, app_id: str) -> StateSnapshot | None:
        async with self._lock:
            app_state = self._states.get(app_id)
            if app_state is None:
                return None
            return self._snapshot(app_id, app_state)

    async def get_events(
        self, app_id: str, after_version: int
    ) -> list[StateEvent]:
        async with self._lock:
            app_state = self._states.get(app_id)
            if app_state is None:
                return []
            return [
                event.model_copy(deep=True)
                for event in app_state.events
                if event.version > after_version
            ]

    @staticmethod
    def _snapshot(app_id: str, app_state: _AppState) -> StateSnapshot:
        return StateSnapshot(
            app_id=app_id,
            version=app_state.version,
            values=deepcopy(app_state.values),
            field_versions=deepcopy(app_state.field_versions),
        )


class StateService:
    def __init__(self, repository: StateRepository | None = None) -> None:
        self._repository = (
            repository if repository is not None else InMemoryStateRepository()
        )

    async def initialize(self, app_id: str, app_spec: AppSpec) -> None:
        await self._repository.initialize(app_id, app_spec)

    async def synchronize(self, request: StateSyncRequest) -> StateSyncResult:
        return await self._repository.apply(request)

    async def get_snapshot(self, app_id: str) -> StateSnapshot:
        snapshot = await self._repository.get_snapshot(app_id)
        if snapshot is None:
            raise KeyError(f"No state exists for app '{app_id}'.")
        return snapshot

    async def get_events(
        self, app_id: str, after_version: int = 0
    ) -> list[StateEvent]:
        if after_version < 0:
            raise ValueError("after_version must be zero or greater.")
        if await self._repository.get_snapshot(app_id) is None:
            raise KeyError(f"No state exists for app '{app_id}'.")
        return await self._repository.get_events(app_id, after_version)
