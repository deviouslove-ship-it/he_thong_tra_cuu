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
from ..documents.isolated import extract_report_pdf
from ..documents.provenance import validate_pdf_bytes
from ..vietnamese_nlp.unicode_norm import fold_text, unicode_nfc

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
            or re.match(r'^[“"]?\d+(?:\.\d+)*[.)]\s+', ln) is not None
            or re.match(r"^Điều\s+\d+[a-zđ]?\.", ln) is not None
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


def _rows_to_markdown_table(
    rows: list[list[str]], *, keep_empty: bool = False,
) -> tuple[str, bool]:
    """Format rectangular cell rows into a compact Markdown table."""
    non_empty = [
        [_clean_cell(cell) for cell in row[:MAX_TABLE_COLS]]
        for row in rows
        if keep_empty or any(str(cell).strip() for cell in row[:MAX_TABLE_COLS])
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
_TABLE_COL_KEYWORDS: frozenset[str] = frozenset(
    {
        "stt", "tt", "chi tieu", "hang muc", "noi dung", "don vi", "dia phuong",
        "tinh", "thanh pho", "gia tri", "ket qua", "so luong", "so lieu", "ty le",
        "ty trong", "ghi chu", "nguon", "ke hoach", "thuc hien", "tien do",
        "quy mo", "nam", "ky", "thang", "quy", "muc", "diem", "danh gia",
    }
)


def _preserve_col_sanitize_line(raw: str) -> str:
    """Clean invisible/PUA characters while preserving multi-space column separators."""
    text = unicode_nfc(raw or "")
    text = _NONCHAR_HYPHEN_RE.sub("-", text)
    text = _INVISIBLE_CHARS_RE.sub("", text)
    text = _PUA_BULLET_LINE_RE.sub("- ", text)
    text = _PUA_INLINE_RE.sub(" ", text)
    return text.strip()


def _is_generic_col_header(cell: str) -> bool:
    folded = fold_text(cell).strip(" :.-")
    if not folded or len(folded) > 36:
        return False
    return folded in _TABLE_COL_KEYWORDS


def _split_aligned_columns(raw_line: str) -> list[str] | None:
    """Split a line into table cells using pipe or >=2 whitespace / tab runs."""
    if "|" in raw_line and raw_line.count("|") >= 2:
        cells = pipe_cells(raw_line)
        if 2 <= len(cells) <= MAX_TABLE_COLS and sum(1 for c in cells if c) >= 2:
            return cells
    parts = [p.strip() for p in re.split(r"\t+|\s{2,}", raw_line) if p.strip()]
    if 2 <= len(parts) <= 10:
        return parts
    return None


def _parse_header_tokens_from_single_line(line: str) -> list[str] | None:
    """Detect a compact single-line PDF table header like 'Chỉ tiêu Giá trị Nguồn'."""
    if len(line) > 95 or line.endswith((".", ";", "!", "?")):
        return None
    # Match known multi-word or single-word column headers greedily left-to-right.
    folded = fold_text(line)
    # PDF text can lose the gaps between columns. Use case transitions in
    # mixed-case headers and keep slash-separated phrases in the same cell.
    words = line.split()
    if (words and words[0][0].isupper() and any(c.islower() for c in line)
            and not any(c.isdigit() for c in line)):
        starts = [i for i, word in enumerate(words) if word[0].isupper()
                  and (not i or not words[i - 1].endswith("/"))]
        if (len(starts) == 3 and
                all(any(c.islower() for c in words[i]) for i in starts)):
            return [" ".join(words[i:j]) for i, j in zip(starts, [*starts[1:], len(words)])]
    # Sort longest keywords first so "chi tieu" wins over "chi".
    ordered_kws = sorted(_TABLE_COL_KEYWORDS, key=len, reverse=True)
    matches: list[tuple[int, int, str]] = []
    occupied: list[tuple[int, int]] = []
    for kw in ordered_kws:
        for m in re.finditer(rf"(?<![0-9a-z]){re.escape(kw)}(?![0-9a-z])", folded):
            s, e = m.start(), m.end()
            if any(not (e <= os_ or s >= oe) for os_, oe in occupied):
                continue
            occupied.append((s, e))
            matches.append((s, e, kw))
    if len(matches) < 2 or len(matches) > 6:
        return None
    matches.sort(key=lambda item: item[0])
    covered_chars = sum(e - s for s, e, _ in matches)
    non_space = len(re.sub(r"\s+", "", folded))
    if non_space == 0 or (covered_chars / max(1, len(folded))) < 0.62:
        return None
    # Slice the original Unicode line using approximate token positions.
    orig_words = line.split()
    cols: list[str] = []
    w_idx = 0
    for _, _, kw in matches:
        kw_len = len(kw.split())
        if w_idx + kw_len <= len(orig_words):
            cols.append(" ".join(orig_words[w_idx : w_idx + kw_len]))
            w_idx += kw_len
        else:
            cols.append(kw.title())
    return cols if len(cols) >= 2 else None


def _split_row_against_3col_header(line: str, col_count: int) -> list[str] | None:
    """Split a flattened PDF table row into [label, value, remainder] using numeric anchor."""
    if len(line) < 6 or len(line) > 220 or _is_top_heading(line) or _is_sub_heading(line):
        return None
    if _LIST_ITEM_RE.match(line):
        return None
    folded = fold_text(line)
    date_re = r"(?<!\d)\d{1,2}\s*[-–/]\s*\d{1,2}(?:\s*/\s*(?:19|20)?\d{2})?(?!\d)"
    date_re += r"|\b(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}\b"
    date_spans = [(dm.start(), dm.end()) for dm in re.finditer(date_re, folded)]

    def _inside_date(start: int, end: int) -> bool:
        return any(ds <= start and end <= de for ds, de in date_spans)

    candidates = [
        m
        for m in re.finditer(
            r"(?<![0-9a-z])"
            r"(?:(?:uoc|hon|tren|duoi|gan|khoang|tu|>|<|~)\s+)?"
            r"\d+(?:[.,]\d+)?(?:/\d+)?\s*"
            r"(?:%|diem\s*10|diem\s*thi|diem\s*phan\s*tram|diem|truong|thi\s*sinh|bai\s*thi|"
            r"bai|vu|nguoi|ty\s*dong|trieu\s*dong|nghin\s*ty\s*dong|dong|ha|km|mon)?",
            folded,
        )
        if m.start() >= 3 and not _inside_date(m.start(), m.end())
    ]
    if not candidates:
        return None

    # If two numeric tokens sit immediately adjacent (gap <= 2 chars), the first number
    # is part of the metric label (e.g. "Số điểm 10 | 272 điểm 10", "Quý 1 | 540 tỷ"),
    # so anchor the Value column on the second match.
    chosen = candidates[0]
    if len(candidates) >= 2:
        gap = folded[candidates[0].end() : candidates[1].start()]
        if len(gap.strip()) == 0 and len(gap) <= 2:
            chosen = candidates[1]

    prefix_words = folded[: chosen.start()].split()
    val_words = folded[chosen.start() : chosen.end()].split()
    orig_words = line.split()
    if not prefix_words or len(prefix_words) >= len(orig_words):
        return None
    label = " ".join(orig_words[: len(prefix_words)]).strip(" :-")
    val_end = min(len(orig_words), len(prefix_words) + len(val_words))
    val = " ".join(orig_words[len(prefix_words) : val_end]).strip()
    rest = " ".join(orig_words[val_end:]).strip()
    if not label or not val:
        return None
    if col_count == 2:
        return [label, f"{val} {rest}".strip() if rest else val]
    if col_count == 3:
        return [label, val, rest]
    cells = [label, val]
    if rest:
        cells.append(rest)
    while len(cells) < col_count:
        cells.append("")
    return cells[:col_count]


def _extract_pdf_page_segments(
    raw_lines: list[str],
) -> list[tuple[bool, list[str] | list[list[str]]]]:
    """Split a PDF page's raw lines into prose segments and recovered tabular blocks.

    Returns a list of ``(is_table, payload)`` where prose payload is ``list[str]``
    and table payload is ``list[list[str]]`` (header row + data rows).
    """
    segments: list[tuple[bool, list[str] | list[list[str]]]] = []
    prose_buf: list[str] = []

    def _flush_prose() -> None:
        if prose_buf:
            segments.append((False, list(prose_buf)))
            prose_buf.clear()

    idx = 0
    total = len(raw_lines)
    while idx < total:
        raw = raw_lines[idx]
        compact = re.sub(r"[ \t]+", " ", raw).strip()
        if not compact:
            prose_buf.append("")
            idx += 1
            continue

        # Pattern 1: Multi-space or pipe-delimited aligned columns (>=2 consecutive rows).
        cols0 = _split_aligned_columns(raw)
        if cols0 is not None and not compact.endswith("."):
            tbl_rows: list[list[str]] = [cols0]
            j = idx + 1
            while j < total:
                nxt = raw_lines[j]
                if not nxt.strip():
                    break
                nxt_cols = _split_aligned_columns(nxt)
                if nxt_cols is None or abs(len(nxt_cols) - len(cols0)) > 1:
                    break
                tbl_rows.append(nxt_cols)
                j += 1
            has_num_row = any(
                any(re.search(r"\d", cell) for cell in r) for r in tbl_rows[1:]
            )
            if len(tbl_rows) >= 2 and (has_num_row or raw.startswith("|")):
                _flush_prose()
                segments.append((True, tbl_rows))
                idx = j
                continue

        # Pattern 2: Stacked-cell table (2..5 consecutive short column-header lines).
        if _is_generic_col_header(compact) and not _is_top_heading(compact):
            hdr_cells: list[str] = [compact]
            j = idx + 1
            while j < total and len(hdr_cells) < 5:
                cand = re.sub(r"[ \t]+", " ", raw_lines[j]).strip()
                if not cand or not _is_generic_col_header(cand) or _is_top_heading(cand):
                    break
                hdr_cells.append(cand)
                j += 1
            k = len(hdr_cells)
            if k >= 2:
                # Collect k-tuples of cell lines until a heading/bullet/long prose sentence.
                data_cells: list[str] = []
                m_idx = j
                while m_idx < total:
                    cell_txt = re.sub(r"[ \t]+", " ", raw_lines[m_idx]).strip()
                    if (
                        not cell_txt
                        or _is_top_heading(cell_txt)
                        or _is_sub_heading(cell_txt)
                        or _LIST_ITEM_RE.match(cell_txt)
                        or len(cell_txt) > 140
                        or (cell_txt.endswith(".") and len(cell_txt) > 70)
                    ):
                        break
                    data_cells.append(cell_txt)
                    m_idx += 1
                row_count = len(data_cells) // k
                if row_count >= 1:
                    rows_out: list[list[str]] = [hdr_cells]
                    for r_i in range(row_count):
                        rows_out.append(data_cells[r_i * k : (r_i + 1) * k])
                    if any(any(re.search(r"\d", c) for c in r) for r in rows_out[1:]):
                        _flush_prose()
                        segments.append((True, rows_out))
                        idx = j + row_count * k
                        continue

        # Pattern 3: Compact single-line table header (e.g. "Chỉ tiêu Giá trị Nguồn")
        # followed by line-per-row entries.
        hdr_cols = _parse_header_tokens_from_single_line(compact)
        if hdr_cols is not None and not _is_top_heading(compact):
            parsed_rows: list[list[str]] = [hdr_cols]
            j = idx + 1
            while j < total:
                row_line = re.sub(r"[ \t]+", " ", raw_lines[j]).strip()
                if not row_line:
                    break
                split_row = _split_row_against_3col_header(row_line, len(hdr_cols))
                if split_row is None:
                    # A URL in the source column may wrap to a separate line.
                    if (len(parsed_rows) > 1 and len(hdr_cols) == 3
                            and parsed_rows[-1][-1].endswith("/")
                            and re.fullmatch(r"[\w.-]+\.[a-zA-Z]{2,}", row_line)):
                        parsed_rows[-1][-1] += " " + row_line
                        j += 1
                        continue
                    break
                parsed_rows.append(split_row)
                j += 1
            if len(parsed_rows) >= 2:
                _flush_prose()
                segments.append((True, parsed_rows))
                idx = j
                continue

        prose_buf.append(compact)
        idx += 1

    _flush_prose()
    return segments


def pipe_cells(line: str) -> list[str]:
    """Remove a single frame, preserving blank edge cells and quoted pipes."""
    body = line.strip().removeprefix("|").removesuffix("|")
    return [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", body)]


def _framed_segments(raw_lines: list[str]) -> list[tuple[bool, str]]:
    # Use only the reviewed node text. A second header starts a new table even
    # if a page break has disappeared during legal-tree segmentation.
    result: list[tuple[bool, str]] = []
    pending: list[str] = []
    i = 0
    while i < len(raw_lines):
        if not (raw_lines[i].startswith("|") and raw_lines[i].endswith("|")):
            pending.append(raw_lines[i])
            i += 1
            continue
        if pending:
            result.append((False, "\n".join(pending)))
            pending.clear()
        start = i
        rows: list[list[str]] = []
        while i < len(raw_lines) and raw_lines[i].startswith("|") and raw_lines[i].endswith("|"):
            if (rows and i+1 < len(raw_lines)
                    and re.fullmatch(r"\|(?: *--- *\|){2,}", raw_lines[i+1])):
                break
            row = pipe_cells(raw_lines[i])
            if len(rows) != 1 or not all(c == "---" for c in row):
                rows.append(row)
            i += 1
        if (2 <= len(rows) <= MAX_TABLE_ROWS and 2 <= len(rows[0]) <= MAX_TABLE_COLS
                and all(len(row) == len(rows[0]) for row in rows)
                and any(rows[0])):
            result.append((True, _rows_to_markdown_table(rows, keep_empty=True)[0]))
        else:
            result.append((False, "\n".join(raw_lines[start:i])))
    if pending:
        result.append((False, "\n".join(pending)))
    return result


def recover_node_table_segments(text: str) -> list[tuple[bool, str]]:
    """Read-only recovery of structured tables embedded in a system node's raw text.

    Never mutates stored ``document_nodes.text_original``; returns ``[(False, text)]``
    verbatim when no structured table is detected so ordinary legal clauses are untouched.
    """
    raw_text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if re.search(r"(?m)^\|.*\|[ \t]*\n\|.*\|[ \t]*$", raw_text):
        return _framed_segments([line.strip() for line in raw_text.splitlines()])
    raw_lines = [_preserve_col_sanitize_line(ln) for ln in raw_text.splitlines()]
    raw_lines = [
        ln
        for ln in raw_lines
        if ln and not _PAGE_NUMBER_LINE_RE.match(re.sub(r"[ \t]+", " ", ln))
    ]
    if not raw_lines:
        return [(False, text)]
    segments = _extract_pdf_page_segments(raw_lines)
    if not any(is_tbl for is_tbl, _ in segments):
        return [(False, text)]
    out: list[tuple[bool, str]] = []
    for is_tbl, payload in segments:
        if is_tbl:
            md_table, _ = _rows_to_markdown_table(payload)  # type: ignore[arg-type]
            if md_table:
                out.append((True, md_table))
        else:
            prose = "\n".join(
                _reflow_pdf_lines("\n".join(payload))  # type: ignore[arg-type]
            ).strip()
            if prose:
                out.append((False, prose))
    return out or [(False, text)]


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
    pages = extract_report_pdf(content, max_pages=MAX_PDF_PAGES)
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
        if page.extraction_method == "local_ocr":
            warnings.append(
                f"Trang {page.page_number} đọc bằng OCR. Đối chiếu số hiệu và số liệu với ảnh gốc."
            )
            info = page.ocr_diagnostics or {}
            if "OCR_DATE_UNREADABLE" in info.get("flags", []):
                warnings.extend(info.get("warnings", []))
        raw_text = (page.text or "").replace("\r\n", "\n").replace("\r", "\n")
        cleaned_lines = [
            _preserve_col_sanitize_line(ln) for ln in raw_text.splitlines()
        ]
        non_empty_len = sum(len(ln) for ln in cleaned_lines)
        if non_empty_len < 15:
            empty_pages += 1
            continue
        raw_lines = [
            ln
            for ln in cleaned_lines
            if ln and not _PAGE_NUMBER_LINE_RE.match(re.sub(r"[ \t]+", " ", ln))
        ]
        cleaned_pages.append((page.page_number, raw_lines))

    running_noise = _detect_running_headers_footers(
        [[re.sub(r"[ \t]+", " ", ln) for ln in lines] for _, lines in cleaned_pages]
    )
    pdf_table_idx = 0

    for page_num, raw_lines in cleaned_pages:
        filtered = [
            ln for ln in raw_lines if re.sub(r"[ \t]+", " ", ln) not in running_noise
        ]
        for is_tbl, payload in _extract_pdf_page_segments(filtered):
            if is_tbl:
                if has_body:
                    _flush_pdf()
                else:
                    buf = []
                    buf_pages = []
                md_table, truncated = _rows_to_markdown_table(payload)  # type: ignore[arg-type]
                if md_table:
                    pdf_table_idx += 1
                    if truncated:
                        warnings.append(
                            f"Bảng {pdf_table_idx} đã cắt ở {MAX_TABLE_ROWS} dòng đầu."
                        )
                    sections.append(
                        TempSection(
                            location=f"Trang {page_num} · Bảng {pdf_table_idx}",
                            heading=f"{current_heading[:90]} — Bảng {pdf_table_idx}",
                            text=md_table,
                            is_table=True,
                        )
                    )
                continue

            logical_lines = _reflow_pdf_lines("\n".join(payload))  # type: ignore[arg-type]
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
