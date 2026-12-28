"""Comprehensive domain-agnostic tests for Report Synthesis root-cause fixes (Phases 1-5).

Covers:
- Phase 1: Live progress tracker, ETA intervals, pre-run estimate endpoint, use_ai=False fast mode.
- Phase 2: PDF table recovery, n-gram phrase scoring, cross-doc boilerplate penalty, source filter.
- Phase 3: Two-branch evidence (quantitative NumericFact with approx flags + qualitative items),
  deterministic operators (compare, trend, max, sum, unit-safety, approx-safety), direct_answer.
- Phase 4: Structural JSON compaction (no [:14_000] slicing), hierarchical grouped Reduce with
  compact retry and partial preservation, skipping redundant AI Map calls on tabular corpora.
- Phase 5: Context-aware verification, contradiction flagging on negation claims, multi-domain
  fixtures (security/ANTT, budget revenue/expense, construction progress, exam statistics).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from app.api.v1.dependencies import get_principal
from app.api.v1.errors import api_error_handler
from app.api.v1.reports import router as reports_router
from app.auth_acl.policy import Principal
from app.reports.engine import (
    ReportService,
    ReportSourceBundle,
    SourceChunk,
    _serialize_mapped_budget,
    _verify_numbers_against_source,
)
from app.reports.extractors import _extract_pdf_page_segments, extract_temp_upload
from app.reports.facts import NumericFact, extract_facts_from_sources, parse_vietnamese_number
from app.reports.intent import classify_source_relevance, extract_query_signals
from app.reports.operators import build_direct_answer
from app.reports.progress import RunProgressTracker, estimate_before_run
from app.reports.store import ReportStore


@dataclass
class _Outcome:
    content: Any
    error_code: str | None = None


def _user() -> Principal:
    return Principal(id=str(uuid4()), roles=frozenset({"USER"}), clearance_rank=0)


# ---- Phase 1: Progress, ETA & use_ai=False --------------------------------


@pytest.mark.asyncio
async def test_pre_run_estimate_endpoint_and_fast_mode_skips_ai() -> None:
    user = _user()
    app = FastAPI()
    app.add_exception_handler(Exception, api_error_handler)
    app.add_exception_handler(HTTPException, api_error_handler)
    app.include_router(reports_router)
    app.dependency_overrides[get_principal] = lambda: user

    class _EstimatingRuntime:
        def __init__(self) -> None:
            self.generate_calls = 0

        async def estimate_stage_seconds(self, stage: str = "report") -> dict[str, Any]:
            assert stage == "report"
            return {
                "ai_available": True,
                "per_call_seconds": 60.0,
                "basis": "history",
                "timeout_seconds": 120.0,
            }

        async def generate(self, *args: Any, **kwargs: Any) -> _Outcome:
            self.generate_calls += 1
            return _Outcome(content=None, error_code="ai_unavailable")

    runtime = _EstimatingRuntime()
    store = ReportStore()
    service = ReportService(None, runtime, store=store)
    app.state.report_service = service

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # AI estimate for 8 sources at 60s/call should suggest fast mode (>5 min).
        est_ai = await client.get("/api/v1/reports/estimate?sources=8&use_ai=true")
        assert est_ai.status_code == 200
        body_ai = est_ai.json()
        assert body_ai["eta_basis"] == "history"
        assert body_ai["suggest_fast_mode"] is True
        assert body_ai["eta_min_seconds"] > 0

        # Fast-mode estimate takes only a few seconds and does not suggest switching.
        est_fast = await client.get("/api/v1/reports/estimate?sources=8&use_ai=false")
        assert est_fast.status_code == 200
        body_fast = est_fast.json()
        assert body_fast["eta_basis"] == "deterministic"
        assert body_fast["suggest_fast_mode"] is False
        assert body_fast["eta_max_seconds"] <= 10

        # Upload a file and run with use_ai=false -> zero AI calls and no AI error notice.
        csv_payload = "Đơn vị,Thu (tỷ đồng)\nHuyện A,120\n".encode()
        up = await client.post(
            "/api/v1/reports/temp-files",
            files=[("files", ("ngan_sach.csv", csv_payload, "text/csv"))],
        )
        assert up.status_code == 201
        fid = up.json()["uploaded"][0]["file_id"]
        uploaded = service.build_temp_sources(str(user.id), [fid])
        assert uploaded[0].chunks[0].source_format == "csv"

        run_resp = await client.post(
            "/api/v1/reports/runs",
            json={
                "prompt": "Thu ngân sách huyện A bao nhiêu?",
                "document_ids": [],
                "temp_file_ids": [fid],
                "include_proposals": False,
                "use_ai": False,
            },
        )
        assert run_resp.status_code == 202
        run_id = run_resp.json()["run_id"]
        rec = store.get_run(run_id, user.id)
        assert rec is not None and rec.task is not None
        await rec.task

        detail = (await client.get(f"/api/v1/reports/runs/{run_id}")).json()
        assert detail["status"] == "completed"
        assert detail["use_ai"] is False
        assert detail["eta_min_seconds"] is None
        assert runtime.generate_calls == 0
        assert detail["result"]["model_notice"] is None


def test_progress_tracker_recomputes_eta_when_circuit_breaker_trips() -> None:
    tracker = RunProgressTracker(
        total_sources=6,
        ai_active=True,
        prior_ai_seconds=50.0,
        prior_basis="history",
        planned_ai_maps=6,
        planned_ai_reduces=1,
    )
    tracker.enter_phase("ai_map", "Đang phân tích (1/6)", expected_step_seconds=50.0)
    rem_before, basis_before, _ = tracker.remaining_estimate()
    assert basis_before == "history"
    assert rem_before is not None and rem_before >= 250.0

    tracker.record_ai_call(40.0, kind="map")
    tracker.disable_ai()
    rem_after, basis_after, _ = tracker.remaining_estimate()
    assert basis_after == "deterministic"
    assert rem_after is not None and rem_after < 10.0

    pre = estimate_before_run(
        source_count=5,
        use_ai=True,
        per_call_seconds=20.0,
        basis="default",
        ai_available=True,
    )
    assert pre["eta_min_seconds"] <= pre["eta_max_seconds"]


# ---- Phase 2: PDF table extraction, n-gram & source filtering -------------


def test_pdf_table_recovery_handles_aligned_stacked_and_compact_headers() -> None:
    # Pattern 1: multi-space aligned columns
    segs1 = _extract_pdf_page_segments(
        [
            "1. Tổng hợp ngân sách",
            "Đơn vị   Thu ngân sách   Chi đầu tư",
            "Quận 1   1.250 tỷ đồng   420 tỷ đồng",
            "Quận 2   980 tỷ đồng     310 tỷ đồng",
        ]
    )
    assert any(is_tbl for is_tbl, _ in segs1)
    tbl1 = next(payload for is_tbl, payload in segs1 if is_tbl)
    assert len(tbl1) == 3

    # Pattern 2: stacked cells under generic column headers
    segs2 = _extract_pdf_page_segments(
        [
            "3. Bảng số liệu tổng hợp",
            "Chỉ tiêu",
            "Giá trị",
            "Nguồn",
            "Tỷ lệ giải ngân",
            "94,5%",
            "Kho bạc Nhà nước",
            "Số dự án hoàn thành",
            "18 dự án",
            "Sở Kế hoạch",
        ]
    )
    assert any(is_tbl for is_tbl, _ in segs2)
    tbl2 = next(payload for is_tbl, payload in segs2 if is_tbl)
    assert tbl2[0] == ["Chỉ tiêu", "Giá trị", "Nguồn"]
    assert tbl2[1][0] == "Tỷ lệ giải ngân" and tbl2[1][1] == "94,5%"

    # Pattern 3: compact single-line header followed by row lines
    segs3 = _extract_pdf_page_segments(
        [
            "Chỉ tiêu Giá trị Nguồn",
            "Tỷ lệ hoàn thành 98,41% Báo cáo Q4",
            "Số sáng kiến 217 đơn vị Sở Nội vụ",
        ]
    )
    assert any(is_tbl for is_tbl, _ in segs3)


def test_source_relevance_narrows_named_entities_and_keeps_global_scope() -> None:
    bundles = [
        ReportSourceBundle(
            source_id=f"s_{name}_{yr}",
            origin="personal_temp",
            label=f"BC_{name}_{yr}.pdf",
            title=f"Báo cáo năm {yr} của {name}",
            doc_type_label="PDF",
            issuing_body=name,
            publication_date=f"{yr}-07-01",
            classification_rank=0,
            document_id=None,
            chunks=(),
        )
        for name in ("Huyện Bắc", "Huyện Nam", "Huyện Đông", "Huyện Tây")
        for yr in (2024, 2025, 2026)
    ]

    # Specific compare prompt -> narrows to the 2 named entities in 2024 only.
    sig_cmp = extract_query_signals("So sánh thu ngân sách năm 2024 của Huyện Bắc và Huyện Nam")
    rel_cmp = classify_source_relevance(bundles, sig_cmp)
    primaries = {sid for sid, r in rel_cmp.items() if r == "primary"}
    assert primaries == {"s_Huyện Bắc_2024", "s_Huyện Nam_2024"}

    # Global extremum prompt -> keeps every source as primary.
    sig_max = extract_query_signals("Trong 12 tài liệu, địa phương/năm nào thu cao nhất?")
    rel_max = classify_source_relevance(bundles, sig_max)
    assert all(r == "primary" for r in rel_max.values())


# ---- Phase 3: Multi-domain quantitative & qualitative direct answers ------


def test_vietnamese_number_parsing_and_multi_domain_operators() -> None:
    assert parse_vietnamese_number("99,8") == pytest.approx(99.8)
    assert parse_vietnamese_number("136.000") == pytest.approx(136000.0)
    assert parse_vietnamese_number("12.345,67") == pytest.approx(12345.67)

    # Domain 1: Budget CSV (compare, sum, avg in tỷ đồng).
    csv_budget = (
        "Đơn vị,Thu ngân sách (tỷ đồng),Tỷ lệ hoàn thành (%)\n"
        "Huyện A,540,108%\n"
        "Huyện B,410,96%\n"
        "Huyện C,620,112%\n"
    ).encode()
    ext = extract_temp_upload("NganSach_2026.csv", csv_budget)
    bundle = ReportSourceBundle(
        source_id="tmp_budget",
        origin="personal_temp",
        label=ext.filename,
        title=ext.filename,
        doc_type_label="CSV",
        issuing_body=None,
        publication_date="2026-06-01",
        classification_rank=0,
        document_id=None,
        chunks=tuple(
            SourceChunk(
                chunk_id=f"c_{i}",
                location=s.location,
                heading=s.heading,
                text=s.text,
                is_table=s.is_table,
            )
            for i, s in enumerate(ext.sections, start=1)
        ),
    )
    facts = extract_facts_from_sources([bundle], {bundle.source_id: list(bundle.chunks)})

    # Sum across units in tỷ đồng -> 540 + 410 + 620 = 1.570 tỷ đồng.
    sig_sum = extract_query_signals("Tổng cộng thu ngân sách của các huyện là bao nhiêu tỷ đồng?")
    da_sum = build_direct_answer(
        signals=sig_sum,
        facts=facts,
        qualitative_items=[],
        source_relevance={bundle.source_id: "primary"},
    )
    assert da_sum is not None
    assert da_sum.mode == "computed"
    assert any(c.result_value == pytest.approx(1570.0) for c in da_sum.calculations)

    # Max across units -> Huyện C (620 tỷ đồng).
    sig_max = extract_query_signals("Đơn vị nào có thu ngân sách cao nhất?")
    da_max = build_direct_answer(
        signals=sig_max,
        facts=facts,
        qualitative_items=[],
        source_relevance={bundle.source_id: "primary"},
    )
    assert da_max is not None
    assert "Huyện C" in da_max.headline and "620" in da_max.headline


def test_annual_indicators_keep_middle_period_and_distinguish_numeric_labels() -> None:
    from dataclasses import replace

    rows = [
        NumericFact(
            fact_id=f"{year}-{metric}", source_id=str(year), entity=f"Xưởng A {year}",
            period=str(year), metric=metric, metric_norm=metric, display_value=f"{value} kg",
            value=value, unit="kg", confidence=1, source_label=str(year), chunk_id="c",
            location="Bảng", approx="exact", quote=f"{metric} | {value} kg", indicator_row=True,
        )
        for year, amount in [(2033, 8), (2031, 10), (2032, 19)]
        for metric, value in [("Lượng mẫu 1", amount), ("Lượng mẫu 2", 4), ("Lượng mẫu 10", 1)]
    ]

    def compare(facts: list[NumericFact]):
        return build_direct_answer(
            signals=extract_query_signals(
                "So sánh lượng mẫu 1 và lượng mẫu 2 trong các năm 2031, 2032, 2033."
            ), facts=facts, qualitative_items=[], source_relevance={},
        )

    answer = compare(rows)
    assert answer and len(answer.citations) == 6
    assert [c.result_value for c in answer.calculations] == [-2, 0]
    assert "19 kg" in answer.bullets[0]
    from app.reports.engine import _reduce_messages, _unbacked_comparison_number

    assert _unbacked_comparison_number("Có 7 xưởng tham gia.", answer)
    assert not _unbacked_comparison_number("Lượng mẫu 1 năm 2032 đạt 19 kg.", answer)
    prompt = _reduce_messages("So sánh các năm", False, [], direct_answer_hint=answer)
    assert "19 kg" in prompt[-1]["content"] and "Lượng mẫu 2" in prompt[-1]["content"]
    for invalid in [rows[1:], [replace(rows[0], unit="g"), *rows[1:]]]:
        result = compare(invalid)
        assert result and result.missing_indicator and not result.calculations


def test_approximate_values_never_emit_hard_subtraction_and_mixed_units_do_not_mix() -> None:
    # Domain 2: Construction progress with approximate values (>80% vs ~92%).
    src_a = ReportSourceBundle(
        source_id="tmp_da_a",
        origin="personal_temp",
        label="DuAn_A_2026.txt",
        title="Tiến độ Dự án A năm 2026",
        doc_type_label="TXT",
        issuing_body="Dự án A",
        publication_date="2026-05-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                chunk_id="a1",
                location="Mục 1",
                heading="Tiến độ",
                text="Tiến độ giải ngân Dự án A đạt hơn 80% và tổng vốn khoảng 120 tỷ đồng.",
            ),
        ),
    )
    src_b = ReportSourceBundle(
        source_id="tmp_da_b",
        origin="personal_temp",
        label="DuAn_B_2026.txt",
        title="Tiến độ Dự án B năm 2026",
        doc_type_label="TXT",
        issuing_body="Dự án B",
        publication_date="2026-05-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                chunk_id="b1",
                location="Mục 1",
                heading="Tiến độ",
                text="Tiến độ giải ngân Dự án B đạt gần 92% kế hoạch.",
            ),
        ),
    )
    facts = extract_facts_from_sources(
        [src_a, src_b],
        {"tmp_da_a": list(src_a.chunks), "tmp_da_b": list(src_b.chunks)},
    )
    sig = extract_query_signals("So sánh tiến độ giải ngân của Dự án A và Dự án B")
    da = build_direct_answer(
        signals=sig,
        facts=facts,
        qualitative_items=[],
        source_relevance={"tmp_da_a": "primary", "tmp_da_b": "primary"},
    )
    assert da is not None
    assert da.calculations
    # Approximate values must NOT compute a fabricated hard difference (e.g. 12 điểm %).
    assert da.calculations[0].result_value is None
    assert da.calculations[0].is_auto_calculated is False


@pytest.mark.asyncio
async def test_multi_source_quantitative_regression_with_boilerplate() -> None:
    """Verify exact diff (0,12), trend (-1,1), diff (134), and max (770) despite boilerplate."""
    user = _user()
    boiler = (
        "Năm 2026: theo dõi thêm các thông tin về điểm thi, phổ điểm, công tác tổ chức thi "
        "và các biện pháp bảo đảm an toàn, nghiêm túc tại địa phương."
    )
    sources = [
        ReportSourceBundle(
            source_id="s_alpha_2024",
            origin="personal_temp",
            label="BC_Alpha_2024.pdf",
            title="Kỳ thi 2024 - Tỉnh Alpha",
            doc_type_label="PDF",
            issuing_body="Tỉnh Alpha",
            publication_date="2024-07-18",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c1",
                    location="Trang 1",
                    heading="Kết quả",
                    text=f"Tỷ lệ tốt nghiệp năm 2024 của Tỉnh Alpha đạt 99,8%.\n{boiler}",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_beta_2024",
            origin="personal_temp",
            label="BC_Beta_2024.pdf",
            title="Kỳ thi 2024 - Tỉnh Beta",
            doc_type_label="PDF",
            issuing_body="Tỉnh Beta",
            publication_date="2024-07-18",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c2",
                    location="Trang 1",
                    heading="Kết quả",
                    text=f"Tỷ lệ tốt nghiệp năm 2024 của Tỉnh Beta đạt 99,68%.\n{boiler}",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_gamma_2025",
            origin="personal_temp",
            label="BC_Gamma_2025.pdf",
            title="Kỳ thi 2025 - Tỉnh Gamma",
            doc_type_label="PDF",
            issuing_body="Tỉnh Gamma",
            publication_date="2025-07-18",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c3",
                    location="Trang 1",
                    heading="Kết quả",
                    text=f"Tỷ lệ tốt nghiệp năm 2025 của Tỉnh Gamma đạt 98,41%.\n{boiler}",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_gamma_2026",
            origin="personal_temp",
            label="BC_Gamma_2026.pdf",
            title="Kỳ thi 2026 - Tỉnh Gamma",
            doc_type_label="PDF",
            issuing_body="Tỉnh Gamma",
            publication_date="2026-07-03",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c4",
                    location="Trang 1",
                    heading="Kết quả",
                    text=(
                        "Tỷ lệ tốt nghiệp năm 2026 của Tỉnh Gamma đạt 97,31%.\n"
                        f"Tỉnh Gamma có 217 điểm 10.\n{boiler}"
                    ),
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_delta_2026",
            origin="personal_temp",
            label="BC_Delta_2026.pdf",
            title="Kỳ thi 2026 - Tỉnh Delta",
            doc_type_label="PDF",
            issuing_body="Tỉnh Delta",
            publication_date="2026-07-03",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c5",
                    location="Trang 1",
                    heading="Kết quả",
                    text=f"Tỉnh Delta ghi nhận 83 điểm 10.\n{boiler}",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_beta_2026",
            origin="personal_temp",
            label="BC_Beta_2026.pdf",
            title="Kỳ thi 2026 - Tỉnh Beta",
            doc_type_label="PDF",
            issuing_body="Tỉnh Beta",
            publication_date="2026-07-01",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    chunk_id="c6",
                    location="Trang 1",
                    heading="Kết quả",
                    text=(
                        "Tỉnh Beta có 770 điểm 10 và hơn 136.000 bài thi dưới trung bình.\n"
                        f"{boiler}"
                    ),
                ),
            ),
        ),
    ]

    service = ReportService(None, None)

    # 1. Compare 99,8% vs 99,68% -> 0,12 điểm phần trăm.
    r1 = service.start_run(
        principal=user,
        prompt=(
            "So sánh tỷ lệ tốt nghiệp năm 2024 của Tỉnh Alpha và Tỉnh Beta; "
            "chênh lệch bao nhiêu?"
        ),
        include_proposals=False,
        use_ai=False,
        system_sources=[],
        temp_sources=sources,
    )
    assert r1.task is not None
    await r1.task
    assert r1.result is not None
    da1 = r1.result["direct_answer"]
    assert da1 is not None and "0,12" in da1["headline"]

    # 2. Trend 98,41% -> 97,31% -> giảm 1,1 điểm phần trăm.
    r2 = service.start_run(
        principal=user,
        prompt=(
            "Tỷ lệ tốt nghiệp của Tỉnh Gamma năm 2025 và năm 2026 là bao nhiêu? "
            "Nhận xét xu hướng."
        ),
        include_proposals=False,
        use_ai=False,
        system_sources=[],
        temp_sources=sources,
    )
    assert r2.task is not None
    await r2.task
    assert r2.result is not None
    da2 = r2.result["direct_answer"]
    assert da2 is not None and "giảm" in da2["headline"] and "1,1" in da2["headline"]

    # 3. Max điểm 10 across all sources despite repeated boilerplate -> 770 điểm 10.
    r3 = service.start_run(
        principal=user,
        prompt="Trong 6 tài liệu, địa phương/năm nào ghi nhận số điểm 10 cao nhất? Nêu con số.",
        include_proposals=False,
        use_ai=False,
        system_sources=[],
        temp_sources=sources,
    )
    assert r3.task is not None
    await r3.task
    assert r3.result is not None
    da3 = r3.result["direct_answer"]
    assert da3 is not None and "770" in da3["headline"]

    # 4. Compare 217 vs 83 điểm 10 -> 134 điểm 10.
    r4 = service.start_run(
        principal=user,
        prompt="So sánh số điểm 10 của Tỉnh Gamma và Tỉnh Delta năm 2026; hơn bao nhiêu?",
        include_proposals=False,
        use_ai=False,
        system_sources=[],
        temp_sources=sources,
    )
    assert r4.task is not None
    await r4.task
    assert r4.result is not None
    da4 = r4.result["direct_answer"]
    assert da4 is not None and "134" in da4["headline"]


# ---- Phase 4: Structural JSON compaction & Hierarchical Reduce ------------


def test_serialize_mapped_budget_always_produces_valid_json() -> None:
    huge_mapped = [
        {
            "source_id": f"src_{i}",
            "unit_label": f"Đơn vị {i}",
            "summary": "Báo cáo tình hình thực hiện nhiệm vụ trọng tâm năm 2026. " * 20,
            "highlights": [
                {"label": f"Mục {j}", "text": "Nội dung chi tiết có số liệu 125,5 tỷ đồng. " * 15}
                for j in range(10)
            ],
        }
        for i in range(18)
    ]
    serialized = _serialize_mapped_budget(huge_mapped, budget_chars=5_000)
    parsed = json.loads(serialized)
    assert isinstance(parsed, list)
    assert len(parsed) == 18


@pytest.mark.asyncio
async def test_hierarchical_reduce_preserves_partial_results_and_retries_compact() -> None:
    user = _user()

    # Case A: 2 sources, reduce #1 times out, compact retry #2 succeeds.
    class _RetryRuntime:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        async def generate(
            self,
            stage: str,
            messages: list[dict[str, str]],
            *,
            principal_id: str,
            document_ids: list[str],
            parse: Any,
            accept: Any,
            max_tokens_override: int | None = None,
        ) -> _Outcome:
            self.calls.append({"stage": stage, "max_tokens": max_tokens_override})
            idx = len(self.calls)
            if idx <= 2:
                raw = json.dumps(
                    {
                        "unit_label": f"Đơn vị {idx}",
                        "summary": f"Đơn vị {idx} có 10{idx} vụ vi phạm.",
                        "highlights": [{"label": "Số vụ", "text": f"10{idx} vụ vi phạm."}],
                        "strengths": [],
                        "difficulties": [],
                        "source_directions": [],
                    },
                    ensure_ascii=False,
                )
                return _Outcome(content=parse(raw))
            if idx == 3:
                return _Outcome(content=None, error_code="ai_timeout")
            raw_red = json.dumps(
                {
                    "title": "Tổng hợp sau thử lại",
                    "overview": "Hai đơn vị ghi nhận lần lượt 101 và 102 vụ vi phạm.",
                    "sections": [
                        {
                            "key": "sec_1",
                            "title": "Số liệu vi phạm",
                            "items": [
                                {
                                    "label": "Đơn vị 1",
                                    "text": "Đơn vị 1 có 101 vụ vi phạm.",
                                    "source_ids": ["s1"],
                                }
                            ],
                        }
                    ],
                    "proposals": [],
                },
                ensure_ascii=False,
            )
            return _Outcome(content=parse(raw_red))

    s1 = ReportSourceBundle(
        source_id="s1",
        origin="personal_temp",
        label="BC_1.txt",
        title="Báo cáo 1",
        doc_type_label="TXT",
        issuing_body="Đơn vị 1",
        publication_date="2026-01-01",
        classification_rank=0,
        document_id=None,
        chunks=(SourceChunk("c1", "Mục 1", "ANTT", "Đơn vị 1 có 101 vụ vi phạm."),),
    )
    s2 = ReportSourceBundle(
        source_id="s2",
        origin="personal_temp",
        label="BC_2.txt",
        title="Báo cáo 2",
        doc_type_label="TXT",
        issuing_body="Đơn vị 2",
        publication_date="2026-01-01",
        classification_rank=0,
        document_id=None,
        chunks=(SourceChunk("c2", "Mục 1", "ANTT", "Đơn vị 2 có 102 vụ vi phạm."),),
    )

    rt = _RetryRuntime()
    svc = ReportService(None, rt)
    run = svc.start_run(
        principal=user,
        prompt="Tổng hợp tình hình an ninh trật tự các đơn vị",
        include_proposals=False,
        system_sources=[],
        temp_sources=[s1, s2],
    )
    assert run.task is not None
    await run.task
    assert run.result is not None
    assert run.result["ai_stats"]["reduce_succeeded"] is True
    assert run.result["title"] == "Tổng hợp sau thử lại"
    # Respect stage_policies max_output_tokens (no artificial low cap that breaks thinking models).
    assert rt.calls[0]["max_tokens"] is None
    assert rt.calls[3]["max_tokens"] is None

    # Case B: 8 short quantitative sources with "cao nhất" -> skips redundant AI Map,
    # runs 2 grouped partial reduces, and preserves partial results if final merge times out.
    class _GroupedPartialRuntime:
        def __init__(self) -> None:
            self.calls = 0

        async def generate(
            self,
            stage: str,
            messages: list[dict[str, str]],
            *,
            principal_id: str,
            document_ids: list[str],
            parse: Any,
            accept: Any,
            max_tokens_override: int | None = None,
        ) -> _Outcome:
            self.calls += 1
            if self.calls <= 2:
                raw = json.dumps(
                    {
                        "title": f"Tổng hợp nhóm {self.calls}",
                        "overview": f"Nhóm {self.calls} đã tổng hợp đủ số vụ vi phạm.",
                        "sections": [
                            {
                                "key": f"g_{self.calls}",
                                "title": "Tình hình số vụ",
                                "items": [
                                    {
                                        "label": f"Nhóm {self.calls}",
                                        "text": f"Ghi nhận 12{self.calls} vụ vi phạm.",
                                        "source_ids": [f"src_{self.calls}"],
                                    }
                                ],
                            }
                        ],
                        "proposals": [],
                    },
                    ensure_ascii=False,
                )
                return _Outcome(content=parse(raw))
            # Final merge call times out.
            return _Outcome(content=None, error_code="ai_timeout")

    eight_sources = [
        ReportSourceBundle(
            source_id=f"src_{i}",
            origin="personal_temp",
            label=f"ANTT_Huyen{i}_2026.txt",
            title=f"Báo cáo ANTT Huyện {i} năm 2026",
            doc_type_label="TXT",
            issuing_body=f"Huyện {i}",
            publication_date="2026-06-01",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    f"ch_{i}",
                    "Mục 1",
                    "Số liệu",
                    f"Huyện {i} ghi nhận {120 + i} vụ vi phạm trong năm 2026.",
                ),
            ),
        )
        for i in range(1, 9)
    ]
    rt_grp = _GroupedPartialRuntime()
    svc_grp = ReportService(None, rt_grp)
    run_grp = svc_grp.start_run(
        principal=user,
        prompt="Trong 8 huyện, huyện nào có số vụ vi phạm cao nhất năm 2026?",
        include_proposals=False,
        system_sources=[],
        temp_sources=eight_sources,
    )
    assert run_grp.task is not None
    await run_grp.task
    assert run_grp.result is not None
    # Skipped 8 redundant Map calls -> only 2 partial reduces + 1 failed final merge = 3 calls!
    assert rt_grp.calls == 3
    assert run_grp.result["ai_stats"]["reduce_succeeded"] is True
    assert "từng phần" in (run_grp.result["model_notice"] or "")
    assert "Huyện 8" in (run_grp.result["direct_answer"]["headline"] or "")


# ---- Phase 5: Context-aware verification & negation contradiction ---------


def test_verification_flags_context_mismatch_and_contradictory_negation() -> None:
    # 50% exists in source, but for foreign-language selection, NOT graduation rate.
    source_text = (
        "Thống kê đăng ký môn tự chọn: hơn 50% thí sinh đăng ký môn Ngoại ngữ. "
        "Các điểm thi chuẩn bị đầy đủ cơ sở vật chất."
    )
    st_ctx, note_ctx = _verify_numbers_against_source(
        "Tỷ lệ đỗ tốt nghiệp ghi nhận mức hơn 50%.",
        source_text,
    )
    assert st_ctx == "needs_review"
    assert note_ctx is not None and "khác ngữ cảnh" in note_ctx

    # Negation claim when grounded facts exist -> flagged needs_review.
    st_neg, note_neg = _verify_numbers_against_source(
        "Tài liệu không có dữ liệu nào để so sánh giữa hai đơn vị.",
        source_text,
        has_grounded_facts=True,
    )
    assert st_neg == "needs_review"
    assert note_neg is not None and "mâu thuẫn" in note_neg

    # Qualitative claim without numbers remains checked (does not break qualitative reports).
    st_qual, _ = _verify_numbers_against_source(
        "Khó khăn lớn nhất là thiếu biên chế công an xã và phương tiện tuần tra.",
        "Khó khăn lớn nhất là thiếu biên chế công an xã và phương tiện tuần tra.",
    )
    assert st_qual == "checked"

    # Extended negation phrasing ("không cung cấp bất kỳ số liệu nào", "không tìm thấy số liệu...").
    st_neg2, note_neg2 = _verify_numbers_against_source(
        "Các nguồn tài liệu đã trích xuất không cung cấp bất kỳ số liệu nào về đơn vị B.",
        source_text,
        has_grounded_facts=True,
    )
    assert st_neg2 == "needs_review"
    assert note_neg2 is not None and "mâu thuẫn" in note_neg2


# ---- Regression for 2026-12-13 retest findings (8 software bugs) ----------


def test_pdf_table_3col_preserves_numbers_embedded_in_metric_labels() -> None:
    segs = _extract_pdf_page_segments(
        [
            "Chỉ tiêu Giá trị Nguồn",
            "Số điểm 10 272 điểm 10 Báo A 18/7/2025",
            "Trường đạt tỷ lệ 100% 24/37 trường Báo B 18/7/2024",
            "Quý 1 540 tỷ đồng Bộ Tài chính",
        ]
    )
    tbl = next(payload for is_tbl, payload in segs if is_tbl)
    assert tbl[1] == ["Số điểm 10", "272 điểm 10", "Báo A 18/7/2025"]
    assert tbl[2] == ["Trường đạt tỷ lệ 100%", "24/37 trường", "Báo B 18/7/2024"]
    assert tbl[3] == ["Quý 1", "540 tỷ đồng", "Bộ Tài chính"]


def test_acronym_matching_underscore_year_and_no_self_compare() -> None:
    bundles = [
        ReportSourceBundle(
            source_id="s_alpha",
            origin="personal_temp",
            label="BC_BAC_NINH_2024.pdf",
            title="BC_BAC_NINH_2024.pdf",
            doc_type_label="PDF",
            issuing_body=None,
            publication_date=None,
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    "c_a1",
                    "Trang 1",
                    "Thông tin",
                    "Địa phương: Bắc Ninh\nTỷ lệ hoàn thành năm 2024 đạt 99,8%.",
                ),
                SourceChunk(
                    "c_a2",
                    "Trang 1",
                    "Nhận định",
                    "Tỷ lệ hoàn thành được ghi nhận: 99,8%.",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_tphcm",
            origin="personal_temp",
            label="BC_TPHCM_2024.pdf",
            title="BC_TPHCM_2024.pdf",
            doc_type_label="PDF",
            issuing_body=None,
            publication_date=None,
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    "c_b1",
                    "Trang 1",
                    "Thông tin",
                    "Địa phương: TP Hồ Chí Minh\nTỷ lệ hoàn thành năm 2024 đạt 99,68%.",
                ),
            ),
        ),
        ReportSourceBundle(
            source_id="s_other",
            origin="personal_temp",
            label="BC_QUANG_NAM_2024.pdf",
            title="BC_QUANG_NAM_2024.pdf",
            doc_type_label="PDF",
            issuing_body=None,
            publication_date=None,
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    "c_c1",
                    "Trang 1",
                    "Thông tin",
                    "Địa phương: Quảng Nam\nTỷ lệ hoàn thành năm 2024 đạt 98,5%.",
                ),
            ),
        ),
    ]
    sig = extract_query_signals(
        "So sánh tỷ lệ hoàn thành năm 2024 của Bắc Ninh và TP.HCM; chênh lệch bao nhiêu?"
    )
    rel = classify_source_relevance(bundles, sig)
    assert rel["s_alpha"] == "primary"
    assert rel["s_tphcm"] == "primary"
    assert rel["s_other"] == "background"

    facts = extract_facts_from_sources(
        bundles, {b.source_id: list(b.chunks) for b in bundles}
    )
    # Underscore filename *_2024.pdf must populate period="2024" and dedupe duplicate 99,8%.
    alpha_facts = [f for f in facts if f.source_id == "s_alpha"]
    assert len(alpha_facts) == 1
    assert alpha_facts[0].period == "2024"

    da = build_direct_answer(
        signals=sig,
        facts=facts,
        qualitative_items=[],
        source_relevance=rel,
    )
    assert da is not None
    assert "0,12" in da.headline
    assert "bằng nhau" not in da.headline


def test_sub_unit_threshold_and_national_clause_excluded_from_entity_max() -> None:
    s1 = ReportSourceBundle(
        source_id="s1",
        origin="personal_temp",
        label="BC_Tinh1_2024.pdf",
        title="BC_Tinh1_2024.pdf",
        doc_type_label="PDF",
        issuing_body="Tỉnh Một",
        publication_date="2024-07-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "c1",
                "Trang 1",
                "Kết quả",
                (
                    "Tỷ lệ hoàn thành năm 2024 của Tỉnh Một đạt 99,8%, "
                    "cao hơn bình quân cả nước (7,5%).\n"
                    "Cả nước có hơn 10.000 điểm 10, Tỉnh Một dẫn đầu."
                ),
            ),
        ),
    )
    s2 = ReportSourceBundle(
        source_id="s2",
        origin="personal_temp",
        label="BC_Tinh2_2024.pdf",
        title="BC_Tinh2_2024.pdf",
        doc_type_label="PDF",
        issuing_body="Tỉnh Hai",
        publication_date="2024-07-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "c2",
                "Trang 1",
                "Kết quả",
                (
                    "Có 24/37 trường có kết quả đạt 100%.\n"
                    "Tỉnh Hai ghi nhận 770 điểm 10."
                ),
            ),
        ),
    )
    s3 = ReportSourceBundle(
        source_id="s3",
        origin="personal_temp",
        label="BC_Tinh1_2025.pdf",
        title="BC_Tinh1_2025.pdf",
        doc_type_label="PDF",
        issuing_body="Tỉnh Một",
        publication_date="2025-07-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "c3",
                "Trang 1",
                "Kết quả",
                "Tỉnh Một có 200 trường đạt tỷ lệ hoàn thành 100%.",
            ),
        ),
    )
    all_src = [s1, s2, s3]
    facts = extract_facts_from_sources(
        all_src, {s.source_id: list(s.chunks) for s in all_src}
    )

    # Max rate in 2024 must pick Tỉnh Một 99,8%, NOT 100% of 24/37 schools or 2025!
    sig_rate = extract_query_signals(
        "Địa phương nào có tỷ lệ hoàn thành cao nhất năm 2024?"
    )
    da_rate = build_direct_answer(
        signals=sig_rate,
        facts=facts,
        qualitative_items=[],
        source_relevance={s.source_id: "primary" for s in all_src},
    )
    assert da_rate is not None
    assert "99,8%" in da_rate.headline
    assert "100%" not in da_rate.headline

    # Max điểm 10 at provincial level must pick 770, NOT 10.000 national figure!
    sig_d10 = extract_query_signals(
        "Địa phương nào có số điểm 10 cao nhất (không tính số liệu toàn quốc)?"
    )
    da_d10 = build_direct_answer(
        signals=sig_d10,
        facts=facts,
        qualitative_items=[],
        source_relevance={s.source_id: "primary" for s in all_src},
    )
    assert da_d10 is not None
    assert "770" in da_d10.headline
    assert "10.000" not in da_d10.headline


@pytest.mark.asyncio
async def test_hierarchical_reduce_final_merge_preserves_real_citations() -> None:
    user = _user()

    class _GroupIdMergeRuntime:
        def __init__(self) -> None:
            self.calls = 0

        async def generate(
            self,
            stage: str,
            messages: list[dict[str, str]],
            *,
            principal_id: str,
            document_ids: list[str],
            parse: Any,
            accept: Any,
            max_tokens_override: int | None = None,
        ) -> _Outcome:
            self.calls += 1
            if self.calls <= 2:
                raw = json.dumps(
                    {
                        "title": f"Nhóm {self.calls}",
                        "overview": f"Tóm tắt nhóm {self.calls}.",
                        "sections": [
                            {
                                "key": f"sec_{self.calls}",
                                "title": "Tăng trưởng GRDP",
                                "items": [
                                    {
                                        "label": f"Tỉnh {self.calls}",
                                        "text": f"Tỉnh {self.calls} tăng trưởng 9,{self.calls}%.",
                                        "source_ids": [f"src_{self.calls}"],
                                    }
                                ],
                            }
                        ],
                        "proposals": [],
                    },
                    ensure_ascii=False,
                )
                return _Outcome(content=parse(raw))
            # Final merge returns group placeholder and empty source_ids -> engine must restore.
            raw_final = json.dumps(
                {
                    "title": "Tổng hợp tăng trưởng GRDP 2025",
                    "overview": "Tỉnh 8 đạt tăng trưởng cao nhất 9,8%.",
                    "sections": [
                        {
                            "key": "sec_top",
                            "title": "Địa phương dẫn đầu",
                            "items": [
                                {
                                    "label": "Tỉnh 8",
                                    "text": "Tỉnh 8 đạt tăng trưởng GRDP 9,8% năm 2025.",
                                    "source_ids": ["group_2"],
                                },
                                {
                                    "label": "Tỉnh 1",
                                    "text": "Tỉnh 1 đạt tăng trưởng GRDP 9,1% năm 2025.",
                                    "source_ids": [],
                                },
                            ],
                        }
                    ],
                    "proposals": [],
                },
                ensure_ascii=False,
            )
            return _Outcome(content=parse(raw_final))

    sources = [
        ReportSourceBundle(
            source_id=f"src_{i}",
            origin="personal_temp",
            label=f"KT_Tinh{i}_2025.pdf",
            title=f"Kinh tế Tỉnh {i} năm 2025",
            doc_type_label="PDF",
            issuing_body=f"Tỉnh {i}",
            publication_date="2025-12-01",
            classification_rank=0,
            document_id=None,
            chunks=(
                SourceChunk(
                    f"c_{i}",
                    "Trang 1",
                    "Tổng quan",
                    f"Tỉnh {i} đạt tăng trưởng GRDP 9,{i}% năm 2025.",
                ),
            ),
        )
        for i in range(1, 9)
    ]
    svc = ReportService(None, _GroupIdMergeRuntime())
    run = svc.start_run(
        principal=user,
        prompt="Trong 8 tài liệu, tỉnh nào có tốc độ tăng trưởng GRDP cao nhất năm 2025?",
        include_proposals=False,
        system_sources=[],
        temp_sources=sources,
    )
    assert run.task is not None
    await run.task
    assert run.result is not None
    items = run.result["sections"][0]["items"]
    assert all(len(it["citations"]) >= 1 for it in items)
    assert items[0]["citations"][0]["source_id"] == "src_8"
    assert items[1]["citations"][0]["source_id"] == "src_1"
    assert run.result["verification_summary"]["needs_review"] == 0


@pytest.mark.asyncio
async def test_truncated_output_does_not_repeat_summarize_and_best_table_selected() -> None:
    user = _user()

    class _TruncatingRuntime:
        def __init__(self) -> None:
            self.stages: list[str] = []

        async def generate(self, stage: str, *args: Any, **kwargs: Any) -> _Outcome:
            self.stages.append(stage)
            return _Outcome(content=None, error_code="ai_output_truncated")

    src = ReportSourceBundle(
        source_id="s_multi_tbl",
        origin="personal_temp",
        label="KT_TinhX_2025.pdf",
        title="Kinh tế Tỉnh X năm 2025",
        doc_type_label="PDF",
        issuing_body="Tỉnh X",
        publication_date="2025-12-01",
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "t1",
                "Trang 6 · Bảng 1",
                "3. Nông nghiệp — Bảng 1",
                "| Chỉ tiêu | Giá trị |\n| --- | --- |\n| Sản lượng lúa | 400 nghìn tấn |",
                is_table=True,
            ),
            SourceChunk(
                "t2",
                "Trang 16 · Bảng 2",
                "9. Chỉ tiêu GRDP chủ yếu — Bảng 2",
                "| Chỉ tiêu | Giá trị |\n| --- | --- |\n| Tăng trưởng GRDP | 8,4% |",
                is_table=True,
            ),
        ),
    )
    rt = _TruncatingRuntime()
    svc = ReportService(None, rt)
    run = svc.start_run(
        principal=user,
        prompt="Tốc độ tăng trưởng GRDP năm 2025 của Tỉnh X là bao nhiêu?",
        include_proposals=False,
        use_ai=True,
        system_sources=[],
        temp_sources=[src],
    )
    assert run.task is not None
    await run.task
    # Must NOT fall back to "summarize" on ai_output_truncated (only stage="report" attempted).
    assert "summarize" not in rt.stages
    assert run.result is not None
    # Best table selected for GRDP prompt must be Bảng 2 (GRDP), not Bảng 1 (lúa).
    mt = run.result["metrics_table"]
    assert mt is not None
    assert any("GRDP" in row[0] for row in mt["rows"])


def test_tang_truong_not_misclassified_as_sub_unit_and_compares_cleanly() -> None:
    src_a = ReportSourceBundle(
        source_id="s_bn",
        origin="personal_temp",
        label="KINH_TE_BAC_NINH_2025.pdf",
        title="KINH_TE_BAC_NINH_2025.pdf",
        doc_type_label="PDF",
        issuing_body=None,
        publication_date=None,
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "bn_1",
                "Trang 4",
                "2. Tổng quan kinh tế Bắc Ninh năm 2025",
                "Địa phương: Bắc Ninh\nTăng trưởng GRDP năm 2025 của Bắc Ninh đạt 8,9%.",
            ),
            SourceChunk(
                "bn_t",
                "Trang 16",
                "Bảng chỉ tiêu",
                "| Chỉ tiêu | Giá trị |\n| --- | --- |\n| Tăng trưởng GRDP | 8,9% |",
                is_table=True,
            ),
        ),
    )
    src_b = ReportSourceBundle(
        source_id="s_hcm",
        origin="personal_temp",
        label="KINH_TE_TPHCM_2025.pdf",
        title="KINH_TE_TPHCM_2025.pdf",
        doc_type_label="PDF",
        issuing_body=None,
        publication_date=None,
        classification_rank=0,
        document_id=None,
        chunks=(
            SourceChunk(
                "hcm_1",
                "Trang 4",
                "2. Tổng quan kinh tế Thành phố Hồ Chí Minh năm 2025",
                "Địa phương: Thành phố Hồ Chí Minh\nTăng trưởng GRDP năm 2025 đạt 7,8%.",
            ),
            SourceChunk(
                "hcm_t",
                "Trang 16",
                "Bảng chỉ tiêu",
                "| Chỉ tiêu | Giá trị |\n| --- | --- |\n| Tăng trưởng GRDP | 7,8% |",
                is_table=True,
            ),
        ),
    )
    prompt = (
        "So sánh tốc độ tăng trưởng GRDP năm 2025 của Bắc Ninh và TP.HCM; "
        "địa phương nào cao hơn, chênh lệch bao nhiêu điểm phần trăm?"
    )
    signals = extract_query_signals(prompt)
    sources = [src_a, src_b]
    rel = classify_source_relevance(sources, signals)
    facts = extract_facts_from_sources(sources, {s.source_id: list(s.chunks) for s in sources})
    # None of the "tăng trưởng GRDP" facts may be tagged sub_unit.
    grdp_facts = [f for f in facts if "grdp" in f.metric.lower()]
    assert grdp_facts and all(f.scope == "entity" for f in grdp_facts)

    ans = build_direct_answer(
        signals=signals,
        facts=facts,
        qualitative_items=[],
        source_relevance=rel,
    )
    assert ans is not None
    assert ans.calculations
    assert ans.calculations[0].operation == "compare"
    assert abs((ans.calculations[0].result_value or 0.0) - 1.1) < 1e-4
    assert "1,1 điểm phần trăm" in ans.headline


@pytest.mark.asyncio
async def test_report_stage_defaults_to_4096_tokens_overriding_small_profile_cap() -> None:
    import json

    import httpx

    from app.model_registry.profiles import ModelProfile, OperatingMode, PrivacyZone
    from app.model_registry.runtime import EndpointPolicy, RegistryRuntime, _CallState
    from app.model_registry.stages import REPORT_DEFAULT_OUTPUT_TOKENS, StagePolicy

    seen_payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"ok": true}'},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 20,
                "eval_count": 10,
            },
        )

    transport = httpx.MockTransport(handler)
    policy = EndpointPolicy(
        timeout_seconds=30.0,
        max_tokens=2048,
        max_response_bytes=1_000_000,
    )
    rt = RegistryRuntime(
        pool=None,
        mode=OperatingMode.LOCAL,
        attempt_limit=1,
        policy=policy,
        transport=transport,
    )
    profile = ModelProfile(
        profile_id="local-qwen35-text",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="qwen3.5:4b",
        capabilities=frozenset({"report", "answer"}),
        privacy_zone=PrivacyZone.INTERNAL,
        revision="rev1",
        provider_approved=True,
        health="ready",
        params={"max_tokens": 1024, "ollama_native": True, "think": False},
    )
    out = await rt._send(
        profile,
        "report",
        [{"role": "user", "content": "hi"}],
        StagePolicy(max_attempts=1, max_output_tokens=None, stage="report"),
        _CallState(),
        principal_id="00000000-0000-0000-0000-000000000001",
        document_ids=[],
        parse=lambda s: s,
        accept=None,
    )
    assert out == '{"ok": true}'
    assert seen_payloads
    assert seen_payloads[0]["options"]["num_predict"] == REPORT_DEFAULT_OUTPUT_TOKENS


def test_recover_node_table_segments_preserves_prose_and_recovers_tables() -> None:
    from app.reports.extractors import recover_node_table_segments

    legal_clause = (
        "Điều 5. Nguyên tắc hoạt động\n"
        "1. Bảo đảm công khai, minh bạch theo quy định pháp luật.\n"
        "2. Không được lợi dụng chức vụ, quyền hạn."
    )
    segs_legal = recover_node_table_segments(legal_clause)
    assert segs_legal == [(False, legal_clause)]

    node_with_table = (
        "3. Bảng số liệu tổng hợp\n"
        "Chỉ tiêu Giá trị Nguồn\n"
        "Số điểm 10 272 điểm 10 Báo A 18/7/2025\n"
        "Tỷ lệ tốt nghiệp 99,35% Sở GD-ĐT 18/7/2025"
    )
    segs_tbl = recover_node_table_segments(node_with_table)
    tables = [txt for is_tbl, txt in segs_tbl if is_tbl]
    assert len(tables) == 1
    assert "| Số điểm 10 | 272 điểm 10 | Báo A 18/7/2025 |" in tables[0]
    assert "| Tỷ lệ tốt nghiệp | 99,35% | Sở GD-ĐT 18/7/2025 |" in tables[0]
