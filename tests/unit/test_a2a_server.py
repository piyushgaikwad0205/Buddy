import unittest

from fastapi.testclient import TestClient

from backend.a2a.server import create_a2a_app
from backend.schemas.agents import AgentRole


class A2AServerTests(unittest.TestCase):
    def test_each_specialist_role_exposes_its_own_agent_card(self) -> None:
        for role in AgentRole:
            with self.subTest(role=role.value):
                app = create_a2a_app(role, "http://127.0.0.1:8001")
                with TestClient(app) as client:
                    response = client.get("/.well-known/agent-card.json")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.json()["name"],
                    f"Buddy {role.value.title()} Agent",
                )
                self.assertEqual(response.json()["skills"][0]["id"], role.value)


if __name__ == "__main__":
    unittest.main()
