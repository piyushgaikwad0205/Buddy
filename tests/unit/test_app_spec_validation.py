import unittest

from pydantic import ValidationError

from backend.agents.specialist import _normalize_compiler_output
from backend.schemas.agents import (
    ActionDefinition,
    ActionEvent,
    ActionType,
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
    StateField,
    StateValueType,
)
from backend.services.validation_service import (
    AppSpecValidationError,
    validate_app_spec,
)


def valid_app_spec() -> AppSpec:
    return AppSpec(
        title="Welcome",
        description="A welcome screen.",
        components=["Root", "Title", "Start"],
        component_definitions=[
            ComponentDefinition(
                id="root",
                name="Root",
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 8},
            ),
            ComponentDefinition(
                id="title",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": "Welcome", "level": 1},
            ),
            ComponentDefinition(
                id="start",
                name="Start",
                type=ComponentType.BUTTON,
                properties={"label": "Start", "variant": "primary"},
            ),
        ],
        layout=[
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="title", parent_id="root"),
            LayoutNode(component_id="start", parent_id="root"),
        ],
        state=StateDefinition(
            fields=[
                StateField(
                    path="started",
                    value_type=StateValueType.BOOLEAN,
                    initial_value=False,
                )
            ]
        ),
        actions=[
            ActionDefinition(
                id="start_action",
                event=ActionEvent.CLICK,
                component_id="start",
                operation=ActionType.SET_STATE,
                state_path="started",
                value=True,
            )
        ],
    )


class AppSpecValidationTests(unittest.TestCase):
    def test_normalizes_legacy_names_and_typed_state_values(self) -> None:
        base = valid_app_spec()
        spec = base.model_copy(
            update={
                "components": ["heading", "button"],
                "state": StateDefinition(
                    fields=[
                        StateField(
                            path="started",
                            value_type=StateValueType.BOOLEAN,
                            initial_value="false",
                        )
                    ]
                ),
                "actions": [
                    base.actions[0].model_copy(update={"value": "true"})
                ],
            }
        )
        normalized = _normalize_compiler_output(spec)
        self.assertEqual(normalized.components, ["Root", "Title", "Start"])
        self.assertIs(normalized.state.fields[0].initial_value, False)
        self.assertIs(normalized.actions[0].value, True)
        validate_app_spec(normalized)

    def test_clears_unused_state_path_from_non_state_action(self) -> None:
        base = valid_app_spec()
        action = base.actions[0].model_copy(
            update={
                "operation": ActionType.NAVIGATE,
                "state_path": "form.dashboard",
                "value": "/next",
            }
        )
        normalized = _normalize_compiler_output(
            base.model_copy(update={"actions": [action]}),
            prompt="Navigate to /next.",
        )
        self.assertIsNone(normalized.actions[0].state_path)
        validate_app_spec(normalized)

    def test_removes_navigation_route_not_present_in_user_prompt(self) -> None:
        base = valid_app_spec()
        action = base.actions[0].model_copy(
            update={
                "operation": ActionType.NAVIGATE,
                "state_path": "started",
                "value": "dashboard",
            }
        )

        normalized = _normalize_compiler_output(
            base.model_copy(update={"actions": [action]}),
            prompt="Create a welcome screen with a start button.",
        )

        self.assertEqual(normalized.actions, [])
        validate_app_spec(normalized)

    def test_normalizes_model_route_to_explicit_route_in_prompt(self) -> None:
        base = valid_app_spec()
        action = base.actions[0].model_copy(
            update={
                "operation": ActionType.NAVIGATE,
                "state_path": None,
                "value": "dashboard",
            }
        )

        normalized = _normalize_compiler_output(
            base.model_copy(update={"actions": [action]}),
            prompt="Navigate to /dashboard after clicking start.",
        )

        self.assertEqual(normalized.actions[0].value, "/dashboard")
        validate_app_spec(normalized)

    def test_accepts_valid_spec_and_returns_validation_metadata(self) -> None:
        report = validate_app_spec(valid_app_spec())
        self.assertTrue(report.validated)
        self.assertEqual(report.component_count, 3)
        self.assertEqual(report.state_field_count, 1)
        self.assertEqual(report.action_count, 1)

    def test_rejects_duplicate_component_ids(self) -> None:
        spec = valid_app_spec()
        duplicate = spec.component_definitions[1].model_copy(update={"id": "root"})
        invalid = spec.model_copy(
            update={
                "component_definitions": [
                    spec.component_definitions[0],
                    duplicate,
                    spec.component_definitions[2],
                ]
            }
        )
        with self.assertRaisesRegex(AppSpecValidationError, "component IDs must be unique"):
            validate_app_spec(invalid)

    def test_rejects_unsupported_properties(self) -> None:
        spec = valid_app_spec()
        invalid_component = spec.component_definitions[1].model_copy(
            update={"properties": {"text": "Welcome", "on_click": "run_code()"}}
        )
        invalid = spec.model_copy(
            update={
                "component_definitions": [
                    spec.component_definitions[0],
                    invalid_component,
                    spec.component_definitions[2],
                ]
            }
        )
        with self.assertRaisesRegex(AppSpecValidationError, "unsupported property"):
            validate_app_spec(invalid)

    def test_rejects_unknown_layout_references(self) -> None:
        spec = valid_app_spec()
        invalid = spec.model_copy(
            update={
                "layout": [
                    LayoutNode(component_id="root", parent_id=""),
                    LayoutNode(component_id="missing", parent_id="root"),
                    LayoutNode(component_id="title", parent_id="root"),
                    LayoutNode(component_id="start", parent_id="root"),
                ],
            }
        )
        with self.assertRaisesRegex(AppSpecValidationError, "unknown component 'missing'"):
            validate_app_spec(invalid)

    def test_rejects_non_container_layout_parents(self) -> None:
        spec = valid_app_spec()
        invalid = spec.model_copy(
            update={
                "layout": [
                    LayoutNode(component_id="root", parent_id=""),
                    LayoutNode(component_id="title", parent_id="root"),
                    LayoutNode(component_id="start", parent_id="title"),
                ]
            }
        )
        with self.assertRaisesRegex(AppSpecValidationError, "must be a container"):
            validate_app_spec(invalid)

    def test_rejects_actions_with_unknown_state_paths(self) -> None:
        spec = valid_app_spec()
        action = spec.actions[0].model_copy(update={"state_path": "unknown.path"})
        invalid = spec.model_copy(update={"actions": [action]})
        with self.assertRaisesRegex(AppSpecValidationError, "unknown state path"):
            validate_app_spec(invalid)

    def test_rejects_unsupported_action_types_at_schema_boundary(self) -> None:
        with self.assertRaises(ValidationError):
            ActionDefinition(
                id="unsafe",
                event=ActionEvent.CLICK,
                component_id="start",
                operation="execute_script",
            )

    def test_rejects_dotted_state_paths_at_schema_boundary(self) -> None:
        with self.assertRaises(ValidationError):
            StateField(path="form.name", value_type=StateValueType.STRING)

    def test_rejects_layouts_exceeding_nesting_limit(self) -> None:
        components = [
            ComponentDefinition(
                id=f"node{index}",
                name=f"Node {index}",
                type=ComponentType.CONTAINER if index < 8 else ComponentType.TEXT,
                properties={} if index < 8 else {"text": "Leaf"},
            )
            for index in range(9)
        ]
        layout = [
            LayoutNode(
                component_id=component.id,
                parent_id=components[index - 1].id if index else "",
            )
            for index, component in enumerate(components)
        ]
        invalid = AppSpec(
            title="Deep layout",
            description="A layout deeper than the supported limit.",
            components=[component.name for component in components],
            component_definitions=components,
            layout=layout,
            state=StateDefinition(fields=[]),
            actions=[],
        )
        with self.assertRaisesRegex(AppSpecValidationError, "nesting"):
            validate_app_spec(invalid)

    def test_rejects_layout_cycles(self) -> None:
        spec = valid_app_spec()
        invalid = spec.model_copy(
            update={
                "layout": [
                    LayoutNode(component_id="root", parent_id="start"),
                    LayoutNode(component_id="title", parent_id="root"),
                    LayoutNode(component_id="start", parent_id="root"),
                ]
            }
        )
        with self.assertRaisesRegex(AppSpecValidationError, "cycles"):
            validate_app_spec(invalid)


if __name__ == "__main__":
    unittest.main()
