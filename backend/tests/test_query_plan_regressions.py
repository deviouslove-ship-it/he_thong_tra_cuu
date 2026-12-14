"""Vietnamese regression queries from the 14 December Chrome run."""

from datetime import date
from uuid import uuid4

import pytest
from test_browser_regressions import _source

from app.reports.facts import extract_facts_from_sources
from app.reports.intent import extract_query_signals, indicator_terms
from app.reports.operators import build_direct_answer
from app.storage.authorized_search import query_document_number_key
from app.storage.query_intent import extract_query_intent, plan_query
from app.synthesis.evidence_check import EvidenceCheck
from app.workflow.chat_answer import compose

QUESTIONS = (
    "Năm 2025, tốc độ tăng trưởng GRDP của Hà Nội và Thành phố Hồ Chí Minh "
    "chênh nhau bao nhiêu điểm phần trăm?",
    "Tốc độ tăng trưởng GRDP của Đà Nẵng năm 2025 là bao nhiêu?",
    "Trong các địa phương Hà Nội, Đà Nẵng và TP.HCM, địa phương nào có tốc độ "
    "tăng trưởng GRDP cao nhất năm 2025?",
    "Tỷ lệ tốt nghiệp THPT của Vĩnh Long thay đổi thế nào từ năm 2024 đến năm 2026?",
    "Năm 2025, Hà Nội có bao nhiêu thí sinh đăng ký dự thi tốt nghiệp THPT?",
    "Tỷ lệ tốt nghiệp THPT của Đà Nẵng năm 2035 là bao nhiêu?",
    "Quyền tự do kinh doanh được quy định tại điều nào của Hiến pháp?",
    "Theo Hiến pháp năm 2013, công dân có quyền học tập không?",
    "Luật số 45/2019/QH14 quy định những gì về thời giờ làm việc bình thường?",
    "Người lao động được nghỉ lễ, tết bao nhiêu ngày trong năm?",
    "Văn bản mới nhất về bảo hiểm xã hội là văn bản nào?",
    "Báo cáo nào đề cập đến kết quả thi tốt nghiệp THPT của Đà Nẵng năm 2025?",
    "Điều kiện để hợp đồng dân sự có hiệu lực là gì?",
    "Mức thuế suất thuế giá trị gia tăng được quy định như thế nào?",
    "Văn bản số 99999/2099/QH99 có trong kho hay không?",
)


def test_report_intent_uses_the_question_not_the_known_values() -> None:
    cities = ["Hà Nội", "Đà Nẵng", "Thành phố Hồ Chí Minh", "Vĩnh Long"]
    a, b, c, d, e, f = map(extract_query_signals, QUESTIONS[:6])
    assert a.operation == "compare"
    assert c.operation == "max"
    for signals in (a, b, c):
        assert indicator_terms(signals, cities) == ("tang", "truong", "grdp")
    assert d.operation == "trend" and d.years == {"2024", "2025", "2026"}
    assert indicator_terms(d, cities) == ("tot", "nghiep", "thpt")
    assert "dang" in indicator_terms(e, cities) and "ky" in indicator_terms(e, cities)
    assert f.years == {"2035"}
    assert extract_query_signals("So sánh năm 2024 và năm 2026").years == {"2024", "2026"}


def test_structural_intent() -> None:
    assert extract_query_intent(QUESTIONS[6]).doc_types == ("constitution",)
    assert extract_query_intent(QUESTIONS[7]).year == 2013
    assert extract_query_intent(QUESTIONS[10]).sort_latest
    assert extract_query_intent(QUESTIONS[11]).doc_types == ("report",)
    assert extract_query_intent(QUESTIONS[11]).year is None
    assert query_document_number_key(QUESTIONS[14]) == "99999/2099/qh99"
    assert not plan_query(QUESTIONS[7]).periods
    assert plan_query(QUESTIONS[11]).periods == {"2025"}


@pytest.mark.parametrize(("index", "valid", "unrelated"), [
    (7, "Mọi người có quyền tự do kinh doanh.", "Mọi người có quyền tự do đi lại."),
    (8, "Công dân có quyền học tập.", "Công dân có quyền tự do kinh doanh."),
    (9, "Thời giờ làm việc bình thường không quá 08 giờ trong một ngày.",
     "Người lao động làm thêm theo hợp đồng."),
    (10, "Người lao động được nghỉ lễ, tết 11 ngày.",
     "Người lao động được nghỉ phép 12 ngày trong năm."),
    (13, "Điều kiện có hiệu lực của hợp đồng dân sự là các bên tự nguyện.",
     "Điều kiện có hiệu lực của quyết định về đất đai."),
    (14, "Thuế suất thuế giá trị gia tăng là 5%.",
     "Quy định về thuế giá trị gia tăng và hóa đơn."),
])
def test_distinguish_topics_in_the_same_document(
    index: int, valid: str, unrelated: str
) -> None:
    check = EvidenceCheck.for_question(QUESTIONS[index - 1])
    metadata = {
        "document_number": "45/2019/QH14" if index == 9 else None,
        "doc_type": "constitution" if index in (7, 8) else "law",
        "publication_date": "2013-01-01",
    }
    assert check.supports({**metadata, "quote_exact": valid})
    assert not check.supports({**metadata, "quote_exact": unrelated})


def test_report_needs_topic_place_and_period_together() -> None:
    check = EvidenceCheck.for_question(QUESTIONS[11])
    assert check.plan.intent.cleaned_query == "kết quả thi tốt nghiệp THPT của Đà Nẵng năm 2025"
    for place, period, expected in (
        ("Đà Nẵng", 2025, True), ("Hà Nội", 2025, False), ("Đà Nẵng", 2024, False),
    ):
        assert check.supports({
            "doc_type": "report", "issuing_body": place,
            "title": f"Báo cáo kết quả kỳ thi tốt nghiệp THPT {place} năm {period}",
            "publication_date": "2026-01-01",
        }) is expected


def test_keywords_in_unrelated_parts_of_the_same_node_are_not_support() -> None:
    check = EvidenceCheck.for_question(QUESTIONS[12])
    assert not check.supports({
        "quote_exact": "Điều kiện có hiệu lực. Phí chứng thực hợp đồng giao dịch. "
                       "Phí thi hành án dân sự.",
    })
    assert not check.supports({
        "quote_exact": "Điều kiện có hiệu lực của quyết định.\n\nDanh mục hợp đồng dân sự.",
    })
    assert check.supports({"quote_exact": "Điều kiện có hiệu lực của hợp đồng\ndân sự."})


@pytest.mark.parametrize(
    ("question", "heading", "quote", "direct"),
    [
        (QUESTIONS[13], "Giấy tờ của xe",
         "Chứng từ nộp thuế giá trị gia tăng hàng nhập khẩu. "
         "Xe thuế suất bằng 0%: Tờ khai hàng hóa xuất, nhập khẩu.", False),
        (QUESTIONS[13], "", "Thuế giá trị gia tăng theo quy định; thuế suất khác là 7%.", False),
        (QUESTIONS[13], "", "Thuế suất thuế thu nhập doanh nghiệp là 15%.", False),
        (QUESTIONS[13], "", "Sản xuất phim được hưởng mức thuế suất thuế giá trị gia tăng 5%.",
         True),
        (QUESTIONS[13], "", "Thuế giá trị gia tăng áp dụng thuế suất 0%.", True),
        (QUESTIONS[13], "Thuế suất thuế giá trị gia tăng", "5% đối với nhóm thứ nhất.", True),
        (QUESTIONS[13], "Thuế suất thuế giá trị gia tăng", "Lãi suất cho vay là 6%.", False),
        (QUESTIONS[13], "", "Thuế suất thuế giá trị gia tăng theo phụ lục.", False),
        ("Lãi suất tiền gửi là bao nhiêu?", "", "Lãi suất tiền\ngửi là 4,5% mỗi năm.", True),
        ("Lãi suất tiền gửi là bao nhiêu?", "",
         "Lãi suất tiền gửi chưa công bố, lãi suất cho vay là 6%.", False),
        ("Lãi suất tiền gửi là bao nhiêu?", "", "Lãi suất tiền gửi là 4 phần trăm.", True),
        ("Tỷ lệ phần trăm học sinh đạt chuẩn là bao nhiêu?", "",
         "Tỷ lệ phần trăm học sinh đạt chuẩn là 92,3%.", True),
        ("Tỷ lệ phần trăm học sinh đạt chuẩn là bao nhiêu?", "",
         "Số học sinh đạt chuẩn chưa rõ. Tỷ lệ phần trăm giáo viên đạt chuẩn là 98%.", False),
    ],
)
def test_percentage_must_belong_to_the_requested_rate(
    question: str, heading: str, quote: str, direct: bool
) -> None:
    item = {"heading": heading, "quote_exact": quote}
    assert EvidenceCheck.for_question(question).supports(item) is direct
    assert item["quote_exact"] == quote


@pytest.mark.parametrize(
    ("index", "text", "number"),
    [
        (14, "Chứng từ thuế giá trị gia tăng hàng nhập khẩu. "
         "Xe thuế suất bằng 0%: Tờ khai hàng hóa xuất, nhập khẩu.", "01/VBHN-BCA"),
        (7, "Quyền tự do kinh doanh được bảo đảm.", "01/VBHN-BCA"),
        (8, "Công dân có quyền học tập.", "1972/BCA-V03"),
        (9, "Thời giờ làm việc bình thường của người lao động.", "76/2026/TT-BCT"),
        (10, "Ngày nghỉ lễ, tết được trả lương làm thêm theo thời gian thực tế.", None),
        (11, "Chế độ bảo hiểm y tế và trợ cấp.", "13/2026/VBHN-TT-BNV"),
        (12, "Đối thoại với doanh nghiệp tại Đà Nẵng năm 2025.", None),
        (13, "Điều kiện bồi thường về đất khi quyết định có hiệu lực.", None),
        (14, "Hoạt động nghệ thuật quy định tại Luật Thuế giá trị gia tăng.", None),
        (15, "Kế hoạch phổ biến pháp luật.", "6792/QĐ-BCA-V03"),
    ],
)
def test_high_lexical_score_does_not_prove_answer(
    index: int, text: str, number: str | None
) -> None:
    item = dict(
        document_id=str(uuid4()), document_version_id=str(uuid4()), node_id=str(uuid4()),
        document_number=number, title="Kế hoạch thực hiện", doc_type="plan", label="Điều 1",
        rank=1, tier="direct", match="phrase", relevance=1.0, quote_exact=text,
        source_hash="a" * 64, viewer_url="/test", page=1, matched_terms=[],
        excerpt=dict(start=0, end=len(text), text=text, truncated_before=False,
                     truncated_after=False, highlights=[]),
    )
    result = compose(
        question=QUESTIONS[index - 1], items=[item], phrases=[], rules=[], as_of=date(2026, 12, 14)
    )
    assert result.answer and result.answer.outcome != "direct"
    assert not any(doc.role == "direct" for doc in result.documents)


@pytest.mark.parametrize(("start", "unit", "expected"), [
    ("40%", "phần trăm", 25),
    ("40%", "điểm phần trăm", 10),
    ("80%", "phần trăm", -37.5),
    ("0%", "phần trăm", None),
    ("gần 40%", "phần trăm", None),
])
def test_relative_change_requires_a_valid_baseline(
    start: str, unit: str, expected: float | None
) -> None:
    sources = [
        _source("Minh Hải", "Tỷ lệ hoàn thành", "50%", 2025),
        _source("Minh Hải", "Tỷ lệ hoàn thành", start, 2024),
    ]
    question = f"Tỷ lệ hoàn thành tại Minh Hải thay đổi bao nhiêu {unit} từ 2024 đến 2025?"
    result = build_direct_answer(
        signals=extract_query_signals(question),
        facts=extract_facts_from_sources(sources, {s.source_id: list(s.chunks) for s in sources}),
        qualitative_items=[], source_relevance={s.source_id: "primary" for s in sources},
    )
    assert result and len(result.citations) == 2
    calc = result.calculations[0]
    assert calc.result_value == expected
    assert calc.is_auto_calculated == (expected is not None)
    if expected is not None:
        assert calc.unit == ("%" if unit == "phần trăm" else unit)
        assert ("× 100" in calc.formula) == (unit == "phần trăm")
