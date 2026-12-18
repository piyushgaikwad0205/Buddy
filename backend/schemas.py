from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentRole(StrEnum):
    COMPILER = "compiler"
    STATE = "state"
    MUTATION = "mutation"
    REPAIR = "repair"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppSpec(StrictModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    components: list[str] = Field(min_length=1, max_length=20)


class StateChange(StrictModel):
    path: str = Field(min_length=1, max_length=256)
    value: Any


class StateSyncPlan(StrictModel):
    updates: list[StateChange] = Field(max_length=100)
    conflicts: list[str] = Field(max_length=50)


class UIChange(StrictModel):
    component_id: str = Field(min_length=1, max_length=128)
    operation: Literal[
        "set_text",
        "set_attribute",
        "insert_component",
        "remove_component",
    ]
    value: Any = None


class MutationPlan(StrictModel):
    changes: list[UIChange] = Field(max_length=100)


class RepairPlan(StrictModel):
    diagnosis: str = Field(min_length=1, max_length=1000)
    actions: list[str] = Field(max_length=20)
    requires_confirmation: bool


class OrchestrationResult(StrictModel):
    specialist: AgentRole
    result: dict[str, Any]


SPECIALIST_OUTPUT_MODELS: dict[AgentRole, type[StrictModel]] = {
    AgentRole.COMPILER: AppSpec,
    AgentRole.STATE: StateSyncPlan,
    AgentRole.MUTATION: MutationPlan,
    AgentRole.REPAIR: RepairPlan,
}
