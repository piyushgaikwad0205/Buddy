import asyncio
import base64
import io
import logging
import wave

import boto3
from amazon_transcribe.client import TranscribeStreamingClient
from amazon_transcribe.handlers import TranscriptResultStreamHandler
from amazon_transcribe.model import TranscriptEvent
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.a2a.client import invoke_specialist
from backend.agents.orchestrator import orchestrate
from backend.agents.specialist import run_chat_assistant
from backend.core.auth import Principal, require_principal
from backend.core.idempotency import reserve_request
from backend.core.settings import get_aws_region
from backend.schemas.agents import AgentRole, AppSpec, OrchestrationResult
from backend.schemas.api import AgentRequest

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/v1/agent/generate", response_model=AppSpec, include_in_schema=False)
@router.post("/api/v1/agent/generate", response_model=AppSpec)
async def generate(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> AppSpec:
    await reserve_request(http_request, principal, "agent-generate")
    try:
        result = await invoke_specialist(AgentRole.COMPILER, body.prompt)
        if not isinstance(result, AppSpec):
            raise RuntimeError("Compiler specialist returned an unexpected output type.")
        return result
    except Exception as exc:
        logger.exception("A2A compiler invocation failed")
        raise HTTPException(
            status_code=502,
            detail=f"A2A compiler invocation failed: {exc}",
        ) from exc


@router.post(
    "/v1/orchestrator/execute",
    response_model=OrchestrationResult,
    include_in_schema=False,
)
@router.post("/api/v1/orchestrator/execute", response_model=OrchestrationResult)
async def execute(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> OrchestrationResult:
    await reserve_request(http_request, principal, "orchestrator-execute")
    try:
        return await orchestrate(body.prompt)
    except Exception as exc:
        logger.exception("Root orchestrator execution failed")
        raise HTTPException(
            status_code=502,
            detail=f"Root orchestrator execution failed: {exc}",
        ) from exc


@router.post("/api/v1/agent/chat")
async def chat(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    await reserve_request(http_request, principal, "agent-chat")
    try:
        reply = await run_chat_assistant(body.prompt)
        return {"reply": reply}
    except Exception as exc:
        logger.exception("Chat assistant invocation failed")
        raise HTTPException(
            status_code=502,
            detail=f"Chat assistant failed: {exc}",
        ) from exc


@router.post("/api/v1/agent/route-intent")
async def route_intent_endpoint(
    http_request: Request,
    body: AgentRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Smart Router: classify whether a user prompt belongs in Canvas or Notebook Chat."""
    from backend.agents.pipeline import route_user_intent

    await reserve_request(http_request, principal, "agent-route-intent")
    decision = await route_user_intent(body.prompt)
    return decision.model_dump(mode="json")


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    voice_id: str = Field(default="Kajal", min_length=1, max_length=64)


def _chunk_tts_text(text: str, limit: int = 2800) -> list[str]:
    chunks: list[str] = []
    remaining = text.strip()
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = remaining.rfind(". ", 0, limit)
        if split_at == -1:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at <= 0:
            split_at = limit
        else:
            split_at += 1
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    return [c for c in chunks if c]


@router.post("/api/v1/agent/tts")
async def synthesize_tts(
    body: TtsRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    region = get_aws_region() or "ap-south-1"
    polly = boto3.client("polly", region_name=region)
    audio_parts: list[bytes] = []
    for chunk in _chunk_tts_text(body.text, 2800):
        try:
            resp = polly.synthesize_speech(
                Text=chunk,
                OutputFormat="mp3",
                VoiceId=body.voice_id,
                Engine="neural",
            )
        except Exception:
            try:
                resp = polly.synthesize_speech(
                    Text=chunk,
                    OutputFormat="mp3",
                    VoiceId="Aditi",
                    Engine="standard",
                )
            except Exception as exc:
                logger.exception("Amazon Polly TTS failed")
                raise HTTPException(status_code=502, detail=f"Polly TTS failed: {exc}") from exc
        audio_parts.append(resp["AudioStream"].read())

    audio_bytes = b"".join(audio_parts)
    return {
        "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
        "content_type": "audio/mpeg",
    }


class SttRequest(BaseModel):
    audio_base64: str = Field(min_length=1)
    language_code: str = Field(default="en-US", min_length=2, max_length=16)


class _SttHandler(TranscriptResultStreamHandler):
    def __init__(self, output_stream) -> None:
        super().__init__(output_stream)
        self.final_parts: list[str] = []

    async def handle_transcript_event(self, transcript_event: TranscriptEvent) -> None:
        for result in transcript_event.transcript.results:
            if not result.is_partial and result.alternatives:
                text = (result.alternatives[0].transcript or "").strip()
                if text:
                    self.final_parts.append(text)


@router.post("/api/v1/agent/stt")
async def transcribe_stt(
    body: SttRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    try:
        wav_bytes = base64.b64decode(body.audio_base64)
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            sample_rate = wf.getframerate()
            pcm_bytes = wf.readframes(wf.getnframes())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid WAV audio: {exc}") from exc

    if not pcm_bytes:
        raise HTTPException(status_code=422, detail="Recorded audio is empty.")

    region = get_aws_region() or "ap-south-1"
    try:
        client = TranscribeStreamingClient(region=region)
        stream = await client.start_stream_transcription(
            language_code=body.language_code,
            media_sample_rate_hz=sample_rate,
            media_encoding="pcm",
        )

        async def write_chunks() -> None:
            chunk_size = 8192
            for i in range(0, len(pcm_bytes), chunk_size):
                await stream.input_stream.send_audio_event(
                    audio_chunk=pcm_bytes[i : i + chunk_size]
                )
            await stream.input_stream.end_stream()

        handler = _SttHandler(stream.output_stream)
        await asyncio.gather(write_chunks(), handler.handle_events())
    except Exception as exc:
        logger.exception("Amazon Transcribe STT failed")
        raise HTTPException(status_code=502, detail=f"Amazon Transcribe failed: {exc}") from exc

    transcript = " ".join(handler.final_parts).strip()
    if not transcript:
        raise HTTPException(status_code=422, detail="No speech detected in recording.")
    return {"text": transcript}


class ProposeMutationRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=2000)
    app_spec: AppSpec
    app_version: int = Field(default=1, ge=0)


@router.post("/api/v1/agent/propose-mutation")
async def propose_mutation_endpoint(
    http_request: Request,
    body: ProposeMutationRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    await reserve_request(http_request, principal, "propose-mutation")
    try:
        from backend.agents.pipeline import propose_live_mutation

        return await propose_live_mutation(
            body.instruction, body.app_spec, body.app_version
        )
    except Exception as exc:
        logger.exception("Live mutation proposal failed")
        raise HTTPException(
            status_code=502,
            detail=f"Live mutation proposal failed: {exc}",
        ) from exc


class RunCanvasCodeRequest(BaseModel):
    language: str = Field(default="python", max_length=32)
    code: str = Field(min_length=1, max_length=20000)


@router.post("/api/v1/canvas/run-code")
async def run_canvas_code(
    http_request: Request,
    body: RunCanvasCodeRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    import subprocess
    import sys
    import tempfile
    import time

    await reserve_request(http_request, principal, "canvas-run-code")
    lang = body.language.strip().lower()
    if lang not in {"python", "py"}:
        return {
            "ok": False,
            "stdout": "",
            "stderr": f"Execution is currently supported for Python only (got '{body.language}').",
            "exit_code": -1,
            "duration_ms": 0,
        }

    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="buddy_canvas_") as tmpdir:
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                [sys.executable, "-I", "-c", body.code],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=5.0,
            )
            return {
                "ok": proc.returncode == 0,
                "stdout": (proc.stdout or "")[:8000],
                "stderr": (proc.stderr or "")[:4000],
                "exit_code": proc.returncode,
                "duration_ms": round((time.monotonic() - t0) * 1000, 1),
            }
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stdout": "",
                "stderr": "Execution timed out after 5 seconds.",
                "exit_code": -1,
                "duration_ms": 5000.0,
            }
