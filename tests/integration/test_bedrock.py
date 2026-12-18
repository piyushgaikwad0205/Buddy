import asyncio
import os
import unittest

from backend.agents.specialist import run_specialist
from backend.schemas.agents import AgentRole, AppSpec
from backend.services.validation_service import validate_app_spec


@unittest.skipUnless(
    os.getenv("RUN_BEDROCK_INTEGRATION_TESTS") == "1",
    "Set RUN_BEDROCK_INTEGRATION_TESTS=1 to call Amazon Bedrock.",
)
class BedrockCompilerIntegrationTests(unittest.TestCase):
    def test_real_bedrock_inference_returns_valid_app_spec(self) -> None:
        result = asyncio.run(
            run_specialist(
                AgentRole.COMPILER,
                "Create a welcome screen with a start button.",
            )
        )
        self.assertIsInstance(result, AppSpec)
        report = validate_app_spec(result)
        self.assertTrue(report.validated)
        self.assertGreater(report.component_count, 0)


if __name__ == "__main__":
    unittest.main()
