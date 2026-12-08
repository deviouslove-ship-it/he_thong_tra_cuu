"""API contract tests for GET /api/v1/search using an injected service."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas import (
    SearchApproximate,
    SearchClause,
    SearchDocument,
    SearchEmptyReason,
    SearchMatchType,
    SearchQueryInfo,
    SearchResponse,
    SearchTotals,
)
from app.storage.search import SearchQueryError, SearchService, SlidingWindowRateLimiter

PRINCIPAL = "00000000-0000-0000-0000-000000000001"
HEADERS = {"X-Principal-Id": PRINCIPAL, "X-Roles": "USER"}
AS_OF = date(2026, 10, 31)


def _response(query: str = "báo cáo định kỳ") -> SearchResponse:
    clause = SearchClause(
        node_id="00000000-0000-0000-0000-000000000111",
        label="Khoản 1 Điều 5",
        page=12,
        match_type=SearchMatchType.EXACT_PHRASE,
        amendment_state="active",
        amendment_as_of=AS_OF,
        quote_exact="Các bộ báo cáo định kỳ và thường xuyên.",
        snippet="Các bộ báo cáo định kỳ và thường xuyên.",
        snippet_start=0,
        highlights=[{"start": 8, "end": 40}],
        viewer_url="/api/v1/citations/ev_x/pdf?as_of_date=2026-10-31",
        source_hash="a" * 64,
    )
    document = SearchDocument(
        document_id="00000000-0000-0000-0000-000000000222",
        document_version_id="00000000-0000-0000-0000-000000000333",
        document_number="385/2026/NĐ-CP",
        title="Nghị định hư cấu",
        doc_type="decree",
        issuing_body="Bộ Tư pháp",
        official_url="https://example.test/hu-cau",
        matched_clause_count=1,
        clauses=[clause],
    )
    return SearchResponse(
        query=SearchQueryInfo(
            original=query,
            phrase=query,
            mode="phrase",
            normalization_revision="vietnamese-tone-v2",
        ),
        phrase_found=True,
        totals=SearchTotals(documents=1, clauses=1, approximate_matches_hidden=2),
        page=1,
        page_size=20,
        has_more=False,
        effectivity_snapshot_status="stale",
        results=[document],
        approximate=SearchApproximate(collapsed=True, total_clauses=2),
        empty_reason=None,
    )


class FakeSearchService:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def search_documents(self, **kwargs: object) -> SearchResponse:
        self.calls.append({"method": "documents", **kwargs})
        return _response(str(kwargs["raw_query"]))

    async def search_approximate(self, **kwargs: object) -> SearchResponse:
        self.calls.append({"method": "approximate", **kwargs})
        response = _response(str(kwargs["raw_query"]))
        response.phrase_found = False
        response.empty_reason = SearchEmptyReason.PHRASE_NOT_FOUND
        return response


class FailingSearchService:
    async def search_documents(self, **kwargs: object) -> SearchResponse:
        raise SearchQueryError("QUERY_TOO_LONG")

    async def search_approximate(self, **kwargs: object) -> SearchResponse:
        raise SearchQueryError("SEARCH_TIMEOUT", 504)


def test_search_returns_contract_and_passes_filters() -> None:
    app = create_app()
    fake = FakeSearchService()
    with TestClient(app) as client:
        app.state.search_service = fake
        response = client.get(
            "/api/v1/search",
            headers=HEADERS,
            params={
                "q": "báo cáo định kỳ",
                "mode": "phrase",
                "category_id": str(UUID(int=7)),
                "doc_type": ["decree", "circular"],
                "issuing_body": "Bộ Tư pháp",
                "as_of_date": "2026-10-31",
                "only_active": "true",
                "page": 2,
                "page_size": 10,
                "clause_page": 2,
                "clause_page_size": 3,
            },
        )
    assert response.status_code == 200
    body = response.json()
    assert body["totals"]["documents"] == 1
    assert body["results"][0]["clauses"][0]["match_type"] == "exact_phrase"
    assert body["results"][0]["clauses"][0]["highlights"][0] == {"start": 8, "end": 40}
    call = fake.calls[0]
    assert call["raw_query"] == "báo cáo định kỳ"
    assert call["mode"] == "phrase"
    assert call["category_ids"] == [UUID(int=7)]
    assert call["doc_types"] == ["decree", "circular"]
    assert call["page"] == 2
    assert call["page_size"] == 10
    assert call["clause_page"] == 2
    assert call["clause_page_size"] == 3
    assert call["only_active"] is True


def test_search_requires_authentication_and_service() -> None:
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/api/v1/search", params={"q": "x"}).status_code == 401
        response = client.get("/api/v1/search", headers=HEADERS, params={"q": "x"})
    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_NOT_CONFIGURED"


def test_search_maps_query_errors_and_timeouts() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.search_service = FailingSearchService()
        too_long = client.get("/api/v1/search", headers=HEADERS, params={"q": "x"})
        timeout = client.get("/api/v1/search/approximate", headers=HEADERS, params={"q": "x"})
    assert too_long.status_code == 422
    assert too_long.json()["code"] == "QUERY_TOO_LONG"
    assert timeout.status_code == 504
    assert timeout.json()["code"] == "SEARCH_TIMEOUT"


def test_search_rate_limit_is_enforced() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.search_service = FakeSearchService()
        app.state.search_rate = SlidingWindowRateLimiter(limit=1)
        first = client.get("/api/v1/search", headers=HEADERS, params={"q": "x"})
        second = client.get("/api/v1/search", headers=HEADERS, params={"q": "x"})
    assert first.status_code == 200
    assert second.status_code == 429
    body = second.json()
    assert body["code"] == "RATE_LIMITED"
    retry = body["details"]["retry_after_seconds"]
    assert isinstance(retry, int) and 1 <= retry <= 60
    assert int(second.headers["Retry-After"]) == retry


def test_approximate_endpoint_uses_approximate_method() -> None:
    app = create_app()
    fake = FakeSearchService()
    with TestClient(app) as client:
        app.state.search_service = fake
        response = client.get(
            "/api/v1/search/approximate", headers=HEADERS, params={"q": "báo cáo"}
        )
    assert response.status_code == 200
    assert fake.calls[0]["method"] == "approximate"


def test_page_size_validation_rejects_more_than_fifty() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.search_service = FakeSearchService()
        response = client.get(
            "/api/v1/search", headers=HEADERS, params={"q": "x", "page_size": 51}
        )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_REQUEST"


def test_real_service_maps_query_limits_to_api_codes() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.search_service = SearchService(None)
        too_long = client.get("/api/v1/search", headers=HEADERS, params={"q": "a" * 501})
        too_deep = client.get(
            "/api/v1/search",
            headers=HEADERS,
            params={"q": "báo cáo", "page": 1000, "page_size": 50},
        )
    assert too_long.status_code == 422
    assert too_long.json()["code"] == "QUERY_TOO_LONG"
    assert too_deep.status_code == 422
    assert too_deep.json()["code"] == "PAGE_TOO_DEEP"


def test_system_mode_reports_normalization_status() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.search_normalization = {
            "current_revision": "vietnamese-tone-v4",
            "total_nodes": 10,
            "stale_nodes": 2,
            "revisions": {"vietnamese-tone-v2": 2, "vietnamese-tone-v4": 8},
        }
        body = client.get("/api/v1/system/mode").json()
    assert body["search_normalization_status"] == "stale"
    assert body["search_normalization_revision"] == "vietnamese-tone-v4"
    assert body["search_normalization_stale_nodes"] == 2


def test_phrase_tier_matches_doc_number_and_search_timeout_returns_504() -> None:
    """Bug 2 & 8: phrase tier checks doc number directly; timeout surfaces as QUERY_TIMEOUT."""
    from app.storage.search import SearchQueryError
    from app.storage.search_paging import _tier_parts, number_key_sql

    cond, _node_cond, _tier, _score = _tier_parts("phrase")
    assert "document_number" in cond
    assert "lower(translate(" in number_key_sql("d.document_number")

    class TimeoutSearchService:
        async def search(self, *_args, **_kwargs):
            raise SearchQueryError("SEARCH_TIMEOUT", 504)

        async def search_documents(self, *_args, **_kwargs):
            raise SearchQueryError("SEARCH_TIMEOUT", 504)

    app = create_app()
    with TestClient(app) as client:
        app.state.search_service = TimeoutSearchService()
        res = client.get("/api/v1/search", headers=HEADERS, params={"q": "1583/QĐ-BCA-QLXNC"})
    assert res.status_code == 504
    assert res.json()["code"] in {"SEARCH_TIMEOUT", "QUERY_TIMEOUT"}


def test_all_search_sql_queries_bind_contiguous_parameters_and_valid_regex() -> None:
    """Regression: _FAST_EXACT_BASE_SQL dropped $7, crashing every comprehensive search."""
    import re

    from app.storage.search import (
        _BASE_SQL,
        _FAST_EXACT_BASE_SQL,
        _MATCHED_NUMBER_VERSIONS_SQL,
        _SELECTED_VERSIONS_SQL,
    )
    from app.storage.search_paging import (
        candidates_sql,
        document_page_sql,
        number_key_sql,
    )

    def _param_nums(sql: str) -> list[int]:
        return sorted({int(m) for m in re.findall(r"\$(\d+)", sql)})

    for kind in ("phrase", "terms", "approximate"):
        assert _param_nums(document_page_sql(_BASE_SQL, kind, 100)) == list(range(1, 18))
        assert _param_nums(candidates_sql(_BASE_SQL, kind, 100)) == list(range(1, 18))
        assert _param_nums(candidates_sql(_FAST_EXACT_BASE_SQL, kind, 100)) == list(
            range(1, 18)
        )

    assert _param_nums(_SELECTED_VERSIONS_SQL) == list(range(1, 10))
    assert _param_nums(_MATCHED_NUMBER_VERSIONS_SQL) == [1, 2]
    approx_sql = SearchService(None)._approx_count_sql()
    assert _param_nums(approx_sql) == list(range(1, 13))
    assert "/*limit*/" not in approx_sql

    # Regexes must be standard PostgreSQL ARE without lookahead or double-escaped parens.
    nk_sql = number_key_sql("d.document_number")
    assert "(?=" not in nk_sql
    assert "'^so:?([0-9])', '\\1'" in nk_sql
    assert "'\\([^)]*\\)$'" in _MATCHED_NUMBER_VERSIONS_SQL
    assert "'\\\\(" not in _MATCHED_NUMBER_VERSIONS_SQL


async def test_comprehensive_exact_passes_exact_parameter_set() -> None:
    """Strict fake DB connection ensures _exact never sends an unbound parameter."""
    import re
    from uuid import uuid4

    from app.storage.comprehensive import ComprehensiveRequest, ComprehensiveSearch
    from app.storage.search import parse_search_query

    executed: list[tuple[str, int]] = []

    class StrictConn:
        async def fetch(self, sql: str, *params: object) -> list[dict[str, object]]:
            nums = sorted({int(m) for m in re.findall(r"\$(\d+)", sql)})
            assert nums == list(range(1, len(params) + 1)), (
                f"Parameter mismatch: sql uses {nums}, got {len(params)} args"
            )
            executed.append((sql, len(params)))
            return []

    svc = SearchService(None)
    comp = ComprehensiveSearch(
        svc,
        None,
        semantic_top_n=20,
        semantic_relative_threshold=0.7,
        rerank_top_n=20,
        rerank_batch_size=10,
        result_set_ttl_seconds=300,
        concept_min_terms=3,
    )
    conn = StrictConn()
    queries = (
        ("đấu thầu", "auto"),
        ('"báo cáo định kỳ"', "phrase"),
        ("79/2024/TT-BCA", "auto"),
    )
    for raw, mode in queries:
        parsed = parse_search_query(raw, mode)
        hits, _info = await comp._exact(
            conn, parsed, ComprehensiveRequest(query=raw, mode=mode), [uuid4()], AS_OF
        )
        assert hits == []
    assert len(executed) >= 3


def test_rls_gin_search_migration_and_sql_placeholders() -> None:
    """Bug 1: search & concept SQL invoke GIN pre-filter functions with no leftover tokens."""
    from pathlib import Path

    from app.storage.comprehensive import _concept_hits_sql
    from app.storage.search import _BASE_SQL, _FAST_EXACT_BASE_SQL
    from app.storage.search_paging import candidates_sql, document_page_sql

    mig = (
        Path(__file__).resolve().parents[1]
        / "app" / "migrations" / "0024_rls_search_performance.sql"
    )
    down = mig.with_name("0024_rls_search_performance.down.sql")
    assert mig.is_file() and down.is_file()
    sql_text = mig.read_text(encoding="utf-8")
    for required in (
        "app_readable_document_ids",
        "app_search_matched_node_ids",
        "app_search_concept_node_ids",
        "document_nodes_version_approved_idx",
    ):
        assert required in sql_text

    for base in (_BASE_SQL, _FAST_EXACT_BASE_SQL):
        for kind in ("phrase", "terms", "approximate"):
            for rendered in (document_page_sql(base, kind, 100), candidates_sql(base, kind, 100)):
                assert "app_search_matched_node_ids" in rendered
                assert f"'{kind}'" in rendered
                assert "/*tier_kind*/" not in rendered
                assert "/*terms_folded*/" not in rendered
                assert "/*node_filter*/" not in rendered

    approx_sql = SearchService(None)._approx_count_sql()
    assert "app_search_matched_node_ids" in approx_sql
    assert "'approximate'" in approx_sql
    assert "/*tier_kind*/" not in approx_sql
    assert "/*terms_folded*/" not in approx_sql

    for mode in ("phrase", "terms"):
        concept_sql = _concept_hits_sql(mode)
        assert "app_search_concept_node_ids" in concept_sql
        assert f"'{mode}'" in concept_sql


