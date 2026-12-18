import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.a2a.server import create_a2a_app
from backend.schemas.agents import AgentRole


class A2AServiceAuthenticationTests(unittest.TestCase):
    def test_jsonrpc_routes_require_service_token_when_configured(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "AUTH_ENABLED": "true",
                "A2A_SERVICE_TOKEN": "service-token-for-a2a-test-123456789",
                "COGNITO_REGION": "us-east-1",
                "COGNITO_USER_POOL_ID": "us-east-1_test",
                "COGNITO_APP_CLIENT_ID": "client-123",
            },
        ):
            app = create_a2a_app(AgentRole.COMPILER, "http://localhost:8001")
            with TestClient(app) as client:
                unauthorized = client.get("/")
                self.assertEqual(unauthorized.status_code, 401)

                authorized = client.get(
                    "/",
                    headers={
                        "Authorization": "Bearer service-token-for-a2a-test-123456789"
                    },
                )
                self.assertNotEqual(authorized.status_code, 401)


if __name__ == "__main__":
    unittest.main()
