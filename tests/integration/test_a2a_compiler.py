import asyncio
import os
import socket
import unittest

import uvicorn

from backend.a2a.client import invoke_specialist
from backend.a2a.server import create_a2a_app
from backend.agents.orchestrator import orchestrate
from backend.schemas.agents import (
    AgentRole,
    AppSpec,
    OrchestrationResult,
    StrictModel,
)
from backend.services.validation_service import validate_app_spec


async def _invoke_compiler_over_a2a(
    prompt: str,
    via_orchestrator: bool = False,
) -> StrictModel:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        listener.setblocking(False)
        base_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                create_a2a_app(AgentRole.COMPILER, base_url),
                log_level="error",
            )
        )
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        prior_url = os.environ.get("A2A_COMPILER_URL")
        try:
            await asyncio.wait_for(_wait_until_started(server, server_task), 10)
            os.environ["A2A_COMPILER_URL"] = base_url
            if via_orchestrator:
                return await orchestrate(prompt)
            return await invoke_specialist(AgentRole.COMPILER, prompt)
        finally:
            if prior_url is None:
                os.environ.pop("A2A_COMPILER_URL", None)
            else:
                os.environ["A2A_COMPILER_URL"] = prior_url
            server.should_exit = True
            if not server_task.done():
                await asyncio.wait_for(server_task, 10)


async def _wait_until_started(
    server: uvicorn.Server,
    server_task: asyncio.Task[None],
) -> None:
    while not server.started:
        if server_task.done():
            await server_task
            raise RuntimeError("A2A Compiler server stopped before startup.")
        await asyncio.sleep(0.01)


@unittest.skipUnless(
    os.getenv("RUN_BEDROCK_INTEGRATION_TESTS") == "1",
    "Set RUN_BEDROCK_INTEGRATION_TESTS=1 to call Amazon Bedrock.",
)
class A2ACompilerIntegrationTests(unittest.TestCase):
    def test_a2a_compiler_returns_valid_app_spec(self) -> None:
        result = asyncio.run(
            _invoke_compiler_over_a2a(
                "Create a welcome screen with a start button."
            )
        )
        self.assertIsInstance(result, AppSpec)
        report = validate_app_spec(result)
        self.assertTrue(report.validated)
        self.assertGreater(report.component_count, 0)

    def test_orchestrator_routes_new_app_request_to_compiler(self) -> None:
        result = asyncio.run(
            _invoke_compiler_over_a2a(
                "Create a welcome screen with a start button.",
                via_orchestrator=True,
            )
        )
        self.assertIsInstance(result, OrchestrationResult)
        self.assertEqual(result.specialist, AgentRole.COMPILER)
        app_spec = AppSpec.model_validate(result.result)
        self.assertTrue(validate_app_spec(app_spec).validated)


class A2AFailureIntegrationTests(unittest.TestCase):
    def test_a2a_propagates_specialist_validation_failure(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "must not be blank"):
            asyncio.run(_invoke_compiler_over_a2a(" "))


if __name__ == "__main__":
    unittest.main()
