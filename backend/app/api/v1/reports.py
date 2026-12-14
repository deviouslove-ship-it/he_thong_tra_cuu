"""API routes for Report Synthesis over system corpus + RAM-only personal temp files."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field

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
    limit: int = Field(default=MAX_REPORT_SOURCES, ge=1, le=MAX_REPORT_SOURCES)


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


@router.post("/temp-files", status_code=status.HTTP_201_CREATED)
async def upload_temp_files(
    request: Request,
    principal: Annotated[Principal, Depends(require_user)],
    files: Annotated[list[UploadFile], File(...)],
) -> dict[str, Any]:
    """Upload one or more personal files to the user's isolated RAM-only report workspace."""
    service = _service(request)
    if not files:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_NO_SOURCES")
    if len(files) > MAX_REPORT_SOURCES:
        raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_TOO_MANY_TEMP_FILES")

    uploaded: list[dict[str, Any]] = []
    for item in files:
        content = await item.read(MAX_TEMP_FILE_BYTES + 1)
        if len(content) > MAX_TEMP_FILE_BYTES:
            raise api_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "REPORT_FILE_TOO_LARGE")
        try:
            extracted = extract_temp_upload(item.filename or "tep-tam", content)
            record = service.store.add_temp_file(principal.id, extracted)
        except ValueError as exc:
            _raise_extract_error(exc)
        uploaded.append(record.to_summary())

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
    """Find up to 20 matching authorized system documents so the user can review & tick them."""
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
        return await service.discover_sources(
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
