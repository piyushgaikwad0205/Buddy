import unittest

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.db.models import Base
from backend.db.repositories import (
    SQLAlchemyAgentRunRepository,
    SQLAlchemyDiagnosticRepository,
    SQLAlchemyMutationRepository,
    SQLAlchemyStateRepository,
)
from backend.schemas.agents import (
    AppSpec,
    AgentRole,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    OrchestrationResult,
    StateDefinition,
    StateField,
    StateValueType,
)
from backend.schemas.mutation import MutationRequest, MutationRollbackRequest
from backend.schemas.runs import RuntimeDiagnosticCreate
from backend.schemas.state import StateSyncRequest, StateUpdateSource
from backend.services.mutation_service import MutationService
from backend.services.state_service import StateService


def persistent_app_spec() -> AppSpec:
    return AppSpec(
        title="Persistent App",
        description="A minimal app used by repository tests.",
        components=["Root"],
        component_definitions=[
            ComponentDefinition(
                id="root",
                name="Root",
                type=ComponentType.CONTAINER,
                properties={"direction": "column"},
            )
        ],
        layout=[LayoutNode(component_id="root", parent_id="")],
        state=StateDefinition(
            fields=[
                StateField(
                    path="title",
                    value_type=StateValueType.STRING,
                    initial_value="Welcome",
                )
            ]
        ),
        actions=[],
    )


class PersistenceRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.mutations = MutationService(
            SQLAlchemyMutationRepository(self.sessions)
        )
        self.states = StateService(SQLAlchemyStateRepository(self.sessions))
        await self.mutations.register(
            "app-1",
            persistent_app_spec(),
            owner_id="user-1",
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_persistent_app_versions_owner_and_rollback(self) -> None:
        result = await self.mutations.apply(
            MutationRequest(
                app_id="app-1",
                expected_version=0,
                changes=[
                    {
                        "operation": "set_property",
                        "component_id": "root",
                        "property_name": "background",
                        "value": "white",
                    }
                ],
            )
        )
        self.assertEqual(result.snapshot.version, 1)
        self.assertEqual(await self.mutations.get_owner_id("app-1"), "user-1")

        rolled_back = await self.mutations.rollback(
            MutationRollbackRequest(
                app_id="app-1",
                expected_version=1,
                target_version=0,
            )
        )
        self.assertEqual(rolled_back.snapshot.version, 2)
        self.assertNotIn(
            "background",
            rolled_back.snapshot.app_spec.component_definitions[0].properties,
        )

    async def test_persistent_state_events_and_field_conflicts(self) -> None:
        await self.states.synchronize(
            StateSyncRequest(
                app_id="app-1",
                source=StateUpdateSource.DOM,
                changes=[
                    {"path": "title", "base_version": 0, "value": "DOM"}
                ],
            )
        )
        result = await self.states.synchronize(
            StateSyncRequest(
                app_id="app-1",
                source=StateUpdateSource.AGENT,
                changes=[
                    {"path": "title", "base_version": 0, "value": "Agent"},
                    {"path": "count", "base_version": 0, "value": 2},
                ],
            )
        )

        self.assertEqual(result.applied_paths, ["count"])
        self.assertEqual([conflict.path for conflict in result.conflicts], ["title"])
        self.assertEqual(result.snapshot.values, {"title": "DOM", "count": 2})
        events = await self.states.get_events("app-1", after_version=0)
        self.assertEqual([event.version for event in events], [1, 2])

    async def test_persistent_agent_runs_and_diagnostics_are_owner_scoped(self) -> None:
        runs = SQLAlchemyAgentRunRepository(self.sessions)
        run = await runs.create("user-1", "Repair the app.")
        completed = await runs.complete(
            run.run_id,
            OrchestrationResult(
                specialist=AgentRole.REPAIR,
                result={"diagnosis": "A runtime exception."},
            ),
        )
        self.assertEqual(completed.status, "completed")
        self.assertIsNotNone(await runs.get_owned(run.run_id, "user-1"))
        self.assertIsNone(await runs.get_owned(run.run_id, "user-2"))

        diagnostics = SQLAlchemyDiagnosticRepository(self.sessions)
        created = await diagnostics.create(
            "app-1",
            RuntimeDiagnosticCreate(
                category="runtime_error",
                message="The app raised an exception.",
                app_version=0,
            ),
        )
        stored = await diagnostics.list_for_app("app-1")
        self.assertEqual(stored[0].diagnostic_id, created.diagnostic_id)


if __name__ == "__main__":
    unittest.main()
