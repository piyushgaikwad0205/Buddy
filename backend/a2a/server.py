import asyncio
import hmac
import logging
import os

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
    create_rest_routes,
)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Message,
    Part,
    Role,
    Task,
    TaskStatus,
    TaskState,
)
from fastapi import FastAPI
from starlette.responses import JSONResponse

from backend.agents.specialist import run_specialist
from backend.core.settings import (
    auth_enabled,
    get_a2a_public_url,
    get_specialist_role,
)
from backend.core.auth import validate_auth_configuration
from backend.schemas.agents import AgentRole

logger = logging.getLogger(__name__)

A2A_EXECUTION_TIMEOUT_SECONDS = 90


class A2AServiceAuthMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in {"/.well-known/agent-card.json", "/health", "/ready"}:
            await self.app(scope, receive, send)
            return

        expected = os.getenv("A2A_SERVICE_TOKEN")
        if not expected:
            if auth_enabled():
                await JSONResponse(
                    status_code=503,
                    content={"detail": "A2A_SERVICE_TOKEN is not configured."},
                )(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"authorization", b"").decode(
            "latin-1"
        )
        scheme, _, token = supplied.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(token, expected):
            await JSONResponse(
                status_code=401,
                content={"detail": "Valid A2A service credentials are required."},
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return

        await self.app(scope, receive, send)


class StrandsA2AExecutor(AgentExecutor):
    def __init__(self, role: AgentRole) -> None:
        self.role = role

    async def execute(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        if not context.task_id or not context.context_id:
            raise RuntimeError("A2A request is missing task or context identifiers.")

        updater = TaskUpdater(
            event_queue,
            task_id=context.task_id,
            context_id=context.context_id,
        )
        await event_queue.enqueue_event(
            Task(
                id=context.task_id,
                context_id=context.context_id,
                status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
            )
        )
        await updater.start_work()

        try:
            async with asyncio.timeout(A2A_EXECUTION_TIMEOUT_SECONDS):
                result = await run_specialist(
                    self.role,
                    context.get_user_input(),
                )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            logger.warning(
                "Strands %s specialist exceeded its execution deadline",
                self.role.value,
            )
            await updater.failed(
                Message(
                    role=Role.ROLE_AGENT,
                    parts=[
                        Part(
                            text=(
                                f"{self.role.value} specialist timed out after "
                                f"{A2A_EXECUTION_TIMEOUT_SECONDS} seconds."
                            )
                        )
                    ],
                )
            )
            return
        except Exception as exc:
            logger.exception("Strands %s specialist execution failed", self.role.value)
            await updater.failed(
                Message(
                    role=Role.ROLE_AGENT,
                    parts=[Part(text=f"{self.role.value} specialist failed: {exc}")],
                )
            )
            return

        await updater.add_artifact(
            parts=[Part(text=result.model_dump_json())],
            name=f"{self.role.value}_result",
        )
        await updater.complete()

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        if context.task_id and context.context_id:
            await TaskUpdater(
                event_queue,
                task_id=context.task_id,
                context_id=context.context_id,
            ).update_status(TaskState.TASK_STATE_CANCELED)


def create_a2a_app(
    role: AgentRole | None = None,
    public_url: str | None = None,
) -> FastAPI:
    validate_auth_configuration()
    role = role or get_specialist_role()
    public_url = (public_url or get_a2a_public_url()).rstrip("/")
    card = AgentCard(
        name=f"Buddy {role.value.title()} Agent",
        description=f"Strands-powered {role.value} specialist using Amazon Bedrock.",
        supported_interfaces=[
            AgentInterface(
                url=f"{public_url}/",
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        version="1.0.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"],
        default_output_modes=["application/json"],
        skills=[
            AgentSkill(
                id=role.value,
                name=f"{role.value.title()} specialist",
                description=f"Handles {role.value} tasks for Buddy micro-apps.",
                tags=["buddy", role.value, "strands", "bedrock"],
                input_modes=["text/plain"],
                output_modes=["application/json"],
            )
        ],
    )
    handler = DefaultRequestHandler(
        agent_executor=StrandsA2AExecutor(role),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    app = FastAPI(title=f"Buddy {role.value.title()} A2A Agent")
    app.add_middleware(A2AServiceAuthMiddleware)
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
        rest_routes=create_rest_routes(handler),
    )
    return app


app = create_a2a_app()
