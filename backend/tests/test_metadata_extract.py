"""Tests for automatic upload metadata extraction (Bug 14)."""

from __future__ import annotations

import io
import zipfile

from app.documents.metadata_extract import extract_upload_metadata


def test_extract_upload_metadata_from_txt_resolution() -> None:
    content = (
        "HỘI ĐỒNG NHÂN DÂN TỈNH TUYÊN QUANG\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Số: 04/2022/NQ-HĐND\n"
        "Tuyên Quang, ngày 07 tháng 7 năm 2022\n"
        "NGHỊ QUYẾT\n"
        "Quy định mức thu, chế độ thu, nộp lệ phí đăng ký cư trú\n"
        "Căn cứ Luật Tổ chức chính quyền địa phương;\n"
        "Điều 1. Phạm vi điều chỉnh\n"
    ).encode()

    meta = extract_upload_metadata("vanban.txt", content)
    assert meta["document_number"] == "04/2022/NQ-HĐND"
    assert meta["doc_type"] == "resolution"
    assert meta["publication_date"] == "2022-07-07"
    assert meta["issuing_body"]
    assert "Tuyên Quang" in meta["issuing_body"]
    assert meta["title"]
    assert "lệ phí đăng ký cư trú" in meta["title"]


def test_extract_upload_metadata_from_docx_circular() -> None:
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        "<w:p><w:r><w:t>BỘ CÔNG AN</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Số: 79/2024/TT-BCA</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Hà Nội, ngày 15 tháng 11 năm 2024</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>THÔNG TƯ</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Quy định về cấp, thu hồi chứng nhận đăng ký xe</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Căn cứ Luật Trật tự, an toàn giao thông đường bộ;</w:t></w:r></w:p>"
        "</w:body>"
        "</w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)

    meta = extract_upload_metadata("79-2024-TT-BCA.docx", buf.getvalue())
    assert meta["document_number"] == "79/2024/TT-BCA"
    assert meta["doc_type"] == "circular"
    assert meta["publication_date"] == "2024-11-15"
    assert meta["issuing_body"] == "Bộ Công an"
    assert meta["title"]
    assert "đăng ký xe" in meta["title"]


def test_extract_upload_metadata_filename_fallback_for_scanned_pdf() -> None:
    meta = extract_upload_metadata("1583-QD-BCA-QLXNC_scan.pdf", b"%PDF-1.4\n%broken-scan")
    assert meta["document_number"] == "1583/QĐ-BCA-QLXNC"
    assert meta["doc_type"] == "decision"
    assert meta["issuing_body"] == "Bộ Công an"

    # Underscore-separated filename with trailing Vietnamese title words.
    meta2 = extract_upload_metadata(
        "104_2021_TT_BTC_quy_dinh_tai_chinh.pdf", b"%PDF-1.4\n%broken-scan"
    )
    assert meta2["document_number"] == "104/2021/TT-BTC"
    assert meta2["doc_type"] == "circular"
    assert meta2["issuing_body"] == "Bộ Tài chính"


def test_extract_upload_metadata_inline_law_title_nfd_and_tail_adoption_date() -> None:
    """Inline 'LUẬT ...' title, NFD Unicode, and last-page adoption date all populate."""
    import unicodedata

    body_filler = "\n".join(f"Điều {i}. Nội dung quy định chi tiết." for i in range(1, 260))
    raw = (
        "QUỐC HỘI\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Luật số: 47/2024/QH15\n"
        "LUẬT QUY HOẠCH ĐÔ THỊ VÀ NÔNG THÔN\n"
        "Căn cứ Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam;\n"
        + body_filler
        + "\nLuật này được Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam khóa XV, "
        "kỳ họp thứ 8 thông qua ngày 26 tháng 11 năm 2024.\n"
    )
    nfd_bytes = unicodedata.normalize("NFD", raw).encode("utf-8")
    meta = extract_upload_metadata("random_upload_name.txt", nfd_bytes)
    assert meta["document_number"] == "47/2024/QH15"
    assert meta["doc_type"] == "law"
    assert meta["issuing_body"] == "Quốc hội"
    assert meta["publication_date"] == "2024-11-26"
    assert meta["title"] and "quy hoạch đô thị và nông thôn" in meta["title"].lower()

