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
    items[1]["effectivity"] = {"status": "active", "verification": "verified",
                               "verified_by": "reviewer", "verified_at": "2026-11-01"}
    composed = compose(
        question="Mức lương tối thiểu vùng I là bao nhiêu?",
        phrases=["mức lương tối thiểu"], items=items, rules=[], as_of=AS_OF,
    )
    answer = composed.answer
    assert answer is not None
    assert answer.points[0].startswith("Thông tư 399/2026/NĐ-CP")
    assert "5.700.000" in answer.points[0]
    assert "Văn bản đang có hiệu lực" in answer.summary
    assert "Trích đoạn đang áp dụng" in answer.points[0]
    assert "399/2026/NĐ-CP" in answer.summary


def test_related_number_cannot_lead_an_answer_from_the_same_document() -> None:
    document = str(uuid4())
    weak = _item(document, "Khoản 1 Điều 8", "Xe thuế suất bằng 0%.", rank=1)
    direct = _item(document, "Khoản 1 Điều 5", "Thuế suất thuế giá trị gia tăng là 5%.", rank=2)
    weak["document_version_id"] = direct["document_version_id"]
    weak["path"] = "000002:dieu:8"
    direct["effectivity"] = {"status": "active", "verification": "unverified"}
    for limit in (1, 4):
        result = compose(
            question="Mức thuế suất thuế giá trị gia tăng được quy định như thế nào?",
            phrases=["thuế giá trị gia tăng"], items=[weak, direct], rules=[],
            as_of=AS_OF, max_clauses=limit,
        )
        answer = result.answer
        assert answer and answer.outcome == "direct"
        assert "5%" in answer.summary and "0%" not in answer.summary
        assert "5%" in answer.points[0] and "Điều 8" not in answer.points[0]
        assert "đang có hiệu lực" not in answer.summary
        assert "đang áp dụng" not in answer.points[0]
        assert result.evidence[0].quote_exact == direct["quote_exact"]
        if limit == 4:
            assert result.documents[0].clauses[1].tier == "related"
            assert result.evidence[1].quote_exact == weak["quote_exact"]


def test_related_only_rate_is_not_repeated_in_the_summary() -> None:
    result = compose(
        question="Lãi suất tiền gửi là bao nhiêu?", phrases=["tiền gửi"],
        items=[_item(str(uuid4()), "Điều 2", "Lãi suất cho vay là 6%.")],
        rules=[], as_of=AS_OF,
    )
    assert result.answer and result.answer.outcome == "related_only"
    assert "6%" not in result.answer.summary
    assert result.evidence[0].quote_exact == "Lãi suất cho vay là 6%."


def test_direct_text_without_effectivity_does_not_assert_active_status() -> None:
    result = compose(
        question="Lãi suất tiền gửi là bao nhiêu?", phrases=["tiền gửi"],
        items=[_item(str(uuid4()), "Điều 3", "Lãi suất tiền gửi là 4,5%.")],
        rules=[], as_of=AS_OF,
    )
    assert result.answer and result.answer.outcome == "direct"
    assert "Trích đoạn trực tiếp" in result.answer.points[0]
    assert "đang áp dụng" not in result.answer.points[0]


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


def test_mismatched_table_label_does_not_inherit_the_scope() -> None:
    doc = str(uuid4())
    title = "Quy định mức lương tối thiểu"
    scope = _item(doc, "Điều 1", "Phạm vi điều chỉnh mức lương tối thiểu vùng.",
                  title=title, heading="Điều 1. Phạm vi điều chỉnh")
    unrelated = _item(doc, "Điều 8", "Nhóm I: 9.500.000 đồng; Nhóm II: 8.500.000 đồng.",
                      title=title, tier="related")
    result = compose(
        question="Lương tối thiểu vùng là bao nhiêu?", phrases=["lương tối thiểu vùng"],
        items=[scope, unrelated], rules=[], as_of=AS_OF,
    )
    assert result.answer and "9.500.000" not in result.answer.summary
    assert result.documents[0].clauses[1].tier == "related"


def test_penalty_authority_or_another_topic_is_not_an_applicable_amount() -> None:
    for title, text in (
        ("Quy định xử phạt vi phạm hành chính",
         "Chủ tịch có thẩm quyền phạt tiền đến 9.000.000 đồng."),
        ("Quy định về thủ tục khác", "Phạt tiền đến 9.000.000 đồng đối với một hành vi."),
    ):
        result = compose(
            question="Mức xử phạt vi phạm hành chính được quy định như thế nào?",
            phrases=["mức xử phạt vi phạm hành chính"],
            items=[_item(str(uuid4()), "Điều 4", text, title=title)], rules=[], as_of=AS_OF,
        )
        assert result.answer and result.answer.outcome == "related_only"
        assert "9.000.000" not in result.answer.summary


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


def test_effectivity_warning_only_fires_for_statutory_doc_types() -> None:
    """Reports, plans, resolutions, directives, consolidated texts skip unverified warnings."""
    for doc_type, number in (
        ("report", "125/BC-UBND"),
        ("plan", "18/KH-UBND"),
        ("official_letter", "12449/VPCP-KGVX"),
        ("resolution", "38/2026/NQ-HĐND"),
        ("directive", "01/2026/CT-TTg"),
        ("consolidated", "05/VBHN-BCA"),
    ):
        item = {
            **_item(
                str(uuid4()), "Mục 1", "1. Nội dung triển khai kế hoạch năm 2026.",
                number=number, title="Tài liệu triển khai", tier="direct",
            ),
            "doc_type": doc_type,
        }
        composed = compose(
            question="Nội dung triển khai năm 2026?",
            phrases=["triển khai"],
            items=[item],
            rules=[],
            as_of=AS_OF,
        )
        assert composed.answer is not None
        assert not any("chưa được xác minh" in note for note in composed.answer.notes), (
            doc_type, composed.answer.notes,
        )

    # Statutory types still emit the unverified effectivity note.
    for doc_type, number in (
        ("law", "10/2024/QH15"),
        ("decree", "15/2020/NĐ-CP"),
        ("circular", "97/2026/TT-BCA"),
        ("decision", "2336/QĐ-TTg"),
        ("ordinance", "02/2022/UBTVQH15"),
        ("decree_law", "10/SL"),
    ):
        item = {
            **_item(
                str(uuid4()), "Điều 1", "Điều 1. Quy định áp dụng.",
                number=number, title="Văn bản quy phạm", tier="direct",
            ),
            "doc_type": doc_type,
        }
        composed = compose(
            question="Quy định áp dụng như thế nào?",
            phrases=["quy định áp dụng"],
            items=[item],
            rules=[],
            as_of=AS_OF,
        )
        assert composed.answer is not None
        assert any("chưa được xác minh" in note for note in composed.answer.notes), (
            doc_type, composed.answer.notes,
        )

    # Even a plan explicitly marked REPLACED still warns the reader.
    from app.schemas import AmendmentStatus, EffectivityView

    replaced_plan = {
        **_item(
            str(uuid4()), "Mục 1", "1. Kế hoạch cũ năm 2025.",
            number="10/KH-UBND", title="Kế hoạch năm 2025", tier="direct",
        ),
        "doc_type": "plan",
        "effectivity": EffectivityView(
            status=AmendmentStatus.REPLACED,
            verification="verified",
            as_of_date=AS_OF,
        ),
    }
    composed_replaced = compose(
        question="Kế hoạch năm 2025?",
        phrases=["kế hoạch"],
        items=[replaced_plan],
        rules=[],
        as_of=AS_OF,
    )
    assert composed_replaced.answer is not None
    assert any("đã bị thay thế" in note for note in composed_replaced.answer.notes)


def test_overview_question_on_single_document_lists_article_headings() -> None:
    doc_id = str(uuid4())
    items = [
        _item(
            doc_id, "Điều 1. Sửa đổi khoản 2 Điều 2",
            "Điều 1. Sửa đổi khoản 2 Điều 2 về đơn vị thuộc cơ quan Bộ Công an.",
            rank=1, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung một số điều của Thông tư số 54/2019/TT-BCA",
            node_type="article", tier="direct",
        ),
        _item(
            doc_id, "Điểm c khoản 1 Điều 2",
            "Ví dụ tính trợ cấp một lần của đồng chí Trần Văn Nam: tiền lương 21.260.180 đồng.",
            rank=2, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung một số điều của Thông tư số 54/2019/TT-BCA",
            heading="Điều 2. Sửa đổi, bổ sung khoản 2, khoản 3 Điều 5",
            node_type="point", tier="direct",
        ),
        _item(
            doc_id, "Điều 3. Sửa đổi Điều 7",
            "Điều 3. Sửa đổi Điều 7 về trách nhiệm của Công an cấp xã.",
            rank=3, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung một số điều của Thông tư số 54/2019/TT-BCA",
            node_type="article", tier="direct",
        ),
    ]
    composed = compose(
        question="Thông tư 97/2026/TT-BCA sửa đổi, bổ sung những nội dung gì?",
        phrases=["sửa đổi", "bổ sung"],
        items=items,
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "các nội dung chính" in composed.answer.summary
    assert "Điều 1" in composed.answer.summary
    assert "Điều 2" in composed.answer.summary
    assert "Trần Văn Nam" not in composed.answer.summary


def test_integer_percentage_is_recognized_as_strong_figure_and_keeps_lead_doc() -> None:
    """Regression: integer percentages like '55%' must match _STRONG_FIGURE (no trailing \\b)."""
    decree = _item(
        str(uuid4()), "Khoản 1 Điều 3",
        "1. Mức phụ cấp công vụ bằng 55% mức lương hiện hưởng cộng phụ cấp chức vụ lãnh đạo.",
        rank=1, number="381/2026/NĐ-CP",
        title="Nghị định quy định chế độ phụ cấp công vụ",
        heading="Điều 3. Mức phụ cấp công vụ",
        tier="direct",
    )
    unrelated_decimal = _item(
        str(uuid4()), "Khoản 1 Điều 6",
        "Công tác tại vùng cao, vùng sâu có hệ số phụ cấp khu vực từ mức 0,5 trở lên.",
        rank=2, number="01/VBHN-BCA",
        title="Văn bản hợp nhất về chế độ nghỉ phép",
        heading="Điều 6. Đối tượng hưởng phụ cấp đi đường",
        tier="direct",
    )
    composed = compose(
        question="Phụ cấp công vụ được quy định mức bao nhiêu?",
        phrases=["phụ cấp công vụ"],
        items=[decree, unrelated_decimal],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "381/2026/NĐ-CP" in composed.answer.summary
    assert "55%" in composed.answer.summary
    assert "01/VBHN-BCA" not in composed.answer.summary


def test_figure_fallback_does_not_jump_to_off_topic_document() -> None:
    """When rank-1 covers the asked subject without a figure, don't jump to an off-topic figure."""
    on_topic_no_figure = _item(
        str(uuid4()), "Khoản 1 Điều 4",
        "1. Phụ cấp công vụ được chi trả cùng kỳ lương hàng tháng theo quy định hiện hành.",
        rank=1, number="381/2026/NĐ-CP",
        title="Nghị định quy định chế độ phụ cấp công vụ",
        tier="direct",
    )
    off_topic_with_figure = _item(
        str(uuid4()), "Khoản 1 Điều 6",
        "Công tác tại vùng cao có hệ số phụ cấp khu vực từ mức 0,5 trở lên.",
        rank=2, number="01/VBHN-BCA",
        title="Văn bản hợp nhất về chế độ nghỉ phép",
        tier="direct",
    )
    composed = compose(
        question="Phụ cấp công vụ được quy định mức bao nhiêu?",
        phrases=["phụ cấp công vụ"],
        items=[on_topic_no_figure, off_topic_with_figure],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "381/2026/NĐ-CP" in composed.answer.summary
    assert "01/VBHN-BCA" not in composed.answer.summary


def test_duration_clause_matching_subject_beats_off_topic_money_clause() -> None:
    """Fix #2: an on-topic duration figure must beat an off-topic strong money figure."""
    doc_id = str(uuid4())
    money_clause = _item(
        doc_id, "Khoản 1 Điều 3",
        "1. Phạt tiền từ 20.000.000 đồng đến 30.000.000 đồng đối với hành vi "
        "tiết lộ thông tin thống kê.",
        rank=1, number="362/2026/NĐ-CP",
        title="Nghị định sửa đổi Nghị định xử phạt thống kê",
        tier="direct",
    )
    duration_clause = _item(
        doc_id, "Điểm a khoản 2 Điều 1",
        "a) Thời hạn thi hành biện pháp khắc phục hậu quả là 10 ngày làm việc "
        "kể từ ngày nhận quyết định.",
        rank=2, number="362/2026/NĐ-CP",
        title="Nghị định sửa đổi Nghị định xử phạt thống kê",
        tier="direct",
    )
    composed = compose(
        question=(
            "Thời hạn thi hành biện pháp khắc phục hậu quả theo Nghị định "
            "362/2026/NĐ-CP là bao nhiêu ngày làm việc?"
        ),
        phrases=["thời hạn thi hành biện pháp khắc phục hậu quả"],
        items=[money_clause, duration_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "10 ngày" in composed.answer.summary
    assert "20.000.000" not in composed.answer.summary


def test_non_figure_question_does_not_jump_to_fee_window() -> None:
    """Fix #3: non-figure questions keep the leading answer instead of sliding to a fee."""
    clause = _item(
        str(uuid4()), "Khoản 4 Điều 11",
        "Thủ tục: Cấp Giấy phép xuất khẩu pháo hoa nổ. Cục Cảnh sát quản lý "
        "hành chính về trật tự xã hội, Bộ Công an có thẩm quyền tiếp nhận hồ sơ. "
        + ("Trình tự thực hiện: nộp hồ sơ đề nghị theo quy định hiện hành. " * 4)
        + "4.8. Lệ phí (nếu có): 150.000 đồng/1 giấy.",
        rank=1, number="5625/QD-BCA-C06",
        title="Danh mục thủ tục hành chính",
        tier="direct",
    )
    composed = compose(
        question="Thủ tục cấp Giấy phép xuất khẩu pháo hoa nổ thực hiện tại cơ quan nào?",
        phrases=["giấy phép xuất khẩu pháo hoa nổ"],
        items=[clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "Cục Cảnh sát quản lý hành chính" in composed.answer.summary
    assert "150.000" not in composed.answer.summary


def test_overview_skips_dotted_form_template_headings() -> None:
    """Fix #4: overview summary must exclude blank-line form headings."""
    doc_id = str(uuid4())
    items = [
        _item(
            doc_id, "Điểm c khoản 1 Điều 2",
            "Sửa đổi, bổ sung khoản 2, khoản 3 Điều 5 về danh mục nghề nặng nhọc.",
            rank=1, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung Thông tư 54/2019/TT-BCA",
            heading="Điều 2. Sửa đổi, bổ sung khoản 2, khoản 3 Điều 5",
            tier="direct",
        ),
        _item(
            doc_id, "Khoản 5 Điều 1",
            "5. Trợ cấp một lần: .............................đồng",
            rank=2, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung Thông tư 54/2019/TT-BCA",
            heading=(
                "Điều 1: Đồng chí (Ông/bà)......................................."
                "Sinh ngày.............."
            ),
            tier="direct",
        ),
        _item(
            doc_id, "Khoản 2 Điều 3",
            "Cơ quan tổ chức cán bộ tiến hành thẩm định hồ sơ.",
            rank=3, number="97/2026/TT-BCA",
            title="Thông tư sửa đổi, bổ sung Thông tư 54/2019/TT-BCA",
            heading="Điều 3. Sửa đổi Điều 7",
            tier="direct",
        ),
    ]
    composed = compose(
        question="Thông tư 97/2026/TT-BCA sửa đổi, bổ sung những nội dung gì?",
        phrases=["sửa đổi", "bổ sung"],
        items=items,
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "Điều 2" in composed.answer.summary
    assert "Điều 3" in composed.answer.summary
    assert "...." not in composed.answer.summary
    assert "Ông/bà" not in composed.answer.summary


def test_periodic_schedule_satisfies_deadline_aspect() -> None:
    """Periodic inspection ('định kỳ 06 tháng 01 lần') must satisfy the thoi_han aspect."""
    clause = _item(
        str(uuid4()), "Mục 3.3.3",
        "3.3.3. Pháo hoa nổ thành phẩm vào cuối hạn sử dụng và định kỳ 06 tháng 01 lần "
        "sau hạn sử dụng phải kiểm tra, đánh giá chất lượng.",
        rank=1, number="125/2021/TT-BCA",
        title="Quy chuẩn an toàn pháo hoa",
        tier="direct",
    )
    composed = compose(
        question="Pháo hoa nổ thành phẩm sau hạn sử dụng phải kiểm tra định kỳ bao lâu một lần?",
        phrases=["pháo hoa nổ thành phẩm", "kiểm tra định kỳ"],
        items=[clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert composed.answer.outcome == "direct"
    assert "06 tháng" in composed.answer.summary


def test_non_figure_best_excerpt_keeps_ranked_substantive_clause_over_scope() -> None:
    """Non-figure questions must not let a scope clause override the #1 substantive clause."""
    doc_id = str(uuid4())
    authority_clause = _item(
        doc_id, "Mục 4",
        "Thẩm quyền thông báo: Chủ tịch UBND các cấp, Trưởng Công an huyện có thẩm quyền "
        "ra thông báo về người vi phạm giao thông.",
        rank=1, number="22/2007/TT-BCA-C11",
        title="Thông tư hướng dẫn thông báo vi phạm giao thông",
        tier="direct",
    )
    scope_clause = _item(
        doc_id, "Mục 1",
        "1. Phạm vi điều chỉnh, đối tượng áp dụng: Thông tư này hướng dẫn nguyên tắc, "
        "phương pháp, thẩm quyền thông báo người có hành vi vi phạm hành chính về trật tự, "
        "an toàn giao thông.",
        rank=2, number="22/2007/TT-BCA-C11",
        title="Thông tư hướng dẫn thông báo vi phạm giao thông",
        tier="direct",
    )
    composed = compose(
        question=(
            "Những ai có thẩm quyền ra thông báo về người có hành vi vi phạm hành chính "
            "về trật tự, an toàn giao thông theo Thông tư 22/2007/TT-BCA-C11?"
        ),
        phrases=["thẩm quyền ra thông báo"],
        items=[authority_clause, scope_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "Chủ tịch UBND" in composed.answer.summary
    assert "Phạm vi điều chỉnh" not in composed.answer.summary


def test_effectivity_question_prioritizes_effectivity_and_replacement_article() -> None:
    """Asking what a document replaces or when it takes effect must pick Điều Hiệu lực thi hành."""
    doc_id = str(uuid4())
    impl_clause = _item(
        doc_id, "Khoản 2 Điều 13",
        "2. Thủ trưởng Công an các đơn vị, địa phương có trách nhiệm phổ biến, quán triệt "
        "Thông tư này đến toàn thể cán bộ, chiến sĩ.",
        rank=1, number="44/2021/TT-BCA",
        title="Thông tư về thực hiện dân chủ trong tuyển sinh",
        heading="Điều 13. Tổ chức thực hiện",
        tier="direct",
    )
    eff_clause = _item(
        doc_id, "Điều 12",
        "Điều 12. Hiệu lực thi hành từ ngày 16 tháng 6 năm 2021 và thay thế "
        "Thông tư 03/2010/TT-BCA.",
        rank=2, number="44/2021/TT-BCA",
        title="Thông tư về thực hiện dân chủ trong tuyển sinh",
        heading="Điều 12. Hiệu lực thi hành",
        tier="direct",
    )
    composed = compose(
        question="Thông tư 44/2021/TT-BCA thay thế văn bản nào và có hiệu lực từ ngày nào?",
        phrases=["thay thế", "hiệu lực"],
        items=[impl_clause, eff_clause],
        rules=[],
        as_of=AS_OF,
    )
    assert composed.answer is not None
    assert "03/2010/TT-BCA" in composed.answer.summary
    assert "16 tháng 6 năm 2021" in composed.answer.summary










def test_future_and_suspended_clauses_do_not_displace_applicable_sibling() -> None:
    doc = str(uuid4())
    items = []
    for rank, status in enumerate(("not_yet_effective", "suspended", "active"), 1):
        item = _item(doc, f"Điều {rank}", f"Mức phụ cấp là {rank} triệu đồng.", rank=rank)
        item["effectivity"] = {"level": "node", "status": status}
        items.append(item)
    result = compose(question="Mức phụ cấp?", phrases=["phụ cấp"], items=items,
                     rules=[], as_of=AS_OF)
    assert [c.label for c in result.documents[0].clauses if c.tier == "direct"] == ["Điều 3"]
    assert result.answer and "3 triệu" in result.answer.summary
    future = compose(question="Mức phụ cấp?", phrases=[], items=items[:1], rules=[], as_of=AS_OF)
    assert future.answer and future.answer.outcome == "related_only"
    assert future.documents[0].clauses[0].tier == "related"


def test_land_use_time_depends_on_heading_period_and_effectivity() -> None:
    old, new = str(uuid4()), str(uuid4())
    heading = "Cấp Giấy chứng nhận cho hộ gia đình sử dụng đất không có giấy tờ"
    a = _item(old, "Điều 101", heading, node_type="article")
    b = _item(new, "Điều 138", heading, node_type="article")
    other = _item(new, "Điều 96", "Bồi thường về đất nông nghiệp", node_type="article")

    def clause(parent: dict, label: str, period: str) -> dict:
        item = _item(parent["document_id"], label,
                     f"Hộ gia đình sử dụng đất {period}, không có tranh chấp "
                     "thì được cấp Giấy chứng nhận quyền sử dụng đất.", tier="related")
        return {**item, "parent_id": parent["node_id"]}

    cutoff = "trước ngày 01 tháng 7 năm 2004"
    items = [other, clause(other, "Khoản 3 Điều 96", cutoff),
             a, clause(a, "Khoản 2 Điều 101", cutoff), b,
             clause(b, "Khoản 1 Điều 138", "trước ngày 18 tháng 12 năm 1980"),
             clause(b, "Khoản 3 Điều 138",
                    "từ ngày 15 tháng 10 năm 1993 đến trước ngày 01 tháng 7 năm 2014")]
    question = ("Hộ gia đình sử dụng đất ổn định từ năm 2008, không có giấy tờ, "
                "không vi phạm, không tranh chấp. Chỉ xét mốc thời gian sử dụng đất "
                "để cấp giấy chứng nhận lần đầu?")
    for day, old_status, new_status, label, expected in [
        (date(2024, 7, 31), "active", "not_yet_effective", "Khoản 2 Điều 101", "nằm ngoài"),
        (date(2024, 8, 1), "replaced", "unknown", "Khoản 3 Điều 138", "nằm trong"),
    ]:
        for item in items:
            item["effectivity"] = {
                "status": old_status if item["document_id"] == old else new_status,
            }
        result = compose(question=question, phrases=[], items=items, rules=[], as_of=day)
        assert result.answer and result.answer.outcome == "direct"
        assert label in result.answer.summary and expected in result.answer.summary
        direct = [c.label for d in result.documents for c in d.clauses if c.tier == "direct"]
        assert direct == [label]
        assert "chưa xác minh" in result.answer.summary
        assert all("Điều 96" not in e.label for e in result.evidence)


def test_pending_land_application_requires_transitional_evidence() -> None:
    doc = str(uuid4())
    question = ("Hồ sơ cấp giấy chứng nhận quyền sử dụng đất đã được tiếp nhận "
                "trước ngày luật có hiệu lực thì xử lý thế nào?")
    ordinary = _item(doc, "Điều 9", "Cấp giấy chứng nhận quyền sử dụng đất theo thời điểm.")
    transition = _item(doc, "Khoản 2 Điều 256",
                       "Hồ sơ cấp Giấy chứng nhận quyền sử dụng đất đã được tiếp nhận "
                       "nhưng chưa cấp khi luật có hiệu lực thì tiếp tục giải quyết.")
    result = compose(question=question, phrases=[], items=[ordinary, transition],
                     rules=[], as_of=AS_OF)
    assert result.answer and "chuyển tiếp" in result.answer.summary
    assert [e.label for e in result.evidence] == ["Khoản 2 Điều 256"]
    assert result.evidence[0].quote_exact == transition["quote_exact"]
