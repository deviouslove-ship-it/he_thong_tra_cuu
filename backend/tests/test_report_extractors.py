"""Unit tests for temporary personal file extractors (DOCX/XLSX/CSV/TXT/PDF)."""

from __future__ import annotations

import io
import zipfile

import pytest

from app.reports.extractors import MAX_TEMP_FILE_BYTES, extract_temp_upload


def _build_docx_with_table() -> bytes:
    xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:r><w:t>I. Khó khăn tồn tại năm 2026</w:t></w:r></w:p>
        <w:p><w:r><w:t>Tỉnh A gặp khó khăn về thiếu biên chế cấp xã.</w:t></w:r></w:p>
        <w:tbl>
          <w:tr>
            <w:tc><w:p><w:r><w:t>Địa phương</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>Số vụ vi phạm</w:t></w:r></w:p></w:tc>
          </w:tr>
          <w:tr>
            <w:tc><w:p><w:r><w:t>Tỉnh A</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>124</w:t></w:r></w:p></w:tc>
          </w:tr>
        </w:tbl>
      </w:body>
    </w:document>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml.encode("utf-8"))
    return buf.getvalue()


def _build_xlsx_two_sheets() -> bytes:
    workbook = """<?xml version="1.0" encoding="UTF-8"?>
    <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
              xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <sheets>
        <sheet name="TongHop2026" sheetId="1" r:id="rId1"/>
        <sheet name="KhoKhan" sheetId="2" r:id="rId2"/>
      </sheets>
    </workbook>"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Target="worksheets/sheet2.xml"/>
    </Relationships>"""
    shared = """<?xml version="1.0" encoding="UTF-8"?>
    <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
         count="4" uniqueCount="4">
      <si><t>Tỉnh</t></si>
      <si><t>Số vụ ANTT</t></si>
      <si><t>Tỉnh B</t></si>
      <si><t>Thiếu kinh phí tuần tra</t></si>
    </sst>"""
    sheet1 = """<?xml version="1.0" encoding="UTF-8"?>
    <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <sheetData>
        <row r="1">
          <c r="A1" t="s"><v>0</v></c>
          <c r="B1" t="s"><v>1</v></c>
        </row>
        <row r="2">
          <c r="A2" t="s"><v>2</v></c>
          <c r="B2"><v>89</v></c>
        </row>
      </sheetData>
    </worksheet>"""
    sheet2 = """<?xml version="1.0" encoding="UTF-8"?>
    <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <sheetData>
        <row r="1">
          <c r="A1" t="inlineStr"><is><t>Nội dung</t></is></c>
        </row>
        <row r="2">
          <c r="A2" t="s"><v>3</v></c>
        </row>
      </sheetData>
    </worksheet>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", workbook.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", rels.encode("utf-8"))
        zf.writestr("xl/sharedStrings.xml", shared.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet1.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet2.xml", sheet2.encode("utf-8"))
    return buf.getvalue()


def test_extract_docx_preserves_table_alignment() -> None:
    result = extract_temp_upload("BC_TinhA_2026.docx", _build_docx_with_table())
    assert result.file_format == "docx"
    assert result.table_count == 1
    assert any("Tỉnh A gặp khó khăn" in sec.text for sec in result.sections)
    table_sec = next(sec for sec in result.sections if sec.is_table)
    assert "| Địa phương | Số vụ vi phạm |" in table_sec.text
    assert "| Tỉnh A | 124 |" in table_sec.text


def test_extract_xlsx_reads_shared_strings_and_multiple_sheets() -> None:
    result = extract_temp_upload("SoLieu_2026.xlsx", _build_xlsx_two_sheets())
    assert result.file_format == "xlsx"
    assert result.table_count == 2
    assert result.sections[0].location == "Sheet TongHop2026"
    assert "| Tỉnh | Số vụ ANTT |" in result.sections[0].text
    assert "| Tỉnh B | 89 |" in result.sections[0].text
    assert "Thiếu kinh phí tuần tra" in result.sections[1].text


def test_extract_csv_semicolon_delimiter() -> None:
    csv_bytes = "Tỉnh;Tổng vụ;Giảm (%)\nTỉnh C;45;12%\n".encode("utf-8-sig")
    result = extract_temp_upload("bao_cao.csv", csv_bytes)
    assert result.file_format == "csv"
    assert result.table_count == 1
    assert "| Tỉnh | Tổng vụ | Giảm (%) |" in result.sections[0].text
    assert "| Tỉnh C | 45 | 12% |" in result.sections[0].text


def test_extract_pdf_rejects_active_javascript() -> None:
    malicious_pdf = (
        b"%PDF-1.4\n1 0 obj << /Type /Catalog /OpenAction << /S /JavaScript /JS (alert(1)) >> >>"
        b"\nendobj\n%%EOF"
    )
    with pytest.raises(ValueError, match="PDF_ACTIVE_CONTENT_FORBIDDEN"):
        extract_temp_upload("bad.pdf", malicious_pdf)


def test_extract_rejects_unsupported_and_oversized() -> None:
    with pytest.raises(ValueError, match="REPORT_UNSUPPORTED_FILE"):
        extract_temp_upload("archive.exe", b"MZ\x90\x00not supported")
    with pytest.raises(ValueError, match="REPORT_FILE_TOO_LARGE"):
        extract_temp_upload("huge.txt", b"a" * (MAX_TEMP_FILE_BYTES + 1))
