import hmac
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    expected = os.getenv("METRICS_BEARER_TOKEN")
    supplied = request.headers.get("authorization", "")
    scheme, _, token = supplied.partition(" ")
    if not expected or scheme.lower() != "bearer" or not hmac.compare_digest(
        token, expected
    ):
        raise HTTPException(status_code=404, detail="Not found.")
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
