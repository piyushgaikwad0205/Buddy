import unittest

from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
)
from backend.schemas.mutation import (
    MutationRequest,
    MutationRollbackRequest,
)
from backend.services.mutation_service import (
    MutationConflictError,
    MutationService,
    MutationValidationError,
)


def basic_app_spec() -> AppSpec:
    components = [
        ComponentDefinition(
            id="root",
            name="Root",
            type=ComponentType.CONTAINER,
            properties={"direction": "column"},
        ),
        ComponentDefinition(
            id="title",
            name="Title",
            type=ComponentType.HEADING,
            properties={"text": "Welcome"},
        ),
    ]
    return AppSpec(
        title="Welcome",
        description="A small test app.",
        components=[component.name for component in components],
        component_definitions=components,
        layout=[
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="title", parent_id="root"),
        ],
        state=StateDefinition(fields=[]),
        actions=[],
    )


class MutationServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.service = MutationService()
        await self.service.register("app-1", basic_app_spec())

    async def test_applies_valid_property_mutation_and_increments_version(self) -> None:
        result = await self.service.apply(
            MutationRequest(
                app_id="app-1",
                expected_version=0,
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "title",
                        "property_name": "text",
                        "value": "Hello",
                    }
                ],
            )
        )

        self.assertEqual(result.snapshot.version, 1)
        self.assertEqual(
            result.snapshot.app_spec.component_definitions[1].properties["text"],
            "Hello",
        )

    async def test_inserted_component_is_validated_and_added_to_layout(self) -> None:
        result = await self.service.apply(
            MutationRequest(
                app_id="app-1",
                expected_version=0,
                changes=[
                    {
                        "operation": "insert_component",
                        "component": {
                            "id": "message",
                            "name": "Message",
                            "type": "text",
                            "properties": {"text": "Ready"},
                        },
                        "parent_id": "root",
                    }
                ],
            )
        )

        self.assertEqual(result.snapshot.version, 1)
        self.assertEqual(
            result.snapshot.app_spec.components, ["Root", "Title", "Message"]
        )
        self.assertEqual(result.snapshot.app_spec.layout[-1].component_id, "message")

    async def test_rejects_stale_version_without_changing_current_app(self) -> None:
        await self.service.apply(
            MutationRequest(
                app_id="app-1",
                expected_version=0,
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "title",
                        "property_name": "text",
                        "value": "Updated",
                    }
                ],
            )
        )

        with self.assertRaises(MutationConflictError):
            await self.service.apply(
                MutationRequest(
                    app_id="app-1",
                    expected_version=0,
                    changes=[
                        {
                            "operation": "set_property",
                            "component_id": "title",
                            "property_name": "text",
                            "value": "Stale",
                        }
                    ],
                )
            )
        current = await self.service.get_snapshot("app-1")
        self.assertEqual(
            current.app_spec.component_definitions[1].properties["text"],
            "Updated",
        )

    async def test_invalid_batch_is_atomic_and_does_not_increment_version(self) -> None:
        with self.assertRaises(MutationValidationError):
            await self.service.apply(
                MutationRequest(
                    app_id="app-1",
                    expected_version=0,
                    changes=[
                        {
                            "operation": "set_property",
                            "component_id": "title",
                            "property_name": "text",
                            "value": "Temporary",
                        },
                        {
                            "operation": "set_property",
                            "component_id": "title",
                            "property_name": "unsupported",
                            "value": "No",
                        },
                    ],
                )
            )

        current = await self.service.get_snapshot("app-1")
        self.assertEqual(current.version, 0)
        self.assertEqual(
            current.app_spec.component_definitions[1].properties["text"],
            "Welcome",
        )

    async def test_rollback_restores_target_snapshot_and_advances_version(self) -> None:
        await self.service.apply(
            MutationRequest(
                app_id="app-1",
                expected_version=0,
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "title",
                        "property_name": "text",
                        "value": "Updated",
                    }
                ],
            )
        )

        result = await self.service.rollback(
            MutationRollbackRequest(
                app_id="app-1",
                expected_version=1,
                target_version=0,
            )
        )

        self.assertEqual(result.snapshot.version, 2)
        self.assertEqual(result.rolled_back_from, 1)
        self.assertEqual(
            result.snapshot.app_spec.component_definitions[1].properties["text"],
            "Welcome",
        )

    async def test_cannot_remove_root_component(self) -> None:
        with self.assertRaisesRegex(MutationValidationError, "root component"):
            await self.service.apply(
                MutationRequest(
                    app_id="app-1",
                    expected_version=0,
                    changes=[
                        {
                            "operation": "remove_component",
                            "component_id": "root",
                        }
                    ],
                )
            )


if __name__ == "__main__":
    unittest.main()
