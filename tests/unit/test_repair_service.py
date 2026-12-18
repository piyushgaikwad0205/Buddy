import unittest

from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
)
from backend.schemas.repair import RepairExecutionRequest, RepairProposal
from backend.services.mutation_service import MutationService
from backend.services.repair_service import (
    RepairConfirmationRequired,
    RepairService,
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


class RepairServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.mutations = MutationService()
        await self.mutations.register("app-1", basic_app_spec())
        self.repairs = RepairService(self.mutations)

    async def test_unconfirmed_proposal_does_not_change_app(self) -> None:
        request = RepairExecutionRequest(
            proposal=RepairProposal(
                app_id="app-1",
                expected_version=0,
                diagnosis="The title is incorrect.",
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "title",
                        "property_name": "text",
                        "value": "Recovered",
                    }
                ],
            )
        )

        with self.assertRaises(RepairConfirmationRequired):
            await self.repairs.execute(request)

        snapshot = await self.mutations.get_snapshot("app-1")
        self.assertEqual(snapshot.version, 0)
        self.assertEqual(
            snapshot.app_spec.component_definitions[1].properties["text"],
            "Welcome",
        )

    async def test_confirmed_proposal_runs_through_validated_mutation_service(self) -> None:
        request = RepairExecutionRequest(
            proposal=RepairProposal(
                app_id="app-1",
                expected_version=0,
                diagnosis="The title is incorrect.",
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "title",
                        "property_name": "text",
                        "value": "Recovered",
                    }
                ],
            ),
            confirmed=True,
        )

        result = await self.repairs.execute(request)

        self.assertEqual(result.mutation.snapshot.version, 1)
        self.assertEqual(
            result.mutation.snapshot.app_spec.component_definitions[1].properties[
                "text"
            ],
            "Recovered",
        )

if __name__ == "__main__":
    unittest.main()
