"""Chat answer composition: one entry per document, verbatim excerpts, no invented facts."""

from datetime import date
from uuid import uuid4

from app.workflow.chat_answer import (
    Rule,
    compose,
    display_title,
    kind_label,
    split_label,
    title_relations,
)

AS_OF = date(2026, 11, 8)


def _item(document: str, label: str, text: str, *, tier: str = "direct", rank: int = 1,
          number: str = "01/VBHN-BCA", title: str = "Thông Tư Quy định chi tiết thủ tục",
          listing: bool = False, node_type: str = "clause", heading: str | None = None,
          relevance: float = 0.9) -> dict:
    node = str(uuid4())
    end = min(len(text), 120)
    return {
        "rank": rank, "node_id": node, "document_id": document,
        "document_version_id": str(uuid4()), "document_number": number, "title": title,
        "doc_type": "circular", "issuing_body": None, "publication_date": None,
        "source_format": "doc", "original_filename": "x.doc", "label": label,
        "heading": heading, "node_type": node_type, "path": "000002:dieu:5",
        "page": 3, "page_end": 3, "quote_exact": text, "source_hash": "a" * 64,
        "viewer_url": f"/api/v1/citations/ev_{node}/pdf?as_of_date=2026-11-08",
        "original_url": f"/api/v1/citations/ev_{node}/original?as_of_date=2026-11-08",
        "effectivity": None, "tier": tier, "match": "phrase", "matched_terms": ["bổ nhiệm"],
        "listing": listing, "relevance": relevance,
        "excerpt": {"start": 0, "end": end, "text": text[:end], "truncated_before": False,
                    "truncated_after": end < len(text), "highlights": [{"start": 0, "end": 4}]},
    }


RULES = [Rule("Trình tự, thủ tục", 60, "thu tuc", "heading", "trinh_tu_thu_tuc"),
         Rule("Phạm vi điều chỉnh, đối tượng áp dụng", 10, "pham vi dieu chinh", "heading",
              "pham_vi_doi_tuong")]


def test_titles_and_kinds_come_from_stored_metadata_only() -> None:
    assert display_title("Thông Tư Quy định chi tiết tiêu chuẩn") == "Quy định chi tiết tiêu chuẩn"
    assert display_title("Kế Hoạch Công tác phổ biến") == "Kế hoạch Công tác phổ biến"
    assert display_title("Thông tư số 33/2026/TT-BCA") == "Thông tư số 33/2026/TT-BCA"
    assert kind_label("01/VBHN-BCA", "Thông Tư Quy định") == "Văn bản hợp nhất"
    assert kind_label("77/2019/TT-BCA", "Thông Tư Sửa đổi, bổ sung một số điều") == (
        "Văn bản sửa đổi, bổ sung")
    relations = title_relations(
        "77/2019/TT-BCA", "Thông Tư Sửa đổi, bổ sung một số điều Thông tư số 33/2014/TT-BCA")
    assert relations and relations[0].target_number == "33/2014/TT-BCA"
    assert not relations[0].verified  # stated by the title, not a verified relation
    assert split_label("Điều 5. Thẩm quyền, trình tự", None, "article", "x") == (
        "Điều 5", "Thẩm quyền, trình tự")
    assert split_label("paragraph", None, "paragraph", "000001:doan")[0] == "Phần mở đầu"


def test_documents_are_grouped_deduplicated_and_lists_kept_apart() -> None:
    consolidated, amending, catalogue = str(uuid4()), str(uuid4()), str(uuid4())
    shared = "Trong thời hạn 10 ngày làm việc, kể từ ngày bổ nhiệm, miễn nhiệm giám định viên."
    items = [
        _item(amending, "Khoản 4 Điều 1", "4. " + shared, number="77/2019/TT-BCA",
              title="Thông Tư Sửa đổi, bổ sung một số điều Thông tư số 33/2014/TT-BCA"),
        _item(consolidated, "Khoản 4 Điều 5", "4. " + shared, rank=2,
              heading="Điều 5. Thẩm quyền, trình tự, thủ tục bổ nhiệm"),
        _item(consolidated, "Điều 1. Phạm vi điều chỉnh", "Điều 1. Phạm vi điều chỉnh ...",
              rank=3, node_type="article"),
        _item(catalogue, "paragraph", "Thông tư số 33/2014/TT-BCA; 77/2019/TT-BCA; ...",
              rank=4, number="540/QD-BCA", listing=True, node_type="paragraph"),
        _item(str(uuid4()), "Khoản 1 Điều 2", "Nhiệm vụ của cán bộ.", tier="weak", rank=5),
    ]
    composed = compose(question="Thủ tục bổ nhiệm, miễn nhiệm", phrases=["thủ tục bổ nhiệm"],
                       items=items, rules=RULES, as_of=AS_OF, result_set_id="rs_x")
    roles = [(document.document_number, document.role) for document in composed.documents]
    assert roles == [("77/2019/TT-BCA", "direct"), ("01/VBHN-BCA", "direct"),
                     ("540/QD-BCA", "reference")]
    vbhn = composed.documents[1]
    assert vbhn.kind_label == "Văn bản hợp nhất"
    # The scope article is listed after the article that regulates the matter.
    assert [clause.label for clause in vbhn.clauses] == ["Khoản 4 Điều 5", "Điều 1"]
    assert vbhn.clauses[0].same_as == [composed.documents[0].clauses[0].evidence_id]
    assert all(item.quote_exact in {i["quote_exact"] for i in items} for item in composed.evidence)
    answer = composed.answer
    assert answer is not None and answer.outcome == "direct"
    assert answer.counts["direct"] == 2 and answer.counts["reference"] == 1
    assert any("chưa được xác minh" in note for note in answer.notes)
    assert any("danh mục" in note for note in answer.notes)
    assert answer.result_set_id == "rs_x"


def test_nothing_relevant_says_so_without_inventing_documents() -> None:
    composed = compose(question="Câu hỏi không có trong kho", phrases=["câu hỏi"],
                       items=[_item(str(uuid4()), "Điều 1", "x", tier="weak")], rules=RULES,
                       as_of=AS_OF, weak_count=1, documents_in_scope=100)
    assert composed.documents == [] and composed.evidence == []
    assert composed.answer is not None and composed.answer.outcome == "not_found"
    assert "100 văn bản" in composed.answer.summary


def test_answer_puts_in_force_document_first_and_quotes_it() -> None:
    """L11: the summary names the in-force document and the answer point carries the amount."""

    active_doc, replaced_doc = str(uuid4()), str(uuid4())
    items = [
        _item(replaced_doc, "Điều 3", "Mức lương tối thiểu là 4.960.000 đồng.",
              number="74/2024/NĐ-CP", rank=1),
        _item(active_doc, "Điều 3",
              "Mức lương tối thiểu tháng là 5.700.000 đồng.", number="399/2026/NĐ-CP",
              rank=2),
    ]
    items[0]["effectivity"] = {"status": "replaced"}
    items[1]["effectivity"] = {"status": "active"}
    composed = compose(
        question="Mức lương tối thiểu vùng I là bao nhiêu?",
        phrases=["mức lương tối thiểu"], items=items, rules=[], as_of=AS_OF,
    )
    answer = composed.answer
    assert answer is not None
    assert answer.points[0].startswith("Thông tư 399/2026/NĐ-CP")
    assert "5.700.000" in answer.points[0]
    assert "Văn bản đang có hiệu lực" in answer.summary
    assert "399/2026/NĐ-CP" in answer.summary


# A real Điều 3 of a minimum-wage decree: the figure sits ~290 characters in, past the
# 240-character window the summary used to quote.
WAGE_CLAUSE = (
    "1. Mức lương tối thiểu tháng là mức lương thấp nhất làm cơ sở để thỏa thuận và trả "
    "lương đối với người lao động áp dụng hình thức trả lương theo tháng, bảo đảm mức "
    "lương theo công việc hoặc chức danh của người lao động làm việc đủ thời giờ làm "
    "việc bình thường trong tháng và hoàn thành định mức lao động hoặc công việc đã "
    "thỏa thuận như sau: a) Vùng I: 5.700.000 đồng/tháng; b) Vùng II: 5.100.000 "
    "đồng/tháng; c) Vùng III: 4.410.000 đồng/tháng."
)


def test_summary_quotes_the_figure_past_the_cut_window() -> None:
    """L11/N21: the summary carries the amount itself, not a cut just before it."""

    item = _item(str(uuid4()), "Khoản 1 Điều 3", WAGE_CLAUSE, number="399/2026/NĐ-CP",
                 title="Nghị định quy định mức lương tối thiểu")
    item["effectivity"] = {"status": "active"}
    # The excerpt is the window the search found, as in production (up to 520 chars).
    item["excerpt"] = {**item["excerpt"], "end": 520, "text": WAGE_CLAUSE[:520],
                       "truncated_after": False}
    composed = compose(question="Mức lương tối thiểu vùng I là bao nhiêu?",
                       phrases=["mức lương tối thiểu"], items=[item], rules=[], as_of=AS_OF)
    answer = composed.answer
    assert answer is not None
    assert "5.700.000" in answer.summary, answer.summary
    assert "5.700.000" in answer.points[0], answer.points[0]
    # The figure is quoted as stored, not shortened into "5.700.000 đồng/th…" mid-amount.
    assert "Vùng I: 5.700.000 đồng/tháng" in answer.summary
    # Nothing is invented around it: the summary is still a slice of the stored clause.
    quoted = answer.summary.split("Căn cứ nêu: “", 1)[1].rsplit("”", 1)[0].strip("…")
    assert quoted in " ".join(WAGE_CLAUSE.split())


def test_excerpt_without_a_figure_still_quotes_from_the_start() -> None:
    """A clause with no figure keeps the plain leading quote (no behaviour change)."""

    text = ("Người lao động làm việc theo chế độ hợp đồng lao động được hưởng mức lương "
            "tối thiểu theo quy định của pháp luật về lao động và theo thỏa thuận trong "
            "hợp đồng đã giao kết với người sử dụng lao động, bảo đảm điều kiện sinh hoạt "
            "và làm việc bình thường đối với người lao động chưa thành niên hoặc người "
            "khuyết tật, người làm công việc nặng nhọc độc hại nguy hiểm và công việc đặc "
            "biệt nặng nhọc độc hại nguy hiểm.")
    item = _item(str(uuid4()), "Khoản 1 Điều 3", text, number="399/2026/NĐ-CP",
                 title="Nghị định quy định mức lương tối thiểu")
    item["effectivity"] = {"status": "active"}
    composed = compose(question="Mức lương tối thiểu theo hợp đồng lao động là gì?",
                       phrases=["mức lương tối thiểu"], items=[item], rules=[], as_of=AS_OF)
    answer = composed.answer
    assert answer is not None
    assert "Người lao động làm việc theo chế độ hợp đồng lao động" in answer.summary


def test_fee_question_prefers_fee_table_over_repeal_clause() -> None:
    """Bug 9: Q&A on fee rates selects the fee rate table over a repealing clause."""
    repeal_text = (
        "1. Bãi bỏ Nghị quyết số 31/2017/NQ-HĐND ngày 06 tháng 12 năm 2017 của Hội đồng nhân dân "
        "tỉnh về lệ phí đăng ký cư trú."
    )
    fee_text = (
        "1. Mức thu lệ phí đăng ký cư trú như sau: Đăng ký thường trú: 15.000 đồng/lần đăng ký; "
        "Đăng ký tạm trú, gia hạn tạm trú: 10.000 đồng/lần đăng ký; Tách hộ: 10.000 đồng/lần."
    )
    doc_id = str(uuid4())
    repeal_item = {
        **_item(
            doc_id, "Khoản 1 Điều 5", repeal_text, rank=1,
            number="04/2022/NQ-HĐND", title="Nghị quyết quy định lệ phí đăng ký cư trú",
        ),
        "path": "000005:dieu:5/000001:khoan:1",
    }
    fee_item = {
        **_item(
            doc_id, "Khoản 1 Điều 4", fee_text, rank=2,
            number="04/2022/NQ-HĐND", title="Nghị quyết quy định lệ phí đăng ký cư trú",
        ),
        "path": "000004:dieu:4/000001:khoan:1",
    }
    composed = compose(
        question="Mức thu lệ phí đăng ký cư trú theo Nghị quyết 04/2022/NQ-HĐND là bao nhiêu?",
        phrases=["lệ phí đăng ký cư trú"],
        items=[repeal_item, fee_item],
        rules=[],
        as_of=AS_OF,
    )
    answer = composed.answer
    assert answer is not None
    assert "15.000" in answer.summary
    assert "Điều 4" in answer.points[0]


def test_chat_filters_spaced_form_headers_and_unrelated_unnumbered_paragraphs() -> None:
    """Spaced-out form headers ('Đ Ơ N  Đ Ề  N G H Ị…') & noisy paragraphs never lead answers."""
    doc_id = str(uuid4())
    form_item = {
        **_item(
            doc_id,
            "",
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐ Ơ N  Đ Ề  N G H Ị  C Ấ P  P H É P\n"
            "Mẫu số 01. Họ và tên: ............ Địa chỉ: ............",
            rank=1,
            number="12/2024/TT-BCA",
            title="Thông tư quy định cấp phép",
            tier="direct",
        ),
        "node_type": "paragraph",
        "path": "000090:doan",
    }
    unnumbered_item = {
        **_item(
            doc_id,
            "",
            "Nơi nhận: - Như Điều 10; - Lưu: VT.",
            rank=2,
            number="12/2024/TT-BCA",
            title="Thông tư quy định cấp phép",
            tier="related",
        ),
        "node_type": "paragraph",
        "path": "000091:doan",
    }
    clause_item = {
        **_item(
            doc_id,
            "Khoản 1 Điều 5",
            "1. Thời hạn giải quyết hồ sơ cấp phép là 05 ngày làm việc kể từ ngày nhận đủ hồ sơ.",
            rank=3,
            number="12/2024/TT-BCA",
            title="Thông tư quy định cấp phép",
            tier="direct",
        ),
        "node_type": "clause",
        "path": "000005:dieu:5/khoan:1",
    }
    composed = compose(
        question="Thời hạn cấp phép là bao lâu?",
        phrases=["thời hạn cấp phép"],
        items=[form_item, unnumbered_item, clause_item],
        rules=[],
        as_of=AS_OF,
    )
    answer = composed.answer
    assert answer is not None
    assert "05 ngày làm việc" in answer.summary
    assert "Đ Ơ N" not in answer.summary
    assert len(composed.documents) == 1
    labels = [c.label for c in composed.documents[0].clauses]
    assert labels == ["Khoản 1 Điều 5"]


def test_summary_ignores_calendar_date_and_quotes_salary_figure() -> None:
    """Bug 2: '01 tháng' inside a date must not stop excerpt expansion before salary amount."""
    full_clause = (
        "1. Từ ngày 01 tháng 7 năm 2024, áp dụng chế độ tiền lương mới đối với cán bộ, công chức, "
        "viên chức và lực lượng vũ trang theo quy định của Chính phủ và hướng dẫn của Bộ Nội vụ. "
        "Mức lương cơ sở là 2.340.000 đồng/tháng để làm căn cứ tính mức lương trong các bảng lương."
    )
    truncated_excerpt = full_clause[:190]  # Ends right around "Mức lương", contains "01 tháng"
    assert "01 tháng" in truncated_excerpt
    assert "2.340.000" not in truncated_excerpt

    doc_id = str(uuid4())
    item = _item(
        doc_id, "Khoản 1 Điều 3", full_clause,
        number="73/2024/NĐ-CP", title="Nghị định quy định mức lương cơ sở",
    )
    item["effectivity"] = {"status": "active"}
    item["excerpt"] = {
        **item["excerpt"], "end": len(truncated_excerpt), "text": truncated_excerpt,
        "truncated_after": True,
    }
    composed = compose(
        question="Mức lương cơ sở hiện đang áp dụng là bao nhiêu?",
        phrases=["mức lương cơ sở"],
        items=[item],
        rules=[],
        as_of=AS_OF,
    )
    answer = composed.answer
    assert answer is not None
    assert "2.340.000 đồng/tháng" in answer.summary, answer.summary
    assert "2.340.000 đồng/tháng" in answer.points[0], answer.points[0]


def test_terminated_documents_demoted_out_of_direct_for_current_question() -> None:
    """Bug 3: repealed/replaced docs must move out of 'direct' when asking current rules."""
    active_doc = _item(
        str(uuid4()), "Khoản 1 Điều 3",
        "1. Mức lương tối thiểu vùng I là 4.960.000 đồng/tháng.",
        rank=2, number="74/2024/NĐ-CP", title="Nghị định quy định mức lương tối thiểu 2024",
    )
    active_doc["effectivity"] = {"status": "active"}
    replaced_doc = _item(
        str(uuid4()), "Khoản 1 Điều 3",
        "1. Mức lương tối thiểu vùng I là 4.680.000 đồng/tháng.",
        rank=1, number="38/2022/NĐ-CP", title="Nghị định quy định mức lương tối thiểu 2022",
    )
    replaced_doc["effectivity"] = {"status": "replaced"}
    repealed_doc = _item(
        str(uuid4()), "Khoản 1 Điều 3",
        "1. Mức lương tối thiểu vùng I là 4.420.000 đồng/tháng.",
        rank=3, number="90/2019/NĐ-CP", title="Nghị định quy định mức lương tối thiểu 2019",
    )
    repealed_doc["effectivity"] = {"status": "repealed"}

    composed = compose(
        question="Mức lương tối thiểu vùng hiện đang áp dụng là bao nhiêu?",
        phrases=["mức lương tối thiểu"],
        items=[replaced_doc, active_doc, repealed_doc],
        rules=[],
        as_of=AS_OF,
    )
    by_num = {doc.document_number: doc for doc in composed.documents}
    assert by_num["74/2024/NĐ-CP"].role == "direct"
    assert by_num["38/2022/NĐ-CP"].role == "related"
    assert by_num["90/2019/NĐ-CP"].role == "related"
    assert all(c.tier == "related" for c in by_num["38/2022/NĐ-CP"].clauses)
    assert composed.answer is not None
    assert composed.answer.counts["direct"] == 1
    assert composed.answer.counts["related"] == 2
    assert "4.960.000" in composed.answer.summary
    assert all(
        "Trích đoạn đang áp dụng" not in pt
        for pt in composed.answer.points
        if "38/2022/NĐ-CP" in pt or "90/2019/NĐ-CP" in pt
    )


async def test_chat_retrieval_raises_timeout_when_channels_timed_out_with_no_hits() -> None:
    """Bug 4: retrieval channel timeout with 0 hits raises SEARCH_TIMEOUT, not INSUFFICIENT."""
    from types import SimpleNamespace

    import pytest

    from app.schemas import Scope, ScopeMode
    from app.storage.chat_retrieval import ChatRetrieval
    from app.storage.search import SearchQueryError

    class FakeComprehensive:
        async def run(self, principal_id: object, request: object) -> object:
            return SimpleNamespace(
                id="rs_timeout",
                as_of=AS_OF,
                candidates=[],
                summary={
                    "channels": {
                        "exact": {"enabled": True, "count": 0},
                        "semantic": {"enabled": True, "count": 0, "timed_out": True},
                        "concept": {"enabled": True, "count": 0, "timed_out": False},
                        "relation": {"enabled": True, "count": 0},
                    },
                    "understood": {"phrases": []},
                    "scope": {"documents_in_scope": 10},
                },
            )

        def filtered(self, result: object, **kwargs: object) -> list[object]:
            return []

    retrieval = ChatRetrieval(FakeComprehensive())  # type: ignore[arg-type]
    with pytest.raises(SearchQueryError) as exc_info:
        await retrieval.run(
            principal_id=uuid4(),
            scope=Scope(scope_mode=ScopeMode.ALL_AUTHORIZED, as_of_date=AS_OF),
            question="mức lương cơ sở",
        )
    assert exc_info.value.code == "SEARCH_TIMEOUT"
    assert exc_info.value.status_code == 504


def test_first_sentence_carries_figure_even_when_scope_clause_is_direct() -> None:
    """Bug 1 (retest): first sentence of summary must state the asked figure directly."""
    doc_id = str(uuid4())
    scope_clause = {
        **_item(
            doc_id, "Điều 1. Phạm vi điều chỉnh",
            "Điều 1. Phạm vi điều chỉnh: Nghị định này quy định mức lương tối thiểu vùng.",
            rank=1, number="74/2024/NĐ-CP",
            title="Nghị định quy định mức lương tối thiểu", tier="direct",
        ),
        "node_type": "article",
        "path": "000001:dieu:1",
    }
    scope_clause["effectivity"] = {"status": "active"}
    table_clause = {
        **_item(
            doc_id, "Khoản 1 Điều 3",
            "1. Vùng I: 4.960.000 đồng/tháng; Vùng II: 4.410.000 đồng/tháng.",
            rank=2, number="74/2024/NĐ-CP",
            title="Nghị định quy định mức lương tối thiểu", tier="related",
        ),
        "node_type": "clause",
        "path": "000003:dieu:3/khoan:1",
    }
    table_clause["effectivity"] = {"status": "active"}

    composed = compose(
        question="Lương tối thiểu vùng hiện đang áp dụng là bao nhiêu?",
        phrases=["lương tối thiểu vùng"],
        items=[scope_clause, table_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "4.960.000" in composed.answer.summary, composed.answer.summary
    assert not composed.answer.summary.startswith("Tìm thấy"), composed.answer.summary


def test_repealed_via_verified_relations_or_second_clause_is_demoted_from_direct() -> None:
    """Bug 2 (retest): doc repealed via verified_relations or mixed clause status leaves direct."""
    from app.schemas import DocumentRelation

    live_id = str(uuid4())
    old_id = str(uuid4())
    live_item = _item(
        live_id, "Khoản 1 Điều 3", "1. Mức lương tối thiểu vùng I là 4.960.000 đồng/tháng.",
        rank=2, number="74/2024/NĐ-CP", title="Nghị định 74/2024",
    )
    live_item["effectivity"] = {"status": "active"}
    old_item = _item(
        old_id, "Khoản 1 Điều 3", "1. Mức lương tối thiểu vùng I là 4.680.000 đồng/tháng.",
        rank=1, number="38/2022/NĐ-CP", title="Nghị định 38/2022",
    )
    old_item["effectivity"] = {"status": "unknown"}

    composed = compose(
        question="Quy định hiện hành về mức lương tối thiểu vùng?",
        phrases=["mức lương tối thiểu"],
        items=[old_item, live_item],
        rules=[],
        as_of=AS_OF,
        verified_relations={
            live_id: [
                DocumentRelation(
                    kind="replace", label="Thay thế 38/2022/NĐ-CP",
                    target_number="38/2022/NĐ-CP", verified=True, source="Đã xác minh",
                )
            ]
        },
    )
    by_num = {doc.document_number: doc for doc in composed.documents}
    assert by_num["74/2024/NĐ-CP"].role == "direct"
    assert by_num["38/2022/NĐ-CP"].role == "related"
    assert composed.answer is not None
    assert composed.answer.counts["direct"] == 1


def test_report_paragraphs_and_query_figure_window_do_not_drop_or_cut_number() -> None:
    """Report Q&A must not penalize unnumbered paragraphs and must center on the asked figure."""
    doc_id = str(uuid4())
    heading_item = {
        **_item(
            doc_id, "Phần I", "I. TÌNH HÌNH THỰC HIỆN CÔNG TÁC GIẢI QUYẾT THỦ TỤC HÀNH CHÍNH",
            rank=1, number="125/BC-UBND", title="Báo cáo kết quả cải cách hành chính",
            tier="related",
        ),
        "doc_type": "other",
        "node_type": "heading",
        "path": "000001:heading:1",
        "relevance": 0.4,
    }
    wrong_para = {
        **_item(
            doc_id, "Đoạn không đánh số",
            "Trong năm, tổng kinh phí đầu tư hạ tầng công nghệ thông tin đạt 15 tỷ đồng.",
            rank=2, number="125/BC-UBND", title="Báo cáo kết quả cải cách hành chính",
            tier="related",
        ),
        "doc_type": "other",
        "node_type": "paragraph",
        "path": "000002:paragraph:1",
        "relevance": 0.25,
    }
    long_report_text = (
        "Trong năm 2025, toàn tỉnh đã tiếp nhận 12.500 hồ sơ thủ tục hành chính thuộc nhiều lĩnh "
        "vực khác nhau bao gồm đất đai, xây dựng, đăng ký kinh doanh và tư pháp hộ tịch tại bộ "
        "phận một cửa các cấp với quy trình số hóa đồng bộ theo yêu cầu của Ủy ban nhân dân tỉnh. "
        "Sau khi rà soát tiến độ giải quyết, số hồ sơ quá hạn là 35 hồ sơ, chiếm tỷ lệ 0,28% tổng "
        "số hồ sơ tiếp nhận trong kỳ báo cáo."
    )
    right_para = {
        **_item(
            doc_id, "Đoạn không đánh số", long_report_text,
            rank=3, number="125/BC-UBND", title="Báo cáo kết quả cải cách hành chính",
            tier="direct",
        ),
        "doc_type": "other",
        "node_type": "paragraph",
        "path": "000003:paragraph:2",
        "relevance": 0.9,
        "excerpt": {
            "start": 0, "end": 120, "text": long_report_text[:120],
            "truncated_before": False, "truncated_after": True, "highlights": [],
        },
    }

    composed = compose(
        question="Số hồ sơ quá hạn trong báo cáo là bao nhiêu?",
        phrases=["hồ sơ quá hạn"],
        items=[heading_item, wrong_para, right_para],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert str(composed.documents[0].clauses[0].node_id) == right_para["node_id"]
    assert "35 hồ sơ" in composed.answer.summary, composed.answer.summary


def test_multipage_node_opens_second_page_when_asked_figure_is_on_second_page() -> None:
    """When a cited node spans pages 3-4 and the asked figure sits on page 4, clause.page == 4."""
    doc_id = str(uuid4())
    page1_text = "Phần đầu đoạn báo cáo giới thiệu bối cảnh triển khai kế hoạch trong năm. " * 4
    page2_text = "Kết quả cuối kỳ ghi nhận tổng số hồ sơ tồn đọng là 42 hồ sơ cần xử lý."
    full_text = f"{page1_text}\n{page2_text}"
    item = {
        **_item(
            doc_id, "Đoạn không đánh số", full_text,
            rank=1, number="125/BC-UBND", title="Báo cáo kết quả",
            tier="direct",
        ),
        "doc_type": "other",
        "node_type": "paragraph",
        "path": "000004:paragraph:3",
        "page": 3,
        "page_start": 3,
        "page_end": 4,
        "first_span_len": len(page1_text),
    }

    composed = compose(
        question="Tổng số hồ sơ tồn đọng là bao nhiêu?",
        phrases=["hồ sơ tồn đọng"],
        items=[item],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.documents[0].clauses[0].page == 4
    assert composed.evidence[0].page == 4


def test_muc_xu_phat_prefers_monetary_penalty_clause_over_authority_clause() -> None:
    """Asking 'Mức xử phạt...' must activate figure scoring and quote the penalty amount."""
    doc_id = str(uuid4())
    authority_clause = _item(
        doc_id, "Khoản 1 Điều 8",
        "1. Chủ tịch Ủy ban nhân dân cấp xã có thẩm quyền xử phạt vi phạm hành chính "
        "đối với các hành vi vi phạm.",
        rank=1, number="362/2026/NĐ-CP",
        title="Sửa đổi, bổ sung Nghị định về xử phạt vi phạm hành chính",
        tier="direct",
    )
    penalty_clause = _item(
        doc_id, "Khoản 1 Điều 3",
        "1. Phạt tiền từ 20.000.000 đồng đến 30.000.000 đồng đối với hành vi tiết lộ "
        "thông tin thống kê.",
        rank=2, number="362/2026/NĐ-CP",
        title="Sửa đổi, bổ sung Nghị định về xử phạt vi phạm hành chính",
        tier="direct",
    )
    composed = compose(
        question="Mức xử phạt vi phạm hành chính được quy định như thế nào?",
        phrases=["mức xử phạt vi phạm hành chính"],
        items=[authority_clause, penalty_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "20.000.000" in composed.answer.summary, composed.answer.summary


def test_phrase_coverage_prefers_matching_subject_and_warns_when_phrase_missing() -> None:
    """Domain-agnostic phrase coverage must pick matching subjects without hardcoded lists."""
    doc_a = str(uuid4())
    doc_b = str(uuid4())
    minister_clause = _item(
        doc_a, "Khoản 1 Điều 8",
        "1. Bộ trưởng Bộ Tài chính quyết định phê duyệt dự án đầu tư công theo thẩm quyền.",
        rank=1, number="10/2025/NĐ-CP",
        title="Nghị định quản lý dự án đầu tư công",
        tier="direct",
    )
    director_clause = _item(
        doc_b, "Khoản 2 Điều 12",
        "2. Giám đốc Sở Tài chính trình phê duyệt dự án nhóm B trên địa bàn quản lý.",
        rank=2, number="20/2025/NĐ-CP",
        title="Nghị định phân cấp quản lý đầu tư",
        tier="direct",
    )
    # When both exist, lead_doc switches to the document covering the asked phrase.
    composed_both = compose(
        question="Giám đốc Sở Tài chính có thẩm quyền gì đối với dự án nhóm B?",
        phrases=["giám đốc sở tài chính", "dự án nhóm b"],
        items=[minister_clause, director_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed_both.answer is not None
    assert "20/2025/NĐ-CP" in composed_both.answer.summary
    assert "Giám đốc Sở Tài chính" in composed_both.answer.summary

    # When only the non-matching subject exists, notes warn about the missing phrase.
    composed_missing = compose(
        question="Giám đốc Sở Tài chính có thẩm quyền gì đối với dự án nhóm B?",
        phrases=["giám đốc sở tài chính", "dự án nhóm b"],
        items=[minister_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed_missing.answer is not None
    assert any(
        "giám đốc sở tài chính" in note.lower() for note in composed_missing.answer.notes
    ), composed_missing.answer.notes





