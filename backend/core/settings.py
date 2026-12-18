import os

import boto3
from dotenv import load_dotenv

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
    return os.getenv("BEDROCK_MODEL_ID", "apac.amazon.nova-micro-v1:0")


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
