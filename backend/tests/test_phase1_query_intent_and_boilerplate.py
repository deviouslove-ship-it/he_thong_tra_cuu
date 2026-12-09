"""Unit tests for Phase 1 fixes: QueryIntent, Metadata-Split GIN search, and Nơi nhận filtering."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from app.schemas import AnswerClause, AnswerDocument, Excerpt
from app.storage.comprehensive import ComprehensiveSearch
from app.storage.query_intent import extract_query_intent
from app.storage.relevance import analyze_terms, assess, strip_distribution_footer, word_plan
from app.storage.search import SearchService, parse_search_query
from app.workflow.chat_answer import _best_excerpt, _is_form_or_boilerplate_item


# ------------------------------------------------------------------ QueryIntent
def test_intent_extracts_official_letter_from_natural_query() -> None:
    intent = extract_query_intent("Tìm các công văn liên quan Bộ xây dựng")
    assert intent.doc_types == ("official_letter",)
    assert intent.year is None
    assert intent.sort_latest is False
    assert "công văn" not in intent.cleaned_query.lower()
    terms = analyze_terms(intent.cleaned_query)
    assert terms.segments == (("bộ", "xây", "dựng"),)


def test_intent_extracts_latest_year_and_circular() -> None:
    intent = extract_query_intent("thông tư mới nhất năm 2026 của bộ xây dựng")
    assert intent.doc_types == ("circular",)
    assert intent.year == 2026
    assert intent.sort_latest is True
    terms = analyze_terms(intent.cleaned_query)
    assert terms.segments == (("bộ", "xây", "dựng"),)


def test_intent_does_not_misclassify_topical_bao_cao_question() -> None:
    intent = extract_query_intent("Chế độ báo cáo định kỳ của bộ xây dựng được quy định thế nào?")
    assert intent.doc_types == ()
    assert intent.year is None
    assert intent.sort_latest is False


def test_intent_does_not_hard_filter_referenced_doc_type() -> None:
    intent1 = extract_query_intent("Văn bản nào sửa đổi Thông tư về quản lý xây dựng?")
    intent2 = extract_query_intent("Hướng dẫn thi hành Nghị định của Chính phủ về đất đai")
    assert intent1.doc_types == ()
    assert intent2.doc_types == ()


def test_intent_explicit_list_verb_allows_generic_doc_type() -> None:
    intent = extract_query_intent("Tìm các báo cáo của Bộ Xây dựng năm 2026")
    assert intent.doc_types == ("report",)
    assert intent.year == 2026


def test_intent_skipped_when_document_number_present() -> None:
    intent = extract_query_intent(
        "Thông tư 80/2026/TT-BXD quy định gì?", has_document_number=True
    )
    assert intent.doc_types == ()
    assert intent.year is None


# ------------------------------------------------------------------ Boilerplate & Nơi nhận
def test_strip_distribution_footer_removes_noi_nhan_preserving_prefix_offsets() -> None:
    qd127_tail = (
        "2. Chánh Văn phòng UBND tỉnh, Thủ trưởng các sở, ban, ngành và các tổ chức, "
        "cá nhân có liên quan chịu trách nhiệm thi hành Quyết định này./.\n"
        "Nơi nhận:\n- Văn phòng Chính phủ;\n- Vụ Pháp chế - Bộ Xây dựng;\n"
        "- Cục Kiểm tra VB và Tổ chức thi hành PL - Bộ Tư pháp;"
    )
    stripped = strip_distribution_footer(qd127_tail)
    assert qd127_tail.startswith(stripped)
    assert "Nơi nhận" not in stripped
    assert "Bộ Xây dựng" not in stripped

    terms = analyze_terms("liên quan Bộ xây dựng")
    plan = word_plan(terms, {unit.tokens: 2.0 for unit in terms.units})
    found = assess(
        terms,
        plan,
        text=qd127_tail,
        headings=["Điều 5. Điều khoản thi hành"],
        title="Quy định về cải tạo, chỉnh trang đô thị trên địa bàn tỉnh Đắk Lắk",
    )
    assert found.tier == "weak"
    assert found.score == 0.0
    assert "Nơi nhận" not in qd127_tail[found.excerpt_start : found.excerpt_end]


def test_chat_answer_rejects_noi_nhan_and_picks_substantive_clause() -> None:
    noisy_item = {
        "node_type": "clause",
        "label": "Điều 5 khoản 2",
        "path": "000041:muc:6/dieu:5/khoan:2",
        "quote_exact": (
            "cá nhân có liên quan chịu trách nhiệm thi hành Quyết định này./. "
            "Nơi nhận: - Văn phòng Chính phủ; - Vụ Pháp chế - Bộ Xây dựng;"
        ),
    }
    assert _is_form_or_boilerplate_item(noisy_item) is True

    doc = AnswerDocument(
        document_id=uuid4(),
        document_version_id=uuid4(),
        doc_type="circular",
        doc_type_label="Thông tư",
        document_number="80/2026/TT-BXD",
        title="Quy định chế độ báo cáo định kỳ của Bộ Xây dựng",
        viewer_url="/v/1",
        original_url="/o/1",
        role="direct",
        clauses=[
            AnswerClause(
                evidence_id="ev_footer",
                node_id=uuid4(),
                label="Điều 20 khoản 2",
                heading="Tổ chức thực hiện",
                tier="direct",
                match="terms",
                excerpt=Excerpt(
                    start=0,
                    end=110,
                    text=(
                        "Các cơ quan có liên quan chịu trách nhiệm thi hành Thông tư này./. "
                        "Nơi nhận: - Bộ Xây dựng; - Công báo;"
                    ),
                ),
            ),
            AnswerClause(
                evidence_id="ev_body",
                node_id=uuid4(),
                label="Điều 4",
                heading="Nội dung chế độ báo cáo định kỳ",
                tier="direct",
                match="terms",
                excerpt=Excerpt(
                    start=0,
                    end=118,
                    text=(
                        "Chế độ báo cáo định kỳ gồm 12 thành phần, tần suất hằng năm "
                        "và hạn gửi ngày 15/12."
                    ),
                ),
            ),
        ],
    )
    best = _best_excerpt(
        doc,
        question="Chế độ báo cáo định kỳ của Bộ Xây dựng được quy định thế nào?",
        phrases=["chế độ báo cáo định kỳ", "bộ xây dựng"],
    )
    assert "12 thành phần" in best
    assert "Nơi nhận" not in best


# ------------------------------------------------------------------ Metadata-Split GIN search
class _FakeConn:
    def __init__(
        self,
        meta_rows: list[dict[str, Any]],
        node_rows: list[dict[str, Any]],
        *,
        timeout_on_nodes: bool = False,
    ) -> None:
        self.meta_rows = meta_rows
        self.node_rows = node_rows
        self.timeout_on_nodes = timeout_on_nodes
        self.executed: list[str] = []
        self.node_queries: list[tuple[str, tuple[Any, ...]]] = []

    @asynccontextmanager
    async def transaction(self) -> Any:
        yield

    async def execute(self, sql: str, *args: Any) -> None:
        self.executed.append(sql)

    async def fetch(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        if "FROM document_versions dv" in sql and "document_nodes" not in sql:
            return self.meta_rows
        self.node_queries.append((sql, args))
        if self.timeout_on_nodes:
            raise TimeoutError("simulated metadata timeout")
        return self.node_rows


class _FakeSearch(SearchService):
    def __init__(self) -> None:
        super().__init__(None)

    async def _fetch_rows(self, connection: Any, sql: str, params: tuple[Any, ...]) -> list[Any]:
        return list(await connection.fetch(sql, *params))


def test_metadata_exact_hits_uses_gin_and_excludes_single_word_bo_matches() -> None:
    bxd_vid, bxd_did = uuid4(), uuid4()
    bca_vid, bca_did = uuid4(), uuid4()
    node_id = uuid4()
    conn = _FakeConn(
        meta_rows=[
            {
                "version_id": bca_vid,
                "document_id": bca_did,
                "title": "Quy định về công tác phòng cháy chữa cháy",
                "document_number": "17/2021/TT-BCA",
                "issuing_body": "Bộ Công an",
                "publication_date": date(2021, 5, 1),
                "original_file_sha256": "a" * 64,
            },
            {
                "version_id": bxd_vid,
                "document_id": bxd_did,
                "title": "Quy định chế độ báo cáo định kỳ thuộc phạm vi quản lý của Bộ Xây dựng",
                "document_number": "80/2026/TT-BXD",
                "issuing_body": "Bộ Xây dựng",
                "publication_date": date(2026, 10, 30),
                "original_file_sha256": "b" * 64,
            },
        ],
        node_rows=[{"node_id": node_id, "document_id": bxd_did}],
    )
    comp = ComprehensiveSearch(
        _FakeSearch(),
        runtime=None,
        semantic_top_n=20,
        semantic_relative_threshold=0.7,
        rerank_top_n=10,
        rerank_batch_size=5,
        result_set_ttl_seconds=60,
        concept_min_terms=2,
        statement_timeout_ms=8000,
    )
    parsed = parse_search_query("Chế độ báo cáo định kỳ của Bộ Xây dựng được quy định thế nào?")
    hits, structural = asyncio.run(
        comp._metadata_exact_hits(conn, parsed, [bca_vid, bxd_vid], limit=50)
    )
    assert hits == [(str(node_id), str(bxd_did))]
    assert str(node_id) in structural
    # Must set a bounded local statement_timeout and restore afterward.
    assert any("SET LOCAL statement_timeout = 2000" in sql for sql in conn.executed)
    assert any("SET LOCAL statement_timeout = 8000" in sql for sql in conn.executed)
    # Must NEVER compute to_tsvector(concat_ws(...)) per row.
    for sql, args in conn.node_queries:
        assert "to_tsvector(" not in sql.lower()
        assert "translate(" not in sql.lower()
        # Bộ Công an must NOT be included just because of the single word "bộ".
        version_arg = args[0]
        assert isinstance(version_arg, list)
        assert bca_vid not in version_arg
        assert bxd_vid in version_arg


def test_metadata_exact_hits_uses_gin_for_remaining_content_tokens() -> None:
    bxd_vid, bxd_did = uuid4(), uuid4()
    node_id = uuid4()
    conn = _FakeConn(
        meta_rows=[
            {
                "version_id": bxd_vid,
                "document_id": bxd_did,
                "title": "Quy định chung về quản lý đầu tư",
                "document_number": "99/2026/TT-BXD",
                "issuing_body": "Bộ Xây dựng",
                "publication_date": date(2026, 11, 1),
                "original_file_sha256": "c" * 64,
            }
        ],
        node_rows=[{"node_id": node_id, "document_id": bxd_did}],
    )
    comp = ComprehensiveSearch(
        _FakeSearch(),
        runtime=None,
        semantic_top_n=20,
        semantic_relative_threshold=0.7,
        rerank_top_n=10,
        rerank_batch_size=5,
        result_set_ttl_seconds=60,
        concept_min_terms=2,
        statement_timeout_ms=8000,
    )
    parsed = parse_search_query("báo cáo định kỳ Bộ Xây dựng")
    hits, structural = asyncio.run(comp._metadata_exact_hits(conn, parsed, [bxd_vid], limit=50))
    assert hits == [(str(node_id), str(bxd_did))]
    assert structural == set()
    assert len(conn.node_queries) == 1
    sql, args = conn.node_queries[0]
    assert "n.tsv_indexed @@ plainto_tsquery" in sql
    assert "n.tsv_folded @@ plainto_tsquery" in sql
    assert "to_tsvector(" not in sql.lower()
    # Remaining terms should exclude "Bộ Xây dựng" already covered by issuing_body.
    assert "báo cáo định kỳ" in str(args[1]).lower()
    assert "xây" not in str(args[2]).lower()


def test_metadata_exact_hits_gracefully_skips_on_timeout() -> None:
    bxd_vid: UUID = uuid4()
    bxd_did: UUID = uuid4()
    conn = _FakeConn(
        meta_rows=[
            {
                "version_id": bxd_vid,
                "document_id": bxd_did,
                "title": "Quy định chung",
                "document_number": "80/2026/TT-BXD",
                "issuing_body": "Bộ Xây dựng",
                "publication_date": date(2026, 10, 30),
                "original_file_sha256": "d" * 64,
            }
        ],
        node_rows=[],
        timeout_on_nodes=True,
    )
    comp = ComprehensiveSearch(
        _FakeSearch(),
        runtime=None,
        semantic_top_n=20,
        semantic_relative_threshold=0.7,
        rerank_top_n=10,
        rerank_batch_size=5,
        result_set_ttl_seconds=60,
        concept_min_terms=2,
        statement_timeout_ms=8000,
    )
    parsed = parse_search_query("báo cáo định kỳ Bộ Xây dựng")
    hits, structural = asyncio.run(comp._metadata_exact_hits(conn, parsed, [bxd_vid], limit=50))
    assert hits == []
    assert structural == set()
