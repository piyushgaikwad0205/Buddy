from typing import Any

from strands import Agent, tool

from backend.a2a.client import invoke_specialist
from backend.agents.model_factory import create_bedrock_model
from backend.schemas.agents import (
    AgentRole,
    OrchestrationResult,
    SPECIALIST_OUTPUT_MODELS,
)


def create_orchestrator_agent(
    selected_results: list[OrchestrationResult],
) -> Agent:
    async def dispatch(role: AgentRole, task: str) -> dict[str, Any]:
        result = await invoke_specialist(role, task)
        expected_model = SPECIALIST_OUTPUT_MODELS[role]
        validated_result = expected_model.model_validate(result)
        orchestration_result = OrchestrationResult(
            specialist=role,
            result=validated_result.model_dump(mode="json"),
        )
        selected_results.append(orchestration_result)
        return orchestration_result.model_dump(mode="json")

    @tool
    async def create_micro_app(task: str) -> dict[str, Any]:
        """Create a new interactive micro-app from requirements.

        Args:
            task: The user's requirements for the new micro-app.
        """
        return await dispatch(AgentRole.COMPILER, task)

    @tool
    async def synchronize_dom_state(task: str) -> dict[str, Any]:
        """Synchronize DOM state with the state of an existing application.

        Args:
            task: State synchronization details and relevant current state.
        """
        return await dispatch(AgentRole.STATE, task)

    @tool
    async def mutate_live_ui(task: str) -> dict[str, Any]:
        """Apply a planned live UI change to an existing application.

        Args:
            task: The requested UI mutation and relevant component context.
        """
        return await dispatch(AgentRole.MUTATION, task)

    @tool
    async def repair_runtime(task: str) -> dict[str, Any]:
        """Diagnose and propose recovery for a runtime failure.

        Args:
            task: Runtime error details and relevant diagnostic context.
        """
        return await dispatch(AgentRole.REPAIR, task)

    return Agent(
        model=create_bedrock_model(max_tokens=1024),
        name="root_orchestrator",
        description="Routes Buddy requests to independent specialist agents.",
        system_prompt=(
            "You are the Buddy root orchestrator. Use exactly one tool for every "
            "request, then stop. Select create_micro_app for requests to create, "
            "design, or build a new micro-app. Select synchronize_dom_state only "
            "for synchronization or conflicts in an existing app's state. Select "
            "mutate_live_ui only to change the UI of an existing running app. "
            "Select repair_runtime only when diagnosing an existing runtime error. "
            "Do not confuse creating an app with state synchronization. Pass the "
            "user's request and relevant context to the selected specialist."
        ),
        tools=[
            create_micro_app,
            synchronize_dom_state,
            mutate_live_ui,
            repair_runtime,
        ],
        callback_handler=None,
        trace_attributes={
            "service.name": "buddy-backend",
            "agent.role": "orchestrator",
        },
    )


async def orchestrate(prompt: str) -> OrchestrationResult:
    if not prompt.strip():
        raise ValueError("The orchestration request must not be blank.")

    selected_results: list[OrchestrationResult] = []
    agent = create_orchestrator_agent(selected_results)
    await agent.invoke_async(prompt)

    if len(selected_results) != 1:
        raise RuntimeError(
            "Root orchestrator must delegate exactly once; "
            f"it delegated {len(selected_results)} times."
        )

    result = selected_results[0]
    expected_model = SPECIALIST_OUTPUT_MODELS[result.specialist]
    expected_model.model_validate(result.result)
    return result
