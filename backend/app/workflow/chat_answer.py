"""Compose a chat answer from retrieved clauses: one entry per document, a short summary.

Everything written here comes from stored metadata (type, number, title, Điều headings),
the relevance tiers of ``storage/relevance.py`` and the content-group rules kept in the
database.  No model is called, no legal fact, number, date or effectivity is invented:
unknown values stay unknown.  Quotes are verbatim slices of ``text_original``.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal
from uuid import UUID

from ..analysis.signals import normalize_structural_key
from ..documents.doc_types import (
    DOC_TYPE_LABELS,
    requires_effectivity_warning,
)
from ..documents.doc_types import (
    TITLE_KEEP_WORDS as _TITLE_KEEP_WORDS,
)
from ..schemas import (
    AmendmentStatus,
    AnswerClause,
    AnswerDocument,
    AnswerTopic,
    ChatAnswer,
    DocumentRelation,
    EffectivityView,
    EvidenceRef,
    Excerpt,
    TextSpan,
)
from ..storage.query_intent import extract_query_intent
from ..storage.relevance import strip_distribution_footer
from ..storage.search import _quoted_phrase
from ..synthesis.evidence_check import EvidenceCheck
from ..synthesis.land_use import LandUseQuestion
from ..vietnamese_nlp.unicode_norm import canonical_document_number, fold_text

# Leading words of a stored title that only repeat the document type ("Thông Tư Quy định…").
_TITLE_KIND_WORDS = (
    "thong tu lien tich", "van ban hop nhat", "thong tu", "nghi dinh", "quyet dinh",
    "chi thi", "nghi quyet", "phap lenh", "sac lenh", "bo luat", "luat", "cong van",
    "ke hoach", "bao cao", "to trinh", "thong bao", "huong dan", "bien ban",
)
_ARTICLE_LABEL = re.compile(r"^\s*(Điều\s+\d+[a-zđ]?)\s*[.:]?\s*(.*)$", re.IGNORECASE | re.S)
_PART_SUFFIX = re.compile(r"\s*\((phần\s+\d+)\)\s*$", re.IGNORECASE)
_ARTICLE_IN_LABEL = re.compile(r"\bĐiều\s+(\d+[a-zđ]?)\b", re.IGNORECASE)
_FORM_RE = re.compile(r"\bMẫu\s+số\b.{0,80}?\(?\s*Ban\s+hành\s+kèm\s+theo", re.IGNORECASE | re.S)
_SPACED_FORM_HEADER_RE = re.compile(
    r"(?:^|\s)(?:[A-ZĐÀ-Ỹ]\s+){4,}[A-ZĐÀ-Ỹ](?:\s|$)"
)
_FORM_TITLE_RE = re.compile(
    r"^\s*(?:Mẫu\s+(?:số\s+)?[0-9A-Za-zĐđ\-]+|Đơn\s+đề\s+nghị|Tờ\s+khai|Giấy\s+đề\s+nghị|"
    r"Bản\s+kê\s+khai|Biên\s+bản|CỘNG\s+HÒA\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM)\b",
    re.IGNORECASE,
)
_FORM_FILL_BLANKS_RE = re.compile(r"\.{4,}|_{4,}|…{2,}")
_PREAMBLE_BOILERPLATE_RE = re.compile(
    r"^\s*(?:Căn\s+cứ\b|Nơi\s+nhận\s*:|CỘNG\s+HÒA\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM\b)",
    re.IGNORECASE,
)
_ENFORCEMENT_BOILERPLATE_RE = re.compile(
    r"chịu\s+trách\s+nhiệm\s+thi\s+hành\s+(?:Quyết\s+định|Thông\s+tư|Nghị\s+định|"
    r"Nghị\s+quyết|Chỉ\s+thị|Văn\s+bản)\s+này",
    re.IGNORECASE,
)
_DISTRIBUTION_MARKER_RE = re.compile(r"\bNơi\s+nhận\s*:", re.IGNORECASE)
_ASK_FORM_RE = re.compile(
    r"\b(?:biểu\s+mẫu|mẫu\s+số|mẫu\s+đơn|đơn\s+đề\s+nghị|tờ\s+khai|phụ\s+lục)\b",
    re.IGNORECASE,
)
_TITLE_RELATION = re.compile(
    r"\b(sửa đổi, bổ sung|sửa đổi|bổ sung|bãi bỏ|thay thế|hướng dẫn thi hành|hướng dẫn)\b"
    r"[^.;]{0,80}?\b((?:Thông tư liên tịch|Thông tư|Nghị định|Quyết định|Luật|Chỉ thị)"
    r"\s+số\s+(\d{1,4}/\d{4}/[0-9A-Za-zĐđ\-]+))",
    re.IGNORECASE,
)
_CONSOLIDATED_BASE = re.compile(
    r"\b((?:Thông tư liên tịch|Thông tư|Nghị định|Quyết định|Luật)\s+số\s+"
    r"(\d{1,4}/\d{4}/[0-9A-Za-zĐđ\-]+))",
    re.IGNORECASE,
)
_STATUS_TEXT = {
    AmendmentStatus.REPEALED: "đã bị bãi bỏ", AmendmentStatus.REPLACED: "đã bị thay thế",
    AmendmentStatus.SUSPENDED: "đang bị tạm ngưng hiệu lực",
    AmendmentStatus.NOT_YET_EFFECTIVE: "chưa có hiệu lực",
}
_ASK_FIGURE_RE = re.compile(
    r"\b(?:bao\s+nhiêu|mức\s+thu|mức\s+lương|tiền\s+lương|lương\s+(?:tối\s+thiểu|cơ\s+sở|vùng)|"
    r"mức\s+(?:xử\s+)?phạt|khung\s+(?:xử\s+)?phạt|(?:xử\s+)?phạt\s+tiền|"
    r"mức\s+phí|lệ\s+phí|phí|mức\s+đóng|mức\s+hưởng|mức\s+hỗ\s+trợ|mức\s+phụ\s+cấp|"
    r"mức\s+trợ\s+cấp|mức\s+tối\s+thiểu|mức\s+tối\s+đa|hạn\s+mức|định\s+mức|ngưỡng|"
    r"tỷ\s+lệ|thời\s+hạn|bao\s+lâu|giá\s+trị|tuổi\s+nghỉ\s+hưu|"
    r"tổng\s+số|số\s+lượng|số\s+(?:vụ|hồ\s+sơ|người|đơn\s+vị|lượt|trường\s+hợp|dự\s+án|"
    r"văn\s+bản|tỉnh|huyện|xã|cơ\s+sở|doanh\s+nghiệp|cán\s+bộ|công\s+chức|viên\s+chức)|"
    r"kinh\s+phí|ngân\s+sách|doanh\s+thu|chỉ\s+tiêu|tổng\s+cộng|mấy)\b",
    re.IGNORECASE,
)


def _phrase_coverage(
    text: str,
    phrases: Sequence[str],
    query_tokens: Sequence[str],
) -> tuple[int, int, list[str]]:
    """Domain-agnostic phrase/token coverage of ``text`` against the user's question."""
    folded_text = _folded_words(text)
    padded_text = f" {folded_text} " if folded_text else ""
    text_tokens = set(folded_text.split())
    matched_phrases = 0
    missing_phrases: list[str] = []
    seen_folded: set[str] = set()
    for raw_phrase in phrases:
        clean_phrase = " ".join((raw_phrase or "").split())
        folded_phrase = _folded_words(clean_phrase)
        if not folded_phrase or folded_phrase == "quy dinh gi" or folded_phrase in seen_folded:
            continue
        seen_folded.add(folded_phrase)
        if f" {folded_phrase} " in padded_text:
            matched_phrases += 1
        elif len(folded_phrase.split()) >= 2:
            missing_phrases.append(clean_phrase)
    matched_tokens = sum(1 for tok in query_tokens if tok in text_tokens)
    return matched_phrases, matched_tokens, missing_phrases
_FRAMEWORK_HEADING_RE = re.compile(
    r"\b(?:phạm\s+vi\s+điều\s+chỉnh|đối\s+tượng\s+áp\s+dụng|giải\s+thích\s+từ\s+ngữ|"
    r"hiệu\s+lực\s+thi\s+hành|tổ\s+chức\s+thực\s+hiện|trách\s+nhiệm\s+thi\s+hành|"
    r"điều\s+khoản\s+thi\s+hành)\b",
    re.IGNORECASE,
)
_REPEAL_LEAD_RE = re.compile(
    r"^\s*(?:\d+[a-z]?\.\s*|[a-zđ]\)\s*)?(?:bãi\s+bỏ|hết\s+hiệu\s+lực)\b",
    re.IGNORECASE,
)
_EFFECTIVITY_QUESTION_RE = re.compile(
    r"\b(?:hiệu\s+lực|bãi\s+bỏ|thay\s+thế|hết\s+hiệu\s+lực)\b",
    re.IGNORECASE,
)
_TERMINAL_STATUSES = frozenset({
    AmendmentStatus.REPEALED,
    AmendmentStatus.REPLACED,
    AmendmentStatus.SUSPENDED,
})
_ASK_OVERVIEW_RE = re.compile(
    r"\b(?:(?:sửa\s+đổi(?:,\s*|\s+và\s+|\s+)bổ\s+sung|sửa\s+đổi|bổ\s+sung|quy\s+định|nêu|gồm|"
    r"có)\s+(?:những\s+|các\s+)?(?:nội\s+dung|vấn\s+đề|điểm|điều)\s+gì|"
    r"(?:được\s+)?quy\s+định\s+(?:như\s+)?(?:thế\s+nào|ra\s+sao)|"
    r"quy\s+định\s+(?:những\s+)?gì|"
    r"nội\s+dung\s+(?:chính|cơ\s+bản|tóm\s+tắt|của))\b",
    re.IGNORECASE,
)
_ASK_AMENDMENT_RE = re.compile(
    r"\b(?:sửa\s+đổi(?:,\s*|\s+và\s+|\s+)bổ\s+sung|sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+đổi)"
    r"\s+(?:những\s+|các\s+)?(?:nội\s+dung|vấn\s+đề|điểm|điều)?\s*(?:gì|nào)\b",
    re.IGNORECASE,
)
_AMENDMENT_CLAUSE_RE = re.compile(
    r"\b(?:sửa\s+đổi(?:,\s*bổ\s+sung)?|bổ\s+sung|bãi\s+bỏ|thay\s+thế)\s+"
    r"(?:khoản|điểm|điều|chương|mục|một\s+số)\b",
    re.IGNORECASE,
)
_EXAMPLE_NOISE_RE = re.compile(r"^\s*Ví\s+dụ\s*\d*\s*[:.]", re.IGNORECASE)
_SECTION_LABEL = re.compile(
    r"^\s*((?:Mục|Phần|Phụ\s+lục)\s+[0-9IVXLCDM]+(?:\.[0-9]+)*)\s*[.:–—-]?\s*(.*)$",
    re.IGNORECASE | re.S,
)


def _folded_words(text: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", fold_text(text)).split())


def display_title(title: str) -> str:
    """Trích yếu without a leading, title-cased copy of the document type."""

    clean = " ".join((title or "").split())
    folded = _folded_words(clean)
    for kind in _TITLE_KIND_WORDS:
        if folded.startswith(kind + " "):
            words = len(kind.split())
            parts = clean.split(" ")
            rest = " ".join(parts[words:])
            # "Kế hoạch" is part of the title itself (a plan), not a copy of the type.
            if rest and rest[0].isupper() and kind not in _TITLE_KEEP_WORDS:
                return rest
            # Keep the type word but write it in sentence case ("Kế Hoạch" -> "Kế hoạch").
            head = " ".join(parts[:words])
            return head[:1].upper() + head[1:].lower() + (" " + rest if rest else "")
    return clean


def kind_label(document_number: str | None, title: str) -> str | None:
    if document_number and "vbhn" in fold_text(document_number):
        return "Văn bản hợp nhất"
    folded = _folded_words(display_title(title))
    if folded.startswith(("sua doi", "bo sung")):
        return "Văn bản sửa đổi, bổ sung"
    if folded.startswith("bai bo"):
        return "Văn bản bãi bỏ"
    return None


def title_relations(document_number: str | None, title: str) -> list[DocumentRelation]:
    """Relations the title itself states; shown as such, never as a verified relation."""

    found: list[DocumentRelation] = []
    clean = " ".join((title or "").split())
    if kind_label(document_number, clean) == "Văn bản hợp nhất":
        match = _CONSOLIDATED_BASE.search(clean)
        if match:
            found.append(DocumentRelation(
                kind="consolidates", label=f"Hợp nhất {match.group(1)}",
                target_number=match.group(2), verified=False, source="Theo trích yếu"))
        return found
    for match in _TITLE_RELATION.finditer(clean):
        verb = match.group(1).lower()
        found.append(DocumentRelation(
            kind="title", label=f"{verb[:1].upper()}{verb[1:]} {match.group(2)}",
            target_number=match.group(3), verified=False, source="Theo trích yếu"))
    return found[:3]


def split_label(label: str, heading: str | None, node_type: str | None,
                path: str | None) -> tuple[str, str | None]:
    """Short citation label and the Điều/Mục title it belongs to."""

    text = " ".join((label or "").split())
    part = _PART_SUFFIX.search(text)
    suffix = f" ({part.group(1)})" if part else ""
    if part:
        text = text[: part.start()]
    if text in {"paragraph", ""} or (node_type == "paragraph" and not text):
        first = (path or "").startswith("000001:")
        return ("Phần mở đầu" if first else "Đoạn không đánh số") + suffix, heading
    article = _ARTICLE_LABEL.match(text)
    if article and node_type in {"article", None}:
        title = article.group(2).strip()
        return article.group(1) + suffix, title or heading
    section = _SECTION_LABEL.match(text)
    if section and node_type in {"section", "heading", "part"}:
        title = section.group(2).strip()
        return section.group(1) + suffix, title or heading
    return text + suffix, heading


@dataclass(frozen=True)
class Rule:
    name: str
    sort_order: int
    phrase: str
    scope: str
    code: str = ""


# Content groups (migration 0013) that frame a document rather than regulate the matter:
# scope, definitions, entry into force.  Their articles are listed after substantive ones.
FRAMEWORK_GROUPS = frozenset({"pham_vi_doi_tuong", "giai_thich_tu_ngu", "hieu_luc_chuyen_tiep"})


def topics_of(rules: Sequence[Rule], heading: str | None, text: str) -> list[tuple[str, str]]:
    """(name, code) of the content groups whose phrase rules match, in group order."""

    folded_heading = f" {_folded_words((heading or '')[:200])} "
    folded_text = f" {_folded_words(text)} "
    names: dict[str, tuple[int, str]] = {}
    for rule in rules:
        needle = _folded_words(rule.phrase)
        haystack = folded_heading if rule.scope == "heading" else folded_text
        if needle and f" {needle} " in haystack:
            names[rule.name] = (rule.sort_order, rule.code)
    return [(name, code) for name, (_, code) in sorted(names.items(), key=lambda pair: pair[1])]


@dataclass
class Composition:
    documents: list[AnswerDocument] = field(default_factory=list)
    evidence: list[EvidenceRef] = field(default_factory=list)
    answer: ChatAnswer | None = None


def _effectivity(value: Any) -> EffectivityView | None:
    if value is None:
        return None
    return value if isinstance(value, EffectivityView) else EffectivityView.model_validate(value)


def _norm_key(text: str) -> str:
    body = re.sub(r"^\s*(?:\d+[.)]|[a-zđ][)])\s*", "", text or "")
    return " ".join(_folded_words(body).split())


def _short(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    cut = clean.rfind(" ", 0, limit)
    return clean[: cut if cut > limit * 0.6 else limit].rstrip(" ,;:") + "…"


# Patterns for dates, document numbers, and legal structural indices that must NOT be
# mistaken for a substantive figure (e.g. "01 tháng" inside "ngày 01 tháng 7 năm 2024").
_DATE_NOISE_RE = re.compile(
    r"(?:ngày\s+\d{1,2}\s+tháng\s+\d{1,2}(?:\s+năm\s+\d{4})?"
    r"|tháng\s+\d{1,2}\s+năm\s+\d{4}"
    r"|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"
    r"|\bnăm\s+\d{4}\b)",
    re.IGNORECASE,
)
_DOC_NUM_NOISE_RE = re.compile(
    r"\b\d{1,5}[a-zđ]?/\d{4}/[0-9A-Za-zĐđ\-]+\b",
    re.IGNORECASE,
)
_STRUCT_NOISE_RE = re.compile(
    r"\b(?:điều|khoản|điểm|mục|chương|phần)\s+\d+[a-zđ]?\b",
    re.IGNORECASE,
)

# A figure worth quoting: strong figures (thousands-separated amounts like "2.340.000 đồng/tháng",
# decimals like "12,5%", monetary/percent units) take priority over report counts ("35 hồ sơ")
# and plain durations ("10 ngày").
_STRONG_FIGURE = re.compile(
    r"\d{1,3}(?:[.,]\d{3})+(?:\s*(?:đồng(?:\s*/\s*(?:tháng|giờ|ngày|năm|lần))?|triệu|tỷ|nghìn|ngàn|vnđ|vnd|đ\b))?"
    r"|\d+,\d+(?:\s*(?:%|đồng(?:\s*/\s*(?:tháng|giờ|ngày|năm|lần))?|triệu|tỷ|lần|tháng|năm|ngày|giờ|km|m2|ha|kg))?"
    r"|\d+(?:\.\d+)?\s*%"
    r"|\d+\s*(?:đồng(?:\s*/\s*(?:tháng|giờ|ngày|năm|lần))?|triệu(?:\s+đồng)?|tỷ(?:\s+đồng)?|nghìn(?:\s+đồng)?|ngàn(?:\s+đồng)?|vnđ|vnd)\b",
    re.IGNORECASE,
)
_REPORT_COUNT_FIGURE = re.compile(
    r"\d+(?:[.,]\d+)*\s*(?:hồ\s+sơ|vụ(?:\s+việc)?|người|cán\s+bộ|công\s+chức|viên\s+chức|"
    r"lao\s+động|học\s+sinh|sinh\s+viên|bệnh\s+nhân|đơn\s+vị|cơ\s+quan|tổ\s+chức|"
    r"doanh\s+nghiệp|hộ(?:\s+gia\s+đình)?|dự\s+án|công\s+trình|văn\s+bản|lượt|cuộc|đợt|"
    r"tỉnh|thành\s+phố|huyện|quận|xã|phường|cơ\s+sở|trường\s+hợp|kiến\s+nghị|"
    r"khiếu\s+nại|tố\s+cáo|mẫu|bộ|bản|tờ|tài\s+khoản|giao\s+dịch|phương\s+tiện|"
    r"đối\s+tượng|nhóm|đoàn|trường|lớp|phòng|giường)\b",
    re.IGNORECASE,
)
_DURATION_FIGURE = re.compile(
    r"\d+\s*(?:ngày|tháng|năm|giờ|tuần|lần|km|m2|ha|kg)\b",
    re.IGNORECASE,
)
_QUESTION_STOP_TOKENS = frozenset({
    "bao", "nhieu", "may", "la", "gi", "nao", "co", "cua", "trong", "theo", "ve", "va",
    "cac", "nhung", "mot", "tai", "tu", "den", "cho", "voi", "khi", "duoc", "phai", "khong",
    "hien", "nay", "dang", "ap", "dung", "quy", "dinh", "van", "ban", "cao", "muc",
    "tong", "so", "luong", "ty", "le", "gia", "tri", "thoi", "han",
})


def _query_focus_tokens(question: str = "", phrases: Sequence[str] = ()) -> tuple[str, ...]:
    raw = " ".join([question, *phrases]).strip()
    if not raw:
        return ()
    tokens: list[str] = []
    for tok in re.findall(r"[0-9a-z]+", fold_text(raw)):
        if len(tok) < 2 or tok in _QUESTION_STOP_TOKENS or tok.isdigit():
            continue
        if tok not in tokens:
            tokens.append(tok)
    return tuple(tokens)


def _mask_non_figures(text: str) -> str:
    """Replace dates, doc numbers, and structural labels with same-length spaces."""
    masked = text
    for pattern in (_DATE_NOISE_RE, _DOC_NUM_NOISE_RE, _STRUCT_NOISE_RE):
        masked = pattern.sub(lambda m: " " * (m.end() - m.start()), masked)
    return masked


_Q_UNIT_PERCENT_RE = re.compile(r"%|phần\s+trăm", re.IGNORECASE)
_Q_UNIT_MONEY_RE = re.compile(r"\b(?:đồng|vnđ|vnd|triệu|tỷ|tiền)\b", re.IGNORECASE)
_Q_UNIT_TIME_RE = re.compile(r"\b(?:ngày|tháng|năm|giờ|tuần|bao\s+lâu)\b", re.IGNORECASE)
_M_UNIT_MONEY_RE = re.compile(r"đồng|vnđ|vnd|triệu|tỷ|nghìn|ngàn|đ\b", re.IGNORECASE)
_M_UNIT_TIME_RE = re.compile(r"\b(?:ngày|tháng|năm|giờ|tuần)\b", re.IGNORECASE)


def _asked_unit_family(question: str) -> str | None:
    if not question:
        return None
    if _Q_UNIT_PERCENT_RE.search(question):
        return "percent"
    if _Q_UNIT_MONEY_RE.search(question):
        return "money"
    if _Q_UNIT_TIME_RE.search(question):
        return "time"
    return None


def _match_unit_bonus(match_text: str, unit_family: str | None) -> int:
    if not unit_family:
        return 0
    if unit_family == "percent" and "%" in match_text:
        return 2
    if unit_family == "money" and _M_UNIT_MONEY_RE.search(match_text):
        return 2
    if unit_family == "time" and _M_UNIT_TIME_RE.search(match_text):
        return 2
    return 0


def _find_figure_scored(
    text: str, *, query_tokens: Sequence[str] = (), unit_family: str | None = None
) -> tuple[re.Match[str] | None, int, int]:
    """Return ``(match, type_rank, query_proximity)`` for the best substantive figure."""
    masked = _mask_non_figures(text)
    candidates: list[tuple[re.Match[str], int]] = []
    for pattern, rank in (
        (_STRONG_FIGURE, 2),
        (_REPORT_COUNT_FIGURE, 1),
        (_DURATION_FIGURE, 0),
    ):
        for match in pattern.finditer(masked):
            overlapped = False
            for idx, (existing, ex_rank) in enumerate(candidates):
                if match.start() < existing.end() and match.end() > existing.start():
                    if rank > ex_rank or (
                        rank == ex_rank
                        and (match.end() - match.start()) > (existing.end() - existing.start())
                    ):
                        candidates[idx] = (match, rank)
                    overlapped = True
                    break
            if not overlapped:
                candidates.append((match, rank))
    if not candidates:
        return None, -1, 0
    if not query_tokens and not unit_family:
        best_match, best_rank = max(candidates, key=lambda pair: (pair[1], -pair[0].start()))
        return best_match, best_rank, 0
    best_tuple: tuple[int, int, int, int] | None = None
    best_result: tuple[re.Match[str], int, int] | None = None
    for match, rank in candidates:
        near_slice = fold_text(text[max(0, match.start() - 60): min(len(text), match.end() + 45)])
        wide_slice = fold_text(text[max(0, match.start() - 140): min(len(text), match.end() + 90)])
        near_tokens = set(re.findall(r"[0-9a-z]+", near_slice))
        wide_tokens = set(re.findall(r"[0-9a-z]+", wide_slice))
        proximity = sum(
            2 if tok in near_tokens else (1 if tok in wide_tokens else 0)
            for tok in query_tokens
        )
        unit_bonus = _match_unit_bonus(match.group(0), unit_family)
        score = (proximity + unit_bonus, unit_bonus, rank, -match.start())
        if best_tuple is None or score > best_tuple:
            best_tuple = score
            best_result = (match, rank, proximity)
    assert best_result is not None
    return best_result


def _find_figure(
    text: str, *, query_tokens: Sequence[str] = (), unit_family: str | None = None
) -> re.Match[str] | None:
    """Return the best substantive figure match (query-relevant, then strong > count > duration)."""
    match, _, _ = _find_figure_scored(text, query_tokens=query_tokens, unit_family=unit_family)
    return match


def _has_strong_figure(text: str) -> bool:
    return bool(_STRONG_FIGURE.search(_mask_non_figures(text)))


def _has_figure(text: str) -> bool:
    return _find_figure(text) is not None


def _quote_with_figure(
    text: str, limit: int, *, question: str = "", phrases: Sequence[str] = ()
) -> str:
    """The slice of ``text`` that carries the asked figure, not just its first ``limit`` chars.

    N21: "Căn cứ nêu: …" stopped at the first 240 characters, which in a wage clause ends
    at "… như sau:" and drops "Vùng I: 5.700.000 đồng".  The window moves to the figure
    closest to the question's focus tokens (ignoring calendar dates like "01 tháng 7 năm 2024");
    a clause without a figure is quoted from its beginning as before.
    """

    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    q_tokens = _query_focus_tokens(question, phrases)
    found = _find_figure(
        clean, query_tokens=q_tokens, unit_family=_asked_unit_family(question)
    )
    if found is None:
        return _short(clean, limit)
    # Keep ~1/3 context before the figure so labels like "Mức lương cơ sở là" stay attached,
    # while ensuring the full matched figure and trailing unit/value fit inside the window.
    fig_len = found.end() - found.start()
    lead = min(limit // 3, max(24, limit - fig_len - 40))
    begin = max(0, min(found.start() - lead, len(clean) - limit))
    if begin:
        space = clean.rfind(" ", 0, begin)  # never cut inside a word
        begin = space + 1 if space >= 0 else begin
    raw_end = max(begin + limit, found.end() + 40)
    if raw_end < len(clean):
        cut = clean.rfind(" ", found.end(), raw_end)
        if cut < found.end():
            next_space = clean.find(" ", found.end())
            end = next_space if next_space != -1 else len(clean)
        else:
            end = cut
    else:
        end = len(clean)
    window = clean[begin:end].strip(" ,;:")
    return ("…" if begin else "") + window + ("…" if end < len(clean) else "")


def _date(value: Any) -> date | None:
    if value is None or isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _table_supports_scope(
    row: dict[str, Any], scope: str, phrases: Sequence[str], tokens: Sequence[str],
) -> bool:
    """Require one requested phrase across a title and repeated row labels."""
    title = _folded_words(str(row.get("title") or ""))
    scope_words = f" {_folded_words(scope)} "
    cells = re.split(r"[;\n]", str(row.get("quote_exact") or ""))
    labels: list[str] = []
    for cell in cells:
        label, sep, value = cell.partition(":")
        if sep and _has_strong_figure(value):
            label = re.sub(r"^\s*\d+[.)]\s*", "", label)
            labels.append(_folded_words(label))
    if len(set(labels)) < 2:
        return False
    for phrase in phrases:
        words = _folded_words(phrase).split()
        if len(words) < 3 or not set(tokens).issubset(words):
            continue
        if f" {' '.join(words)} " not in scope_words:
            continue
        for cut in range(2, len(words)):
            prefix, suffix = " ".join(words[:cut]), " ".join(words[cut:])
            if not f" {title}".endswith(f" {prefix}"):
                continue
            if all(f"{label} ".startswith(f"{suffix} ") for label in labels):
                return True
    return False


def _inapplicable(item: dict[str, Any]) -> bool:
    view = _effectivity(item.get("effectivity"))
    return view is not None and (
        view.status == AmendmentStatus.NOT_YET_EFFECTIVE or view.status in _TERMINAL_STATUSES
    )


def compose(
    *, question: str, phrases: Sequence[str], items: Sequence[dict[str, Any]],
    rules: Sequence[Rule], as_of: date, result_set_id: str | None = None,
    verified_relations: dict[str, list[DocumentRelation]] | None = None,
    max_documents: int = 8, max_clauses: int = 4, max_reference_documents: int = 3,
    weak_count: int = 0, documents_in_scope: int | None = None,
    document_counts: dict[str, int] | None = None,
) -> Composition:
    """``items`` are hydrated result items (``ComprehensiveSearch.item_view``) in rank order."""

    check = EvidenceCheck.for_question(question)
    land = LandUseQuestion.parse(question)
    if land and not check.plan.number:
        items = land.select(items)
    else:
        land = None
    by_document: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for item in items:
        if item.get("tier") not in ("direct", "related"):
            continue
        if not check.matches_target(item):
            continue
        if item["tier"] == "direct" and (
            _inapplicable(item) or (not land and not check.supports(item))
        ):
            item = {**item, "tier": "related"}
        by_document.setdefault(item["document_id"], []).append(item)

    if not land and not any(m["tier"] == "direct" for group in by_document.values() for m in group):
        # Prefer an individually citable provision over the same words buried
        # in a long, unstructured block. Keep effectivity ordering within each tier.
        recovered = []
        for group in by_document.values():
            for index, item in enumerate(group):
                if (not _inapplicable(item) and not _is_form_or_boilerplate_item(item)
                        and check.close_subject_match(item) and check.supports(item)):
                    recovered.append((group, index, item))
        structured = any(not _is_unnumbered_paragraph(item) for _, _, item in recovered)
        for group, index, item in recovered:
            if not structured or not _is_unnumbered_paragraph(item):
                group[index] = {**item, "tier": "direct"}

    asks_form = bool(question and _ASK_FORM_RE.search(question))

    def doc_status(members: list[dict[str, Any]]) -> AmendmentStatus | None:
        statuses: list[AmendmentStatus] = []
        for m in members:
            eff = _effectivity(m.get("effectivity"))
            if eff is not None and eff.level == "document":
                statuses.append(eff.status)
        for st in statuses:
            if st in _TERMINAL_STATUSES:
                return st
        return statuses[0] if statuses else None

    terminated_by_verified: set[str] = set()
    terminated_target_keys: set[str] = set()
    for doc_id_key, rels in (verified_relations or {}).items():
        for rel in rels:
            if rel.kind in {"repeal_by", "replace_by", "suspend_by"}:
                terminated_by_verified.add(doc_id_key)
            elif rel.kind in {"repeal", "replace", "suspend"} and rel.target_number:
                terminated_target_keys.add(canonical_document_number(rel.target_number))

    def is_terminated_doc(document_id: str, members: list[dict[str, Any]]) -> bool:
        if doc_status(members) in _TERMINAL_STATUSES:
            return True
        if document_id in terminated_by_verified:
            return True
        for m in members:
            num = m.get("document_number")
            if num and canonical_document_number(str(num)) in terminated_target_keys:
                return True
        return False

    def doc_effectivity_rank(document_id: str) -> int:
        members = by_document[document_id]
        if is_terminated_doc(document_id, members):
            return 2
        status = doc_status(members)
        if status in (AmendmentStatus.ACTIVE, AmendmentStatus.MODIFIED):
            return 0
        if status is None or status in (
            AmendmentStatus.UNKNOWN,
            AmendmentStatus.NOT_YET_EFFECTIVE,
        ):
            return 1
        return 2

    def role(members: list[dict[str, Any]]) -> str:
        if all(member.get("listing") for member in members):
            return "reference"
        non_form = [
            m for m in members
            if asks_form or not _is_form_or_boilerplate_item(m)
        ]
        if any(
            member["tier"] == "direct" and not member.get("listing")
            for member in (non_form or [])
        ):
            return "direct"
        if non_form:
            return "related"
        if any(member["tier"] == "direct" and not member.get("listing") for member in members):
            return "related"
        return "reference"

    roles = {document: role(members) for document, members in by_document.items()}
    # The relation lookup is already scoped to as_of, including historical queries.
    for d, members in by_document.items():
        if roles[d] == "direct" and is_terminated_doc(d, members):
            roles[d] = "related"

    direct_ids = sorted(
        (d for d in by_document if roles[d] == "direct"),
        key=doc_effectivity_rank,
    )
    related_ids = sorted(
        (d for d in by_document if roles[d] == "related"),
        key=doc_effectivity_rank,
    )
    ordered = direct_ids + related_ids
    chosen = ordered[:max_documents]
    references = [d for d in by_document if roles[d] == "reference"][:max_reference_documents]

    composition = Composition()
    seen_text: dict[str, tuple[str, str]] = {}
    topic_refs: OrderedDict[str, list[tuple[str, str]]] = OrderedDict()
    # What the question asks (penalty, deadline, ...): a document whose clauses only share
    # the subject must not be announced as regulating it (synthesis/focus.py).
    from ..synthesis.focus import aspects_in

    focus = check.focus
    # The dedicated time-window check already binds the condition to its subject.
    strict = {aspect.code for aspect in focus.aspects if aspect.strict and not land}
    aspect_documents = 0
    for document_id in [*chosen, *references]:
        members = by_document[document_id]
        document_role = roles[document_id]
        if document_role == "direct" and phrases and _ASK_FIGURE_RE.search(question):
            # A table may omit its indicator because the title and a scope
            # article already state it. Revalidate each row before promoting it.
            scopes = [
                m["quote_exact"] for m in members
                if m["tier"] == "direct" and not m.get("listing")
                and _FRAMEWORK_HEADING_RE.search(_topic_heading(m) or m["quote_exact"][:120])
            ]
            if scopes:
                tokens = _query_focus_tokens(question, phrases)
                members = [
                    {**m, "tier": "direct"} if (
                        m["tier"] == "related" and not _inapplicable(m) and check.supports(m)
                        and any(
                            _table_supports_scope(m, scope, phrases, tokens) for scope in scopes
                        )
                    ) else m
                    for m in members
                ]
        limit = 1 if document_role == "reference" else max_clauses
        picked, also = _pick_clauses(members, rules, limit,
                                     keep_listing=document_role == "reference",
                                     question=question)
        # An omitted hit cannot justify the answer shown to the reader.
        if document_role == "direct" and not any(
            item["tier"] == "direct" and not item.get("listing") for item in picked
        ):
            document_role = "related"
        if strict and document_role != "reference" and any(
                strict <= aspects_in(focus, [item["quote_exact"], item.get("heading") or ""])
                for item in members if not item.get("listing") and not _inapplicable(item)):
            aspect_documents += 1
        first = picked[0]
        clauses: list[AnswerClause] = []
        compose_asks_figure = bool(question and _ASK_FIGURE_RE.search(question))
        compose_q_tokens = _query_focus_tokens(question, phrases)
        for item in picked:
            evidence_id = f"ev_{item['node_id']}"
            short_label, heading = split_label(item["label"], item.get("heading"),
                                               item.get("node_type"), item.get("path"))
            key = _norm_key(item["quote_exact"])
            same_as: list[str] = []
            if len(key) >= 60:
                if key in seen_text and seen_text[key][0] != evidence_id:
                    same_as = [seen_text[key][0]]
                else:
                    seen_text.setdefault(key, (evidence_id, document_id))
            excerpt = item["excerpt"]
            clause_page = item.get("page")
            base_page_start = item.get("page_start") or clause_page
            page_end = item.get("page_end")
            first_span_len = item.get("first_span_len")
            span_pages = item.get("span_pages") or ()
            full_text = item["quote_exact"]
            if (
                base_page_start is not None
                and page_end is not None
                and page_end > base_page_start
                and first_span_len
                and 0 < first_span_len < len(full_text)
            ):
                focus_off: int | None = None
                if compose_asks_figure:
                    fig_match = _find_figure(full_text, query_tokens=compose_q_tokens)
                    if fig_match is not None:
                        focus_off = fig_match.start()
                if focus_off is None:
                    hls = excerpt.get("highlights") or []
                    if hls:
                        focus_off = int(excerpt["start"]) + int(hls[0]["start"])
                    elif int(excerpt["start"]) > 0:
                        focus_off = int(excerpt["start"])
                if focus_off is not None:
                    # Local import: comprehensive already imports this module.
                    from ..storage.comprehensive import resolve_focus_page

                    resolved = resolve_focus_page(
                        base_page_start, page_end, len(full_text), first_span_len,
                        focus_off, span_pages,
                    )
                    if resolved is not None:
                        clause_page = resolved
            tier: Literal["direct", "related", "reference"] = (
                "reference" if document_role == "reference" or item.get("listing")
                else "related" if document_role == "related"
                else "direct" if item["tier"] == "direct" else "related")
            topics = [] if tier == "reference" else [name for name, _ in topics_of(
                rules, _topic_heading(item), item["quote_exact"])]
            clause = AnswerClause(
                evidence_id=evidence_id, node_id=UUID(item["node_id"]), label=short_label,
                heading=heading, page=clause_page, page_start=base_page_start, page_end=page_end,
                tier=tier, match=item.get("match") or "partial",
                matched_terms=list(item.get("matched_terms") or []),
                excerpt=Excerpt(
                    start=excerpt["start"], end=excerpt["end"], text=excerpt["text"],
                    truncated_before=excerpt["truncated_before"],
                    truncated_after=excerpt["truncated_after"],
                    highlights=[TextSpan(start=span["start"], end=span["end"])
                                for span in excerpt["highlights"]],
                ),
                topics=topics, same_as=same_as, also_matched=also.get(item["node_id"], []),
                effectivity=_effectivity(item.get("effectivity")),
                ocr=item.get("extraction_method") == "local_ocr",
            )
            clauses.append(clause)
            for topic in topics:
                topic_refs.setdefault(topic, []).append(
                    (f"{short_label}, {item['document_number'] or display_title(item['title'])}",
                     evidence_id))
            view = clause.effectivity
            composition.evidence.append(EvidenceRef(
                evidence_id=evidence_id, document_id=UUID(item["document_id"]),
                document_version_id=UUID(item["document_version_id"]),
                node_id=UUID(item["node_id"]), document_number=item["document_number"],
                title=item["title"], label=item["label"], quote_exact=item["quote_exact"],
                page=clause_page, source_hash=item["source_hash"], as_of_date=as_of,
                amendment_state=view.status if view else AmendmentStatus.UNKNOWN,
                viewer_url=item["viewer_url"], effectivity=view,
                original_url=item.get("original_url"),
                classification_level=item.get("classification_level") or "THUONG",
                classification_rank=int(item.get("classification_rank") or 0),
            ))
        relations = list((verified_relations or {}).get(document_id, []))
        verified_targets = {
            canonical_document_number(rel.target_number)
            for rel in relations
            if rel.target_number
        }
        for title_rel in title_relations(first["document_number"], first["title"]):
            target_key = (
                canonical_document_number(title_rel.target_number)
                if title_rel.target_number
                else ""
            )
            if not target_key or target_key not in verified_targets:
                relations.append(title_rel)
        composition.documents.append(AnswerDocument(
            document_id=UUID(document_id), document_version_id=UUID(first["document_version_id"]),
            doc_type=first.get("doc_type") or "other",
            doc_type_label=DOC_TYPE_LABELS.get(first.get("doc_type") or "", "Văn bản"),
            document_number=first["document_number"], title=display_title(first["title"]),
            issuing_body=first.get("issuing_body"),
            publication_date=_date(first.get("publication_date")),
            source_format=first.get("source_format") or "pdf",
            original_filename=first.get("original_filename"),
            original_url=first.get("original_url") or "",
            viewer_url=first["viewer_url"], role=document_role,  # type: ignore[arg-type]
            kind_label=("Danh mục, liệt kê văn bản" if document_role == "reference"
                        else kind_label(first["document_number"], first["title"])),
            relations=relations,
            effectivity=_effectivity(first.get("effectivity")),
            clauses=clauses,
            more_clauses=max(0, (document_counts or {}).get(document_id, len(members))
                             - len(clauses) - sum(len(value) for value in also.values())),
            classification_level=first.get("classification_level") or "THUONG",
            classification_rank=int(first.get("classification_rank") or 0),
        ))
    composition.answer = _answer(
        question=question, phrases=phrases, documents=composition.documents,
        topics=topic_refs, as_of=as_of, result_set_id=result_set_id,
        extra_documents=max(0, len(ordered) - len(chosen)), weak_count=weak_count,
        documents_in_scope=documents_in_scope,
        missing_aspect=(focus.aspect_label, focus.subject_text)
        if strict and not aspect_documents else None,
        quotes={item.evidence_id: item.quote_exact for item in composition.evidence}, land=land,
    )
    # A penalty in a specific case cannot establish a general rate. Quote it
    # only as an example, retaining the related-only outcome and its scope.
    if (
        composition.answer.outcome == "related_only" and strict == {"muc_phat"}
        and len(focus.subject) == 1 and len(focus.subject[0].split()) >= 3
    ):
        related_ids_shown = {
            clause.evidence_id for doc in composition.documents if doc.role == "related"
            for clause in doc.clauses if clause.tier == "related"
        }
        topic = f" {_folded_words(focus.subject[0])} "
        for evidence in composition.evidence:
            if evidence.evidence_id not in related_ids_shown:
                continue
            text = evidence.quote_exact
            if topic not in f" {_folded_words(evidence.title)} " or len(text) > 260:
                continue
            if (evidence.amendment_state in _TERMINAL_STATUSES
                    or evidence.amendment_state == AmendmentStatus.NOT_YET_EFFECTIVE
                    or evidence.outside_scope):
                continue
            amount = _find_figure(text, unit_family="money")
            if amount is None or not _M_UNIT_MONEY_RE.search(amount.group()):
                continue
            local = text[max(0, amount.start() - 60):amount.end()]
            if "tham quyen" in fold_text(text):
                continue
            if not strict.issubset(aspects_in(focus, [local])):
                continue
            composition.answer.summary += (
                f" Ví dụ chỉ cho trường hợp nêu tại {evidence.label}, "
                f"{evidence.document_number or evidence.title}: “{text}”"
            )
            break
    return composition


def _topic_heading(item: dict[str, Any]) -> str | None:
    if item.get("node_type") == "article":
        return str(item["label"])
    return item.get("heading")


def _article_key(item: dict[str, Any]) -> str:
    match = _ARTICLE_IN_LABEL.search(item.get("label") or "")
    if match:
        return f"dieu:{match.group(1).lower()}"
    skey = normalize_structural_key(item.get("path"))
    if skey and skey != "doan":
        return f"sec:{skey.lower()}"
    return f"node:{item['node_id']}"


def _is_unnumbered_paragraph(item: dict[str, Any]) -> bool:
    if item.get("node_type") != "paragraph":
        return False
    label = item.get("label") or ""
    path = (item.get("path") or "").lower()
    return not _ARTICLE_IN_LABEL.search(label) and "/dieu:" not in path


def _is_distribution_or_enforcement_boilerplate(text: str) -> bool:
    """True when ``text`` is only a distribution list ('Nơi nhận:') or closing enforcement tail."""
    stripped = strip_distribution_footer(text).strip()
    if not stripped:
        return True
    if _DISTRIBUTION_MARKER_RE.search(text) and (
        len(stripped) < 160 or _ENFORCEMENT_BOILERPLATE_RE.search(stripped)
    ):
        return True
    if len(stripped) < 260 and _ENFORCEMENT_BOILERPLATE_RE.search(stripped):
        return True
    return False


def _is_form_or_boilerplate_item(item: dict[str, Any]) -> bool:
    """True for form headers ('Đ Ơ N  Đ Ề  N G H Ị…'), blank templates, or preamble/footer noise."""
    text = (item.get("quote_exact") or "").strip()
    if not text:
        return False
    if _FORM_RE.search(text) or _SPACED_FORM_HEADER_RE.search(text[:240]):
        return True
    if _is_distribution_or_enforcement_boilerplate(text):
        return True
    if len(_FORM_FILL_BLANKS_RE.findall(text)) >= 2 and not _ARTICLE_IN_LABEL.search(
        item.get("label") or ""
    ):
        return True
    if _is_unnumbered_paragraph(item):
        if _FORM_TITLE_RE.search(text) or _PREAMBLE_BOILERPLATE_RE.search(text):
            return True
    return False


def _pick_clauses(
    members: list[dict[str, Any]], rules: Sequence[Rule], limit: int, *, keep_listing: bool,
    question: str = "",
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Choose up to ``limit`` clauses, usually one representative per article.

    Order: direct before related, substantive articles before scope/definition/entry
    into force articles, then relevance and rank.  The other matching clauses of the
    same Điều are returned as labels so nothing relevant is silently dropped.
    """

    usable = [item for item in members if keep_listing or not item.get("listing")] or members
    asks_figure = bool(question and _ASK_FIGURE_RE.search(question))
    asks_effectivity = bool(question and _EFFECTIVITY_QUESTION_RE.search(question))
    asks_form = bool(question and _ASK_FORM_RE.search(question))
    q_tokens = _query_focus_tokens(question)
    # Only penalize/drop unnumbered paragraphs when the document actually has Điều
    # (article) structure; reports and letters store their main body as paragraphs.
    has_articles = any(
        item.get("node_type") == "article"
        or _ARTICLE_IN_LABEL.search(item.get("label") or "")
        or "/dieu:" in (item.get("path") or "").lower()
        for item in members
    )
    if not asks_form:
        non_form = [item for item in usable if not _is_form_or_boilerplate_item(item)]
        if non_form:
            usable = non_form
        if has_articles:
            numbered = [item for item in usable if not _is_unnumbered_paragraph(item)]
            if numbered:
                # Drop unrelated/low-tier unnumbered paragraphs when numbered clauses exist.
                usable = [
                    item for item in usable
                    if not _is_unnumbered_paragraph(item)
                    or (item.get("tier") == "direct" and float(item.get("relevance") or 0.0) >= 0.7)
                ] or numbered

    def framework(item: dict[str, Any]) -> bool:
        heading_text = _topic_heading(item) or ""
        # Sample forms appended to a document ("Mẫu số …, ban hành kèm theo …") restate
        # the subject in their own title; the articles that regulate it come first.
        form = _is_form_or_boilerplate_item(item)
        if asks_effectivity:
            return form
        codes = {code for _, code in topics_of(rules, heading_text, "")}
        if (
            _FRAMEWORK_HEADING_RE.search(heading_text)
            or _REPEAL_LEAD_RE.search(item.get("quote_exact") or "")
        ):
            return True
        return bool(codes & FRAMEWORK_GROUPS) or form

    def figure_signal(item: dict[str, Any]) -> tuple[int, int]:
        if not asks_figure:
            return 0, 0
        text = item.get("quote_exact") or ""
        match, rank, prox = _find_figure_scored(text, query_tokens=q_tokens)
        if match is None:
            return 2, 0
        if rank >= 2 or (rank >= 1 and prox > 0):
            return 0, prox
        return 1, prox

    def short_section_header(item: dict[str, Any]) -> bool:
        text = item.get("quote_exact") or ""
        return (
            not has_articles
            and item.get("node_type") in {"heading", "section", "chapter", "part"}
            and len(text) < 180
            and not _has_figure(text)
        )

    target = EvidenceCheck.for_question(question) if question else None

    def order(item: dict[str, Any]) -> tuple[Any, ...]:
        unnumbered_pen = _is_unnumbered_paragraph(item) if has_articles else False
        eff_miss = (
            not _EFFECTIVITY_QUESTION_RE.search(
                f"{_topic_heading(item) or ''} {item.get('quote_exact') or ''}"
            )
            if asks_effectivity
            else False
        )
        if asks_figure:
            fig_tier, prox = figure_signal(item)
            if not has_articles:
                return (
                    item.get("tier") != "direct",
                    framework(item),
                    short_section_header(item),
                    fig_tier == 2,
                    -prox,
                    fig_tier,
                    -float(item.get("relevance") or 0.0),
                    int(item.get("rank") or 0),
                )
            return (
                item.get("tier") != "direct",
                unnumbered_pen,
                framework(item),
                fig_tier,
                -prox,
                -float(item.get("relevance") or 0.0),
                int(item.get("rank") or 0),
            )
        scoped = target is not None and target.scoped_heading(item)
        return (
            item.get("tier") != "direct",
            not scoped,
            scoped and not re.search(r"\b(?:ho so|giai quyet|thu tuc)\b",
                                     fold_text(item.get("quote_exact") or "")[:120]),
            unnumbered_pen,
            short_section_header(item),
            eff_miss,
            1 if framework(item) else 0,
            -float(item.get("relevance") or 0.0),
            int(item.get("rank") or 0),
        )

    def heading_only(item: dict[str, Any]) -> bool:
        # An article whose own text is little more than its title: its clauses say more.
        return item.get("node_type") == "article" and len(item.get("quote_exact") or "") < 260

    by_article: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for item in sorted(usable, key=order):
        by_article.setdefault(_article_key(item), []).append(item)
    groups = list(by_article.values())
    # Two direct hits for the same specific subject may describe alternatives
    # within an article. Keep the pair together without splitting the article.
    subject = ""
    if target and len(target.focus.subject) == 1 and not target.focus.aspects:
        words = fold_text(target.focus.subject[0]).split()
        if len(words) >= 4:
            subject = " ".join(words)
    paired: list[dict[str, Any]] | None = None
    picked: list[dict[str, Any]] = []
    also: dict[str, list[str]] = {}
    representative: dict[str, dict[str, Any]] = {}
    for group in groups:
        ordered = sorted(group, key=lambda item: (
            item["tier"] != "direct", heading_only(item) and len(group) > 1, order(item),
        ))
        group[:] = ordered
        if subject and paired is None and len(group) > 1 and all(
            item["tier"] == "direct" and item.get("match") == "phrase"
            and subject in " ".join(fold_text(item.get("quote_exact") or "").split())
            for item in group[:2]
        ):
            paired = group
    # A provision can occur multiple times in amendments and annexes.
    # Keep the distinct matching passages, up to the usual citation limit.
    rounds = limit if len(groups) == 1 and all(
        item.get("match") == "article" for item in usable
    ) else 2
    for round_index in range(rounds):
        for group in groups:
            if len(picked) >= limit:
                break
            if group is paired and round_index == 1:
                continue
            if round_index < len(group) and (
                round_index == 0 or rounds > 2 or group[round_index]["tier"] == "direct"
            ):
                picked.append(group[round_index])
                if group is paired and round_index == 0 and len(picked) < limit:
                    picked.append(group[1])
                representative.setdefault(_article_key(group[0]), group[round_index])
    chosen = {item["node_id"] for item in picked}
    for group in groups:
        head = representative.get(_article_key(group[0]))
        if head is None:
            continue
        others = [split_label(item["label"], None, item.get("node_type"), item.get("path"))[0]
                  for item in group if item["node_id"] not in chosen]
        if others:
            also[head["node_id"]] = others[:8]
    picked.sort(key=lambda item: groups.index(next(g for g in groups if item in g)))
    return picked, also


def _article_list(document: AnswerDocument) -> str:
    seen: OrderedDict[str, str | None] = OrderedDict()
    for clause in document.clauses:
        if document.role == "direct" and clause.tier != "direct":
            continue
        text = (clause.excerpt.text or "").strip()
        heading = clause.heading
        if heading and _FORM_FILL_BLANKS_RE.search(heading):
            if _FORM_FILL_BLANKS_RE.search(text):
                continue
            heading = None
        match = _ARTICLE_IN_LABEL.search(clause.label)
        key = f"Điều {match.group(1)}" if match else clause.label
        if heading:
            article = _ARTICLE_LABEL.match(heading)
            heading = article.group(2).strip() if article else heading
            if heading and _FORM_FILL_BLANKS_RE.search(heading):
                heading = None
        seen.setdefault(key, heading)
    parts = [f"{key} ({_short(heading, 90)})" if heading else key for key, heading in seen.items()]
    return "; ".join(parts)


def _document_name(document: AnswerDocument) -> str:
    kind = document.doc_type_label
    if document.kind_label == "Văn bản hợp nhất":
        kind = "Văn bản hợp nhất"
    number = document.document_number or "chưa có số hiệu"
    return f"{kind} {number}"


def _best_excerpt(
    document: AnswerDocument,
    quotes: Mapping[str, str] | None = None,
    *,
    asks_figure: bool = False,
    question: str = "",
    phrases: Sequence[str] = (),
) -> str:
    """The clause excerpt that best answers the question (direct tier first, real figures)."""

    q_tokens = _query_focus_tokens(question, phrases)
    unit_family = _asked_unit_family(question) if asks_figure else None
    asks_effectivity = bool(question and _EFFECTIVITY_QUESTION_RE.search(question))
    has_articles = any(_ARTICLE_IN_LABEL.search(c.label or "") for c in document.clauses)

    def clause_text(clause: AnswerClause) -> str:
        full = (quotes or {}).get(clause.evidence_id) or ""
        excerpt = (clause.excerpt.text or "").strip()
        if full and asks_figure:
            ex_m, ex_rank, ex_prox = _find_figure_scored(
                excerpt, query_tokens=q_tokens, unit_family=unit_family
            )
            fu_m, fu_rank, fu_prox = _find_figure_scored(
                full, query_tokens=q_tokens, unit_family=unit_family
            )
            if fu_m is not None:
                if ex_m is None:
                    return full.strip()
                if (fu_prox, fu_rank) > (ex_prox, ex_rank):
                    return full.strip()
        return excerpt or full.strip()

    def is_noisy(clause: AnswerClause) -> bool:
        text = clause_text(clause)
        if (
            _SPACED_FORM_HEADER_RE.search(text[:240])
            or _FORM_RE.search(text)
            or _FORM_FILL_BLANKS_RE.search(text)
            or _is_distribution_or_enforcement_boilerplate(text)
            or (_EXAMPLE_NOISE_RE.search(text) and "ví dụ" not in (question or "").lower())
        ):
            return True
        if has_articles and clause.label.startswith(("Đoạn không đánh số", "Phần mở đầu")):
            return True
        return False

    asks_amendment = bool(question and _ASK_AMENDMENT_RE.search(question))

    def clause_rank(clause: AnswerClause) -> tuple[int, ...]:
        raw_text = clause_text(clause)
        text = strip_distribution_footer(raw_text).strip() or raw_text
        fig_m, fig_rank, fig_prox = _find_figure_scored(
            text, query_tokens=q_tokens, unit_family=unit_family
        )
        matched_phrases, matched_tokens, _ = _phrase_coverage(
            f"{clause.heading or ''} {text}", phrases, q_tokens
        )
        if asks_figure:
            if not has_articles:
                return (
                    1 if is_noisy(clause) else 0,
                    0 if clause.tier == "direct" else 1,
                    0 if fig_m is not None else 1,
                    -fig_prox,
                    -fig_rank,
                    -matched_phrases,
                    -matched_tokens,
                    0 if any(char.isdigit() for char in text) else 1,
                    0 if clause.match in {"phrase", "number"} else 1,
                )
            return (
                1 if is_noisy(clause) else 0,
                0 if fig_m is not None else 1,
                0 if fig_prox > 0 else 1,
                -fig_prox,
                0 if fig_rank >= 2 else (1 if fig_rank >= 1 else 2),
                0 if clause.tier == "direct" else 1,
                -matched_phrases,
                -matched_tokens,
                0 if any(char.isdigit() for char in text) else 1,
                0 if clause.match in {"phrase", "number"} else 1,
            )
        is_fw = not asks_effectivity and bool(
            _FRAMEWORK_HEADING_RE.search(f"{clause.heading or ''} {text[:120]}")
        )
        eff_miss = (
            0
            if _EFFECTIVITY_QUESTION_RE.search(f"{clause.heading or ''} {text}")
            else 1
        ) if asks_effectivity else 0
        amend_miss = (
            0
            if _AMENDMENT_CLAUSE_RE.search(f"{clause.heading or ''} {text}")
            else 1
        ) if asks_amendment else 0
        return (
            1 if is_noisy(clause) else 0,
            amend_miss,
            1 if is_fw else 0,
            eff_miss,
            0 if clause.tier == "direct" else 1,
            -matched_phrases,
            -matched_tokens,
            0 if clause.match in {"phrase", "number"} else 1,
        )

    # Keep related material in the evidence panel, never as the lead quotation
    # of an answer that has been classified as direct.
    clauses = sorted(
        (c for c in document.clauses if document.role != "direct" or c.tier == "direct"),
        key=clause_rank,
    )
    for clause in clauses:
        text = clause_text(clause)
        clean = strip_distribution_footer(text).strip()
        if clean:
            return clean
        if text:
            return text
    return ""


def _answer(
    *, question: str, phrases: Sequence[str], documents: Sequence[AnswerDocument],
    topics: OrderedDict[str, list[tuple[str, str]]], as_of: date, result_set_id: str | None,
    extra_documents: int, weak_count: int, documents_in_scope: int | None,
    missing_aspect: tuple[str, str] | None = None,
    quotes: Mapping[str, str] | None = None,
    land: LandUseQuestion | None = None,
) -> ChatAnswer:
    def effectivity_rank(item: AnswerDocument) -> int:
        """L11: documents in force are listed before replaced/repealed ones."""

        status = item.effectivity.status if item.effectivity else None
        if status in (AmendmentStatus.ACTIVE, AmendmentStatus.MODIFIED):
            return 0
        if status is None:
            return 1
        return 2

    def verified_current(item: AnswerDocument) -> bool:
        return (
            item.effectivity is not None and item.effectivity.verification == "verified"
            and effectivity_rank(item) == 0
        )

    direct = sorted(
        (item for item in documents if item.role == "direct"), key=effectivity_rank
    )
    related = sorted(
        (item for item in documents if item.role == "related"), key=effectivity_rank
    )
    references = [item for item in documents if item.role == "reference"]
    asks_figure = bool(question and _ASK_FIGURE_RE.search(question))
    asks_amendment = bool(question and _ASK_AMENDMENT_RE.search(question))
    q_intent = extract_query_intent(question)
    is_doc_list_intent = bool(
        (q_intent.doc_type_phrase_folded or q_intent.sort_latest)
        and not asks_figure
        and not asks_amendment
        and not _ASK_OVERVIEW_RE.search(question or "")
    )
    if q_intent.sort_latest:
        direct = sorted(
            direct,
            key=lambda item: (
                1 if effectivity_rank(item) == 2 else 0,
                -(item.publication_date.toordinal() if item.publication_date else 0),
                effectivity_rank(item),
            ),
        )

    def _pub_date_label(item: AnswerDocument) -> str:
        if item.publication_date is None:
            return ""
        return f" (ban hành {item.publication_date:%d/%m/%Y})"

    subject = f"“{_short(question, 160)}”"
    points: list[str] = []
    notes: list[str] = []
    outcome: Literal["direct", "related_only", "not_found"]
    if missing_aspect is not None and (direct or related):
        # The question asks for e.g. a penalty; the clauses found only share its subject.
        aspect, about = missing_aspect
        about_text = f"“{about}”" if about else "nội dung này"
        outcome = "related_only"
        summary = (f"Chưa tìm thấy điều khoản quy định {aspect} về {about_text}. Có "
                   f"{len(direct) + len(related)} văn bản nêu {about_text} ở nội dung khác; "
                   "các văn bản này không dùng để suy ra " + aspect + ".")
    elif direct and is_doc_list_intent:
        outcome = "direct"
        lead_doc = direct[0]
        type_label = (
            DOC_TYPE_LABELS.get(q_intent.doc_types[0], "văn bản")
            if q_intent.doc_types
            else "văn bản"
        )
        year_note = f" năm {q_intent.year}" if q_intent.year is not None else ""
        if q_intent.sort_latest:
            summary = (
                f"Trong kho hiện có, {type_label.lower()} mới nhất{year_note} phù hợp là "
                f"**{_document_name(lead_doc)}**{_pub_date_label(lead_doc)}: "
                f"{_short(lead_doc.title, 180)}."
            )
        else:
            shown_note = f", đang hiển thị {len(direct)}" if extra_documents else ""
            summary = (
                f"Tìm thấy **{len(direct) + extra_documents} {type_label}**{year_note} "
                f"phù hợp trong kho{shown_note} — "
                f"tiêu biểu là **{_document_name(lead_doc)}**{_pub_date_label(lead_doc)}: "
                f"{_short(lead_doc.title, 180)}."
            )
    elif direct:
        outcome = "direct"
        in_force = [item for item in direct if verified_current(item)]
        q_tokens = _query_focus_tokens(question, phrases)
        lead_candidates = in_force + [item for item in direct if item not in in_force]
        lead_doc = lead_candidates[0]
        first_excerpt = _best_excerpt(
            lead_doc, quotes=quotes, asks_figure=asks_figure,
            question=question, phrases=phrases,
        )
        lead_eff_rank = effectivity_rank(lead_doc)
        lead_cov = _phrase_coverage(first_excerpt, phrases, q_tokens)
        lead_title_cov = _phrase_coverage(
            f"{lead_doc.title} {lead_doc.issuing_body or ''}", phrases, q_tokens
        )
        if not asks_figure and (lead_cov[2] or lead_title_cov[2]):
            best_score = (lead_title_cov[0], lead_cov[0], lead_title_cov[1] + lead_cov[1])
            for candidate_doc in lead_candidates[1:]:
                if effectivity_rank(candidate_doc) == 2 and lead_eff_rank < 2:
                    continue
                if effectivity_rank(candidate_doc) > lead_eff_rank and lead_title_cov[0] > 0:
                    continue
                cand_excerpt = _best_excerpt(
                    candidate_doc, quotes=quotes, asks_figure=asks_figure,
                    question=question, phrases=phrases,
                )
                cand_cov = _phrase_coverage(cand_excerpt, phrases, q_tokens)
                cand_title_cov = _phrase_coverage(
                    f"{candidate_doc.title} {candidate_doc.issuing_body or ''}",
                    phrases,
                    q_tokens,
                )
                cand_score = (cand_title_cov[0], cand_cov[0], cand_title_cov[1] + cand_cov[1])
                if cand_score > best_score:
                    best_score = cand_score
                    lead_doc = candidate_doc
                    first_excerpt = cand_excerpt
                    lead_cov = cand_cov
                    lead_title_cov = cand_title_cov
        if asks_figure and (
            not _has_figure(first_excerpt) or not _has_strong_figure(first_excerpt)
        ):
            need_strong = _has_figure(first_excerpt)
            lead_doc_cov = _phrase_coverage(
                f"{first_excerpt} {lead_doc.title}", phrases, q_tokens
            )
            for candidate_doc in lead_candidates[1:]:
                if effectivity_rank(candidate_doc) > lead_eff_rank:
                    continue
                cand_excerpt = _best_excerpt(
                    candidate_doc, quotes=quotes, asks_figure=asks_figure,
                    question=question, phrases=phrases,
                )
                matched_fig = (
                    _has_strong_figure(cand_excerpt)
                    if need_strong
                    else _has_figure(cand_excerpt)
                )
                if not matched_fig:
                    continue
                cand_doc_cov = _phrase_coverage(
                    f"{cand_excerpt} {candidate_doc.title}", phrases, q_tokens
                )
                if cand_doc_cov[:2] < lead_doc_cov[:2]:
                    continue
                lead_doc = candidate_doc
                first_excerpt = cand_excerpt
                lead_cov = _phrase_coverage(first_excerpt, phrases, q_tokens)
                break
        asks_overview = (
            bool(question and _ASK_OVERVIEW_RE.search(question)) and not asks_figure
        )
        overview_list = _article_list(lead_doc) if asks_overview else ""
        has_rich_overview = bool(
            asks_overview
            and (len(direct) == 1 or lead_title_cov[0] > 0)
            and overview_list
            and len(lead_doc.clauses) >= 2
            and ("(" in overview_list or ";" in overview_list)
        )
        if land and quotes:
            clause = next(c for c in lead_doc.clauses if c.tier == "direct")
            summary = land.summary(
                clause.label, _document_name(lead_doc), quotes[clause.evidence_id],
                verified_current(lead_doc), as_of,
            )
        elif has_rich_overview:
            lead_prefix = (
                f"Văn bản đang có hiệu lực tại ngày {as_of:%d/%m/%Y}: "
                f"**{_document_name(lead_doc)}**{_pub_date_label(lead_doc)}"
                if lead_doc in in_force
                else f"Theo **{_document_name(lead_doc)}**{_pub_date_label(lead_doc)}"
            )
            summary = (
                f"{lead_prefix} — các nội dung chính trong văn bản: "
                f"{_short(overview_list, 360)}. "
                "Chi tiết từng điều/mục và trích dẫn nguyên văn ở bên dưới."
            )
        elif first_excerpt:
            quoted_summary = (
                _quote_with_figure(first_excerpt, 260, question=question, phrases=phrases)
                if asks_figure
                else _short(first_excerpt, 260)
            )
            lead_prefix = (
                f"Văn bản đang có hiệu lực tại ngày {as_of:%d/%m/%Y}: {_document_name(lead_doc)}"
                if lead_doc in in_force
                else f"Theo {_document_name(lead_doc)}"
            )
            summary = (
                f"{lead_prefix} — tìm thấy {len(direct)} văn bản có điều khoản nêu trực tiếp"
                + (f" và {len(related)} văn bản có nội dung liên quan" if related else "")
                + f" — Căn cứ nêu: “{quoted_summary}”."
            )
            if len(direct) > 1 and _quoted_phrase(question):
                # For a quoted lookup, naming just the lead instrument can hide
                # equally direct sources. Use only documents already in the answer.
                others = list(dict.fromkeys(
                    doc.document_number for doc in direct
                    if doc.document_number and doc.document_number != lead_doc.document_number
                ))
                if others:
                    summary += " Các văn bản khác cùng khớp gồm " + ", ".join(others[:4]) + "."
            missing_in_lead = lead_cov[2]
            if missing_in_lead and not asks_figure:
                missing_text = ", ".join(f"«{item}»" for item in missing_in_lead[:3])
                notes.append(
                    f"Trích đoạn tiêu biểu chưa nêu nguyên văn cụm {missing_text}; "
                    "cần đối chiếu đầy đủ các điều khoản bên dưới trước khi áp dụng."
                )
        else:
            summary = (
                f"Tìm thấy {len(direct)} văn bản có điều khoản nêu trực tiếp nội dung "
                f"{subject}"
                + (f" và {len(related)} văn bản có nội dung liên quan" if related else "")
                + ". Điều, khoản cụ thể và trích dẫn nguyên văn ở danh sách bên dưới."
            )
            if in_force:
                summary += (
                    f" Văn bản đang có hiệu lực tại ngày {as_of:%d/%m/%Y}: "
                    f"{_document_name(in_force[0])}."
                )
    elif related:
        outcome = "related_only"
        # N24: never claim "no clause at all" while quoting a related clause below.
        summary = (f"Chưa có kết luận trả lời trực tiếp nội dung {subject}; có "
                   f"{len(related)} văn bản/đoạn liên quan được trích dẫn nguyên văn bên dưới "
                   "để đối chiếu. Nếu trích đoạn trả lời đúng câu hỏi, hãy đọc kỹ điều/khoản đó.")
    else:
        outcome = "not_found"
        scope = f" ({documents_in_scope} văn bản)" if documents_in_scope else ""
        summary = (f"Chưa tìm thấy trong kho văn bản quy định nội dung {subject} trong phạm vi "
                   f"được phép tra cứu{scope}.")
        if weak_count:
            notes.append(f"Có {weak_count} đoạn chỉ khớp một phần từ ngữ; có thể rà soát ở "
                         "trang Tìm kiếm văn bản.")
    if related and not direct and phrases and quotes:
        supporting_text = fold_text(" ".join(quotes.values()))
        missing = [phrase for phrase in phrases if fold_text(phrase) not in supporting_text]
        if missing:
            notes.append("Chưa thấy trong các trích đoạn: " + ", ".join(missing[:3]) + ".")
    for document in [*direct, *related]:
        name = _document_name(document)
        if is_doc_list_intent:
            pub = _pub_date_label(document)
            list_status = (
                f" · {_STATUS_TEXT[document.effectivity.status]}"
                if document.effectivity is not None
                and document.effectivity.status in _STATUS_TEXT
                else ""
            )
            point = f"**{name}**{pub}{list_status}: {_short(document.title, 180)}."
            points.append(point)
            continue
        articles = _article_list(document)
        point = (f"{name}: {_short(document.title, 120)}"
                 + (f" — {articles}" if articles else "") + ".")
        # L11/N21: quote the best clause even when effectivity is unknown, so the
        # answer carries the amount/deadline instead of only a heading.
        excerpt = _best_excerpt(
            document, quotes=quotes,
            asks_figure=asks_figure,
            question=question, phrases=phrases,
        )
        if excerpt:
            status_note = (
                _STATUS_TEXT.get(document.effectivity.status)
                if document.effectivity is not None
                else None
            )
            if status_note:
                label = f"Trích đoạn ({status_note})"
            elif document.role == "direct" and verified_current(document):
                label = "Trích đoạn đang áp dụng"
            elif document.role == "direct":
                label = "Trích đoạn trực tiếp"
            else:
                label = "Trích đoạn liên quan"
            quoted_pt = _quote_with_figure(excerpt, 260, question=question, phrases=phrases)
            point += f" {label}: “{quoted_pt}”."
        points.append(point)
    if extra_documents:
        notes.append(f"Còn {extra_documents} văn bản liên quan khác; xem đầy đủ ở trang Tìm kiếm "
                     "văn bản.")
    if references:
        names = ", ".join(item.document_number or item.title for item in references)
        notes.append(f"{len(references)} văn bản chỉ liệt kê hoặc nhắc đến nội dung này trong "
                     f"danh mục ({names}); không dùng làm căn cứ trực tiếp.")
    shown = [*direct, *related]
    if any(item.kind_label == "Văn bản hợp nhất" for item in shown):
        notes.append("Văn bản hợp nhất dùng để tra cứu, đối chiếu; khi viện dẫn cần dẫn văn bản "
                     "được hợp nhất và văn bản sửa đổi, bổ sung.")
    terminated = [item for item in shown
                  if item.effectivity and item.effectivity.status in _STATUS_TEXT]
    for item in terminated[:3]:
        assert item.effectivity is not None
        notes.append(f"{_document_name(item)} {_STATUS_TEXT[item.effectivity.status]} tại ngày "
                     f"{as_of:%d/%m/%Y}.")
    asks_effectivity = bool(question and _EFFECTIVITY_QUESTION_RE.search(question))
    unverified = [
        item for item in shown
        if (asks_effectivity or requires_effectivity_warning(item.doc_type))
        and (item.effectivity is None or item.effectivity.verification != "verified")
    ]
    if unverified:
        notes.append(
            (f"Hiệu lực của {len(unverified)}/{len(shown)} văn bản" if len(unverified) < len(shown)
             else "Hiệu lực của các văn bản này")
            + f" chưa được xác minh trong kho tại ngày {as_of:%d/%m/%Y}; cần đối chiếu trước "
              "khi áp dụng.")
    topic_items = [
        AnswerTopic(name=name, references=list(dict.fromkeys(ref for ref, _ in refs))[:6],
                    evidence_ids=list(dict.fromkeys(ev for _, ev in refs)))
        for name, refs in topics.items()
    ]
    return ChatAnswer(
        outcome=outcome, understood_phrases=list(phrases), summary=summary, points=points,
        topics=topic_items if len(topic_items) >= 2 else [], notes=notes,
        counts={"direct": len(direct), "related": len(related), "reference": len(references),
                "more": extra_documents, "weak": weak_count},
        result_set_id=result_set_id,
    )
