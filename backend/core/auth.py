import hmac
import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import anyio
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientError

from backend.core.settings import auth_enabled

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: str


def _cognito_settings() -> tuple[str, str, str]:
    region = os.getenv("COGNITO_REGION") or os.getenv("AWS_REGION")
    pool_id = os.getenv("COGNITO_USER_POOL_ID")
    client_id = os.getenv("COGNITO_APP_CLIENT_ID")
    if not region or not pool_id or not client_id:
        raise RuntimeError(
            "AUTH_ENABLED requires COGNITO_REGION, COGNITO_USER_POOL_ID, "
            "and COGNITO_APP_CLIENT_ID."
        )
    return region, pool_id, client_id


def validate_auth_configuration() -> None:
    if auth_enabled():
        _cognito_settings()
        service_token = os.getenv("A2A_SERVICE_TOKEN", "")
        if len(service_token) < 32:
            raise RuntimeError(
                "AUTH_ENABLED requires an A2A_SERVICE_TOKEN of at least 32 characters."
            )


@lru_cache(maxsize=8)
def _jwks_client(issuer: str) -> PyJWKClient:
    return PyJWKClient(
        f"{issuer}/.well-known/jwks.json",
        cache_keys=True,
    )


async def require_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal:
    if not auth_enabled():
        return Principal(subject="local")

    try:
        region, pool_id, client_id = _cognito_settings()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    issuer = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"
    try:
        signing_key = await anyio.to_thread.run_sync(
            _jwks_client(issuer).get_signing_key_from_jwt,
            credentials.credentials,
        )
        claims: dict[str, Any] = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={"verify_aud": False},
        )
        if claims.get("token_use") != "access":
            raise jwt.InvalidTokenError("A Cognito access token is required.")
        if not hmac.compare_digest(str(claims.get("client_id", "")), client_id):
            raise jwt.InvalidTokenError("The token was issued to another app client.")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject:
            raise jwt.InvalidTokenError("The token is missing its subject.")
    except PyJWKClientError as exc:
        logger.exception("Cognito signing keys could not be retrieved")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cognito signing keys are temporarily unavailable.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Cognito access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return Principal(subject=subject)
