"""Safe, pure-Python extraction for temporary personal report files.

Supports PDF, DOCX, DOC, TXT, XLSX, and CSV without adding third-party dependencies.
Tables in DOCX, XLSX, and CSV are preserved as Markdown tables so quantitative figures
retain row/column alignment when synthesized by local AI models.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from defusedxml import ElementTree as SafeElementTree

from ..documents.convert import PDF_MAGIC, decode_text, doc_paragraphs
from ..documents.isolated import extract_isolated
from ..documents.provenance import validate_pdf_bytes
from ..vietnamese_nlp.unicode_norm import unicode_nfc

TempFileFormat = Literal["pdf", "docx", "doc", "txt", "xlsx", "csv"]

MAX_TEMP_FILE_BYTES: Final = 25 * 1024 * 1024
MAX_PDF_PAGES: Final = 120
MAX_XLSX_SHEETS: Final = 15
MAX_TABLE_ROWS: Final = 400
MAX_TABLE_COLS: Final = 30
MAX_EXTRACTED_CHARS: Final = 350_000
_MAX_XML_BYTES: Final = 48 * 1024 * 1024

_ZIP_MAGIC: Final = b"PK\x03\x04"
_OLE_MAGIC: Final = bytes.fromhex("D0CF11E0A1B11AE1")
_W_NS: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_FALLBACK: Final = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_SS_NS: Final = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_NS: Final = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL_NS: Final = "{http://schemas.openxmlformats.org/package/2006/relationships}"

_HEADING_RE = re.compile(
    r"^(?:PHẦN\s+[IVXLC0-9]+|CHƯƠNG\s+[IVXLC0-9]+|MỤC\s+[IVXLC0-9]+|"
    r"[IVXLC]{1,5}\.\s+\S|\d{1,2}\.\s+[A-ZÀ-ỸĐ]|\d{1,2}\.\d{1,2}\.?\s+\S)",
    re.IGNORECASE,
)
_COL_REF_RE = re.compile(r"^([A-Z]+)")


@dataclass(frozen=True)
class TempSection:
    """One extracted logical section or table from a temporary personal file."""

    location: str
    heading: str
    text: str
    is_table: bool = False


@dataclass(frozen=True)
class ExtractedTempSource:
    """Extracted text, structured tables, and diagnostics for a temporary file."""

    filename: str
    file_format: TempFileFormat
    sha256: str
    size_bytes: int
    sections: tuple[TempSection, ...]
    table_count: int
    char_count: int
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _clean_cell(value: str) -> str:
    text = re.sub(r"\s+", " ", unicode_nfc(value or "")).strip()
    return text.replace("|", "\\|")


def _rows_to_markdown_table(rows: list[list[str]]) -> tuple[str, bool]:
    """Format rectangular cell rows into a compact Markdown table."""
    non_empty = [
        [_clean_cell(cell) for cell in row[:MAX_TABLE_COLS]]
        for row in rows
        if any(str(cell).strip() for cell in row[:MAX_TABLE_COLS])
    ]
    if not non_empty:
        return "", False
    truncated = len(non_empty) > MAX_TABLE_ROWS
    capped = non_empty[:MAX_TABLE_ROWS]
    width = max(len(row) for row in capped)
    if width == 0:
        return "", False
    normalized = [row + [""] * (width - len(row)) for row in capped]
    header = normalized[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines), truncated


def _detect_temp_format(content: bytes, filename: str) -> TempFileFormat:
    ext = Path(filename).suffix.lower()
    if content.startswith(PDF_MAGIC):
        return "pdf"
    if content.startswith(_ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile as exc:
            raise ValueError("REPORT_FILE_CORRUPTED") from exc
        if "xl/workbook.xml" in names or any(n.startswith("xl/worksheets/") for n in names):
            return "xlsx"
        if "word/document.xml" in names:
            return "docx"
        if ext == ".xlsx":
            raise ValueError("REPORT_FILE_CORRUPTED")
        if ext == ".docx":
            raise ValueError("REPORT_FILE_CORRUPTED")
        raise ValueError("REPORT_UNSUPPORTED_FILE")
    if content.startswith(_OLE_MAGIC):
        if ext == ".xls":
            raise ValueError("REPORT_UNSUPPORTED_FILE")
        return "doc"
    if ext == ".csv":
        return "csv"
    if ext == ".txt":
        return "txt"
    raise ValueError("REPORT_UNSUPPORTED_FILE")


def _docx_paragraph_text(element: object) -> str:
    pieces: list[str] = []

    def _walk(node: object) -> None:
        for child in node:  # type: ignore[attr-defined]
            tag = child.tag
            if tag == _MC_FALLBACK:
                continue
            if tag == f"{_W_NS}t":
                pieces.append(child.text or "")
            elif tag == f"{_W_NS}tab":
                pieces.append(" ")
            elif tag in {f"{_W_NS}br", f"{_W_NS}cr"}:
                pieces.append("\n")
            elif tag == f"{_W_NS}txbxContent":
                for sub in child:
                    if sub.tag == f"{_W_NS}p":
                        sub_text = _docx_paragraph_text(sub)
                        if sub_text:
                            pieces.append("\n" + sub_text)
                continue
            elif tag != f"{_W_NS}pPr":
                _walk(child)

    _walk(element)
    return re.sub(r"[ \t]+", " ", unicode_nfc("".join(pieces))).strip()


def _extract_docx(content: bytes, filename: str) -> tuple[list[TempSection], list[str]]:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > _MAX_XML_BYTES:
                raise ValueError("REPORT_FILE_TOO_LARGE")
            raw_xml = archive.read(info)
    except KeyError as exc:
        raise ValueError("REPORT_FILE_CORRUPTED") from exc
    except zipfile.BadZipFile as exc:
        raise ValueError("REPORT_FILE_CORRUPTED") from exc

    root = SafeElementTree.fromstring(raw_xml)
    body = root.find(f"{_W_NS}body")
    if body is None:
        raise ValueError("REPORT_FILE_CORRUPTED")

    sections: list[TempSection] = []
    current_heading = Path(filename).stem
    buf: list[str] = []
    section_idx = 0
    table_idx = 0

    def _flush_text() -> None:
        nonlocal section_idx, buf
        joined = "\n".join(buf).strip()
        buf = []
        if not joined:
            return
        section_idx += 1
        sections.append(
            TempSection(
                location=f"Mục {section_idx}",
                heading=current_heading,
                text=joined,
                is_table=False,
            )
        )

    for child in body:
        tag = child.tag
        if tag == f"{_W_NS}p":
            para = _docx_paragraph_text(child)
            if not para:
                continue
            if _HEADING_RE.match(para) and len(para) <= 200:
                _flush_text()
                current_heading = para
                buf.append(para)
            else:
                buf.append(para)
                if sum(len(x) for x in buf) >= 1800:
                    _flush_text()
        elif tag == f"{_W_NS}tbl":
            _flush_text()
            rows: list[list[str]] = []
            for tr in child.findall(f"{_W_NS}tr"):
                row_cells: list[str] = []
                for tc in tr.findall(f"{_W_NS}tc"):
                    cell_parts = [
                        _docx_paragraph_text(p)
                        for p in tc.findall(f"{_W_NS}p")
                    ]
                    row_cells.append(" ".join(p for p in cell_parts if p))
                rows.append(row_cells)
            md_table, truncated = _rows_to_markdown_table(rows)
            if md_table:
                table_idx += 1
                if truncated:
                    warnings.append(f"Bảng {table_idx} đã cắt ở {MAX_TABLE_ROWS} dòng đầu.")
                sections.append(
                    TempSection(
                        location=f"Bảng {table_idx}",
                        heading=f"{current_heading} — Bảng {table_idx}",
                        text=md_table,
                        is_table=True,
                    )
                )
    _flush_text()
    return sections, warnings


def _col_letters_to_index(letters: str) -> int:
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def _read_zip_xml(archive: zipfile.ZipFile, member: str) -> Any:
    if member not in archive.namelist():
        return None
    info = archive.getinfo(member)
    if info.file_size > _MAX_XML_BYTES:
        raise ValueError("REPORT_FILE_TOO_LARGE")
    return SafeElementTree.fromstring(archive.read(info))


def _extract_xlsx(content: bytes) -> tuple[list[TempSection], list[str]]:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            wb_root = _read_zip_xml(archive, "xl/workbook.xml")
            if wb_root is None:
                raise ValueError("REPORT_FILE_CORRUPTED")

            # Parse shared strings table (if present)
            shared_strings: list[str] = []
            sst_root = _read_zip_xml(archive, "xl/sharedStrings.xml")
            if sst_root is not None:
                for si in sst_root.findall(f"{_SS_NS}si"):
                    parts = [
                        t.text or ""
                        for t in si.iter(f"{_SS_NS}t")
                    ]
                    shared_strings.append(unicode_nfc("".join(parts)))

            # Map relationship id -> worksheet path
            rel_map: dict[str, str] = {}
            rels_root = _read_zip_xml(archive, "xl/_rels/workbook.xml.rels")
            if rels_root is not None:
                for rel in rels_root.findall(f"{_PKG_REL_NS}Relationship"):
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        clean_target = target.lstrip("/")
                        if not clean_target.startswith("xl/"):
                            clean_target = f"xl/{clean_target}"
                        rel_map[rid] = clean_target

            sheet_entries: list[tuple[str, str]] = []
            sheets_el = wb_root.find(f"{_SS_NS}sheets")
            if sheets_el is not None:
                for sheet in sheets_el.findall(f"{_SS_NS}sheet"):
                    name = unicode_nfc(sheet.attrib.get("name") or "Sheet")
                    rid = sheet.attrib.get(f"{_REL_NS}id", "")
                    path = rel_map.get(rid)
                    if path:
                        sheet_entries.append((name, path))

            if not sheet_entries:
                for name in sorted(archive.namelist()):
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                        sheet_entries.append((Path(name).stem, name))

            if len(sheet_entries) > MAX_XLSX_SHEETS:
                warnings.append(
                    f"Tệp Excel có {len(sheet_entries)} sheet; chỉ đọc {MAX_XLSX_SHEETS} sheet đầu."
                )
                sheet_entries = sheet_entries[:MAX_XLSX_SHEETS]

            sections: list[TempSection] = []
            for sheet_name, sheet_path in sheet_entries:
                ws_root = _read_zip_xml(archive, sheet_path)
                if ws_root is None:
                    continue
                sheet_data = ws_root.find(f"{_SS_NS}sheetData")
                if sheet_data is None:
                    continue
                rows: list[list[str]] = []
                for row_el in sheet_data.findall(f"{_SS_NS}row"):
                    row_vals: list[str] = []
                    for cell in row_el.findall(f"{_SS_NS}c"):
                        ref = cell.attrib.get("r", "")
                        match = _COL_REF_RE.match(ref)
                        col_idx = _col_letters_to_index(match.group(1)) if match else len(row_vals)
                        if col_idx >= MAX_TABLE_COLS:
                            continue
                        while len(row_vals) <= col_idx:
                            row_vals.append("")
                        cell_type = cell.attrib.get("t", "")
                        val_text = ""
                        if cell_type == "inlineStr":
                            val_text = "".join(t.text or "" for t in cell.iter(f"{_SS_NS}t"))
                        else:
                            v_el = cell.find(f"{_SS_NS}v")
                            raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                            if cell_type == "s":
                                try:
                                    idx = int(raw_v)
                                    val_text = (
                                        shared_strings[idx]
                                        if 0 <= idx < len(shared_strings)
                                        else ""
                                    )
                                except ValueError:
                                    val_text = raw_v
                            elif cell_type == "b":
                                val_text = "Có" if raw_v == "1" else "Không"
                            else:
                                val_text = raw_v
                        row_vals[col_idx] = unicode_nfc(val_text)
                    rows.append(row_vals)

                md_table, truncated = _rows_to_markdown_table(rows)
                if md_table:
                    if truncated:
                        warnings.append(
                            f"Sheet '{sheet_name}' đã cắt ở {MAX_TABLE_ROWS} dòng đầu."
                        )
                    sections.append(
                        TempSection(
                            location=f"Sheet {sheet_name}",
                            heading=f"Bảng số liệu — {sheet_name}",
                            text=md_table,
                            is_table=True,
                        )
                    )
            return sections, warnings
    except zipfile.BadZipFile as exc:
        raise ValueError("REPORT_FILE_CORRUPTED") from exc


def _extract_csv(content: bytes, filename: str) -> tuple[list[TempSection], list[str]]:
    warnings: list[str] = []
    raw_text = decode_text(content)
    sample = raw_text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    if sample.count("\t") > max(sample.count(","), sample.count(";")):
        delimiter = "\t"
    reader = csv.reader(io.StringIO(raw_text), delimiter=delimiter)
    rows = [list(row) for _, row in zip(range(MAX_TABLE_ROWS + 5), reader)]
    md_table, truncated = _rows_to_markdown_table(rows)
    if truncated:
        warnings.append(f"Tệp CSV đã cắt ở {MAX_TABLE_ROWS} dòng đầu.")
    if not md_table:
        return [], warnings
    return [
        TempSection(
            location="Bảng CSV",
            heading=Path(filename).stem,
            text=md_table,
            is_table=True,
        )
    ], warnings


def _chunk_plain_paragraphs(lines: list[str], filename: str) -> list[TempSection]:
    sections: list[TempSection] = []
    current_heading = Path(filename).stem
    buf: list[str] = []
    section_idx = 0

    def _flush() -> None:
        nonlocal section_idx, buf
        joined = "\n".join(buf).strip()
        buf = []
        if not joined:
            return
        section_idx += 1
        sections.append(
            TempSection(
                location=f"Mục {section_idx}",
                heading=current_heading,
                text=joined,
                is_table=False,
            )
        )

    for raw in lines:
        line = re.sub(r"[ \t]+", " ", unicode_nfc(raw)).strip()
        if not line:
            continue
        if _HEADING_RE.match(line) and len(line) <= 200:
            _flush()
            current_heading = line
            buf.append(line)
        else:
            buf.append(line)
            if sum(len(x) for x in buf) >= 1800:
                _flush()
    _flush()
    return sections


def _extract_pdf(content: bytes, filename: str) -> tuple[list[TempSection], list[str]]:
    validate_pdf_bytes(content)
    pages, _sha = extract_isolated(
        content,
        max_pages=MAX_PDF_PAGES,
        enable_ocr=False,
        timeout_seconds=45.0,
    )
    sections: list[TempSection] = []
    warnings: list[str] = []
    empty_pages = 0
    for page in pages:
        cleaned = unicode_nfc(page.text or "").strip()
        if not cleaned or len(cleaned) < 15:
            empty_pages += 1
            continue
        first_line = next((ln.strip() for ln in cleaned.splitlines() if ln.strip()), "")
        fallback_heading = f"{Path(filename).stem} — Trang {page.page_number}"
        heading = first_line[:120] if first_line else fallback_heading
        sections.append(
            TempSection(
                location=f"Trang {page.page_number}",
                heading=heading,
                text=cleaned,
                is_table=False,
            )
        )
    if empty_pages and not sections:
        warnings.append(
            "Tệp PDF là bản ảnh scan chưa có lớp chữ; hãy dùng PDF có lớp chữ hoặc Word/Excel."
        )
    elif empty_pages:
        warnings.append(f"Có {empty_pages} trang PDF không có lớp chữ (có thể là ảnh scan).")
    return sections, warnings


def extract_temp_upload(filename: str, content: bytes) -> ExtractedTempSource:
    """Validate and extract sections/tables from a temporary personal file upload."""
    safe_name = Path(filename or "tep-tam").name or "tep-tam"
    if not content:
        raise ValueError("REPORT_FILE_EMPTY")
    if len(content) > MAX_TEMP_FILE_BYTES:
        raise ValueError("REPORT_FILE_TOO_LARGE")

    file_format = _detect_temp_format(content, safe_name)
    digest = hashlib.sha256(content).hexdigest()

    if file_format == "pdf":
        sections, warnings = _extract_pdf(content, safe_name)
    elif file_format == "docx":
        sections, warnings = _extract_docx(content, safe_name)
    elif file_format == "xlsx":
        sections, warnings = _extract_xlsx(content)
    elif file_format == "csv":
        sections, warnings = _extract_csv(content, safe_name)
    elif file_format == "doc":
        paras = [p.text for p in doc_paragraphs(content) if p.text.strip()]
        sections, warnings = _chunk_plain_paragraphs(paras, safe_name), []
    else:  # txt
        raw_text = decode_text(content)
        sections, warnings = _chunk_plain_paragraphs(raw_text.splitlines(), safe_name), []

    # Cap total extracted characters per file so memory stays bounded.
    capped: list[TempSection] = []
    total_chars = 0
    for sec in sections:
        if total_chars >= MAX_EXTRACTED_CHARS:
            warnings.append("Tệp rất dài; đã giới hạn dung lượng trích xuất tạm.")
            break
        remaining = MAX_EXTRACTED_CHARS - total_chars
        text = sec.text[:remaining]
        total_chars += len(text)
        capped.append(
            TempSection(
                location=sec.location,
                heading=sec.heading,
                text=text,
                is_table=sec.is_table,
            )
        )

    if not capped and not warnings:
        raise ValueError("REPORT_FILE_EMPTY")

    table_count = sum(1 for s in capped if s.is_table)
    return ExtractedTempSource(
        filename=safe_name,
        file_format=file_format,
        sha256=digest,
        size_bytes=len(content),
        sections=tuple(capped),
        table_count=table_count,
        char_count=total_chars,
        warnings=tuple(warnings),
    )
