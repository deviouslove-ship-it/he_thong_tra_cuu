"""Unit tests for Vietnamese diacritics guard, conflict noise filters, topic filter, and browse."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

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
