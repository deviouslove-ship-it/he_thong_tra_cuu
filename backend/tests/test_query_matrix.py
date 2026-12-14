"""300 accented Vietnamese prompts with synthetic controls, separate from the Chrome set.

Component-level checks, not a score on human-labelled documents from the live repository.
"""

from datetime import date

import pytest
from test_browser_regressions import _source

from app.reports.facts import extract_facts_from_sources
from app.reports.intent import extract_query_signals
from app.reports.operators import build_direct_answer
from app.storage.query_intent import plan_query
from app.synthesis.evidence_check import EvidenceCheck
from app.vietnamese_nlp.legal_citation_parser import parse_legal_references

SUBJECTS = (
    "hồ sơ cấp phép", "việc chuyển trường", "dịch vụ vận tải", "hoạt động đầu tư",
    "hỗ trợ nhà ở", "sản xuất giống", "chuyển mục đích", "hợp tác nghiên cứu",
    "quản lý dự án", "cấp chứng chỉ",
)
MEASURES = (
    "hoàn thành", "tái chế", "giải ngân", "tham gia", "thu hồi", "thanh toán",
    "chuyển đổi", "phục hồi", "tiết kiệm", "xử lý",
)
CITY = "Thành phố Minh Hải"
OTHER = "Quảng Sơn"


@pytest.mark.parametrize("i", range(10))
@pytest.mark.parametrize("spec", ["Nghị định", "Thông tư", "Nghị quyết", "Quyết định"])
def test_number_and_article(i: int, spec: str) -> None:
    number = f"{12000+i}/2024/QA-{i+1}"
    question = f"Khoản 2 Điều {i+1} {spec} số {number} có nội dung gì?"
    plan = plan_query(question)
    assert plan.number == number.lower() and not plan.periods
    ref = parse_legal_references(question).references[0]
    assert ref.article and str(i+1) in ref.article
    assert not EvidenceCheck.for_question(question).matches_target(
        {"document_number": f"2024/QA-{i+1}"}
    )


@pytest.mark.parametrize("topic", SUBJECTS)
@pytest.mark.parametrize(("prefix", "answer"), [
    ("Điều kiện", "phải có giấy xác nhận"),
    ("Thời hạn", "không quá 5 ngày làm việc"),
    ("Mức phạt", "phạt tiền 10 triệu đồng"),
    ("Thẩm quyền", "do cơ quan địa phương quyết định"),
    ("Tiêu chuẩn", "phải đáp ứng yêu cầu chuyên môn"),
])
def test_aspect_on_and_off_topic(topic: str, prefix: str, answer: str) -> None:
    check = EvidenceCheck.for_question(f"{prefix} về {topic} được quy định thế nào?")
    assert check.supports({"quote_exact": f"Đối với {topic}, {answer}."})
    assert not check.supports({"quote_exact": f"Thống kê về {topic} trong năm qua."})


@pytest.mark.parametrize("year", range(2016, 2026))
@pytest.mark.parametrize(("kind", "code"), [
    ("nghị định", "decree"), ("thông tư", "circular"), ("quyết định", "decision"),
])
def test_latest(year: int, kind: str, code: str) -> None:
    question = f"Tìm các {kind} mới nhất năm {year} về giáo dục"
    check = EvidenceCheck.for_question(question)
    assert check.plan.intent.sort_latest
    assert check.plan.intent.doc_types == (code,)
    assert check.plan.intent.year == year
    doc = dict(doc_type=code, title="Quản lý giáo dục", publication_date=date(year, 3, 4))
    assert check.supports(doc)
    assert not check.supports({**doc, "publication_date": date(year - 1, 3, 4)})


def _answer(question: str, metric: str, *, approximate: bool = False):
    sources = [
        _source(CITY, f"Tỷ lệ {metric}", "41%", 2022),
        _source(CITY, f"Tỷ lệ {metric}", "gần 45%" if approximate else "45%", 2023),
        _source(OTHER, f"Tỷ lệ {metric}", "40%", 2023),
        _source("Đồng Bắc", f"Tỷ lệ {metric}", "95%", 2023),
    ]
    facts = extract_facts_from_sources(sources, {s.source_id: list(s.chunks) for s in sources})
    answer = build_direct_answer(
        signals=extract_query_signals(question), facts=facts,
        qualitative_items=[], source_relevance={s.source_id: "primary" for s in sources},
    )
    assert answer
    return answer


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize("template", [
    "Tỷ lệ {metric} của {city} năm 2023 là bao nhiêu?",
    "Năm 2023, {city} có tỷ lệ {metric} bao nhiêu?",
    "Tại {city}, tỷ lệ {metric} là bao nhiêu năm 2023?",
    "Tỷ lệ {metric} tại {city} năm 2023 đạt bao nhiêu?",
])
def test_single_indicator(metric: str, template: str) -> None:
    answer = _answer(template.format(metric=metric, city=CITY), metric)
    assert "45%" in answer.headline and "95%" not in answer.headline
    assert len(answer.citations) == 1 and "45%" in answer.citations[0]["quote_snippet"]


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize("operator", ["So sánh", "Đối chiếu", "Chênh lệch"])
def test_compare(metric: str, operator: str) -> None:
    q = f"{operator} tỷ lệ {metric} giữa {CITY} và {OTHER} năm 2023"
    result = _answer(q, metric)
    assert result.calculations[0].result_value == 5
    assert len(result.citations) == 2


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize(("operation", "expected"), [
    ("cao nhất", 45), ("thấp nhất", 40), ("xu hướng", 4),
])
def test_extremum_or_trend(metric: str, operation: str, expected: int) -> None:
    if operation == "xu hướng":
        q = f"Xu hướng tỷ lệ {metric} của {CITY} từ năm 2022 đến năm 2023"
    else:
        q = f"Trong {CITY} và {OTHER}, địa phương nào có tỷ lệ {metric} {operation} năm 2023?"
    result = _answer(q, metric)
    assert result.calculations[0].result_value == expected
    assert len(result.citations) == 2


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize("name", ["TP.MH", "TP Minh Hải", "TPMH"])
def test_abbreviation(metric: str, name: str) -> None:
    q = (f"Năm 2023, so sánh tỷ lệ {metric} của {OTHER} và {name}; "
         "địa phương nào cao hơn và chênh lệch bao nhiêu điểm phần trăm?")
    answer = _answer(q, metric)
    assert answer.calculations[0].result_value == 5 and len(answer.citations) == 2


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize("problem", ["sai năm", "sai chỉ tiêu", "xấp xỉ"])
def test_refuse_inappropriate_arithmetic(metric: str, problem: str) -> None:
    year = 2017 if problem == "sai năm" else 2023
    requested = "thất thoát" if problem == "sai chỉ tiêu" else metric
    q = f"So sánh tỷ lệ {requested} giữa {CITY} và {OTHER} năm {year}"
    result = _answer(q, metric, approximate=problem == "xấp xỉ")
    assert not any(c.is_auto_calculated for c in result.calculations)
    assert result.missing_indicator or "ước lượng" in result.headline


@pytest.mark.parametrize("metric", MEASURES)
@pytest.mark.parametrize("wording", ["chênh nhau", "chênh lệch"])
def test_paraphrase(metric: str, wording: str) -> None:
    q = f"Tỷ lệ {metric} của {CITY} và {OTHER} năm 2023 {wording} bao nhiêu điểm phần trăm?"
    result = _answer(q, metric)
    assert result.calculations[0].result_value == 5
    assert "điểm phần trăm" in result.headline
