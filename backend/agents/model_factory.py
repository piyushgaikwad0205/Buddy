import boto3
from botocore.config import Config
from strands.models import BedrockModel

from backend.core.settings import get_aws_region, get_bedrock_model_id
from backend.core.telemetry import configure_tracing


def create_bedrock_model(
    max_tokens: int | None = None,
    model_id: str | None = None,
) -> BedrockModel:
    configure_tracing()
    region = get_aws_region()
    if not region:
        raise RuntimeError(
            "AWS region is not configured. Set BEDROCK_REGION, AWS_REGION, "
            "or AWS_DEFAULT_REGION."
        )

    kwargs: dict[str, object] = {
        "model_id": model_id or get_bedrock_model_id(),
        "boto_session": boto3.Session(region_name=region),
        "temperature": 0.2,
        "streaming": False,
        "boto_client_config": Config(
            retries={"max_attempts": 5, "mode": "adaptive"}
        ),
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens

    return BedrockModel(**kwargs)
