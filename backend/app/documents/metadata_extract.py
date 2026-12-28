"""Fast header metadata extraction from uploaded PDF/DOCX/DOC/TXT files (no OCR)."""

from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from ..effectivity.extract import _issuing_body_from_page, detect_dates
from ..vietnamese_nlp.unicode_norm import fold_text, unicode_nfc
from .convert import decode_text, detect_format, doc_paragraphs, docx_paragraphs
from .doc_types import (
    DOC_TYPE_VI_PREFIX,
    TYPE_HEADING_PATTERNS,
    doc_type_from_filename_stem,
    doc_type_from_number,
)
from .native_pdf import _OCR_RENDER_DPI, _PDFIUM_LOCK, _preprocess_scan_image
from .ocr import TesseractOcr, configured_ocr_engine

# "Số: 545/BC-VPUBND", "Số: 28 / BC - UBND", "Số: 79/2024/TT-BCA".
# Spaces around "/" and "-" are typing/PDF-extraction noise, not a different number.
_DOC_NUMBER_RE = re.compile(
    r"(?i)\bS[ốôo]\s*:?\s*"
    r"(\d{1,5}[a-z]?\s*/\s*"
    r"(?:\d{4}[a-z]?\s*/\s*)?"
    r"[A-ZĐÀ-Ỹ][0-9A-Za-zÀ-Ỹà-ỹĐđ]*"
    r"(?:\s*[&\-–—−]\s*[0-9A-Za-zÀ-Ỹà-ỹĐđ]+)*)"
)
_BARE_DOC_NUMBER_RE = re.compile(
    r"(?i)\b(\d{1,5}[a-z]?/(?:\d{4}/)?(?:TTLT|VBHN|UBTVQH|QH|NĐ|ND|NQ|TT|QĐ|QD|CT|VPCP|CV|BC|KH|TTr|TB|HD)"
    r"[0-9A-Za-zÀ-Ỹà-ỹĐđ&\-–—−]*)\b"
)
_FILENAME_TAIL_STOP = (
    r"(?:scan|signed|draft|copy|final|ban|hanh|quy|dinh|ve|viec|sua|doi|"
    r"bo|sung|huong|dan|thong|tu|nghi|quyet|luat|vbhn|hop|nhat|nam|ngay|bao|cao)"
    r"(?![A-Za-zÀ-ỹĐđ0-9])"
)
_FN_TYPE_CODES = r"(?:TTLT|VBHN|UBTVQH|QH\d*|NĐ|ND|NQ|TT|QĐ|QD|CT|PL|SL|VPCP|CV|BC|KH|TTr|TB|HD|BB)"
_FILENAME_YEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5}[a-z]?)[/\-_]((?:19|20)\d{2})[/\-_]"
    rf"({_FN_TYPE_CODES}(?:[\-_](?!{_FILENAME_TAIL_STOP}|(?:19|20)\d{{6}}\b|\d{{4,8}}\b)"
    r"[A-Za-zÀ-ỹĐđ0-9]+){0,3})"
)
_FILENAME_NOYEAR_NUM_RE = re.compile(
    r"(?i)(?:^|[^0-9])(\d{1,5})[/\-_](QĐ|QD|TT|NĐ|ND|NQ|CT|CV|VPCP|BC|KH|TTr|TB|HD|BB|SL)[\-_]"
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
_HEADING_STOP_RE = re.compile(
    r"^(?:căn\s+cứ|theo\s+đề\s+nghị|xét\s+đề\s+nghị|thực\s+hiện|thi\s+hành|"
    r"điều\s+1\b|chương\s+i\b|mục\s+1\b|phần\s+(?:i|thứ\s+nhất)\b|i\.\s+|kính\s+gửi)\b",
    re.IGNORECASE,
)
_BODY_ZONE_STOP_RE = re.compile(
    r"^(?:can\s+cu|theo\s+de\s+nghi|xet\s+de\s+nghi|thuc\s+hien|thi\s+hanh|"
    r"dieu\s+1\b|chuong\s+i\b|muc\s+1\b|phan\s+(?:i|thu\s+nhat)\b|i\.\s+|kinh\s+gui)\b",
    re.IGNORECASE,
)
_CITED_CONTEXT_RE = re.compile(
    r"\b(?:can\s+cu|thuc\s+hien|theo|sua\s+doi|bo\s+sung|thay\s+the|bai\s+bo|"
    r"huong\s+dan|thi\s+hanh|tong\s+ket|ket\s+qua|tinh\s+hinh|danh\s+gia|"
    r"trien\s+khai|ve\s+viec|v/v|kem\s+theo|quy\s+dinh\s+chi\s+tiet)\b",
    re.IGNORECASE,
)
_CITED_DOC_BEFORE_RE = re.compile(
    r"\b(?:nghi\s+dinh|thong\s+tu|quyet\s+dinh|luat|nghi\s+quyet|chi\s+thi|"
    r"cong\s+van|phap\s+lenh|bao\s+cao|ke\s+hoach|to\s+trinh)\b",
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
_TYPE_HEADING_MAP = TYPE_HEADING_PATTERNS
_DOC_TYPE_VI_PREFIX = DOC_TYPE_VI_PREFIX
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
_GENERIC_TOP_BODIES = frozenset({
    "Chính phủ",
    "Thủ tướng Chính phủ",
    "Quốc hội",
    "Ủy ban Thường vụ Quốc hội",
})
_HEADER_TYPE_BOUNDARY_RE = re.compile(
    r"^(?:VAN\s+BAN\s+HOP\s+NHAT|THONG\s+TU\s+LIEN\s+TICH|NGHI\s+QUYET|NGHI\s+DINH|"
    r"THONG\s+TU|QUYET\s+DINH|CHI\s+THI|PHAP\s+LENH|SAC\s+LENH|BO\s+LUAT|LUAT|CONG\s+VAN|"
    r"BAO\s+CAO|TO\s+TRINH|KE\s+HOACH|THONG\s+BAO|HUONG\s+DAN|BIEN\s+BAN|KET\s+LUAN|"
    r"CHUONG\s+TRINH|DE\s+AN)\b"
)
_TRAILING_TYPE_WORD_RE = re.compile(
    r"\s+(?:BÁO\s+CÁO|QUYẾT\s+ĐỊNH|NGHỊ\s+ĐỊNH|THÔNG\s+TƯ|NGHỊ\s+QUYẾT|CHỈ\s+THỊ|"
    r"CÔNG\s+VĂN|TỜ\s+TRÌNH|KẾ\s+HOẠCH|THÔNG\s+BÁO|HƯỚNG\s+DẪN|LUẬT)\s*$",
    re.IGNORECASE,
)
_FOLDED_DATE_VI_RE = re.compile(
    r"\bngay\s*(\d{1,2})\s*thang\s*(\d{1,2})\s*nam\s*((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_FOLDED_DATE_SLASH_RE = re.compile(
    r"\bngay\s+(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_FOLDED_ADOPTION_DATE_RE = re.compile(
    r"\bthong\s+qua\s+ngay\s+(\d{1,2})\s*(?:thang\s+(\d{1,2})\s+nam\s+|[/.\-]\s*(\d{1,2})\s*[/.\-]\s*)((?:19|20)\d{2})\b",
    re.IGNORECASE,
)


_HEADER_BREAK_RE = re.compile(
    r"[ \t]{2,}(?="
    r"CỘNG\s+HÒA\s+XÃ\s+HỘI|"
    r"Độc\s+lập\s*[-–—]\s*Tự\s+do|"
    r"Số\s*:|"
    r"[^\W\d_][^,\n]{0,40},\s*ngày\s+\d"
    r")",
    re.IGNORECASE,
)
_SECTION_START_RE = re.compile(
    r"^(?:\d{1,2}|[IVXLC]{1,6})[.)]\s+\S",
    re.IGNORECASE,
)
_MOTTO_LINE_RE = re.compile(
    r"^(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|Độc\s+lập\s*[-–—]\s*Tự\s+do|ĐỘC\s+LẬP\s*[-–—])\b",
    re.IGNORECASE,
)


def _split_admin_header(text: str) -> str:
    """Break a merged two-column header line into the lines the layout uses.

    Nghị định 30/2020/NĐ-CP puts the issuer and "Số:" on the left and the motto
    plus place-date on the right. PDF text often joins those cells onto one line.
    Short lines are left untouched.
    """

    out: list[str] = []
    for line in text.splitlines():
        if len(line) >= 70 and _HEADER_BREAK_RE.search(line):
            line = _HEADER_BREAK_RE.sub("\n", line)
        out.append(line)
    return "\n".join(out)


_VIETNAMESE_VOWELS = frozenset("aăâeêioôơuưy")
# Vietnamese onsets, longest first so "ngh"/"ng" win over "n".
_ONSET_CLUSTERS = (
    "ngh", "ng", "nh", "ch", "gh", "gi", "kh", "ph", "th", "tr", "qu",
    "b", "c", "d", "đ", "g", "h", "k", "l", "m", "n", "p", "q", "r", "s", "t", "v", "x",
)
# A Vietnamese syllable may end in at most one of these. "k" is included because it
# closes a syllable in loanwords and in ethnic-minority place names (Đắk Lắk, Sóc).
# This is a phonotactic inventory, not a word list: it says which sounds may end a
# syllable, never which words exist.
_CODA_CLUSTERS = ("ch", "ng", "nh", "c", "m", "n", "p", "t", "k")


def _syllable_parts(folded: str) -> tuple[str, str, str] | None:
    """Split an unaccented token into onset / vowel / coda when it reads as a syllable.

    ``None`` means the consonant sequence cannot be a Vietnamese syllable, which is
    exactly what an acronym is (UBND, BCA).  It is phonotactics, not a word list.
    """

    rest = folded
    onset = ""
    for candidate in _ONSET_CLUSTERS:
        if rest.startswith(candidate):
            onset = candidate
            rest = rest[len(candidate):]
            break
    at = 0
    while at < len(rest) and rest[at] in _VIETNAMESE_VOWELS:
        at += 1
    if at == 0:
        return None
    vowel, coda = rest[:at], rest[at:]
    if coda and coda not in _CODA_CLUSTERS:
        return None
    return onset, vowel, coda


def _is_abbreviation_token(word: str) -> bool:
    """True only for a real acronym (UBND, HĐND, BCA), which stays uppercase.

    A token is an acronym when it cannot be read as one Vietnamese syllable.  Length
    and missing diacritics are not evidence: "KINH" and "KHOA" are ordinary words that
    merely lost their marks, and uppercasing them produced "Phòng KINH Tế".
    """

    letters = "".join(char for char in word if char.isalpha())
    if not letters or len(letters) > 6:
        return False
    folded = fold_text(letters).casefold()
    return _syllable_parts(folded) is None


def _present_agency(block: str) -> str | None:
    """Present an all-caps agency name in normal Vietnamese administrative casing.

    Only two rules, neither of which needs a word list: a real acronym keeps its
    capitals, every other word is lowercase, and the name opens with a capital
    ("PHÒNG KINH TẾ" -> "Phòng kinh tế", "UBND XÃ CƯỜNG LỢI" -> "UBND xã cường lợi").
    """

    words = block.split()
    if not words:
        return None
    shown = [
        word.upper() if _is_abbreviation_token(word) else word.casefold()
        for word in words
    ]
    shown[0] = shown[0][:1].upper() + shown[0][1:]
    text = " ".join(shown).strip()
    return text or None


def _issuer_header_lines(first_page: str) -> list[str]:
    """Uppercase issuer lines above the document's own "Số:", in reading order.

    The header usually carries two stacked lines: the parent body ("UBND XÃ CƯỜNG LỢI")
    and the issuing unit ("PHÒNG KINH TẾ").  They are separate lines, so they are
    returned separately instead of being glued into one run of words.
    """

    lines = [
        _collapse_spaced_caps(re.sub(r"\s+", " ", raw).strip())
        for raw in first_page.splitlines()
    ]
    lines = [line for line in lines if line]
    number_at: int | None = None
    for index, line in enumerate(lines[:25]):
        if re.match(r"(?i)^s[ốôo]\s*:", _strip_ocr_edge_noise(line)):
            number_at = index
            break
    if number_at is None:
        return []
    block: list[str] = []
    for line in reversed(lines[max(0, number_at - 8):number_at]):
        cleaned = _strip_ocr_edge_noise(line)
        cleaned = re.sub(
            r"\s*(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|ĐỘC\s+LẬP\s*[-–—]|Độc\s+lập\s*[-–—]).*$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" -–—_:|")
        if not cleaned or _MOTTO_LINE_RE.match(cleaned):
            if block:
                break
            continue
        if _HEADER_TYPE_BOUNDARY_RE.match(fold_text(cleaned).upper()):
            if block:
                break
            continue
        if not _is_predominantly_upper(cleaned):
            if block:
                break
            continue
        block.append(cleaned)
    return list(reversed(block))


def _issuer_block_above_number(first_page: str) -> tuple[str, str] | None:
    """Return ``(issuing_unit, parent_body)`` read from the header above "Số:".

    The line nearest "Số:" is the unit that actually issued the document; anything
    above it is its parent body.  They stay separate so the result can read
    "Phòng Kinh tế, UBND xã Cường Lợi" instead of one glued run of words.
    """

    block = _issuer_header_lines(first_page)
    if not block:
        return None
    # Each header line is one body; joining them with a space would glue two names
    # together, so the parents keep their own separator.
    return block[-1], ", ".join(block[:-1]).strip()


def _soften_caps(line: str) -> str:
    letters = [char for char in line if char.isalpha()]
    if letters and sum(char.isupper() for char in letters) / len(letters) >= 0.8 and len(line) > 8:
        return line[:1].upper() + line[1:].lower()
    return line


def _is_header_dateline(line: str) -> bool:
    """Place + ngày/tháng/năm line, including a template whose day or month is still blank."""

    folded = fold_text(line)
    if len(line) > 90 or _BODY_ZONE_STOP_RE.match(folded):
        return False
    return bool(re.search(r"\bngay\b", folded) and re.search(r"\b(?:thang|nam)\b", folded))


def _is_motto_line(line: str) -> bool:
    folded = fold_text(line)
    return folded.startswith(("cong hoa", "doc lap"))


def _extract_subject_title(first_page: str, *, issuer: str | None) -> str | None:
    """Title block after the administrative header when it is not a legal type name.

    "BẢN TỔNG HỢP Ý KIẾN" plus its trích yếu is the document's title. The title
    starts after the "Số:" / dateline anchor, so a date later in the body cannot
    pull a table cell into the title. Numbered sections and "Kính gửi" / "Căn cứ"
    start the body.
    """

    issuer_folded = fold_text(issuer or "")
    lines = [
        _strip_ocr_edge_noise(_collapse_spaced_caps(re.sub(r"\s+", " ", raw).strip()))
        for raw in first_page.splitlines()
    ]
    lines = [line for line in lines if line]
    anchor = False
    parts: list[str] = []
    for line in lines[:40]:
        folded = fold_text(line)
        if not anchor:
            if re.match(r"^so\s*:", folded) or _is_header_dateline(line):
                anchor = True
            continue
        if (
            _BODY_ZONE_STOP_RE.match(folded)
            or _HEADING_STOP_RE.match(line)
            or _SECTION_START_RE.match(line)
        ):
            break
        if re.match(r"^so\s*:", folded) or _is_motto_line(line) or _is_header_dateline(line):
            continue
        if issuer_folded and folded and folded in issuer_folded:
            continue
        if _HEADER_TYPE_BOUNDARY_RE.match(folded.upper()) and not parts:
            return None
        parts.append(_soften_caps(line))
        if len(" ".join(parts)) > 280:
            break
    title = re.sub(r"\s+", " ", " ".join(parts)).strip(" .:-–")
    if len(title) < 12:
        return None
    return title[:500]


def _normalize_doc_number(raw: str) -> str:
    cleaned = re.sub(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]", "-", raw)
    cleaned = re.sub(r"\s*([/\-])\s*", r"\1", cleaned)
    return cleaned.strip(" .,;:")


def _doc_type_from_number(doc_number: str | None) -> str | None:
    return doc_type_from_number(doc_number)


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
        doc_type = doc_type_from_filename_stem(stem)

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
        r"(\d{1,5}[a-z]?/\d{4}/(?:TTLT|TT|QĐ|NĐ|NQ|CT|VBHN|BC|KH|TB))[\ufffe\uffff]\s*(?=[A-ZĐÀ-Ỹ])",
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
        # Use the same rendering and seal masking as ingestion. Lower preview
        # resolution can change digits in a scan even when the PDF is identical.
        scale = min(_OCR_RENDER_DPI / 72.0, 4000.0 / max(width, height, 1))
        bitmap = page.render(scale=scale, grayscale=False)
        try:
            pil_image = _preprocess_scan_image(bitmap.to_pil())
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


def _cmap_of(font: Any) -> dict[int, str]:
    cmap: dict[int, str] = {}
    to_unicode = font.get("/ToUnicode") if hasattr(font, "get") else None
    if to_unicode is None:
        return cmap
    data = to_unicode.get_object().get_data().decode("latin1", "replace")
    for block in re.finditer(r"beginbfrange(.*?)endbfrange", data, re.S):
        for match in re.finditer(
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block.group(1),
        ):
            lo, hi, dst = (int(match.group(i), 16) for i in (1, 2, 3))
            for offset, code in enumerate(range(lo, hi + 1)):
                cmap[code] = chr(dst + offset)
    for block in re.finditer(r"beginbfchar(.*?)endbfchar", data, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block.group(1)):
            cmap[int(src, 16)] = chr(int(dst, 16))
    return cmap


def _codes_to_text(codes: list[int], cmap: dict[int, str]) -> str:
    if not cmap or not any(code in cmap for code in codes):
        return ""
    return "".join(cmap.get(code, "") for code in codes).strip()


def _appearance_strings(obj: Any, seen: set[tuple[int, int]] | None = None) -> list[str]:
    """Text painted inside a widget appearance (the digits typed into a header blank)."""

    from pypdf.generic import IndirectObject

    if seen is None:
        seen = set()
    if isinstance(obj, IndirectObject):
        key = (obj.idnum, obj.generation)
        if key in seen:
            return []
        seen.add(key)
        obj = obj.get_object()
    found: list[str] = []
    data = b""
    if hasattr(obj, "get_data"):
        try:
            data = obj.get_data() or b""
        except Exception:
            data = b""
    fonts: list[Any] = []
    resources = obj.get("/Resources") if hasattr(obj, "get") else None
    if resources is not None:
        resources = resources.get_object()
        font_dict = resources.get("/Font")
        if font_dict is not None:
            fonts = [item.get_object() for item in font_dict.get_object().values()]
        xobjects = resources.get("/XObject")
        if xobjects is not None:
            for child in xobjects.get_object().values():
                found.extend(_appearance_strings(child, seen))
    cmap = _cmap_of(fonts[0]) if fonts else {}
    for match in re.finditer(rb"<([0-9A-Fa-f]+)>\s*Tj", data):
        raw_hex = match.group(1).decode()
        if len(raw_hex) % 2:
            continue
        payload = bytes.fromhex(raw_hex)
        codes = [int.from_bytes(payload[i:i + 2], "big") for i in range(0, len(payload), 2)]
        text = _codes_to_text(codes, cmap)
        if text:
            found.append(text)
    for match in re.finditer(rb"\(((?:\\.|[^)\\])*)\)\s*Tj", data):
        inner = match.group(1).replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
        if len(inner) >= 2 and inner[0] == 0:
            codes = [int.from_bytes(inner[i:i + 2], "big") for i in range(0, len(inner) - 1, 2)]
            text = _codes_to_text(codes, cmap)
        else:
            codes = list(inner)
            text = _codes_to_text(codes, cmap) or inner.decode("latin1", "replace").strip()
        if text:
            found.append(text)
    return found


def _header_digit_widgets(content: bytes) -> tuple[float, list[tuple[float, str]]]:
    """Digit strings painted in page-1 form widgets, with the page width.

    Vietnamese report templates leave "Số: ____/BC-…" and "ngày ____ tháng ____"
    blank in the page text and draw the typed digits in a widget appearance.
    Ordinary text extraction therefore sees only the blanks.
    """

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    if not reader.pages:
        return 600.0, []
    page = reader.pages[0]
    width = float(page.mediabox.width)
    height = float(page.mediabox.height)
    fills: list[tuple[float, str]] = []
    for annot in page.get("/Annots") or []:
        obj = annot.get_object()
        if str(obj.get("/Subtype")) != "/Widget":
            continue
        rect = obj.get("/Rect")
        if rect is None:
            continue
        x0, y0, _x1, y1 = (float(item) for item in rect)
        if y1 - y0 <= 0 or y0 > height * 0.95:
            continue
        appearance = obj.get("/AP")
        if appearance is None:
            continue
        normal = appearance.get_object().get("/N")
        if normal is None:
            continue
        digits = [item for item in _appearance_strings(normal) if re.fullmatch(r"\d{1,6}", item)]
        if digits:
            fills.append((x0, digits[0]))
    fills.sort(key=lambda item: item[0])
    return width, fills


def _fill_dateline_gaps(text: str, values: list[str]) -> str:
    """Put widget digits into a 'ngày ____ tháng ____ năm' template, left to right.

    The month or the day may already be printed; only the blank side is filled.
    ``re.IGNORECASE`` is not used: it fails to match Vietnamese letters such as ă.
    """

    remaining = list(values)

    def replace(match: re.Match[str]) -> str:
        day = match.group(2) or ""
        month = match.group(4) or ""
        if not day and remaining:
            day = remaining.pop(0)
        if not month and remaining:
            month = remaining.pop(0)
        return f"{match.group(1)} {day} {match.group(3)} {month} {match.group(5)}"

    return re.sub(
        r"(ngày|Ngày)(\s+\d{1,2})?\s+(tháng|Tháng)(\s+\d{1,2})?\s+(năm|Năm)",
        replace,
        text,
        count=1,
    )


def _splice_header_widgets(content: bytes, text: str) -> str:
    try:
        width, fills = _header_digit_widgets(content)
    except Exception:
        return text
    if not fills:
        return text
    split_at = width * 0.45
    numbers = [value for x, value in fills if x < split_at]
    dates = [value for x, value in fills if x >= split_at]
    head, rest = text[:4000], text[4000:]
    if numbers:
        first_number = numbers[0]

        def _insert_number(match: re.Match[str]) -> str:
            return f"{match.group(1)}{first_number} "

        head = re.sub(
            r"(?i)(s[ốôo]\s*:\s*)(?=/)",
            _insert_number,
            head,
            count=1,
        )
    if dates:
        head = _fill_dateline_gaps(head, dates)
    return head + rest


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
            if pages:
                pages[0] = _splice_header_widgets(content, pages[0])[:8000]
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


def _strip_ocr_edge_noise(line: str) -> str:
    return re.sub(r"^[|¦\[\]{}*•\-–—_=~`'\".,:;]+", "", line).strip()


def _header_zone_lines(first_page: str, *, stop_at_type_heading: bool = False) -> list[str]:
    """Return non-empty lines from the document header strictly above body/preamble cues."""
    out: list[str] = []
    heading_seen_at: int | None = None
    for raw_line in first_page[:3500].splitlines():
        collapsed = _collapse_spaced_caps(re.sub(r"\s+", " ", raw_line).strip())
        if not collapsed:
            continue
        cleaned_edge = _strip_ocr_edge_noise(collapsed)
        folded = fold_text(cleaned_edge)
        if _BODY_ZONE_STOP_RE.match(folded):
            break
        folded_upper = folded.upper()
        is_type_heading = bool(
            _is_predominantly_upper(cleaned_edge.split(":", 1)[0])
            and _HEADER_TYPE_BOUNDARY_RE.match(folded_upper)
            and not cleaned_edge.rstrip().endswith(":")
        )
        if is_type_heading:
            if stop_at_type_heading:
                break
            if heading_seen_at is None:
                heading_seen_at = len(out)
        out.append(collapsed)
        if heading_seen_at is not None and len(out) - heading_seen_at >= 6:
            break
        if len(out) >= 30:
            break
    return out


def _extract_header_doc_number(first_page: str) -> str | None:
    """Extract the document's own number strictly from header lines (never cited body docs)."""
    lines = _header_zone_lines(first_page)
    heading_passed = False
    after_heading_count = 0
    explicit_candidates: list[str] = []
    bare_candidates: list[str] = []
    for line in lines:
        cleaned = _strip_ocr_edge_noise(line)
        folded = fold_text(cleaned)
        folded_upper = folded.upper()
        is_heading = bool(
            _is_predominantly_upper(cleaned.split(":", 1)[0])
            and _HEADER_TYPE_BOUNDARY_RE.match(folded_upper)
            and not cleaned.rstrip().endswith(":")
        )
        if is_heading:
            heading_passed = True
            after_heading_count = 0
            continue
        if heading_passed:
            after_heading_count += 1
            # Below the doc-type heading, only accept a standalone "Số: ..." / "Luật số: ..."
            # line (used by Laws/Resolutions) within the first 3 lines; ignore subtitle citations.
            if after_heading_count > 3:
                break
            if not re.match(
                r"^(?:(?:luat|nghi\s+dinh|thong\s+tu|quyet\s+dinh|nghi\s+quyet|phap\s+lenh)\s+)?so\s*:",
                folded,
            ):
                continue

        for match in _DOC_NUMBER_RE.finditer(line):
            prefix_folded = fold_text(line[: match.start()]).strip()
            if _CITED_CONTEXT_RE.search(prefix_folded):
                continue
            # Reject prose citations ("Nghị định số 73/2024/NĐ-CP") without a header colon.
            if (
                prefix_folded
                and _CITED_DOC_BEFORE_RE.search(prefix_folded)
                and ":" not in line[match.start(): match.start() + 6]
            ):
                continue
            explicit_candidates.append(_normalize_doc_number(match.group(1)))

        if not _CITED_CONTEXT_RE.search(folded):
            for match in _BARE_DOC_NUMBER_RE.finditer(line):
                prefix_folded = fold_text(line[: match.start()]).strip()
                if prefix_folded and _CITED_DOC_BEFORE_RE.search(prefix_folded):
                    continue
                bare_candidates.append(_normalize_doc_number(match.group(1)))

    if explicit_candidates:
        return explicit_candidates[0]
    if bare_candidates:
        return bare_candidates[0]
    return None


def _extract_header_issuing_body(first_page: str) -> str | None:
    """Detect issuing body strictly from the uppercase agency header above the body/preamble."""
    header_lines: list[str] = []
    upper_header_lines: list[str] = []
    for raw_line in first_page.splitlines():
        collapsed = _collapse_spaced_caps(re.sub(r"\s+", " ", raw_line).strip())
        if not collapsed:
            continue
        cleaned_edge = _strip_ocr_edge_noise(collapsed)
        folded_upper = fold_text(cleaned_edge).upper()
        if _HEADING_STOP_RE.match(cleaned_edge) or re.match(
            r"^(?:xét\s+đề\s+nghị|v/v|về\s+việc)\b", cleaned_edge, re.IGNORECASE
        ):
            break
        if _HEADER_TYPE_BOUNDARY_RE.match(folded_upper) and header_lines:
            break
        line = re.sub(
            r"\s*(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|ĐỘC\s+LẬP\s*[-–—]|Số\s*:|"
            r"(?:Hà\s+Nội|TP\.|Thành\s+phố)[^,\n]{0,40},\s*ngày\s+\d).*$",
            "",
            cleaned_edge,
            flags=re.IGNORECASE,
        ).strip(" -–—_:|")
        line = _TRAILING_TYPE_WORD_RE.sub("", line).strip(" -–—_:|")
        if not line:
            continue
        if _HEADER_TYPE_BOUNDARY_RE.match(fold_text(line).upper()):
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
        raw_locality = _TRAILING_TYPE_WORD_RE.sub("", m_local.group(2)).strip()
        locality = re.sub(r"\s+", " ", raw_locality).title()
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
    # Unknown agency (for example "VĂN PHÒNG UBND TỈNH ..."): the uppercase header
    # above "Số:" names the issuer. The line nearest "Số:" is the issuing unit and
    # anything above it is its parent body, so they join as
    # "Phòng Kinh tế, UBND xã Cường Lợi" instead of one glued run of words.
    header = _issuer_block_above_number(first_page)
    if header:
        unit_raw, parent_raw = header
        unit = _present_agency(_TRAILING_TYPE_WORD_RE.sub("", unit_raw).strip())
        parent = _present_agency(_TRAILING_TYPE_WORD_RE.sub("", parent_raw).strip())
        if unit and parent and parent.casefold() not in unit.casefold():
            return f"{unit}, {parent}"
        if unit:
            return unit
        if parent:
            return parent
    if upper_header_lines:
        body = _issuing_body_from_page(first_page)
        if body:
            return _TRAILING_TYPE_WORD_RE.sub("", body).strip() or body
    return None


def _collapse_spaced_caps(line: str) -> str:
    """Collapse PDF spaced-out uppercase headings like 'N G H Ị  Đ Ị N H' -> 'NGHỊ ĐỊNH'."""
    if re.search(r"(?:^|\s)(?:[A-ZĐÀ-Ỹ]\s+){3,}[A-ZĐÀ-Ỹ](?:\s|$)", line):
        words = re.split(r"\s{2,}", line.strip())
        collapsed = [re.sub(r"\s+", "", w) if re.fullmatch(r"(?:[A-ZĐÀ-Ỹ]\s*)+", w) else w
                     for w in words]
        return " ".join(collapsed).strip()
    return line


def _extract_header_title(
    first_page: str, *, number_type: str | None = None
) -> tuple[str | None, str | None, str | None]:
    """Return ``(doc_type, title, body_label)`` from uppercase type heading lines."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in first_page.splitlines()]
    non_empty = [line for line in lines if line]
    for idx, line in enumerate(non_empty[:45]):
        collapsed = _strip_ocr_edge_noise(_collapse_spaced_caps(line))
        if not collapsed:
            continue
        folded = fold_text(collapsed)
        # Stop scanning for the document's own heading once the body/preamble starts.
        if _BODY_ZONE_STOP_RE.match(folded):
            break
        # Skip boilerplate lines ("Số: ...", enacting "QUYẾT ĐỊNH:").
        if re.match(r"^(?:so\s*:?)", folded) or collapsed.rstrip().endswith(":"):
            continue
        # Require uppercase/all-caps type keyword at start so prose doesn't false-match,
        # while tolerating minor OCR diacritic noise ("QUYÉT ĐỊNH", "QUYET DINH").
        lead_tokens = " ".join(collapsed.split()[:4])
        if not _is_predominantly_upper(lead_tokens):
            continue
        folded_upper = folded.upper().strip(" .:")
        if not _HEADER_TYPE_BOUNDARY_RE.match(folded_upper):
            continue
        for pattern, dtype, vi_prefix in _TYPE_HEADING_MAP:
            match = pattern.match(folded_upper)
            if match:
                inline_tail = ""
                if match.group(1):
                    # Preserve original casing/diacritics of inline remainder after type prefix.
                    prefix_words = len(vi_prefix.split())
                    raw_words = collapsed.split()
                    inline_tail = " ".join(raw_words[prefix_words:]).strip(" .:-–")
                    if (
                        inline_tail
                        and _is_predominantly_upper(inline_tail)
                        and len(inline_tail) > 3
                    ):
                        inline_tail = inline_tail[:1] + inline_tail[1:].lower()
                subtitle: list[str] = [inline_tail] if inline_tail else []
                for next_line in non_empty[idx + 1: idx + 8]:
                    if (
                        _HEADING_STOP_RE.match(next_line)
                        or _TITLE_EXTRA_STOP_RE.match(next_line)
                        or _SECTION_START_RE.match(next_line)
                    ):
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
                        # The trích yếu has already closed ("... năm 2025"). The next
                        # uppercase sentence is the body, not another title line.
                        if (
                            re.search(
                                r"(?:năm\s+\d{4}|20\d{2}\s*[-–—]\s*20\d{2})\s*$",
                                prev_joined,
                                re.I,
                            )
                            and re.match(r"^[A-ZĐÀ-Ỹ]", next_line)
                            and len(next_line) > 40
                            and not re.match(
                                r"^(?:Và|Của|Về|Cho|Trong|Theo|Để)\b", next_line,
                            )
                        ):
                            break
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
    # Official letters ("Công văn") use "V/v ..." without a "CÔNG VĂN" heading.
    # Avoid turning a Quyết định ("Về việc ...") into Công văn when OCR misses "QUYẾT ĐỊNH".
    has_kinh_gui = bool(re.search(r"\bkinh\s+gui\b", fold_text(first_page[:1800])))
    for line in non_empty[:25]:
        cleaned_line = _strip_ocr_edge_noise(line)
        if _BODY_ZONE_STOP_RE.match(fold_text(cleaned_line)):
            break
        m_vv = re.match(r"^(V/v|Về\s+việc)\s+(.{6,240})$", cleaned_line, re.IGNORECASE)
        if not m_vv:
            continue
        is_vv_abbrev = m_vv.group(1).lower().startswith("v/v")
        subject = m_vv.group(2).strip(" .:")
        if number_type and number_type != "official_letter" and not is_vv_abbrev:
            vi_label = _DOC_TYPE_VI_PREFIX.get(number_type, "Văn bản")
            return number_type, f"{vi_label} về việc {subject}"[:500], None
        if is_vv_abbrev or (has_kinh_gui and number_type in (None, "official_letter")):
            return "official_letter", f"Công văn về việc {subject}"[:500], None
    return None, None, None


def _parse_iso_date(year: int, month: int, day: int) -> str | None:
    if not (1945 <= year <= 2100):
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _extract_dateline_from_lines(lines: list[str]) -> str | None:
    """Extract an issue date from header datelines, never from cited legal documents."""
    place_candidates: list[str] = []
    plain_candidates: list[str] = []
    for line in lines:
        folded = fold_text(_strip_ocr_edge_noise(line))
        if not folded:
            continue
        if _CITED_CONTEXT_RE.search(folded):
            continue
        for pattern in (_FOLDED_DATE_VI_RE, _FOLDED_DATE_SLASH_RE):
            for match in pattern.finditer(folded):
                prefix = folded[: match.start()].strip()
                # Ignore dates belonging to a cited legal document on the same line.
                if _CITED_DOC_BEFORE_RE.search(prefix) or re.search(r"\bso\s+\d+/", prefix):
                    continue
                iso = _parse_iso_date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
                if not iso:
                    continue
                if prefix.endswith(","):
                    place_candidates.append(iso)
                elif len(folded) <= 90:
                    # A long trích yếu ("... trước ngày 31/12/2025") is not the dateline.
                    plain_candidates.append(iso)
    if place_candidates:
        return place_candidates[0]
    if plain_candidates:
        return plain_candidates[0]
    return None


def _extract_pub_date(pages: list[str], doc_type: str | None) -> str | None:
    if not pages:
        return None
    # A place-and-date line anywhere in the opening (left/right column order varies)
    # beats a year mentioned later in the trích yếu.
    opening = [line.strip() for line in pages[0].splitlines() if line.strip()][:20]
    place_date = _extract_dateline_from_lines([
        line for line in opening if "," in line and len(line) <= 120
    ])
    if place_date is not None:
        return place_date
    # Step 1: Strictly scan the page-1 header zone above the doc-type heading & body
    # so dates of referenced legal documents in subtitles/preambles are never stolen.
    header_above_heading = _header_zone_lines(pages[0], stop_at_type_heading=True)
    header_date = _extract_dateline_from_lines(header_above_heading)
    if header_date is not None:
        return header_date
    header_full = _header_zone_lines(pages[0], stop_at_type_heading=False)
    header_date = _extract_dateline_from_lines(header_full)
    if header_date is not None:
        return header_date

    # Step 2: Check last page adoption date ("thông qua ngày ...") or standalone signing dateline.
    tail_chunk = pages[-1][-2500:]
    tail_folded = fold_text(tail_chunk)
    m_adopt = _FOLDED_ADOPTION_DATE_RE.search(tail_folded)
    if m_adopt:
        month_s = m_adopt.group(2) or m_adopt.group(3)
        if month_s:
            iso = _parse_iso_date(int(m_adopt.group(4)), int(month_s), int(m_adopt.group(1)))
            if iso:
                return iso
    if len(pages) > 1:
        tail_date = _extract_dateline_from_lines(
            [line.strip() for line in tail_chunk.splitlines() if line.strip()]
        )
        if tail_date is not None:
            return tail_date

    # Step 3: Safe fallback to detect_dates on header-only text (+ last page if multi-page),
    # never feeding full page 1 body/preamble text.
    safe_pages = ["\n".join(header_full)]
    if len(pages) > 1:
        safe_pages.append(tail_chunk)
    detected = detect_dates(
        [],
        doc_type=doc_type or "decree",
        consolidated=(doc_type == "consolidated"),
        page_texts=safe_pages,
    )
    if detected.issue_date is not None:
        return detected.issue_date.isoformat()
    return None


def _issuing_body_from_suffix(doc_number: str | None) -> str | None:
    if not doc_number:
        return None
    for pattern, agency in _AGENCY_FROM_SUFFIX:
        if pattern.search(doc_number):
            return agency
    return None


_VI_ACCENT_CHAR_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
    r"ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ]"
)
_ATTACH_TITLE_START_RE = re.compile(
    r"^(?:PHẦN\s+[IVXLC0-9]+[.:]?\s+|PHỤ\s+LỤC(?:\s+[0-9A-ZIVX]+)?|DANH\s+MỤC\b|"
    r"NỘI\s+DUNG\b|BIỂU\s+MẪU\b|MẪU\s+(?:SỐ\s+)?[0-9A-ZĐ\-]+|QUY\s+CHUẨN\b|"
    r"NỘI\s+QUY\b|QUY\s+CHẾ\b|KẾ\s+HOẠCH\b|PHƯƠNG\s+ÁN\b|CHƯƠNG\s+TRÌNH\b|"
    r"HỢP\s+ĐỒNG\b|BIÊN\s+BẢN\b|BÁO\s+CÁO\b|ĐƠN\s+YÊU\s+CẦU\b|"
    r"ĐƠN\s+ĐỀ\s+NGHỊ\b|TỜ\s+KHAI\b)",
    re.IGNORECASE,
)
_ATTACH_STOP_RE = re.compile(
    r"^(?:Căn\s+cứ\b|Theo\s+|Xét\s+|Điều\s+\d|Chương\s+[IVX0-9]|"
    r"\(Ban\s+hành\s+kèm\s+theo|Ban\s+hành\s+kèm\s+theo|\(Kèm\s+theo|Kèm\s+theo|"
    r"National\s+Technical|HÀ\s+NỘI\s*[-–—]|I\.\s|II\.\s|A\.\s|B\.\s|1\.\s|"
    r"PHẦN\s+I\b|BỘ\s+TRƯỞNG|CHÍNH\s+PHỦ|THỦ\s+TƯỚNG|Kính\s+gửi|Nơi\s+nhận|"
    r"Họ\s+và\s+tên|Tên\s+cơ\s+quan|Ngày\s+\d|\(Ngày|STT\b|Số\s*:)",
    re.IGNORECASE,
)
_ATTACH_NOISE_RE = re.compile(
    r"\.{4,}|_{4,}|…{2,}|\b\d{1,4}/\d{4}/[A-ZĐ]{2,}|\b\d{1,2}/\d{1,2}/\d{4}\b|\bnK\b"
)
_ATTACH_TAIL_RE = re.compile(
    r"\s*(?:\((?:Ban\s+hành\s+)?[Kk]èm\s+theo\b.*|\(Ngày\b.*|National\s+[Tt]echnical\b.*|"
    r"HÀ\s+NỘI\s*[-–—]\s*\d{4}.*|STT\b.*)$",
    re.IGNORECASE,
)
_ATTACH_KEEP_UPPER = frozenset({
    "TTHC", "BCA", "BXD", "BTC", "BTP", "BQP", "TTg", "CP", "QH", "UBND", "HĐND",
    "QCVN", "TCVN", "PCCC", "CNCH", "CCCD", "CMND", "CSGT", "C06", "XNC", "VBHN",
    "QĐ", "NĐ", "TT", "NQ", "CT", "TP", "CNTT", "VN", "I", "II", "III", "IV", "V",
    "VI", "VII", "VIII", "IX", "X",
})


def _humanize_caps_line(text: str) -> str:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters or sum(1 for ch in letters if ch.isupper()) / len(letters) < 0.72:
        return text
    out: list[str] = []
    for idx, tok in enumerate(text.split(" ")):
        bare = tok.strip(".,;:()[]\"'“”-–—")
        if bare.upper() in _ATTACH_KEEP_UPPER or (
            re.fullmatch(r"[A-ZĐ0-9\-/]+", bare) and any(c.isdigit() for c in bare)
        ):
            out.append(tok)
        elif idx == 0:
            out.append(tok[:1].upper() + tok[1:].lower())
        else:
            out.append(tok.lower())
    result = " ".join(out)
    for proper in (
        "Bộ Công an", "Bộ Xây dựng", "Bộ Tư pháp", "Bộ Tài chính",
        "Chính phủ", "Thủ tướng Chính phủ", "Công an nhân dân", "Quốc gia", "Việt Nam",
    ):
        result = re.sub(re.escape(proper.lower()), proper, result, flags=re.IGNORECASE)
    return result


def extract_attachment_or_accented_title(first_page: str) -> str | None:
    """Extract an accented Vietnamese title from page 1 of appendices, TTHC lists, or QCVN."""
    if not first_page:
        return None
    lines = [
        re.sub(r"\s+", " ", unicode_nfc(ln)).strip()
        for ln in first_page.splitlines()
        if ln.strip()
    ][:45]
    for idx, line in enumerate(lines):
        if _BODY_ZONE_STOP_RE.match(fold_text(line)):
            break
        if _MOTTO_LINE_RE.match(line) or _ATTACH_NOISE_RE.search(line):
            continue
        if not _ATTACH_TITLE_START_RE.match(line):
            continue
        parts = [_humanize_caps_line(line)]
        for follower in lines[idx + 1 : idx + 6]:
            if (
                _ATTACH_STOP_RE.match(follower)
                or _BODY_ZONE_STOP_RE.match(fold_text(follower))
                or _ATTACH_NOISE_RE.search(follower)
                or _MOTTO_LINE_RE.match(follower)
            ):
                break
            if follower.startswith(("-", "—", "_")) or len(follower) > 180:
                break
            f_clean = _humanize_caps_line(follower)
            if (
                f_clean
                and f_clean[0].isupper()
                and f_clean.split()[0].strip(".,;:()").upper() not in _ATTACH_KEEP_UPPER
                and not f_clean.startswith(("Bộ ", "Chính phủ", "Thủ tướng", "Công an", "Việt Nam"))
                and not parts[-1].endswith((".", ":", ";"))
            ):
                f_clean = f_clean[0].lower() + f_clean[1:]
            parts.append(f_clean)
            if len(" ".join(parts)) >= 180:
                break
        merged = _ATTACH_TAIL_RE.sub("", re.sub(r"\s+", " ", " ".join(parts))).strip(" .:-–—")
        if _VI_ACCENT_CHAR_RE.search(merged) and 12 <= len(merged) <= 280:
            return merged
    return None


def normalize_doc_number_diacritics(doc_number: str | None) -> str | None:
    """Normalize ASCII filename codes '/QD-' / '/ND-' to standard Vietnamese '/QĐ-' / '/NĐ-'."""
    if not doc_number:
        return doc_number
    cleaned = doc_number.strip()
    updated = re.sub(r"/[Qq][Dd](?=-|$)", "/QĐ", cleaned)
    return re.sub(r"/[Nn][Dd](?=-|$)", "/NĐ", updated)


def extract_upload_metadata(filename: str | None, content: bytes) -> dict[str, Any]:
    """Extract editable document metadata from the first 1-2 pages or filename."""

    source_format, pages = _extract_preview_pages(filename, content)
    if pages:
        pages = [_split_admin_header(pages[0]), *pages[1:]]
    fn_num, fn_type, fn_title, fn_date = _guess_from_filename(filename)
    fn_num = normalize_doc_number_diacritics(fn_num)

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
    doc_number = normalize_doc_number_diacritics(
        _extract_header_doc_number(first_page) or fn_num
    )
    number_type = _doc_type_from_number(doc_number)

    heading_type, content_title, _ = _extract_header_title(first_page, number_type=number_type)
    # A type read off the file's own header or its số hiệu is confident. A filename
    # word ("luat" inside "tonghop ykien luat") is not, once the file has text.
    doc_type = heading_type or number_type
    if doc_type is None and fn_num and _doc_type_from_number(fn_num):
        doc_type = fn_type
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
    if not content_title:
        content_title = _extract_subject_title(first_page, issuer=header_body)
    if not content_title or not _VI_ACCENT_CHAR_RE.search(content_title):
        attach_title = extract_attachment_or_accented_title(first_page)
        if attach_title:
            content_title = attach_title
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
