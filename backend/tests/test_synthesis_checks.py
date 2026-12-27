"""G4 code checks on AI-written points (design §7) and G3 item reading.  HƯ CẤU text."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

from app.effectivity.extract import parse_amend_item
from app.synthesis.checks import check_point, verify_claim

EVIDENCE = {
    "n1": "99/2030/TT-BCA\nKhoản 2 Điều 5\nHồ sơ gồm 02 bản sao, nộp trong thời hạn 10 ngày "
          "làm việc kể từ ngày 01/7/2030.",
    "n2": "99/2030/TT-BCA\nĐiều 6\nCơ quan tiếp nhận kiểm tra hồ sơ.",
}


def test_point_must_cite_given_evidence() -> None:
    assert not check_point("Hồ sơ gồm 02 bản sao.", [], EVIDENCE).keep
    assert not check_point("Hồ sơ gồm 02 bản sao.", ["n9"], EVIDENCE).keep


def test_numbers_dates_and_parts_must_be_in_cited_evidence() -> None:
    ok = check_point("Theo khoản 2 Điều 5, hồ sơ nộp trong 10 ngày làm việc từ 01/7/2030.",
                     ["n1"], EVIDENCE)
    assert (ok.keep, ok.status) == (True, "verified")
    wrong_number = check_point("Hồ sơ nộp trong 15 ngày làm việc.", ["n1"], EVIDENCE)
    assert (wrong_number.keep, wrong_number.status) == (True, "unverified")
    wrong_part = check_point("Điều 7 quy định việc kiểm tra hồ sơ.", ["n2"], EVIDENCE)
    assert wrong_part.status == "unverified"
    wrong_source = check_point("Hồ sơ nộp trong 10 ngày làm việc.", ["n2"], EVIDENCE)
    assert wrong_source.status == "unverified"


def test_business_conclusions_are_dropped_outside_quotes() -> None:
    assert not check_point("Trường hợp này đủ điều kiện được cấp.", ["n1"], EVIDENCE).keep
    assert not check_point("Cơ quan phải xử lý ngay hồ sơ.", ["n2"], EVIDENCE).keep
    quoted = check_point("Căn cứ ghi “phải xử lý” trong khoản 2 Điều 5.", ["n1"], EVIDENCE)
    assert quoted.keep


def test_amending_items_map_to_clause_targets() -> None:
    assert parse_amend_item("2. Sửa đổi khoản 2 Điều 4 như sau: “2. ...”") == [
        ("modify", "khoản 2 Điều 4")]
    assert parse_amend_item(
        "5. Sửa đổi khoản 3 và bổ sung khoản 4, khoản 5 vào Điều 9 như sau:") == [
        ("modify", "khoản 3 Điều 9"), ("add", "Điều 9")]
    assert parse_amend_item("4. Bổ sung khoản 6 vào sau khoản 5 Điều 6 như sau:") == [
        ("add", "Điều 6")]
    assert parse_amend_item("14. Bãi bỏ Điều 12 quy định về việc HƯ CẤU.") == [
        ("repeal", "Điều 12")]
    assert parse_amend_item(
        "13. Thay thế cụm từ “A” bằng cụm từ “B” tại điểm c khoản 1 Điều 15 và điểm c "
        "khoản 1 Điều 16.") == [("modify", "điểm c khoản 1 Điều 15"),
                                ("modify", "điểm c khoản 1 Điều 16")]
    assert parse_amend_item("1. Thông tư này quy định HƯ CẤU.") == []

# ---------------------------------------------------------------------------
# L08: a negated claim is judged against the closest source sentence
# ---------------------------------------------------------------------------

def test_reversed_negation_against_positive_clause_is_dropped() -> None:
    from app.synthesis.checks import ClaimEvidence, verify_claim

    quote = (
        "Mức lương tối thiểu tháng đối với người lao động làm việc đủ thời giờ "
        "là 5.700.000 đồng."
    )
    evidence = {"e1": ClaimEvidence(given=quote, quote=quote)}

    reversed_claim = verify_claim(
        "Văn bản này không quy định mức lương tối thiểu tháng.", ["e1"], evidence
    )
    assert reversed_claim.keep is False
    assert "NEGATION_REVERSED" in reversed_claim.reasons

    positive_claim = verify_claim(
        "Mức lương tối thiểu tháng là 5.700.000 đồng.", ["e1"], evidence
    )
    assert "NEGATION_REVERSED" not in positive_claim.reasons


def test_negation_is_accepted_when_the_closest_sentence_is_negative() -> None:
    from app.synthesis.checks import ClaimEvidence, verify_claim

    quote = "Cơ quan nhà nước không quy định mức phí này đối với hộ gia đình."
    evidence = {"e1": ClaimEvidence(given=quote, quote=quote)}
    claim = verify_claim(
        "Văn bản không quy định mức phí đối với hộ gia đình.", ["e1"], evidence
    )
    assert "NEGATION_REVERSED" not in claim.reasons


# ---------------------------------------------------------------------------
# L24/S01: broken OCR fragments never reach the model as normal evidence
# ---------------------------------------------------------------------------

JUNK_LINE = "chê độ bôi dưỡng bang hiện vật < / =- / Ss 1Š B6 2Š „¤¦¨ ################"
OCR_CLAUSE = (
    "Điều 3. Chế độ bồi dưỡng bằng hiện vật\n"
    "1. Người lao động làm việc trong điều kiện có yếu tố nguy hiểm được hưởng chế độ "
    "bồi dưỡng bằng hiện vật.\n"
    f"{JUNK_LINE}\n"
    "2. Mức bồi dưỡng bằng hiện vật được tính theo ngày làm việc thực tế."
)


def test_ocr_noise_lines_are_recognised_and_dropped() -> None:
    from app.synthesis.checks import ocr_noise_line, strip_ocr_noise

    assert ocr_noise_line(JUNK_LINE)
    cleaned = strip_ocr_noise(OCR_CLAUSE)
    assert JUNK_LINE not in cleaned
    # Every readable line survives: nothing is corrected, only the broken one is cut.
    assert "Điều 3. Chế độ bồi dưỡng bằng hiện vật" in cleaned
    assert "Người lao động làm việc trong điều kiện có yếu tố nguy hiểm" in cleaned
    assert "Mức bồi dưỡng bằng hiện vật được tính theo ngày làm việc thực tế" in cleaned


def test_framed_tables_retain_exact_cells_without_exempting_ocr_garbage() -> None:
    from app.synthesis.checks import strip_ocr_noise

    first = "| Mục | Giá trị | Ghi chú |\n| --- | --- | --- |\n| | 0007 | 3,2% |\n| Nhóm | 0 | |"
    second = "| Mã | Tổng |\n|---|---|\n| 01 | 0 |"
    text = f"Tiêu đề\n{first}\n{second}\nKết thúc"
    assert strip_ocr_noise(text) == text
    escaped = second.replace("01", r"0\|1")
    assert strip_ocr_noise(escaped) == escaped
    assert not strip_ocr_noise("| Mục | Giá trị |\n| 0 | 12 |")
    assert not strip_ocr_noise("| Mục | Giá trị |\n|---|---|\n| 1 | 2 | 3 |")
    assert not strip_ocr_noise(f"| Mục | Giá trị |\n|---|---|\n| {JUNK_LINE} | 1 |")
    assert strip_ocr_noise(f"{JUNK_LINE}\n{first}\n{JUNK_LINE}") == first


def test_normal_vietnamese_text_is_never_mistaken_for_noise() -> None:
    from app.synthesis.checks import ocr_noise_line

    normal = (
        "Hồ sơ gồm 02 bản sao, nộp trong thời hạn 10 ngày làm việc kể từ ngày 01/7/2030.",
        "CÔNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",  # an all-caps header is legal text
        "BỘ CÔNG AN",
        "Số: 12/2026/TT-BCA",
        "a) Vùng I: 5.700.000 đồng/tháng;",
        "Tỷ lệ 12,5% theo Nghị định 399/2026/NĐ-CP và Thông tư 24/2026/TT-BYT.",
        "QH15 thông qua ngày 20/11/2026.",
    )
    for line in normal:
        assert not ocr_noise_line(line), line


def test_ocr_junk_cannot_be_quoted_back_as_a_claim() -> None:
    """The model is shown the clause without the broken fragment, so it cannot cite it."""

    from app.storage.relevance import analyze_terms, word_plan
    from app.synthesis import focused
    from app.synthesis.focus import analyze_question

    node, document = str(uuid4()), str(uuid4())
    view = {
        "node_id": node, "document_id": document, "document_version_id": str(uuid4()),
        "document_number": "24/2026/TT-BYT", "title": "Thông tư chế độ bồi dưỡng HƯ CẤU",
        "doc_type": "circular", "issuing_body": None, "publication_date": None,
        "source_format": "pdf", "original_filename": "x.pdf", "label": "Khoản 1 Điều 3",
        "heading": None, "node_type": "clause", "path": "", "page": 1, "page_end": 1,
        "quote_exact": OCR_CLAUSE,
        "excerpt": {"start": 0, "end": len(OCR_CLAUSE), "text": OCR_CLAUSE,
                    "truncated_before": False, "truncated_after": False, "highlights": []},
        "viewer_url": "/v", "original_url": "/o", "source_hash": "h", "effectivity": None,
        "tier": "direct", "match": "phrase", "matched_terms": [], "listing": False,
        "relevance": 1.0, "extraction_method": "local_ocr",
    }
    focus = analyze_question("chế độ bồi dưỡng bằng hiện vật")
    terms = analyze_terms(focus.subject_text)
    plan = focused.build_plan(
        focus,
        focused.classify(focus, [(view, {"exact": 1})], terms,
                         word_plan(terms, {unit.tokens: 1.0 for unit in terms.units})),
        rules=[], relations={}, as_of=date(2030, 1, 1),
        max_per_batch=focused.BATCH_CLAUSES, ocr_nodes={node},
    )
    evidence = plan.claim_evidence[f"ev_{node}"]
    assert JUNK_LINE not in evidence.given
    assert JUNK_LINE not in evidence.quote
    assert "Ss" not in evidence.quote and "1Š" not in evidence.quote
    # The claim layer then rejects a point that quotes the junk back verbatim.
    quoted_junk = verify_claim(
        f"Điều 3 ghi “{JUNK_LINE}”.", [f"ev_{node}"], plan.claim_evidence, focus=focus,
    )
    assert not quoted_junk.keep and quoted_junk.reasons == ("QUOTE_NOT_IN_EVIDENCE",)
    readable = verify_claim(
        "Người lao động làm việc trong điều kiện có yếu tố nguy hiểm được hưởng chế độ bồi "
        "dưỡng bằng hiện vật.", [f"ev_{node}"], plan.claim_evidence, focus=focus,
    )
    assert readable.keep


def test_a_clause_left_with_no_readable_text_is_not_sent_to_the_model() -> None:
    """A document whose clause is junk only drops that clause; batching stays consistent."""

    from app.storage.relevance import analyze_terms, word_plan
    from app.synthesis import focused
    from app.synthesis.focus import analyze_question

    document, readable_node = str(uuid4()), str(uuid4())
    junk_node = str(uuid4())

    def view(node: str, text: str, label: str) -> dict:
        return {
            "node_id": node, "document_id": document, "document_version_id": str(uuid4()),
            "document_number": "24/2026/TT-BYT", "title": "Thông tư chế độ bồi dưỡng HƯ CẤU",
            "doc_type": "circular", "issuing_body": None, "publication_date": None,
            "source_format": "pdf", "original_filename": "x.pdf", "label": label,
            "heading": None, "node_type": "clause", "path": "", "page": 1, "page_end": 1,
            "quote_exact": text, "excerpt": {"start": 0, "end": len(text), "text": text,
                                            "truncated_before": False,
                                            "truncated_after": False, "highlights": []},
            "viewer_url": "/v", "original_url": "/o", "source_hash": "h",
            "effectivity": None, "tier": "direct", "match": "phrase", "matched_terms": [],
            "listing": False, "relevance": 1.0, "extraction_method": "local_ocr",
        }

    views = [view(readable_node, "1. Chế độ bồi dưỡng bằng hiện vật áp dụng cho người lao "
                                  "động làm nghề nặng nhọc.", "Khoản 1 Điều 1"),
             view(junk_node, "Ss 1Š B6 2Š „¤¦¨ ################", "Khoản 2 Điều 2")]
    focus = analyze_question("chế độ bồi dưỡng bằng hiện vật")
    terms = analyze_terms(focus.subject_text)
    plan = focused.build_plan(
        focus,
        focused.classify(focus, [(item, {"exact": 1}) for item in views], terms,
                         word_plan(terms, {unit.tokens: 1.0 for unit in terms.units})),
        rules=[], relations={}, as_of=date(2030, 1, 1),
        max_per_batch=focused.BATCH_CLAUSES, ocr_nodes={junk_node},
    )
    assert list(plan.claim_evidence) == [f"ev_{readable_node}"]
    # Whatever a batch asks for is in the prompt: no evidence id the model was not given.
    ids = plan.batch_evidence(0)
    assert f"ev_{junk_node}" not in ids
    assert all(item in plan.prompt_items for item in ids)
    # And the shown document no longer lists the clause that was removed.
    assert [clause.evidence_id for document_ in plan.documents
            for clause in document_.clauses] == [f"ev_{readable_node}"]


def test_plan_of_only_unreadable_ocr_says_so_instead_of_calling_the_model_down() -> None:
    """Every matched clause is junk: no batch, no model call, an honest message."""

    from app.storage.relevance import analyze_terms, word_plan
    from app.synthesis import focused
    from app.synthesis.focus import analyze_question

    node, document = str(uuid4()), str(uuid4())
    text = "Ss 1Š B6 2Š „¤¦¨ ################"
    view = {
        "node_id": node, "document_id": document, "document_version_id": str(uuid4()),
        "document_number": "24/2026/TT-BYT", "title": "Thông tư chế độ bồi dưỡng HƯ CẤU",
        "doc_type": "circular", "issuing_body": None, "publication_date": None,
        "source_format": "pdf", "original_filename": "x.pdf", "label": "Khoản 1 Điều 3",
        "heading": None, "node_type": "clause", "path": "", "page": 1, "page_end": 1,
        "quote_exact": text, "excerpt": {"start": 0, "end": len(text), "text": text,
                                        "truncated_before": False, "truncated_after": False,
                                        "highlights": []},
        "viewer_url": "/v", "original_url": "/o", "source_hash": "h", "effectivity": None,
        "tier": "direct", "match": "phrase", "matched_terms": [], "listing": False,
        "relevance": 1.0, "extraction_method": "local_ocr",
    }
    focus = analyze_question("chế độ bồi dưỡng bằng hiện vật")
    terms = analyze_terms(focus.subject_text)
    plan = focused.build_plan(
        focus,
        focused.classify(focus, [(view, {"exact": 1})], terms,
                         word_plan(terms, {unit.tokens: 1.0 for unit in terms.units})),
        rules=[], relations={}, as_of=date(2030, 1, 1),
        max_per_batch=focused.BATCH_CLAUSES, ocr_nodes={node},
    )
    assert plan.claim_evidence == {} and plan.batches == []
    answer = focused.response(focused.FocusState(plan=plan), result_set_id="rs",
                              disclaimer="d")["answer"]
    assert answer["status"] == "no_evidence"
    assert "bản scan bị lỗi" in answer["lead"]["text"]


def test_focus_recognizes_report_and_plan_aspects_without_breaking_legal() -> None:
    from app.synthesis.focus import analyze_question

    q_figures = analyze_question("Chỉ tiêu kinh phí và kết quả đạt được của dự án chuyển đổi số")
    assert "chi_tieu_so_lieu" in {a.code for a in q_figures.aspects}
    assert not q_figures.strict

    q_progress = analyze_question("Tiến độ và lộ trình kế hoạch triển khai hạ tầng số")
    assert "tien_do_ke_hoach" in {a.code for a in q_progress.aspects}

    q_issues = analyze_question("Tồn tại, hạn chế và kiến nghị trong báo cáo quý I")
    assert "ton_tai_kien_nghi" in {a.code for a in q_issues.aspects}

    q_tasks = analyze_question("Nhiệm vụ trọng tâm và đơn vị chủ trì triển khai")
    assert "nhiem_vu_phan_cong" in {a.code for a in q_tasks.aspects}

    # Existing legal strict aspect remains intact.
    q_legal = analyze_question("Mức phạt tiền vi phạm nồng độ cồn")
    assert "muc_phat" in {a.code for a in q_legal.aspects}
    assert q_legal.strict


def test_focused_prompt_profile_adapts_for_reports_and_mixed_evidence() -> None:
    from app.storage.relevance import analyze_terms, word_plan
    from app.synthesis import focused
    from app.synthesis.focus import analyze_question

    assert focused.select_prompt_profile(["decree", "circular"]) == "normative"
    assert focused.select_prompt_profile(["report", "plan"]) == "administrative"
    assert focused.select_prompt_profile(["decree", "report"]) == "mixed"

    node, document = str(uuid4()), str(uuid4())
    text = "Mục 1.1. Tổng kinh phí giải ngân quý I/2026 đạt 12,5 tỷ đồng (85% kế hoạch)."
    view = {
        "node_id": node, "document_id": document, "document_version_id": str(uuid4()),
        "document_number": "125/BC-UBND", "title": "Báo cáo tình hình thực hiện quý I/2026",
        "doc_type": "report", "issuing_body": "UBND tỉnh", "publication_date": date(2026, 4, 5),
        "source_format": "pdf", "original_filename": "bc.pdf", "label": "Mục 1.1",
        "heading": "I. Tình hình thực hiện", "node_type": "section", "path": "000002:muc:I/muc:1.1",
        "page": 1, "page_end": 1, "quote_exact": text,
        "excerpt": {"start": 0, "end": len(text), "text": text,
                    "truncated_before": False, "truncated_after": False, "highlights": []},
        "viewer_url": "/v", "original_url": "/o", "source_hash": "h", "effectivity": None,
        "tier": "direct", "match": "phrase", "matched_terms": [], "listing": False,
        "relevance": 1.0, "extraction_method": "native_pdf",
    }
    focus = analyze_question("kinh phí giải ngân quý I/2026")
    terms = analyze_terms(focus.subject_text)
    plan = focused.build_plan(
        focus,
        focused.classify(focus, [(view, {"exact": 1})], terms,
                         word_plan(terms, {unit.tokens: 1.0 for unit in terms.units})),
        rules=[], relations={}, as_of=date(2026, 12, 7),
        max_per_batch=focused.BATCH_CLAUSES,
    )
    ev_id = f"ev_{node}"
    assert "hieu_luc" not in plan.prompt_items[ev_id]
    assert plan.prompt_items[ev_id]["ngay_ban_hanh"] == "2026-04-05"
    messages, _ = focused.messages_for(plan, [ev_id], [], want_summary=True)
    assert messages[0]["content"] == focused.ADMINISTRATIVE_SYSTEM_PROMPT

    # Deterministic checks still reject fabricated figures on administrative reports.
    bad = verify_claim(
        "Tổng kinh phí giải ngân đạt 99 tỷ đồng trong quý I/2026.",
        [ev_id], plan.claim_evidence, focus=focus,
    )
    assert not bad.keep
    assert "NUMBER_NOT_IN_EVIDENCE" in bad.reasons
