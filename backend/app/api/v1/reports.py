"""API routes for Report Synthesis over system corpus + RAM-only personal temp files."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import date
from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ...auth_acl.policy import Principal
from ...reports.engine import ReportService, ReportServiceError
from ...reports.extractors import MAX_TEMP_FILE_BYTES, extract_temp_upload
from ...reports.store import MAX_REPORT_SOURCES
from ...storage.search import SearchQueryError
from .dependencies import no_store
from .errors import api_error
from .guards import record_security_audit
from .user import require_user

router = APIRouter(
    prefix="/api/v1/reports",
    tags=["reports"],
    dependencies=[Depends(no_store)],
)


def _service(request: Request) -> ReportService:
    service = getattr(request.app.state, "report_service", None)
    if service is None:
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_NOT_CONFIGURED")
    return cast(ReportService, service)


class DiscoverSourcesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str = Field(default="", max_length=1500)
    category_ids: list[UUID] = Field(default_factory=list, max_length=50)
    doc_types: list[str] = Field(default_factory=list, max_length=40)
    as_of_date: date | None = None
    publication_date_from: date | None = None
    publication_date_to: date | None = None
    include_expired: bool = False
    limit: int = Field(default=MAX_REPORT_SOURCES, ge=1, le=100)


class CreateReportRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=3, max_length=1500)
    document_ids: list[UUID] = Field(default_factory=list, max_length=MAX_REPORT_SOURCES)
    temp_file_ids: list[str] = Field(default_factory=list, max_length=MAX_REPORT_SOURCES)
    include_proposals: bool = True
    use_ai: bool = True
    as_of_date: date | None = None
    include_expired: bool = False


def _raise_extract_error(exc: ValueError) -> Any:
    code = str(exc)
    if code in {
        "PDF_ACTIVE_CONTENT_FORBIDDEN",
        "INVALID_PDF_MAGIC",
        "INVALID_PDF_STRUCTURE",
        "PDF_PAGE_LIMIT_EXCEEDED",
        "PDF_PARSE_FAILED",
        "PDF_PARSE_TIMEOUT",
        "PDF_RESOURCE_LIMIT_EXCEEDED",
        "REPORT_UNSUPPORTED_FILE",
        "REPORT_FILE_TOO_LARGE",
        "REPORT_FILE_EMPTY",
        "REPORT_FILE_CORRUPTED",
        "REPORT_TOO_MANY_TEMP_FILES",
        "TXT_ENCODING_UNSUPPORTED",
    }:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, code) from exc
    raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_FILE_CORRUPTED") from exc


# Bound the entire multipart envelope before allowing any part to spill to disk.
_MAX_BATCH_BYTES = 64 * 1024 * 1024


async def _limited_body(request: Request) -> AsyncGenerator[bytes, None]:
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > _MAX_BATCH_BYTES:
            raise MultiPartException("REPORT_FILE_TOO_LARGE")
        yield chunk


@router.post(
    "/temp-files", status_code=status.HTTP_201_CREATED,
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["files"], "properties": {
            "files": {"type": "array", "items": {"type": "string", "format": "binary"}}
        }}
    }}}},
)
async def upload_temp_files(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    """Upload personal files in RAM (25 MiB each, 64 MiB including multipart framing)."""
    service = _service(request)
    store = service.store
    owner = principal.id
    if owner in store.pending_uploads or store.upload_slots.locked():
        raise api_error(429, "REPORT_UPLOAD_BUSY")
    ticket = object()
    store.pending_uploads[owner] = ticket
    try:
        async with store.upload_slots:
            parser = MultiPartParser(
                request.headers, _limited_body(request), max_files=MAX_REPORT_SOURCES, max_fields=0
            )
            parser.spool_max_size = _MAX_BATCH_BYTES
            form = await parser.parse()
            try:
                files = form.getlist("files")
                if not files:
                    raise api_error(422, "REPORT_NO_SOURCES")
                batch = []
                for item in files:
                    if not isinstance(item, UploadFile):
                        raise api_error(422, "REPORT_FILE_CORRUPTED")
                    if store.pending_uploads.get(owner) is not ticket:
                        raise api_error(409, "REPORT_UPLOAD_CANCELLED")
                    content = await item.read(MAX_TEMP_FILE_BYTES + 1)
                    await item.close()
                    batch.append(await asyncio.to_thread(
                        extract_temp_upload, item.filename or "tep-tam", content
                    ))
                if store.pending_uploads.get(owner) is not ticket:
                    raise api_error(409, "REPORT_UPLOAD_CANCELLED")
                uploaded = [record.to_summary() for record in store.add_batch(owner, batch)]
            finally:
                await form.close()
    except MultiPartException as exc:
        code = "REPORT_FILE_CORRUPTED"
        if exc.message == "REPORT_FILE_TOO_LARGE":
            code = exc.message
        elif exc.message.startswith("Too many files"):
            code = "REPORT_TOO_MANY_TEMP_FILES"
        raise api_error(422, code) from exc
    except ValueError as exc:
        _raise_extract_error(exc)
    finally:
        if store.pending_uploads.get(owner) is ticket:
            store.pending_uploads.pop(owner)

    return {
        "uploaded": uploaded,
        "items": [r.to_summary() for r in service.store.list_temp_files(principal.id)],
        "max_files": MAX_REPORT_SOURCES,
    }


@router.get("/temp-files")
async def list_temp_files(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    return {
        "items": [r.to_summary() for r in service.store.list_temp_files(principal.id)],
        "max_files": MAX_REPORT_SOURCES,
    }


@router.delete("/temp-files/{file_id}")
async def delete_temp_file(
    request: Request,
    file_id: str,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    if not service.store.delete_temp_file(file_id, principal.id):
        raise api_error(status.HTTP_404_NOT_FOUND, "REPORT_TEMP_FILE_NOT_FOUND")
    return {"deleted": True, "file_id": file_id}


@router.delete("/temp-files")
async def clear_temp_files(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    removed = service.store.clear_temp_files(principal.id)
    return {"deleted_count": removed}


@router.post("/discover")
async def discover_report_sources(
    request: Request,
    body: DiscoverSourcesRequest,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    """Find authorized documents (default 20, maximum 100). Select at most 20 sources per report."""
    service = _service(request)
    cleaned_q = body.q.strip()
    has_filter = bool(
        body.category_ids
        or body.doc_types
        or body.publication_date_from
        or body.publication_date_to
    )
    if len(cleaned_q) < 2 and not has_filter:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_DISCOVER_EMPTY")
    try:
        result = await service.discover_sources(
            principal,
            query=cleaned_q,
            category_ids=body.category_ids or None,
            doc_types=body.doc_types or None,
            as_of_date=body.as_of_date,
            publication_date_from=body.publication_date_from,
            publication_date_to=body.publication_date_to,
            include_expired=body.include_expired,
            limit=body.limit,
        )
        if any(int(item.get("classification_rank") or 0) >= 1 for item in result["items"]):
            await record_security_audit(
                request.app.state, principal, action="report.discovery.classified",
                target_type="report_discovery", target_id=None,
                metadata={"document_count": len(result["items"])}, durable=True,
            )
        return result
    except ReportServiceError as exc:
        raise api_error(exc.status_code, exc.code) from exc
    except SearchQueryError as exc:
        raise api_error(exc.status_code, exc.code) from exc


@router.get("/estimate")
async def estimate_report_run(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
    sources: int = Query(default=1, ge=1, le=MAX_REPORT_SOURCES),
    use_ai: bool = Query(default=True),
) -> dict[str, Any]:
    """Return an aggregate runtime ETA estimate for synthesizing ``sources`` documents."""
    del principal  # Auth gate enforced by require_user; estimate uses aggregate latency only.
    service = _service(request)
    return await service.estimate_run(source_count=sources, use_ai=use_ai)


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
async def create_report_run(
    request: Request,
    body: CreateReportRunRequest,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    """Start a background Map-Reduce synthesis run over <=20 system and/or personal temp files."""
    service = _service(request)
    unique_docs = list(dict.fromkeys(body.document_ids))
    unique_temps = list(dict.fromkeys(body.temp_file_ids))
    total = len(unique_docs) + len(unique_temps)
    if total == 0:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_NO_SOURCES")
    if total > MAX_REPORT_SOURCES:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_TOO_MANY_SOURCES")

    effective_date = body.as_of_date or date.today()
    try:
        if body.include_expired:
            system_sources = await service.load_system_sources(
                principal, unique_docs, as_of_date=effective_date, include_expired=True
            )
        else:
            system_sources = await service.load_system_sources(
                principal, unique_docs, as_of_date=effective_date
            )
        temp_sources = service.build_temp_sources(principal.id, unique_temps)
    except ReportServiceError as exc:
        raise api_error(exc.status_code, exc.code) from exc

    max_rank = max((s.classification_rank for s in system_sources), default=0)
    if max_rank >= 1:
        await record_security_audit(
            request.app.state,
            principal,
            action="report.synthesis.classified",
            target_type="report_run",
            target_id=None,
            metadata={
                "system_document_count": len(system_sources),
                "temp_file_count": len(temp_sources),
                "max_classification_rank": max_rank,
            },
            durable=True,
        )

    try:
        run = service.start_run(
            principal=principal,
            prompt=body.prompt.strip(),
            include_proposals=body.include_proposals,
            use_ai=body.use_ai,
            system_sources=system_sources,
            temp_sources=temp_sources,
        )
    except ReportServiceError as exc:
        raise api_error(exc.status_code, exc.code) from exc

    return run.to_view(include_result=False)


@router.get("/runs")
async def list_report_runs(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    runs = service.store.list_runs(principal.id)
    return {"items": [r.to_view(include_result=False) for r in runs]}


@router.get("/runs/{run_id}")
async def get_report_run(
    request: Request,
    run_id: str,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    run = service.store.get_run(run_id, principal.id)
    if run is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "REPORT_RUN_NOT_FOUND")
    return run.to_view(include_result=True)


@router.post("/runs/{run_id}/cancel")
async def cancel_report_run(
    request: Request,
    run_id: str,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    run = service.store.cancel_run(run_id, principal.id)
    if run is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "REPORT_RUN_NOT_FOUND")
    return run.to_view(include_result=False)


@router.delete("/runs/{run_id}")
async def delete_report_run(
    request: Request,
    run_id: str,
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, Any]:
    service = _service(request)
    if not service.store.delete_run(run_id, principal.id):
        raise api_error(status.HTTP_404_NOT_FOUND, "REPORT_RUN_NOT_FOUND")
    return {"deleted": True, "run_id": run_id}
