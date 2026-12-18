import os

import boto3
from dotenv import load_dotenv
from sqlalchemy.engine import URL

from backend.schemas.agents import AgentRole

load_dotenv()


def get_aws_region() -> str | None:
    return (
        os.getenv("BEDROCK_REGION")
        or os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION")
        or boto3.Session().region_name
    )


def get_bedrock_model_id() -> str:
    return os.getenv(
        "BEDROCK_MODEL_ID",
        "global.anthropic.claude-opus-4-6-v1",
    )


def get_database_url() -> str | None:
    configured_url = os.getenv("DATABASE_URL")
    if configured_url:
        return configured_url

    host = os.getenv("DB_HOST")
    if not host:
        return None
    username = os.getenv("DB_USERNAME")
    password = os.getenv("DB_PASSWORD")
    database = os.getenv("DB_NAME", "buddy")
    if not username or not password:
        raise RuntimeError(
            "DB_HOST requires DB_USERNAME and DB_PASSWORD."
        )
    return URL.create(
        "postgresql+asyncpg",
        username=username,
        password=password,
        host=host,
        port=int(os.getenv("DB_PORT", "5432")),
        database=database,
    ).render_as_string(hide_password=False)


def get_redis_url() -> str | None:
    configured_url = os.getenv("REDIS_URL")
    if configured_url:
        return configured_url
    host = os.getenv("REDIS_HOST")
    if not host:
        return None
    password = os.getenv("REDIS_PASSWORD")
    return URL.create(
        "rediss" if os.getenv("REDIS_TLS", "true").lower() in {"1", "true", "yes"} else "redis",
        username=os.getenv("REDIS_USERNAME", ""),
        password=password or None,
        host=host,
        port=int(os.getenv("REDIS_PORT", "6379")),
        database="0",
    ).render_as_string(hide_password=False)


def get_artifact_bucket() -> str | None:
    return os.getenv("S3_ARTIFACT_BUCKET") or None


def auth_enabled() -> bool:
    return os.getenv("AUTH_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def get_specialist_role() -> AgentRole:
    role = os.getenv("STRANDS_AGENT_ROLE", AgentRole.COMPILER.value)
    try:
        return AgentRole(role)
    except ValueError as exc:
        allowed = ", ".join(item.value for item in AgentRole)
        raise RuntimeError(
            f"Unsupported STRANDS_AGENT_ROLE '{role}'. Choose one of: {allowed}."
        ) from exc


def get_specialist_url(role: AgentRole) -> str:
    variable = f"A2A_{role.value.upper()}_URL"
    url = os.getenv(variable)
    if not url:
        raise RuntimeError(
            f"A2A endpoint is not configured. Set {variable} to the specialist's base URL."
        )
    return url.rstrip("/")


def get_configured_specialist_urls() -> dict[AgentRole, str | None]:
    return {
        role: os.getenv(f"A2A_{role.value.upper()}_URL")
        for role in AgentRole
    }


def get_a2a_public_url() -> str:
    return os.getenv("A2A_PUBLIC_URL", "http://127.0.0.1:8001").rstrip("/")
