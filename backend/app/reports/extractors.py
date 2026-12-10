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

_TOP_HEADING_RE = re.compile(
    r"^(?:PHẦN\s+[IVXLC0-9]+|CHƯƠNG\s+[IVXLC0-9]+|MỤC\s+[IVXLC0-9]+|"
    r"[IVXLC]{1,5}\.\s+\S|\d{1,2}\.\s+[A-ZÀ-ỸĐ])",
)
_SUB_HEADING_RE = re.compile(r"^\d{1,2}\.\d{1,2}\.?\s+\S")
_HEADING_RE = re.compile(
    r"^(?:PHẦN\s+[IVXLC0-9]+|CHƯƠNG\s+[IVXLC0-9]+|MỤC\s+[IVXLC0-9]+|"
    r"[IVXLC]{1,5}\.\s+\S|\d{1,2}\.\s+[A-ZÀ-ỸĐ]|\d{1,2}\.\d{1,2}\.?\s+\S)",
    re.IGNORECASE,
)
_PUA_BULLET_LINE_RE = re.compile(
    r"^[ \t]*[\uf0b7\uf0a7\uf0d8\uf0fc\uf076\uf02d\uf0a0"
    r"\u2022\u25aa\u25cf\u25cb\u25a0\u2023\u2043]+[ \t]*"
)
_PUA_INLINE_RE = re.compile(r"[\ue000-\uf8ff]")
_NONCHAR_HYPHEN_RE = re.compile(r"(?<=[0-9A-Za-zÀ-ỹĐđ])\ufffe(?=[0-9A-Za-zÀ-ỹĐđ])")
_INVISIBLE_CHARS_RE = re.compile(r"[\ufffe\uffff\ufeff\u00ad\u200b-\u200d\u2060]")
_LIST_ITEM_RE = re.compile(r"^(?:[-*+]\s+|\d{1,2}[.)]\s+|[a-zđ]\)\s+)", re.IGNORECASE)
_META_PREFIX_RE = re.compile(
    r"^(?:Kỳ báo cáo|Mã tài liệu|Ghi chú|Điểm nổi bật|Thuận lợi|Khó khăn|Rủi ro|"
    r"Hạn chế|Tồn tại|Đơn vị|Cơ quan|Nguồn|Kiến nghị|Đề xuất)\s*:",
    re.IGNORECASE,
)
_COL_REF_RE = re.compile(r"^([A-Z]+)")


def _sanitize_extracted_text(raw: str) -> str:
    """Normalize Unicode and strip PDF/Word PUA bullets and non-characters."""
    text = unicode_nfc(raw or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _NONCHAR_HYPHEN_RE.sub("-", text)
    text = _INVISIBLE_CHARS_RE.sub("", text)
    cleaned_lines: list[str] = []
    for ln in text.splitlines():
        ln = _PUA_BULLET_LINE_RE.sub("- ", ln)
        ln = _PUA_INLINE_RE.sub(" ", ln)
        ln = re.sub(r"[ \t]+", " ", ln).strip()
        cleaned_lines.append(ln)
    return "\n".join(cleaned_lines)


def _is_top_heading(line: str, *, style_name: str = "") -> bool:
    if not line or len(line) > 120:
        return False
    if _SUB_HEADING_RE.match(line):
        return False
    low_style = style_name.lower()
    if low_style in {"heading1", "heading 1"}:
        return True
    if line.endswith((".", ";", "!", "?")):
        return False
    if re.match(r"^\d{1,2}\.\s+", line) and len(line) > 70:
        return False
    if low_style in {"heading2", "heading 2"}:
        return True
    return bool(_TOP_HEADING_RE.match(line))


def _is_sub_heading(line: str, *, style_name: str = "") -> bool:
    if not line or len(line) > 130:
        return False
    if line.endswith((".", ";", "!", "?")):
        return False
    if _SUB_HEADING_RE.match(line):
        return True
    low_style = style_name.lower()
    return low_style.startswith(("heading3", "heading 3", "heading4", "heading 4"))


def _is_all_caps_title(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    return len(letters) >= 6 and all(ch.isupper() for ch in letters)


def _reflow_pdf_lines(cleaned_page_text: str) -> list[str]:
    """Rejoin hard line-wraps inside PDF bullets and paragraphs using structural cues."""
    raw_lines = [ln.strip() for ln in cleaned_page_text.splitlines()]
    merged: list[str] = []
    for ln in raw_lines:
        if not ln:
            if merged and merged[-1] != "":
                merged.append("")
            continue
        if not merged or merged[-1] == "":
            merged.append(ln)
            continue
        prev = merged[-1]
        parens_balanced = prev.count("(") <= prev.count(")")
        prev_is_complete_sentence = (
            prev.endswith((".", "!", "?"))
            and not prev.endswith("..")
            and parens_balanced
            and len(prev) >= 55
        )
        starts_new = (
            _LIST_ITEM_RE.match(ln) is not None
            or _is_top_heading(ln)
            or _is_sub_heading(ln)
            or _META_PREFIX_RE.match(ln) is not None
            or _is_all_caps_title(ln)
            or _is_all_caps_title(prev)
            or _is_top_heading(prev)
            or _is_sub_heading(prev)
            or (
                prev_is_complete_sentence
                and (ln[0].isupper() or ln[0].isdigit())
            )
            or (
                prev.endswith(";")
                and parens_balanced
                and len(prev) >= 35
                and (ln[0].isupper() or ln[0].isdigit())
                and not _LIST_ITEM_RE.match(prev)
            )
        )
        if starts_new:
            merged.append(ln)
        else:
            if prev.endswith("-") and len(prev) >= 2 and prev[-2].isalpha():
                merged[-1] = prev[:-1] + ln
            else:
                merged[-1] = f"{prev} {ln}"
    return [ln for ln in merged if ln]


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


def _docx_paragraph_style(element: object) -> str:
    ppr = element.find(f"{_W_NS}pPr")  # type: ignore[attr-defined]
    if ppr is None:
        return ""
    pstyle = ppr.find(f"{_W_NS}pStyle")
    if pstyle is None:
        return ""
    return str(pstyle.attrib.get(f"{_W_NS}val") or "")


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
    return _sanitize_extracted_text("".join(pieces)).strip()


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
    has_body = False
    section_idx = 0
    table_idx = 0

    def _flush_text() -> None:
        nonlocal section_idx, buf, has_body
        joined = "\n".join(buf).strip()
        buf = []
        has_body = False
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
            style_name = _docx_paragraph_style(child)
            if _is_top_heading(para, style_name=style_name):
                if has_body:
                    _flush_text()
                else:
                    buf = []
                current_heading = para
                buf.append(para)
            elif _is_sub_heading(para, style_name=style_name):
                if has_body and sum(len(x) for x in buf) >= 1400:
                    _flush_text()
                    current_heading = para
                elif not buf:
                    current_heading = para
                buf.append(para)
            else:
                buf.append(para)
                has_body = True
                if sum(len(x) for x in buf) >= 2200:
                    _flush_text()
        elif tag == f"{_W_NS}tbl":
            if has_body:
                _flush_text()
            else:
                # Pending heading immediately precedes this table; attach it to the table instead
                # of emitting a tiny heading-only text chunk.
                buf = []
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
    if has_body or buf:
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
    has_body = False
    section_idx = 0

    def _flush() -> None:
        nonlocal section_idx, buf, has_body
        joined = "\n".join(buf).strip()
        buf = []
        has_body = False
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
        line = _sanitize_extracted_text(raw).strip()
        if not line:
            continue
        if _is_top_heading(line):
            if has_body:
                _flush()
            else:
                buf = []
            current_heading = line
            buf.append(line)
        elif _is_sub_heading(line):
            if has_body and sum(len(x) for x in buf) >= 1400:
                _flush()
                current_heading = line
            elif not buf:
                current_heading = line
            buf.append(line)
        else:
            buf.append(line)
            has_body = True
            if sum(len(x) for x in buf) >= 2200:
                _flush()
    _flush()
    return sections


_PAGE_NUMBER_LINE_RE = re.compile(
    r"^(?:(?:Trang|Page)\s+\d+(?:\s*(?:/|of)\s*\d+)?|\d+\s*/\s*\d+|-\s*\d+\s*-)$",
    re.IGNORECASE,
)


def _detect_running_headers_footers(page_lines: list[list[str]]) -> set[str]:
    """Identify repeated running header/footer lines appearing on >=3 pages of a PDF."""
    if len(page_lines) < 4:
        return set()
    edge_counts: dict[str, int] = {}
    for lines in page_lines:
        if not lines:
            continue
        edges = {lines[0], lines[-1]}
        if len(lines) >= 2:
            edges.add(lines[1])
            edges.add(lines[-2])
        for edge in edges:
            if 5 <= len(edge) <= 180:
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
    threshold = max(3, len(page_lines) // 2)
    return {line for line, cnt in edge_counts.items() if cnt >= threshold}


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
    stem = Path(filename).stem
    current_heading = stem
    buf: list[str] = []
    buf_pages: list[int] = []
    has_body = False

    def _flush_pdf() -> None:
        nonlocal buf, buf_pages, has_body
        joined = "\n".join(buf).strip()
        pages_used = list(buf_pages)
        buf = []
        buf_pages = []
        has_body = False
        if not joined or not pages_used:
            return
        p_start, p_end = min(pages_used), max(pages_used)
        location = f"Trang {p_start}" if p_start == p_end else f"Trang {p_start}–{p_end}"
        sections.append(
            TempSection(
                location=location,
                heading=current_heading[:120],
                text=joined,
                is_table=False,
            )
        )

    cleaned_pages: list[tuple[int, list[str]]] = []
    for page in pages:
        cleaned = _sanitize_extracted_text(page.text or "").strip()
        if not cleaned or len(cleaned) < 15:
            empty_pages += 1
            continue
        raw_lines = [
            ln for ln in cleaned.splitlines()
            if ln and not _PAGE_NUMBER_LINE_RE.match(ln)
        ]
        cleaned_pages.append((page.page_number, raw_lines))

    running_noise = _detect_running_headers_footers([lines for _, lines in cleaned_pages])

    for page_num, raw_lines in cleaned_pages:
        filtered = [ln for ln in raw_lines if ln not in running_noise]
        logical_lines = _reflow_pdf_lines("\n".join(filtered))
        for line in logical_lines:
            if _is_top_heading(line):
                if has_body:
                    _flush_pdf()
                else:
                    buf = []
                    buf_pages = []
                current_heading = line
                buf.append(line)
                buf_pages.append(page_num)
            elif _is_sub_heading(line):
                if has_body and sum(len(x) for x in buf) >= 1400:
                    _flush_pdf()
                    current_heading = line
                elif not buf:
                    current_heading = line
                buf.append(line)
                buf_pages.append(page_num)
            else:
                buf.append(line)
                buf_pages.append(page_num)
                has_body = True
                if sum(len(x) for x in buf) >= 2200:
                    _flush_pdf()
    _flush_pdf()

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
