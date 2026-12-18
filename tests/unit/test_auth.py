import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.core import auth


class CognitoAuthenticationTests(unittest.TestCase):
    def test_requires_and_validates_cognito_access_tokens(self) -> None:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_key = private_key.public_key()
        issuer = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test"
        token = jwt.encode(
            {
                "iss": issuer,
                "sub": "user-123",
                "client_id": "client-123",
                "token_use": "access",
                "iat": int(time.time()),
                "exp": int(time.time()) + 300,
            },
            private_key,
            algorithm="RS256",
        )
        jwks_client = SimpleNamespace(
            get_signing_key_from_jwt=lambda _: SimpleNamespace(key=public_key)
        )

        with patch.dict(
            "os.environ",
            {
                "AUTH_ENABLED": "true",
                "COGNITO_REGION": "us-east-1",
                "COGNITO_USER_POOL_ID": "us-east-1_test",
                "COGNITO_APP_CLIENT_ID": "client-123",
                "A2A_SERVICE_TOKEN": "service-token-for-auth-test-123456",
            },
        ), patch.object(auth, "_jwks_client", return_value=jwks_client):
            with TestClient(app) as client:
                unauthorized = client.get("/api/v1/apps")
                self.assertEqual(unauthorized.status_code, 401)

                authorized = client.get(
                    "/api/v1/apps",
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(authorized.status_code, 200)

                wrong_client = jwt.encode(
                    {
                        "iss": issuer,
                        "sub": "user-123",
                        "client_id": "different-client",
                        "token_use": "access",
                        "iat": int(time.time()),
                        "exp": int(time.time()) + 300,
                    },
                    private_key,
                    algorithm="RS256",
                )
                rejected = client.get(
                    "/api/v1/apps",
                    headers={"Authorization": f"Bearer {wrong_client}"},
                )
                self.assertEqual(rejected.status_code, 401)


if __name__ == "__main__":
    unittest.main()
