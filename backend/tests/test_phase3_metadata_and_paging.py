"""Phase 3 unit tests: accent-safe metadata extraction & deterministic search paging."""

from __future__ import annotations

import pytest

from app.documents.metadata_extract import (
    extract_attachment_or_accented_title,
    extract_upload_metadata,
    normalize_doc_number_diacritics,
)
from app.storage.search import _BASE_SQL, _FAST_EXACT_BASE_SQL
from app.storage.search_paging import candidates_sql, document_page_sql


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("5349/QD-BCA-C06", "5349/QĐ-BCA-C06"),
        ("4864/qd-bca-c06", "4864/QĐ-bca-c06"),
        ("144/2021/ND-CP", "144/2021/NĐ-CP"),
        ("80/2026/TT-BXD", "80/2026/TT-BXD"),
        ("01/VBHN-BCA", "01/VBHN-BCA"),
        ("  5710/QD-BCA ", "5710/QĐ-BCA"),
    ],
)
def test_normalize_doc_number_diacritics(raw: str, expected: str) -> None:
    assert normalize_doc_number_diacritics(raw) == expected


def test_extract_attachment_title_recovers_vietnamese_heading_from_tthc_page() -> None:
    page_text = (
        "PHẦN II\n"
        "NỘI DUNG CỤ THỂ CỦA TỪNG THỦ TỤC HÀNH CHÍNH\n"
        "1. Thủ tục cấp thẻ Căn cước cho công dân từ đủ 14 tuổi trở lên\n"
        "a) Trình tự thực hiện: Công dân đến cơ quan quản lý căn cước...\n"
    )
    title = extract_attachment_or_accented_title(page_text)
    assert title is not None
    assert "Nội dung cụ thể của từng thủ tục hành chính" in title
    assert any(ord(ch) > 127 for ch in title)


def test_extract_upload_metadata_prefers_accented_page1_over_ascii_filename(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = (
        "PHỤ LỤC\n"
        "Nội dung thủ tục hành chính kèm theo Quyết định số 5349/QĐ-BCA-C06\n"
        "1. Thủ tục cấp, cấp đổi, cấp lại thẻ Căn cước tại Công an cấp huyện.\n"
    )
    monkeypatch.setattr(
        "app.documents.metadata_extract._extract_preview_pages",
        lambda _fn, _content: ("docx", [page1]),
    )
    meta = extract_upload_metadata(
        "5349-QD-BCA-C06.Noi dung thu tuc hanh chinh.docx",
        b"dummy",
    )
    assert meta["document_number"] == "5349/QĐ-BCA-C06"
    assert isinstance(meta["title"], str)
    assert "3.Noi dung" not in meta["title"]
    assert any(ord(ch) > 127 for ch in meta["title"])


@pytest.mark.parametrize("kind", ["phrase", "terms", "approximate"])
def test_search_paging_has_deterministic_order_before_limit(kind: str) -> None:
    sql_page = document_page_sql(_BASE_SQL, kind, candidate_limit=500)
    cand_block = sql_page.split(", best_documents AS")[0]
    assert 'COALESCE(document_number, \'\') COLLATE "C"' in cand_block
    assert 'COALESCE(source_hash, \'\') COLLATE "C"' in cand_block
    assert "ORDER BY" in cand_block and "LIMIT 500" in cand_block
    assert cand_block.index("ORDER BY") < cand_block.index("LIMIT 500")

    sql_cand = candidates_sql(_FAST_EXACT_BASE_SQL, kind, limit=250)
    cand_cte = sql_cand.split("SELECT candidates.node_id")[0]
    assert "ORDER BY" in cand_cte and "LIMIT 250" in cand_cte
    assert cand_cte.index("ORDER BY") < cand_cte.index("LIMIT 250")
