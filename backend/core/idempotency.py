import hashlib
import re

from fastapi import HTTPException, Request

from backend.core.auth import Principal

IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


async def reserve_request(
    request: Request,
    principal: Principal,
    operation: str,
) -> None:
    key = request.headers.get("Idempotency-Key")
    if key is None:
        return
    if not IDEMPOTENCY_KEY_PATTERN.fullmatch(key):
        raise HTTPException(
            status_code=422,
            detail="Idempotency-Key must be 8-128 safe characters.",
        )

    coordination = request.app.state.runtime.coordination
    if coordination is None:
        return

    digest = hashlib.sha256(
        f"{principal.subject}:{operation}:{key}".encode("utf-8")
    ).hexdigest()
    try:
        reserved = await coordination.reserve(
            f"buddy:idempotency:{digest}",
            IDEMPOTENCY_TTL_SECONDS,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Request idempotency service is unavailable.",
        ) from exc
    if not reserved:
        raise HTTPException(
            status_code=409,
            detail="This Idempotency-Key has already been used for this operation.",
        )
