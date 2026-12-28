"""Regressions from the end-to-end search and reporting workflows."""

import json
import math
from dataclasses import replace

import httpx
import pytest

from app.documents.ocr import _grid_text
from app.documents.pdf_tables import report_table_text
from app.documents.tree_parser import source_label
from app.model_registry.adapters.ollama_local import OllamaLocalAdapter
from app.model_registry.adapters.openai_compatible import AdapterError
from app.model_registry.profiles import ModelProfile, PrivacyZone
from app.reports.engine import _verify_numbers_against_source
from app.reports.extractors import _split_row_against_3col_header
from app.reports.facts import NumericFact, _parse_value_cell
from app.reports.intent import extract_query_signals
from app.reports.operators import _quarterly_comparison
from app.synthesis.evidence_check import EvidenceCheck


def test_nested_amendment_uses_only_an_open_article_on_source_page() -> None:
    prefix = '10. Bổ sung Điều 31a như sau:\n“Điều 31a. Hủy giá trị sử dụng\n'
    label = "Khoản 1 Điều 3"
    assert source_label(label, prefix) == "Khoản 1 Điều 31a (khoản 10 Điều 3)"
    assert source_label(label, prefix + '1. Nội dung.”\n') == label
    assert source_label(label, "“Điều 31a. Nội dung") == label


def test_scan_grid_uses_position_even_if_engine_returns_whole_columns() -> None:
    def word(x: int, y: int, text: str) -> str:
        return f"5\t1\t1\t1\t1\t1\t{x}\t{y}\t10\t10\t95\t{text}"

    tsv = "\n".join(["header", word(10, 10, "Tên"), word(10, 60, "GRDP"),
                     word(80, 10, "Số"), word(80, 60, "7,87%")])
    assert _grid_text(tsv, [0, 50, 120], [0, 50, 100]) == "| Tên | Số |\n| GRDP | 7,87% |"
    assert _grid_text(tsv, [0, 50, 120], [0, 50, 100, 150]) is None


def test_named_instrument_action_can_be_scoped_by_title() -> None:
    check = EvidenceCheck.for_question(
        "Theo Thông tư liên tịch 08/2009, việc cấp hộ chiếu phổ thông ở nước ngoài "
        "được quy định thế nào?"
    )
    item = dict(document_number="08/2009/TTLT_BCA-BNG", doc_type="joint_circular",
                title="Hướng dẫn việc cấp hộ chiếu phổ thông ở nước ngoài",
                heading="Điều 2. Việc cấp, sửa đổi, bổ sung hộ chiếu",
                quote_exact="b) Việc giải quyết của cơ quan đại diện Việt Nam")
    assert check.supports(item)
    assert not check.supports({**item, "document_number": "18/2009/TTLT_BCA-BNG"})
    assert not check.supports({**item, "heading": "Điều 5. Việc cấp giấy thông hành"})
    assert not check.supports({**item, "title": "Hộ chiếu ngoại giao"})


def test_recurring_year_is_checked_with_context_on_later_pages() -> None:
    earlier = ("Thời điểm 2025. " + ("bối cảnh khác " * 25)) * 9
    claim = "Xây dựng trường học năm 2025"
    assert _verify_numbers_against_source(claim, earlier)[0] == "needs_review"
    assert _verify_numbers_against_source(claim, earlier + claim)[0] == "checked"


def test_report_value_does_not_pick_year_or_number_in_note() -> None:
    row = _split_row_against_3col_header(
        "Tăng trưởng GRDP quý I/2026 7,87% (cao hơn 7,41% Q1/2025)", 3,
    )
    assert row and row[:2] == ["Tăng trưởng GRDP quý I/2026", "7,87%"]


def test_ruled_pdf_cells_follow_geometry_across_line_breaks_and_empty_cells() -> None:
    from types import SimpleNamespace

    text = "Tên Số Nguồn\nKỳ 4\nphụ 8,5 kWh\nĐợt B Trống"
    positions = iter([(5, 55), (45, 55), (85, 55), (5, 38), (24, 38), (5, 28),
                      (45, 38), (60, 38), (5, 10), (25, 10), (85, 10)])
    cells = [(x, y, x + 40, y + 20) for x in (0, 40, 80) for y in (0, 20, 40)]

    def char_box(index: int) -> tuple[int, int, int, int]:
        x, y = next(positions)
        return x, y, x + 2, y + 2

    page = SimpleNamespace(get_objects=lambda **kw: [
        SimpleNamespace(get_pos=lambda cell=cell: cell) for cell in cells
    ])
    lines = report_table_text(page, SimpleNamespace(get_charbox=char_box), text).splitlines()
    assert lines == ["| Tên | Số | Nguồn |", "| Kỳ 4 phụ | 8,5 kWh |  |",
                     "| Đợt B |  | Trống |"]
    for cell, value, unit in [("8,5 kWh", 8.5, "kWh"), ("7 triệu kiện", 7, "triệu kiện"),
                              ("đầu 4 năm; ước 8,5%", 8.5, "%")]:
        parsed = _parse_value_cell(cell)
        assert parsed and parsed[:2] == (value, unit)


def test_two_quarters_require_same_subject_and_unit() -> None:
    signals = extract_query_signals("So sánh ABC quý II và III năm 2030")
    facts = [
        NumericFact(
            fact_id=q, entity=f"X 2030 Q{n}", period="2030", metric=f"Tỷ lệ ABC quý {q}/2030",
            metric_norm="abc", value=n, unit="%", display_value=f"{n}%",
            approx="exact", confidence=0.95, source_id=q, source_label=q, chunk_id=q,
            location="Bảng", quote=q, indicator_row=True,
        ) for q, n in [("II", 2), ("III", 3)]
    ]
    result = _quarterly_comparison(signals, list(reversed(facts)))
    assert result and result.calculations[0].result_value == 1
    assert _quarterly_comparison(signals, facts[:1]) is None
    for wrong in [replace(facts[1], unit="kg"), replace(facts[1], entity="Y"),
                  replace(facts[1], metric="Tỷ lệ XYZ quý III/2030")]:
        assert _quarterly_comparison(signals, [facts[0], wrong]) is None


def test_comparison_keeps_each_metric_year_and_unit_together() -> None:
    signals = extract_query_signals(
        "So sánh tăng trưởng GRDP và thu ngân sách nhà nước quý I/2025 với quý I/2026"
    )
    facts = []
    for year, rate, amount in [("2025", 7.41, 172000), ("2026", 7.87, 215000)]:
        for name, value, unit in [("Tăng trưởng GRDP", rate, "%"),
                                  ("Thu NSNN", amount, "tỷ đồng")]:
            facts.append(NumericFact(
                fact_id=name + year, entity="A", period=year, metric=f"{name} quý I/{year}",
                metric_norm=name, display_value=f"{value} {unit}", value=value, unit=unit,
                approx="exact" if unit == "%" else "approx", confidence=0.95, source_id=year,
                source_label=year, chunk_id=year, location="Bảng", quote=name, indicator_row=True,
            ))
    facts[1] = replace(facts[1], metric="Thu ngân sách nhà nước quý I/2025")
    answer = _quarterly_comparison(signals, facts)
    assert answer and [c.result_value for c in answer.calculations] == [0.46, 43000]
    assert "0,46 điểm phần trăm" in answer.headline
    assert "ước tính 43.000 tỷ đồng" in answer.headline
    for wrong in (replace(facts[-1], entity="B"), replace(facts[-1], metric="Thu NSNN quý II"),
                  replace(facts[-1], unit="triệu đồng")):
        assert _quarterly_comparison(signals, [*facts[:-1], wrong]) is None
    assert _quarterly_comparison(signals, [*facts, replace(facts[-1], value=10)]) is None
    faint = replace(facts[1], metric="Thu NSNN quý")
    assert _quarterly_comparison(signals, [facts[0], faint, *facts[2:]])
    other_quarter = replace(facts[0], metric="Tổng vốn quý II")
    assert not _quarterly_comparison(signals, [facts[0], faint, *facts[2:], other_quarter])


@pytest.mark.asyncio
async def test_reranker_reads_yes_no_probabilities_and_rejects_unrelated_output() -> None:
    top = [{"token": " Yes", "logprob": math.log(0.7)},
           {"token": "no", "logprob": math.log(0.3)}]

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        assert json.loads(request.content)["options"]["num_predict"] == 1
        return httpx.Response(200, json={"logprobs": [{"top_logprobs": top}]})

    adapter = OllamaLocalAdapter(timeout_seconds=5, max_response_bytes=100000,
                                 max_tokens=100, transport=httpx.MockTransport(handle))
    profile = ModelProfile("rank", "ollama_local", "http://127.0.0.1:11434/v1",
                           "qwen3-reranker:0.6b", frozenset({"rerank"}), PrivacyZone.INTERNAL, "v1")
    messages = [{"role": "user", "content": json.dumps({
        "query": "hộ chiếu", "candidates": [{"id": "a", "text": "thủ tục"}],
    })}]
    scores = json.loads(await adapter.rerank(messages, profile))["scores"]
    assert scores["a"] == pytest.approx(2.1)
    top.clear()
    with pytest.raises(AdapterError):
        await adapter.rerank(messages, profile)


def test_exact_page_continuations_reject_ambiguous_or_unmatched_text() -> None:
    from scripts.repair_missing_page_spans import continuations

    assert continuations("A\nB", "A", [(2, "B B")]) == [(0, "B")]
    assert continuations("A\nB\nC", "A", [(2, "2\nB"), (3, " C.")]) == [(2, "B"), (1, "C")]
    assert not continuations("A\nB", "A", [(2, "X B B")])
    assert not continuations("A\nB\nC", "A", [(2, "B!"), (3, "C")])
    assert not continuations("A B", "A", [(2, "B")])


@pytest.mark.asyncio
async def test_rerank_shares_only_full_passages_and_keeps_each_document() -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    from app.storage.comprehensive import Candidate, ComprehensiveSearch

    class Runtime:
        async def generate(self, stage, messages, *, principal_id, document_ids, parse):
            items = json.loads(messages[-1]["content"])["candidates"]
            assert sorted(document_ids) == ["x", "y", "z"]
            raw = json.dumps({"scores": {item["id"]: index for index, item in enumerate(items)}})
            return SimpleNamespace(content=parse(raw))

    service = ComprehensiveSearch(
        None, Runtime(), semantic_top_n=10, semantic_relative_threshold=0,
        rerank_top_n=10, rerank_batch_size=10, result_set_ttl_seconds=60, concept_min_terms=2,
    )
    rows = {key: {"text_original": "a" * 620 + suffix, "document_number": key}
            for key, suffix in zip("xyz", "bbc", strict=True)}
    for question, structural, expected in [("vật liệu", False, 2), ("mã 75", False, 3),
                                          ("vật liệu", True, 3)]:
        candidates = [Candidate(key, key) for key in rows]
        result = await service._rerank(
            question, candidates, uuid4(), True, prefetched_rows=rows, structural_query=structural,
        )
        assert result["reranked_count"] == 3 and result["unique_passages"] == expected
        if expected == 2:
            assert [item.document_id for item in candidates] == ["z", "x", "y"]
            assert [item.rerank_score for item in candidates] == [1, 0, 0]


def test_compound_column_labels_do_not_require_a_keyword_list() -> None:
    from app.reports.extractors import _parse_header_tokens_from_single_line

    assert _parse_header_tokens_from_single_line(
        "Mẻ thử Độ sáng / Độ mờ Phòng đo",
    ) == ["Mẻ thử", "Độ sáng / Độ mờ", "Phòng đo"]


@pytest.mark.parametrize("kind", ["clause", "paragraph"])
def test_tied_phrase_examples_keep_the_lead_and_vary_context_without_crossing_documents(
    kind: str,
) -> None:
    from app.storage.comprehensive import Candidate, _rank_phrase_examples

    phrase = "trạm đo nhiệt độ"
    entries = [
        ("first", phrase),
        ("repeat", f"{phrase}, {phrase}"),
        ("elsewhere", f"một {phrase} khác"),
        ("long", f"Đặt {phrase} ở phía bên kia đường ray."),
        ("balanced", f"Mỗi {phrase} mới"),
        ("context", f"Đặt {phrase} tại khu đo nhiệt độ ngoài trời."),
    ]
    rows = {key: {"node_type": kind, "text_original": text} for key, text in entries}
    hits = [Candidate(key, "b" if key == "elsewhere" else "a", tier="direct",
                      ranks={"exact": i}) for i, (key, _) in enumerate(entries, 1)]
    _rank_phrase_examples(hits, rows, phrase)
    assert [hit.node_id for hit in hits] == [
        "first", "context", "elsewhere", "balanced", "repeat", "long"
    ]


def test_specific_phrase_keeps_direct_alternatives_but_respects_the_citation_limit() -> None:
    from app.workflow.chat_answer import _pick_clauses

    phrase = "thiết bị đo khoảng cách"
    question = f"Văn bản nào nêu “{phrase}”?"
    items = [
        {"node_id": str(i), "node_type": "clause", "tier": "direct", "match": "phrase",
         "label": f"Khoản {i} Điều {article}", "quote_exact": f"{i}. Dùng {phrase} {suffix}.",
         "rank": i}
        for i, (article, suffix) in enumerate([
            (1, "trong nhà"), (1, "ngoài trời"), (2, "tại bến"), (1, "tại kho"),
        ], 1)
    ]
    picked, other = _pick_clauses(items, [], 2, keep_listing=False, question=question)
    assert [item["node_id"] for item in picked] == ["1", "2"]
    assert len(other["1"]) == 1
    picked, _ = _pick_clauses(items, [], 3, keep_listing=False, question=question)
    assert [item["node_id"] for item in picked] == ["1", "2", "3"]
    picked, _ = _pick_clauses(items, [], 1, keep_listing=False, question=question)
    assert len(picked) == 1


def test_cpu_rerank_uses_a_bounded_passage_around_late_query_hits() -> None:
    from app.storage.comprehensive import Candidate, _rerank_passage

    body = "Tiêu đề\n" + "chuỗi phụ " * 130 + "đồng hồ báo thức" + " phần sau" * 70
    focus = body.index("đồng")
    item = Candidate(
        "node", "doc", highlights=((0, 4), (focus, focus + 7), (focus + 8, focus + 16))
    )
    passage = _rerank_passage(item, body)
    assert "đồng hồ báo thức" in passage and len(passage) < 200
    assert passage in body
    semantic = Candidate("id", "doc", excerpt=(focus, focus + 180))
    assert _rerank_passage(semantic, body).startswith("đồng hồ báo thức")
    assert _rerank_passage(Candidate("id", "doc"), "Câu ngắn.") == "Câu ngắn."


def test_duplicate_numbers_inside_a_quoted_change_are_not_siblings() -> None:
    from app.storage.chat_retrieval import _outside_quoted_blocks

    nodes = [
        {"node_id": "a", "text_original": '1. Thay đoạn sau:\n"1. Một.'},
        {"node_id": "b", "text_original": '2. Hai."'},
        {"node_id": "c", "text_original": "2. Nội dung khác."},
    ]
    assert _outside_quoted_blocks({"b", "c"}, nodes) == {"c"}
    assert _outside_quoted_blocks({"b", "c"}, nodes[:1] + nodes[2:]) == {"b", "c"}


def test_question_proximity_keeps_qualifiers_but_checks_negation_and_scope() -> None:
    from app.synthesis.evidence_check import EvidenceCheck

    check = EvidenceCheck.for_question("Người tham gia hoạt động nghiên cứu được đề cập thế nào?")
    assert check.close_subject_match(
        {"quote_exact": "Người trực tiếp tham gia hoạt động nghiên cứu"}
    )
    for text in (
        "Người không tham gia hoạt động nghiên cứu",
        "Người bảo vệ. Tham gia hoạt động nghiên cứu",
    ):
        assert not check.close_subject_match({"quote_exact": text})
    check = EvidenceCheck.for_question(
        "Trong hoạt động nghiên cứu và phát triển, biện pháp nào được lấy làm chính?"
    )
    assert check.close_subject_match(
        {"quote_exact": "Trong hoạt động nghiên cứu và phát triển lấy thực nghiệm là chính."}
    )
    assert not check.close_subject_match(
        {"quote_exact": "Thành tích trong hoạt động nghiên cứu và phát triển."}
    )


def test_procedure_can_be_rephrased_without_implying_a_penalty() -> None:
    from app.synthesis.checks import ClaimEvidence, verify_claim

    quote = "Việc xử lý vi phạm hành chính trong lĩnh vực vận tải thực hiện trên hệ thống điện tử."
    evidence = {"k": ClaimEvidence(given=quote, quote=quote)}
    result = verify_claim(
        "Hệ thống điện tử được dùng để xử lý vi phạm hành chính trong vận tải.", ["k"], evidence
    )
    assert result.status == "verified"
    assert not verify_claim("Trong lĩnh vực vận tải có mức phạt tiền.", ["k"], evidence).keep
