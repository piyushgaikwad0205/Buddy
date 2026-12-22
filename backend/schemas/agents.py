from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

COMPONENT_ID_PATTERN = r"^[a-z][a-z0-9_-]{0,63}$"
STATE_PATH_PATTERN = r"^[A-Za-z][A-Za-z0-9_]{0,127}$"
JSONValue = str | int | float | bool | list[Any] | dict[str, Any] | None


class AgentRole(StrEnum):
    COMPILER = "compiler"
    STATE = "state"
    MUTATION = "mutation"
    REPAIR = "repair"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ComponentType(StrEnum):
    CONTAINER = "container"
    HEADING = "heading"
    TEXT = "text"
    INPUT = "input"
    BUTTON = "button"
    LIST = "list"
    LIST_ITEM = "list_item"
    FORM = "form"
    CHECKBOX = "checkbox"
    SELECT = "select"
    TEXTAREA = "textarea"
    SLIDER = "slider"
    STATISTICS_CARD = "statistics_card"
    PROGRESS = "progress"
    CODE_BLOCK = "code_block"
    ALGORITHM_VIZ = "algorithm_viz"
    MATH_PLOT = "math_plot"
    EQUATION_SOLVER = "equation_solver"
    FLOW_GRAPH = "flow_graph"
    SIMULATION_RUNNER = "simulation_runner"
    INTERACTIVE_SIMULATOR = "interactive_simulator"
    SIMULATION_ARTIFACT = "simulation_artifact"
    THREE_SCENE = "three_scene"
    THREE_OBJECT = "three_object"
    THREE_MODEL = "three_model"
    THREE_TEXT = "three_text"
    THREE_BACKGROUND = "three_background"
    THREE_PARTICLES = "three_particles"
    THREE_ENVIRONMENT = "three_environment"
    THREE_LIGHTING = "three_lighting"
    THREE_CAMERA = "three_camera"
    THREE_GROUP = "three_group"


class ActionEvent(StrEnum):
    CLICK = "click"
    SUBMIT = "submit"
    INPUT = "input"
    CHANGE = "change"
    TOGGLE = "toggle"


class ActionType(StrEnum):
    SET_STATE = "set_state"
    APPEND_ITEM = "append_item"
    REMOVE_ITEM = "remove_item"
    TOGGLE_STATE = "toggle_state"
    NAVIGATE = "navigate"
    SHOW = "show"
    HIDE = "hide"


class StateValueType(StrEnum):
    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class ComponentDefinition(StrictModel):
    id: str = Field(pattern=COMPONENT_ID_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    type: ComponentType
    properties: dict[str, Any] = Field(default_factory=dict, max_length=30)


class LayoutNode(StrictModel):
    component_id: str = Field(pattern=COMPONENT_ID_PATTERN)
    parent_id: str = Field(
        max_length=64,
        description="Parent container component ID; use an empty string for the root.",
    )
    direction: Literal["row", "column"] = "column"


class StateField(StrictModel):
    path: str = Field(
        pattern=STATE_PATH_PATTERN,
        max_length=128,
        description="A single state identifier, such as started or formData.",
    )
    value_type: StateValueType
    initial_value: JSONValue = Field(
        default=None,
        description="A JSON value matching value_type; booleans and numbers are unquoted.",
    )
    required: bool = False


class StateDefinition(StrictModel):
    fields: list[StateField] = Field(max_length=50)


class ActionDefinition(StrictModel):
    id: str = Field(pattern=COMPONENT_ID_PATTERN)
    event: ActionEvent
    component_id: str = Field(pattern=COMPONENT_ID_PATTERN)
    operation: ActionType
    state_path: str | None = Field(default=None, max_length=128)
    value: JSONValue = Field(
        default=None,
        description="A JSON value matching the referenced state type.",
    )


class AppSpec(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    components: list[str] = Field(min_length=1, max_length=50)
    component_definitions: list[ComponentDefinition] = Field(
        min_length=1, max_length=50
    )
    layout: list[LayoutNode] = Field(min_length=1, max_length=50)
    state: StateDefinition
    actions: list[ActionDefinition] = Field(max_length=100)


class ValidationReport(StrictModel):
    schema_version: Literal["1.0"]
    component_count: int
    state_field_count: int
    action_count: int
    validated: Literal[True] = True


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
