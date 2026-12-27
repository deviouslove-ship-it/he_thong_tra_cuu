"""Integration check for the real OCR module with a disposable PostgreSQL test schema."""

import io
import os
import sys
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]

from test_ocr_review import _user, ocr_pool  # noqa: E402, F401

from app.admin_services import create_category  # noqa: E402
from app.documents.draft import persist_draft, prepare_draft  # noqa: E402
from app.documents.ocr import configured_ocr_engine  # noqa: E402
from app.documents.review import (  # noqa: E402
    ReviewError,
    approve_document_version,
    list_review_tasks,
    resolve_review_task,
    submit_draft_for_review,
)
from app.main import create_app  # noqa: E402
from app.reports.extractors import recover_node_table_segments  # noqa: E402
from app.reports.facts import _parse_markdown_table  # noqa: E402

from scan_cases import CASES  # noqa: E402

SAMPLE = CASES["review"]
EXPECTED = SAMPLE["cells"]


def fixture_pdf():
    width = 415 * len(EXPECTED[0])
    height = 100 * len(EXPECTED)
    image = Image.new("L", (width + 235, height + 350), 255)
    pen = ImageDraw.Draw(image)
    font = ImageFont.truetype(os.environ["SCAN_TEST_FONT"], 39)
    for x in range(120, 121 + width, 415):
        pen.line((x, 155, x, 155 + height), 0, 3)
    for y in range(155, 156 + height, 100):
        pen.line((120, y, 120 + width, y), 0, 3)
    for y, row in enumerate(EXPECTED):
        for x, value in enumerate(row):
            pen.text((155 + x * 415, 178 + y * 100), value, 0, font)
    out = io.BytesIO()
    image.save(out, "PDF", resolution=300, quality=100)
    return out.getvalue()


def verify_table(text):
    [(is_table, md)] = recover_node_table_segments(text)
    assert is_table
    header, rows = _parse_markdown_table(md, reviewed_pdf=True)
    assert [header, *rows] == EXPECTED


@pytest.mark.asyncio
async def test_scan_to_approved_node(ocr_pool, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("EVIDENCE_OCR_AI_ENABLED", "false")
    monkeypatch.setenv("EVIDENCE_SCAN_OCR_MODE", "tables")
    monkeypatch.setenv("EVIDENCE_DOCUMENT_STORE_ROOT", str(tmp_path))
    reader = configured_ocr_engine()
    assert reader
    content = fixture_pdf()
    prepared = prepare_draft(
        content, max_pages=1, ocr_engine=reader, isolate=True, temporary_root=tmp_path
    )
    [page] = prepared.pages
    assert page.text_quality == "needs_review"
    assert page.ocr_diagnostics["engine"] == "slanet+tesseract"
    verify_table(page.text)
    curator = await _user(ocr_pool, "scan-curator", ["CURATOR"])
    reviewer = await _user(ocr_pool, "scan-reviewer", ["REVIEWER"])
    category = await create_category(
        ocr_pool, actor_id=curator, code="SCAN", name="Scan"
    )
    draft = await persist_draft(
        prepared,
        pool=ocr_pool,
        store_root=tmp_path,
        title=SAMPLE["title"],
        doc_type=SAMPLE["type"],
        original_filename="table.pdf",
        submitted_by=curator,
    )
    app = create_app()
    app.state.db_pool = ocr_pool
    url = f"/api/v1/admin/documents/{draft.document_id}"
    version = f"{url}/versions/{draft.document_version_id}"
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Principal-Id": str(curator), "X-Roles": "CURATOR"},
    ) as client:
        for value in (SAMPLE["editTo"], SAMPLE["editFrom"]):
            detail = (await client.get(url)).json()
            edit = await client.patch(
                version,
                json={
                    "revision": detail["revision"],
                    "ocr_page": {
                        "page_number": 1,
                        "text": page.text.replace(SAMPLE["editFrom"], value),
                    },
                },
            )
            assert edit.status_code == 200
            changed = (await client.get(url)).json()["page"]
            assert changed["text"] == page.text.replace(SAMPLE["editFrom"], value)
            assert changed["text_quality"] == "needs_review"
        revision = (await client.get(url)).json()["revision"]
        assert (await client.get(version + "/original")).content == content
    v = draft.document_version_id
    await submit_draft_for_review(ocr_pool, version_id=v, curator_id=curator)
    tasks = await list_review_tasks(ocr_pool, version_id=v, status_filter="open")
    assert any(t["page"] for t in tasks)

    async def approve():
        return await approve_document_version(
            ocr_pool,
            store_root=tmp_path,
            max_bytes=len(content) + 1,
            version_id=v,
            revision=revision,
            reviewer_id=reviewer,
            category_ids=[UUID(category["id"])],
            review_note="Kiểm thử bảng hư cấu",
            resolve_all_tasks=True,
        )

    with pytest.raises(ReviewError, match="OPEN_REVIEW_TASKS_REMAIN"):
        await approve()
    for task in tasks:
        if task["page"]:
            await resolve_review_task(
                ocr_pool,
                task_id=UUID(task["id"]),
                reviewer_id=reviewer,
                resolution_note="Đối chiếu với đáp án tổng hợp.",
            )
    assert (await approve())["status"] == "approved"
    async with ocr_pool.acquire() as conn:
        records = await conn.fetch(
            "SELECT text_original FROM document_nodes WHERE document_version_id=$1", v
        )
        [node] = records
        verify_table(node["text_original"])
        assert (
            await conn.fetchval(
                "SELECT original_file_sha256 FROM document_versions WHERE id=$1", v
            )
            == prepared.sha256
        )
        assert (
            await conn.fetchval(
                "SELECT count(*) FROM document_ocr_edits WHERE document_version_id=$1",
                v,
            )
            == 2
        )
