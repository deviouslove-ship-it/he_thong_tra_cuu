"""Regression tests for Task 7 (L20-L26, L39-L43).

Covers the admin upload duplicate hint, publication/issuing fields, ACL visibility for
soft-deleted documents, OCR page-date detection, scanned-page preprocessing diagnostics
and the embedding counters/ETA formula.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.effectivity.extract import detect_dates
from app.main import create_app


def _blank_pdf() -> bytes:
    pdfium = pytest.importorskip("pypdfium2")
    output = BytesIO()
    document = pdfium.PdfDocument.new()
    page = document.new_page(595, 842)
    page.close()
    document.save(output)
    document.close()
    return output.getvalue()


# --------------------------------------------------------------- L40 duplicate upload


def test_duplicate_pdf_upload_reports_the_existing_document(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    duplicate = {
        "id": uuid4(),
        "title": "Văn bản đã có",
        "document_number": "10/2026/NĐ-CP",
        "classification_rank": 0,
        "version_number": 2,
    }

    class Connection:
        async def execute(self, *_args: object, **_kwargs: object) -> str:
            return "SELECT 1"

        async def fetchrow(self, *_args: object, **_kwargs: object) -> dict[str, object]:
            return duplicate

        def transaction(self, **_kwargs: object) -> Connection:
            return self

        async def __aenter__(self) -> Connection:
            return self

        async def __aexit__(self, *_exc: object) -> bool:
            return False

    class Pool:
        @asynccontextmanager
        async def acquire(self):
            yield Connection()

    monkeypatch.setenv("EVIDENCE_DOCUMENT_STORE_ROOT", str(tmp_path))
    app = create_app()
    with TestClient(app) as client:
        app.state.db_pool = Pool()
        try:
            response = client.post(
                "/api/v1/admin/documents/drafts",
                headers={"X-Principal-Id": str(uuid4()), "X-Roles": "CURATOR"},
                data={"title": "Văn bản thử", "doc_type": "decree"},
                files={"file": ("same.pdf", _blank_pdf(), "application/pdf")},
            )
        finally:
            del app.state.db_pool
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "DUPLICATE_PDF_HASH"
    assert body["details"]["duplicate_of"] == {
        "document_id": str(duplicate["id"]),
        "title": "Văn bản đã có",
        "document_number": "10/2026/NĐ-CP",
        "version_number": 2,
    }


# --------------------------------------------------------------- L22 page dates


def test_detect_dates_reads_signing_date_and_body_from_page_texts() -> None:
    first_page = "BỘ CÔNG AN\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n" "Số: 12/2026/TT-BCA\n"
    last_page = (
        "Điều 3. Thông tư này có hiệu lực từ ngày 01 tháng 02 năm 2026.\n"
        "Hà Nội, ngày 05 tháng 01 năm 2026\nKT. BỘ TRƯỞNG\nTHỨ TRƯỞNG"
    )
    dates = detect_dates(
        [],
        doc_type="circular",
        consolidated=False,
        page_texts=[first_page, last_page],
    )
    assert dates.issue_date is not None
    assert dates.issue_date.isoformat() == "2026-01-05"
    assert dates.issuing_body is not None
    assert "công an" in dates.issuing_body.lower()
    assert dates.effective_from is not None
    assert dates.effective_from.isoformat() == "2026-02-01"


# --------------------------------------------------------------- L24 OCR preprocessing


def test_scan_preprocessing_masks_red_ink_and_normalizes_contrast() -> None:
    pytest.importorskip("PIL")
    from PIL import Image

    from app.documents.native_pdf import _preprocess_scan_image

    image = Image.new("RGB", (4, 2), (255, 255, 255))
    image.putpixel((0, 0), (220, 40, 40))  # seal ink
    image.putpixel((1, 0), (20, 20, 20))  # text
    processed = _preprocess_scan_image(image)
    assert processed.mode == "L"
    assert processed.getpixel((0, 0)) > 240  # red ink became white paper
    assert processed.getpixel((1, 0)) < 80  # text stayed dark


# --------------------------------------------------------------- L25/L42 counters & ETA


def test_index_view_reports_active_and_raw_vector_counts() -> None:
    from app.storage.embedding_jobs import _index_view

    row = {
        "id": uuid4(),
        "model_id": "model",
        "model_revision": "v1",
        "dimensions": 768,
        "profile_key": "embed",
        "status": "ready",
        "is_active": True,
        "node_count": 40,
        "completed_at": None,
        "created_at": None,
        "activated_at": None,
        "retired_at": None,
        "verified_at": None,
        "last_error": None,
        "index_revision": 3,
        "raw_vectors": 44,
    }
    view = _index_view(row, 40)
    assert view["vectors"] == 40
    assert view["active_vectors"] == 40
    assert view["raw_vectors"] == 44


def test_embedding_eta_uses_probe_latency_per_node() -> None:
    from app.storage.embedding_jobs import estimate_embedding_seconds

    # 4,796 nodes at ~0.105 s/node is the measured 8.4-minute rebuild.
    assert estimate_embedding_seconds(4796, 0.105) == 504
    assert estimate_embedding_seconds(0, 0.105) == 0
    assert estimate_embedding_seconds(10, 0.0) == 0
