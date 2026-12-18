import logging

import boto3
from botocore.exceptions import BotoCoreError
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.a2a_client import invoke_specialist
from backend.orchestrator import orchestrate
from backend.schemas import AgentRole, AppSpec, OrchestrationResult
from backend.settings import (
    get_aws_region,
    get_bedrock_model_id,
    get_configured_specialist_urls,
)

logger = logging.getLogger(__name__)
app = FastAPI(title="BuddyBackend")


class AgentRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@app.get("/")
async def root() -> dict[str, str]:
    return {"name": "BuddyBackend", "status": "running"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def readiness() -> dict[str, object]:
    region = get_aws_region()
    if not region:
        raise HTTPException(
            status_code=503,
            detail=(
                "AWS region is not configured. Set BEDROCK_REGION, AWS_REGION, "
                "or AWS_DEFAULT_REGION."
            ),
        )

    try:
        credentials = boto3.Session(region_name=region).get_credentials()
        if credentials is not None:
            credentials.get_frozen_credentials()
    except BotoCoreError as exc:
        logger.exception("AWS credential resolution failed")
        raise HTTPException(
            status_code=503,
            detail=f"AWS credential resolution failed: {exc}",
        ) from exc

    if credentials is None:
        raise HTTPException(
            status_code=503,
            detail="No AWS credentials found in the standard AWS credential chain.",
        )

    return {
        "status": "ready",
        "region": region,
        "model_id": get_bedrock_model_id(),
        "configured_specialists": [
            role.value
            for role, url in get_configured_specialist_urls().items()
            if url
        ],
    }


@app.get("/agents")
async def agents() -> dict[str, object]:
    return {
        "framework": "Strands Agents",
        "provider": "Amazon Bedrock",
        "agents": [
            {
                "name": f"{role.value}_agent",
                "role": role.value,
                "a2a_url": get_configured_specialist_urls()[role],
            }
            for role in AgentRole
        ]
        + [{"name": "root_orchestrator", "role": "orchestrator"}],
    }


@app.post("/v1/agent/generate", response_model=AppSpec)
async def generate(request: AgentRequest) -> AppSpec:
    try:
        result = await invoke_specialist(AgentRole.COMPILER, request.prompt)
        if not isinstance(result, AppSpec):
            raise RuntimeError("Compiler specialist returned an unexpected output type.")
        return result
    except Exception as exc:
        logger.exception("A2A compiler invocation failed")
        raise HTTPException(
            status_code=502,
            detail=f"A2A compiler invocation failed: {exc}",
        ) from exc


@app.post("/v1/orchestrator/execute", response_model=OrchestrationResult)
async def execute(request: AgentRequest) -> OrchestrationResult:
    try:
        return await orchestrate(request.prompt)
    except Exception as exc:
        logger.exception("Root orchestrator execution failed")
        raise HTTPException(
            status_code=502,
            detail=f"Root orchestrator execution failed: {exc}",
        ) from exc
