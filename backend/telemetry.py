import os

from strands.telemetry import StrandsTelemetry

_configured = False


def configure_tracing() -> None:
    global _configured
    if _configured or not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return

    telemetry = StrandsTelemetry()
    telemetry.setup_otlp_exporter()
    _configured = True
