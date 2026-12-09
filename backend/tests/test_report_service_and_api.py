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
from app.reports.engine import (
    PROPOSALS_REFERENCE_NOTICE,
    ReportService,
    ReportSourceBundle,
    SourceChunk,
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
