import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

request_id_context: ContextVar[str] = ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(
                record, "request_id", request_id_context.get()
            ),
        }
        for field in (
            "http_method",
            "http_path",
            "status_code",
            "duration_ms",
            "error_code",
            "execution_id",
            "specialist",
            "delegation_count",
        ):
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = value
        if record.exc_info and record.exc_info[0]:
            entry["exception_type"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False, separators=(",", ":"))


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = logging.getLevelName(level_name)
    if not isinstance(level, int):
        raise RuntimeError(
            f"Unsupported LOG_LEVEL '{level_name}'. Use a standard Python log level."
        )

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    if any(getattr(handler, "_buddy_json", False) for handler in root_logger.handlers):
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler._buddy_json = True
    root_logger.addHandler(handler)
