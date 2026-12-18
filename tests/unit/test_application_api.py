import asyncio
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.app import app
from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
    StateField,
    StateValueType,
)


def api_app_spec() -> AppSpec:
    return AppSpec(
        title="API Test App",
        description="A small app used by API route tests.",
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
                    initial_value="Initial",
                )
            ]
        ),
        actions=[],
    )


class ApplicationApiTests(unittest.TestCase):
    def test_owner_scoped_app_and_state_endpoints(self) -> None:
        with patch.dict("os.environ", {"AUTH_ENABLED": "false"}):
            with TestClient(app) as client:
                runtime = app.state.runtime
                app_spec = api_app_spec()

                async def seed_app() -> None:
                    await runtime.mutations.register(
                        "app-test",
                        app_spec,
                        owner_id="local",
                    )
                    await runtime.states.initialize("app-test", app_spec)
                    await runtime.mutations.register(
                        "private-app",
                        app_spec,
                        owner_id="another-user",
                    )
                    await runtime.states.initialize("private-app", app_spec)

                asyncio.run(seed_app())

                response = client.get("/api/v1/apps/app-test")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["app_id"], "app-test")

                state = client.get("/api/v1/apps/app-test/state")
                self.assertEqual(state.status_code, 200)
                self.assertEqual(state.json()["values"], {"title": "Initial"})

                invalid_type = client.put(
                    "/api/v1/apps/app-test/state",
                    json={
                        "app_id": "app-test",
                        "source": "dom",
                        "changes": [
                            {"path": "title", "base_version": 0, "value": 7}
                        ],
                    },
                )
                self.assertEqual(invalid_type.status_code, 422)

                updated = client.put(
                    "/api/v1/apps/app-test/state",
                    json={
                        "app_id": "app-test",
                        "source": "dom",
                        "changes": [
                            {
                                "path": "title",
                                "base_version": 0,
                                "value": "Updated",
                            }
                        ],
                    },
                )
                self.assertEqual(updated.status_code, 200)
                self.assertEqual(updated.json()["snapshot"]["values"]["title"], "Updated")

                hidden = client.get("/api/v1/apps/private-app")
                self.assertEqual(hidden.status_code, 404)


if __name__ == "__main__":
    unittest.main()
