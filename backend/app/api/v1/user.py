"""User-facing API routes.

This module keeps USER and Admin permissions separate while sharing the same
backend and domain services.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field

from ...auth_acl.policy import Permission, Principal, require_permission
from ...documents.browse import (
    BrowseError,
    browse_authorized_documents,
    list_related_documents,
)
from ...schemas import AnalyzeRequest, AnalyzeResponse, QueryResponse, SearchResponse
from ...storage.lookup_visibility import lookup_revision
from ...storage.search import SearchQueryError, SearchService
from ...workflow.fixed_pipeline import FixedPipeline
from .dependencies import get_principal, no_store
from .errors import api_error
from .guards import database_pool

router = APIRouter(prefix="/api/v1", tags=["user"])


class BrowseDocumentItem(BaseModel):
    id: UUID
    document_number: str | None = None
    title: str
    doc_type: str
    issuing_body: str | None = None
    publication_date: str | None = None
    effective_from: str | None = None
    classification_level: str = "THUONG"
    classification_rank: int = 0
    category_ids: list[str] = Field(default_factory=list)
    effective_status: str = "unknown"


class BrowseDocumentsResponse(BaseModel):
    total: int
    items: list[BrowseDocumentItem]


class RelatedDocumentItem(BrowseDocumentItem):
    similarity_score: float | None = None
    relation_reason: str = ""


class RelatedDocumentsResponse(BaseModel):
    source_document_id: UUID
    items: list[RelatedDocumentItem]


def require_user(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    try:
        require_permission(principal, Permission.QUERY)
    except PermissionError as exc:
        raise api_error(status.HTTP_403_FORBIDDEN, "QUERY_REQUIRED") from exc
    return principal


def get_pipeline(request: Request) -> FixedPipeline:
    return cast(FixedPipeline, request.app.state.pipeline)


@router.post("/query/analyze", response_model=AnalyzeResponse)
async def analyze(
    request: AnalyzeRequest,
    _principal: Annotated[Principal, Depends(require_user)],
    pipeline: Annotated[FixedPipeline, Depends(get_pipeline)],
) -> AnalyzeResponse:
    return await pipeline.analyze(request)


@router.post("/query/evidence", response_model=QueryResponse, dependencies=[Depends(no_store)])
async def evidence(
    request: AnalyzeRequest,
    http_request: Request,
    principal: Annotated[Principal, Depends(require_user)],
    pipeline: Annotated[FixedPipeline, Depends(get_pipeline)],
) -> QueryResponse:
    pool = getattr(http_request.app.state, "db_pool", None)
    revision = await lookup_revision(pool) if pool is not None else None
    try:
        result = await http_request.app.state.execution.run(
            http_request, lambda: pipeline.execute(request, principal_id=UUID(principal.id)),
            principal_id=principal.id,
            timeout=http_request.app.state.settings.query_timeout_seconds,
        )
    except SearchQueryError as exc:
        code = "QUERY_TIMEOUT" if exc.code == "SEARCH_TIMEOUT" else exc.code
        raise api_error(exc.status_code, code) from exc
    except Exception as exc:
        if isinstance(exc, TimeoutError) or exc.__class__.__name__ == "QueryCanceledError":
            raise api_error(status.HTTP_504_GATEWAY_TIMEOUT, "QUERY_TIMEOUT") from exc
        raise
    if pool is not None and await lookup_revision(pool) != revision:
        raise api_error(status.HTTP_410_GONE, "RESULT_SET_EXPIRED")
    return cast(QueryResponse, result)


def _search_service(http_request: Request) -> SearchService:
    service = getattr(http_request.app.state, "search_service", None)
    if service is None:
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_NOT_CONFIGURED")
    return cast(SearchService, service)


def _search_query_error(exc: SearchQueryError) -> Exception:
    """Map a search error, including the rate-limit wait the limiter computed."""

    retry = exc.details.get("retry_after_seconds")
    headers = None
    if isinstance(retry, int) and retry > 0:
        headers = {"Retry-After": str(retry)}
    return api_error(exc.status_code, exc.code, details=exc.details, headers=headers)


async def _check_search_rate(http_request: Request, principal: Principal) -> None:
    limiter = getattr(http_request.app.state, "search_rate", None)
    if limiter is not None:
        try:
            await limiter.check(UUID(principal.id))
        except SearchQueryError as exc:
            raise _search_query_error(exc) from exc


async def _refund_search_rate(http_request: Request, principal: Principal) -> None:
    limiter = getattr(http_request.app.state, "search_rate", None)
    refund = getattr(limiter, "refund", None)
    if callable(refund):
        await refund(UUID(principal.id))


@router.get("/search", response_model=SearchResponse, dependencies=[Depends(no_store)])
async def search_documents(
    http_request: Request,
    q: Annotated[str, Query(min_length=1)],
    principal: Annotated[Principal, Depends(require_user)],
    mode: Annotated[str, Query(pattern="^(auto|phrase|keywords)$")] = "auto",
    category_id: Annotated[list[UUID] | None, Query()] = None,
    doc_type: Annotated[list[str] | None, Query()] = None,
    issuing_body: Annotated[str | None, Query(max_length=200)] = None,
    as_of_date: date | None = None,
    only_active: bool = False,
    include_expired: bool = False,
    classification_level: Annotated[list[str] | None, Query()] = None,
    group_by: Annotated[str, Query(pattern="^document$")] = "document",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    clause_page: Annotated[int, Query(ge=1)] = 1,
    clause_page_size: Annotated[int, Query(ge=1, le=50)] = 5,
) -> SearchResponse:
    del group_by
    service = _search_service(http_request)
    await _check_search_rate(http_request, principal)
    try:
        return await service.search_documents(
            principal_id=UUID(principal.id),
            raw_query=q,
            mode=mode,
            category_ids=category_id,
            doc_types=doc_type,
            issuing_body=issuing_body,
            as_of_date=as_of_date,
            only_active=only_active,
            include_expired=include_expired,
            classification_levels=classification_level,
            clearance_rank=principal.clearance_rank,
            page=page,
            page_size=page_size,
            clause_page=clause_page,
            clause_page_size=clause_page_size,
        )
    except SearchQueryError as exc:
        if exc.code == "SEARCH_BUSY":
            await _refund_search_rate(http_request, principal)
        raise _search_query_error(exc) from exc


@router.get("/search/approximate", response_model=SearchResponse, dependencies=[Depends(no_store)])
async def approximate_search(
    http_request: Request,
    q: Annotated[str, Query(min_length=1)],
    principal: Annotated[Principal, Depends(require_user)],
    mode: Annotated[str, Query(pattern="^(auto|phrase|keywords)$")] = "auto",
    category_id: Annotated[list[UUID] | None, Query()] = None,
    doc_type: Annotated[list[str] | None, Query()] = None,
    issuing_body: Annotated[str | None, Query(max_length=200)] = None,
    as_of_date: date | None = None,
    only_active: bool = False,
    include_expired: bool = False,
    classification_level: Annotated[list[str] | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    clause_page: Annotated[int, Query(ge=1)] = 1,
    clause_page_size: Annotated[int, Query(ge=1, le=50)] = 5,
) -> SearchResponse:
    service = _search_service(http_request)
    await _check_search_rate(http_request, principal)
    try:
        return await service.search_approximate(
            principal_id=UUID(principal.id),
            raw_query=q,
            mode=mode,
            category_ids=category_id,
            doc_types=doc_type,
            issuing_body=issuing_body,
            as_of_date=as_of_date,
            only_active=only_active,
            include_expired=include_expired,
            classification_levels=classification_level,
            clearance_rank=principal.clearance_rank,
            page=page,
            page_size=page_size,
            clause_page=clause_page,
            clause_page_size=clause_page_size,
        )
    except SearchQueryError as exc:
        if exc.code == "SEARCH_BUSY":
            await _refund_search_rate(http_request, principal)
        raise _search_query_error(exc) from exc


@router.get(
    "/documents/browse",
    response_model=BrowseDocumentsResponse,
    dependencies=[Depends(no_store)],
)
async def browse_documents_route(
    http_request: Request,
    principal: Annotated[Principal, Depends(require_user)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    category_id: Annotated[list[UUID] | None, Query()] = None,
    doc_type: Annotated[list[str] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_expired: bool = False,
    as_of_date: date | None = None,
) -> dict[str, object]:
    try:
        return await browse_authorized_documents(
            database_pool(http_request),
            principal,
            q=q,
            category_ids=category_id or (),
            doc_types=doc_type or (),
            limit=limit,
            offset=offset,
            include_expired=include_expired,
            as_of_date=as_of_date,
        )
    except BrowseError as exc:
        raise api_error(exc.status_code, exc.code) from exc


@router.get(
    "/documents/{document_id}/related",
    response_model=RelatedDocumentsResponse,
    dependencies=[Depends(no_store)],
)
async def related_documents_route(
    document_id: UUID,
    http_request: Request,
    principal: Annotated[Principal, Depends(require_user)],
    limit: Annotated[int, Query(ge=1, le=25)] = 12,
    include_expired: bool = False,
    as_of_date: date | None = None,
) -> dict[str, object]:
    try:
        return await list_related_documents(
            database_pool(http_request),
            principal,
            document_id,
            limit=limit,
            include_expired=include_expired,
            as_of_date=as_of_date,
        )
    except BrowseError as exc:
        raise api_error(exc.status_code, exc.code) from exc
