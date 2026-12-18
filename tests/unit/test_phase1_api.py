import asyncio
import json
import logging
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.requests import Request

from backend.core.logging_config import JsonFormatter
from backend.main import app, handle_unhandled_exception
from backend.core.settings import get_aws_region


class PhaseOneApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_returns_request_id(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertTrue(response.headers["X-Request-ID"])

    def test_system_info_is_available_under_api_version(self) -> None:
        response = self.client.get("/api/v1/system/info")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["api_version"], "v1")
        self.assertEqual(response.json()["inference_provider"], "Amazon Bedrock")

    def test_openapi_exposes_versioned_agent_routes(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/api/v1/agents", paths)
        self.assertIn("/api/v1/agent/generate", paths)
        self.assertIn("/api/v1/orchestrator/execute", paths)

    def test_dotenv_environment_value_precedence(self) -> None:
        with patch.dict("os.environ", {"AWS_REGION": "eu-west-1"}):
            self.assertEqual(get_aws_region(), "eu-west-1")

    def test_unhandled_exception_response_does_not_expose_details(self) -> None:
        request = Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/test",
                "headers": [],
                "query_string": b"",
                "server": ("testserver", 80),
            }
        )
        request.state.request_id = "12345678-1234-5678-1234-567812345678"
        response = asyncio.run(
            handle_unhandled_exception(
                request, RuntimeError("sensitive exception text")
            )
        )
        body = json.loads(response.body)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("sensitive exception text", response.body.decode())
        self.assertEqual(
            body["error"]["request_id"],
            "12345678-1234-5678-1234-567812345678",
        )

    def test_json_log_format_is_parseable(self) -> None:
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="http_request",
            args=(),
            exc_info=None,
        )
        record.request_id = "12345678-1234-5678-1234-567812345678"
        record.execution_id = "exec-123"
        record.specialist = "compiler"
        record.delegation_count = 1
        entry = json.loads(JsonFormatter().format(record))
        self.assertEqual(entry["message"], "http_request")
        self.assertEqual(
            entry["request_id"], "12345678-1234-5678-1234-567812345678"
        )
        self.assertEqual(entry["execution_id"], "exec-123")
        self.assertEqual(entry["specialist"], "compiler")
        self.assertEqual(entry["delegation_count"], 1)

    def test_json_log_omits_exception_message(self) -> None:
        exception = RuntimeError("sensitive exception details")
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="unhandled_exception",
            args=(),
            exc_info=(RuntimeError, exception, None),
        )
        entry = json.loads(JsonFormatter().format(record))
        self.assertEqual(entry["exception_type"], "RuntimeError")
        self.assertNotIn("sensitive exception details", json.dumps(entry))


if __name__ == "__main__":
    unittest.main()
