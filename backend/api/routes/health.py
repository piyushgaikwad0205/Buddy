import logging

import boto3
from botocore.exceptions import BotoCoreError
from fastapi import APIRouter, HTTPException

from backend.core.settings import (
    get_aws_region,
    get_bedrock_model_id,
    get_configured_specialist_urls,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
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
