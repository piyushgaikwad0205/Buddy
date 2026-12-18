from typing import Annotated, Literal

from pydantic import Field

from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    JSONValue,
    StrictModel,
)
from backend.schemas.state import APP_ID_PATTERN


class SetPropertyMutation(StrictModel):
    operation: Literal["set_property"]
    component_id: str
    property_name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    value: JSONValue


class InsertComponentMutation(StrictModel):
    operation: Literal["insert_component"]
    component: ComponentDefinition
    parent_id: str


class RemoveComponentMutation(StrictModel):
    operation: Literal["remove_component"]
    component_id: str


MutationPatch = Annotated[
    SetPropertyMutation | InsertComponentMutation | RemoveComponentMutation,
    Field(discriminator="operation"),
]


class MutationRequest(StrictModel):
    app_id: str = Field(pattern=APP_ID_PATTERN)
    expected_version: int = Field(ge=0)
    changes: list[MutationPatch] = Field(min_length=1, max_length=25)


class MutationRollbackRequest(StrictModel):
    app_id: str = Field(pattern=APP_ID_PATTERN)
    expected_version: int = Field(ge=0)
    target_version: int = Field(ge=0)


class MutationSnapshot(StrictModel):
    app_id: str
    version: int = Field(ge=0)
    app_spec: AppSpec


class MutationResult(StrictModel):
    snapshot: MutationSnapshot
    applied_changes: list[MutationPatch]
    rolled_back_from: int | None = None
