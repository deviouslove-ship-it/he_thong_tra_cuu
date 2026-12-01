"""Fast header metadata extraction from uploaded PDF/DOCX/DOC/TXT files (no OCR)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from ..effectivity.extract import _issuing_body_from_page, detect_dates
from .convert import decode_text, detect_format, doc_paragraphs, docx_paragraphs
from .native_pdf import _PDFIUM_LOCK

_DOC_NUMBER_RE = re.compile(
    r"(?i)\bS[ốôo]\s*:?\s*"
    r"(\d{1,5}[a-z]?\s*/\s*(?:\d{4}\s*/\s*)?[A-ZĐ][0-9A-Za-zĐđ&\-–—−]*)\b"
)
_BARE_DOC_NUMBER_RE = re.compile(
    r"(?i)\b(\d{1,5}[a-z]?/(?:\d{4}/)?(?:TTLT|VBHN|UBTVQH|QH|NĐ|NQ|TT|QĐ|CT|VPCP|CV)"
    r"[0-9A-Za-zĐđ\-–—−]*)\b"
)
_FILENAME_YEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5}[a-z]?)[/\-_](\d{4})[/\-_]"
    r"([A-Za-zĐđ0-9]+(?:-(?!(?:scan|signed|draft|copy)\b)[A-Za-zĐđ0-9]+)*)"
)
_FILENAME_NOYEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5})[/\-_](QĐ|QD|TT|NĐ|ND|NQ|CT|CV|VPCP)-"
    r"([A-Za-zĐđ0-9]+(?:-(?!(?:scan|signed|draft|copy)\b)[A-Za-zĐđ0-9]+)*)"
)
_DATE_SLASH_RE = re.compile(
    r"ngày\s+(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})",
    re.IGNORECASE,
)
_DATE_VI_RE = re.compile(
    r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})",
    re.IGNORECASE,
)
_HEADING_STOP_RE = re.compile(
    r"^(?:căn\s+cứ|theo\s+đề\s+nghị|điều\s+1\b|chương\s+i\b|mục\s+1\b"
    r"|bộ\s+trưởng|chính\s+phủ|thủ\s+tướng|quốc\s+hội|ủy\s+ban|hội\s+đồng|kính\s+gửi)\b",
    re.IGNORECASE,
)
_TYPE_HEADING_MAP: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"^VĂN\s+BẢN\s+HỢP\s+NHẤT$"), "consolidated", "Văn bản hợp nhất"),
    (re.compile(r"^THÔNG\s+TƯ\s+LIÊN\s+TỊCH$"), "joint_circular", "Thông tư liên tịch"),
    (re.compile(r"^NGHỊ\s+QUYẾT$"), "resolution", "Nghị quyết"),
    (re.compile(r"^NGHỊ\s+ĐỊNH$"), "decree", "Nghị định"),
    (re.compile(r"^THÔNG\s+TƯ$"), "circular", "Thông tư"),
    (re.compile(r"^QUYẾT\s+ĐỊNH$"), "decision", "Quyết định"),
    (re.compile(r"^CHỈ\s+THỊ$"), "directive", "Chỉ thị"),
    (re.compile(r"^PHÁP\s+LỆNH$"), "ordinance", "Pháp lệnh"),
    (re.compile(r"^BỘ\s+LUẬT$"), "code", "Bộ luật"),
    (re.compile(r"^LUẬT$"), "law", "Luật"),
    (re.compile(r"^CÔNG\s+VĂN$"), "official_letter", "Công văn"),
)
_AGENCY_FROM_SUFFIX: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"/QH\d*$", re.IGNORECASE), "Quốc hội"),
    (re.compile(r"/UBTVQH\d*$", re.IGNORECASE), "Ủy ban Thường vụ Quốc hội"),
    (re.compile(r"-TTg$", re.IGNORECASE), "Thủ tướng Chính phủ"),
    (re.compile(r"-CP$", re.IGNORECASE), "Chính phủ"),
    (re.compile(r"-VPCP(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Văn phòng Chính phủ"),
    (re.compile(r"-BCA(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Công an"),
    (re.compile(r"-BTC(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Tài chính"),
    (re.compile(r"-BTP(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Tư pháp"),
    (re.compile(r"-BNV(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Nội vụ"),
    (re.compile(r"-BYT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Y tế"),
    (re.compile(r"-BQP(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Quốc phòng"),
    (re.compile(r"-BXD(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Xây dựng"),
    (re.compile(r"-BGTVT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Giao thông vận tải"),
    (re.compile(r"-BGD(?:ĐT|DT)(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Giáo dục và Đào tạo"),
    (re.compile(r"-BCT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Công Thương"),
    (re.compile(r"-BTNMT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Tài nguyên và Môi trường"),
    (re.compile(r"-BNNPTNT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE),
     "Bộ Nông nghiệp và Phát triển nông thôn"),
    (re.compile(r"-NHNN$", re.IGNORECASE), "Ngân hàng Nhà nước Việt Nam"),
)


def _normalize_doc_number(raw: str) -> str:
    cleaned = re.sub(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]", "-", raw)
    cleaned = re.sub(r"\s*([/\-])\s*", r"\1", cleaned)
    return cleaned.strip(" .,;:")


def _doc_type_from_number(doc_number: str | None) -> str | None:
    if not doc_number:
        return None
    upper = doc_number.upper()
    if "VBHN" in upper:
        return "consolidated"
    if "TTLT" in upper:
        return "joint_circular"
    if "/QH" in upper or "-QH" in upper:
        return "law"
    if "UBTVQH" in upper or "/PL" in upper:
        return "ordinance"
    if "/NQ" in upper or "-NQ" in upper:
        return "resolution"
    if "/NĐ" in upper or "/ND" in upper or "-NĐ" in upper:
        return "decree"
    if "/TT" in upper or "-TT" in upper:
        return "circular"
    if "/QĐ" in upper or "/QD" in upper or "-QĐ" in upper:
        return "decision"
    if "/CT" in upper or "-CT" in upper:
        return "directive"
    if "/VPCP" in upper or "/CV" in upper:
        return "official_letter"
    return None


def _guess_from_filename(filename: str | None) -> tuple[str | None, str | None, str | None]:
    if not filename:
        return None, None, None
    stem = Path(filename).stem.strip()
    doc_number: str | None = None
    m_year = _FILENAME_YEAR_NUM_RE.search(stem)
    if m_year:
        tail = re.sub(r"_+", "-", m_year.group(3)).upper()
        tail = re.sub(r"^ND(?=-|$)", "NĐ", tail)
        tail = re.sub(r"^QD(?=-|$)", "QĐ", tail)
        tail = re.sub(r"-HDND$", "-HĐND", tail)
        doc_number = f"{m_year.group(1)}/{m_year.group(2)}/{tail}"
    else:
        m_noyear = _FILENAME_NOYEAR_NUM_RE.search(stem)
        if m_noyear:
            code = m_noyear.group(2).upper().replace("QD", "QĐ").replace("ND", "NĐ")
            tail = re.sub(r"_+", "-", m_noyear.group(3)).upper()
            doc_number = f"{m_noyear.group(1)}/{code}-{tail}"

    doc_type = _doc_type_from_number(doc_number)
    if doc_type is None:
        folded = stem.lower()
        if "nghi-quyet" in folded or "nghi_quyet" in folded or "nq-" in folded:
            doc_type = "resolution"
        elif "nghi-dinh" in folded or "nghi_dinh" in folded:
            doc_type = "decree"
        elif "thong-tu-lien-tich" in folded:
            doc_type = "joint_circular"
        elif "thong-tu" in folded or "thong_tu" in folded:
            doc_type = "circular"
        elif "quyet-dinh" in folded or "quyet_dinh" in folded:
            doc_type = "decision"
        elif "chi-thi" in folded:
            doc_type = "directive"
        elif "bo-luat" in folded:
            doc_type = "code"
        elif "phap-lenh" in folded:
            doc_type = "ordinance"
        elif "luat" in folded:
            doc_type = "law"
        elif "cong-van" in folded:
            doc_type = "official_letter"

    cleaned_title = re.sub(r"[_\-]+", " ", stem).strip()
    return doc_number, doc_type, cleaned_title or None


def _extract_preview_pages(filename: str | None, content: bytes) -> tuple[str | None, list[str]]:
    if not content:
        return None, []
    try:
        source_format = detect_format(content, filename)
    except ValueError:
        return None, []
    try:
        if source_format == "pdf":
            pages: list[str] = []
            with _PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(content)
                try:
                    for idx in range(min(2, len(pdf))):
                        page = pdf[idx]
                        text_page = page.get_textpage()
                        try:
                            text = text_page.get_text_bounded() or ""
                        finally:
                            text_page.close()
                            page.close()
                        if text.strip():
                            pages.append(text[:8000])
                finally:
                    pdf.close()
            return source_format, pages
        if source_format == "txt":
            text = decode_text(content)[:8000]
            return source_format, [text] if text.strip() else []
        if source_format == "docx":
            paras = docx_paragraphs(content, [])
            text = "\n".join(p.text for p in paras if p.text.strip())[:8000]
            return source_format, [text] if text.strip() else []
        paras = doc_paragraphs(content)
        text = "\n".join(p.text for p in paras if p.text.strip())[:8000]
        return source_format, [text] if text.strip() else []
    except Exception:
        return source_format, []


def _extract_header_issuing_body(first_page: str) -> str | None:
    stripped_lines: list[str] = []
    for raw_line in first_page.splitlines():
        line = re.sub(
            r"\s*(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|ĐỘC\s+LẬP\s*[-–]|Số\s*:).*$",
            "",
            raw_line,
            flags=re.IGNORECASE,
        ).strip()
        if line:
            stripped_lines.append(line)
    body = _issuing_body_from_page("\n".join(stripped_lines))
    if body:
        return body
    return _issuing_body_from_page(first_page)


def _extract_header_title(first_page: str) -> tuple[str | None, str | None, str | None]:
    """Return ``(doc_type, title, body_label)`` from uppercase type heading lines."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in first_page.splitlines()]
    non_empty = [line for line in lines if line]
    for idx, line in enumerate(non_empty[:45]):
        upper = line.upper().strip(" .:")
        for pattern, dtype, vi_prefix in _TYPE_HEADING_MAP:
            if pattern.match(upper):
                subtitle: list[str] = []
                for next_line in non_empty[idx + 1: idx + 8]:
                    if _HEADING_STOP_RE.match(next_line):
                        break
                    if re.fullmatch(r"[_\-–—=\s]{3,}", next_line):
                        break
                    if re.match(r"^(?:Số|CỘNG HÒA|ĐỘC LẬP|Hà Nội,|TP\.|Thành phố)\b", next_line):
                        continue
                    subtitle.append(next_line)
                    if len(" ".join(subtitle)) > 260:
                        break
                joined_sub = re.sub(r"\s+", " ", " ".join(subtitle)).strip()
                if joined_sub:
                    lower_sub = joined_sub.lower()
                    title = (
                        joined_sub
                        if lower_sub.startswith(vi_prefix.lower())
                        else f"{vi_prefix} {joined_sub[0].lower()}{joined_sub[1:]}"
                        if len(joined_sub) > 1
                        else f"{vi_prefix} {joined_sub}"
                    )
                    return dtype, title[:500], None
                return dtype, None, None
    return None, None, None


def _extract_pub_date(pages: list[str], doc_type: str | None) -> str | None:
    if not pages:
        return None
    detected = detect_dates(
        [],
        doc_type=doc_type or "decree",
        consolidated=(doc_type == "consolidated"),
        page_texts=pages,
    )
    if detected.issue_date is not None:
        return detected.issue_date.isoformat()
    first = pages[0][:2500]
    for pattern in (_DATE_VI_RE, _DATE_SLASH_RE):
        match = pattern.search(first)
        if match:
            try:
                year = int(match.group(3))
                month = int(match.group(2))
                day = int(match.group(1))
                return date(year, month, day).isoformat()
            except ValueError:
                pass
    return None


def _issuing_body_from_suffix(doc_number: str | None) -> str | None:
    if not doc_number:
        return None
    for pattern, agency in _AGENCY_FROM_SUFFIX:
        if pattern.search(doc_number):
            return agency
    return None


def extract_upload_metadata(filename: str | None, content: bytes) -> dict[str, Any]:
    """Extract editable document metadata from the first 1-2 pages or filename."""

    source_format, pages = _extract_preview_pages(filename, content)
    fn_num, fn_type, fn_title = _guess_from_filename(filename)

    if not pages:
        return {
            "title": fn_title,
            "doc_type": fn_type,
            "document_number": fn_num,
            "issuing_body": _issuing_body_from_suffix(fn_num),
            "publication_date": None,
            "source_format": source_format,
            "detected_from": "filename" if (fn_num or fn_type or fn_title) else "none",
        }

    first_page = pages[0]
    num_match = _DOC_NUMBER_RE.search(first_page[:2000]) or _BARE_DOC_NUMBER_RE.search(
        first_page[:2000]
    )
    doc_number = _normalize_doc_number(num_match.group(1)) if num_match else fn_num

    heading_type, content_title, _ = _extract_header_title(first_page)
    doc_type = heading_type or _doc_type_from_number(doc_number) or fn_type
    issuing_body = _extract_header_issuing_body(first_page) or _issuing_body_from_suffix(doc_number)
    publication_date = _extract_pub_date(pages, doc_type)
    title = content_title or fn_title

    return {
        "title": title,
        "doc_type": doc_type,
        "document_number": doc_number,
        "issuing_body": issuing_body,
        "publication_date": publication_date,
        "source_format": source_format,
        "detected_from": "content",
    }
