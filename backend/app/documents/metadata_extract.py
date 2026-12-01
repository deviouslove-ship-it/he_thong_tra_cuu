"""Fast header metadata extraction from uploaded PDF/DOCX/DOC/TXT files (no OCR)."""

from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from ..effectivity.extract import _issuing_body_from_page, detect_dates
from ..vietnamese_nlp.unicode_norm import unicode_nfc
from .convert import decode_text, detect_format, doc_paragraphs, docx_paragraphs
from .native_pdf import _PDFIUM_LOCK
from .ocr import TesseractOcr, configured_ocr_engine

_DOC_NUMBER_RE = re.compile(
    r"(?i)\bS[ốôo]\s*:?\s*"
    r"(\d{1,5}[a-z]?\s*/\s*(?:\d{4}\s*/\s*)?[A-ZĐÀ-Ỹ][0-9A-Za-zÀ-Ỹà-ỹĐđ&\-–—−]*)\b"
)
_BARE_DOC_NUMBER_RE = re.compile(
    r"(?i)\b(\d{1,5}[a-z]?/(?:\d{4}/)?(?:TTLT|VBHN|UBTVQH|QH|NĐ|NQ|TT|QĐ|CT|VPCP|CV)"
    r"[0-9A-Za-zÀ-Ỹà-ỹĐđ&\-–—−]*)\b"
)
_FILENAME_TAIL_STOP = (
    r"(?:scan|signed|draft|copy|final|ban|hanh|quy|dinh|ve|viec|sua|doi|"
    r"bo|sung|huong|dan|thong|tu|nghi|quyet|luat|vbhn|hop|nhat|nam|ngay)"
    r"(?![A-Za-zÀ-ỹĐđ0-9])"
)
_FN_TYPE_CODES = r"(?:TTLT|VBHN|UBTVQH|QH\d*|NĐ|ND|NQ|TT|QĐ|QD|CT|PL|VPCP|CV)"
_FILENAME_YEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5}[a-z]?)[/\-_]((?:19|20)\d{2})[/\-_]"
    rf"({_FN_TYPE_CODES}(?:[\-_](?!{_FILENAME_TAIL_STOP}|(?:19|20)\d{{6}}\b|\d{{4,8}}\b)"
    r"[A-Za-zÀ-ỹĐđ0-9]+){0,3})"
)
_FILENAME_NOYEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5})[/\-_](QĐ|QD|TT|NĐ|ND|NQ|CT|CV|VPCP)[\-_]"
    rf"((?!{_FILENAME_TAIL_STOP}|\d{{4,8}}\b)[A-Za-zÀ-ỹĐđ0-9]+"
    rf"(?:[\-_](?!{_FILENAME_TAIL_STOP}|\d{{4,8}}\b)[A-Za-zÀ-ỹĐđ0-9]+){{0,2}})"
)
_FN_DATE_NGAY_RE = re.compile(
    r"(?i)(?:^|[^0-9A-Za-zÀ-ỹĐđ])ng[aà]y[_\-\s.]?(\d{1,2})[_\-\s.](\d{1,2})[_\-\s.]((?:19|20)\d{2})(?!\d)"
)
_FN_DATE_YMD_RE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[_\-.](\d{2})[_\-.](\d{2})(?!\d)"
)
_FN_DATE_DMY_RE = re.compile(
    r"(?<!\d)(\d{2})[_\-.](\d{2})[_\-.]((?:19|20)\d{2})(?!\d)"
)
_FN_DATE_COMPACT_RE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)"
)
_FN_LEADING_PREFIX_RE = re.compile(
    r"^\s*(?:(?:19|20)\d{2}[_\-.]\d{2}[_\-.]\d{2}|\d{2}[_\-.]\d{2}[_\-.](?:19|20)\d{2}"
    r"|(?:19|20)\d{6}|(?:stt|vb|doc|file|scan)?[_\-\s]*\d{1,4})[_\-\s.]+"
    r"(?=[A-Za-zÀ-ỹĐđ0-9])",
    re.IGNORECASE,
)
_DATE_SLASH_RE = re.compile(
    r"ngày\s*(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})",
    re.IGNORECASE,
)
_DATE_VI_RE = re.compile(
    r"ngày\s*(\d{1,2})\s+tháng\s*(\d{1,2})\s+năm\s*(\d{4})",
    re.IGNORECASE,
)
_HEADING_STOP_RE = re.compile(
    r"^(?:căn\s+cứ|theo\s+đề\s+nghị|xét\s+đề\s+nghị|thực\s+hiện|thi\s+hành|"
    r"điều\s+1\b|chương\s+i\b|mục\s+1\b|kính\s+gửi)\b",
    re.IGNORECASE,
)
_TITLE_EXTRA_STOP_RE = re.compile(
    r"^(?:bộ\s+trưởng|thủ\s+tướng|chính\s+phủ|quốc\s+hội|ủy\s+ban|hội\s+đồng|chủ\s+tịch|"
    r"quyết\s+định\s*:|nghị\s+quyết\s*:|"
    r"(?:thông\s+tư|nghị\s+định|quyết\s+định|luật|nghị\s+quyết|chỉ\s+thị|pháp\s+lệnh)\s+"
    r"(?:này|số\s+\d))\b",
    re.IGNORECASE,
)
_UPPER_ENACTING_BODY_RE = re.compile(
    r"^(?:BỘ\s+TRƯỞNG|CHÍNH\s+PHỦ|THỦ\s+TƯỚNG|QUỐC\s+HỘI|ỦY\s+BAN|HỘI\s+ĐỒNG)\b"
)
_TYPE_HEADING_MAP: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"^VĂN\s+BẢN\s+HỢP\s+NHẤT(?:\s+(.*))?$"), "consolidated", "Văn bản hợp nhất"),
    (re.compile(r"^THÔNG\s+TƯ\s+LIÊN\s+TỊCH(?:\s+(.*))?$"), "joint_circular", "Thông tư liên tịch"),
    (re.compile(r"^NGHỊ\s+QUYẾT(?:\s+(.*))?$"), "resolution", "Nghị quyết"),
    (re.compile(r"^NGHỊ\s+ĐỊNH(?:\s+(.*))?$"), "decree", "Nghị định"),
    (re.compile(r"^THÔNG\s+TƯ(?:\s+(.*))?$"), "circular", "Thông tư"),
    (re.compile(r"^QUYẾT\s+ĐỊNH(?:\s+(.*))?$"), "decision", "Quyết định"),
    (re.compile(r"^CHỈ\s+THỊ(?:\s+(.*))?$"), "directive", "Chỉ thị"),
    (re.compile(r"^PHÁP\s+LỆNH(?:\s+(.*))?$"), "ordinance", "Pháp lệnh"),
    (re.compile(r"^BỘ\s+LUẬT(?:\s+(.*))?$"), "code", "Bộ luật"),
    (re.compile(r"^LUẬT(?:\s+(.*))?$"), "law", "Luật"),
    (re.compile(r"^CÔNG\s+VĂN(?:\s+(.*))?$"), "official_letter", "Công văn"),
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
    (re.compile(r"-BKH(?:ĐT|DT|&ĐT)(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Kế hoạch và Đầu tư"),
    (re.compile(r"-BL(?:Đ|D)TBXH(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE),
     "Bộ Lao động - Thương binh và Xã hội"),
    (re.compile(r"-BCT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Công Thương"),
    (re.compile(r"-BTNMT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Tài nguyên và Môi trường"),
    (re.compile(r"-BNN(?:&)?PTNT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE),
     "Bộ Nông nghiệp và Phát triển nông thôn"),
    (re.compile(r"-BNNMT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Nông nghiệp và Môi trường"),
    (re.compile(r"-BTTTT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Thông tin và Truyền thông"),
    (re.compile(r"-BKHCN(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Khoa học và Công nghệ"),
    (re.compile(r"-BNG(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Ngoại giao"),
    (re.compile(r"-BVHTTDL(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Văn hóa, Thể thao và Du lịch"),
    (re.compile(r"-BDTTG(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Bộ Dân tộc và Tôn giáo"),
    (re.compile(r"-UBDT(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Ủy ban Dân tộc"),
    (re.compile(r"-TTCP(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Thanh tra Chính phủ"),
    (re.compile(r"-NHNN$", re.IGNORECASE), "Ngân hàng Nhà nước Việt Nam"),
    (re.compile(r"-UBND(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Ủy ban nhân dân"),
    (re.compile(r"-H(?:Đ|D)ND(?:-[A-ZĐ0-9]+)?$", re.IGNORECASE), "Hội đồng nhân dân"),
    (re.compile(r"-TANDTC$", re.IGNORECASE), "Tòa án nhân dân tối cao"),
    (re.compile(r"-VKSNDTC$", re.IGNORECASE), "Viện kiểm sát nhân dân tối cao"),
    (re.compile(r"-KTNN$", re.IGNORECASE), "Kiểm toán nhà nước"),
)
# Specific ministries, ministerial agencies and judicial/audit organs MUST be checked
# before generic top-level organs ("CHÍNH PHỦ", "THỦ TƯỚNG CHÍNH PHỦ", "QUỐC HỘI") so a
# ministry/agency header is never misclassified as Government/Prime Minister.
_SPECIFIC_UPPER_AGENCIES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bVĂN\s+PHÒNG\s+CHÍNH\s+PHỦ\b"), "Văn phòng Chính phủ"),
    (re.compile(r"\bTHANH\s+TRA\s+CHÍNH\s+PHỦ\b"), "Thanh tra Chính phủ"),
    (re.compile(r"\bNGÂN\s+HÀNG\s+NHÀ\s+NƯỚC(?:\s+VIỆT\s+NAM)?\b"), "Ngân hàng Nhà nước Việt Nam"),
    (re.compile(r"\bTÒA\s+ÁN\s+NHÂN\s+DÂN\s+TỐI\s+CAO\b"), "Tòa án nhân dân tối cao"),
    (re.compile(r"\bVIỆN\s+KIỂM\s+SÁT\s+NHÂN\s+DÂN\s+TỐI\s+CAO\b"),
     "Viện kiểm sát nhân dân tối cao"),
    (re.compile(r"\bKIỂM\s+TOÁN\s+NHÀ\s+NƯỚC\b"), "Kiểm toán nhà nước"),
    (re.compile(r"\bỦY\s+BAN\s+DÂN\s+TỘC\b"), "Ủy ban Dân tộc"),
    (re.compile(r"\bBỘ\s+CÔNG\s+AN\b"), "Bộ Công an"),
    (re.compile(r"\bBỘ\s+TÀI\s+CHÍNH\b"), "Bộ Tài chính"),
    (re.compile(r"\bBỘ\s+TƯ\s+PHÁP\b"), "Bộ Tư pháp"),
    (re.compile(r"\bBỘ\s+QUỐC\s+PHÒNG\b"), "Bộ Quốc phòng"),
    (re.compile(r"\bBỘ\s+NỘI\s+VỤ\b"), "Bộ Nội vụ"),
    (re.compile(r"\bBỘ\s+Y\s+TẾ\b"), "Bộ Y tế"),
    (re.compile(r"\bBỘ\s+XÂY\s+DỰNG\b"), "Bộ Xây dựng"),
    (re.compile(r"\bBỘ\s+GIAO\s+THÔNG\s+VẬN\s+TẢI\b"), "Bộ Giao thông vận tải"),
    (re.compile(r"\bBỘ\s+GIÁO\s+DỤC\s+VÀ\s+ĐÀO\s+TẠO\b"), "Bộ Giáo dục và Đào tạo"),
    (re.compile(r"\bBỘ\s+KẾ\s+HOẠCH\s+VÀ\s+ĐẦU\s+TƯ\b"), "Bộ Kế hoạch và Đầu tư"),
    (re.compile(r"\bBỘ\s+CÔNG\s+THƯƠNG\b"), "Bộ Công Thương"),
    (re.compile(r"\bBỘ\s+TÀI\s+NGUYÊN\s+VÀ\s+MÔI\s+TRƯỜNG\b"), "Bộ Tài nguyên và Môi trường"),
    (re.compile(r"\bBỘ\s+NÔNG\s+NGHIỆP\s+VÀ\s+PHÁT\s+TRIỂN\s+NÔNG\s+THÔN\b"),
     "Bộ Nông nghiệp và Phát triển nông thôn"),
    (re.compile(r"\bBỘ\s+NÔNG\s+NGHIỆP\s+VÀ\s+MÔI\s+TRƯỜNG\b"), "Bộ Nông nghiệp và Môi trường"),
    (re.compile(r"\bBỘ\s+THÔNG\s+TIN\s+VÀ\s+TRUYỀN\s+THÔNG\b"), "Bộ Thông tin và Truyền thông"),
    (re.compile(r"\bBỘ\s+KHOA\s+HỌC\s+VÀ\s+CÔNG\s+NGHỆ\b"), "Bộ Khoa học và Công nghệ"),
    (re.compile(r"\bBỘ\s+LAO\s+ĐỘNG\s*[-–—]?\s*THƯƠNG\s+BINH\s+VÀ\s+XÃ\s+HỘI\b"),
     "Bộ Lao động - Thương binh và Xã hội"),
    (re.compile(r"\bBỘ\s+NGOẠI\s+GIAO\b"), "Bộ Ngoại giao"),
    (re.compile(r"\bBỘ\s+VĂN\s+HÓA,?\s+THỂ\s+THAO\s+VÀ\s+DU\s+LỊCH\b"),
     "Bộ Văn hóa, Thể thao và Du lịch"),
    (re.compile(r"\bBỘ\s+DÂN\s+TỘC\s+VÀ\s+TÔN\s+GIÁO\b"), "Bộ Dân tộc và Tôn giáo"),
)
_TOP_LEVEL_UPPER_AGENCIES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bỦY\s+BAN\s+THƯỜNG\s+VỤ\s+QUỐC\s+HỘI\b"), "Ủy ban Thường vụ Quốc hội"),
    (re.compile(r"\bQUỐC\s+HỘI\b"), "Quốc hội"),
    (re.compile(r"\bTHỦ\s+TƯỚNG\s+CHÍNH\s+PHỦ\b"), "Thủ tướng Chính phủ"),
    (re.compile(r"\bCHÍNH\s+PHỦ\b"), "Chính phủ"),
)
_KNOWN_UPPER_AGENCIES: tuple[tuple[re.Pattern[str], str], ...] = (
    *_SPECIFIC_UPPER_AGENCIES,
    *_TOP_LEVEL_UPPER_AGENCIES,
)
_GENERIC_TOP_BODIES = frozenset({
    "Chính phủ",
    "Thủ tướng Chính phủ",
    "Quốc hội",
    "Ủy ban Thường vụ Quốc hội",
})
_HEADER_TYPE_BOUNDARY_RE = re.compile(
    r"^(?:VĂN\s+BẢN\s+HỢP\s+NHẤT|THÔNG\s+TƯ\s+LIÊN\s+TỊCH|NGHỊ\s+QUYẾT|NGHỊ\s+ĐỊNH|"
    r"THÔNG\s+TƯ|QUYẾT\s+ĐỊNH|CHỈ\s+THỊ|PHÁP\s+LỆNH|BỘ\s+LUẬT|LUẬT|CÔNG\s+VĂN)\b"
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


def _extract_date_from_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    stem = Path(filename).stem.strip()
    if not stem:
        return None
    candidates: list[tuple[int, int, int]] = []
    for m in _FN_DATE_NGAY_RE.finditer(stem):
        candidates.append((int(m.group(3)), int(m.group(2)), int(m.group(1))))
    for m in _FN_DATE_YMD_RE.finditer(stem):
        candidates.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _FN_DATE_DMY_RE.finditer(stem):
        candidates.append((int(m.group(3)), int(m.group(2)), int(m.group(1))))
    for m in _FN_DATE_COMPACT_RE.finditer(stem):
        candidates.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for year, month, day in candidates:
        if 1945 <= year <= 2100:
            try:
                return date(year, month, day).isoformat()
            except ValueError:
                continue
    return None


def _guess_from_filename(
    filename: str | None,
) -> tuple[str | None, str | None, str | None, str | None]:
    if not filename:
        return None, None, None, None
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

    fn_date = _extract_date_from_filename(filename)
    title_stem = stem
    for _ in range(3):
        stripped = _FN_LEADING_PREFIX_RE.sub("", title_stem, count=1).strip(" _-.")
        if not stripped or stripped == title_stem:
            break
        title_stem = stripped
    cleaned_title = re.sub(r"[_\-]+", " ", title_stem).strip() or re.sub(
        r"[_\-]+", " ", stem
    ).strip()
    return doc_number, doc_type, cleaned_title or None, fn_date


def _clean_preview_text(text: str) -> str:
    cleaned = unicode_nfc(text).replace("\u00a0", " ")
    # Restore PDFium soft-break U+FFFE hyphens inside document numbers.
    cleaned = re.sub(
        r"(\d{1,5}[a-z]?/\d{4}/(?:TTLT|TT|QĐ|NĐ|NQ|CT|VBHN))[\ufffe\uffff]\s*(?=[A-ZĐÀ-Ỹ])",
        r"\1-",
        cleaned,
    )
    cleaned = re.sub(r"[\ufffe\uffff]\s*\r?\n\s*", " ", cleaned)
    return re.sub(r"[\ufffe\uffff]", "", cleaned)


def _ocr_first_page_preview(pdf: Any) -> str:
    """Best-effort fast OCR of page 1 for scanned PDFs when local Tesseract is configured."""
    ocr = configured_ocr_engine()
    if ocr is None or len(pdf) == 0:
        return ""
    fast_ocr = TesseractOcr(
        executable=ocr.executable,
        languages=ocr.languages,
        timeout_seconds=min(ocr.timeout_seconds, 15),
        tessdata=ocr.tessdata,
    )
    page = pdf[0]
    try:
        width, height = page.get_size()
        longest = max(float(width), float(height), 1.0)
        scale = min(200.0 / 72.0, 2200.0 / longest)
        bitmap = page.render(scale=scale, grayscale=True)
        try:
            pil_image = bitmap.to_pil()
            buf = io.BytesIO()
            pil_image.save(buf, format="PNG")
            png_bytes = buf.getvalue()
        finally:
            bitmap.close()
    finally:
        page.close()
    try:
        return _clean_preview_text(fast_ocr.recognize_png(png_bytes) or "")
    except Exception:
        return ""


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
                    total_pages = len(pdf)
                    indices = list(range(min(2, total_pages)))
                    if total_pages > 2:
                        # Laws & NA Resolutions place their adoption date on the last page.
                        indices.append(total_pages - 1)
                    for idx in indices:
                        page = pdf[idx]
                        text_page = page.get_textpage()
                        try:
                            text = _clean_preview_text(text_page.get_text_bounded() or "")
                        finally:
                            text_page.close()
                            page.close()
                        if text.strip():
                            pages.append(text[:8000])
                    if not pages and total_pages > 0:
                        ocr_first = _ocr_first_page_preview(pdf)
                        if ocr_first.strip():
                            pages.append(ocr_first[:8000])
                finally:
                    pdf.close()
            return source_format, pages
        if source_format == "txt":
            full_text = _clean_preview_text(decode_text(content))
            if not full_text.strip():
                return source_format, []
            pages = [full_text[:8000]]
            if len(full_text) > 8000:
                pages.append(full_text[-2500:])
            return source_format, pages
        if source_format == "docx":
            paras = docx_paragraphs(content, [])
            full_text = _clean_preview_text("\n".join(p.text for p in paras if p.text.strip()))
            if not full_text.strip():
                return source_format, []
            pages = [full_text[:8000]]
            if len(full_text) > 8000:
                pages.append(full_text[-2500:])
            return source_format, pages
        paras = doc_paragraphs(content)
        full_text = _clean_preview_text("\n".join(p.text for p in paras if p.text.strip()))
        if not full_text.strip():
            return source_format, []
        pages = [full_text[:8000]]
        if len(full_text) > 8000:
            pages.append(full_text[-2500:])
        return source_format, pages
    except Exception:
        return source_format, []


def _is_predominantly_upper(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False
    upper_count = sum(1 for ch in letters if ch.isupper())
    return upper_count / len(letters) >= 0.75


def _extract_header_issuing_body(first_page: str) -> str | None:
    """Detect issuing body strictly from the uppercase agency header above the body/preamble."""
    header_lines: list[str] = []
    upper_header_lines: list[str] = []
    for raw_line in first_page.splitlines():
        collapsed = _collapse_spaced_caps(re.sub(r"\s+", " ", raw_line).strip())
        if not collapsed:
            continue
        if _HEADING_STOP_RE.match(collapsed) or re.match(
            r"^(?:xét\s+đề\s+nghị|v/v|về\s+việc)\b", collapsed, re.IGNORECASE
        ):
            break
        if _HEADER_TYPE_BOUNDARY_RE.match(collapsed) and header_lines:
            break
        line = re.sub(
            r"\s*(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|ĐỘC\s+LẬP\s*[-–—]|Số\s*:|"
            r"(?:Hà\s+Nội|TP\.|Thành\s+phố)[^,\n]{0,40},\s*ngày\s+\d).*$",
            "",
            collapsed,
            flags=re.IGNORECASE,
        ).strip(" -–—_:|")
        if not line:
            continue
        if _HEADER_TYPE_BOUNDARY_RE.match(line):
            break
        header_lines.append(line)
        if _is_predominantly_upper(line):
            upper_header_lines.append(line)
        if len(header_lines) >= 10:
            break

    # Match strictly on ALL-CAPS header lines first so lowercase preamble mentions
    # ("của Chính phủ") can never override the real issuing agency.
    scan_block = " ".join(upper_header_lines)
    top_upper = re.sub(r"\s+", " ", scan_block).upper()
    for pattern, canonical in _SPECIFIC_UPPER_AGENCIES:
        if pattern.search(top_upper):
            return canonical
    # Check multi-line UBND / HĐND header BEFORE generic Chính phủ / Thủ tướng.
    m_local = re.search(
        r"\b(ỦY\s+BAN\s+NHÂN\s+DÂN|HỘI\s+ĐỒNG\s+NHÂN\s+DÂN)\s+"
        r"((?:TỈNH|THÀNH\s+PHỐ|HUYỆN|QUẬN|THỊ\s+XÃ|XÃ|PHƯỜNG|THỊ\s+TRẤN)"
        r"(?:\s+[A-ZĐÀ-Ỹ]{2,}){1,5})\b",
        top_upper,
    )
    if m_local:
        body_kind = (
            "Ủy ban nhân dân" if m_local.group(1).startswith("ỦY") else "Hội đồng nhân dân"
        )
        locality = re.sub(r"\s+", " ", m_local.group(2)).title()
        locality = re.sub(
            r"^(Tỉnh|Thành Phố|Huyện|Quận|Thị Xã|Xã|Phường|Thị Trấn)\b",
            lambda m: m.group(1).lower(),
            locality,
        )
        return f"{body_kind} {locality}"
    # Check generic top-level organs ONLY in the uppercase header lines.
    for pattern, canonical in _TOP_LEVEL_UPPER_AGENCIES:
        if pattern.search(top_upper):
            return canonical
    if upper_header_lines:
        body = _issuing_body_from_page("\n".join(upper_header_lines))
        if body:
            return body
    return None


def _collapse_spaced_caps(line: str) -> str:
    """Collapse PDF spaced-out uppercase headings like 'N G H Ị  Đ Ị N H' -> 'NGHỊ ĐỊNH'."""
    if re.search(r"(?:^|\s)(?:[A-ZĐÀ-Ỹ]\s+){3,}[A-ZĐÀ-Ỹ](?:\s|$)", line):
        words = re.split(r"\s{2,}", line.strip())
        collapsed = [re.sub(r"\s+", "", w) if re.fullmatch(r"(?:[A-ZĐÀ-Ỹ]\s*)+", w) else w
                     for w in words]
        return " ".join(collapsed).strip()
    return line


def _extract_header_title(first_page: str) -> tuple[str | None, str | None, str | None]:
    """Return ``(doc_type, title, body_label)`` from uppercase type heading lines."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in first_page.splitlines()]
    non_empty = [line for line in lines if line]
    for idx, line in enumerate(non_empty[:45]):
        collapsed = _collapse_spaced_caps(line)
        upper = collapsed.upper().strip(" .:")
        # Skip boilerplate preamble lines ("Căn cứ Luật ...", "Thực hiện Nghị định ...").
        if re.match(r"^(?:căn\s+cứ|theo\s+đề\s+nghị|thực\s+hiện|số\s*:?)", collapsed, re.I):
            continue
        # Require uppercase/all-caps type keyword at start so prose doesn't false-match.
        if not re.match(
            r"^(?:VĂN\s+BẢN\s+HỢP\s+NHẤT|THÔNG\s+TƯ\s+LIÊN\s+TỊCH|NGHỊ\s+QUYẾT|NGHỊ\s+ĐỊNH|"
            r"THÔNG\s+TƯ|QUYẾT\s+ĐỊNH|CHỈ\s+THỊ|PHÁP\s+LỆNH|BỘ\s+LUẬT|LUẬT|CÔNG\s+VĂN)\b",
            collapsed,
        ):
            continue
        for pattern, dtype, vi_prefix in _TYPE_HEADING_MAP:
            match = pattern.match(upper)
            if match:
                inline_tail = ""
                if match.group(1):
                    # Preserve original casing of inline remainder after the type prefix.
                    prefix_len = len(vi_prefix)
                    inline_tail = collapsed[prefix_len:].strip(" .:-–")
                subtitle: list[str] = [inline_tail] if inline_tail else []
                for next_line in non_empty[idx + 1: idx + 8]:
                    if _HEADING_STOP_RE.match(next_line) or _TITLE_EXTRA_STOP_RE.match(next_line):
                        break
                    if (
                        next_line == next_line.upper()
                        and _UPPER_ENACTING_BODY_RE.match(next_line)
                    ):
                        break
                    if re.fullmatch(r"[_\-–—=\s]{3,}", next_line):
                        break
                    if re.match(r"^(?:Số|CỘNG HÒA|ĐỘC LẬP|Hà Nội,|TP\.|Thành phố)\b", next_line):
                        continue
                    if subtitle:
                        prev_joined = " ".join(subtitle)
                        # Stop before opening body/consolidated preamble paragraphs in DOCX/PDF.
                        has_preamble_cue = bool(
                            re.search(
                                r"\b(?:được\s+sửa\s+đổi|có\s+hiệu\s+lực)\b",
                                next_line,
                                re.I,
                            )
                        )
                        if (
                            prev_joined.rstrip().endswith((".", ";", ":"))
                            or next_line.rstrip().endswith((";", ":"))
                            or (
                                len(next_line) > 160
                                and (". " in next_line or "; " in next_line)
                            )
                            or len(prev_joined) + 1 + len(next_line) > 220
                            or has_preamble_cue
                        ):
                            break
                    elif next_line.rstrip().endswith(";"):
                        break
                    elif len(next_line) > 260 and ". " in next_line:
                        # Single overly long DOCX paragraph: take only the first clause/sentence.
                        next_line = next_line.split(". ", 1)[0].strip()
                    subtitle.append(next_line)
                    if len(" ".join(subtitle)) > 200:
                        break
                joined_sub = re.sub(r"\s+", " ", " ".join(subtitle)).strip()
                if joined_sub:
                    lower_sub = joined_sub.lower()
                    if joined_sub == joined_sub.upper() and len(joined_sub) > 4:
                        joined_sub = joined_sub[0] + joined_sub[1:].lower()
                    title = (
                        joined_sub
                        if lower_sub.startswith(vi_prefix.lower())
                        else f"{vi_prefix} {joined_sub[0].lower()}{joined_sub[1:]}"
                        if len(joined_sub) > 1
                        else f"{vi_prefix} {joined_sub}"
                    )
                    return dtype, title[:500], None
                return dtype, None, None
    # Official letters ("Công văn") often have "V/v ..." without a "CÔNG VĂN" heading.
    for line in non_empty[:25]:
        m_vv = re.match(r"^(?:V/v|Về\s+việc)\s+(.{6,240})$", line, re.IGNORECASE)
        if m_vv:
            return "official_letter", f"Công văn về việc {m_vv.group(1).strip(' .:')}"[:500], None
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
    # First check header of page 1, then adoption/signing block on the last page.
    candidates = [pages[0][:2500]]
    if len(pages) > 1:
        candidates.append(pages[-1][-2500:])
    for chunk in candidates:
        for pattern in (_DATE_VI_RE, _DATE_SLASH_RE):
            match = pattern.search(chunk)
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
    fn_num, fn_type, fn_title, fn_date = _guess_from_filename(filename)

    if not pages:
        return {
            "title": fn_title,
            "doc_type": fn_type,
            "document_number": fn_num,
            "issuing_body": _issuing_body_from_suffix(fn_num),
            "publication_date": fn_date,
            "source_format": source_format,
            "detected_from": (
                "filename" if (fn_num or fn_type or fn_title or fn_date) else "none"
            ),
        }

    first_page = pages[0]
    num_match = _DOC_NUMBER_RE.search(first_page[:2000]) or _BARE_DOC_NUMBER_RE.search(
        first_page[:2000]
    )
    doc_number = _normalize_doc_number(num_match.group(1)) if num_match else fn_num

    heading_type, content_title, _ = _extract_header_title(first_page)
    doc_type = heading_type or _doc_type_from_number(doc_number) or fn_type
    header_body = _extract_header_issuing_body(first_page)
    suffix_body = _issuing_body_from_suffix(doc_number)
    issuing_body: str | None
    if (
        suffix_body is not None
        and suffix_body not in _GENERIC_TOP_BODIES
        and (
            header_body is None
            or header_body in _GENERIC_TOP_BODIES
        )
    ):
        issuing_body = suffix_body
    else:
        issuing_body = header_body or suffix_body
    publication_date = _extract_pub_date(pages, doc_type) or fn_date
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
