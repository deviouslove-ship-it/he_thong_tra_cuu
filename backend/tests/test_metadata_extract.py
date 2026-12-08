"""Tests for automatic upload metadata extraction (Bug 14)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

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


def test_extract_upload_metadata_does_not_misread_chinh_phu_from_preamble() -> None:
    """Bug 9a: 'Căn cứ Nghị định ... của Chính phủ' must not override a Ministry issuing body."""
    content = (
        "BỘ NỘI VỤ\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 12/2024/TT-BNV\n"
        "Hà Nội, ngày 10 tháng 5 năm 2024\n"
        "THÔNG TƯ\n"
        "Hướng dẫn thực hiện chế độ phụ cấp\n"
        "Căn cứ Nghị định số 63/2022/NĐ-CP của Chính phủ quy định chức năng, nhiệm vụ;\n"
        "Căn cứ Quyết định của Thủ tướng Chính phủ;\n"
        "Điều 1. Phạm vi điều chỉnh\n"
    ).encode()
    meta = extract_upload_metadata("12-2024-TT-BNV.txt", content)
    assert meta["issuing_body"] == "Bộ Nội vụ"
    assert meta["document_number"] == "12/2024/TT-BNV"
    assert meta["publication_date"] == "2024-05-10"

    # Even if header line is absent in DOCX, ministry suffix (-BNV) beats preamble "Chính phủ".
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        "<w:p><w:r><w:t>Số: 15/2024/TT-BNV</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>THÔNG TƯ</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Hướng dẫn thi hành</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>"
        "Căn cứ Nghị định của Chính phủ và Quyết định của Thủ tướng Chính phủ;"
        "</w:t></w:r></w:p>"
        "</w:body>"
        "</w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    meta_docx = extract_upload_metadata("15-2024-TT-BNV.docx", buf.getvalue())
    assert meta_docx["issuing_body"] == "Bộ Nội vụ"


def test_extract_upload_metadata_scan_filename_strips_prefix_and_reads_date() -> None:
    """Bug 9b: date/ordinal prefixes in scan filenames must not leak into document_number."""
    meta = extract_upload_metadata(
        "15-11-2024_79-2024-TT-BCA_quy_dinh_dang_ky_xe.pdf",
        b"%PDF-1.4\n%broken-scan",
    )
    assert meta["document_number"] == "79/2024/TT-BCA"
    assert meta["doc_type"] == "circular"
    assert meta["issuing_body"] == "Bộ Công an"
    assert meta["publication_date"] == "2024-11-15"
    assert meta["title"] and not meta["title"].startswith("15 11 2024")

    meta2 = extract_upload_metadata(
        "01_20240630_74-2024-ND-CP.pdf",
        b"%PDF-1.4\n%broken-scan",
    )
    assert meta2["document_number"] == "74/2024/NĐ-CP"
    assert meta2["doc_type"] == "decree"
    assert meta2["issuing_body"] == "Chính phủ"
    assert meta2["publication_date"] == "2024-06-30"


def test_extract_upload_metadata_docx_does_not_swallow_opening_paragraph() -> None:
    """Bug 6a: DOCX title stops before long opening/consolidated preamble paragraphs."""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        "<w:p><w:r><w:t>BỘ CÔNG AN</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Số: 79/2024/TT-BCA</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Hà Nội, ngày 15 tháng 11 năm 2024</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>THÔNG TƯ</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Quy định về cấp, thu hồi chứng nhận đăng ký xe</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>"
        "Thông tư số 79/2024/TT-BCA ngày 15 tháng 11 năm 2024 của Bộ trưởng Bộ Công an "
        "có hiệu lực thi hành kể từ ngày 01 tháng 01 năm 2025, được sửa đổi, bổ sung bởi "
        "nhiều văn bản khác trong giai đoạn 2025-2026 và áp dụng thống nhất toàn quốc."
        "</w:t></w:r></w:p>"
        "</w:body>"
        "</w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)

    meta = extract_upload_metadata("79-2024-TT-BCA.docx", buf.getvalue())
    assert meta["title"] == "Thông tư quy định về cấp, thu hồi chứng nhận đăng ký xe"
    assert "có hiệu lực" not in (meta["title"] or "")


def test_extract_upload_metadata_scanned_pdf_uses_page1_ocr_when_available(monkeypatch) -> None:
    """Bug 6b: scanned PDF without text layer uses fast page-1 OCR for title & pub date."""
    import pypdfium2 as pdfium

    from app.documents import metadata_extract as mod

    # Build a valid 1-page blank PDF (no text layer, like a scan).
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(595, 842)
    out = io.BytesIO()
    pdf.save(out)
    pdf.close()

    ocr_text = (
        "BỘ TÀI CHÍNH\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Số: 104/2021/TT-BTC\n"
        "Hà Nội, ngày 18 tháng 11 năm 2021\n"
        "THÔNG TƯ\n"
        "Hướng dẫn phương pháp xác định yếu tố cấu thành doanh thu\n"
        "Căn cứ Luật Quản lý thuế;\n"
    )
    monkeypatch.setattr(mod, "_ocr_first_page_preview", lambda _pdf: ocr_text)

    meta = extract_upload_metadata("scan_001.pdf", out.getvalue())
    assert meta["document_number"] == "104/2021/TT-BTC"
    assert meta["doc_type"] == "circular"
    assert meta["issuing_body"] == "Bộ Tài chính"
    assert meta["publication_date"] == "2021-11-18"
    assert meta["title"] and "xác định yếu tố cấu thành doanh thu" in meta["title"].lower()


def test_extract_upload_metadata_report_uses_own_header_not_cited_doc() -> None:
    """Report metadata must use its own header, never cited doc number/date or 'Báo Cáo' body."""
    content = (
        "ỦY BAN NHÂN DÂN TỈNH QUẢNG NINH\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 125/BC-UBND\n"
        "Quảng Ninh, ngày 20 tháng 10 năm 2025\n"
        "BÁO CÁO\n"
        "Kết quả thực hiện Nghị định số 73/2024/NĐ-CP ngày 30/6/2024 của Chính phủ\n"
        "Kính gửi: Bộ Nội vụ\n"
        "Thực hiện Nghị định số 73/2024/NĐ-CP ngày 30 tháng 6 năm 2024 của Chính phủ...\n"
    ).encode()
    meta = extract_upload_metadata("bao_cao_tong_ket.txt", content)
    assert meta["document_number"] == "125/BC-UBND"
    assert meta["publication_date"] == "2025-10-20"
    assert meta["issuing_body"] == "Ủy ban nhân dân tỉnh Quảng Ninh"
    assert "Báo Cáo" not in (meta["issuing_body"] or "")
    assert meta["title"] and meta["title"].startswith("Báo cáo kết quả thực hiện")

    # Report without its own number/date in header must NOT steal cited decree's number or date.
    content_no_num = (
        "BỘ NỘI VỤ\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Số:    /BC-BNV\n"
        "Hà Nội, ngày   tháng   năm 2025\n"
        "BÁO CÁO\n"
        "Tổng kết thi hành Nghị định số 73/2024/NĐ-CP ngày 30/6/2024\n"
        "Kính gửi: Thủ tướng Chính phủ\n"
        "Thực hiện Nghị định số 73/2024/NĐ-CP ngày 30 tháng 6 năm 2024 của Chính phủ...\n"
    ).encode()
    meta2 = extract_upload_metadata("du_thao_bao_cao.txt", content_no_num)
    assert meta2["document_number"] is None
    assert meta2["publication_date"] is None
    assert meta2["issuing_body"] == "Bộ Nội vụ"
    assert meta2["title"] and meta2["title"].startswith("Báo cáo tổng kết thi hành")


def test_extract_upload_metadata_scanned_decision_not_misclassified_as_official_letter(
    monkeypatch,
) -> None:
    """Scanned Quyết định with OCR diacritic noise stays 'decision' and ignores cited dates."""
    import pypdfium2 as pdfium

    from app.documents import metadata_extract as mod

    pdf = pdfium.PdfDocument.new()
    pdf.new_page(595, 842)
    out = io.BytesIO()
    pdf.save(out)
    pdf.close()

    ocr_text = (
        "ỦY BAN NHÂN DÂN TỈNH HÀ NAM\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Số: 1234/QĐ-UBND\n"
        "| QUYÉT ĐỊNH\n"
        "Về việc ban hành quy chế quản lý dữ liệu\n"
        "Căn cứ Luật Tổ chức chính quyền địa phương ngày 19 tháng 6 năm 2015;\n"
        "Căn cứ Nghị định số 73/2024/NĐ-CP ngày 30/6/2024 của Chính phủ;\n"
    )
    monkeypatch.setattr(mod, "_ocr_first_page_preview", lambda _pdf: ocr_text)

    meta = extract_upload_metadata("scan_quyet_dinh.pdf", out.getvalue())
    assert meta["doc_type"] == "decision"
    assert meta["document_number"] == "1234/QĐ-UBND"
    assert meta["publication_date"] is None
    assert meta["title"] and meta["title"].startswith("Quyết định về việc")


def _report_pdf(lines: list[str]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    # The project ships its own Unicode font; a system font path would only work on
    # the machine it was written on and breaks both the source-policy check and Windows.
    font = Path(__file__).resolve().parents[1] / "app" / "documents" / "fonts" / "Tinos-Regular.ttf"
    pdf.add_font("Report", "", str(font))
    pdf.add_page()
    pdf.set_font("Report", size=11)
    for line in lines:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, line)
    return bytes(pdf.output())


def _docx(paragraphs: list[str], *, table_rows: list[list[str]] | None = None) -> bytes:
    def paragraph(text: str) -> str:
        return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"

    body = []
    if table_rows:
        cells = []
        for row in table_rows:
            inner = "".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row)
            cells.append(f"<w:tr>{inner}</w:tr>")
        body.append(f"<w:tbl>{''.join(cells)}</w:tbl>")
    body.extend(paragraph(text) for text in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(body)}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_summary_report_pdf_reads_own_header_not_the_next_section() -> None:
    """A báo cáo header (NĐ 30 layout) fills số hiệu, date and issuer; the title stops."""

    content = _report_pdf([
        "VĂN PHÒNG UBND TỈNH ĐẮK LẮK",
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
        "Độc lập - Tự do - Hạnh phúc",
        "Số: 545/BC-VPUBND",
        "Đắk Lắk, ngày 02 tháng 7 năm 2026",
        "BÁO CÁO",
        "Kết quả thực hiện nhiệm vụ được giao",
        "1. Kết quả thực hiện nhiệm vụ thường xuyên",
        "Căn cứ Nghị định số 73/2024/NĐ-CP ngày 30 tháng 6 năm 2024 của Chính phủ.",
    ])
    meta = extract_upload_metadata("545-bc-vpubnd.pdf", content)
    assert meta["document_number"] == "545/BC-VPUBND"
    assert meta["publication_date"] == "2026-07-02"
    assert meta["issuing_body"]
    assert "UBND" in meta["issuing_body"]
    # No place-name word list: after the acronyms, only the first word is capitalised.
    assert "đắk lắk" in meta["issuing_body"].casefold()
    assert meta["doc_type"] == "report"
    assert meta["title"]
    assert meta["title"].startswith("Báo cáo kết quả thực hiện")
    assert "1. Kết quả" not in meta["title"]
    assert "73/2024" not in (meta["document_number"] or "")

    spaced = _report_pdf([
        "ỦY BAN NHÂN DÂN TỈNH ĐẮK LẮK",
        "Số: 28 / BC - UBND",
        "Đắk Lắk, ngày 12 tháng 6 năm 2026",
        "BÁO CÁO",
        "Tình hình thực hiện kế hoạch năm 2025, hoàn thành trước ngày 31/12/2025",
        "1. Kết quả thực hiện nhiệm vụ",
    ])
    meta_spaced = extract_upload_metadata("bc-spaced.pdf", spaced)
    assert meta_spaced["document_number"] == "28/BC-UBND"
    assert meta_spaced["publication_date"] == "2026-06-12"
    assert meta_spaced["issuing_body"] == "Ủy ban nhân dân tỉnh Đắk Lắk"
    assert "31/12/2025" not in (meta_spaced["publication_date"] or "")
    assert "1. Kết quả" not in (meta_spaced["title"] or "")


def test_summary_report_docx_uses_document_title_not_filename() -> None:
    """A report DOCX title is the heading, and a filename containing 'luat' is not a law."""

    content = _docx(
        [
            "BẢN TỔNG HỢP Ý KIẾN",
            "Về dự thảo luật ban hành văn bản quy phạm pháp luật",
            "Kính gửi: Bộ Tư pháp",
        ],
        table_rows=[[
            "BỘ TƯ PHÁP\nSố: 06/BC-BTP",
            "Hà Nội, ngày 24 tháng 8 năm 2026",
        ]],
    )
    meta = extract_upload_metadata(
        "bc 06 moj tonghop ykien luat vbqppl.docx", content,
    )
    assert meta["document_number"] == "06/BC-BTP"
    assert meta["publication_date"] == "2026-08-24"
    assert meta["issuing_body"] == "Bộ Tư pháp"
    assert meta["title"]
    assert "tổng hợp ý kiến" in meta["title"].lower()
    assert "bc 06" not in meta["title"].lower()
    assert meta["doc_type"] != "law"

    no_number = _docx([
        "BỘ TƯ PHÁP",
        "Hà Nội, ngày 24 tháng 8 năm 2026",
        "BẢN TỔNG HỢP Ý KIẾN",
        "Về dự thảo luật ban hành văn bản quy phạm pháp luật",
        "Kính gửi: Bộ Tư pháp",
    ])
    untyped = extract_upload_metadata(
        "bc 06 moj tonghop ykien luat vbqppl.docx", no_number,
    )
    assert untyped["doc_type"] in {None, "other", ""}
    assert untyped["title"] and "tổng hợp" in untyped["title"].lower()


def _pdf_with_header_widgets(lines: list[str], widgets: list[tuple[list[float], str]]) -> bytes:
    """Text-layer header with the digits drawn only in widget appearances.

    Real summary reports leave ``Số: /BC-…`` and ``ngày __ tháng`` blank in the
    page text and paint the typed digits inside a form widget.
    """

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
    )

    raw = _report_pdf(lines)
    reader = PdfReader(io.BytesIO(raw))
    page = reader.pages[0]
    annots = ArrayObject()
    for rect, digits in widgets:
        width = rect[2] - rect[0]
        height = rect[3] - rect[1]
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 2 2 Td ({digits}) Tj ET".encode())
        stream.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/BBox"): ArrayObject([
                NumberObject(0), NumberObject(0), NumberObject(width), NumberObject(height),
            ]),
            NameObject("/Resources"): DictionaryObject({
                NameObject("/Font"): DictionaryObject({
                    NameObject("/F1"): DictionaryObject({
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                    }),
                }),
            }),
        })
        annots.append(DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/Rect"): ArrayObject([NumberObject(value) for value in rect]),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/AP"): DictionaryObject({NameObject("/N"): stream}),
        }))
    page[NameObject("/Annots")] = annots
    writer = PdfWriter()
    writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_widget_digits_fill_blank_report_header_not_a_body_date() -> None:
    """Số hiệu and the header day live in widgets; a body date must not win."""

    content = _pdf_with_header_widgets(
        [
            "ỦY BAN NHÂN DÂN TỈNH ĐẮK LẮK",
            "Số: /BC-UBND",
            "Đắk Lắk, ngày tháng 6 năm 2026",
            "BÁO CÁO",
            "Cập nhật kết quả thực hiện kế hoạch phát triển năm 2025",
            "Tại Kỳ họp thứ 2, UBND tỉnh đã có Báo cáo số 0316/BC-UBND ngày 18/12/2025.",
        ],
        [([120, 700, 160, 720], "219"), ([380, 700, 420, 720], "12")],
    )
    meta = extract_upload_metadata("bc-blank-widgets.pdf", content)
    assert meta["document_number"] == "219/BC-UBND"
    assert meta["publication_date"] == "2026-06-12"
    assert meta["title"]
    assert "năm 2025" in meta["title"]
    assert "Tại Kỳ họp" not in meta["title"]
    assert "18/12/2025" not in meta["title"]


def test_docx_title_is_the_heading_not_a_later_table_cell() -> None:
    content = _docx(
        [
            "BẢN TỔNG HỢP Ý KIẾN, TIẾP THU, GIẢI TRÌNH Ý KIẾN GÓP Ý",
            "HỒ SƠ DỰ ÁN LUẬT VĂN BẢN QUY PHẠM PHÁP LUẬT",
            "Căn cứ Luật Ban hành văn bản quy phạm pháp luật năm 2025.",
            "Công văn số 6337/BTP-CTXDVBQPPL ngày 14 tháng 8 năm 2026.",
        ],
        table_rows=[[
            "BỘ TƯ PHÁP",
            "Hà Nội, ngày 24 tháng 8 năm 2026",
        ]],
    )
    # A later table cell must not become the title just because it mentions a date.
    extra = _docx(
        [
            "BẢN TỔNG HỢP Ý KIẾN, TIẾP THU, GIẢI TRÌNH",
            "Căn cứ Luật Ban hành văn bản quy phạm pháp luật.",
            "Tiếp thu Bộ Y tế Hồ sơ dự án Luật đầy đủ theo quy định ngày 14 tháng 8 năm 2026",
        ],
        table_rows=[["BỘ TƯ PHÁP", "Hà Nội, ngày 24 tháng 8 năm 2026"]],
    )
    meta = extract_upload_metadata("bc 06 moj tonghop ykien luat vbqppl.docx", content)
    assert "tổng hợp ý kiến" in (meta["title"] or "").lower()
    assert "hồ sơ dự án luật" in (meta["title"] or "").lower()
    assert meta["publication_date"] == "2026-08-24"
    assert meta["doc_type"] != "law"
    later = extract_upload_metadata("bc 15 bca tonghop ykien nd tingia.docx", extra)
    assert "tổng hợp ý kiến" in (later["title"] or "").lower()
    assert "tiếp thu bộ y tế" not in (later["title"] or "").lower()
    assert "tingia" not in (later["title"] or "").lower()


def test_real_summary_reports_when_the_fixtures_are_present() -> None:
    """The attached text-layer reports, skipped when those binaries are not checked in."""

    roots = [
        Path(__file__).resolve().parents[2] / "test-data" / "bao-cao",
    ]
    root = next((item for item in roots if item.is_dir() and any(item.glob("bc-07*.pdf"))), None)
    if root is None:
        pytest.skip("Real summary-report fixtures are not present")

    def load(prefix: str) -> bytes:
        matches = sorted(root.glob(prefix + "*"))
        assert matches, prefix
        return matches[0].read_bytes()

    expected = {
        "bc-02": ("28/BC-UBND", "2026-01-30", "ủy ban nhân dân"),
        "bc-04": ("735/BC-VPUB", "2025-12-16", "hưng yên"),
        "bc-07": ("219/BC-UBND", "2026-06-12", "đắk lắk"),
        "bc-08": ("226/BC-UBND", "2026-06-16", "đắk lắk"),
        "bc-10": ("545/BC-VPUBND", "2026-07-02", "đắk lắk"),
        "bc-11": ("145/BC-BCĐ", "2026-07-08", "đắk lắk"),
    }
    for prefix, (number, day, issuer_bit) in expected.items():
        meta = extract_upload_metadata(prefix + ".pdf", load(prefix))
        assert meta["document_number"] == number, prefix
        assert meta["publication_date"] == day, prefix
        assert issuer_bit in (meta["issuing_body"] or "").lower(), prefix
        assert meta["doc_type"] == "report"
        assert meta["title"]
        assert "tại kỳ họp" not in meta["title"].lower()
    bc06 = extract_upload_metadata("bc-06.docx", load("bc-06"))
    assert "tổng hợp ý kiến" in (bc06["title"] or "").lower()
    assert "tiếp thu bộ y tế" not in (bc06["title"] or "").lower()
    assert bc06["publication_date"] == "2026-08-24"
    assert bc06["issuing_body"] == "Bộ Tư pháp"
    assert bc06["doc_type"] != "law"
    bc15 = extract_upload_metadata("bc-15.docx", load("bc-15"))
    assert "tổng hợp ý kiến" in (bc15["title"] or "").lower()
    assert "tin giả" in (bc15["title"] or "").lower()
    assert "tingia" not in (bc15["title"] or "").lower()
    assert bc15["issuing_body"] == "Bộ Công an"
    assert bc15["doc_type"] != "law"


def test_two_header_lines_are_not_glued_into_one_agency() -> None:
    """The parent body and the issuing unit are separate lines, so they stay separate.

    Gluing them produced "UBND Xã Cường Lợi Phòng Kinh Tế"; the issuer is the line
    nearest "Số:", with the parent body after a comma.
    """

    text = (
        "UBND XÃ CƯỜNG LỢI\n"
        "PHÒNG KINH TẾ\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 12/BC-UBND\n"
        "Cường Lợi, ngày 15 tháng 3 năm 2026\n"
    )
    meta = extract_upload_metadata("bao-cao.txt", text.encode("utf-8"))
    assert meta["issuing_body"] == "Phòng kinh tế, UBND xã cường lợi"


def test_unaccented_words_are_not_treated_as_acronyms() -> None:
    """"KINH" and "KHOA" only lost their diacritics; they are ordinary words.

    Keeping them uppercase produced "Phòng KINH Tế" and "Sở KHOA Học". A real acronym
    cannot be read as a Vietnamese syllable, which is what the check now tests.
    There is no place-name word list, so only the first word keeps a capital.
    """

    cases = {
        "PHÒNG KINH TẾ\n": "Phòng kinh tế",
        "SỞ KHOA HỌC VÀ CÔNG NGHỆ\n": "Sở khoa học và công nghệ",
        "VĂN PHÒNG UBND TỈNH ĐẮK LẮK\n": "Văn phòng UBND tỉnh đắk lắk",
    }
    for header, expected in cases.items():
        text = header + (
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
            "Độc lập - Tự do - Hạnh phúc\n"
            "Số: 07/QĐ-STP\n"
        )
        meta = extract_upload_metadata("quyet-dinh.txt", text.encode("utf-8"))
        assert meta["issuing_body"] == expected, header


def test_single_header_line_still_presents_as_one_agency() -> None:
    text = (
        "SỞ TƯ PHÁP\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 05/QĐ-STP\n"
    )
    meta = extract_upload_metadata("qd.txt", text.encode("utf-8"))
    assert meta["issuing_body"] == "Sở tư pháp"


def test_doc_types_central_catalog_and_effectivity_warning_scope() -> None:
    from app.documents.doc_types import (
        doc_type_from_number,
        prompt_family_for,
        requires_effectivity_warning,
    )

    for code in ("constitution", "code", "law", "ordinance", "decree_law", "order",
                 "joint_resolution", "decree", "circular", "joint_circular", "decision"):
        assert requires_effectivity_warning(code) is True, code

    for code in ("resolution", "directive", "consolidated", "conclusion", "regulation",
                 "statute", "charter", "program", "scheme", "action_plan", "plan",
                 "telegram", "communique", "official_letter", "notice", "guideline",
                 "report", "proposal", "minutes", "other", None):
        assert requires_effectivity_warning(code) is False, code

    assert prompt_family_for("constitution") == "normative"
    assert prompt_family_for("joint_resolution") == "normative"
    assert prompt_family_for("resolution") == "normative"
    assert prompt_family_for("consolidated") == "normative"
    assert prompt_family_for("telegram") == "administrative"
    assert prompt_family_for("conclusion") == "administrative"
    assert prompt_family_for("report") == "administrative"
    assert prompt_family_for("plan") == "administrative"
    assert prompt_family_for("official_letter") == "administrative"

    # Guard against sub-unit/province suffixes ("-SL", "-PL") being misread as doc types.
    assert doc_type_from_number("12/2026/QĐ-UBND-SL") == "decision"
    assert doc_type_from_number("10610/VPCP-PL") == "official_letter"
    assert doc_type_from_number("12394/VPCP-PL") == "official_letter"
    assert doc_type_from_number("45/BC-SL") == "report"
    assert doc_type_from_number("12/BC-TTg") == "report"
    assert doc_type_from_number("10/SL") == "decree_law"
    assert doc_type_from_number("01/2025/L-CTN") == "order"
    assert doc_type_from_number("01/2025/NQLT-UBTVQH-CP-ĐCTUBTWMTTQVN") == "joint_resolution"
    assert doc_type_from_number("64/CĐ-TTg") == "telegram"
    assert doc_type_from_number("120-KL/TW") == "conclusion"
    assert doc_type_from_number("18/KH-UBND") == "plan"
    assert doc_type_from_number("25/TTr-BTC") == "proposal"
    assert doc_type_from_number("99/TB-VPCP") == "notice"
    assert doc_type_from_number("589/TB-_VPCP") == "notice"
    assert doc_type_from_number("04/HD-BNV") == "guideline"
    assert doc_type_from_number("02/BB-HĐ") == "minutes"


def test_extract_upload_metadata_distinguishes_administrative_doc_types() -> None:
    samples = [
        (
            "ke-hoach-2026.txt",
            "UBND TỈNH\nSố: 15/KH-UBND\nKẾ HOẠCH\nTriển khai chuyển đổi số năm 2026\n",
            "plan",
        ),
        (
            "to-trinh.txt",
            "SỞ TÀI CHÍNH\nSố: 08/TTr-STC\nTỜ TRÌNH\nVề việc phê duyệt dự toán\n",
            "proposal",
        ),
        (
            "thong-bao.txt",
            "VĂN PHÒNG\nSố: 33/TB-VP\nTHÔNG BÁO\nKết luận cuộc họp giao ban\n",
            "notice",
        ),
        (
            "huong-dan.txt",
            "BỘ NỘI VỤ\nSố: 02/HD-BNV\nHƯỚNG DẪN\nThực hiện đánh giá cán bộ\n",
            "guideline",
        ),
        (
            "bien-ban.txt",
            "HỘI ĐỒNG\nSố: 01/BB-HĐ\nBIÊN BẢN\nCuộc họp thẩm định dự án\n",
            "minutes",
        ),
        (
            "sac-lenh.txt",
            "CHỦ TỊCH NƯỚC\nSố: 10/SL\nSẮC LỆNH\nQuy định tổ chức cơ quan\n",
            "decree_law",
        ),
    ]
    for fname, body, expected_type in samples:
        meta = extract_upload_metadata(fname, body.encode("utf-8"))
        assert meta["doc_type"] == expected_type, fname




