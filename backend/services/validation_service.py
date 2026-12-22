import json
import math
from typing import Any

from backend.schemas.agents import (
    ActionDefinition,
    ActionEvent,
    ActionType,
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateField,
    StateValueType,
    ValidationReport,
)

MAX_COMPONENTS = 50
MAX_LAYOUT_DEPTH = 8
MAX_TEXT_LENGTH = 1000

PROPERTY_TYPES: dict[ComponentType, dict[str, tuple[type, ...]]] = {
    ComponentType.CONTAINER: {
        "direction": (str,),
        "gap": (int,),
        "align": (str,),
        "padding": (int,),
        "background": (str,),
    },
    ComponentType.HEADING: {"text": (str,), "level": (int,)},
    ComponentType.TEXT: {"text": (str,), "state_path": (str,), "bind": (str,)},
    ComponentType.INPUT: {
        "label": (str,),
        "placeholder": (str,),
        "input_type": (str,),
        "required": (bool,),
        "value": (str,),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.BUTTON: {
        "label": (str,),
        "variant": (str,),
        "disabled": (bool,),
    },
    ComponentType.LIST: {"empty_message": (str,), "ordered": (bool,), "state_path": (str,), "bind": (str,)},
    ComponentType.LIST_ITEM: {"text": (str,)},
    ComponentType.FORM: {"label": (str,), "submit_label": (str,)},
    ComponentType.CHECKBOX: {"label": (str,), "checked": (bool,), "state_path": (str,), "bind": (str,)},
    ComponentType.SELECT: {
        "label": (str,),
        "options": (list,),
        "placeholder": (str,),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.TEXTAREA: {
        "label": (str,),
        "placeholder": (str,),
        "rows": (int,),
        "required": (bool,),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.SLIDER: {
        "label": (str,),
        "min": (int, float),
        "max": (int, float),
        "step": (int, float),
        "value": (int, float),
        "unit": (str,),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.STATISTICS_CARD: {
        "label": (str,),
        "value": (str, int, float),
        "unit": (str,),
        "trend": (str,),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.PROGRESS: {
        "label": (str,),
        "value": (int, float),
        "max": (int, float),
        "state_path": (str,),
        "bind": (str,),
    },
    ComponentType.CODE_BLOCK: {
        "title": (str,),
        "language": (str,),
        "code": (str,),
    },
    ComponentType.ALGORITHM_VIZ: {
        "title": (str,),
        "kind": (str,),
        "values": (list,),
        "target": (str, int, float),
        "steps": (list,),
    },
    ComponentType.MATH_PLOT: {
        "title": (str,),
        "expr": (str,),
        "expressions": (list,),
        "x_min": (int, float),
        "x_max": (int, float),
        "y_min": (int, float),
        "y_max": (int, float),
        "x_label": (str,),
        "y_label": (str,),
        "animate_time": (bool,),
    },
    ComponentType.EQUATION_SOLVER: {
        "title": (str,),
        "mode": (str,),
        "expr": (str,),
        "a": (int, float),
        "b": (int, float),
        "symbolic_result": (str,),
        "steps": (list,),
        "roots": (list,),
    },
    ComponentType.FLOW_GRAPH: {
        "title": (str,),
        "nodes": (list,),
        "edges": (list,),
    },
    ComponentType.SIMULATION_RUNNER: {
        "title": (str,),
        "operation": (str,),
        "inputs": (list,),
        "description": (str,),
        "auto_run": (bool,),
        "visual_mode": (str,),
    },
    ComponentType.INTERACTIVE_SIMULATOR: {
        "title": (str,),
        "subtitle": (str,),
        "kpis": (list,),
        "inputs": (list,),
        "diagram": (dict,),
        "primary_result": (dict,),
        "secondary_results": (list,),
        "status_rules": (list,),
        "formula_note": (str,),
    },
    ComponentType.SIMULATION_ARTIFACT: {
        "title": (str,),
        "subtitle": (str,),
        "html": (str,),
        "height": (int, float),
    },
    ComponentType.THREE_SCENE: {
        "background": (str,),
        "height": (int, float),
        "camera_position": (list,),
        "show_grid": (bool,),
        "title": (str,),
    },
    ComponentType.THREE_OBJECT: {
        "geometry": (str,),
        "shape": (str,),
        "args": (list,),
        "color": (str,),
        "position": (list,),
        "rotation": (list,),
        "scale": (list,),
        "transform": (dict,),
        "material": (dict,),
        "animation": (dict,),
        "expressions": (dict,),
        "state_bindings": (dict,),
    },
    ComponentType.THREE_GROUP: {
        "position": (list,),
        "rotation": (list,),
        "scale": (list,),
        "transform": (dict,),
        "animation": (dict,),
        "expressions": (dict,),
        "state_bindings": (dict,),
    },
    ComponentType.THREE_MODEL: {
        "model_url": (str,),
        "asset_id": (str,),
        "label": (str,),
        "geometry": (str,),
        "color": (str,),
        "position": (list,),
        "rotation": (list,),
        "scale": (list,),
        "transform": (dict,),
        "material": (dict,),
        "animation": (dict,),
        "state_bindings": (dict,),
    },
    ComponentType.THREE_TEXT: {
        "text": (str,),
        "color": (str,),
        "size": (int, float),
        "position": (list,),
        "rotation": (list,),
        "transform": (dict,),
    },
    ComponentType.THREE_BACKGROUND: {"color": (str,)},
    ComponentType.THREE_PARTICLES: {
        "count": (int,),
        "color": (str,),
        "secondary_color": (str,),
        "size": (int, float),
        "radius": (int, float),
        "mode": (str,),
        "animation": (dict,),
        "state_bindings": (dict,),
    },
    ComponentType.THREE_ENVIRONMENT: {"preset": (str,)},
    ComponentType.THREE_LIGHTING: {
        "intensity": (int, float),
        "color": (str,),
        "position": (list,),
    },
    ComponentType.THREE_CAMERA: {
        "position": (list,),
        "fov": (int, float),
    },
}

CONTAINER_TYPES = {
    ComponentType.CONTAINER,
    ComponentType.THREE_SCENE,
    ComponentType.THREE_GROUP,
}

REQUIRED_PROPERTIES: dict[ComponentType, set[str]] = {
    ComponentType.HEADING: {"text"},
    ComponentType.TEXT: {"text"},
    ComponentType.INPUT: {"label"},
    ComponentType.BUTTON: {"label"},
    ComponentType.LIST_ITEM: {"text"},
    ComponentType.CHECKBOX: {"label"},
    ComponentType.SELECT: {"label", "options"},
    ComponentType.TEXTAREA: {"label"},
}

ALLOWED_EVENTS: dict[ComponentType, set[ActionEvent]] = {
    ComponentType.BUTTON: {ActionEvent.CLICK},
    ComponentType.FORM: {ActionEvent.SUBMIT},
    ComponentType.INPUT: {ActionEvent.INPUT, ActionEvent.CHANGE},
    ComponentType.CHECKBOX: {ActionEvent.CHANGE, ActionEvent.TOGGLE},
    ComponentType.SELECT: {ActionEvent.CHANGE},
    ComponentType.TEXTAREA: {ActionEvent.INPUT, ActionEvent.CHANGE},
    ComponentType.SLIDER: {ActionEvent.INPUT, ActionEvent.CHANGE},
    ComponentType.THREE_OBJECT: {ActionEvent.CLICK},
    ComponentType.THREE_GROUP: {ActionEvent.CLICK},
    ComponentType.THREE_MODEL: {ActionEvent.CLICK},
}

STATE_OPERATIONS = {
    ActionType.SET_STATE,
    ActionType.APPEND_ITEM,
    ActionType.REMOVE_ITEM,
    ActionType.TOGGLE_STATE,
}


class AppSpecValidationError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("AppSpec validation failed: " + "; ".join(errors))


def _value_matches_type(value: Any, value_type: StateValueType) -> bool:
    if value_type == StateValueType.STRING:
        return isinstance(value, str)
    if value_type == StateValueType.NUMBER:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )
    if value_type == StateValueType.BOOLEAN:
        return isinstance(value, bool)
    if value_type == StateValueType.ARRAY:
        return isinstance(value, list)
    if value_type == StateValueType.OBJECT:
        return isinstance(value, dict)
    return False


def _validate_json_value(value: Any, path: str, errors: list[str]) -> None:
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        errors.append(f"{path} must contain JSON-compatible values.")


def _validate_component_properties(
    component: ComponentDefinition, errors: list[str]
) -> None:
    allowed = PROPERTY_TYPES[component.type]
    required = REQUIRED_PROPERTIES.get(component.type, set())
    prefix = f"component '{component.id}' properties"

    for key in sorted(required - component.properties.keys()):
        errors.append(f"{prefix} is missing required property '{key}'.")

    for key, value in component.properties.items():
        expected_types = allowed.get(key)
        if expected_types is None:
            errors.append(f"{prefix} contains unsupported property '{key}'.")
            continue

        if not isinstance(value, expected_types) or (
            int in expected_types and isinstance(value, bool)
        ):
            expected_names = " or ".join(item.__name__ for item in expected_types)
            errors.append(
                f"{prefix}.{key} must be of type {expected_names}."
            )
            continue

        _validate_json_value(value, f"{prefix}.{key}", errors)
        if component.type == ComponentType.CODE_BLOCK and key == "code":
            max_len = 16000
        elif component.type == ComponentType.SIMULATION_ARTIFACT and key == "html":
            max_len = 32000
        else:
            max_len = MAX_TEXT_LENGTH
        if isinstance(value, str) and len(value) > max_len:
            errors.append(
                f"{prefix}.{key} must not exceed {max_len} characters."
            )

    if component.type == ComponentType.CONTAINER:
        if component.properties.get("direction", "column") not in {"row", "column"}:
            errors.append(f"{prefix}.direction must be 'row' or 'column'.")
        if component.properties.get("align", "stretch") not in {
            "start",
            "center",
            "end",
            "stretch",
        }:
            errors.append(
                f"{prefix}.align must be start, center, end, or stretch."
            )
        for field in ("gap", "padding"):
            value = component.properties.get(field, 0)
            if isinstance(value, int) and not isinstance(value, bool):
                if not 0 <= value <= 64:
                    errors.append(f"{prefix}.{field} must be between 0 and 64.")

    if component.type == ComponentType.HEADING:
        level = component.properties.get("level", 1)
        if isinstance(level, int) and not isinstance(level, bool):
            if level < 1 or level > 6:
                errors.append(f"{prefix}.level must be between 1 and 6.")

    if component.type == ComponentType.INPUT:
        input_type = component.properties.get("input_type", "text")
        if input_type not in {"text", "email", "number", "password", "search"}:
            errors.append(
                f"{prefix}.input_type must be text, email, number, password, or search."
            )

    if component.type == ComponentType.BUTTON:
        variant = component.properties.get("variant", "primary")
        if variant not in {"primary", "secondary", "danger", "ghost"}:
            errors.append(
                f"{prefix}.variant must be primary, secondary, danger, or ghost."
            )

    if component.type == ComponentType.SELECT:
        options = component.properties.get("options")
        if isinstance(options, list):
            if not options or len(options) > 50:
                errors.append(f"{prefix}.options must contain 1 to 50 entries.")
            if any(not isinstance(option, str) or not option.strip() for option in options):
                errors.append(f"{prefix}.options must contain non-empty strings.")

    if component.type == ComponentType.TEXTAREA:
        rows = component.properties.get("rows", 3)
        if isinstance(rows, int) and not isinstance(rows, bool):
            if rows < 1 or rows > 20:
                errors.append(f"{prefix}.rows must be between 1 and 20.")


def _validate_layout(
    spec: AppSpec,
    components_by_id: dict[str, ComponentDefinition],
    errors: list[str],
) -> None:
    component_ids = set(components_by_id)
    nodes_by_id: dict[str, LayoutNode] = {}
    for node in spec.layout:
        if node.component_id in nodes_by_id:
            errors.append(
                f"component '{node.component_id}' appears more than once in layout."
            )
        nodes_by_id[node.component_id] = node
        if node.component_id not in component_ids:
            errors.append(
                f"layout references unknown component '{node.component_id}'."
            )

    for component_id in sorted(component_ids - set(nodes_by_id)):
        errors.append(f"component '{component_id}' is missing from layout.")

    roots = [node for node in spec.layout if node.parent_id == ""]
    if len(roots) != 1:
        errors.append("layout must contain exactly one root component.")

    children_by_parent: dict[str, list[str]] = {}
    for node in spec.layout:
        if node.parent_id == "":
            continue
        parent = components_by_id.get(node.parent_id)
        if parent is None:
            errors.append(
                f"layout references unknown parent component '{node.parent_id}'."
            )
        elif parent.type not in CONTAINER_TYPES:
            errors.append(
                f"layout parent '{node.parent_id}' must be a container component."
            )
        children_by_parent.setdefault(node.parent_id, []).append(node.component_id)

    reachable: set[str] = set()
    reported_cycles: set[frozenset[str]] = set()

    def walk(component_id: str, depth: int, ancestors: set[str]) -> None:
        if depth > MAX_LAYOUT_DEPTH:
            errors.append(
                f"layout nesting must not exceed {MAX_LAYOUT_DEPTH} levels."
            )
            return
        if component_id in ancestors:
            cycle = frozenset(ancestors | {component_id})
            if cycle not in reported_cycles:
                errors.append("layout must not contain cycles.")
                reported_cycles.add(cycle)
            return
        if component_id in reachable:
            return

        reachable.add(component_id)
        next_ancestors = ancestors | {component_id}
        for child_id in children_by_parent.get(component_id, []):
            walk(child_id, depth + 1, next_ancestors)

    for root in roots:
        walk(root.component_id, 1, set())

    for component_id in nodes_by_id:
        if component_id not in reachable:
            errors.append(
                f"layout component '{component_id}' is not connected to the root."
            )
            walk(component_id, 1, set())


def _validate_state_field(field: StateField, errors: list[str]) -> None:
    if field.initial_value is None:
        if field.required:
            errors.append(
                f"required state field '{field.path}' needs an initial value."
            )
        return
    if not _value_matches_type(field.initial_value, field.value_type):
        errors.append(
            f"state field '{field.path}' initial value does not match "
            f"{field.value_type.value}."
        )
    _validate_json_value(field.initial_value, f"state field '{field.path}'", errors)


def _validate_action(
    action: ActionDefinition,
    components_by_id: dict[str, ComponentDefinition],
    state_by_path: dict[str, StateField],
    errors: list[str],
) -> None:
    component = components_by_id.get(action.component_id)
    if component is None:
        errors.append(
            f"action '{action.id}' references unknown component '{action.component_id}'."
        )
    else:
        allowed_events = ALLOWED_EVENTS.get(component.type)
        if allowed_events is not None and action.event not in allowed_events:
            allowed = ", ".join(sorted(event.value for event in allowed_events))
            errors.append(
                f"action '{action.id}' event '{action.event.value}' is not supported "
                f"by component '{action.component_id}'; allowed events: {allowed}."
            )

    state_field = None
    if action.state_path:
        state_field = state_by_path.get(action.state_path)
        if state_field is None:
            errors.append(
                f"action '{action.id}' references unknown state path "
                f"'{action.state_path}'."
            )

    if action.operation in STATE_OPERATIONS and not action.state_path:
        errors.append(
            f"action '{action.id}' requires a state_path for "
            f"'{action.operation.value}'."
        )

    if state_field is not None:
        if action.operation == ActionType.TOGGLE_STATE:
            if state_field.value_type != StateValueType.BOOLEAN:
                errors.append(
                    f"action '{action.id}' can only toggle a boolean state field."
                )
        elif action.operation in {ActionType.APPEND_ITEM, ActionType.REMOVE_ITEM}:
            if state_field.value_type != StateValueType.ARRAY:
                errors.append(
                    f"action '{action.id}' requires an array state field."
                )
        elif action.operation == ActionType.SET_STATE:
            if not _value_matches_type(action.value, state_field.value_type):
                errors.append(
                    f"action '{action.id}' value does not match state path "
                    f"'{action.state_path}'."
                )

    if action.operation == ActionType.NAVIGATE:
        destination = action.value
        if (
            not isinstance(destination, str)
            or not destination.startswith("/")
            or destination.startswith("//")
        ):
            errors.append(
                f"action '{action.id}' navigation must use an internal absolute path."
            )

    _validate_json_value(action.value, f"action '{action.id}' value", errors)


def validate_app_spec(spec: AppSpec) -> ValidationReport:
    errors: list[str] = []
    components = spec.component_definitions

    if len(components) > MAX_COMPONENTS:
        errors.append(f"an AppSpec must not exceed {MAX_COMPONENTS} components.")

    component_ids = [component.id for component in components]
    if len(component_ids) != len(set(component_ids)):
        errors.append("component IDs must be unique.")

    names = [component.name.casefold() for component in components]
    if len(names) != len(set(names)):
        errors.append("component names must be unique.")

    component_names = [component.name for component in components]
    if spec.components != component_names:
        errors.append(
            "legacy components must match component definition names in order."
        )

    for component in components:
        _validate_component_properties(component, errors)

    component_id_set = set(component_ids)
    components_by_id = {component.id: component for component in components}
    _validate_layout(spec, components_by_id, errors)

    state_fields = spec.state.fields
    state_paths = [field.path for field in state_fields]
    if len(state_paths) != len(set(state_paths)):
        errors.append("state paths must be unique.")
    state_by_path = {field.path: field for field in state_fields}
    for field in state_fields:
        _validate_state_field(field, errors)

    actions = spec.actions
    action_ids = [action.id for action in actions]
    if len(action_ids) != len(set(action_ids)):
        errors.append("action IDs must be unique.")

    for action in actions:
        _validate_action(action, components_by_id, state_by_path, errors)

    if errors:
        raise AppSpecValidationError(errors)

    return ValidationReport(
        schema_version=spec.schema_version,
        component_count=len(components),
        state_field_count=len(state_fields),
        action_count=len(actions),
    )
