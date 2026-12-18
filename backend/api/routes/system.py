from fastapi import APIRouter, Depends

from backend.core.auth import Principal, require_principal
from backend.core.settings import (
    get_aws_region,
    get_bedrock_model_id,
    get_configured_specialist_urls,
)
from backend.schemas.agents import AgentRole

router = APIRouter()


@router.get("/api/v1/system/info")
async def system_info() -> dict[str, str | None]:
    return {
        "service": "BuddyBackend",
        "version": "0.1.0",
        "api_version": "v1",
        "framework": "FastAPI",
        "agent_framework": "Strands Agents",
        "inference_provider": "Amazon Bedrock",
        "aws_region": get_aws_region(),
        "bedrock_model_id": get_bedrock_model_id(),
    }


@router.get("/agents", include_in_schema=False)
@router.get("/api/v1/agents")
async def agents(
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    configured_urls = get_configured_specialist_urls()
    return {
        "framework": "Strands Agents",
        "provider": "Amazon Bedrock",
        "agents": [
            {
                "name": f"{role.value}_agent",
                "role": role.value,
                "a2a_url": configured_urls[role],
            }
            for role in AgentRole
        ]
        + [{"name": "root_orchestrator", "role": "orchestrator"}],
    }
