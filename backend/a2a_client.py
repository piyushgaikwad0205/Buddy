import uuid

from a2a.client import ClientConfig, create_client
from a2a.helpers.proto_helpers import get_message_text
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState
from pydantic import BaseModel

from backend.schemas import AgentRole, SPECIALIST_OUTPUT_MODELS, StrictModel
from backend.settings import get_specialist_url


async def invoke_specialist(
    role: AgentRole, prompt: str
) -> StrictModel:
    client = await create_client(
        get_specialist_url(role),
        client_config=ClientConfig(
            streaming=True,
            accepted_output_modes=["application/json"],
        ),
    )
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

    async with client:
        async for response in client.send_message(request):
            payload = response.WhichOneof("payload")
            if payload == "artifact_update":
                artifact_parts.extend(
                    part.text
                    for part in response.artifact_update.artifact.parts
                    if part.text
                )
            elif payload == "task":
                task = response.task
                if task.status.state == TaskState.TASK_STATE_FAILED:
                    failure = get_message_text(task.status.message)
                for artifact in task.artifacts:
                    task_artifact_parts.extend(
                        part.text for part in artifact.parts if part.text
                    )
            elif payload == "status_update":
                update = response.status_update
                if update.status.state == TaskState.TASK_STATE_FAILED:
                    failure = get_message_text(update.status.message)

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
        return output_model.model_validate_json(result_text)
    except ValueError as exc:
        raise RuntimeError(
            f"A2A {role.value} specialist returned an invalid structured artifact."
        ) from exc
