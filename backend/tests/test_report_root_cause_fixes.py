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
from app.reports.facts import extract_facts_from_sources, parse_vietnamese_number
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
    # Verify max_tokens_override was passed for Map and compact Reduce retry.
    assert rt.calls[0]["max_tokens"] == 600
    assert rt.calls[3]["max_tokens"] == 850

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
