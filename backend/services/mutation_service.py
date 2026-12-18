from backend.schemas.agents import AppSpec, ComponentType, LayoutNode
from backend.schemas.mutation import (
    InsertComponentMutation,
    MutationPatch,
    MutationRequest,
    MutationResult,
    MutationRollbackRequest,
    MutationSnapshot,
    RemoveComponentMutation,
    SetPropertyMutation,
)
from backend.db.repositories import (
    InMemoryMutationRepository,
    MutationRepository,
)
from backend.services.errors import MutationConflictError
from backend.services.validation_service import (
    AppSpecValidationError,
    PROPERTY_TYPES,
    validate_app_spec,
)

MAX_MUTATION_HISTORY = 20


class MutationValidationError(ValueError):
    pass


class MutationService:
    def __init__(self, repository: MutationRepository | None = None) -> None:
        self._repository = (
            repository
            if repository is not None
            else InMemoryMutationRepository()
        )

    async def register(
        self, app_id: str, app_spec: AppSpec, owner_id: str = "local"
    ) -> MutationSnapshot:
        validate_app_spec(app_spec)
        return await self._repository.register(app_id, owner_id, app_spec)

    async def get_snapshot(self, app_id: str) -> MutationSnapshot:
        snapshot = await self._repository.get_snapshot(app_id)
        if snapshot is None:
            raise KeyError(f"No app is registered with id '{app_id}'.")
        return snapshot

    async def get_owner_id(self, app_id: str) -> str | None:
        return await self._repository.get_owner_id(app_id)

    async def list_owned(
        self, owner_id: str, limit: int = 50, offset: int = 0
    ) -> list[MutationSnapshot]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        if offset < 0:
            raise ValueError("offset must be zero or greater.")
        return await self._repository.list_owned(owner_id, limit, offset)

    async def apply(self, request: MutationRequest) -> MutationResult:
        current = await self.get_snapshot(request.app_id)
        self._require_version(request.expected_version, current.version)
        candidate = current.app_spec.model_copy(deep=True)

        try:
            for change in request.changes:
                self._apply_change(candidate, change)
            validate_app_spec(candidate)
        except AppSpecValidationError as exc:
            raise MutationValidationError(str(exc)) from exc

        snapshot = await self._repository.save(
            request.app_id,
            request.expected_version,
            candidate,
        )
        return MutationResult(
            snapshot=snapshot,
            applied_changes=request.changes,
        )

    async def rollback(
        self, request: MutationRollbackRequest
    ) -> MutationResult:
        current = await self.get_snapshot(request.app_id)
        self._require_version(request.expected_version, current.version)
        if request.target_version >= current.version:
            raise ValueError("Rollback target must be an earlier version.")
        target = await self._repository.get_snapshot_at(
            request.app_id, request.target_version
        )
        if target is None:
            raise ValueError(
                f"Rollback version {request.target_version} is unavailable."
            )
        validate_app_spec(target)
        snapshot = await self._repository.save(
            request.app_id,
            request.expected_version,
            target,
        )
        return MutationResult(
            snapshot=snapshot,
            applied_changes=[],
            rolled_back_from=current.version,
        )

    @staticmethod
    def _apply_change(app_spec: AppSpec, change: MutationPatch) -> None:
        components = {
            component.id: component for component in app_spec.component_definitions
        }

        if isinstance(change, SetPropertyMutation):
            component = components.get(change.component_id)
            if component is None:
                raise MutationValidationError(
                    f"Unknown component '{change.component_id}'."
                )
            allowed = PROPERTY_TYPES[component.type]
            if change.property_name not in allowed:
                raise MutationValidationError(
                    f"Property '{change.property_name}' is not supported for "
                    f"component '{change.component_id}'."
                )
            component.properties[change.property_name] = change.value
            return

        if isinstance(change, InsertComponentMutation):
            if change.component.id in components:
                raise MutationValidationError(
                    f"Component '{change.component.id}' already exists."
                )
            parent = components.get(change.parent_id)
            if parent is None or parent.type != ComponentType.CONTAINER:
                raise MutationValidationError(
                    f"Parent '{change.parent_id}' must be an existing container."
                )
            app_spec.component_definitions.append(change.component)
            app_spec.components.append(change.component.name)
            app_spec.layout.append(
                LayoutNode(
                    component_id=change.component.id,
                    parent_id=change.parent_id,
                )
            )
            return

        if isinstance(change, RemoveComponentMutation):
            component = components.get(change.component_id)
            if component is None:
                raise MutationValidationError(
                    f"Unknown component '{change.component_id}'."
                )
            layout_by_id = {node.component_id: node for node in app_spec.layout}
            node = layout_by_id[change.component_id]
            if node.parent_id == "":
                raise MutationValidationError("The root component cannot be removed.")
            if any(
                child.parent_id == change.component_id for child in app_spec.layout
            ):
                raise MutationValidationError(
                    "Only leaf components can be removed."
                )
            if any(
                action.component_id == change.component_id
                for action in app_spec.actions
            ):
                raise MutationValidationError(
                    "A component referenced by an action cannot be removed."
                )
            app_spec.component_definitions = [
                item
                for item in app_spec.component_definitions
                if item.id != change.component_id
            ]
            app_spec.components = [
                item.name for item in app_spec.component_definitions
            ]
            app_spec.layout = [
                item
                for item in app_spec.layout
                if item.component_id != change.component_id
            ]
            return

        raise MutationValidationError("Unsupported mutation operation.")

    @staticmethod
    def _require_version(expected_version: int, current_version: int) -> None:
        if expected_version != current_version:
            raise MutationConflictError(expected_version, current_version)

