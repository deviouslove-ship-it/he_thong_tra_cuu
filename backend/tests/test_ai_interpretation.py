"""Diễn giải AI: question focus, evidence selection and every claim check layer.

All legal text here is HƯ CẤU (invented for the test); no real document is quoted.
"""

from __future__ import annotations

import json
from datetime import date
from uuid import uuid4

from app.storage.relevance import analyze_terms, word_plan
from app.synthesis import focused
from app.synthesis.checks import ClaimEvidence, clean_text, verify_claim
from app.synthesis.focus import analyze_question, aspects_in, mentions_focus

ALCOHOL_TEST = ("d) Sử dụng thiết bị kỹ thuật nghiệp vụ để kiểm tra nồng độ cồn đối với người "
                "điều khiển phương tiện liên quan đến vụ tai nạn giao thông tại hiện trường;")
FIRE_LIST = ("c) Các cơ sở kinh doanh không phải nộp tài liệu về phòng cháy và chữa cháy, gồm: "
             "kinh doanh dịch vụ đặt cược; kinh doanh thiết bị kiểm tra nồng độ cồn;")
PENALTY = ("1. Phạt tiền từ 2.000.000 đồng đến 3.000.000 đồng đối với hành vi điều khiển xe "
           "trên đường mà trong máu có nồng độ cồn vượt quá mức quy định.")


def evidence(text: str, *aspects: str, verified: bool = False) -> ClaimEvidence:
    return ClaimEvidence(given=f"99/2030/TT-BCA\nKhoản 1 Điều 5\n{text}", quote=text,
                         effectivity_verified=verified, aspects=frozenset(aspects))


# ------------------------------------------------------------------ focus
def test_question_aspect_and_subject_are_separated() -> None:
    alcohol = analyze_question("Xử phạt về nồng độ cồn")
    assert [item.code for item in alcohol.aspects] == ["xu_phat"]
    assert alcohol.subject == ("nồng độ cồn",) and alcohol.strict
    amount = analyze_question("Mức phạt khi không đội mũ bảo hiểm")
    assert [item.code for item in amount.aspects] == ["muc_phat"]  # hides the general one
    appoint = analyze_question("Thủ tục bổ nhiệm, miễn nhiệm trong Công an nhân dân")
    assert [item.code for item in appoint.aspects] == ["thu_tuc"] and not appoint.strict
    assert appoint.subject == ("bổ nhiệm", "miễn nhiệm", "công an nhân dân")
    both = analyze_question("Thẩm quyền xử phạt vi phạm hành chính trong lĩnh vực thống kê")
    assert {item.code for item in both.aspects} == {"xu_phat", "tham_quyen"}
    deadline = analyze_question("Thời hạn thụ lý khiếu nại là bao lâu?")
    assert [item.code for item in deadline.aspects] == ["thoi_han"]
    assert deadline.subject == ("thụ lý khiếu nại",)
    effect = analyze_question("Thông tư quy định quy tắc ứng xử còn hiệu lực không")
    assert [item.code for item in effect.aspects] == ["hieu_luc"]
    plain = analyze_question("chế độ báo cáo định kỳ")
    assert plain.aspects == () and plain.subject == ("chế độ báo cáo định kỳ",)
    # "đồ vật cấm" names a thing; nobody asks about prohibited behaviour here.
    assert analyze_question("đồ vật cấm đưa vào buồng tạm giữ").aspects == ()


def test_inspection_clause_does_not_regulate_a_penalty() -> None:
    focus = analyze_question("Xử phạt về nồng độ cồn")
    assert aspects_in(focus, [ALCOHOL_TEST]) == set()
    assert aspects_in(focus, [FIRE_LIST]) == set()
    assert aspects_in(focus, [PENALTY]) == {"xu_phat"}


# ------------------------------------------------------------------ selection
def _view(node: str, document: str, text: str, *, tier: str = "direct",
          listing: bool = False, title: str = "Quy định HƯ CẤU",
          label: str = "Khoản 1 Điều 5") -> dict:
    return {
        "node_id": node, "document_id": document, "document_version_id": str(uuid4()),
        "document_number": f"{document[:2]}/2030/TT-BCA", "title": title, "doc_type": "circular",
        "issuing_body": None, "publication_date": None, "source_format": "pdf",
        "original_filename": "x.pdf", "label": label, "heading": None,
        "node_type": "clause", "path": "", "page": 1, "page_end": 1, "quote_exact": text,
        "excerpt": {"start": 0, "end": len(text), "text": text, "truncated_before": False,
                    "truncated_after": False, "highlights": []},
        "viewer_url": "/v", "original_url": "/o", "source_hash": "h", "effectivity": None,
        "tier": tier, "match": "phrase", "matched_terms": [], "listing": listing,
        "relevance": 1.0, "extraction_method": "native_text",
    }


def _plan(question: str, views: list[dict], *, exact: bool = False) -> focused.FocusPlan:
    focus = analyze_question(question)
    terms = analyze_terms(focus.subject_text)
    weights = {unit.tokens: 1.0 for unit in terms.units}
    classified = focused.classify(focus, [(view, {"exact": 1}) for view in views], terms,
                                  word_plan(terms, weights))
    return focused.build_plan(focus, classified, rules=[], relations={}, as_of=date(2030, 1, 1),
                              max_per_batch=focused.BATCH_CLAUSES, exact_phrase=exact)


def test_literal_passages_are_interpreted_with_separate_sources() -> None:
    doc = str(uuid4())
    snippets = ["Bộ phận kiểm kê thiết bị trong kho vào tháng 5.",
                "Nhóm kiểm kê thiết bị ngoài trời vào tháng 9."]
    plan = _plan("kiểm kê thiết bị", [
        _view(str(uuid4()), doc, text, label=f"Khoản {i} Điều 2")
        for i, text in enumerate(snippets, 1)
    ], exact=True)
    messages, keys = focused.messages_for(plan, plan.batch_evidence(0), [], want_summary=True)
    payload = json.loads(messages[-1]["content"])
    assert set(payload["evidence"].values()) == set(snippets)
    parsed = focused.parse_topic_output(json.dumps(payload["evidence"]))
    assert parsed
    result = json.loads(parsed)
    refs = [part["evidence_ids"] for part in [result["summary"], *result["points"]]]
    assert refs == [[k] for k in keys] and len(keys) == 2


def test_no_penalty_clause_means_not_found_and_no_model_batch() -> None:
    plan = _plan("Xử phạt về nồng độ cồn", [
        _view(str(uuid4()), str(uuid4()), ALCOHOL_TEST),
        _view(str(uuid4()), str(uuid4()), FIRE_LIST),
        _view(str(uuid4()), str(uuid4()), "Danh mục 1/2020/TT-BCA; 2/2021/TT-BCA; 3/2022/TT-BCA;"
              " 4/2023/TT-BCA nồng độ cồn", listing=True),
    ])
    assert plan.status == "not_found" and plan.batches == []
    assert plan.counts["other_aspect"] == 2 and plan.counts["mentioned"] == 1
    assert len(plan.other_documents) == 2
    state = focused.FocusState(plan=plan)
    answer = focused.response(state, result_set_id="rs", disclaimer="d")["answer"]
    assert answer["status"] == "not_found"
    assert answer["lead"]["text"].startswith("Chưa tìm thấy trong kho điều khoản quy định xử phạt")
    assert answer["points"] == [] and answer["documents"] == []


def test_penalty_clause_is_the_only_interpreted_evidence() -> None:
    penalty_node = str(uuid4())
    plan = _plan("Xử phạt về nồng độ cồn", [
        _view(str(uuid4()), str(uuid4()), ALCOHOL_TEST),
        _view(penalty_node, str(uuid4()), PENALTY),
    ])
    assert plan.status == "ready"
    assert list(plan.claim_evidence) == [f"ev_{penalty_node}"]
    messages, keys = focused.messages_for(plan, plan.batch_evidence(0), [], want_summary=True)
    payload = json.loads(messages[1]["content"])
    assert payload["question"] == "Xử phạt về nồng độ cồn"
    assert payload["asked"] == {"aspect": "xử phạt", "subject": "nồng độ cồn"}
    assert list(payload["evidence"]) == ["e1"] and keys == {"e1": f"ev_{penalty_node}"}


def test_partial_subject_is_used_only_when_nothing_has_all_of_it() -> None:
    whole, part = str(uuid4()), str(uuid4())
    plan = _plan("Phụ cấp công vụ đối với công chức cấp xã", [
        _view(whole, str(uuid4()), "1. Phụ cấp công vụ đối với công chức cấp xã bằng 25%."),
        _view(part, str(uuid4()), "2. Phụ cấp ưu đãi nghề đối với nhân viên y tế.",
              tier="related"),
    ])
    assert list(plan.claim_evidence) == [f"ev_{whole}"] and not plan.subject_partial


def test_cannot_verify_a_subject_attached_to_a_different_quoted_title() -> None:
    source = "Thực hiện chương trình đào tạo “Kỹ năng thực hành”, bảo dưỡng máy theo lịch."
    refs = {"a": ClaimEvidence(given=source, quote=source)}
    joined = verify_claim("Bảo dưỡng máy là chương trình đào tạo.", ["a"], refs)
    assert "QUOTE_BOUNDARY" in joined.reasons and joined.status == "needs_review"
    intact = verify_claim("Thực hiện chương trình đào tạo “Kỹ năng thực hành”.", ["a"], refs)
    assert "QUOTE_BOUNDARY" not in intact.reasons


def test_soft_line_break_preserves_a_separate_condition_after_time_phrase() -> None:
    source = "Sau khi nhận hồ sơ, bộ phận tiếp nhận gửi phiếu hẹn\r\nnếu hồ sơ đầy đủ."
    evidence = {"a": ClaimEvidence(given=source, quote=source)}
    claim = "Bộ phận tiếp nhận gửi phiếu hẹn sau khi nhận hồ sơ"
    assert "CONDITION_OMITTED" in verify_claim(claim, ["a"], evidence).reasons
    assert verify_claim(claim + " nếu hồ sơ đầy đủ.", ["a"], evidence).status == "verified"
    rows = "Sau khi nhận hồ sơ, bộ phận tiếp nhận gửi phiếu hẹn.\nb) Nếu cần, gửi bản sao."
    assert "CONDITION_OMITTED" not in verify_claim(
        claim, ["a"], {"a": ClaimEvidence(given=rows, quote=rows)},
    ).reasons


def test_split_topic_does_not_connect_documents_by_a_short_fragment_alone() -> None:
    first = _view(str(uuid4()), str(uuid4()),
                  "Đơn vị được vận chuyển hàng lạnh phải giữ nhật ký nhiệt độ.")
    other = _view(str(uuid4()), str(uuid4()),
                  "Đơn vị phải báo cáo việc vận chuyển hàng hóa và sửa chữa tủ lạnh.")
    plan = _plan("Đơn vị được vận chuyển hàng lạnh", [first, other])
    assert set(plan.claim_evidence) == {f"ev_{first['node_id']}"}
    assert plan.topic_search and plan.counts["mentioned"] == 1


def test_topic_separates_replacement_reference_from_direct_provisions() -> None:
    direct = _view(str(uuid4()), str(uuid4()),
                   "Kho vận chuyển hàng lạnh cần theo dõi nhiệt độ trong cả hành trình.")
    reference = _view(str(uuid4()), str(uuid4()),
                      "Văn bản có hiệu lực từ hôm nay và thay thế Quyết định số "
                      "17/2020/QĐ-ABC về vận chuyển hàng lạnh.")
    plan = _plan("vận chuyển hàng lạnh", [reference, direct])
    assert plan.topic_search and len(plan.claim_evidence) == 1
    assert f"ev_{direct['node_id']}" in plan.claim_evidence
    assert plan.counts["mentioned"] == 1
    explicit = _plan("Hiệu lực của quy định vận chuyển hàng lạnh", [reference, direct])
    assert not explicit.topic_search
    assert f"ev_{reference['node_id']}" in explicit.claim_evidence


def test_topic_prioritizes_direct_subject_over_recurring_name_but_keeps_sources() -> None:
    views = [
        _view(str(uuid4()), str(uuid4()), text)
        for text in (
            "Gửi về Trung tâm vận hành kho lạnh để tổng hợp kế hoạch năm.",
            "Trung tâm vận hành kho lạnh tổ chức cuộc họp về điều độ xe.",
            "Kho lạnh cần kiểm tra nhiệt độ định kỳ và ghi kết quả vào sổ.",
        )
    ]
    plan = _plan("kho lạnh", views)
    assert plan.batches[0][0] == views[-1]["document_id"]
    assert len(plan.claim_evidence) == 3


def test_matching_duty_does_not_justify_a_new_subject() -> None:
    action = "ghi lại nhiệt độ trong kho lạnh sau khi hoàn tất kiểm tra."
    source = {"a": ClaimEvidence(given=f"Nhân viên trực kho\n{action}", quote=action)}
    assert verify_claim(f"Nhân viên trực kho phải {action}", ["a"], source).keep
    wrong = verify_claim(f"Nhân viên vận tải phải {action}", ["a"], source)
    assert not wrong.keep and "UNSUPPORTED_SUBJECT" in wrong.reasons


def test_exception_retains_its_own_references_across_pdf_line_breaks() -> None:
    source = ("Kho vận hành nếu có người trực ca. Quy định này không áp dụng với "
              "kho tại khoản 2\r\nđiều 8 và khoản 4 Điều 9.")
    cited = {"a": evidence(source)}
    for scope in ("kho có người trực ca", "kho tại khoản 2 Điều 8"):
        result = verify_claim(f"Quy định không áp dụng với {scope}.", ["a"], cited)
        assert not result.keep and "EXCEPTION_REFERENCE_OMITTED" in result.reasons
    correct = "Quy định không áp dụng với kho tại khoản 2 Điều 8 và khoản 4 Điều 9."
    assert verify_claim(correct, ["a"], cited).keep


def test_literal_list_item_keeps_scope_and_unfinished_introduction_is_dropped() -> None:
    doc = str(uuid4())
    item = _view(str(uuid4()), doc, "1. Vận hành kho lạnh khi hệ thống báo lỗi.")
    item["heading"] = "Các thao tác bị cấm"
    intro = _view(str(uuid4()), doc, "Điều 8. Kiểm tra\nKho lạnh cần kiểm tra các mục sau:",
                  label="Điều 8")
    plan = _plan("kho lạnh", [item, intro], exact=True)
    keys = {f"e{i}": ref for i, ref in enumerate(plan.batch_evidence(0), 1)}
    raw = focused.parse_topic_output(json.dumps({
        key: plan.claim_evidence[ref].quote.splitlines()[-1].rstrip(":")
        for key, ref in keys.items()
    }))
    assert raw
    lead, kept, rejected, _ = focused.check_claims(plan, raw, keys, [])
    assert len(rejected) == 1 and "các mục sau" in rejected[0]["text"]
    assert [p["label"] for p in [lead, *kept] if p] == [item["heading"]]


def test_overview_cannot_join_independent_conditions_from_different_documents() -> None:
    plan = _plan("kho lạnh", [
        _view(str(uuid4()), str(uuid4()), "Kho lạnh của xưởng vận hành 12 giờ mỗi ngày."),
        _view(str(uuid4()), str(uuid4()), "Kho lạnh của cảng duy trì nhiệt độ 10 độ."),
    ])
    _, keys = focused.messages_for(plan, plan.batch_evidence(0), [], want_summary=True)
    payload = json.dumps({
        "summary": {"text": "Kho lạnh vận hành 12 giờ mỗi ngày ở nhiệt độ 10 độ.",
                    "evidence_ids": list(keys)},
        "points": [
            {"text": plan.claim_evidence[ref].quote, "evidence_ids": [key]}
            for key, ref in keys.items()
        ],
    })
    summary, kept, rejected, _ = focused.check_claims(plan, payload, keys, [])
    assert summary is None and rejected
    assert len(kept) == 2 and all(len(item["evidence_ids"]) == 1 for item in kept)


def test_compact_answers_still_bind_each_claim_to_its_own_source() -> None:
    first = _view(str(uuid4()), str(uuid4()),
                  "Mỗi kho lạnh duy trì nhiệt độ 10 độ trong phòng vận hành.")
    second = _view(str(uuid4()), str(uuid4()),
                   "Kho lạnh ở khu sản xuất vận hành trong 12 giờ mỗi ngày.")
    plan = _plan("kho lạnh", [first, second])
    assert plan.topic_search
    _, keys = focused.messages_for(plan, plan.batch_evidence(0), [], want_summary=True)
    wrong = "Kho lạnh phải duy trì nhiệt độ 12 độ."
    correct = "Kho lạnh khu sản xuất vận hành 12 giờ mỗi ngày."
    payload = focused.parse_topic_output(json.dumps({"e1": wrong, "e2": correct, "e99": wrong}))
    assert payload is not None
    summary, kept, rejected, _ = focused.check_claims(plan, payload, keys, [])
    assert summary is None and len(rejected) == 2
    assert [p["evidence_ids"] for p in kept] == [[keys["e2"]]]
    for malformed in ('[]', '{"e1":null}', '{"e1":""}', '{"e2":{}}', '{"name":"abc"}'):
        assert focused.parse_topic_output(malformed) is None


def test_long_passages_split_between_documents_without_losing_evidence() -> None:
    first, second = str(uuid4()), str(uuid4())
    views = [
        _view(str(uuid4()), doc, f"{i}. Báo cáo định kỳ " + f"hoạt động nhóm {i} " * 60,
              label=f"Khoản {i} Điều 1")
        for i, doc in enumerate((first, first, second), 1)
    ]
    plan = _plan("báo cáo định kỳ", views)
    assert [len(plan.batch_evidence(i)) for i in range(len(plan.batches))] == [2, 1]
    assert set(plan.batch_evidence(0) + plan.batch_evidence(1)) == set(plan.claim_evidence)


def test_continue_interprets_next_documents_without_repeating() -> None:
    first, second = str(uuid4()), str(uuid4())
    views = [_view(f"{i:08d}-0000-0000-0000-000000000000", doc, f"{i}. Báo cáo định kỳ hằng "
                   f"tháng gửi đơn vị số {i} HƯ CẤU.", label=f"Khoản 1 Điều {i}") for i, doc in
             [(1, first), (2, first), (3, first), (4, first), (5, second)]]
    plan = _plan("chế độ báo cáo định kỳ", views)
    assert len(plan.batches) == 2  # 4 clauses per call, the next document waits
    state = focused.FocusState(plan=plan)
    for index, text in ((0, "Báo cáo định kỳ hằng tháng gửi đơn vị số 1."),
                        (1, "Báo cáo định kỳ hằng tháng gửi đơn vị số 5.")):
        ids = plan.batch_evidence(index)
        previous = [point["text"] for point in state.points]
        _, keys = focused.messages_for(plan, ids, previous, want_summary=index == 0)
        canonical = json.dumps({"summary": None, "points": [
            {"text": text, "evidence_ids": ["e1"]},
            # The model repeats the first point in the second call: dropped.
            {"text": "Báo cáo định kỳ hằng tháng gửi đơn vị số 1.", "evidence_ids": ["e1"]},
        ], "missing": ""})
        _, points, _, _ = focused.check_claims(plan, canonical, keys, previous)
        state.points.extend({**point, "batch": index + 1} for point in points)
        state.position = index + 1
        state.model_answers += 1
        body = focused.response(state, result_set_id="rs", disclaimer="d")
        assert body["can_continue"] is (index == 0)
    assert [point["text"] for point in state.points] == [
        "Báo cáo định kỳ hằng tháng gửi đơn vị số 1.",
        "Báo cáo định kỳ hằng tháng gửi đơn vị số 5."]


# ------------------------------------------------------------------ claim layers
def test_valid_evidence_id_does_not_make_an_off_topic_claim_pass() -> None:
    focus = analyze_question("Xử phạt về nồng độ cồn")
    given = {"a": evidence(ALCOHOL_TEST)}
    fire = verify_claim("Cơ sở kinh doanh phải bảo đảm an toàn phòng cháy và chữa cháy cho kho.",
                        ["a"], given, focus=focus)
    assert not fire.keep and fire.reasons in {("NOT_SUPPORTED_BY_EVIDENCE",), ("OFF_TOPIC",)}
    # Well supported by the words of the clause, but it states a penalty the clause lacks.
    inferred = verify_claim("Người điều khiển phương tiện liên quan đến vụ tai nạn giao thông bị "
                            "xử phạt khi kiểm tra nồng độ cồn tại hiện trường.",
                            ["a"], given, focus=focus)
    assert not inferred.keep and inferred.reasons == ("ASPECT_NOT_IN_EVIDENCE",)
    ok = verify_claim("Thiết bị kỹ thuật nghiệp vụ được dùng để kiểm tra nồng độ cồn của người "
                      "điều khiển phương tiện tại hiện trường vụ tai nạn.", ["a"], given,
                      focus=focus)
    assert ok.keep and ok.status == "verified"


def test_facts_not_in_cited_clause_are_dropped_not_flagged() -> None:
    given = {"p": evidence(PENALTY, "xu_phat")}
    focus = analyze_question("Xử phạt về nồng độ cồn")
    assert not verify_claim("Phạt tiền từ 5.000.000 đồng đối với người có nồng độ cồn.", ["p"],
                            given, focus=focus).keep
    assert not verify_claim("Theo Điều 9, người có nồng độ cồn bị phạt tiền.", ["p"], given,
                            focus=focus).keep
    assert not verify_claim("Nghị định 1/2031/NĐ-CP phạt tiền người có nồng độ cồn.", ["p"],
                            given, focus=focus).keep
    kept = verify_claim("Phạt tiền từ 2.000.000 đồng đến 3.000.000 đồng khi trong máu có nồng độ "
                        "cồn vượt quá mức quy định.", ["p"], given, focus=focus)
    assert kept.keep and kept.status == "verified"


def test_quotes_negation_exceptions_conditions_and_modality() -> None:
    focus = analyze_question("điều kiện cấp giấy phép HƯ CẤU")
    rule = evidence("Cơ quan cấp giấy phép khi hồ sơ đầy đủ, trừ trường hợp người đề nghị đang bị "
                    "xử lý kỷ luật.", "dieu_kien")
    given = {"r": rule}
    quote = verify_claim("Căn cứ ghi “cấp giấy phép trong mọi trường hợp”.", ["r"], given,
                         focus=focus)
    assert not quote.keep and quote.reasons == ("QUOTE_NOT_IN_EVIDENCE",)
    reversed_ = verify_claim("Cơ quan không cấp giấy phép khi hồ sơ đầy đủ.", ["r"], given,
                             focus=focus)
    assert not reversed_.keep and reversed_.reasons == ("NEGATION_REVERSED",)
    omitted = verify_claim("Cơ quan cấp giấy phép khi hồ sơ đầy đủ.", ["r"], given, focus=focus)
    assert omitted.keep and omitted.status == "needs_review"
    assert "EXCEPTION_OMITTED" in omitted.reasons
    full = verify_claim("Cơ quan cấp giấy phép khi hồ sơ đầy đủ, trừ trường hợp người đề nghị "
                        "đang bị xử lý kỷ luật.", ["r"], given, focus=focus)
    assert full.keep and full.status == "verified"

    plan = focused.FocusPlan(focus=focus, status="ready", topic_search=True, claim_evidence=given)
    raw = focused.parse_topic_output(json.dumps({
        "e1": "Cơ quan cấp giấy phép khi hồ sơ đầy đủ.",
        "e2": "Cơ quan cấp giấy phép khi hồ sơ đầy đủ, trừ trường hợp người đề nghị "
              "đang bị xử lý kỷ luật.",
    }))
    assert raw
    lead, kept, rejected, _ = focused.check_claims(plan, raw, {"e1": "r", "e2": "r"}, [])
    assert lead is None and len(rejected) == 1 and len(kept) == 1
    assert kept[0]["status"] == "verified" and "trừ trường hợp" in kept[0]["text"]
    must = {"m": evidence("Cơ quan phải trả lời bằng văn bản cho người đề nghị cấp giấy phép.")}
    may = verify_claim("Cơ quan có thể trả lời bằng văn bản cho người đề nghị cấp giấy phép.",
                       ["m"], must, focus=focus)
    assert may.keep and "MODALITY_MISMATCH" in may.reasons


def test_effectivity_needs_verification_or_the_source_words() -> None:
    focus = analyze_question("quy tắc ứng xử HƯ CẤU còn hiệu lực không")
    plain = {"x": evidence("Quy tắc ứng xử HƯ CẤU áp dụng cho cán bộ.")}
    unverified = verify_claim("Quy tắc ứng xử HƯ CẤU còn hiệu lực.", ["x"], plain, focus=focus)
    assert not unverified.keep
    assert unverified.reasons[0] in {"EFFECTIVITY_NOT_VERIFIED", "ASPECT_NOT_IN_EVIDENCE"}
    # Without a question about effectivity the dedicated layer is what drops it.
    other = verify_claim("Quy tắc ứng xử HƯ CẤU còn hiệu lực.", ["x"], plain,
                         focus=analyze_question("quy tắc ứng xử HƯ CẤU"))
    assert other.reasons == ("ASPECT_NOT_IN_EVIDENCE",) or other.reasons == (
        "EFFECTIVITY_NOT_VERIFIED",)
    marked = verify_claim("Quy tắc ứng xử HƯ CẤU còn hiệu lực.", ["v"],
                          {"v": evidence("Quy tắc ứng xử HƯ CẤU áp dụng cho cán bộ.", "hieu_luc",
                                         verified=True)}, focus=focus)
    assert marked.keep
    source = {"y": evidence("Thông tư này có hiệu lực thi hành kể từ ngày 06 tháng 10 năm 2030.",
                            "hieu_luc")}
    stated = verify_claim("Thông tư có hiệu lực thi hành kể từ ngày 06 tháng 10 năm 2030.", ["y"],
                          source, focus=focus)
    assert stated.keep and stated.status == "verified"


def test_duplicates_copies_and_restated_decisions() -> None:
    focus = analyze_question("thời hạn thi hành biện pháp HƯ CẤU")
    text = ("Thời hạn thi hành biện pháp khắc phục là 10 ngày làm việc kể từ ngày nhận được "
            "quyết định xử phạt vi phạm hành chính.")
    given = {"t": evidence(text, "thoi_han")}
    restated_text = ("Thời hạn thi hành biện pháp khắc phục là 10 ngày làm việc kể từ ngày nhận "
                     "quyết định xử phạt.")
    restated = verify_claim(restated_text, ["t"], given, focus=focus)
    assert restated.keep  # "quyết định xử phạt" is the source's noun, not a verdict
    again = verify_claim(restated_text, ["t"], given, focus=focus, previous=[restated_text])
    assert not again.keep and again.reasons == ("DUPLICATE",)
    long_source = " ".join(["Cơ quan HƯ CẤU tiếp nhận hồ sơ đề nghị và kiểm tra thành phần"] * 4)
    copied = verify_claim(long_source, ["c"], {"c": evidence(long_source)}, focus=focus)
    assert not copied.keep and copied.reasons == ("COPIED_VERBATIM",)
    assert mentions_focus(focus, "Biện pháp HƯ CẤU được thi hành")


def test_clean_text_fixes_form_never_content() -> None:
    assert clean_text("  - thời hạn là 10 ngày (e1). Căn cứ: e1, e2.") == "Thời hạn là 10 ngày."
    assert clean_text("**Hồ sơ** gồm 02 bộ [e3]") == "Hồ sơ gồm 02 bộ."
    decomposed = "Thu\u0309 tu\u0323c"  # NFD input from a model
    assert clean_text(decomposed) == "Thủ tục."
