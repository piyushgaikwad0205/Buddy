import uuid
import os

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers.proto_helpers import get_message_text
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState
from backend.core.settings import get_specialist_url
from backend.schemas.agents import AgentRole, SPECIALIST_OUTPUT_MODELS, StrictModel
from backend.services.validation_service import validate_app_spec

A2A_CLIENT_TIMEOUT_SECONDS = 120.0
HTTP_CONNECT_TIMEOUT_SECONDS = 5.0


async def invoke_specialist(
    role: AgentRole, prompt: str
) -> StrictModel:
    request = SendMessageRequest(
        message=Message(
            message_id=str(uuid.uuid4()),
            role=Role.ROLE_USER,
            parts=[Part(text=prompt)],
        )
    )

    artifact_parts: list[str] = []
    task_artifact_parts: list[str] = []
    failure: str | None = None
    task_correlation: tuple[str, str] | None = None

    def record_correlation(task_id: str, context_id: str) -> None:
        nonlocal task_correlation
        if not task_id or not context_id:
            raise RuntimeError(
                f"A2A {role.value} response is missing task correlation identifiers."
            )
        current = (task_id, context_id)
        if task_correlation is None:
            task_correlation = current
        elif task_correlation != current:
            raise RuntimeError(
                f"A2A {role.value} response contains mismatched task correlation identifiers."
            )

    headers = {}
    service_token = os.getenv("A2A_SERVICE_TOKEN")
    if service_token:
        headers["Authorization"] = f"Bearer {service_token}"

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(
            A2A_CLIENT_TIMEOUT_SECONDS,
            connect=HTTP_CONNECT_TIMEOUT_SECONDS,
        ),
        headers=headers,
    ) as http_client:
        client = await create_client(
            get_specialist_url(role),
            client_config=ClientConfig(
                streaming=True,
                accepted_output_modes=["application/json"],
                httpx_client=http_client,
            ),
        )
        async with client:
            async for response in client.send_message(request):
                payload = response.WhichOneof("payload")
                if payload == "artifact_update":
                    update = response.artifact_update
                    record_correlation(update.task_id, update.context_id)
                    artifact_parts.extend(
                        part.text
                        for part in update.artifact.parts
                        if part.text
                    )
                elif payload == "task":
                    task = response.task
                    record_correlation(task.id, task.context_id)
                    if task.status.state == TaskState.TASK_STATE_FAILED:
                        failure = get_message_text(task.status.message)
                    for artifact in task.artifacts:
                        task_artifact_parts.extend(
                            part.text for part in artifact.parts if part.text
                        )
                elif payload == "status_update":
                    update = response.status_update
                    record_correlation(update.task_id, update.context_id)
                    if update.status.state == TaskState.TASK_STATE_FAILED:
                        failure = get_message_text(update.status.message)

    if task_correlation is None:
        raise RuntimeError(
            f"A2A {role.value} specialist response did not include task correlation identifiers."
        )
    if failure:
        raise RuntimeError(
            f"A2A {role.value} specialist failed: {failure}"
        )

    result_text = "".join(artifact_parts or task_artifact_parts)
    if not result_text:
        raise RuntimeError(
            f"A2A {role.value} specialist completed without an artifact."
        )

    output_model: type[StrictModel] = SPECIALIST_OUTPUT_MODELS[role]
    try:
        result = output_model.model_validate_json(result_text)
    except ValueError as exc:
        raise RuntimeError(
            f"A2A {role.value} specialist returned an invalid structured artifact."
        ) from exc
    if role == AgentRole.COMPILER:
        validate_app_spec(result)
    return result
