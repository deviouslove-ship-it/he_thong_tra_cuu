"""Deterministic token diff and change classification (C1).

Vietnamese diacritics are preserved (NFC); tokens are whitespace-delimited runs so a
syllable is never cut in half.  Pure-whitespace noise (extra spaces, OCR line breaks) is
not reported as a content modification.  No DB, no LLM, no network.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, TypeVar

from ..analysis.signals import (
    DeadlineSpan,
    NormativeSignals,
    QuantitySpan,
    extract_normative_signals,
)
from ..vietnamese_nlp.unicode_norm import normalize_text, unicode_nfc
from .align import AlignedPair

ChangeKind = Literal["unchanged", "modified", "moved_or_renumbered", "added", "removed"]
DiffOp = Literal["equal", "delete", "insert"]

_TOKEN = re.compile(r"\S+|\s+")
_EMPTY_SIGNALS = extract_normative_signals("")


@dataclass(frozen=True)
class DiffSegment:
    op: DiffOp
    text: str


def compute_token_diff(text_a: str, text_b: str) -> list[DiffSegment]:
    """NFC token diff; adjacent segments with the same op are merged.

    ``replace`` opcodes are emitted as a ``delete`` followed by an ``insert``.  Equal
    input yields a single ``equal`` segment; two empty inputs yield no segments.
    """

    a = _TOKEN.findall(unicode_nfc(text_a))
    b = _TOKEN.findall(unicode_nfc(text_b))
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    segments: list[DiffSegment] = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            _append(segments, "equal", "".join(a[i1:i2]))
        elif op == "delete":
            _append(segments, "delete", "".join(a[i1:i2]))
        elif op == "insert":
            _append(segments, "insert", "".join(b[j1:j2]))
        else:  # replace
            _append(segments, "delete", "".join(a[i1:i2]))
            _append(segments, "insert", "".join(b[j1:j2]))
    return segments


def _append(segments: list[DiffSegment], op: DiffOp, text: str) -> None:
    if not text:
        return
    if segments and segments[-1].op == op:
        segments[-1] = DiffSegment(op=op, text=segments[-1].text + text)
    else:
        segments.append(DiffSegment(op=op, text=text))


@dataclass(frozen=True)
class ChangeSignals:
    """Normative-signal changes for one paired modification.

    ``deadlines_changed``/``amounts_changed`` hold the spans whose (value, unit) key is
    absent on the other side (left-only spans first, then right-only spans); non-empty
    means the deadline/amount set changed.  ``dates_changed`` is the sorted symmetric
    difference of the date sets.  ``impact_level`` is high when a deadline, amount,
    deontic modality, exception or a money/quantity figure changed; medium for
    added/removed/moved nodes and for date/counter-only modifications; low otherwise.
    """

    deadlines_changed: tuple[DeadlineSpan, ...] = ()
    amounts_changed: tuple[QuantitySpan, ...] = ()
    dates_changed: tuple[tuple[int, int, int], ...] = ()
    # L13: plain numbers (table cells, speeds, quantities) whose value changed but that
    # are not already reported as amounts, deadlines or dates.
    numbers_changed: tuple[str, ...] = ()
    modality_shifted: bool = False
    exception_changed: bool = False
    impact_level: Literal["high", "medium", "low"] = "low"


@dataclass(frozen=True)
class NodeDiff:
    change_kind: ChangeKind
    content_also_modified: bool  # True only for moved_or_renumbered pairs with text changes
    segments: tuple[DiffSegment, ...]
    signals: ChangeSignals


def _content_equal(left: str, right: str) -> bool:
    # normalize_text + full whitespace collapse: spacing/line-break noise is not a change.
    return " ".join(normalize_text(left).split()) == " ".join(normalize_text(right).split())


_SpanT = TypeVar("_SpanT", DeadlineSpan, QuantitySpan)


def _span_diff(
    left: tuple[_SpanT, ...],
    right: tuple[_SpanT, ...],
    key: Callable[[_SpanT], tuple[float, str]],
) -> tuple[_SpanT, ...]:
    right_keys = {key(span) for span in right}
    left_keys = {key(span) for span in left}
    return tuple(span for span in left if key(span) not in right_keys) + tuple(
        span for span in right if key(span) not in left_keys
    )


def _span_key(span: DeadlineSpan | QuantitySpan) -> tuple[float, str]:
    return (span.value_num, span.unit_normalized)


def _canonical_number(raw: str) -> str:
    """Normalize a plain number so "05", "5" and "4.960.000" compare by value."""

    cleaned = raw.replace(".", "").replace(",", ".")
    try:
        value = float(cleaned)
    except ValueError:
        return raw
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _canonical_value(value: float) -> str:
    """Canonical text of an already parsed value (never uses scientific notation)."""

    return str(int(value)) if float(value).is_integer() else f"{value:g}"


_STRUCTURAL_UNIT_WORDS = (
    r"điều|khoản|điểm|chương|mục|tiết|đoạn|ý|gạch\s+đầu\s+dòng|"
    r"phần(?:\s+thứ)?|phụ\s+lục|mẫu(?:\s+số)?|biểu(?:\s+mẫu)?|"
    r"bảng|cột|dòng|hàng|quyển|stt|số\s+thứ\s+tự|"
    r"khóa|kỳ\s+họp\s+thứ|lần\s+thứ|tập|bước|vùng|hạng|bậc|nhóm|loại|cấp"
)
_STRUCTURAL_LIST_RE = re.compile(
    rf"(?i)\b(?:{_STRUCTURAL_UNIT_WORDS})"
    rf"(?:\s*[,;/]\s*(?:{_STRUCTURAL_UNIT_WORDS}))*\s*:?\s*(?:số\s+|từ\s+|thứ\s+|các\s+)*"
    r"([\(\[\"“]?[0-9a-zđ]+(?:\.[0-9]+)*[\)\]\"”]?"
    r"(?:\s*(?:[,;]\s*(?:và\s*/\s*hoặc|hoặc\s*/\s*và|và|hoặc|đến)|"
    r",|;|/|đến|[-–—\u2010\u2011\u2012\u2013\u2014~]|\.{2,3}|…|"
    r"(?:và\s*/\s*hoặc|hoặc\s*/\s*và|và|hoặc)(?!\s*\d+\s*"
    r"(?:ngày|tháng|năm|giờ|phút|%|đồng|triệu|tỷ|nghìn|trăm|đối\s+tượng|lần|người|km|kg|lít|m\b|cm\b|mm\b)))"
    rf"\s*(?:(?:các|của|tại|theo)\s+)?(?:{_STRUCTURAL_UNIT_WORDS}|số|thứ)?\s*:?\s*"
    r"[\(\[\"“]?[0-9a-zđ]+(?:\.[0-9]+)*[\)\]\"”]?)*)"
)
_PRECEDING_STRUCTURAL_LIST_RE = re.compile(
    r"(?i)(?:tại|theo|ở|các|từ)\s+"
    r"(\d+(?:\s*(?:[,;]\s*(?:và\s*/\s*hoặc|và|hoặc|đến)|,|;|và\s*/\s*hoặc|và|hoặc|đến|[-–—])\s*\d+)*)"
    r"\s+(?:của\s+)?(?:điều|khoản|điểm|chương|mục|tiết|đoạn|phần|phụ\s+lục)\b"
)
_LEGISLATIVE_COUNT_RE = re.compile(
    r"(?i)\b(\d{1,4})\s+(?:bộ\s+luật|luật|pháp\s+lệnh|nghị\s+quyết|nghị\s+định|"
    r"thông\s+tư(?:\s+liên\s+tịch)?|quyết\s+định|chỉ\s+thị|"
    r"văn\s+bản(?:\s+quy\s+phạm\s+pháp\s+luật)?|"
    r"điều|khoản|điểm|chương|mục|tiết|đoạn|phụ\s+lục|biểu(?:\s+mẫu)?|mẫu|bảng|cột|dòng|trang)\b"
)
_LEADING_ITEM_ORDINAL_RE = re.compile(
    r"(?:^|[\n.;:,(\-–—]\s*)\s*(\d{1,3})(?=[a-zđ]?\s*[.)](?:\s|$))", re.IGNORECASE,
)
_PAREN_ORDINAL_RE = re.compile(r"\(\s*(\d{1,3})[a-zđ]?\s*\)", re.IGNORECASE)
_DOC_REF_TOKEN_RE = re.compile(
    r"\b(\d{1,5})[a-z]?\s*/\s*(?:(\d{4})\s*/\s*)?[A-ZĐÀ-Ỹ][0-9A-Za-zÀ-Ỹà-ỹĐđ&\-–—]*\b"
)
_DOC_TYPE_NUMBER_RE = re.compile(
    r"(?i)\b(?:bộ\s+luật|luật|pháp\s+lệnh|nghị\s+quyết|nghị\s+định|thông\s+tư(?:\s+liên\s+tịch)?|"
    r"quyết\s+định|chỉ\s+thị|công\s+văn|tờ\s+trình|mẫu|biểu|bảng|phụ\s+lục)\s+số\s+(\d{1,5})\b"
)
_PREAMBLE_ONLY_RE = re.compile(r"^\s*(?:căn\s+cứ\b|theo\s+đề\s+nghị\s+của\b)", re.IGNORECASE)
# L13: a wage/benefit table declares its unit once ("Mức lương tối thiểu (đồng/tháng)")
# and lists bare cells below, so those cells reach ``numbers_changed`` instead of
# ``amounts_changed``.  Thousands grouping, or a unit declared for the whole block,
# still identifies them as figures.
_THOUSANDS_GROUPED = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
_DECLARED_MONEY_UNIT = re.compile(
    r"[(:\[]\s*(?:đơn\s+vị\s*:\s*)?(?:triệu\s+đồng|tỷ\s+đồng|nghìn\s+đồng|vnđ|vnd|đồng)"
    r"(?![A-Za-zÀ-ỹĐđ0-9])",
    re.IGNORECASE,
)


def _structural_numbers(*texts: str) -> set[str]:
    numbers: set[str] = set()
    for raw in texts:
        text = normalize_text(raw or "").replace("Ð", "Đ").replace("ð", "đ")
        for match in _STRUCTURAL_LIST_RE.finditer(text):
            seg = match.group(1)
            for num in re.findall(r"\b(\d+(?:[.,]\d+)*)[a-zđ]?\b", seg, re.IGNORECASE):
                numbers.add(_canonical_number(num))
                for part in re.split(r"[.,]", num):
                    if part:
                        numbers.add(_canonical_number(part))
        for match in _PRECEDING_STRUCTURAL_LIST_RE.finditer(text):
            for num in re.findall(r"\b(\d+)\b", match.group(1)):
                numbers.add(_canonical_number(num))
        for match in _LEGISLATIVE_COUNT_RE.finditer(text):
            numbers.add(_canonical_number(match.group(1)))
        for match in _LEADING_ITEM_ORDINAL_RE.finditer(text):
            numbers.add(_canonical_number(match.group(1)))
        for match in _PAREN_ORDINAL_RE.finditer(text):
            numbers.add(_canonical_number(match.group(1)))
        for match in _DOC_REF_TOKEN_RE.finditer(text):
            numbers.add(_canonical_number(match.group(1)))
            if match.group(2):
                numbers.add(_canonical_number(match.group(2)))
        for match in _DOC_TYPE_NUMBER_RE.finditer(text):
            numbers.add(_canonical_number(match.group(1)))
    return numbers


def _numbers_changed(
    left: NormativeSignals, right: NormativeSignals,
    left_text: str = "", right_text: str = "",
) -> tuple[str, ...]:
    """L13: changed plain numbers, excluding values already reported elsewhere."""

    if (
        (not left_text.strip() or _PREAMBLE_ONLY_RE.match(left_text))
        and (not right_text.strip() or _PREAMBLE_ONLY_RE.match(right_text))
        and (left_text.strip() or right_text.strip())
    ):
        return ()
    covered: set[str] = _structural_numbers(left_text, right_text)
    for spans in (left.deadlines, left.amounts_and_percents,
                  right.deadlines, right.amounts_and_percents):
        for span in spans:
            covered.add(_canonical_value(span.value_num))
    for day, month, year in (*left.dates, *right.dates):
        covered.update({str(day), str(month), str(year)})
    left_keys = {_canonical_number(item): item for item in left.plain_numbers}
    right_keys = {_canonical_number(item): item for item in right.plain_numbers}
    changed: list[str] = []
    for key in sorted(set(left_keys) ^ set(right_keys)):
        if key in covered or key == "0":
            continue
        # Four-digit years belong to the date axis (already stripped by _facts).
        if len(key) == 4 and key.isdigit() and 1900 <= int(key) <= 2100:
            continue
        changed.append(left_keys.get(key) or right_keys[key])
    return tuple(changed)


def _is_money_figure(raw: str, *texts: str) -> bool:
    """L13: is a changed plain number a money/quantity figure rather than a counter?

    A wage/benefit table states its unit once in a header ("Mức lương tối thiểu
    (đồng/tháng)") and lists bare cells below, so those cells never reach
    ``amounts_changed``.  Thousands grouping, or a money unit declared for the block,
    marks a figure; counters ("05 ngày", "5 điều", "12 chỉ tiêu") have neither.
    """

    value = raw.strip()
    if _THOUSANDS_GROUPED.fullmatch(value):
        return True
    return any(_DECLARED_MONEY_UNIT.search(text or "") for text in texts)


def _change_signals(
    left: NormativeSignals, right: NormativeSignals, kind: ChangeKind,
    left_text: str = "", right_text: str = "",
) -> ChangeSignals:
    deadlines = _span_diff(left.deadlines, right.deadlines, _span_key)
    amounts = _span_diff(left.amounts_and_percents, right.amounts_and_percents, _span_key)
    dates = tuple(sorted(left.dates ^ right.dates))
    numbers = _numbers_changed(left, right, left_text, right_text)
    modality = left.deontic_polarities != right.deontic_polarities
    exception = left.has_exception != right.has_exception or (
        set(left.exception_phrases) != set(right.exception_phrases)
    )
    # L13: a changed money/quantity figure is a core change even when the unit came from
    # a table header; leaving it at "medium" hid wage-table revisions from the summary.
    figures = any(_is_money_figure(item, left_text, right_text) for item in numbers)
    impact: Literal["high", "medium", "low"]
    if deadlines or amounts or modality or exception or figures:
        impact = "high"
    elif kind in ("added", "removed", "moved_or_renumbered"):
        impact = "medium"
    elif dates or numbers:
        impact = "medium"
    else:
        impact = "low"
    return ChangeSignals(
        deadlines_changed=deadlines,
        amounts_changed=amounts,
        dates_changed=dates,
        numbers_changed=numbers,
        modality_shifted=modality,
        exception_changed=exception,
        impact_level=impact,
    )


def diff_pair(pair: AlignedPair) -> NodeDiff:
    """Classify one aligned pair and compute its token diff + change signals.

    ``moved_or_renumbered`` applies when a tier-3 (semantic_lexical) pair has different
    structural keys; ``content_also_modified`` then tells whether the text changed too.
    Unchanged pairs keep the left text as a single equal segment and carry empty signals.
    """

    left, right = pair.left, pair.right
    if left is None and right is None:
        raise ValueError("AlignedPair must carry at least one node")
    if left is None:
        assert right is not None
        return NodeDiff(
            change_kind="added",
            content_also_modified=False,
            segments=tuple(compute_token_diff("", right.text_original)),
            signals=_change_signals(
                _EMPTY_SIGNALS, extract_normative_signals(right.text_original), "added",
                "", right.text_original,
            ),
        )
    if right is None:
        return NodeDiff(
            change_kind="removed",
            content_also_modified=False,
            segments=tuple(compute_token_diff(left.text_original, "")),
            signals=_change_signals(
                extract_normative_signals(left.text_original), _EMPTY_SIGNALS, "removed",
                left.text_original, "",
            ),
        )
    equal = _content_equal(left.text_original, right.text_original)
    renumbered = (
        pair.alignment_method == "semantic_lexical"
        and left.structural_key != right.structural_key
    )
    if equal and not renumbered:
        return NodeDiff(
            change_kind="unchanged",
            content_also_modified=False,
            segments=(DiffSegment(op="equal", text=left.text_original),),
            signals=ChangeSignals(),
        )
    kind: ChangeKind = "moved_or_renumbered" if renumbered else "modified"
    if equal:
        # Renumbered with identical content: no token noise, citation change only.
        return NodeDiff(
            change_kind=kind,
            content_also_modified=False,
            segments=(DiffSegment(op="equal", text=left.text_original),),
            signals=_change_signals(
                extract_normative_signals(left.text_original),
                extract_normative_signals(right.text_original),
                kind,
                left.text_original,
                right.text_original,
            ),
        )
    return NodeDiff(
        change_kind=kind,
        content_also_modified=renumbered,
        segments=tuple(compute_token_diff(left.text_original, right.text_original)),
        signals=_change_signals(
            extract_normative_signals(left.text_original),
            extract_normative_signals(right.text_original),
            kind,
            left.text_original,
            right.text_original,
        ),
    )
