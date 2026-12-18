import logging
import time
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.api.routes.agents import router as agents_router
from backend.api.routes.health import router as health_router
from backend.api.routes.system import router as system_router
from backend.core.logging_config import configure_logging, request_id_context

configure_logging()
logger = logging.getLogger(__name__)
app = FastAPI(title="BuddyBackend", version="0.1.0")


@app.middleware("http")
async def add_request_context(request: Request, call_next):
    supplied_id = request.headers.get("X-Request-ID")
    try:
        request_id = str(UUID(supplied_id)) if supplied_id else str(uuid4())
    except ValueError:
        request_id = str(uuid4())

    token = request_id_context.set(request_id)
    request.state.request_id = request_id
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "http_method": request.method,
                "http_path": getattr(route, "path", request.url.path),
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
            },
        )
        return response
    finally:
        request_id_context.reset(token)


@app.exception_handler(Exception)
async def handle_unhandled_exception(
    request: Request, exc: Exception
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", str(uuid4()))
    logger.error(
        "unhandled_exception",
        exc_info=(type(exc), exc, exc.__traceback__),
        extra={
            "request_id": request_id,
            "error_code": "INTERNAL_SERVER_ERROR",
        },
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected server error occurred.",
                "request_id": request_id,
            }
        },
        headers={"X-Request-ID": request_id},
    )


@app.get("/")
async def root() -> dict[str, str]:
    return {"name": "BuddyBackend", "status": "running"}


app.include_router(health_router)
app.include_router(system_router)
app.include_router(agents_router)
