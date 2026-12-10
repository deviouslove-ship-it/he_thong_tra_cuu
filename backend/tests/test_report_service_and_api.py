"""Tests for ReportService Map-Reduce synthesis, RAM isolation, limits, and API routes."""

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
from app.audit_batch import AuditUnavailableError
from app.auth_acl.policy import Principal
from app.model_registry.adapters.openai_compatible import OpenAICompatibleAdapter
from app.reports.engine import (
    PROPOSALS_REFERENCE_NOTICE,
    ReportService,
    ReportSourceBundle,
    SourceChunk,
    _classify_line_bucket,
    _is_flattened_table_line,
    _verify_numbers_against_source,
)
from app.reports.extractors import extract_temp_upload
from app.reports.store import MAX_REPORT_SOURCES, ReportStore


@dataclass
class _FakeOutcome:
    content: Any
    error_code: str | None = None


class _FakeRuntime:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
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
    ) -> _FakeOutcome:
        self.calls.append(
            {"stage": stage, "principal_id": principal_id, "document_ids": document_ids}
        )
        raw = self._responses.pop(0) if self._responses else ""
        parsed = parse(raw)
        if parsed is not None and accept(parsed):
            return _FakeOutcome(content=parsed)
        return _FakeOutcome(content=None, error_code="ai_output_invalid")


def _make_principal(user_id: str | None = None, clearance: int = 0) -> Principal:
    return Principal(
        id=user_id or str(uuid4()),
        roles=frozenset({"USER"}),
        clearance_rank=clearance,
    )


def test_verify_numbers_flags_ungrounded_figures() -> None:
    status_ok, note_ok = _verify_numbers_against_source(
        "Tỉnh A xảy ra 124 vụ vi phạm, tăng 15%.",
        "Số liệu năm 2026: 124 vụ vi phạm, mức tăng 15%.",
    )
    assert status_ok == "checked"
    assert note_ok is None

    status_bad, note_bad = _verify_numbers_against_source(
        "Tỉnh A xảy ra 999 vụ vi phạm.",
        "Số liệu năm 2026: 124 vụ vi phạm.",
    )
    assert status_bad == "needs_review"
    assert note_bad is not None and "999" in note_bad

    # Numeric boundaries prevent false matches like 15 inside 2015 or 150.
    status_boundary, _ = _verify_numbers_against_source(
        "Tăng trưởng đạt 15 vụ mới.",
        "Báo cáo năm 2015 ghi nhận 150 trường hợp.",
    )
    assert status_boundary == "needs_review"


def test_classify_line_bucket_respects_heading_and_negative_event_guard() -> None:
    assert (
        _classify_line_bucket(
            "Cả nước năm 2026 có 9.259 người tử vong do tai nạn giao thông, giảm 9,4%.",
            "4.3. Tai nạn giao thông",
        )
        != "strengths"
    )
    assert (
        _classify_line_bucket(
            "Giữ nhịp tăng trưởng 7-8% và đẩy nhanh giải ngân đầu tư công.",
            "6. Nhiệm vụ, giải pháp quý tiếp theo",
        )
        == "source_directions"
    )
    assert (
        _classify_line_bucket(
            "Thuận lợi: thu ngân sách vượt 1 triệu tỷ đồng, FDI tăng mạnh.",
            "5. Đánh giá chung",
        )
        == "strengths"
    )


@pytest.mark.asyncio
async def test_report_map_reduce_with_temp_files_and_proposals() -> None:
    user = _make_principal()
    store = ReportStore()
    ext_a = extract_temp_upload(
        "BC_TinhA_2026.txt",
        (
            "I. Hiện trạng an ninh trật tự tỉnh A năm 2026\n"
            "Toàn tỉnh xảy ra 124 vụ vi phạm.\n"
            "II. Khó khăn\n"
            "Lực lượng công an xã còn thiếu biên chế và phương tiện tuần tra.\n"
        ).encode(),
    )
    rec_a = store.add_temp_file(user.id, ext_a)

    map_json = json.dumps(
        {
            "unit_label": "Tỉnh A",
            "summary": "Tỉnh A ghi nhận 124 vụ vi phạm và thiếu biên chế cấp xã.",
            "highlights": [
                {
                    "label": "Số vụ",
                    "text": "Tỉnh A xảy ra 124 vụ vi phạm trong năm 2026.",
                    "chunk_id": "tmp_1_1",
                }
            ],
            "strengths": [],
            "difficulties": [
                {
                    "label": "Thiếu biên chế",
                    "text": "Lực lượng công an xã còn thiếu biên chế và phương tiện tuần tra.",
                    "chunk_id": "tmp_1_2",
                }
            ],
            "source_directions": [],
        },
        ensure_ascii=False,
    )
    reduce_json = json.dumps(
        {
            "title": "Báo cáo tổng hợp khó khăn ANTT năm 2026",
            "overview": (
                "Tổng hợp tình hình an ninh trật tự tỉnh A năm 2026 ghi nhận 124 vụ vi phạm "
                "và khó khăn về nhân lực cấp xã."
            ),
            "metrics_table": {
                "title": "Số liệu ANTT năm 2026",
                "columns": ["Đơn vị", "Số vụ vi phạm"],
                "rows": [["Tỉnh A", "124"]],
            },
            "sections": [
                {
                    "key": "difficulties",
                    "title": "Khó khăn, tồn tại & Hạn chế",
                    "items": [
                        {
                            "label": "Thiếu biên chế và phương tiện",
                            "unit": "Tỉnh A",
                            "text": (
                                "Tỉnh A xảy ra 124 vụ nhưng thiếu biên chế "
                                "và phương tiện tuần tra."
                            ),
                            "source_ids": [rec_a.file_id],
                        },
                        {
                            "label": "Số liệu chưa khớp thử nghiệm",
                            "unit": "Tỉnh A",
                            "text": "Giả định có 777 trường hợp cần rà soát lại.",
                            "source_ids": [rec_a.file_id],
                        },
                    ],
                }
            ],
            "proposals": [
                {
                    "target_difficulty": "Thiếu biên chế công an xã",
                    "title": "Điều động luân phiên và bổ sung trang bị tuần tra",
                    "action": (
                        "Bố trí tăng cường cán bộ về các xã trọng điểm và ưu tiên "
                        "cấp phương tiện tuần tra đêm."
                    ),
                    "horizon": "ngắn hạn",
                    "priority": "cao",
                }
            ],
        },
        ensure_ascii=False,
    )

    runtime = _FakeRuntime([map_json, reduce_json])
    service = ReportService(None, runtime, store=store)
    temp_sources = service.build_temp_sources(user.id, [rec_a.file_id])
    run = service.start_run(
        principal=user,
        prompt="Tổng hợp khó khăn ANTT và đề xuất giải pháp tỉnh A năm 2026",
        include_proposals=True,
        system_sources=[],
        temp_sources=temp_sources,
    )
    assert run.task is not None
    await run.task

    assert run.status == "completed"
    assert run.result is not None
    assert run.result["ai_used"] is True
    assert run.result["metrics_table"]["rows"] == [["Tỉnh A", "124"]]
    assert run.result["verification_summary"] == {"checked": 1, "needs_review": 1, "total": 2}
    assert len(run.result["proposals"]) == 1
    assert run.result["proposals_notice"] == PROPOSALS_REFERENCE_NOTICE
    assert "Đề xuất phương án giải quyết (AI tham khảo)" in run.result["markdown_export"]
    assert len(runtime.calls) == 2
    assert [c["stage"] for c in runtime.calls] == ["report", "report"]


@pytest.mark.asyncio
async def test_classification_ceiling_blocks_ai_and_falls_back_deterministically() -> None:
    user = _make_principal(clearance=2)
    runtime = _FakeRuntime([])
    service = ReportService(None, runtime, max_ai_classification_rank=0)
    classified_source = ReportSourceBundle(
        source_id="sys_1",
        origin="system",
        label="Báo cáo 01/BC-CA",
        title="Báo cáo mật về an ninh",
        doc_type_label="Báo cáo",
        issuing_body="Công an tỉnh A",
        publication_date="2026-06-01",
        classification_rank=1,
        document_id=str(uuid4()),
        chunks=(
            SourceChunk(
                chunk_id="sys_1_1",
                location="Mục II · Tr.2",
                heading="Khó khăn",
                text="Khó khăn lớn nhất là thiếu thiết bị giám sát và nhân lực trực ban.",
            ),
        ),
    )
    run = service.start_run(
        principal=user,
        prompt="Tổng hợp khó khăn",
        include_proposals=True,
        system_sources=[classified_source],
        temp_sources=[],
    )
    assert run.task is not None
    await run.task

    assert run.status == "completed"
    assert run.result is not None
    assert run.result["ai_disabled_by_classification"] is True
    assert run.result["ai_used"] is False
    assert run.result["proposals"] == []
    assert len(runtime.calls) == 0


@pytest.mark.asyncio
async def test_api_isolation_20_source_limit_and_classified_audit_fail_closed() -> None:
    user_a = _make_principal(str(uuid4()), clearance=1)
    user_b = _make_principal(str(uuid4()), clearance=0)
    active_user = {"current": user_a}

    app = FastAPI()
    app.add_exception_handler(Exception, api_error_handler)
    app.add_exception_handler(HTTPException, api_error_handler)
    app.include_router(reports_router)
    app.dependency_overrides[get_principal] = lambda: active_user["current"]

    store = ReportStore()
    service = ReportService(None, None, store=store)
    app.state.report_service = service

    class _FailingAuditWriter:
        async def enqueue(self, **kwargs: Any) -> None:
            raise AuditUnavailableError("queue unavailable")

    app.state.audit_writer = _FailingAuditWriter()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. User A uploads a CSV temp file.
        resp = await client.post(
            "/api/v1/reports/temp-files",
            files=[("files", ("tinhA.csv", "Tỉnh,Số vụ\nTỉnh A,50\n".encode(), "text/csv"))],
        )
        assert resp.status_code == 201
        assert resp.headers.get("cache-control") == "no-store"
        file_id = resp.json()["uploaded"][0]["file_id"]

        # 2. User B cannot see or delete User A's temp file (anti-oracle 404).
        active_user["current"] = user_b
        list_b = await client.get("/api/v1/reports/temp-files")
        assert list_b.status_code == 200
        assert list_b.json()["items"] == []
        del_b = await client.delete(f"/api/v1/reports/temp-files/{file_id}")
        assert del_b.status_code == 404

        # 3. User A cannot exceed 20 total sources.
        active_user["current"] = user_a
        too_many = await client.post(
            "/api/v1/reports/runs",
            json={
                "prompt": "Tổng hợp quá giới hạn",
                "document_ids": [str(uuid4()) for _ in range(MAX_REPORT_SOURCES)],
                "temp_file_ids": [file_id],
                "include_proposals": True,
            },
        )
        assert too_many.status_code == 422
        assert too_many.json()["code"] == "REPORT_TOO_MANY_SOURCES"

        # 4. Classified system document triggers fail-closed 503 AUDIT_UNAVAILABLE when audit fails.
        classified_doc_id = uuid4()

        async def _fake_load_system(
            principal: Principal, document_ids: list[Any], *, as_of_date: Any
        ) -> list[ReportSourceBundle]:
            return [
                ReportSourceBundle(
                    source_id=f"sys_{classified_doc_id}",
                    origin="system",
                    label="Báo cáo Mật",
                    title="Báo cáo Mật",
                    doc_type_label="Báo cáo",
                    issuing_body="Bộ Công an",
                    publication_date="2026-01-01",
                    classification_rank=1,
                    document_id=str(classified_doc_id),
                    chunks=(),
                )
            ]

        service.load_system_sources = _fake_load_system  # type: ignore[method-assign]
        classified_resp = await client.post(
            "/api/v1/reports/runs",
            json={
                "prompt": "Tổng hợp tài liệu mật",
                "document_ids": [str(classified_doc_id)],
                "temp_file_ids": [],
                "include_proposals": False,
            },
        )
        assert classified_resp.status_code == 503
        assert classified_resp.json()["code"] == "AUDIT_UNAVAILABLE"

        # 5. Logout purge removes all temp files for User A.
        store.purge_principal(user_a.id)
        list_after = await client.get("/api/v1/reports/temp-files")
        assert list_after.json()["items"] == []

        # 6. include_expired=True is forwarded to load_system_sources.
        captured_expired: list[bool] = []
        expired_doc_id = uuid4()

        async def _fake_load_expired(
            principal: Principal,
            document_ids: list[Any],
            *,
            as_of_date: Any,
            include_expired: bool = False,
        ) -> list[ReportSourceBundle]:
            captured_expired.append(include_expired)
            return [
                ReportSourceBundle(
                    source_id=f"sys_{expired_doc_id}",
                    origin="system",
                    label="Nghị định cũ",
                    title="Nghị định đã hết hiệu lực",
                    doc_type_label="Nghị định",
                    issuing_body="Chính phủ",
                    publication_date="2020-01-01",
                    classification_rank=0,
                    document_id=str(expired_doc_id),
                    chunks=(),
                )
            ]

        service.load_system_sources = _fake_load_expired  # type: ignore[method-assign]
        exp_resp = await client.post(
            "/api/v1/reports/runs",
            json={
                "prompt": "Tổng hợp văn bản lịch sử đã hết hiệu lực",
                "document_ids": [str(expired_doc_id)],
                "temp_file_ids": [],
                "include_proposals": False,
                "include_expired": True,
            },
        )
        assert exp_resp.status_code == 202
        assert captured_expired == [True]


@pytest.mark.asyncio
async def test_consecutive_timeouts_trip_circuit_breaker_and_merge_fallback_tables() -> None:
    class _TimeoutRuntime:
        def __init__(self) -> None:
            self.calls = 0

        async def generate(self, stage: str, messages: Any, **kwargs: Any) -> _FakeOutcome:
            self.calls += 1
            return _FakeOutcome(content=None, error_code="ai_timeout")

    user = _make_principal()
    store = ReportStore()
    fids: list[str] = []
    for idx in range(1, 5):
        csv_bytes = f"Chỉ tiêu,Giá trị\nGRDP Quý {idx},7.{idx}%\n".encode()
        rec = store.add_temp_file(user.id, extract_temp_upload(f"BC_Q{idx}.csv", csv_bytes))
        fids.append(rec.file_id)

    runtime = _TimeoutRuntime()
    service = ReportService(None, runtime, store=store)
    run = service.start_run(
        principal=user,
        prompt=(
            "Tổng hợp chỉ tiêu kinh tế 4 quý và đánh giá thuận lợi khó khăn "
            "chi tiết hơn 110 ký tự để kiểm tra cắt tiêu đề không gãy từ"
        ),
        include_proposals=True,
        system_sources=[],
        temp_sources=service.build_temp_sources(user.id, fids),
    )
    assert run.task is not None
    await run.task

    assert run.status == "completed"
    assert runtime.calls == 2  # Circuit-breaker stopped after 2 consecutive timeouts.
    assert run.result is not None
    assert run.result["ai_stats"]["circuit_broken"] is True
    assert run.result["model_notice"] is not None
    # Multi-source fallback table merges rows from all 4 CSVs with a leading source column.
    mt = run.result["metrics_table"]
    assert mt is not None
    assert mt["columns"] == ["Nguồn / Kỳ", "Chỉ tiêu", "Giá trị"]
    assert len(mt["rows"]) == 4
    # Title fallback truncates cleanly at word boundary with ellipsis.
    assert run.result["title"].endswith("…")


@pytest.mark.asyncio
async def test_reduce_failure_sets_notice_and_ungrounded_item_not_attributed() -> None:
    user = _make_principal()
    store = ReportStore()
    sample_text = (
        "1. Tóm tắt điều hành\n"
        "GRDP tăng 8,55% và thu ngân sách vượt 500.000 tỷ đồng.\n"
    ).encode()
    rec = store.add_temp_file(user.id, extract_temp_upload("BC_2026.txt", sample_text))
    map_json = json.dumps(
        {
            "unit_label": "TP.HCM",
            "summary": "GRDP tăng 8,55% trong 6 tháng đầu năm 2026.",
            "highlights": [
                {"label": "GRDP", "text": "GRDP tăng 8,55%.", "chunk_id": "tmp_1_1"}
            ],
            "strengths": [],
            "difficulties": [],
            "source_directions": [],
        },
        ensure_ascii=False,
    )
    # Map succeeds, Reduce fails (returns invalid JSON -> ai_output_invalid).
    runtime = _FakeRuntime([map_json, "not-json"])
    service = ReportService(None, runtime, store=store)
    run = service.start_run(
        principal=user,
        prompt="Tổng hợp tình hình GRDP",
        include_proposals=True,
        system_sources=[],
        temp_sources=service.build_temp_sources(user.id, [rec.file_id]),
    )
    assert run.task is not None
    await run.task

    assert run.result is not None
    assert run.result["ai_stats"]["map_succeeded"] == 1
    assert run.result["ai_stats"]["reduce_succeeded"] is False
    assert run.result["model_notice"] is not None

    # Reduce succeeds but omits source_ids -> must not fabricate sources[0] citation.
    reduce_missing_sid = json.dumps(
        {
            "title": "Báo cáo thử nghiệm",
            "overview": "Tổng hợp tình hình kinh tế thành phố năm 2026 đạt kết quả tích cực.",
            "sections": [
                {
                    "key": "highlights",
                    "title": "Hiện trạng",
                    "items": [
                        {
                            "label": "Không gắn nguồn",
                            "text": "GRDP tăng 8,55% trong nửa đầu năm.",
                            "source_ids": [],
                        }
                    ],
                }
            ],
            "proposals": [],
        },
        ensure_ascii=False,
    )
    runtime2 = _FakeRuntime([map_json, reduce_missing_sid])
    service2 = ReportService(None, runtime2, store=store)
    run2 = service2.start_run(
        principal=user,
        prompt="Tổng hợp tình hình GRDP",
        include_proposals=False,
        system_sources=[],
        temp_sources=service2.build_temp_sources(user.id, [rec.file_id]),
    )
    assert run2.task is not None
    await run2.task
    assert run2.result is not None
    item0 = run2.result["sections"][0]["items"][0]
    assert item0["citations"] == []
    assert item0["verification"] == "needs_review"


def test_flattened_table_detection_is_domain_agnostic() -> None:
    assert _is_flattened_table_line(
        "STT Hạng mục Đơn vị Kế hoạch Thực hiện Tỷ lệ Ghi chú "
        "1 Tiêm chủng mở rộng Trạm y tế 12.000 11.850 98,7% Đạt"
    )
    assert not _is_flattened_table_line(
        "Năm 2026 doanh thu đạt 821.800 tỷ đồng (126% dự toán); chi đầu tư gần 200.000 tỷ đồng."
    )


def test_openai_adapter_force_max_tokens_honors_report_stage_policy() -> None:
    default_adapter = OpenAICompatibleAdapter(timeout_seconds=30, max_tokens=2048)
    assert default_adapter._bounded_tokens(1024) == 1024

    report_adapter = OpenAICompatibleAdapter(
        timeout_seconds=120, max_tokens=4096, force_max_tokens=True
    )
    assert report_adapter._bounded_tokens(1024) == 4096
