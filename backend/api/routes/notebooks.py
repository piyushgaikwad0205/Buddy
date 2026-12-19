import base64
import html
import ipaddress
import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

import boto3
import httpx
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model
from backend.core.auth import Principal, require_principal
from backend.core.runtime import RuntimeServices
from backend.core.settings import get_aws_region
from backend.db.models import LocalSourceContentRecord
from backend.db.notebook_repositories import NotebookMessageData, NotebookSourceData
from backend.schemas.notebooks import (
    NotebookChatMessage,
    NotebookChatRequest,
    NotebookChatResponse,
    NotebookCitation,
    NotebookCreateRequest,
    NotebookMessageRole,
    NotebookResponse,
    NotebookSourceResponse,
    NotebookSourceStatus,
    NotebookSourceType,
    NotebookUpdateRequest,
    NotebookUrlSourceRequest,
)
from backend.services.notebook_rag import (
    BedrockKnowledgeBaseService,
    NotebookRagCapacityError,
    NotebookRagNotConfigured,
    S3NotebookSourceStore,
)
from backend.services.notebook_service import (
    NotebookNotFoundError,
    NotebookService,
    NotebookSourceNotFoundError,
    NotebookSourcesNotReadyError,
)

router = APIRouter(prefix="/api/v1/notebooks", tags=["notebooks"])
MAX_UPLOAD_BYTES = S3NotebookSourceStore.MAX_DOCUMENT_BYTES


@router.post("", response_model=NotebookResponse, status_code=201)
async def create_notebook(
    request: Request,
    body: NotebookCreateRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookResponse:
    try:
        notebook = await _service(request).create_notebook(
            principal.subject, body.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _notebook_response(notebook)


@router.get("", response_model=list[NotebookResponse])
async def list_notebooks(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_principal),
) -> list[NotebookResponse]:
    notebooks = await _service(request).list_notebooks(
        principal.subject, limit, offset
    )
    return [_notebook_response(notebook) for notebook in notebooks]


@router.get("/{notebook_id}", response_model=NotebookResponse)
async def get_notebook(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> NotebookResponse:
    try:
        notebook = await _service(request).get_notebook(
            notebook_id, principal.subject
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _notebook_response(notebook)


@router.patch("/{notebook_id}", response_model=NotebookResponse)
async def update_notebook(
    request: Request,
    notebook_id: str,
    body: NotebookUpdateRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookResponse:
    try:
        notebook = await _service(request).update_notebook(
            notebook_id, principal.subject, body.title
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _notebook_response(notebook)


@router.delete("/{notebook_id}")
async def delete_notebook(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        await runtime.notebooks.get_notebook(notebook_id, principal.subject)
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    sources = await runtime.notebooks._repository.list_sources(
        notebook_id, principal.subject
    )
    if _aws_rag_enabled(runtime):
        for src in sources:
            try:
                await runtime.notebooks.delete_source(
                    notebook_id, src.source_id, principal.subject
                )
            except Exception:
                pass
    for src in sources:
        runtime.local_source_texts.pop(src.source_id, None)

    await runtime.notebooks._repository.delete_notebook(notebook_id, principal.subject)
    return {"status": "deleted", "notebook_id": notebook_id}


@router.get("/{notebook_id}/sources", response_model=list[NotebookSourceResponse])
async def list_sources(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> list[NotebookSourceResponse]:
    service = _service(request)
    try:
        sources = await service.list_sources(notebook_id, principal.subject)
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return [_source_response(source) for source in sources]


@router.post(
    "/{notebook_id}/sources/files",
    response_model=NotebookSourceResponse,
    status_code=202,
)
async def add_file_source(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    filename_header = request.headers.get("x-file-name", "")
    filename = unquote(filename_header)
    if not filename or len(filename) > 1024:
        raise HTTPException(
            status_code=400,
            detail="Provide the source filename in the X-File-Name header.",
        )
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413, detail="Uploaded file exceeds the size limit."
                )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length.") from exc

    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413, detail="Uploaded file exceeds the size limit."
            )
    try:
        source = await _service(request).add_file(
            notebook_id,
            principal.subject,
            filename,
            bytes(content),
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except NotebookRagCapacityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return _source_response(source)


@router.post(
    "/{notebook_id}/sources/urls",
    response_model=NotebookSourceResponse,
    status_code=202,
)
async def add_url_source(
    request: Request,
    notebook_id: str,
    body: NotebookUrlSourceRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    if not body.authorized_to_crawl:
        raise HTTPException(
            status_code=422,
            detail="Confirm that you are authorized to crawl this website.",
        )
    try:
        source = await _service(request).add_web_source(
            notebook_id,
            principal.subject,
            body.name,
            str(body.url),
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except NotebookRagCapacityError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return _source_response(source)


@router.post(
    "/{notebook_id}/sources/{source_id}/retry",
    response_model=NotebookSourceResponse,
    status_code=202,
)
async def retry_source(
    request: Request,
    notebook_id: str,
    source_id: str,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    try:
        source = await _service(request).retry_source(
            notebook_id, source_id, principal.subject
        )
    except (NotebookNotFoundError, NotebookSourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return _source_response(source)


@router.delete("/{notebook_id}/sources/{source_id}", status_code=202)
async def delete_source(
    request: Request,
    notebook_id: str,
    source_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    try:
        await _service(request).delete_source(
            notebook_id, source_id, principal.subject
        )
    except (NotebookNotFoundError, NotebookSourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return {"source_id": source_id, "status": "deleting"}


@router.get(
    "/{notebook_id}/messages",
    response_model=list[NotebookChatMessage],
)
async def list_messages(
    request: Request,
    notebook_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    principal: Principal = Depends(require_principal),
) -> list[NotebookChatMessage]:
    try:
        messages = await _service(request).list_messages(
            notebook_id, principal.subject, limit
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [_message_response(message) for message in messages]


@router.post("/{notebook_id}/chat", response_model=NotebookChatResponse)
async def chat(
    request: Request,
    notebook_id: str,
    body: NotebookChatRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookChatResponse:
    try:
        answer, citations, messages = await _service(request).chat(
            notebook_id,
            principal.subject,
            body.question,
        )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NotebookSourcesNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except NotebookRagNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    return NotebookChatResponse(
        answer=answer,
        citations=citations,
        messages=[_message_response(message) for message in messages],
    )


def _service(request: Request) -> NotebookService:
    runtime: RuntimeServices = request.app.state.runtime
    return runtime.notebooks


def _notebook_response(notebook) -> NotebookResponse:
    return NotebookResponse(
        notebook_id=notebook.notebook_id,
        title=notebook.title,
        created_at=notebook.created_at,
        updated_at=notebook.updated_at,
    )


def _source_response(source) -> NotebookSourceResponse:
    return NotebookSourceResponse(
        source_id=source.source_id,
        notebook_id=source.notebook_id,
        name=source.name,
        source_type=source.source_type,
        status=source.status,
        content_type=source.content_type,
        source_url=source.source_url,
        size_bytes=source.size_bytes,
        error_detail=source.error_detail,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def _normalize_citation(raw: dict) -> NotebookCitation:
    if "name" in raw and "source_type" in raw:
        return NotebookCitation.model_validate(raw)
    return NotebookCitation(
        source_id=str(raw.get("source_id") or "local"),
        name=str(raw.get("name") or raw.get("source_name") or "Source"),
        source_type=NotebookSourceType(
            raw.get("source_type")
            if raw.get("source_type") in {t.value for t in NotebookSourceType}
            else NotebookSourceType.DOCUMENT.value
        ),
        source_url=raw.get("source_url"),
    )


def _message_response(message) -> NotebookChatMessage:
    return NotebookChatMessage(
        message_id=message.message_id,
        role=message.role,
        content=message.content,
        citations=[
            _normalize_citation(citation)
            for citation in message.citations
        ],
        created_at=message.created_at,
    )


def _raise_backend_error(error: Exception) -> None:
    if isinstance(error, ClientError):
        error_info = error.response.get("Error", {})
        detail = f"{error_info.get('Code', 'AWS_ERROR')}: {error_info.get('Message', str(error))}"
    else:
        detail = str(error)
    raise HTTPException(
        status_code=502,
        detail=f"Notebook processing failed: {detail}",
    ) from error


class LocalTextSourceRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200_000)


class LocalFileSourceRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)


class LocalUrlSourceRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    title: str | None = Field(default=None, max_length=200)


class LocalChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    source_ids: list[str] = Field(default_factory=list)


def _strip_html(raw: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _validate_public_url(raw_url: str) -> str:
    parsed = urlsplit(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=422, detail="Enter a valid http/https URL.")
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise HTTPException(status_code=422, detail="Private or local URLs are not allowed.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise HTTPException(status_code=422, detail="Private IP addresses are not allowed.")
    except ValueError:
        pass
    return raw_url.strip()


def _aws_rag_enabled(runtime: RuntimeServices) -> bool:
    return (
        runtime.notebooks._source_store is not None
        and runtime.notebooks._knowledge_base is not None
    )


async def _create_local_source(
    request: Request,
    notebook_id: str,
    owner_id: str,
    name: str,
    source_type: str,
    text_content: str,
    content_type: str = "text/plain",
    source_url: str | None = None,
    raw_bytes: bytes | None = None,
) -> NotebookSourceResponse:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        await runtime.notebooks.get_notebook(notebook_id, owner_id)
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    clipped = text_content[:50_000]
    if _aws_rag_enabled(runtime):
        upload_name = name.strip()
        if raw_bytes is None:
            if not upload_name.lower().endswith((".txt", ".md", ".html", ".htm")):
                upload_name = f"{upload_name}.txt"
        elif "." not in upload_name.rsplit("/", 1)[-1]:
            upload_name = f"{upload_name}.txt"
        upload_bytes = raw_bytes if raw_bytes is not None else clipped.encode("utf-8")
        try:
            source = await runtime.notebooks.add_file(
                notebook_id, owner_id, upload_name, upload_bytes
            )
        except (ClientError, BotoCoreError, RuntimeError) as exc:
            _raise_backend_error(exc)
        except ValueError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        runtime.local_source_texts[source.source_id] = clipped
        if runtime.database is not None:
            async with runtime.database.sessions() as session:
                session.add(LocalSourceContentRecord(source_id=source.source_id, content=clipped))
                await session.commit()
        return _source_response(source)

    now = datetime.now(timezone.utc)
    source_id = uuid.uuid4().hex
    source = NotebookSourceData(
        source_id=source_id,
        notebook_id=notebook_id,
        owner_id=owner_id,
        name=name.strip()[:200],
        source_type=source_type,
        status=NotebookSourceStatus.AVAILABLE.value,
        content_type=content_type,
        source_url=source_url,
        object_key=None,
        size_bytes=len(text_content.encode("utf-8")),
        bedrock_data_source_id=None,
        ingestion_job_id=None,
        error_detail=None,
        created_at=now,
        updated_at=now,
    )
    await runtime.notebooks._repository.create_source(source)
    runtime.local_source_texts[source_id] = clipped
    if runtime.database is not None:
        async with runtime.database.sessions() as session:
            session.add(LocalSourceContentRecord(source_id=source_id, content=clipped))
            await session.commit()
    return _source_response(source)


async def _load_local_source_texts(
    runtime: RuntimeServices, source_ids: list[str]
) -> dict[str, str]:
    texts = {
        sid: runtime.local_source_texts[sid]
        for sid in source_ids
        if sid in runtime.local_source_texts
    }
    missing = [sid for sid in source_ids if sid not in texts]
    if missing and runtime.database is not None:
        from sqlalchemy import select

        async with runtime.database.sessions() as session:
            rows = (
                await session.execute(
                    select(LocalSourceContentRecord).where(
                        LocalSourceContentRecord.source_id.in_(missing)
                    )
                )
            ).scalars().all()
            for row in rows:
                texts[row.source_id] = row.content
                runtime.local_source_texts[row.source_id] = row.content
    return texts


@router.get("/{notebook_id}/local-sources", response_model=list[NotebookSourceResponse])
async def list_local_sources(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> list[NotebookSourceResponse]:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        if _aws_rag_enabled(runtime):
            sources = await runtime.notebooks.list_sources(notebook_id, principal.subject)
        else:
            await runtime.notebooks.get_notebook(notebook_id, principal.subject)
            sources = await runtime.notebooks._repository.list_sources(
                notebook_id, principal.subject
            )
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [_source_response(s) for s in sources]


@router.post("/{notebook_id}/local-sources/text", response_model=NotebookSourceResponse, status_code=201)
async def add_local_text_source(
    request: Request,
    notebook_id: str,
    body: LocalTextSourceRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    return await _create_local_source(
        request,
        notebook_id,
        principal.subject,
        body.title,
        NotebookSourceType.DOCUMENT.value,
        body.content.strip(),
        "text/plain",
    )


@router.post("/{notebook_id}/local-sources/url", response_model=NotebookSourceResponse, status_code=201)
async def add_local_url_source(
    request: Request,
    notebook_id: str,
    body: LocalUrlSourceRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    safe_url = _validate_public_url(body.url)
    parsed = urlsplit(safe_url)
    headers = {
        "User-Agent": (
            "BuddyNotebooks/1.0 (https://github.com/buddy-notebooks; local-desktop) "
            "Mozilla/5.0"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
            resp = await client.get(safe_url)
            if resp.status_code == 403 and parsed.hostname and parsed.hostname.endswith("wikipedia.org") and "/wiki/" in parsed.path:
                page_title = parsed.path.split("/wiki/", 1)[1]
                api_url = f"{parsed.scheme}://{parsed.hostname}/w/api.php"
                api_resp = await client.get(
                    api_url,
                    params={
                        "action": "query",
                        "prop": "extracts",
                        "explaintext": "1",
                        "format": "json",
                        "titles": unquote(page_title),
                    },
                )
                api_resp.raise_for_status()
                pages = api_resp.json().get("query", {}).get("pages", {})
                extracted = "\n".join(
                    p.get("extract", "") for p in pages.values() if isinstance(p, dict)
                ).strip()
            elif resp.status_code in {401, 403}:
                host = parsed.hostname or safe_url
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"{host} blocked automated access (HTTP {resp.status_code}). "
                        "Copy and paste the article text via Add Source → Text, upload a saved file/PDF, "
                        "or use an open source URL (such as Wikipedia)."
                    ),
                )
            else:
                resp.raise_for_status()
                extracted = _strip_html(resp.text)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not fetch URL: {exc}") from exc

    if not extracted:
        raise HTTPException(status_code=422, detail="No readable text found at that URL.")

    name = (body.title or urlsplit(safe_url).netloc or safe_url).strip()
    return await _create_local_source(
        request,
        notebook_id,
        principal.subject,
        name,
        NotebookSourceType.WEB.value,
        extracted,
        "text/html",
        source_url=safe_url,
    )


@router.post("/{notebook_id}/local-sources/file", response_model=NotebookSourceResponse, status_code=201)
async def add_local_file_source(
    request: Request,
    notebook_id: str,
    body: LocalFileSourceRequest,
    principal: Principal = Depends(require_principal),
) -> NotebookSourceResponse:
    try:
        raw_bytes = base64.b64decode(body.content_base64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 file content.") from exc

    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 5 MB local limit.")

    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if body.filename.lower().endswith((".html", ".htm")):
        text = _strip_html(text)
    if not text:
        raise HTTPException(status_code=422, detail="Could not extract readable text from file.")

    return await _create_local_source(
        request,
        notebook_id,
        principal.subject,
        body.filename,
        NotebookSourceType.DOCUMENT.value,
        text,
        "text/plain",
        raw_bytes=raw_bytes,
    )


@router.delete("/{notebook_id}/local-sources/{source_id}")
async def delete_local_source(
    request: Request,
    notebook_id: str,
    source_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, str]:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        if _aws_rag_enabled(runtime):
            await runtime.notebooks.delete_source(notebook_id, source_id, principal.subject)
        else:
            await runtime.notebooks.get_notebook(notebook_id, principal.subject)
            await runtime.notebooks._repository.delete_source(
                source_id, notebook_id, principal.subject
            )
    except (NotebookNotFoundError, NotebookSourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    runtime.local_source_texts.pop(source_id, None)
    return {"status": "deleted", "source_id": source_id}


@router.post("/{notebook_id}/local-chat")
async def local_notebook_chat(
    request: Request,
    notebook_id: str,
    body: LocalChatRequest,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    runtime: RuntimeServices = request.app.state.runtime
    try:
        await runtime.notebooks.get_notebook(notebook_id, principal.subject)
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    repo = runtime.notebooks._repository
    all_sources = await repo.list_sources(notebook_id, principal.subject)
    selected = (
        [s for s in all_sources if s.source_id in set(body.source_ids)]
        if body.source_ids
        else all_sources
    )
    selected_ids = {s.source_id for s in selected}

    context_blocks: list[str] = []
    citations: list[dict[str, str]] = []

    if _aws_rag_enabled(runtime) and selected:
        assert runtime.notebooks._knowledge_base is not None
        try:
            kb_results = await runtime.notebooks._knowledge_base.retrieve(
                body.question.strip(), notebook_id
            )
            for idx, item in enumerate(kb_results[:6], start=1):
                meta = item.get("metadata") or {}
                src_id = str(meta.get("source_id") or "")
                if selected_ids and src_id and src_id not in selected_ids:
                    continue
                chunk = ((item.get("content") or {}).get("text") or "").strip()
                if not chunk:
                    continue
                src_name = str(meta.get("source_name") or "Knowledge Base Source")
                context_blocks.append(f"[{idx}] {src_name}:\n{chunk[:3000]}")
                citations.append(
                    {
                        "index": str(idx),
                        "source_id": src_id,
                        "source_name": src_name,
                        "excerpt": chunk[:220],
                    }
                )
        except Exception:
            pass

    if not context_blocks and selected:
        source_texts = await _load_local_source_texts(
            runtime, [s.source_id for s in selected[:6]]
        )
        for idx, src in enumerate(selected[:6], start=1):
            content = source_texts.get(src.source_id, "")
            if content:
                context_blocks.append(f"[{idx}] {src.name}:\n{content[:3000]}")
                citations.append(
                    {
                        "index": str(idx),
                        "source_id": src.source_id,
                        "source_name": src.name,
                        "excerpt": content[:220],
                    }
                )

    recent_messages = await repo.list_messages(notebook_id, principal.subject, limit=10)
    history_text = ""
    if recent_messages:
        history_lines = [
            f"{m.role.upper()}: {m.content[:1000]}" for m in recent_messages[-10:]
        ]
        history_text = "Recent conversation:\n" + "\n".join(history_lines) + "\n\n"

    question = body.question.strip()
    if context_blocks:
        prompt = (
            "Answer the user's question using the numbered notebook sources below. "
            "Cite sources inline using [1], [2], etc. Provide a thorough, well-structured "
            "response using Markdown.\n\n"
            + "\n\n".join(context_blocks)
            + f"\n\n{history_text}Question: {question}"
        )
    else:
        prompt = f"{history_text}User: {question}"

    agent = Agent(
        model=create_bedrock_model(),
        name="buddy_notebook_chat",
        description="Buddy grounded notebook assistant",
        system_prompt=(
            "You are Buddy, a helpful research and workspace assistant like NotebookLM. "
            "Provide thorough, clear, well-structured answers using Markdown, and cite numbered sources when provided."
        ),
        callback_handler=None,
    )
    try:
        result = await agent.invoke_async(prompt)
    except (ClientError, BotoCoreError, RuntimeError) as exc:
        _raise_backend_error(exc)
    answer = str(result).strip()

    now = datetime.now(timezone.utc)
    stored_citations = [
        {
            "source_id": c["source_id"] or "local",
            "name": c["source_name"],
            "source_type": NotebookSourceType.DOCUMENT.value,
        }
        for c in citations
    ]
    await repo.append_messages(
        [
            NotebookMessageData(
                message_id=uuid.uuid4().hex,
                notebook_id=notebook_id,
                owner_id=principal.subject,
                role=NotebookMessageRole.USER.value,
                content=question,
                citations=[],
                created_at=now,
            ),
            NotebookMessageData(
                message_id=uuid.uuid4().hex,
                notebook_id=notebook_id,
                owner_id=principal.subject,
                role=NotebookMessageRole.ASSISTANT.value,
                content=answer,
                citations=stored_citations,
                created_at=now,
            ),
        ]
    )

    return {"answer": answer, "citations": citations}


class AudioOverviewRequest(BaseModel):
    voice_id: str = Field(default="Kajal", min_length=1, max_length=64)
    include_sources: bool = True


class SlideDeckRequest(BaseModel):
    slide_count: int = Field(default=6, ge=3, le=10)
    include_sources: bool = True


async def _collect_notebook_studio_context(
    request: Request,
    notebook_id: str,
    principal: Principal,
    include_sources: bool = True,
) -> tuple[str, str, int, int]:
    """Load real notebook chat history & sources from DB for Studio generators."""
    runtime: RuntimeServices = request.app.state.runtime
    try:
        notebook = await runtime.notebooks.get_notebook(notebook_id, principal.subject)
    except NotebookNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    repo = runtime.notebooks._repository
    messages = await repo.list_messages(notebook_id, principal.subject, limit=40)
    sources = await repo.list_sources(notebook_id, principal.subject)

    if not messages and not sources:
        raise HTTPException(
            status_code=400,
            detail="No chat messages or sources found in this notebook yet. Chat with Buddy or add a source first.",
        )

    chat_lines = [
        f"{m.role.upper()}: {m.content.strip()[:1200]}"
        for m in messages[-30:]
        if m.content and m.content.strip()
    ]
    source_blocks: list[str] = []
    if include_sources and sources:
        src_texts = await _load_local_source_texts(runtime, [s.source_id for s in sources[:5]])
        for src in sources[:5]:
            txt = src_texts.get(src.source_id, "").strip()
            if txt:
                source_blocks.append(f"[{src.name}]: {txt[:1500]}")

    sections: list[str] = [f"Notebook Title: {notebook.title}"]
    if chat_lines:
        sections.append("CONVERSATION HISTORY:\n" + "\n".join(chat_lines))
    if source_blocks:
        sections.append("NOTEBOOK SOURCES:\n" + "\n\n".join(source_blocks))

    return notebook.title, "\n\n".join(sections), len(messages), len(sources)


@router.post("/{notebook_id}/studio/audio-overview")
async def generate_studio_audio_overview(
    request: Request,
    notebook_id: str,
    body: AudioOverviewRequest | None = None,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate a spoken-word Audio Overview summary of the notebook's chat history (and sources) using Bedrock + Amazon Polly."""
    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=(body.include_sources if body else True),
    )

    summary_prompt = (
        f"{context_text}\n\nCreate a clear, engaging Audio Overview summarizing all key topics, answers, and takeaways from this notebook. "
        "Write natural spoken-word prose with zero Markdown symbols (*, #, `, []) so it sounds great when read aloud (180-320 words). "
        'Output ONLY valid JSON: {"title": "short episode title", "key_points": ["point 1", "point 2", "point 3"], "script": "natural spoken-word audio summary"}.'
    )

    script_title = f"{nb_title} — Audio Overview"
    key_points: list[str] = []
    script = ""
    last_err: Exception | None = None
    for model_id in ("apac.amazon.nova-lite-v1:0", "apac.amazon.nova-pro-v1:0"):
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_audio_overview_writer",
                system_prompt="You write crisp, natural spoken-word Audio Overviews from notebook conversations. Return ONLY valid JSON.",
                callback_handler=None,
            )
            res = await agent.invoke_async(summary_prompt)
            m = re.search(r"\{[\s\S]*\}", str(res))
            if m:
                parsed = json.loads(m.group(0))
                script = str(parsed.get("script") or "").strip()
                if script:
                    script_title = str(parsed.get("title") or script_title).strip()[:120]
                    raw_pts = parsed.get("key_points")
                    if isinstance(raw_pts, list):
                        key_points = [str(p).strip() for p in raw_pts if str(p).strip()][:5]
                    break
        except Exception as exc:
            last_err = exc

    if not script:
        raise HTTPException(
            status_code=502,
            detail=f"Audio Overview script generation failed: {last_err or 'Empty script returned'}",
        )

    from backend.api.routes.agents import _chunk_tts_text

    region = get_aws_region() or "ap-south-1"
    polly = boto3.client("polly", region_name=region)
    voice_id = body.voice_id if body else "Kajal"
    audio_parts: list[bytes] = []
    for chunk in _chunk_tts_text(script, 2800):
        try:
            resp = polly.synthesize_speech(
                Text=chunk,
                OutputFormat="mp3",
                VoiceId=voice_id,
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
                raise HTTPException(status_code=502, detail=f"Amazon Polly TTS failed: {exc}") from exc
        audio_parts.append(resp["AudioStream"].read())

    audio_b64 = base64.b64encode(b"".join(audio_parts)).decode("ascii")
    return {
        "title": script_title,
        "key_points": key_points,
        "script": script,
        "audio_base64": audio_b64,
        "content_type": "audio/mpeg",
        "message_count": msg_count,
        "source_count": src_count,
    }


@router.post("/{notebook_id}/studio/slide-deck")
async def generate_studio_slide_deck(
    request: Request,
    notebook_id: str,
    body: SlideDeckRequest | None = None,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate a rich multi-component Slide Deck via the Strands Slide Deck Agent."""
    from backend.services.slide_deck_service import generate_slide_deck_with_agent

    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=(body.include_sources if body else True),
    )
    target_count = body.slide_count if body else 6

    try:
        deck = await generate_slide_deck_with_agent(nb_title, context_text, slide_count=target_count)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Slide Deck Agent failed: {exc}") from exc

    return {
        "title": deck.title,
        "subtitle": deck.subtitle,
        "slides": [s.model_dump() for s in deck.slides],
        "message_count": msg_count,
        "source_count": src_count,
    }


@router.post("/{notebook_id}/studio/slide-deck/export-pptx")
async def export_studio_slide_deck_pptx(
    notebook_id: str,
    deck: dict,
    principal: Principal = Depends(require_principal),
) -> Response:
    """Export a SlideDeckSpec JSON payload to a real PowerPoint (.pptx) file."""
    from backend.services.slide_deck_service import build_pptx_bytes

    try:
        pptx_bytes = build_pptx_bytes(deck)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"PPTX export failed: {exc}") from exc
    safe_name = re.sub(r"[^a-z0-9]+", "_", str(deck.get("title") or "slide_deck").lower()).strip("_") or "slide_deck"
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.pptx"'},
    )


@router.post("/{notebook_id}/studio/mind-map")
async def generate_studio_mind_map(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate a radial interactive Mind Map via the Strands Mind Map Agent."""
    from backend.services.mind_map_service import generate_mind_map_with_agent

    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=True,
    )
    try:
        mind_map = await generate_mind_map_with_agent(nb_title, context_text)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Mind Map Agent failed: {exc}") from exc

    total_nodes = 1 + len(mind_map.branches) + sum(len(b.children) for b in mind_map.branches)
    return {
        "title": mind_map.title,
        "root_label": mind_map.root_label,
        "root_summary": mind_map.root_summary,
        "branches": [b.model_dump() for b in mind_map.branches],
        "node_count": total_nodes,
        "message_count": msg_count,
        "source_count": src_count,
    }


@router.post("/{notebook_id}/studio/flashcards")
async def generate_studio_flashcards(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate active-recall study flashcards via the Strands Flashcards Agent."""
    from backend.services.flashcards_service import generate_flashcards_with_agent

    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=True,
    )
    try:
        deck = await generate_flashcards_with_agent(nb_title, context_text, card_count=8)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Flashcards Agent failed: {exc}") from exc

    return {
        "title": deck.title,
        "subtitle": deck.subtitle,
        "cards": [c.model_dump() for c in deck.cards],
        "message_count": msg_count,
        "source_count": src_count,
    }


@router.post("/{notebook_id}/studio/quiz")
async def generate_studio_quiz(
    request: Request,
    notebook_id: str,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate a multiple-choice quiz via the Strands Quiz Agent."""
    from backend.services.quiz_service import generate_quiz_with_agent

    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=True,
    )
    try:
        quiz = await generate_quiz_with_agent(nb_title, context_text, question_count=6)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Quiz Agent failed: {exc}") from exc

    return {
        "title": quiz.title,
        "subtitle": quiz.subtitle,
        "questions": [q.model_dump() for q in quiz.questions],
        "message_count": msg_count,
        "source_count": src_count,
    }


class VideoOverviewRequest(BaseModel):
    format_style: str = "Explainer"
    voice_id: str = "Kajal"


@router.post("/{notebook_id}/studio/video-overview")
async def generate_studio_video_overview(
    request: Request,
    notebook_id: str,
    body: VideoOverviewRequest | None = None,
    principal: Principal = Depends(require_principal),
) -> dict[str, object]:
    """Generate a narrated Video Overview (MP4 with Amazon Polly audio + Pillow/FFmpeg scenes)."""
    from backend.services.video_overview_service import generate_video_overview_with_agent

    nb_title, context_text, msg_count, src_count = await _collect_notebook_studio_context(
        request,
        notebook_id,
        principal,
        include_sources=True,
    )
    try:
        result = await generate_video_overview_with_agent(
            nb_title,
            context_text,
            format_style=(body.format_style if body else "Explainer"),
            voice_id=(body.voice_id if body else "Kajal"),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Video Overview failed: {exc}") from exc

    return {
        **result,
        "message_count": msg_count,
        "source_count": src_count,
    }


@router.get("/studio/video-overview/file/{video_id}.mp4")
async def get_studio_video_overview_file(video_id: str) -> FileResponse:
    """Serve a generated Studio Video Overview MP4 file."""
    from fastapi.responses import FileResponse as _FileResponse
    from backend.services.video_overview_service import VIDEO_CACHE_DIR

    safe_id = re.sub(r"[^a-f0-9]", "", video_id.lower())
    mp4_path = VIDEO_CACHE_DIR / f"{safe_id}.mp4"
    if not safe_id or not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Video Overview file not found.")
    return _FileResponse(
        path=str(mp4_path),
        media_type="video/mp4",
        filename=f"buddy_video_overview_{safe_id[:8]}.mp4",
    )
