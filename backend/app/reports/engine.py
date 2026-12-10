"""Map-Reduce report synthesis engine over authorized system docs + RAM-only temp files."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID

from ..auth_acl.policy import Principal
from ..documents.doc_types import DOC_TYPE_LABELS
from ..storage.comprehensive import ComprehensiveRequest, ComprehensiveSearch
from ..storage.security_context import set_user_security_context
from ..synthesis.checks import has_valid_vietnamese_diacritics
from ..vietnamese_nlp.unicode_norm import fold_text
from .store import (
    MAX_REPORT_SOURCES,
    ReportRunRecord,
    ReportStore,
    TempUploadRecord,
)

_LOG = logging.getLogger(__name__)

PROPOSALS_REFERENCE_NOTICE = (
    "Phương án tham khảo do AI gợi ý, không thay thế chỉ đạo hoặc quy định chính thức."
)

_MAX_CHUNKS_PER_SOURCE = 10
_MAX_CHARS_PER_SOURCE = 6_200
_MAX_MAP_PROMPT_CHARS = 3_600
_MAX_QUOTE_SNIPPET = 260
_CONSECUTIVE_TIMEOUT_TRIP = 2

_REPORT_ASPECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "difficulties": (
        "kho khan", "vuong mac", "ton tai", "han che", "bat cap", "thach thuc",
        "yeu kem", "cham", "thieu", "nguy co", "phuc tap", "gia tang", "vi pham",
        "ap luc", "rui ro", "un tac", "su co",
    ),
    "strengths": (
        "thuan loi", "ket qua", "dat duoc", "thanh tich", "chuyen bien tich cuc",
        "hoan thanh", "vuot chi tieu", "on dinh", "phat huy", "but pha",
        "khoi sac", "phuc hoi", "kiem che", "duoc bao dam", "cao nhat",
    ),
    "directions": (
        "phuong huong", "nhiem vu", "giai phap", "kien nghi", "de xuat",
        "trong tam", "ke hoach", "thoi gian toi", "tang cuong", "day manh",
        "phan dau", "trien khai", "chu dong", "hoan thien",
    ),
    "metrics": (
        "so lieu", "thong ke", "ty le", "phan tram", "tong so", "vu", "doi tuong",
        "bang", "chi tieu", "tang", "giam", "%",
    ),
}
_NEGATIVE_EVENT_KEYWORDS: tuple[str, ...] = (
    "tu vong", "chet", "tai nan", "chay no", "vu chay", "toi pham", "ma tuy",
    "lua dao", "buon lau", "thiet hai", "un tac", "ngap", "vi pham",
)
_POSITIVE_SAFETY_PHRASES: tuple[str, ...] = (
    "giam ca ba tieu chi", "duoc kiem che", "duoc bao dam", "duoc giu vung",
    "khong ghi nhan vu chay", "kham pha an dat", "triet pha",
)
_REFERENCE_HEADING_KEYWORDS: tuple[str, ...] = (
    "nguon tham chieu", "tai lieu tham khao", "danh muc tai lieu", "phu luc nguon",
)
_BOILERPLATE_PREFIX_RE = re.compile(
    r"^(?:ky bao cao|ma tai lieu|ghi chu|ngay ban hanh|so ky hieu|nguoi ky)\s*:",
    re.IGNORECASE,
)
_SUB_HEADING_LINE_RE = re.compile(r"^\d{1,2}\.\d{1,2}\.?\s+\S")
_STRIP_BULLET_CHARS = " -•*+\t\uf0b7\u2022\u25aa\u25cf\u25cb\u25a0"

_NUMBER_TOKEN_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?")
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_TABLE_LINE_RE = re.compile(r"^\s*\|.+\|\s*$")
_WORD_RE = re.compile(r"[0-9a-zA-ZÀ-ỹĐđ]{2,}")


class ReportServiceError(Exception):
    """Domain error translated to HTTP API codes in the reports router."""

    def __init__(self, code: str, status_code: int = 422) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class SourceChunk:
    """One citable passage or table from either the system corpus or a temp file."""

    chunk_id: str
    location: str
    heading: str
    text: str
    is_table: bool = False
    viewer_url: str | None = None


@dataclass(frozen=True)
class ReportSourceBundle:
    """Normalized source input for Map-Reduce synthesis."""

    source_id: str
    origin: Literal["system", "personal_temp"]
    label: str
    title: str
    doc_type_label: str
    issuing_body: str | None
    publication_date: str | None
    classification_rank: int
    document_id: str | None
    chunks: tuple[SourceChunk, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _query_terms(prompt: str) -> set[str]:
    folded = fold_text(prompt)
    stop = {
        "tong", "hop", "bao", "cao", "cac", "cua", "cho", "va", "ve", "trong",
        "nam", "de", "xuat", "phuong", "an", "giai", "quyet", "nhung", "nay",
        "theo", "tu", "tai", "voi", "hay", "giup", "toi", "xem", "chi", "tiet",
    }
    return {
        tok
        for tok in _WORD_RE.findall(folded)
        if len(tok) >= 2 and tok not in stop
    }


def _is_reference_heading(heading: str) -> bool:
    folded = fold_text(heading or "")
    return any(kw in folded for kw in _REFERENCE_HEADING_KEYWORDS)


def _is_all_caps_banner(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    return len(letters) >= 8 and all(ch.isupper() for ch in letters)


def _is_boilerplate_line(line: str, heading: str) -> bool:
    if not line:
        return True
    if heading and line.strip().lower() == heading.strip().lower():
        return True
    if _is_all_caps_banner(line):
        return True
    folded = fold_text(line)
    if _BOILERPLATE_PREFIX_RE.match(folded):
        return True
    if "test corpus" in folded or "phuc vu kiem thu" in folded:
        return True
    if folded.startswith(("bang duoi day tong hop", "bang sau day tong hop")):
        return True
    if _is_flattened_table_line(line):
        return True
    return False


_GENERIC_TABLE_HEADER_TOKENS: tuple[str, ...] = (
    "stt", "chi tieu", "hang muc", "gia tri", "ket qua", "don vi",
    "so luong", "ty le", "ty trong", "ghi chu", "nguon", "ke hoach",
    "thuc hien", "tien do", "quy mo", "toc do", "danh gia",
)


def _is_flattened_table_line(line: str) -> bool:
    """Detect flattened PDF table rows/headers via general structural signals."""
    if len(line) < 60:
        return False
    folded = fold_text(line)
    # 1. Long line with multiple column-header terms concentrated in its opening span
    #    and lacking prose sentence punctuation.
    opening = folded[:90]
    header_hits = sum(
        1
        for tok in _GENERIC_TABLE_HEADER_TOKENS
        if re.search(rf"(?<![0-9a-z]){re.escape(tok)}(?![0-9a-z])", opening)
    )
    if header_hits >= 3 and ". " not in line[:180]:
        return True
    # 2. Dense flattened multi-column cells: many '/' separators or numeric cells without
    #    prose clause structure (no sentence breaks or semicolons).
    if len(line) >= 180 and line.count("/") >= 4 and ". " not in line and "; " not in line:
        return True
    nums = _NUMBER_TOKEN_RE.findall(line)
    if (
        len(line) >= 180
        and len(nums) >= 6
        and ". " not in line
        and "; " not in line
        and not line.endswith(".")
    ):
        return True
    return False


def _has_kw_boundary(folded: str, keywords: tuple[str, ...]) -> bool:
    for kw in keywords:
        if kw == "%":
            if "%" in folded:
                return True
            continue
        if re.search(rf"(?<![0-9a-z]){re.escape(kw)}(?![0-9a-z])", folded):
            return True
    return False


def _truncate_words(text: str, max_len: int) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_len:
        return compact
    clipped = compact[: max_len - 1]
    if " " in clipped:
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(" ,;:-(") + "…"


def _score_chunk(chunk: SourceChunk, terms: set[str]) -> float:
    folded_head = fold_text(chunk.heading)
    folded = fold_text(f"{chunk.heading}\n{chunk.text}")
    score = 0.0
    if chunk.is_table:
        score += 4.0
    if _is_reference_heading(chunk.heading):
        score -= 4.0
    # Deprioritize cover/metadata-only chunks relative to substantive body sections.
    non_boiler = [
        ln for ln in chunk.text.splitlines()
        if len(ln.strip()) >= 20 and not _is_boilerplate_line(ln.strip(), chunk.heading)
    ]
    if not non_boiler and not chunk.is_table:
        score -= 3.0
    if any(
        kw in folded_head
        for kw in ("tom tat", "chi tieu", "danh gia", "nhiem vu", "giai phap", "tinh hinh")
    ):
        score += 2.0
    for term in terms:
        if term in folded:
            score += 2.0
    for kw_list in _REPORT_ASPECT_KEYWORDS.values():
        if _has_kw_boundary(folded, kw_list):
            score += 1.2
    if _NUMBER_TOKEN_RE.search(chunk.text):
        score += 0.8
    return score


def select_relevant_chunks(
    chunks: tuple[SourceChunk, ...], prompt: str
) -> list[SourceChunk]:
    """Select the highest-value sections and tables within the per-source char budget."""
    if not chunks:
        return []
    terms = _query_terms(prompt)
    ranked = sorted(
        enumerate(chunks),
        key=lambda pair: (-_score_chunk(pair[1], terms), pair[0]),
    )
    chosen_indices: list[int] = []
    used_chars = 0
    # Always prioritize at least the top 2 tables when available so figures are never dropped.
    tables_added = 0
    for idx, chunk in ranked:
        if chunk.is_table and tables_added < 2:
            if used_chars + len(chunk.text) <= _MAX_CHARS_PER_SOURCE or not chosen_indices:
                chosen_indices.append(idx)
                used_chars += min(len(chunk.text), 2200)
                tables_added += 1
    for idx, chunk in ranked:
        if idx in chosen_indices:
            continue
        if len(chosen_indices) >= _MAX_CHUNKS_PER_SOURCE:
            break
        cost = min(len(chunk.text), 1800)
        if used_chars + cost > _MAX_CHARS_PER_SOURCE and chosen_indices:
            continue
        chosen_indices.append(idx)
        used_chars += cost
    chosen_indices.sort()
    return [chunks[i] for i in chosen_indices]


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    fence = _JSON_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            return None
        text = text[start : end + 1]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _accept_map_payload(parsed: Any) -> bool:
    if not isinstance(parsed, dict):
        return False
    texts: list[str] = []
    for key in ("unit_label", "summary"):
        val = parsed.get(key)
        if isinstance(val, str) and val.strip():
            texts.append(val.strip())
    for list_key in ("strengths", "difficulties", "source_directions", "highlights"):
        items = parsed.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    texts.append(item["text"])
    if not texts:
        return False
    joined = " ".join(texts)
    return len(joined) >= 15 and has_valid_vietnamese_diacritics(joined)


def _accept_reduce_payload(parsed: Any) -> bool:
    if not isinstance(parsed, dict):
        return False
    overview = parsed.get("overview")
    sections = parsed.get("sections")
    if not isinstance(overview, str) or len(overview.strip()) < 15:
        return False
    if not has_valid_vietnamese_diacritics(overview):
        return False
    if sections is not None and not isinstance(sections, list):
        return False
    return True


def _extract_markdown_table_data(markdown_text: str) -> tuple[list[str], list[list[str]]] | None:
    lines = [ln.strip() for ln in markdown_text.splitlines() if _TABLE_LINE_RE.match(ln)]
    if len(lines) < 3:
        return None
    parsed_rows: list[list[str]] = []
    for idx, line in enumerate(lines):
        cells = [c.strip().replace("\\|", "|") for c in line.strip("|").split("|")]
        if idx == 1 and all(set(c.replace(" ", "")) <= {"-", ":"} for c in cells if c):
            continue
        parsed_rows.append(cells)
    if len(parsed_rows) < 2:
        return None
    header = parsed_rows[0]
    width = len(header)
    rows = [
        (r + [""] * (width - len(r)))[:width]
        for r in parsed_rows[1:25]
    ]
    return header, rows


def _clean_snippet(text: str) -> str:
    return _truncate_words(text, _MAX_QUOTE_SNIPPET)


def _verify_numbers_against_source(text: str, source_corpus: str) -> tuple[str, str | None]:
    """Check whether numeric figures cited in a synthesized point appear in source text."""
    nums = [
        n for n in _NUMBER_TOKEN_RE.findall(text)
        if len(n.replace(".", "").replace(",", "").replace("%", "")) >= 2 or "%" in n
    ]
    if not nums:
        return "checked", None
    compact_corpus = re.sub(r"(?<=\d)\s+(?=%)", "", source_corpus)
    missing: list[str] = []
    for num in nums:
        variants = {
            num,
            num.replace(",", "."),
            num.replace(".", ","),
            num.rstrip("%"),
        }
        matched = False
        for v in variants:
            if not v:
                continue
            pattern = rf"(?<!\d){re.escape(v)}(?!\d)"
            if re.search(pattern, compact_corpus):
                matched = True
                break
        if not matched:
            missing.append(num)
    if missing:
        shown = ", ".join(missing[:3])
        return (
            "needs_review",
            f"Cần đối chiếu số liệu ({shown}) trực tiếp trên tài liệu nguồn.",
        )
    return "checked", None


def _classify_line_bucket(text: str, heading: str = "") -> str:
    folded = fold_text(text)
    folded_head = fold_text(heading)

    # 1. Explicit line-level labels take highest precedence.
    if re.match(r"^(?:thuan loi|diem sang|ket qua noi bat)\s*:", folded):
        return "strengths"
    if re.match(r"^(?:kho khan|han che|ton tai|rui ro|thach thuc|vuong mac)\s*:", folded):
        return "difficulties"
    if re.match(r"^(?:phuong huong|nhiem vu|giai phap|kien nghi|de xuat)\s*:", folded):
        return "source_directions"

    # 2. Section-heading context determines intent for dedicated sections.
    if _has_kw_boundary(
        folded_head,
        ("nhiem vu", "giai phap", "phuong huong", "kien nghi", "de xuat", "ke hoach"),
    ):
        return "source_directions"
    if _has_kw_boundary(
        folded_head, ("kho khan", "ton tai", "han che", "vuong mac", "rui ro")
    ):
        return "difficulties"
    if _has_kw_boundary(folded_head, ("thuan loi", "thanh tich", "ket qua dat duoc")):
        return "strengths"

    # 3. Line-level word-boundary heuristics with negative-event guard.
    has_negative = _has_kw_boundary(folded, _NEGATIVE_EVENT_KEYWORDS)
    has_positive_safety = any(p in folded for p in _POSITIVE_SAFETY_PHRASES)

    if _has_kw_boundary(folded, _REPORT_ASPECT_KEYWORDS["difficulties"]):
        if not has_positive_safety:
            return "difficulties"
    if _has_kw_boundary(folded, _REPORT_ASPECT_KEYWORDS["directions"]):
        return "source_directions"
    if has_positive_safety or (
        _has_kw_boundary(folded, _REPORT_ASPECT_KEYWORDS["strengths"]) and not has_negative
    ):
        return "strengths"
    return "highlights"


def _score_deterministic_line(line: str, heading: str, prompt_terms: set[str]) -> float:
    folded = fold_text(line)
    folded_head = fold_text(heading)
    score = 0.0
    if _NUMBER_TOKEN_RE.search(line):
        score += 2.5
    if re.match(
        r"^(?:thuan loi|kho khan|rui ro|diem noi bat|kien nghi|giai phap)\s*:", folded
    ):
        score += 2.2
    if any(kw in folded_head for kw in ("tom tat", "danh gia", "nhiem vu", "giai phap")):
        score += 1.5
    for term in prompt_terms:
        if term in folded:
            score += 0.8
    if 45 <= len(line) <= 240:
        score += 0.6
    return score


def _deterministic_map_source(
    source: ReportSourceBundle,
    selected: list[SourceChunk],
    prompt: str = "",
) -> dict[str, Any]:
    """Fallback deterministic extractor when AI is unavailable or blocked by clearance."""
    buckets: dict[str, list[dict[str, Any]]] = {
        "highlights": [],
        "strengths": [],
        "difficulties": [],
        "source_directions": [],
    }
    first_table: dict[str, Any] | None = None
    prompt_terms = _query_terms(prompt)
    candidates: dict[str, list[tuple[float, int, dict[str, Any]]]] = {
        k: [] for k in buckets
    }
    seen_folded: set[str] = set()
    order = 0

    for chunk in selected:
        if chunk.is_table and first_table is None:
            parsed_tbl = _extract_markdown_table_data(chunk.text)
            if parsed_tbl is not None:
                cols, rows = parsed_tbl
                first_table = {
                    "title": chunk.heading or source.label,
                    "columns": cols,
                    "rows": rows,
                    "location": chunk.location,
                }
        if _is_reference_heading(chunk.heading):
            continue
        active_label = chunk.heading[:80] if chunk.heading else source.label
        for raw_ln in chunk.text.splitlines():
            if _TABLE_LINE_RE.match(raw_ln):
                continue
            stripped = raw_ln.strip()
            if (
                _SUB_HEADING_LINE_RE.match(stripped)
                and len(stripped) <= 100
                and not stripped.endswith(".")
            ):
                active_label = stripped[:80]
                continue
            line = stripped.lstrip(_STRIP_BULLET_CHARS).strip()
            if len(line) < 24 or line[0].islower() or _is_boilerplate_line(line, chunk.heading):
                continue
            folded_key = fold_text(line)[:120]
            if folded_key in seen_folded:
                continue
            seen_folded.add(folded_key)
            bucket = _classify_line_bucket(line, active_label)
            score = _score_deterministic_line(line, active_label, prompt_terms)
            order += 1
            candidates[bucket].append(
                (
                    score,
                    order,
                    {
                        "label": active_label,
                        "text": _clean_snippet(line),
                        "chunk_id": chunk.chunk_id,
                    },
                )
            )

    for bucket_name, scored_items in candidates.items():
        scored_items.sort(key=lambda pair: (-pair[0], pair[1]))
        buckets[bucket_name] = [item for _, _, item in scored_items[:4]]

    if not any(buckets.values()) and selected:
        c0 = next((c for c in selected if not _is_reference_heading(c.heading)), selected[0])
        buckets["highlights"].append(
            {
                "label": c0.heading[:80] if c0.heading else source.label,
                "text": _clean_snippet(c0.text),
                "chunk_id": c0.chunk_id,
            }
        )

    highlight_lead: str | None = None
    for chunk in selected:
        for raw_ln in chunk.text.splitlines():
            clean_ln = raw_ln.strip().lstrip(_STRIP_BULLET_CHARS).strip()
            if fold_text(clean_ln).startswith("diem noi bat:"):
                highlight_lead = re.sub(
                    r"^điểm nổi bật\s*:\s*", "", clean_ln, flags=re.IGNORECASE
                ).strip()
                break
        if highlight_lead:
            break

    lead_item = (
        highlight_lead
        or (buckets["highlights"][0]["text"] if buckets["highlights"] else None)
        or (buckets["strengths"][0]["text"] if buckets["strengths"] else None)
        or (buckets["difficulties"][0]["text"] if buckets["difficulties"] else None)
    )
    if lead_item:
        summary = _truncate_words(lead_item, 240)
    else:
        summary = (
            f"Đã trích xuất {len(selected)} mục/bảng liên quan"
            + (f" ({source.issuing_body})" if source.issuing_body else "")
            + "."
        )
    return {
        "source_id": source.source_id,
        "unit_label": source.issuing_body or source.label,
        "summary": summary,
        "table": first_table,
        **buckets,
    }


def _best_matching_chunk(chunks: list[SourceChunk], item_text: str) -> SourceChunk | None:
    if not chunks:
        return None
    if len(chunks) == 1:
        return chunks[0]
    nums = set(_NUMBER_TOKEN_RE.findall(item_text))
    terms = _query_terms(item_text)
    best_chunk = chunks[0]
    best_score = -1.0
    for chk in chunks:
        if _is_reference_heading(chk.heading):
            continue
        score = 0.0
        for num in nums:
            if num in chk.text:
                score += 4.0
        folded = fold_text(f"{chk.heading}\n{chk.text}")
        for term in terms:
            if term in folded:
                score += 1.0
        if score > best_score:
            best_score = score
            best_chunk = chk
    return best_chunk


def _merge_fallback_tables(mapped_list: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Combine extracted tables across sources when Reduce did not build metrics_table."""
    tables: list[tuple[str, dict[str, Any]]] = []
    for mapped in mapped_list:
        tbl = mapped.get("table")
        if isinstance(tbl, dict) and tbl.get("columns") and tbl.get("rows"):
            unit = str(mapped.get("unit_label") or mapped.get("source_id") or "Nguồn").strip()
            tables.append((unit, tbl))
    if not tables:
        return None
    if len(tables) == 1:
        _, tbl0 = tables[0]
        return {
            "title": str(tbl0.get("title") or "Bảng số liệu trích từ nguồn"),
            "columns": [str(c) for c in tbl0["columns"]],
            "rows": [[str(v) for v in r] for r in tbl0["rows"][:25]],
        }
    base_cols = [str(c) for c in tables[0][1]["columns"]]
    norm_base = [fold_text(c) for c in base_cols]
    compatible = [
        (unit, tbl)
        for unit, tbl in tables
        if [fold_text(str(c)) for c in tbl["columns"]] == norm_base
    ]
    if len(compatible) >= 2:
        merged_rows: list[list[str]] = []
        per_source_cap = max(3, min(8, 40 // len(compatible)))
        for unit, tbl in compatible:
            for row in tbl["rows"][:per_source_cap]:
                vals = [str(v) for v in row[: len(base_cols)]]
                while len(vals) < len(base_cols):
                    vals.append("")
                merged_rows.append([unit, *vals])
                if len(merged_rows) >= 40:
                    break
            if len(merged_rows) >= 40:
                break
        return {
            "title": f"Bảng tổng hợp số liệu từ {len(compatible)} tài liệu",
            "columns": ["Nguồn / Kỳ", *base_cols],
            "rows": merged_rows,
        }
    _, tbl0 = tables[0]
    return {
        "title": str(tbl0.get("title") or "Bảng số liệu trích từ nguồn"),
        "columns": base_cols,
        "rows": [[str(v) for v in r] for r in tbl0["rows"][:25]],
    }


def _map_messages(
    prompt: str, source: ReportSourceBundle, selected: list[SourceChunk]
) -> list[dict[str, str]]:
    eligible = [c for c in selected if not _is_reference_heading(c.heading)] or selected[:1]
    per_chunk_cap = max(450, min(1100, _MAX_MAP_PROMPT_CHARS // max(1, len(eligible))))
    chunk_blocks: list[str] = []
    used = 0
    for chunk in eligible:
        remaining = _MAX_MAP_PROMPT_CHARS - used
        if remaining < 200 and chunk_blocks:
            break
        kind = "BẢNG SỐ LIỆU" if chunk.is_table else "MỤC NỘI DUNG"
        snippet = chunk.text[: min(per_chunk_cap, remaining)]
        chunk_blocks.append(
            f"[{chunk.chunk_id}] ({kind} · {chunk.location} · {chunk.heading})\n{snippet}"
        )
        used += len(snippet)
    joined_chunks = "\n\n".join(chunk_blocks)
    system_prompt = (
        "Bạn là chuyên viên phân tích và tổng hợp báo cáo tiếng Việt.\n"
        "Chỉ trích xuất thông tin CÓ THẬT trong các đoạn/bảng nguồn bên dưới; "
        "KHÔNG bịa số liệu, KHÔNG suy đoán, viết tiếng Việt có dấu đầy đủ.\n"
        "Trả về DUY NHẤT một JSON object hợp lệ với các khóa:\n"
        '{\n'
        '  "unit_label": "Tên tỉnh/đơn vị hoặc tên báo cáo ngắn gọn",\n'
        '  "summary": "1-2 câu tóm tắt trọng tâm liên quan yêu cầu",\n'
        '  "highlights": [{"label": "Nhãn", "text": "Nội dung nguồn", "chunk_id": "id"}],\n'
        '  "strengths": [{"label": "...", "text": "...", "chunk_id": "id"}],\n'
        '  "difficulties": [{"label": "...", "text": "...", "chunk_id": "id"}],\n'
        '  "source_directions": [{"label": "...", "text": "...", "chunk_id": "id"}]\n'
        '}\n'
        "Mỗi mảng tối đa 4 ý ngắn gọn, giữ nguyên số liệu/tỷ lệ/ngày tháng từ nguồn, "
        "bắt buộc điền đúng chunk_id từ danh sách nguồn."
    )
    user_prompt = (
        f"Yêu cầu tổng hợp: {prompt}\n"
        f"Tài liệu: {source.label} — {source.title}\n"
        f"Cơ quan/nguồn: {source.issuing_body or 'Không nêu'} | "
        f"Ngày: {source.publication_date or 'Không nêu'}\n\n"
        f"Các đoạn và bảng nguồn:\n{joined_chunks}"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _reduce_messages(
    prompt: str,
    include_proposals: bool,
    mapped_sources: list[dict[str, Any]],
) -> list[dict[str, str]]:
    proposal_rule = (
        'Bao gồm mảng "proposals" (3-5 phương án giải quyết THAM KHẢO, mỗi mục gồm '
        '"target_difficulty", "title", "action", "horizon" ("ngắn hạn"|"trung hạn"|"dài hạn"), '
        '"priority" ("cao"|"trung bình")) gắn trực tiếp với các vấn đề/khó khăn đã tổng hợp.'
        if include_proposals
        else 'Đặt "proposals": [] vì người dùng không yêu cầu đề xuất phương án.'
    )
    system_prompt = (
        "Bạn là chuyên viên tổng hợp báo cáo tiếng Việt có dấu chuẩn xác.\n"
        "NGUYÊN TẮC BẮT BUỘC:\n"
        "1. Bám sát trực tiếp yêu cầu của người dùng và tổ chức các mục (sections) tự nhiên "
        "theo đúng nội dung thực tế trong tài liệu nguồn (không gò ép theo mẫu cố định).\n"
        "2. Mọi ý trong overview, metrics_table và sections PHẢI bám sát dữ liệu đã trích từ các "
        "nguồn, giữ nguyên số liệu/tên đơn vị/địa phương, gắn đúng danh sách source_ids.\n"
        "3. KHÔNG bịa số liệu mới trong phần tổng hợp; tách riêng hoàn toàn phương án đề xuất "
        "tham khảo vào mảng proposals.\n"
        f"4. {proposal_rule}\n"
        "Trả về DUY NHẤT một JSON object hợp lệ theo mẫu:\n"
        '{\n'
        '  "title": "Tiêu đề báo cáo tổng hợp",\n'
        '  "overview": "Đoạn khái quát trọng tâm 2-4 câu bám sát yêu cầu",\n'
        '  "metrics_table": {"title": "Tên bảng", "columns": ["Đơn vị", "..."], '
        '"rows": [["...", "..."]]} hoặc null nếu nguồn không có số liệu so sánh,\n'
        '  "sections": [\n'
        '    {"key": "sec_1", "title": "Tiêu đề mục phù hợp với câu hỏi",\n'
        '     "items": [{"label": "Tiêu đề ý ngắn", "unit": "Đơn vị/Địa phương nếu có", '
        '"text": "Nội dung bám nguồn", "source_ids": ["src_1"]}]}\n'
        '  ],\n'
        '  "proposals": [{"target_difficulty": "...", "title": "...", "action": "...", '
        '"horizon": "ngắn hạn", "priority": "cao"}]\n'
        '}'
    )
    compact_maps = json.dumps(mapped_sources, ensure_ascii=False)[:14_000]
    user_prompt = (
        f"Yêu cầu của người dùng: {prompt}\n\n"
        f"Dữ liệu đã rút trích từ {len(mapped_sources)} tài liệu nguồn:\n{compact_maps}"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _clean_redundant_prefix(label: str | None, body: str) -> str:
    """Avoid repeating the same lead-in label word at the start of the bullet body."""
    if not label:
        return body
    folded_label = fold_text(label)
    for prefix_re, key in (
        (r"^Thuận lợi\s*:\s*", "thuan loi"),
        (r"^Khó khăn\s*:\s*", "kho khan"),
        (r"^Rủi ro\s*:\s*", "rui ro"),
        (r"^Hạn chế\s*:\s*", "han che"),
        (r"^Điểm nổi bật\s*:\s*", "diem noi bat"),
    ):
        if key in folded_label:
            stripped = re.sub(prefix_re, "", body, flags=re.IGNORECASE).strip()
            if stripped:
                return stripped
    return body


def _short_location(loc: str) -> str:
    return re.sub(r"^Trang\s+", "Tr.", loc.strip())


def _render_markdown_report(report: dict[str, Any]) -> str:
    sources = report.get("sources") or []
    src_index = {str(s.get("source_id") or ""): i for i, s in enumerate(sources, start=1)}
    src_label_by_id = {str(s.get("source_id") or ""): str(s.get("label") or "") for s in sources}

    lines: list[str] = [f"# {report['title']}", ""]
    lines.append(f"> {report['scope_summary']}")
    lines.append("")
    if report.get("overview"):
        lines.append("## I. Khái quát chung")
        lines.append(report["overview"])
        lines.append("")

    metrics = report.get("metrics_table")
    if isinstance(metrics, dict) and metrics.get("columns") and metrics.get("rows"):
        lines.append(f"## II. {metrics.get('title') or 'Bảng tổng hợp số liệu'}")
        cols = [str(c) for c in metrics["columns"]]
        lines.append("| " + " | ".join(cols) + " |")
        lines.append("| " + " | ".join("---" for _ in cols) + " |")
        for row in metrics["rows"]:
            vals = [str(v).replace("|", "\\|") for v in row]
            lines.append("| " + " | ".join(vals) + " |")
        lines.append("")

    def _format_cite_refs(
        citations: list[dict[str, Any]], *, omit_source_name: bool = False
    ) -> str:
        if not citations:
            return ""
        parts: list[str] = []
        for c in citations:
            sid = str(c.get("source_id") or "")
            loc = _short_location(str(c.get("location") or ""))
            if omit_source_name and len(citations) == 1:
                if loc:
                    parts.append(loc)
            else:
                idx = src_index.get(sid)
                if idx is not None:
                    parts.append(f"[{idx}] {loc}".strip())
                else:
                    lbl = str(c.get("source_label") or sid)
                    parts.append(f"{lbl} ({loc})" if loc else lbl)
        return f" *({', '.join(parts)})*" if parts else ""

    for sec in report.get("sections", []):
        items = sec.get("items") or []
        if not items:
            continue
        lines.append(f"## {sec['title']}")

        # Group consecutive single-source items under a source sub-heading so the filename
        # is shown once per source instead of repeated on every bullet.
        grouped: list[tuple[str | None, list[dict[str, Any]]]] = []
        for item in items:
            cites = item.get("citations") or []
            single_sid = (
                str(cites[0].get("source_id") or "")
                if len(cites) == 1 and str(cites[0].get("source_id") or "") in src_index
                else None
            )
            if grouped and grouped[-1][0] == single_sid and single_sid is not None:
                grouped[-1][1].append(item)
            else:
                grouped.append((single_sid, [item]))

        use_source_headings = len(sources) >= 2 and any(
            sid is not None and len(grp) >= 2 for sid, grp in grouped
        )

        for sid, grp_items in grouped:
            under_heading = False
            if use_source_headings and sid is not None:
                idx = src_index[sid]
                lbl = src_label_by_id.get(sid, sid)
                lines.append(f"### [{idx}] {lbl}")
                under_heading = True

            for item in grp_items:
                cites = item.get("citations") or []
                raw_label = str(item.get("label") or "").strip() or None
                raw_unit = str(item.get("unit") or "").strip() or None
                first_cite_label = str(cites[0].get("source_label") or "") if cites else ""
                # Never duplicate unit when it is identical to the source filename or heading.
                show_unit = (
                    raw_unit
                    if raw_unit and not under_heading and raw_unit != first_cite_label
                    else None
                )
                body = _clean_redundant_prefix(raw_label, str(item.get("text") or ""))
                cite_suffix = _format_cite_refs(cites, omit_source_name=under_heading)
                warn_suffix = (
                    " — *[Cần đối chiếu số liệu]*"
                    if item.get("verification") == "needs_review"
                    else ""
                )
                prefix = f"**{raw_label}**" if raw_label else ""
                unit_tag = f" [{show_unit}]" if show_unit else ""
                if prefix:
                    lines.append(f"- {prefix}{unit_tag}: {body}{cite_suffix}{warn_suffix}")
                elif show_unit:
                    lines.append(f"- **[{show_unit}]** {body}{cite_suffix}{warn_suffix}")
                else:
                    lines.append(f"- {body}{cite_suffix}{warn_suffix}")
        lines.append("")

    proposals = report.get("proposals") or []
    if proposals:
        lines.append("## Đề xuất phương án giải quyết (AI tham khảo)")
        lines.append(f"> **Lưu ý:** {report.get('proposals_notice', PROPOSALS_REFERENCE_NOTICE)}")
        lines.append("")
        for idx, prop in enumerate(proposals, start=1):
            horizon = prop.get("horizon") or ""
            priority = prop.get("priority") or ""
            meta_parts = [p for p in (f"Ưu tiên: {priority}" if priority else "", horizon) if p]
            meta_str = f" ({' · '.join(meta_parts)})" if meta_parts else ""
            target = prop.get("target_difficulty")
            lines.append(f"{idx}. **{prop.get('title', 'Phương án đề xuất')}**{meta_str}")
            if target:
                lines.append(f"   - *Nhắm tới khó khăn:* {target}")
            lines.append(f"   - *Đề xuất:* {prop.get('action', '')}")
        lines.append("")

    if sources:
        lines.append("## Danh mục tài liệu nguồn đã sử dụng")
        for idx, src in enumerate(sources, start=1):
            origin_label = "Kho hệ thống" if src["origin"] == "system" else "Tệp cá nhân tạm"
            lbl = str(src.get("label") or "")
            ttl = str(src.get("title") or "")
            if ttl and ttl != lbl:
                lines.append(f"{idx}. [{origin_label}] {lbl} — {ttl}")
            else:
                lines.append(f"{idx}. [{origin_label}] {lbl}")
    return "\n".join(lines).strip()


class ReportService:
    """Orchestrates source discovery, secure loading, and background Map-Reduce synthesis."""

    def __init__(
        self,
        pool: Any,
        runtime: Any,
        *,
        comprehensive_search: ComprehensiveSearch | None = None,
        store: ReportStore | None = None,
        max_ai_classification_rank: int = 3,
    ) -> None:
        self.pool = pool
        self.runtime = runtime
        self.comprehensive_search = comprehensive_search
        self.store = store or ReportStore()
        self.max_ai_classification_rank = max_ai_classification_rank

    async def discover_sources(
        self,
        principal: Principal,
        *,
        query: str,
        category_ids: list[UUID] | None = None,
        doc_types: list[str] | None = None,
        as_of_date: date | None = None,
        publication_date_from: date | None = None,
        publication_date_to: date | None = None,
        include_expired: bool = False,
        limit: int = MAX_REPORT_SOURCES,
    ) -> dict[str, Any]:
        if self.comprehensive_search is None:
            raise ReportServiceError("DATABASE_NOT_CONFIGURED", 503)
        effective_limit = max(1, min(limit, MAX_REPORT_SOURCES))
        result_set = await self.comprehensive_search.run(
            UUID(principal.id),
            ComprehensiveRequest(
                query=query,
                category_ids=category_ids or None,
                doc_types=doc_types or None,
                as_of_date=as_of_date,
                publication_date_from=publication_date_from,
                publication_date_to=publication_date_to,
                clearance_rank=principal.clearance_rank,
                include_expired=include_expired,
                rerank=False,
                ai_expand=False,
            ),
        )
        paged = await self.comprehensive_search.page(
            UUID(principal.id),
            result_set,
            page=1,
            page_size=effective_limit,
            view="documents",
            clauses_per_document=2,
            tiers=("direct", "related", "weak"),
        )
        items: list[dict[str, Any]] = []
        for doc in paged.get("documents", []):
            clauses = doc.get("clauses") or []
            snippet = ""
            if clauses:
                excerpt = clauses[0].get("excerpt") or {}
                snippet = str(excerpt.get("text") or "")[:200]
            items.append(
                {
                    "document_id": doc["document_id"],
                    "document_number": doc.get("document_number"),
                    "title": doc.get("title") or "",
                    "doc_type": doc.get("doc_type"),
                    "doc_type_label": doc.get("doc_type_label")
                    or DOC_TYPE_LABELS.get(str(doc.get("doc_type") or ""), "Văn bản"),
                    "issuing_body": doc.get("issuing_body"),
                    "publication_date": doc.get("publication_date"),
                    "classification_level": doc.get("classification_level", "THUONG"),
                    "classification_rank": int(doc.get("classification_rank") or 0),
                    "matched_clauses": int(doc.get("matched_clauses") or len(clauses)),
                    "snippet": snippet,
                }
            )
        return {
            "query": query,
            "understood": (paged.get("summary") or {}).get("understood"),
            "total_found": int((paged.get("totals") or {}).get("documents") or len(items)),
            "items": items,
        }

    async def load_system_sources(
        self,
        principal: Principal,
        document_ids: list[UUID],
        *,
        as_of_date: date,
        include_expired: bool = False,
    ) -> list[ReportSourceBundle]:
        """Load approved, verified, RLS-permitted documents and citable nodes."""
        if not document_ids:
            return []
        if self.pool is None:
            raise ReportServiceError("DATABASE_NOT_CONFIGURED", 503)

        unique_ids = list(dict.fromkeys(document_ids))
        async with self.pool.acquire() as conn, conn.transaction():
            await set_user_security_context(
                conn, principal.id, clearance_rank=principal.clearance_rank
            )
            doc_rows = await conn.fetch(
                """
                SELECT d.id AS document_id,
                       d.document_number,
                       d.title,
                       d.doc_type,
                       d.issuing_body,
                       d.classification_rank,
                       dv.id AS version_id,
                       dv.publication_date
                FROM documents d
                JOIN LATERAL (
                    SELECT v.id, v.publication_date
                    FROM document_versions v
                    JOIN source_provenance sp
                      ON sp.document_version_id = v.id
                     AND sp.verified_at IS NOT NULL
                    WHERE v.document_id = d.id
                      AND v.review_status = 'approved'
                      AND v.retired_at IS NULL
                      AND (v.valid_from IS NULL OR v.valid_from <= $2::date)
                      AND ($4::boolean OR v.valid_to IS NULL OR v.valid_to >= $2::date)
                    ORDER BY v.version_number DESC
                    LIMIT 1
                ) dv ON TRUE
                WHERE d.id = ANY($1::uuid[])
                  AND d.deleted_at IS NULL
                  AND d.suspended_at IS NULL
                  AND d.classification_rank <= $3::int
                """,
                unique_ids,
                as_of_date,
                int(principal.clearance_rank),
                bool(include_expired),
            )
            by_doc_id = {row["document_id"]: row for row in doc_rows}
            if len(by_doc_id) != len(unique_ids):
                # Anti-oracle: unauthorized, suspended, deleted, or missing all return 404.
                raise ReportServiceError("REPORT_DOCUMENT_NOT_FOUND", 404)

            version_ids = [by_doc_id[doc_id]["version_id"] for doc_id in unique_ids]
            node_rows = await conn.fetch(
                """
                SELECT n.id AS node_id,
                       n.document_id,
                       n.document_version_id,
                       COALESCE(n.citation_label, n.label_original, 'Đoạn nội dung') AS label,
                       n.heading,
                       n.text_original,
                       n.page_start,
                       n.path
                FROM document_nodes n
                WHERE n.document_version_id = ANY($1::uuid[])
                  AND n.review_status = 'approved'
                  AND node_source_text_valid(n.id)
                ORDER BY n.document_id, n.page_start NULLS LAST, n.path COLLATE "C", n.id
                """,
                version_ids,
            )

        nodes_by_doc: dict[UUID, list[Any]] = {doc_id: [] for doc_id in unique_ids}
        for nrow in node_rows:
            nodes_by_doc.setdefault(nrow["document_id"], []).append(nrow)

        bundles: list[ReportSourceBundle] = []
        for idx, doc_id in enumerate(unique_ids, start=1):
            drow = by_doc_id[doc_id]
            doc_num = drow["document_number"]
            doc_type = str(drow["doc_type"] or "")
            type_label = DOC_TYPE_LABELS.get(doc_type, "Văn bản")
            label = f"{type_label} {doc_num}" if doc_num else (drow["title"] or type_label)
            pub_date = (
                drow["publication_date"].isoformat()
                if drow["publication_date"] is not None
                else None
            )
            chunks: list[SourceChunk] = []
            for n_idx, nrow in enumerate(nodes_by_doc.get(doc_id, []), start=1):
                text_orig = str(nrow["text_original"] or "").strip()
                if not text_orig:
                    continue
                node_id = str(nrow["node_id"])
                page_no = nrow["page_start"]
                loc = str(nrow["label"] or f"Mục {n_idx}")
                if page_no is not None and f"trang {page_no}" not in loc.lower():
                    loc = f"{loc} · Tr.{page_no}"
                chunks.append(
                    SourceChunk(
                        chunk_id=f"sys_{idx}_{n_idx}",
                        location=loc,
                        heading=str(nrow["heading"] or nrow["label"] or label),
                        text=text_orig,
                        is_table=False,
                        viewer_url=f"/api/v1/citations/ev_{node_id}/pdf",
                    )
                )
            bundles.append(
                ReportSourceBundle(
                    source_id=f"sys_{doc_id}",
                    origin="system",
                    label=label,
                    title=str(drow["title"] or label),
                    doc_type_label=type_label,
                    issuing_body=drow["issuing_body"],
                    publication_date=pub_date,
                    classification_rank=int(drow["classification_rank"] or 0),
                    document_id=str(doc_id),
                    chunks=tuple(chunks),
                )
            )
        return bundles

    def build_temp_sources(
        self, principal_id: str, temp_file_ids: list[str]
    ) -> list[ReportSourceBundle]:
        bundles: list[ReportSourceBundle] = []
        seen: set[str] = set()
        for idx, file_id in enumerate(temp_file_ids, start=1):
            if file_id in seen:
                continue
            seen.add(file_id)
            rec: TempUploadRecord | None = self.store.get_temp_file(file_id, principal_id)
            if rec is None:
                raise ReportServiceError("REPORT_TEMP_FILE_NOT_FOUND", 404)
            ext = rec.extracted
            chunks = tuple(
                SourceChunk(
                    chunk_id=f"tmp_{idx}_{s_idx}",
                    location=sec.location,
                    heading=sec.heading,
                    text=sec.text,
                    is_table=sec.is_table,
                    viewer_url=None,
                )
                for s_idx, sec in enumerate(ext.sections, start=1)
            )
            bundles.append(
                ReportSourceBundle(
                    source_id=rec.file_id,
                    origin="personal_temp",
                    label=ext.filename,
                    title=ext.filename,
                    doc_type_label=f"Tệp tạm ({ext.file_format.upper()})",
                    issuing_body=None,
                    publication_date=None,
                    classification_rank=0,
                    document_id=None,
                    chunks=chunks,
                    warnings=ext.warnings,
                )
            )
        return bundles

    def start_run(
        self,
        *,
        principal: Principal,
        prompt: str,
        include_proposals: bool,
        system_sources: list[ReportSourceBundle],
        temp_sources: list[ReportSourceBundle],
    ) -> ReportRunRecord:
        total = len(system_sources) + len(temp_sources)
        if total == 0:
            raise ReportServiceError("REPORT_NO_SOURCES", 422)
        if total > MAX_REPORT_SOURCES:
            raise ReportServiceError("REPORT_TOO_MANY_SOURCES", 422)

        run = self.store.create_run(
            principal_id=principal.id,
            prompt=prompt,
            include_proposals=include_proposals,
            system_source_count=len(system_sources),
            temp_source_count=len(temp_sources),
        )
        all_sources = [*system_sources, *temp_sources]
        run.task = asyncio.create_task(
            self._execute_run(run, principal, all_sources),
            name=f"report-run-{run.run_id}",
        )
        return run

    async def _generate_report_stage(
        self,
        messages: list[dict[str, str]],
        *,
        principal_id: str,
        document_ids: list[str],
        parse: Any,
        accept: Any,
    ) -> Any:
        """Use the dedicated ``report`` stage first; fall back to ``summarize`` if unassigned."""
        outcome = await self.runtime.generate(
            "report",
            messages,
            principal_id=principal_id,
            document_ids=document_ids,
            parse=parse,
            accept=accept,
        )
        if outcome.content is None and outcome.error_code == "ai_unavailable":
            return await self.runtime.generate(
                "summarize",
                messages,
                principal_id=principal_id,
                document_ids=document_ids,
                parse=parse,
                accept=accept,
            )
        return outcome

    async def _execute_run(
        self,
        run: ReportRunRecord,
        principal: Principal,
        sources: list[ReportSourceBundle],
    ) -> None:
        run.status = "running"
        max_rank = max((s.classification_rank for s in sources), default=0)
        ai_disabled = max_rank > self.max_ai_classification_rank
        ai_available = self.runtime is not None and not ai_disabled
        ai_used = False
        model_notice: str | None = None
        if ai_disabled:
            model_notice = (
                "Phạm vi chứa tài liệu vượt ngưỡng độ mật được phép gửi sang AI; "
                "hệ thống chỉ chạy tổng hợp trích xuất xác định tại chỗ."
            )
        elif self.runtime is None:
            model_notice = "Chưa cấu hình mô hình AI; hiển thị kết quả trích xuất xác định."

        mapped_list: list[dict[str, Any]] = []
        selected_by_source: dict[str, list[SourceChunk]] = {}
        chunk_lookup: dict[str, tuple[ReportSourceBundle, SourceChunk]] = {}
        corpus_by_source: dict[str, str] = {}
        consecutive_timeouts = 0
        ai_circuit_open = False
        ai_map_succeeded = 0
        ai_reduce_succeeded = False

        try:
            for idx, source in enumerate(sources, start=1):
                if run.cancel_requested:
                    run.status = "cancelled"
                    run.completed_at = datetime.now(UTC)
                    return
                run.current_step = f"Đang phân tích ({idx}/{len(sources)}): {source.label}"
                selected = select_relevant_chunks(source.chunks, run.prompt)
                selected_by_source[source.source_id] = selected
                for chunk in selected:
                    chunk_lookup[chunk.chunk_id] = (source, chunk)
                corpus_by_source[source.source_id] = "\n".join(c.text for c in selected)

                mapped: dict[str, Any] | None = None
                if ai_available and not ai_circuit_open and selected:
                    messages = _map_messages(run.prompt, source, selected)
                    doc_ids = [source.document_id] if source.document_id else []
                    try:
                        outcome = await self._generate_report_stage(
                            messages,
                            principal_id=principal.id,
                            document_ids=doc_ids,
                            parse=_extract_json_object,
                            accept=_accept_map_payload,
                        )
                        if isinstance(outcome.content, dict):
                            mapped = {
                                **outcome.content,
                                "source_id": source.source_id,
                            }
                            # Preserve deterministic Markdown table if source had structured tables.
                            for chk in selected:
                                if chk.is_table:
                                    parsed_tbl = _extract_markdown_table_data(chk.text)
                                    if parsed_tbl is not None:
                                        cols, rows = parsed_tbl
                                        mapped.setdefault(
                                            "table",
                                            {
                                                "title": chk.heading or source.label,
                                                "columns": cols,
                                                "rows": rows,
                                                "location": chk.location,
                                            },
                                        )
                                        break
                            ai_used = True
                            ai_map_succeeded += 1
                            consecutive_timeouts = 0
                        else:
                            if outcome.error_code == "ai_timeout":
                                consecutive_timeouts += 1
                                if consecutive_timeouts >= _CONSECUTIVE_TIMEOUT_TRIP:
                                    ai_circuit_open = True
                                    model_notice = (
                                        "Mô hình AI cục bộ phản hồi quá chậm (timeout liên tiếp); "
                                        "hệ thống đã tự động chuyển các phần còn lại sang trích "
                                        "xuất xác định có cấu trúc để tránh chờ quá lâu."
                                    )
                            elif outcome.error_code and model_notice is None:
                                model_notice = (
                                    "Mô hình AI phản hồi chưa đạt ở một số tài liệu; "
                                    "hệ thống đã bổ sung trích xuất trực tiếp từ nguồn."
                                )
                    except Exception:
                        _LOG.warning(
                            "Report map stage fallback for source %s", source.source_id
                        )
                        if model_notice is None:
                            model_notice = (
                                "Không kết nối được mô hình AI cục bộ; "
                                "đang hiển thị trích xuất xác định trực tiếp từ nguồn."
                            )
                if mapped is None:
                    mapped = _deterministic_map_source(source, selected, run.prompt)
                mapped_list.append(mapped)
                run.progress_done = idx

            if run.cancel_requested:
                run.status = "cancelled"
                run.completed_at = datetime.now(UTC)
                return

            run.current_step = "Đang tổng hợp báo cáo chung và đối chiếu số liệu…"
            reduced: dict[str, Any] | None = None
            if ai_available and not ai_circuit_open and mapped_list:
                reduce_msgs = _reduce_messages(
                    run.prompt,
                    run.include_proposals,
                    mapped_list,
                )
                sys_doc_ids = [s.document_id for s in sources if s.document_id]
                try:
                    outcome = await self._generate_report_stage(
                        reduce_msgs,
                        principal_id=principal.id,
                        document_ids=sys_doc_ids,
                        parse=_extract_json_object,
                        accept=_accept_reduce_payload,
                    )
                    if isinstance(outcome.content, dict):
                        reduced = outcome.content
                        ai_used = True
                        ai_reduce_succeeded = True
                    elif model_notice is None:
                        if outcome.error_code == "ai_timeout":
                            model_notice = (
                                "Bước tổng hợp chung bằng AI bị quá thời gian chờ; "
                                "hệ thống đã ghép báo cáo trực tiếp từ dữ liệu đã trích xuất."
                            )
                        else:
                            model_notice = (
                                "Bước tổng hợp chung bằng AI chưa trả về kết quả hợp lệ; "
                                "hệ thống đã ghép báo cáo trực tiếp từ dữ liệu đã trích xuất."
                            )
                except Exception:
                    _LOG.warning("Report reduce stage fell back to deterministic synthesis")
                    if model_notice is None:
                        model_notice = (
                            "Bước tổng hợp chung bằng AI gặp lỗi kết nối; "
                            "hệ thống đã ghép báo cáo trực tiếp từ dữ liệu đã trích xuất."
                        )

            report = self._assemble_report(
                run=run,
                sources=sources,
                selected_by_source=selected_by_source,
                chunk_lookup=chunk_lookup,
                corpus_by_source=corpus_by_source,
                mapped_list=mapped_list,
                reduced=reduced,
                ai_used=ai_used,
                ai_disabled=ai_disabled,
                model_notice=model_notice,
                ai_stats={
                    "map_succeeded": ai_map_succeeded,
                    "map_total": len(sources),
                    "reduce_succeeded": ai_reduce_succeeded,
                    "circuit_broken": ai_circuit_open,
                },
            )
            run.result = report
            run.progress_done = run.progress_total
            run.status = "completed"
            run.current_step = "Đã hoàn tất báo cáo tổng hợp."
            run.completed_at = datetime.now(UTC)
        except asyncio.CancelledError:
            run.status = "cancelled"
            run.current_step = "Đã dừng tổng hợp theo yêu cầu."
            run.completed_at = datetime.now(UTC)
            raise
        except Exception:
            _LOG.exception("Report synthesis run %s failed", run.run_id)
            run.status = "failed"
            run.error_code = "REPORT_SYNTHESIS_FAILED"
            run.error_message = "Không thể hoàn tất tổng hợp báo cáo do lỗi xử lý."
            run.completed_at = datetime.now(UTC)

    def _assemble_report(
        self,
        *,
        run: ReportRunRecord,
        sources: list[ReportSourceBundle],
        selected_by_source: dict[str, list[SourceChunk]],
        chunk_lookup: dict[str, tuple[ReportSourceBundle, SourceChunk]],
        corpus_by_source: dict[str, str],
        mapped_list: list[dict[str, Any]],
        reduced: dict[str, Any] | None,
        ai_used: bool,
        ai_disabled: bool,
        model_notice: str | None,
        ai_stats: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        source_by_id = {s.source_id: s for s in sources}
        all_corpus = "\n".join(corpus_by_source.values())

        def _build_citation_from_source_id(
            sid: str,
            hint_chunk_id: str | None = None,
            match_text: str | None = None,
        ) -> dict[str, Any] | None:
            if hint_chunk_id and hint_chunk_id in chunk_lookup:
                src, chk = chunk_lookup[hint_chunk_id]
                return {
                    "source_id": src.source_id,
                    "origin": src.origin,
                    "source_label": src.label,
                    "location": chk.location,
                    "quote_snippet": _clean_snippet(chk.text),
                    "viewer_url": chk.viewer_url,
                }
            src_opt = source_by_id.get(sid)
            if src_opt is None:
                return None
            chunks = selected_by_source.get(sid) or list(src_opt.chunks[:1])
            chk_opt = (
                _best_matching_chunk(chunks, match_text)
                if match_text and chunks
                else (chunks[0] if chunks else None)
            )
            return {
                "source_id": src_opt.source_id,
                "origin": src_opt.origin,
                "source_label": src_opt.label,
                "location": chk_opt.location if chk_opt else "Toàn văn",
                "quote_snippet": _clean_snippet(chk_opt.text) if chk_opt else "",
                "viewer_url": chk_opt.viewer_url if chk_opt else None,
            }

        section_titles = {
            "highlights": "Hiện trạng & Nội dung trọng tâm",
            "strengths": "Thuận lợi & Kết quả đạt được",
            "difficulties": "Khó khăn, tồn tại & Hạn chế",
            "source_directions": "Phương hướng, kiến nghị đã nêu trong báo cáo gốc",
        }

        sections_out: list[dict[str, Any]] = []
        checked_count = 0
        needs_review_count = 0

        if reduced is not None and isinstance(reduced.get("sections"), list):
            for raw_sec in reduced["sections"]:
                if not isinstance(raw_sec, dict):
                    continue
                sec_key = str(raw_sec.get("key") or "highlights")
                sec_title = str(
                    raw_sec.get("title") or section_titles.get(sec_key, "Nội dung tổng hợp")
                )
                raw_items = raw_sec.get("items")
                if not isinstance(raw_items, list):
                    continue
                built_items: list[dict[str, Any]] = []
                for raw_item in raw_items:
                    if not isinstance(raw_item, dict):
                        continue
                    text = str(raw_item.get("text") or "").strip()
                    if not text:
                        continue
                    raw_sids = raw_item.get("source_ids")
                    sids = (
                        [str(x) for x in raw_sids if str(x) in source_by_id]
                        if isinstance(raw_sids, list)
                        else []
                    )
                    raw_cids = raw_item.get("chunk_ids")
                    cids = (
                        [str(x) for x in raw_cids if str(x) in chunk_lookup]
                        if isinstance(raw_cids, list)
                        else []
                    )
                    citations: list[dict[str, Any]] = []
                    cited_sources: set[str] = set()
                    for cid in cids[:4]:
                        c = _build_citation_from_source_id(chunk_lookup[cid][0].source_id, cid)
                        if c is not None:
                            citations.append(c)
                            cited_sources.add(c["source_id"])
                    for sid in sids[:4]:
                        if sid in cited_sources:
                            continue
                        c = _build_citation_from_source_id(sid, match_text=text)
                        if c is not None:
                            citations.append(c)
                            cited_sources.add(sid)
                    check_corpus = (
                        "\n".join(corpus_by_source.get(sid, "") for sid in cited_sources)
                        or all_corpus
                    )
                    ver_state, note = _verify_numbers_against_source(text, check_corpus)
                    if not citations and ver_state == "checked":
                        ver_state = "needs_review"
                        note = "Chưa gắn mã nguồn cụ thể; cần đối chiếu trực tiếp tài liệu gốc."
                    if ver_state == "checked":
                        checked_count += 1
                    else:
                        needs_review_count += 1
                    built_items.append(
                        {
                            "label": str(raw_item.get("label") or "").strip() or None,
                            "unit": str(raw_item.get("unit") or "").strip() or None,
                            "text": text,
                            "citations": citations,
                            "verification": ver_state,
                            "check_note": note,
                        }
                    )
                if built_items:
                    sections_out.append(
                        {"key": sec_key, "title": sec_title, "items": built_items}
                    )

        # Fallback: assemble sections deterministically from mapped sources,
        # deduplicating identical/near-identical statements across documents.
        if not sections_out:
            for key in ("highlights", "strengths", "difficulties", "source_directions"):
                built_items = []
                dedup_index: dict[str, dict[str, Any]] = {}
                for mapped in mapped_list:
                    sid = str(mapped.get("source_id") or "")
                    unit = str(mapped.get("unit_label") or "").strip() or None
                    raw_items = mapped.get(key)
                    if not isinstance(raw_items, list):
                        continue
                    for item in raw_items:
                        if not isinstance(item, dict):
                            continue
                        text = str(item.get("text") or "").strip()
                        if not text:
                            continue
                        hint_cid = (
                            str(item.get("chunk_id"))
                            if item.get("chunk_id") is not None
                            else None
                        )
                        cite = _build_citation_from_source_id(sid, hint_cid)
                        dedup_key = fold_text(text)[:110]
                        existing = dedup_index.get(dedup_key)
                        if existing is not None:
                            if cite is not None and all(
                                c.get("source_id") != cite["source_id"]
                                for c in existing["citations"]
                            ):
                                if len(existing["citations"]) < 4:
                                    existing["citations"].append(cite)
                            continue
                        ver_state, note = _verify_numbers_against_source(
                            text, corpus_by_source.get(sid, all_corpus)
                        )
                        if ver_state == "checked":
                            checked_count += 1
                        else:
                            needs_review_count += 1
                        built_entry: dict[str, Any] = {
                            "label": str(item.get("label") or "").strip() or None,
                            "unit": unit,
                            "text": text,
                            "citations": [cite] if cite else [],
                            "verification": ver_state,
                            "check_note": note,
                        }
                        dedup_index[dedup_key] = built_entry
                        built_items.append(built_entry)
                if built_items:
                    sections_out.append(
                        {"key": key, "title": section_titles[key], "items": built_items}
                    )

        # Metrics table: prefer reduced structured table, else first extracted Markdown table.
        metrics_table: dict[str, Any] | None = None
        if reduced is not None and isinstance(reduced.get("metrics_table"), dict):
            mt = reduced["metrics_table"]
            cols = mt.get("columns")
            rows = mt.get("rows")
            if isinstance(cols, list) and isinstance(rows, list) and cols and rows:
                metrics_table = {
                    "title": str(mt.get("title") or "Bảng tổng hợp số liệu"),
                    "columns": [str(c) for c in cols],
                    "rows": [
                        [str(cell) for cell in r[: len(cols)]]
                        for r in rows[:30]
                        if isinstance(r, list)
                    ],
                }
        if metrics_table is None:
            metrics_table = _merge_fallback_tables(mapped_list)

        # AI proposals (strictly separated reference block; omitted if AI blocked by clearance).
        proposals_out: list[dict[str, Any]] = []
        if run.include_proposals and not ai_disabled and reduced is not None:
            raw_props = reduced.get("proposals")
            if isinstance(raw_props, list):
                for prop in raw_props[:6]:
                    if not isinstance(prop, dict):
                        continue
                    action = str(prop.get("action") or "").strip()
                    if not action or not has_valid_vietnamese_diacritics(action):
                        continue
                    proposals_out.append(
                        {
                            "target_difficulty": str(
                                prop.get("target_difficulty") or ""
                            ).strip() or None,
                            "title": str(prop.get("title") or "Phương án đề xuất").strip(),
                            "action": action,
                            "horizon": str(prop.get("horizon") or "trung hạn").strip(),
                            "priority": str(prop.get("priority") or "trung bình").strip(),
                        }
                    )

        sys_count = sum(1 for s in sources if s.origin == "system")
        tmp_count = sum(1 for s in sources if s.origin == "personal_temp")
        scope_parts: list[str] = []
        if sys_count:
            scope_parts.append(f"{sys_count} văn bản từ Kho hệ thống")
        if tmp_count:
            scope_parts.append(f"{tmp_count} tệp cá nhân tạm")
        scope_summary = (
            f"Tổng hợp từ {len(sources)} tài liệu ({' + '.join(scope_parts)})."
        )

        title = (
            str(reduced.get("title")).strip()
            if reduced is not None and isinstance(reduced.get("title"), str)
            and reduced["title"].strip()
            else f"Báo cáo tổng hợp: {_truncate_words(run.prompt, 110)}"
        )
        if (
            reduced is not None
            and isinstance(reduced.get("overview"), str)
            and reduced["overview"].strip()
        ):
            overview = str(reduced["overview"]).strip()
        else:
            overview_lines: list[str] = [
                (
                    f"Báo cáo tổng hợp {checked_count + needs_review_count} nội dung trọng tâm "
                    f"từ {len(sources)} tài liệu nguồn theo các nhóm: "
                    + ", ".join(sec["title"] for sec in sections_out)
                    + "."
                )
                if sections_out
                else scope_summary
            ]
            for idx_m, m in enumerate(mapped_list, start=1):
                raw_sum = str(m.get("summary") or "").strip()
                if not raw_sum:
                    continue
                unit_lbl = str(m.get("unit_label") or f"Tài liệu {idx_m}").strip()
                # Strip redundant filename prefix if already embedded in summary
                if raw_sum.startswith(f"{unit_lbl}:"):
                    raw_sum = raw_sum[len(unit_lbl) + 1 :].strip()
                overview_lines.append(f"- **[{idx_m}] {unit_lbl}:** {raw_sum}")
            overview = "\n".join(overview_lines)

        sources_view = [
            {
                "source_id": src.source_id,
                "origin": src.origin,
                "label": src.label,
                "title": src.title,
                "doc_type_label": src.doc_type_label,
                "issuing_body": src.issuing_body,
                "publication_date": src.publication_date,
                "document_id": src.document_id,
                "chunks_used": len(selected_by_source.get(src.source_id, [])),
                "warnings": list(src.warnings),
                "preview_chunks": [
                    {
                        "location": c.location,
                        "heading": c.heading,
                        "snippet": _clean_snippet(c.text),
                        "is_table": c.is_table,
                        "viewer_url": c.viewer_url,
                    }
                    for c in selected_by_source.get(src.source_id, [])[:4]
                ],
            }
            for src in sources
        ]

        report: dict[str, Any] = {
            "title": title,
            "scope_summary": scope_summary,
            "overview": overview,
            "metrics_table": metrics_table,
            "sections": sections_out,
            "proposals": proposals_out,
            "proposals_notice": PROPOSALS_REFERENCE_NOTICE,
            "sources": sources_view,
            "verification_summary": {
                "checked": checked_count,
                "needs_review": needs_review_count,
                "total": checked_count + needs_review_count,
            },
            "ai_used": ai_used,
            "ai_disabled_by_classification": ai_disabled,
            "ai_stats": ai_stats
            or {
                "map_succeeded": 0,
                "map_total": len(sources),
                "reduce_succeeded": reduced is not None,
                "circuit_broken": False,
            },
            "model_notice": model_notice,
        }
        report["markdown_export"] = _render_markdown_report(report)
        return report
