"""Unit tests for Phase 2: 5-intent Tier 1 answers, Tier 2 focused AI Overview, safe dedup."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from uuid import uuid4

from app.schemas import AnswerDocument
from app.synthesis import focused
from app.synthesis.checks import ClaimEvidence
from app.synthesis.focus import analyze_question
from app.workflow.chat_answer import compose

AS_OF = date(2026, 12, 9)


def _doc_item(
    doc_id: str,
    label: str,
    text: str,
    *,
    number: str,
    title: str,
    doc_type: str = "circular",
    issuing_body: str = "Bộ Xây dựng",
    pub_date: date | None = None,
    heading: str | None = None,
    rank: int = 1,
) -> dict:
    node = str(uuid4())
    return {
        "rank": rank,
        "node_id": node,
        "document_id": doc_id,
        "document_version_id": str(uuid4()),
        "document_number": number,
        "title": title,
        "doc_type": doc_type,
        "issuing_body": issuing_body,
        "publication_date": pub_date,
        "source_format": "pdf",
        "original_filename": f"{number}.pdf",
        "label": label,
        "heading": heading,
        "node_type": "clause",
        "path": f"00000{rank}:dieu:{rank}",
        "page": 1,
        "page_end": 1,
        "quote_exact": text,
        "source_hash": "a" * 64,
        "viewer_url": f"/v/{node}",
        "original_url": f"/o/{node}",
        "effectivity": None,
        "tier": "direct",
        "match": "terms",
        "matched_terms": [],
        "listing": False,
        "relevance": 0.9,
        "excerpt": {
            "start": 0,
            "end": min(len(text), 200),
            "text": text[:200],
            "truncated_before": False,
            "truncated_after": len(text) > 200,
            "highlights": [],
        },
    }


def test_tier1_latest_circular_lists_newest_first_in_google_overview_style() -> None:
    d_old, d_new = str(uuid4()), str(uuid4())
    items = [
        _doc_item(
            d_old,
            "Điều 1",
            "Quy định chế độ báo cáo định kỳ của Bộ Xây dựng.",
            number="80/2026/TT-BXD",
            title="Quy định chế độ báo cáo định kỳ thuộc phạm vi quản lý của Bộ Xây dựng",
            pub_date=date(2026, 10, 30),
            rank=1,
        ),
        _doc_item(
            d_new,
            "Điều 1",
            "Quy định tiêu chí chống chịu biến đổi khí hậu tại đô thị.",
            number="84/2026/TT-BXD",
            title="Quy định tiêu chí chống chịu biến đổi khí hậu tại đô thị",
            pub_date=date(2026, 11, 9),
            rank=2,
        ),
    ]
    composed = compose(
        question="thông tư mới nhất năm 2026 của bộ xây dựng",
        phrases=["bộ xây dựng"],
        items=items,
        rules=[],
        as_of=AS_OF,
    )
    ans = composed.answer
    assert ans is not None and ans.outcome == "direct"
    assert "84/2026/TT-BXD" in ans.summary
    assert "09/11/2026" in ans.summary
    assert ans.points[0].startswith("**Thông tư 84/2026/TT-BXD**")
    assert "Căn cứ nêu" not in ans.summary


def test_tier1_overview_question_summarizes_multiple_articles_not_single_clause() -> None:
    d_id = str(uuid4())
    items = [
        _doc_item(
            d_id,
            "Điều 4",
            "Nội dung chế độ báo cáo định kỳ gồm 12 thành phần.",
            number="80/2026/TT-BXD",
            title="Quy định chế độ báo cáo định kỳ thuộc phạm vi quản lý của Bộ Xây dựng",
            heading="Nội dung chế độ báo cáo định kỳ",
            pub_date=date(2026, 10, 30),
            rank=1,
        ),
        _doc_item(
            d_id,
            "Điều 9",
            "Báo cáo gửi qua Hệ thống thông tin báo cáo của Bộ Xây dựng và bắt buộc ký số.",
            number="80/2026/TT-BXD",
            title="Quy định chế độ báo cáo định kỳ thuộc phạm vi quản lý của Bộ Xây dựng",
            heading="Phương thức gửi, nhận báo cáo",
            pub_date=date(2026, 10, 30),
            rank=2,
        ),
    ]
    composed = compose(
        question="Chế độ báo cáo định kỳ của bộ xây dựng được quy định thế nào?",
        phrases=["chế độ báo cáo định kỳ", "bộ xây dựng"],
        items=items,
        rules=[],
        as_of=AS_OF,
    )
    ans = composed.answer
    assert ans is not None
    assert "các nội dung chính trong văn bản" in ans.summary
    assert "Điều 4" in ans.summary and "Điều 9" in ans.summary


def test_tier1_amendment_question_skips_example_and_picks_amendment_clause() -> None:
    d_id = str(uuid4())
    items = [
        _doc_item(
            d_id,
            "Phụ lục I",
            "Ví dụ 1: Ông Nguyễn Văn A có thời gian công tác 10 năm được tính trợ cấp 1 lần.",
            number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung một số điều về chế độ trợ cấp",
            rank=1,
        ),
        _doc_item(
            d_id,
            "Điều 1",
            "Sửa đổi, bổ sung khoản 2 Điều 5 về điều kiện hưởng trợ cấp một lần.",
            number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung một số điều về chế độ trợ cấp",
            heading="Sửa đổi, bổ sung một số điều",
            rank=2,
        ),
    ]
    composed = compose(
        question="Thông tư 97/2026/TT-BCA sửa đổi, bổ sung nội dung gì?",
        phrases=["sửa đổi bổ sung"],
        items=items,
        rules=[],
        as_of=AS_OF,
    )
    ans = composed.answer
    assert ans is not None
    assert "Ví dụ 1" not in ans.summary
    assert "Điều 1" in ans.summary or "Sửa đổi, bổ sung khoản 2 Điều 5" in ans.summary


def test_tier2_focused_overview_batch_size_labels_verification_and_followups() -> None:
    q = "Chế độ báo cáo định kỳ của Bộ Xây dựng được quy định thế nào?"
    assert focused.is_overview_question(q) is True
    assert focused.effective_batch_clauses(q, 12) == focused.BATCH_CLAUSES_OVERVIEW
    assert focused.effective_batch_clauses(q, 6) == 6
    assert focused.effective_batch_clauses("Mức phạt nồng độ cồn?", 12) == focused.BATCH_CLAUSES

    ev_id = f"ev_{uuid4()}"
    focus = analyze_question(q)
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
        clauses=[],
    )
    plan = focused.FocusPlan(
        focus=focus,
        status="ready",
        documents=[doc],
        claim_evidence={
            ev_id: ClaimEvidence(
                given=(
                    "Thông tư 80/2026/TT-BXD\n"
                    "Chế độ báo cáo định kỳ gồm 12 thành phần, hạn gửi ngày 15/12 hằng năm."
                ),
                quote="Chế độ báo cáo định kỳ gồm 12 thành phần, hạn gửi ngày 15/12 hằng năm.",
                effectivity_verified=False,
            )
        },
        prompt_items={
            ev_id: {
                "van_ban": "Thông tư 80/2026/TT-BXD",
                "trich_yeu": "Chế độ báo cáo định kỳ",
                "vi_tri": "Điều 4",
                "noi_dung": "Chế độ báo cáo định kỳ gồm 12 thành phần, hạn gửi 15/12 hằng năm.",
            }
        },
        batches=[[str(doc.document_id)]],
    )
    canonical = json.dumps(
        {
            "summary": {
                "text": (
                    "Thông tư 80/2026/TT-BXD quy định chế độ báo cáo định kỳ gồm 12 thành phần."
                ),
                "evidence_ids": ["e1"],
            },
            "points": [
                {
                    "label": "Thành phần & thời hạn",
                    "text": "Báo cáo định kỳ gồm 12 thành phần và hạn gửi ngày 15/12 hằng năm.",
                    "evidence_ids": ["e1"],
                }
            ],
            "missing": "",
        },
        ensure_ascii=False,
    )
    summary, points, rejected, _ = focused.check_claims(plan, canonical, {"e1": ev_id}, ())
    assert summary is not None and len(points) == 1 and not rejected
    assert points[0]["label"] == "Thành phần & thời hạn"

    state = focused.FocusState(plan=plan, position=1, lead=summary, points=points, model_answers=1)
    payload = focused.response(state, result_set_id="rs_test", disclaimer="Chỉ hỗ trợ tra cứu.")
    assert payload["answer"]["verification"] == {"verified": 2, "needs_review": 0, "total": 2}
    assert len(payload["answer"]["follow_ups"]) >= 1
    assert any("80/2026/TT-BXD" in item for item in payload["answer"]["follow_ups"])


def test_safe_deduplication_preserves_vbhn_and_appendices() -> None:
    scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import deduplicate_document_numbers as dedup

    rows = [
        # Two VBHN with same doc_number from different years -> MUST KEEP BOTH
        {
            "document_id": str(uuid4()),
            "document_number": "01/VBHN-BCA",
            "review_status": "approved",
            "approved_nodes": 100,
            "usable_pages": 10,
            "original_filename": "[01_VBHN-BCA]_2020.doc",
            "original_file_sha256": "hash1",
            "native_text_fingerprint_v1": "fp1",
        },
        {
            "document_id": str(uuid4()),
            "document_number": "01/VBHN-BCA",
            "review_status": "approved",
            "approved_nodes": 200,
            "usable_pages": 20,
            "original_filename": "[01_VBHN-BCA]_2024.doc",
            "original_file_sha256": "hash2",
            "native_text_fingerprint_v1": "fp2",
        },
        # Circular + separate appendix form -> MUST KEEP BOTH
        {
            "document_id": str(uuid4()),
            "document_number": "57/2020/TT-BCA",
            "review_status": "approved",
            "approved_nodes": 16,
            "usable_pages": 5,
            "original_filename": "[57_2020_TT-BCA]_Thong_tu_57.doc",
            "original_file_sha256": "hash3",
            "native_text_fingerprint_v1": "fp3",
        },
        {
            "document_id": str(uuid4()),
            "document_number": "57/2020/TT-BCA",
            "review_status": "approved",
            "approved_nodes": 2,
            "usable_pages": 1,
            "original_filename": "[57_2020_TT-BCA]_Mau_NA19.doc",
            "original_file_sha256": "hash4",
            "native_text_fingerprint_v1": "fp4",
        },
        # Pending scan duplicate of already-approved circular -> DROP ONLY PENDING COPY
        {
            "document_id": "keep-96",
            "document_number": "96/2026/TT-BCA",
            "review_status": "approved",
            "approved_nodes": 58,
            "usable_pages": 6,
            "original_filename": "[96_2026_TT-BCA]_Thong_tu_96.doc",
            "original_file_sha256": "hash5",
            "native_text_fingerprint_v1": "fp5",
        },
        {
            "document_id": "drop-96",
            "document_number": "96/2026/TT-BCA",
            "review_status": "pending_review",
            "approved_nodes": 0,
            "usable_pages": 0,
            "original_filename": "[96_2026_TT-BCA]_Thong_tu_96.pdf",
            "original_file_sha256": "hash6",
            "native_text_fingerprint_v1": None,
        },
    ]
    plan = dedup.plan_deduplication(rows)
    assert len(plan) == 1
    assert plan[0]["canonical_number"] == "96/2026/tt-bca"
    assert plan[0]["keep"]["document_id"] == "keep-96"
    assert [d["document_id"] for d in plan[0]["drop"]] == ["drop-96"]
