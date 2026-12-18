import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from botocore.exceptions import ClientError

from backend.api.routes.applications import _get_owned_snapshot
from backend.core.auth import Principal, require_principal
from backend.core.runtime import RuntimeServices
from backend.services.artifact_service import MAX_ARTIFACT_BYTES

router = APIRouter(prefix="/api/v1/apps", tags=["artifacts"])


@router.put("/{app_id}/artifacts/{artifact_id}")
async def upload_artifact(
    request: Request,
    app_id: str,
    artifact_id: uuid.UUID,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if runtime.artifacts is None:
        raise HTTPException(
            status_code=503,
            detail="S3 artifact storage is not configured.",
        )

    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_ARTIFACT_BYTES:
                raise HTTPException(status_code=413, detail="Artifact exceeds size limit.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length.") from exc

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_ARTIFACT_BYTES:
            raise HTTPException(status_code=413, detail="Artifact exceeds size limit.")

    try:
        key = await runtime.artifacts.put(
            app_id,
            artifact_id,
            bytes(body),
            content_type=content_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    return {"artifact_id": str(artifact_id), "key": key}


@router.get("/{app_id}/artifacts/{artifact_id}")
async def download_artifact(
    request: Request,
    app_id: str,
    artifact_id: uuid.UUID,
    principal: Principal = Depends(require_principal),
) -> Response:
    runtime: RuntimeServices = request.app.state.runtime
    await _get_owned_snapshot(runtime.mutations, app_id, principal.subject)
    if runtime.artifacts is None:
        raise HTTPException(
            status_code=503,
            detail="S3 artifact storage is not configured.",
        )

    try:
        content, content_type = await runtime.artifacts.get(app_id, artifact_id)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {
            "NoSuchKey",
            "404",
            "NotFound",
        }:
            raise HTTPException(status_code=404, detail="Artifact not found.") from exc
        raise

    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact_id}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
