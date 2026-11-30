"""Regression tests for Task 8 (L17/L27): conflict recall and false-positive precision."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from app.analysis.signals import (
    LogicalNode,
    NodeRecord,
    NormativeSignals,
    extract_normative_signals,
)
from app.conflicts.ai_screen import screen_conflict_finding
from app.conflicts.detector import (
    ConflictCandidateFinding,
    DocumentNodesInput,
    ScopedLogicalNode,
    _has_authority_divergence,
    _has_deadline_divergence,
    _has_deontic_polarity_conflict,
    _has_numeric_threshold_divergence,
    classify_candidate_pair,
    filter_normative_nodes,
    generate_candidate_pairs,
)
from app.schemas import AmendmentStatus
from app.vietnamese_nlp.unicode_norm import fold_text


def _logical(
    text: str, *, key: str = "dieu:1", node_type: str = "article", parent_heading: str | None = None
) -> LogicalNode:
    node_id = uuid4()
    return LogicalNode(
        primary_node_id=node_id,
        member_node_ids=(node_id,),
        node_type=node_type,
        structural_key=key,
        raw_path=f"000001:{key}",
        citation_label=None,
        label_original=None,
        text_original=text,
        text_folded=fold_text(text),
        page_start=1,
        page_end=1,
        ordinal=0,
        parent_heading=parent_heading,
    )


def _scoped(
    text: str,
    *,
    document_id: Any = None,
    codes: tuple[str, ...] = ("thoi_han",),
    parent_heading: str | None = None,
) -> ScopedLogicalNode:
    return ScopedLogicalNode(
        document_id=document_id or uuid4(),
        node=_logical(text, parent_heading=parent_heading),
        effective_status_at_date=AmendmentStatus.ACTIVE,
        document_number="01/2026/NĐ-CP",
        document_title="Văn bản thử",
    )


def _signals(
    *,
    polarities: set[str],
    subjects: set[str],
    deadlines: tuple = (),
) -> NormativeSignals:
    return NormativeSignals(
        deadlines=deadlines,
        amounts_and_percents=(),
        dates=frozenset(),
        plain_numbers=frozenset(),
        deontic_polarities=frozenset(polarities),
        has_exception=False,
        has_condition=False,
        exception_phrases=(),
        subject_tokens=frozenset(subjects),
    )


# --------------------------------------------------------------- recall / precision


def test_short_accented_article_stating_a_rule_is_not_boilerplate() -> None:
    doc = DocumentNodesInput(
        document_id=uuid4(),
        document_number="21/2024/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="article",
                path="000001:dieu:1",
                text_original=("Điều 1. Thời hạn giải quyết hồ sơ hoàn thuế là 07 ngày làm việc."),
            )
        ],
    )
    scoped = filter_normative_nodes([doc])
    assert len(scoped) == 1, "short substantive article must stay scannable"


def test_bare_article_title_is_still_boilerplate() -> None:
    doc = DocumentNodesInput(
        document_id=uuid4(),
        document_number="21/2024/NĐ-CP",
        effective_status_at_date=AmendmentStatus.ACTIVE,
        records=[
            NodeRecord(
                node_id=uuid4(),
                node_type="article",
                path="000001:dieu:44",
                text_original="Điều 44. Trách nhiệm của Bộ Công an",
            )
        ],
    )
    assert filter_normative_nodes([doc]) == []


def test_deadline_superset_is_not_a_divergence() -> None:
    superset = extract_normative_signals(
        "Thời hạn giải quyết là 05 ngày làm việc hoặc 10 ngày làm việc."
    )
    subset = extract_normative_signals("Thời hạn giải quyết là 05 ngày làm việc.")
    different = extract_normative_signals("Thời hạn giải quyết là 15 ngày làm việc.")
    assert not _has_deadline_divergence(superset, subset)
    assert _has_deadline_divergence(subset, different)


def test_quantity_superset_is_not_a_divergence() -> None:
    superset = extract_normative_signals("Mức phạt là 10.000.000 đồng hoặc 20.000.000 đồng.")
    subset = extract_normative_signals("Mức phạt là 10.000.000 đồng.")
    different = extract_normative_signals("Mức phạt là 15.000.000 đồng.")
    assert not _has_numeric_threshold_divergence(superset, subset)
    assert _has_numeric_threshold_divergence(subset, different)


def test_deontic_conflict_requires_a_shared_subject() -> None:
    prohibition = _signals(polarities={"prohibition"}, subjects={"ho_so_hoan_thue"})
    permission = _signals(polarities={"permission"}, subjects={"xu_phat_giao_thong"})
    assert not _has_deontic_polarity_conflict(prohibition, permission)
    same_subject = _signals(polarities={"permission"}, subjects={"ho_so_hoan_thue"})
    assert _has_deontic_polarity_conflict(prohibition, same_subject)


def test_idf_weighting_prefers_rare_terms_over_generic_ones() -> None:
    from app.conflicts.detector import _idf_weighted_overlap

    idf = {"hoan_thue": 5.0, "thoi_han": 0.1, "van_ban": 0.1}
    rare = _idf_weighted_overlap({"hoan_thue", "x"}, {"hoan_thue", "y"}, idf)
    generic = _idf_weighted_overlap({"thoi_han", "x"}, {"thoi_han", "y"}, idf)
    assert rare > generic


def test_parent_heading_counts_as_subject_context() -> None:
    doc_a, doc_b = uuid4(), uuid4()
    pair = generate_candidate_pairs(
        [
            _scoped(
                "Thời hạn giải quyết hồ sơ hoàn thuế là 07 ngày làm việc.",
                document_id=doc_a,
                parent_heading="Điều 5. Trình tự, thủ tục hoàn thuế",
            ),
            _scoped(
                "Thời hạn giải quyết hồ sơ hoàn thuế là 30 ngày làm việc.",
                document_id=doc_b,
                parent_heading="Điều 9. Thủ tục hoàn thuế giá trị gia tăng",
            ),
        ]
    )
    assert len(pair) == 1
    assert pair[0].subject_overlap >= 0.28


def test_semantic_threshold_accepts_point_six_similarity() -> None:
    first = _scoped("Quy định về xử lý hồ sơ thuế giá trị gia tăng.")
    second = _scoped("Quy định về xử lý hồ sơ thuế thu nhập doanh nghiệp.")
    key = (
        first.node.primary_node_id
        if first.node.primary_node_id < second.node.primary_node_id
        else second.node.primary_node_id,
        second.node.primary_node_id
        if second.node.primary_node_id > first.node.primary_node_id
        else first.node.primary_node_id,
    )
    pairs = generate_candidate_pairs([first, second], vector_similarities={key: 0.60})
    assert len(pairs) == 1
    assert "vector" in pairs[0].channels
    assert classify_candidate_pair(pairs[0]) is None


def test_coordinated_authority_wording_is_not_a_divergence() -> None:
    first = _scoped(
        "Bộ Công an hướng dẫn, Ủy ban nhân dân tỉnh tổ chức thực hiện nhiệm vụ.",
    )
    second = _scoped(
        "Bộ Công an hướng dẫn, Ủy ban nhân dân tỉnh tổ chức thực hiện nhiệm vụ.",
    )
    pairs = generate_candidate_pairs([first, second])
    assert len(pairs) == 1
    has_divergence, _, _ = _has_authority_divergence(pairs[0])
    assert has_divergence is False


# --------------------------------------------------------------- AI screen downgrades


class _FakeRuntime:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def generate(self, *_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(content=json.dumps(self._payload, ensure_ascii=False))


def _finding(
    text_a: str, text_b: str, *, finding_type: str = "contradiction", severity: str = "high"
) -> tuple[ConflictCandidateFinding, Any, Any]:
    first = _scoped(text_a)
    second = _scoped(text_b)
    pair = generate_candidate_pairs([first, second])[0]
    finding = ConflictCandidateFinding(
        document_a_id=pair.node_a.document_id,
        document_b_id=pair.node_b.document_id,
        node_a_id=pair.node_a.node.primary_node_id,
        node_b_id=pair.node_b.node.primary_node_id,
        finding_type=finding_type,  # type: ignore[arg-type]
        severity=severity,  # type: ignore[arg-type]
        similarity_score=pair.similarity_score,
        shared_labels=pair.shared_labels,
        signals_json={"signals": ["deadline_divergence"]},
        explanation="Thời hạn khác nhau.",
    )
    return finding, pair.node_a, pair.node_b


async def test_high_severity_finding_is_downgraded_when_ai_is_confident_and_unrelated() -> None:
    finding, left, right = _finding(
        "Thời hạn giải quyết hồ sơ là 05 ngày làm việc.",
        "Thời hạn giải quyết hồ sơ là 30 ngày làm việc.",
    )
    runtime = _FakeRuntime(
        {
            "classification": "unrelated",
            "confidence": 0.9,
            "summary_vi": "Hai văn bản quy định về hai thủ tục khác nhau.",
            "quote_a": left.node.text_original,
            "quote_b": right.node.text_original,
        }
    )
    result = await screen_conflict_finding(
        finding,
        left,
        right,
        runtime=runtime,
        pool=None,
        principal_id=uuid4(),
        relation_ready=True,
    )
    assert result.dropped is False
    assert result.downgrade_severity == "low"
    assert result.ai_confidence == 0.9


async def test_exception_refinement_downgrades_a_contradiction() -> None:
    finding, left, right = _finding(
        "Nghiêm cấm cấp giấy phép xây dựng tại khu vực này.",
        "Cấp giấy phép xây dựng tại khu vực này trừ trường hợp được miễn.",
    )
    runtime = _FakeRuntime(
        {
            "classification": "exception_refinement",
            "confidence": 0.9,
            "summary_vi": "Một văn bản quy định ngoại lệ cho trường hợp được miễn.",
            "quote_a": left.node.text_original,
            "quote_b": right.node.text_original,
        }
    )
    result = await screen_conflict_finding(
        finding,
        left,
        right,
        runtime=runtime,
        pool=None,
        principal_id=uuid4(),
        relation_ready=True,
    )
    assert result.dropped is False
    assert result.downgrade_finding_type == "exception_refinement"
    assert result.downgrade_severity == "medium"
