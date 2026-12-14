"""Regression scenarios for the browser audit, using only synthetic data."""

from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import uuid4

import asyncpg
import pytest

from app.analysis.signals import extract_normative_signals
from app.auth_acl.policy import Principal
from app.reports.engine import ReportService, ReportSourceBundle, SourceChunk
from app.storage.embedding_jobs import MAX_CONSECUTIVE_FAILURES, EmbeddingWorker


def _source(city: str, indicator: str, value: str, year: int = 2024) -> ReportSourceBundle:
    title = f"Kết quả THPT {city} năm {year}"
    return ReportSourceBundle(
        source_id=str(uuid4()), origin="personal_temp", label=title, title=title,
        issuing_body=city, publication_date="2026-12-10", doc_type_label="PDF",
        classification_rank=0, document_id=None, chunks=(
            SourceChunk(
                "row", "Tr.1", "Bảng",
                f"| Chỉ tiêu | Giá trị |\n| --- | --- |\n| {indicator} | {value} |",
                is_table=True, page=1,
            ),
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("metric", "question", "expected"),
    [
        ("Tỷ lệ tốt nghiệp", "tốc độ tăng trưởng GRDP", None),
        ("Quy mô GRDP", "tốc độ tăng trưởng GRDP", None),
        ("Tỷ lệ tốt nghiệp", "tỷ lệ tốt nghiệp THPT", "0,12"),
        ("Tăng trưởng GRDP", "tốc độ tăng trưởng GRDP", "0,12"),
        ("Lượng mưa", "lượng mưa", "0,12"),
        ("Lượng mưa", "độ ẩm", None),
    ],
)
async def test_answer_requires_requested_measure(metric: str, question: str,
                                                expected: str | None) -> None:
    service = ReportService(None, None)
    run = service.start_run(
        principal=Principal(id=str(uuid4()), roles=frozenset({"USER"}), clearance_rank=0),
        prompt=f"So sánh {question} Hà Nội và TP.HCM năm 2024",
        include_proposals=False, use_ai=False, system_sources=[],
        temp_sources=[_source("Hà Nội", metric, "99,8%"),
                      _source("Thành phố Hồ Chí Minh", metric, "99,68%")],
    )
    assert run.task
    await run.task
    assert run.result
    answer = run.result["direct_answer"]
    if expected is None:
        assert "Chưa đủ căn cứ" in answer["headline"]
        assert not answer["calculations"]
        assert run.result["verification_summary"] == {"checked": 0, "needs_review": 0, "total": 0}
        assert "99,8" not in run.result["markdown_export"]
        assert not run.result["metrics_table"]
    else:
        assert expected in answer["headline"]
        assert len(answer["citations"]) == 2
        assert answer["calculations"][0]["is_auto_calculated"]


@pytest.mark.asyncio
async def test_discovery_does_not_recommend_by_year_and_entity_alone() -> None:
    search = AsyncMock()
    docs = [
        {"document_id": str(uuid4()), "issuing_body": "Hà Nội", "title": title,
         "clauses": [{"quote_exact": line}]}
        for title, line in [
            ("Kết quả THPT 2025", "Tỷ lệ tốt nghiệp 99,8%"),
            ("Báo cáo năm 2025", "Tăng trưởng GRDP 7,4%"),
        ]
    ]
    search.page.return_value = {"documents": docs}
    service = ReportService(None, None, comprehensive_search=search)
    principal = Principal(id=str(uuid4()), roles=frozenset({"USER"}), clearance_rank=0)
    query = "So sánh tốc độ tăng trưởng GRDP Hà Nội năm 2025"
    result = await service.discover_sources(principal, query=query)
    assert result["total_found"] == 1 and result["items"][0]["indicator_matched"]
    assert result["items"][0]["document_id"] == docs[1]["document_id"]
    search.page.return_value = {"documents": docs[:1]}
    result = await service.discover_sources(principal, query=query)
    assert not result["items"][0]["indicator_matched"]


def test_observation_is_not_a_deadline() -> None:
    for text in ("Tỷ lệ cao nhất 4 năm", "cao nhất trong 10 năm", "trung bình 3 tháng qua"):
        assert not extract_normative_signals(text).deadlines
    for text in ("Thời hạn cao nhất 4 năm", "Chậm nhất 4 ngày", "Trong vòng 4 tháng"):
        assert extract_normative_signals(text).deadlines
    mixed = "Cao nhất 4 năm. Phải trả lời trong 7 ngày."
    assert [d.raw_text for d in extract_normative_signals(mixed).deadlines] == ["7 ngày"]


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["recovered", "paused", "exhausted"])
async def test_embedding_disconnect_is_bounded_and_respects_job_state(
    monkeypatch: pytest.MonkeyPatch, scenario: str,
) -> None:
    worker = EmbeddingWorker(None, None, backoff_seconds=(0.0,))
    failure = asyncpg.ConnectionDoesNotExistError("test")
    execute = AsyncMock(side_effect=[failure, "completed"] if scenario == "recovered" else failure)
    fail = AsyncMock()
    monkeypatch.setattr(worker, "_execute", execute)
    monkeypatch.setattr(worker, "_fail", fail)
    monkeypatch.setattr(worker, "_status", AsyncMock(
        return_value="paused" if scenario == "paused" else "running",
    ))
    job = {"id": uuid4()}
    await worker._process(job)
    if scenario == "exhausted":
        assert execute.await_count == MAX_CONSECUTIVE_FAILURES
        fail.assert_awaited_once_with(job, "EMBEDDING_CONNECTION_LOST", type(failure).__name__)
    else:
        assert execute.await_count == (1 if scenario == "paused" else 2)
        fail.assert_not_awaited()
    assert worker.current_job_id is None

