"""Unit tests for Vietnamese diacritics guard, conflict noise filters, topic filter, and browse."""

from __future__ import annotations

import json
import os
from datetime import date
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import pytest

from app.analysis.signals import NodeRecord
from app.auth_acl.policy import Principal
from app.comparison.summarize import _ai_summary
from app.conflicts.ai_screen import _build_messages, screen_conflict_finding
from app.conflicts.detector import (
    CandidatePair,
    ConflictCandidateFinding,
    DocumentNodesInput,
    detect_conflict_candidates,
    filter_nodes_by_topic,
    filter_normative_nodes,
    generate_candidate_pairs,
)
from app.documents.browse import (
    BrowseError,
    _average_vectors,
    _parse_vector_text,
    _score_title_similarity,
    browse_authorized_documents,
    list_related_documents,
)
from app.migrations.runner import apply_migrations
from app.schemas import AmendmentStatus
from app.synthesis.checks import has_valid_vietnamese_diacritics


class _FakeRelationRuntime:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def generate(self, *_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(content=json.dumps(self._payload, ensure_ascii=False))


def test_vietnamese_diacritics_guard_rejects_unaccented_text() -> None:
    assert has_valid_vietnamese_diacritics(
        "Hai văn bản quy định khác nhau về thời hạn giải quyết hồ sơ hành chính."
    )
    assert not has_valid_vietnamese_diacritics(
        "Hai van ban quy dinh khac nhau ve thoi han giai quyet ho so hanh chinh."
    )
    assert has_valid_vietnamese_diacritics("10 ngày vs 15 ngày")
    assert has_valid_vietnamese_diacritics("OK")


def test_vbhn_preambles_and_enforcement_boilerplate_produce_zero_false_overlap() -> None:
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="02/VBHN-BCA",
        document_title=(
            "Quy định hình thức xử phạt trục xuất, biện pháp tạm giữ người, áp giải người "
            "vi phạm theo thủ tục hành chính và quản lý người nước ngoài"
        ),
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="paragraph",
                path="000001:preamble",
                text_original=(
                    "Nghị định số 112/2013/NĐ-CP ngày 02 tháng 10 năm 2013 của Chính phủ quy định "
                    "hình thức xử phạt trục xuất, có hiệu lực kể từ ngày 17 tháng 11 năm 2013, "
                    "được sửa đổi, bổ sung bởi Nghị định số 17/2016/NĐ-CP."
                ),
            ),
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000002:dieu:30",
                text_original=(
                    "Các Bộ trưởng, Thủ trưởng cơ quan ngang bộ, Chủ tịch Ủy ban nhân dân "
                    "các tỉnh, thành phố chịu trách nhiệm thi hành Nghị định này."
                ),
            ),
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="05/VBHN-BCA",
        document_title="Quy định việc áp dụng biện pháp xử lý hành chính đưa vào trường giáo dưỡng",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="paragraph",
                path="000001:preamble",
                text_original=(
                    "Nghị định số 142/2003/NĐ-CP ngày 24 tháng 11 năm 2003 của Chính phủ quy định "
                    "việc áp dụng biện pháp xử lý hành chính đưa vào trường giáo dưỡng "
                    "có hiệu lực kể từ ngày 12 tháng 12 năm 2003."
                ),
            ),
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000002:dieu:25",
                text_original=(
                    "Các Bộ trưởng, Thủ trưởng cơ quan ngang bộ, Chủ tịch Ủy ban nhân dân "
                    "các tỉnh, thành phố chịu trách nhiệm thi hành Nghị định này."
                ),
            ),
            NodeRecord(
                node_id=uuid4(),
                node_type="paragraph",
                path="000000:header",
                text_original=(
                    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n"
                    "NGHỊ ĐỊNH\nQuy định việc áp dụng biện pháp xử lý hành chính"
                ),
            ),
            NodeRecord(
                node_id=uuid4(),
                node_type="article",
                path="000044:dieu:44",
                text_original="Điều 44. Trách nhiệm của Bộ Công an",
            ),
        ],
    )

    scoped = filter_normative_nodes([doc_a, doc_b])
    assert scoped == []
    assert detect_conflict_candidates(scoped) == []


def test_authority_divergence_explanation_uses_accented_vietnamese() -> None:
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="10/2024/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original=(
                    "Bộ Công an có thẩm quyền cấp giấy chứng nhận đủ điều kiện an ninh trật tự "
                    "đối với cơ sở kinh doanh dịch vụ lưu trú."
                ),
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="20/2024/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:6",
                text_original=(
                    "Ủy ban nhân dân cấp tỉnh có thẩm quyền cấp giấy chứng nhận đủ điều kiện "
                    "an ninh trật tự đối với cơ sở kinh doanh dịch vụ lưu trú."
                ),
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )

    scoped = filter_normative_nodes([doc_a, doc_b])
    findings = detect_conflict_candidates(scoped)
    assert len(findings) == 1
    finding = findings[0]
    assert "authority_divergence" in finding.signals_json["signals"]
    assert "Bộ Công an" in finding.explanation
    assert "Ủy ban nhân dân cấp tỉnh" in finding.explanation
    assert "bo cong an" not in finding.explanation
    assert "uy ban nhan dan" not in finding.explanation


def test_filter_nodes_by_topic_focuses_on_matching_clauses() -> None:
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="02/VBHN-BCA",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:4",
                text_original=(
                    "Thời hạn lập hồ sơ đề nghị áp dụng hình thức xử phạt trục xuất đối với "
                    "người nước ngoài vi phạm là 05 ngày làm việc."
                ),
            ),
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000002:dieu:20",
                text_original=(
                    "Kinh phí mua sắm trang thiết bị văn phòng phẩm được bố trí từ ngân sách."
                ),
            ),
        ],
    )
    scoped = filter_normative_nodes([doc_a])
    focused = filter_nodes_by_topic(scoped, "trục xuất người nước ngoài")
    assert len(focused) == 1
    assert "trục xuất" in focused[0].node.text_original


@pytest.mark.asyncio
async def test_ai_screen_includes_document_titles_and_rejects_unaccented_output() -> None:
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="02/VBHN-BCA",
        document_title="Quy định hình thức xử phạt trục xuất người nước ngoài",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original="Thời hạn xử lý hồ sơ trục xuất người nước ngoài là 05 ngày.",
                taxonomy_codes=("thoi_han",),
            )
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="05/VBHN-BCA",
        document_title="Quy định áp dụng biện pháp đưa vào trường giáo dưỡng",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original="Thời hạn xử lý hồ sơ trục xuất người nước ngoài là 10 ngày.",
                taxonomy_codes=("thoi_han",),
            )
        ],
    )
    scoped = filter_normative_nodes([doc_a, doc_b])
    pairs = generate_candidate_pairs(scoped)
    assert len(pairs) == 1
    pair: CandidatePair = pairs[0]
    finding = ConflictCandidateFinding(
        document_a_id=pair.node_a.document_id,
        document_b_id=pair.node_b.document_id,
        node_a_id=pair.node_a.node.primary_node_id,
        node_b_id=pair.node_b.node.primary_node_id,
        finding_type="overlap",
        severity="medium",
        similarity_score=0.90,
        shared_labels=("thoi_han",),
        signals_json={"signals": ["scope_overlap_without_link"]},
        explanation="Trùng lặp tiềm ẩn.",
    )

    messages, _evidence = _build_messages(finding, pair.node_a, pair.node_b)
    assert "trục xuất người nước ngoài" in messages[1]["content"]
    assert "trường giáo dưỡng" in messages[1]["content"]

    unaccented_runtime = _FakeRelationRuntime(
        {
            "classification": "contradiction",
            "confidence": 0.9,
            "summary_vi": "Hai van ban quy dinh khac nhau ve thoi han xu ly ho so nay.",
            "quote_a": pair.node_a.node.text_original,
            "quote_b": pair.node_b.node.text_original,
        }
    )
    res_unaccented = await screen_conflict_finding(
        finding,
        pair.node_a,
        pair.node_b,
        runtime=unaccented_runtime,
        pool=None,
        principal_id=uuid4(),
        relation_ready=True,
    )
    assert res_unaccented.fallback_reason == "unaccented_ai_output"
    assert res_unaccented.detection_method == "rule"

    unrelated_runtime = _FakeRelationRuntime(
        {
            "classification": "unrelated",
            "confidence": 0.88,
            "summary_vi": (
                "Hai văn bản điều chỉnh hai lĩnh vực hoàn toàn khác nhau, không mâu thuẫn."
            ),
            "quote_a": pair.node_a.node.text_original,
            "quote_b": pair.node_b.node.text_original,
        }
    )
    res_unrelated = await screen_conflict_finding(
        finding,
        pair.node_a,
        pair.node_b,
        runtime=unrelated_runtime,
        pool=None,
        principal_id=uuid4(),
        relation_ready=True,
    )
    assert res_unrelated.dropped is True


@pytest.mark.asyncio
async def test_comparison_summarize_rejects_unaccented_ai_output() -> None:
    node_l = uuid4()
    node_r = uuid4()
    top = [
        {
            "item_key": "item_0001",
            "change_kind": "modified",
            "impact_level": "high",
            "signals": {"impact_level": "high"},
            "left": {
                "node_id": str(node_l),
                "citation_label": "Điều 5",
                "structural_key": "dieu:5",
                "text_original": "Thời hạn giải quyết hồ sơ là 10 ngày làm việc.",
            },
            "right": {
                "node_id": str(node_r),
                "citation_label": "Điều 5",
                "structural_key": "dieu:5",
                "text_original": "Thời hạn giải quyết hồ sơ là 15 ngày làm việc.",
            },
            "amendment_link": None,
        }
    ]
    comparison = {
        "left_doc": {"document_number": "10/2024/NĐ-CP"},
        "right_doc": {"document_number": "10/2024/NĐ-CP"},
    }
    base = {
        "comparison_id": str(uuid4()),
        "deterministic_highlights": ["Điều 5: 10 ngày -> 15 ngày"],
        "disclaimer": "Gợi ý tự động",
    }

    class _FakeRuntime:
        async def generate(self, *_args: Any, **_kwargs: Any) -> Any:
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "executive_summary": (
                            "Thoi han giai quyet ho so thay doi tu 10 ngay sang 15 ngay."
                        ),
                        "key_changes": [
                            {
                                "point": "Dieu 5 tang thoi han tu 10 ngay len 15 ngay.",
                                "item_keys": ["item_0001"],
                                "evidence_ids": ["e1"],
                            }
                        ],
                    }
                )
            )

    summary = await _ai_summary(
        base,
        _FakeRuntime(),  # type: ignore[arg-type]
        uuid4(),
        [uuid4()],
        top,
        comparison,
    )
    assert summary["mode_used"] == "deterministic_fallback"
    assert summary["reason"] == "ai_output_rejected"


@pytest.mark.asyncio
async def test_browse_helpers_and_permission_guards() -> None:
    assert _parse_vector_text("[0.5, 1.5]") == [0.5, 1.5]
    assert _average_vectors([[1.0, 2.0], [3.0, 4.0]]) == [2.0, 3.0]
    assert _score_title_similarity({"truc", "xuat"}, {"truc", "xuat", "nuoc"}) > 0.5

    no_query_principal = Principal(
        id=str(uuid4()),
        roles=frozenset(),
        clearance_rank=0,
    )
    with pytest.raises(BrowseError) as exc_browse:
        await browse_authorized_documents(None, no_query_principal)
    assert exc_browse.value.code == "QUERY_REQUIRED"

    with pytest.raises(BrowseError) as exc_rel:
        await list_related_documents(None, no_query_principal, uuid4())
    assert exc_rel.value.code == "QUERY_REQUIRED"


@pytest.mark.asyncio
async def test_delete_and_cleanup_conflict_runs_permission_guards() -> None:
    from app.conflicts.store import (
        ConflictStoreError,
        cleanup_conflict_runs,
        delete_conflict_run,
    )

    no_query_principal = Principal(
        id=str(uuid4()),
        roles=frozenset(),
        clearance_rank=0,
    )
    with pytest.raises(ConflictStoreError) as exc_del:
        await delete_conflict_run(None, no_query_principal, uuid4())
    assert exc_del.value.code == "QUERY_REQUIRED"

    with pytest.raises(ConflictStoreError) as exc_clean:
        await cleanup_conflict_runs(None, no_query_principal)
    assert exc_clean.value.code == "QUERY_REQUIRED"


async def test_browse_dates_come_from_newest_approved_version() -> None:
    """L05: lists read publication/effective dates from document_versions (not documents).

    Also covers a retired newer version (must be ignored) and that
    ``list_related_documents`` runs against the same schema.
    """

    dsn = os.getenv("EVIDENCE_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Disposable PostgreSQL not configured")
    schema = "test_browse_" + uuid4().hex
    connection = await asyncpg.connect(dsn)
    pool: asyncpg.Pool | None = None
    try:
        await connection.execute(f'CREATE SCHEMA "{schema}"')
        await connection.execute(f'SET search_path TO "{schema}", public')
        await apply_migrations(connection)

        user_id = uuid4()
        category = uuid4()
        await connection.execute(
            "INSERT INTO users (id, username, display_name) VALUES ($1, 'brw', 'Browse')",
            user_id,
        )
        await connection.execute(
            "INSERT INTO categories (id, name, code) VALUES ($1, 'Danh mục', 'dm')",
            category,
        )
        await connection.execute(
            "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)",
            category,
            user_id,
        )
        source_doc = uuid4()
        other_doc = uuid4()
        for doc_id, number, title in (
            (source_doc, "01/2024/NĐ-CP", "Nghị định nguồn"),
            (other_doc, "02/2024/NĐ-CP", "Nghị định khác"),
        ):
            await connection.execute(
                "INSERT INTO documents (id, doc_type, title, document_number) "
                "VALUES ($1, 'decree', $2, $3)",
                doc_id,
                title,
                number,
            )
            await connection.execute(
                "INSERT INTO document_categories (document_id, category_id) VALUES ($1, $2)",
                doc_id,
                category,
            )

        async def _version(
            doc_id: UUID,
            number: int,
            publication: date | None,
            effective: date | None,
            *,
            retired: bool = False,
        ) -> None:
            await connection.execute(
                """INSERT INTO document_versions (
                       id, document_id, version_number, publication_date, effective_from,
                       valid_from, original_file_path, original_file_sha256,
                       original_filename, review_status, retired_at)
                   VALUES ($1, $2, $3, $4, $5, '2019-01-01', 'fixture.pdf', $6,
                           'fixture.pdf', 'approved', $7)""",
                uuid4(),
                doc_id,
                number,
                publication,
                effective,
                uuid4().hex + uuid4().hex,
                None if not retired else date(2023, 1, 1),
            )

        await _version(source_doc, 1, date(2020, 1, 1), date(2020, 2, 1))
        await _version(other_doc, 1, date(2020, 1, 1), date(2020, 2, 1))
        await _version(other_doc, 2, date(2021, 3, 3), date(2021, 4, 4))
        # The newest version is retired: it must not drive the displayed dates.
        await _version(other_doc, 3, date(2022, 5, 5), date(2022, 6, 6), retired=True)

        pool = await asyncpg.create_pool(
            dsn,
            min_size=1,
            max_size=2,
            server_settings={"search_path": f"{schema},public"},
        )
        principal = Principal(id=str(user_id), roles=frozenset({"USER"}))

        listed = await browse_authorized_documents(pool, principal)
        by_number = {item["document_number"]: item for item in listed["items"]}
        assert by_number["02/2024/NĐ-CP"]["publication_date"] == "2021-03-03"
        assert by_number["02/2024/NĐ-CP"]["effective_from"] == "2021-04-04"

        related = await list_related_documents(pool, principal, source_doc)
        assert related["source_document_id"] == str(source_doc)
        related_by_number = {item["document_number"]: item for item in related["items"]}
        assert related_by_number["02/2024/NĐ-CP"]["publication_date"] == "2021-03-03"
    finally:
        if pool is not None:
            await pool.close()
        await connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await connection.close()


# --------------------------------------------------------------- LỖI 12 regression


def test_recipient_block_agencies_are_not_authority_subjects() -> None:
    """LỖI 12: the "Nơi nhận:" block must not produce an authority-divergence finding.

    Two Giao thông decrees that assign the same task to two different authorities are a
    real divergence, but the receiving agencies listed at the end of each clause are
    addressees, not the subject of the rule, and must not be compared.
    """

    text_a = (
        "Khoản 3. Trách nhiệm quản lý nhà nước về hoạt động vận tải\n"
        "Bộ Giao thông vận tải có thẩm quyền cấp giấy phép kinh doanh vận tải bằng xe ô tô.\n"
        "Nơi nhận:\n- Bộ Tư pháp;\n- Bộ Công an;\n"
        "- Ủy ban nhân dân các tỉnh, thành phố trực thuộc Trung ương."
    )
    text_b = (
        "Khoản 2. Trách nhiệm quản lý nhà nước về hoạt động vận tải\n"
        "Sở Giao thông vận tải có thẩm quyền cấp giấy phép kinh doanh vận tải bằng xe ô tô.\n"
        "Nơi nhận:\n- Bộ Kế hoạch và Đầu tư;\n- Bộ Nông nghiệp và Phát triển nông thôn."
    )
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="82/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000004:dieu:4/khoan:3",
                text_original=text_a,
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="83/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000009:dieu:9/khoan:2",
                text_original=text_b,
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )

    scoped = filter_normative_nodes([doc_a, doc_b])
    assert len(scoped) == 2
    # The real clause bodies still diverge (Bộ vs Sở) and must stay detectable.
    findings = detect_conflict_candidates(scoped)
    assert len(findings) == 1
    explanation = findings[0].explanation
    # No agency that appears only in a "Nơi nhận:" block may be cited.
    for recipient_only in (
        "Bộ Tư pháp",
        "Bộ Công an",
        "Bộ Kế hoạch và Đầu tư",
        "Bộ Nông nghiệp và Phát triển nông thôn",
    ):
        assert recipient_only not in explanation
    assert "Bộ Giao thông vận tải" in explanation
    assert "Sở Giao thông vận tải" in explanation


def test_strip_recipient_block_keeps_the_normative_body() -> None:
    from app.conflicts.detector import _strip_recipient_block

    text = (
        "Bộ Công an cấp giấy chứng nhận.\n"
        "Nơi nhận:\n- Bộ Tư pháp;\n- Ủy ban nhân dân tỉnh."
    )
    stripped = _strip_recipient_block(text)
    assert "Bộ Công an cấp giấy chứng nhận." in stripped
    assert "Bộ Tư pháp" not in stripped
    # Text without a recipient block is returned unchanged.
    plain = "Bộ Công an cấp giấy chứng nhận đủ điều kiện."
    assert _strip_recipient_block(plain) == plain


def test_recipient_block_only_variant_does_not_create_divergence() -> None:
    """LỖI 12: identical clauses with different addressee lists are not a conflict.

    The plain-text overlap the engine may still report for two identical clauses is
    outside this bug; what must not happen is an authority contradiction built on the
    "Nơi nhận:" agencies alone.
    """

    body = "Bộ Công an có thẩm quyền cấp giấy chứng nhận đủ điều kiện an ninh trật tự."
    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="10/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original=f"{body}\nNơi nhận:\n- Bộ Tư pháp;\n- Bộ Tài chính.",
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="11/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original=f"{body}\nNơi nhận:\n- Bộ Kế hoạch và Đầu tư.",
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )

    scoped = filter_normative_nodes([doc_a, doc_b])
    findings = detect_conflict_candidates(scoped)
    assert all(
        "authority_divergence" not in finding.signals_json["signals"]
        for finding in findings
    )
    assert all("khác cơ quan có thẩm quyền" not in finding.explanation for finding in findings)


# --------------------------------------------------------------- LỖI 11 regression


def test_empty_scan_reason_explains_zero_pairs() -> None:
    """LỖI 11: a run with 0 compared pairs must say why, not read as "no conflict"."""

    from app.conflicts.worker import _empty_scan_reason

    # Pairs were compared: nothing to explain.
    assert _empty_scan_reason({"documents_in_scope": 3}, pairs_evaluated=7) is None
    # Only one usable document in scope.
    single = _empty_scan_reason({"documents_in_scope": 1}, pairs_evaluated=0)
    assert single and "tối thiểu 2 văn bản" in single
    # Every document was inactive and "Bao gồm hết hiệu lực" was off.
    inactive = _empty_scan_reason(
        {
            "documents_in_scope": 5,
            "documents_excluded_inactive": 5,
            "normative_nodes_scanned": 0,
            "include_expired": False,
        },
        pairs_evaluated=0,
    )
    assert inactive and "hiệu lực" in inactive
    assert "Bao gồm văn bản đã hết hiệu lực / bị thay thế" in inactive
    # Nodes exist but nothing cleared the pairing thresholds: must not claim a clean bill.
    no_pairs = _empty_scan_reason(
        {
            "documents_in_scope": 5,
            "normative_nodes_scanned": 12,
            "include_expired": True,
        },
        pairs_evaluated=0,
    )
    assert no_pairs and "12 điều khoản" in no_pairs
    assert "không đồng nghĩa" in no_pairs
    # A topic filter that matched no clause names the topic.
    topic = _empty_scan_reason(
        {
            "documents_in_scope": 5,
            "normative_nodes_scanned": 0,
            "topic_query": "lương tối thiểu",
        },
        pairs_evaluated=0,
    )
    assert topic and "lương tối thiểu" in topic


def test_scope_diagnostics_counts_each_filter() -> None:
    from app.conflicts.worker import _scope_diagnostics

    doc_active = DocumentNodesInput(
        document_id=uuid4(),
        document_number="01/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:1",
                text_original="Thời hạn giải quyết hồ sơ là 10 ngày làm việc.",
            )
        ],
    )
    doc_repealed = DocumentNodesInput(
        document_id=uuid4(),
        document_number="02/2026/NĐ-CP",
        effective_status_at_date=AmendmentStatus.REPEALED,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:1",
                text_original="Thời hạn giải quyết hồ sơ là 20 ngày làm việc.",
            )
        ],
    )
    scoped = filter_normative_nodes([doc_active, doc_repealed])
    diagnostics = _scope_diagnostics(
        [doc_active, doc_repealed],
        scoped,
        len(scoped),
        include_expired=False,
        topic_query="",
        taxonomy_filter=set(),
    )
    assert diagnostics["documents_in_scope"] == 2
    assert diagnostics["documents_excluded_inactive"] == 1
    assert diagnostics["normative_nodes_scanned"] == len(scoped)


def test_subordinate_agency_inline_recipient_and_doc_amendment_link_regressions() -> None:
    """Bug 6 regressions: Cục Xe-Máy equivalence, Nơi nhận, doc-level repeal, annex label."""
    from app.conflicts.detector import (
        ApprovedNodeAmendment,
        classify_candidate_pair,
        generate_candidate_pairs,
    )
    from app.conflicts.store import _format_structural_path_vi

    assert _format_structural_path_vi("000326:phuluc:I") == "Phụ lục I"

    doc_a = DocumentNodesInput(
        document_id=uuid4(),
        document_number="10/2025/TT-BQP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original=(
                    "Cục Xe-Máy / Bộ Quốc phòng thực hiện cấp giấy chứng nhận kiểm định an toàn "
                    "kỹ thuật phương tiện quân sự trong 05 ngày làm việc."
                ),
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )
    doc_b = DocumentNodesInput(
        document_id=uuid4(),
        document_number="11/2025/TT-BQP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="clause",
                path="000001:dieu:5",
                text_original=(
                    "Cục Xe-Máy thuộc Bộ Quốc phòng thực hiện cấp giấy chứng nhận kiểm định "
                    "an toàn kỹ thuật phương tiện quân sự trong 05 ngày làm việc. "
                    "Nơi nhận: - Bộ Tư pháp; - Lưu: VT."
                ),
                taxonomy_codes=("tham_quyen_trach_nhiem",),
            )
        ],
    )
    scoped = filter_normative_nodes([doc_a, doc_b])
    findings = detect_conflict_candidates(scoped)
    assert all(
        "authority_divergence" not in f.signals_json.get("signals", [])
        for f in findings
    )

    # Document-level repeal suppresses overlap (draft) or yields superseded_already (approved).
    pair = generate_candidate_pairs(scoped)[0]
    draft_am = ApprovedNodeAmendment(
        source_document_id=doc_a.document_id,
        target_document_id=doc_b.document_id,
        source_node_id=uuid4(),
        target_node_id=None,
        target_path=None,
        action="repeal",
        approved=False,
    )
    assert classify_candidate_pair(pair, approved_amendments=[draft_am]) is None

    approved_am = ApprovedNodeAmendment(
        source_document_id=doc_a.document_id,
        target_document_id=doc_b.document_id,
        source_node_id=uuid4(),
        target_node_id=None,
        target_path=None,
        action="repeal",
        approved=True,
    )
    approved_finding = classify_candidate_pair(pair, approved_amendments=[approved_am])
    assert approved_finding is not None
    assert approved_finding.finding_type == "superseded_already"


def test_authority_extraction_trims_clause_tail_deduplicates_and_matches_variants() -> None:
    """No repeated 'Bộ Quốc phòng, Bộ Quốc phòng thì hồ sơ' and no false old/new mismatch."""
    from app.analysis.signals import LogicalNode
    from app.conflicts.detector import (
        _authorities_equivalent,
        _build_explanation,
        _extract_authority_map,
    )

    node = LogicalNode(
        primary_node_id=uuid4(),
        member_node_ids=(uuid4(),),
        node_type="clause",
        structural_key="dieu:6/khoan:1",
        raw_path="000001:dieu:6/khoan:1",
        citation_label="Khoản 1 Điều 6",
        label_original="1.",
        text_original=(
            "Đối với hồ sơ thuộc thẩm quyền giải quyết của Bộ Quốc phòng thì hồ sơ được nộp "
            "trực tiếp tại Cục Quản lý xuất nhập cảnh hoặc Bộ trưởng Bộ Quốc phòng xem xét."
        ),
        text_folded="",
        page_start=1,
        page_end=1,
        ordinal=1,
    )
    auth_map = _extract_authority_map(node)
    labels = list(auth_map.values())
    assert "Bộ Quốc phòng" in labels
    assert "Cục Quản lý xuất nhập cảnh" in labels
    assert not any("thì" in label or "hồ sơ" in label for label in labels)
    assert sum(1 for label in labels if "Quốc phòng" in label) == 1

    # Old vs new agency naming variants must be recognized as equivalent.
    assert _authorities_equivalent("bo giao thong van tai", "bo xay dung")
    assert _authorities_equivalent("bo ke hoach va dau tu", "bo tai chinh")
    assert _authorities_equivalent("bo tai nguyen va moi truong", "bo nong nghiep va moi truong")
    assert _authorities_equivalent("bo thong tin va truyen thong", "bo khoa hoc va cong nghe")
    assert _authorities_equivalent("bo lao dong thuong binh va xa hoi", "bo noi vu")
    assert _authorities_equivalent("tong cuc hai quan", "cuc hai quan")
    assert _authorities_equivalent("uy ban nhan dan tinh", "uy ban nhan dan cap tinh")
    assert _authorities_equivalent("chu tich uy ban nhan dan cap tinh", "uy ban nhan dan tinh")
    assert _authorities_equivalent("cuc quan ly xuat nhap canh bo cong an", "bo cong an")

    # Explanation deduplicates repeated variants of the same agency.
    explanation = _build_explanation(
        "contradiction",
        ["authority_divergence"],
        auth_a=["Bộ Quốc phòng", "Bộ trưởng Bộ Quốc phòng"],
        auth_b=["Bộ Công an"],
    )
    assert explanation.count("Bộ Quốc phòng") == 1

    # Soft line-wrapped "ban\nhành" and trailing "ban" verb fragments must not leak into authority.
    wrapped_node = LogicalNode(
        primary_node_id=uuid4(),
        member_node_ids=(uuid4(),),
        node_type="clause",
        structural_key="dieu:2/khoan:1",
        raw_path="000002:dieu:2/khoan:1",
        citation_label="Khoản 1 Điều 2",
        label_original="1.",
        text_original=(
            "Thông tư do Bộ trưởng Bộ Công an ban\nhành quy định chi tiết thi hành. "
            "Trường hợp Bộ trưởng Bộ Công an ban hành văn bản sửa đổi "
            "thì thực hiện theo quy định mới."
        ),
        text_folded="",
        page_start=1,
        page_end=1,
        ordinal=2,
    )
    wrapped_auth = _extract_authority_map(wrapped_node)
    assert list(wrapped_auth.values()) == ["Bộ trưởng Bộ Công an"]
    assert all(not label.lower().endswith(" ban") for label in wrapped_auth.values())


