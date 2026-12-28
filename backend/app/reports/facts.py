"""Domain-agnostic structured quantitative fact extraction from tables and prose."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..vietnamese_nlp.unicode_norm import fold_text
from .extractors import pipe_cells

ApproxKind = Literal["exact", "gt", "lt", "approx"]
FactScope = Literal["entity", "sub_unit", "national"]

# Use digit boundaries rather than \b so underscore-delimited filenames like *_2024.pdf match.
_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_DATE_RE = re.compile(r"\b\d{1,2}\s*[-–/]\s*\d{1,2}(?:\s*/\s*(?:19|20)?\d{2})?\b")
_RATIO_RE = re.compile(r"\b\d+\s*/\s*\d+\b")
_NATIONAL_CUE_RE = re.compile(
    r"(?<![0-9a-z])(?:ca nuoc|toan quoc|binh quan ca nuoc|"
    r"trung binh ca nuoc|chung ca nuoc)(?![0-9a-z])"
)
# Exclude compound words whose folded form ends with "truong" (tăng trưởng, thị trường,
# môi trường, hiệu trưởng, thủ trưởng) so they are never misclassified as "trường" (school).
_SUB_UNIT_NOUN_PAT = (
    r"(?:(?<!tang\s)(?<!thi\s)(?<!moi\s)(?<!hieu\s)(?<!thu\s)truong"
    r"|don\s+vi|co\s+so|xa|phuong|huyen|doanh\s+nghiep|lop|nhom)"
)
_SUB_UNIT_THRESHOLD_RE = re.compile(
    rf"(?:(?:\d+\s*/\s*\d+|\d+)\s+{_SUB_UNIT_NOUN_PAT}\b"
    rf"|\b{_SUB_UNIT_NOUN_PAT}\s+(?:dat|co\s+ty\s+le|tot\s+nghiep)\b)",
    re.IGNORECASE,
)
_TABLE_SEP_RE = re.compile(r"^[\s|:-]+$")
_SOURCE_TAIL_RE = re.compile(r"(?:\.\s*|\s+)Nguồn\s*:\s*.*$", re.IGNORECASE)
_DOC_CODE_RE = re.compile(r"\b\d+/[A-Za-zÀ-ỹĐđ0-9_-]+")

# General Vietnamese units & measurement nouns (domain-agnostic).
_UNIT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"điểm\s+phần\s+trăm|diem\s+phan\s+tram", "điểm %"),
    (r"%", "%"),
    (r"tỷ\s*đồng|ty\s*dong", "tỷ đồng"),
    (r"triệu\s*đồng|trieu\s*dong", "triệu đồng"),
    (r"nghìn\s*đồng|nghin\s*dong", "nghìn đồng"),
    (r"đồng|dong", "đồng"),
    (r"điểm\s*10|diem\s*10|bài\s*thi\s*đạt\s*điểm\s*10|bai\s*thi\s*dat\s*diem\s*10", "điểm 10"),
    (r"điểm\s*thi|diem\s*thi", "điểm thi"),
    (r"bài\s*thi|bai\s*thi", "bài thi"),
    (r"thí\s*sinh|thi\s*sinh", "thí sinh"),
    (r"học\s*sinh|hoc\s*sinh", "học sinh"),
    (r"trường|truong", "trường"),
    (r"môn\s*thi|mon\s*thi|môn|mon", "môn"),
    (r"điểm|diem", "điểm"),
    (r"vụ\s*việc|vu\s*viec|vụ|vu", "vụ"),
    (r"đối\s*tượng|doi\s*tuong", "đối tượng"),
    (r"người|nguoi", "người"),
    (r"hộ|ho", "hộ"),
    (r"ca", "ca"),
    (r"dự\s*án|du\s*an", "dự án"),
    (r"công\s*trình|cong\s*trinh", "công trình"),
    (r"đơn\s*vị|don\s*vi", "đơn vị"),
    (r"ha|hecta", "ha"),
    (r"km2|km²", "km²"),
    (r"km", "km"),
    (r"tấn|tan", "tấn"),
    (r"tỷ|ty", "tỷ"),
    (r"triệu|trieu", "triệu"),
)

_UNIT_REGEX_ALT = "|".join(f"(?:{pat})" for pat, _ in _UNIT_PATTERNS)
_NUMBER_EXPR_RE = re.compile(
    rf"(?P<approx>(?:hơn|trên|dưới|gần|khoảng|xấp\s*xỉ|tối\s*thiểu|tối\s*đa|"
    rf"hon|tren|duoi|gan|khoang|xap\s*xi|>|<|~|≈)\s*)?"
    rf"(?P<num>\d+(?:[.,]\d+)*)"
    rf"(?:\s*(?P<unit>{_UNIT_REGEX_ALT})(?![0-9A-Za-zÀ-ỹĐđ]))?",
    re.IGNORECASE,
)

_METRIC_NOISE_WORDS: frozenset[str] = frozenset(
    {
        "nam", "cua", "tai", "o", "la", "dat", "co", "duoc", "ghi", "nhan",
        "theo", "trong", "ky", "so", "voi", "cac", "nhung", "va", "hay",
        "cung", "tong", "cong", "bo", "danh", "sach", "cong", "chinh", "thuc",
    }
)


@dataclass(frozen=True)
class NumericFact:
    """One grounded quantitative observation extracted from a source table or sentence."""

    fact_id: str
    entity: str
    metric: str
    metric_norm: str
    period: str | None
    value: float
    display_value: str
    unit: str
    approx: ApproxKind
    confidence: float
    source_id: str
    source_label: str
    chunk_id: str
    location: str
    quote: str
    viewer_url: str | None = None
    page: int | None = None
    source_format: str = "pdf"
    scope: FactScope = "entity"
    source_title: str = ""
    indicator_row: bool = False


def parse_vietnamese_number(raw: str) -> float | None:
    """Parse Vietnamese and international formatted numbers (e.g. 99,8 / 136.000 / 12.345,6)."""
    s = raw.strip()
    if not s or not any(ch.isdigit() for ch in s):
        return None
    # Case 1: Both '.' and ',' present -> determine which is decimal separator by position.
    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) in {1, 2, 3} and not (
            len(parts[1]) == 3 and len(parts[0]) >= 1 and int(parts[0]) >= 100
        ):
            s = f"{parts[0]}.{parts[1]}"
        elif all(len(p) == 3 for p in parts[1:]):
            s = "".join(parts)
        else:
            s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        # Vietnamese thousand separator: e.g. 136.000, 1.250.000, 10.000
        if len(parts) >= 2 and all(len(p) == 3 for p in parts[1:]) and len(parts[0]) <= 3:
            s = "".join(parts)
    try:
        return float(s)
    except ValueError:
        return None


def format_vietnamese_number(value: float, unit: str = "") -> str:
    """Format a float cleanly in Vietnamese style (comma decimal, dot thousands)."""
    if abs(value - round(value)) < 1e-6:
        int_str = f"{int(round(value)):,}".replace(",", ".")
        num_str = int_str
    else:
        rounded = round(value, 2)
        if abs(rounded - round(rounded, 1)) < 1e-6:
            num_str = f"{rounded:.1f}".replace(".", ",")
        else:
            num_str = f"{rounded:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    if not unit:
        return num_str
    if unit == "%":
        return f"{num_str}%"
    return f"{num_str} {unit}"


def _classify_approx(prefix: str | None) -> ApproxKind:
    if not prefix:
        return "exact"
    p = fold_text(prefix).strip()
    if any(k in p for k in (">", "hon", "tren", "toi thieu")):
        return "gt"
    if any(k in p for k in ("<", "duoi", "toi da")):
        return "lt"
    if any(k in p for k in ("~", "≈", "gan", "khoang", "xap xi")):
        return "approx"
    return "exact"


def _normalize_unit(raw_unit: str | None) -> str:
    if not raw_unit:
        return ""
    folded = fold_text(raw_unit).strip()
    for pat, canonical in _UNIT_PATTERNS:
        if re.fullmatch(pat, folded, flags=re.IGNORECASE):
            return canonical
    return raw_unit.strip().lower()


def _normalize_metric(label: str, entity: str = "") -> str:
    """Normalize a metric label for cross-source matching (strip entity/years/noise)."""
    folded = fold_text(label)
    folded = _YEAR_RE.sub(" ", folded)
    if entity:
        ent_folded = fold_text(entity)
        if ent_folded and len(ent_folded) >= 3:
            folded = folded.replace(ent_folded, " ")
    tokens = [
        tok
        for tok in re.findall(r"[0-9a-z]+", folded)
        if len(tok) >= 2 and tok not in _METRIC_NOISE_WORDS
    ]
    return " ".join(tokens[:10])


def _default_entity_for_source(source: Any) -> str:
    """Infer a concise human-readable entity label from source metadata (no hardcoded list)."""
    issuing = str(getattr(source, "issuing_body", "") or "").strip()
    if issuing:
        return issuing
    chunks = getattr(source, "chunks", ()) or ()
    # 1. Explicit metadata lines like "Địa phương: ...", "Đơn vị: ..."
    for chk in chunks[:3]:
        for ln in str(getattr(chk, "text", "") or "").splitlines()[:10]:
            m = re.match(
                r"^(?:Địa\s*phương|Đơn\s*vị|Cơ\s*quan|Tỉnh|Thành\s*phố)\s*:\s*(.{2,60})$",
                ln.strip(),
                flags=re.IGNORECASE,
            )
            if m:
                val = m.group(1).split("|")[0].strip(" .;,")
                if val:
                    return val
    # 2. Structural heading/title cue like "Thông tin ghi nhận tại <X>" or "... của <X> năm 2025".
    for chk in chunks[:4]:
        head = str(getattr(chk, "heading", "") or "").strip()
        m_h = re.search(
            r"(?:tại|của)\s+([A-ZÀ-ỸĐ][^\n.,;:|()]{1,45}?)(?:\s+năm\s+(?:19|20)\d{2}|\s*$)",
            head,
        )
        if m_h:
            cand = m_h.group(1).strip(" .;,:-")
            if len(cand) >= 2 and not _NATIONAL_CUE_RE.search(fold_text(cand)):
                return cand
    label = str(getattr(source, "label", "") or getattr(source, "title", "") or "").strip()
    stem = Path(label).stem if "." in label else label
    cleaned = re.sub(r"[_-]+", " ", stem).strip()
    return cleaned[:60] or "Nguồn"


def _default_period_for_source(source: Any) -> str | None:
    # Publication can be years later than the reporting period.
    for field_name in ("title", "label"):
        raw = str(getattr(source, field_name, "") or "")
        m = _YEAR_RE.search(raw)
        if m:
            return m.group(1)
    chunks = getattr(source, "chunks", ()) or ()
    for chk in chunks[:2]:
        m_c = _YEAR_RE.search(str(getattr(chk, "heading", "") or ""))
        if m_c:
            return m_c.group(1)
    return None


def _parse_markdown_table(
    text: str, *, reviewed_pdf: bool = False,
) -> tuple[list[str], list[list[str]]] | None:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 3:
        return None
    def columns(line: str) -> list[str]:
        return pipe_cells(line)

    header = columns(lines[0])
    if len(header) < 2:
        return None
    if not _TABLE_SEP_RE.match(lines[1]):
        return None
    rows: list[list[str]] = []
    for ln in lines[2:]:
        cells = columns(ln)
        if len(cells) < 2:
            continue
        while len(cells) < len(header):
            cells.append("")
        rows.append(cells[: len(header)])
    return (header, rows) if rows else None


def _parse_value_cell(
    cell: str,
    header_hint: str = "",
) -> tuple[float, str, ApproxKind, str] | None:
    """Parse a single table cell into (value, unit, approx, display_value)."""
    clean = cell.strip()
    if not clean or _DATE_RE.fullmatch(clean) or _RATIO_RE.fullmatch(clean):
        return None
    # Notes may contain another period, a historical value or a range.
    # Prefer a measured quantity over a number embedded in a description.
    main = clean.partition("(")[0].strip()
    if re.search(r"\d\s*[-–]\s*\d", main):
        return None
    matches = list(_NUMBER_EXPR_RE.finditer(main))
    measured = [item for item in matches if item.group("unit")]
    if len(measured) > 1 or not matches:
        return None
    m = measured[0] if measured else matches[0]
    if not measured and m.start() and not m.group("approx") and main[m.end():].strip():
        return None
    raw_num = m.group("num")
    # Skip standalone 4-digit year values unless accompanied by a unit.
    if not m.group("unit") and _YEAR_RE.fullmatch(raw_num):
        return None
    val = parse_vietnamese_number(raw_num)
    if val is None:
        return None
    approx = _classify_approx(m.group("approx"))
    unit = _normalize_unit(m.group("unit"))
    # Preserve compound units as written in the cell, including currencies
    # and counts not in the prose normalizer. Never borrow from the next cell.
    suffix = main[m.end("num"):].strip()
    if unit != "%" and re.fullmatch(r"[^\W\d_]+(?:\s+[^\W\d_]+){0,2}", suffix):
        if not unit or (m.group("unit") and suffix != m.group("unit")):
            unit = suffix
    if not unit and header_hint:
        if "%" in header_hint or "ty le" in fold_text(header_hint):
            unit = "%"
        else:
            uh = _NUMBER_EXPR_RE.search(f"1 {header_hint}")
            if uh and uh.group("unit"):
                unit = _normalize_unit(uh.group("unit"))
    display = clean if len(clean) <= 40 else format_vietnamese_number(val, unit)
    return val, unit, approx, display


def _is_key_value_table(columns: list[str]) -> bool:
    """Return True for [Metric, Value, ...] tables rather than [Entity, Col1, ...] tables."""
    c0 = fold_text(columns[0])
    c1 = fold_text(columns[1]) if len(columns) > 1 else ""
    key_col = any(kw in c0 for kw in ("chi tieu", "hang muc", "noi dung", "thong so", "muc"))
    val_col = any(kw in c1 for kw in ("gia tri", "ket qua", "so lieu", "thuc hien", "so luong"))
    return key_col and val_col


def _extract_table_facts(
    source: Any,
    chunk: Any,
    default_entity: str,
    default_period: str | None,
    seq_start: int,
) -> list[NumericFact]:
    reviewed_pdf = (getattr(source, "origin", "") == "system"
                    and getattr(chunk, "source_format", "") == "pdf")
    parsed = _parse_markdown_table(chunk.text, reviewed_pdf=reviewed_pdf)
    if parsed is None:
        return []
    columns, rows = parsed
    facts: list[NumericFact] = []
    seq = seq_start
    kv_layout = _is_key_value_table(columns)
    chunk_period_m = _YEAR_RE.search(chunk.heading or "")
    chunk_period = chunk_period_m.group(1) if chunk_period_m else default_period

    for row in rows:
        col0 = row[0].strip()
        if not col0:
            continue
        if reviewed_pdf:
            # Do not turn a zero-padded identifier in a reviewed PDF into a count.
            row = [row[0], *("" if re.fullmatch(r"0\d+", s) else s for s in row[1:])]
        if kv_layout:
            val_parsed = _parse_value_cell(row[1], header_hint=col0)
            if val_parsed is None:
                continue
            val, unit, approx, display = val_parsed
            # If the metric mentions "điểm 10" and unit is empty, inherit "điểm 10".
            if not unit and re.search(r"diem\s*10", fold_text(col0)):
                unit = "điểm 10"
            # A date in the source/reference column is not the observation period.
            row_yr = _YEAR_RE.search(col0)
            period = row_yr.group(1) if row_yr else chunk_period
            folded_col0 = fold_text(col0)
            fact_scope: FactScope = "entity"
            if _NATIONAL_CUE_RE.search(folded_col0):
                fact_scope = "national"
            elif unit == "%" and _SUB_UNIT_THRESHOLD_RE.search(folded_col0):
                fact_scope = "sub_unit"
            seq += 1
            facts.append(
                NumericFact(
                    fact_id=f"{source.source_id}_f{seq}",
                    entity="Cả nước" if fact_scope == "national" else default_entity,
                    metric=col0,
                    metric_norm=_normalize_metric(col0, default_entity),
                    period=period,
                    value=val,
                    display_value=display,
                    unit=unit,
                    approx=approx,
                    indicator_row=True,
                    confidence=0.95 if fact_scope == "entity" else 0.65,
                    source_id=source.source_id,
                    source_label=source.label,
                    source_title=getattr(source, "title", "") or "",
                    chunk_id=chunk.chunk_id,
                    location=chunk.location,
                    quote=f"{col0}: {' | '.join(c for c in row[1:] if c)}",
                    viewer_url=chunk.viewer_url,
                    page=getattr(chunk, "page", None),
                    source_format=getattr(chunk, "source_format", "pdf"),
                    scope=fact_scope,
                )
            )
        else:
            entity = col0
            for c_idx in range(1, len(columns)):
                col_name = columns[c_idx].strip()
                cell_val = row[c_idx].strip()
                if not col_name or not cell_val:
                    continue
                if fold_text(col_name) in {"ghi chu", "nguon", "stt", "tt"}:
                    continue
                val_parsed = _parse_value_cell(cell_val, header_hint=col_name)
                if val_parsed is None:
                    continue
                val, unit, approx, display = val_parsed
                col_yr = _YEAR_RE.search(col_name)
                period = col_yr.group(1) if col_yr else chunk_period
                seq += 1
                facts.append(
                    NumericFact(
                        fact_id=f"{source.source_id}_f{seq}",
                        entity=entity,
                        metric=col_name,
                        metric_norm=_normalize_metric(col_name, entity),
                        period=period,
                        value=val,
                        display_value=display,
                        unit=unit,
                        approx=approx,
                        confidence=0.95,
                        source_id=source.source_id,
                        source_label=source.label,
                        source_title=getattr(source, "title", "") or "",
                        chunk_id=chunk.chunk_id,
                        location=chunk.location,
                        quote=f"{entity} — {col_name}: {cell_val}",
                        viewer_url=chunk.viewer_url,
                        page=getattr(chunk, "page", None),
                        source_format=getattr(chunk, "source_format", "pdf"),
                    )
                )
    return facts


def _is_year_in_context(clause: str, match_start: int, raw_num: str) -> bool:
    if not _YEAR_RE.fullmatch(raw_num):
        return False
    before = fold_text(clause[max(0, match_start - 24) : match_start])
    if any(
        kw in before
        for kw in ("nam", "ngay", "thang", "chuong trinh", "giai doan", "ke hoach", "quy")
    ):
        return True
    if 1990 <= int(raw_num) <= 2035:
        return True
    return False


def _extract_prose_facts(
    source: Any,
    chunk: Any,
    default_entity: str,
    default_period: str | None,
    seq_start: int,
    repeated_lines: set[str] | None = None,
) -> list[NumericFact]:
    facts: list[NumericFact] = []
    seq = seq_start
    heading_folded = fold_text(chunk.heading or "")
    # Skip reference/bibliography headings or national background boilerplate when labeled.
    if any(
        kw in heading_folded
        for kw in ("nguon tham chieu", "nguon tham khao", "tai lieu tham khao")
    ):
        return []
    heading_is_national = "toan quoc" in heading_folded or "boi canh" in heading_folded

    for raw_ln in chunk.text.splitlines():
        line = raw_ln.strip().lstrip(" -•*+\t").strip()
        if len(line) < 12 or line.startswith("|"):
            continue
        # Skip boilerplate sentences repeated verbatim across >=3 sources so they never
        # masquerade as a specific entity's figure.
        if repeated_lines and fold_text(line)[:120] in repeated_lines:
            continue
        # Strip trailing "Nguồn: Báo ..., ngày dd/mm/yyyy" so publication dates don't pollute facts.
        body = _SOURCE_TAIL_RE.sub("", line).strip()
        if not body:
            continue
        # Split into clauses on "; " or ". " to keep metric labels local to each number.
        clauses = [c.strip() for c in re.split(r"(?:;\s+|\.\s+)", body) if len(c.strip()) >= 10]
        for clause in clauses:
            folded_clause = fold_text(clause)
            # Remove document codes and dates before scanning numeric expressions.
            sanitized = _DOC_CODE_RE.sub(" ", clause)
            sanitized = _DATE_RE.sub(" ", sanitized)
            sanitized = _RATIO_RE.sub(" ", sanitized)
            matches = list(_NUMBER_EXPR_RE.finditer(sanitized))
            if not matches:
                continue
            valid_matches = []
            for m in matches:
                raw_num = m.group("num")
                unit = _normalize_unit(m.group("unit"))
                if not unit and _is_year_in_context(sanitized, m.start(), raw_num):
                    continue
                if not unit:
                    # Skip bare unitless integers in free prose unless preceded by ":" / "đạt".
                    prefix_ctx = fold_text(sanitized[max(0, m.start() - 25) : m.start()])
                    if not (
                        ":" in sanitized[max(0, m.start() - 12) : m.start()]
                        or any(k in prefix_ctx for k in ("dat", "ty le", "tong so", "so luong"))
                    ):
                        continue
                val = parse_vietnamese_number(raw_num)
                if val is None:
                    continue
                valid_matches.append((m, val, unit))

            if not valid_matches:
                continue
            clause_yr = _YEAR_RE.search(clause)
            period = clause_yr.group(1) if clause_yr else default_period
            distinct_units = {u for _, _, u in valid_matches if u}
            base_conf = 0.85 if len(distinct_units) <= 1 and len(valid_matches) <= 2 else 0.70

            prev_end = 0
            for m, val, unit in valid_matches:
                approx = _classify_approx(m.group("approx"))
                local_left = sanitized[prev_end : m.start()].strip(" ,:-")
                local_right = sanitized[m.end() : min(len(sanitized), m.end() + 45)].strip(" ,:-")
                prev_end = m.end()

                # Classify fact scope locally around the number so mixed sentences like
                # "GRDP tỉnh đạt 9,2%, cao hơn bình quân cả nước (7,5%)" keep 9,2% as entity
                # and tag 7,5% as national.
                folded_local = fold_text(f"{local_left} {local_right[:20]}")
                fact_scope: FactScope = "entity"
                if heading_is_national or _NATIONAL_CUE_RE.search(folded_local):
                    fact_scope = "national"
                elif unit == "%" and _SUB_UNIT_THRESHOLD_RE.search(folded_clause):
                    fact_scope = "sub_unit"

                entity = "Cả nước" if fact_scope == "national" else default_entity
                conf = base_conf
                if fact_scope == "national":
                    conf -= 0.25
                elif fact_scope == "sub_unit":
                    conf -= 0.20

                metric_raw = (
                    local_left
                    if len(local_left) >= 4
                    else f"{local_left} {local_right}".strip()
                )
                if unit and unit not in fold_text(metric_raw):
                    metric_label = f"{metric_raw} ({unit})".strip()
                else:
                    metric_label = metric_raw or unit or chunk.heading or "Chỉ tiêu"
                metric_label = re.sub(r"\s+", " ", metric_label).strip()[:100]
                # Do not attach a second indicator after a conjunction to this one.
                right_label = re.split(r"[,;]|\s+(?:và|còn|nhưng)\s+", " " + local_right)[0]
                if _normalize_metric(local_left, entity):
                    descriptor = local_left
                else:
                    # Counted objects may follow the number ("12 vụ vi phạm").
                    descriptor = f"{unit} {right_label}".strip()
                    if right_label and unit and unit != "%":
                        metric_label = descriptor[:100]
                norm = _normalize_metric(f"{descriptor} {unit}", entity)
                approx_prefix = (m.group("approx") or "").strip()
                display = (
                    f"{approx_prefix} {format_vietnamese_number(val, unit)}".strip()
                    if approx_prefix
                    else format_vietnamese_number(val, unit)
                )
                seq += 1
                facts.append(
                    NumericFact(
                        fact_id=f"{source.source_id}_f{seq}",
                        entity=entity,
                        metric=metric_label,
                        metric_norm=norm,
                        period=period,
                        value=val,
                        display_value=display,
                        unit=unit,
                        approx=approx,
                        confidence=round(max(0.35, conf), 2),
                        source_id=source.source_id,
                        source_label=source.label,
                        source_title=getattr(source, "title", "") or "",
                        chunk_id=chunk.chunk_id,
                        location=chunk.location,
                        quote=line[:260],
                        viewer_url=chunk.viewer_url,
                        page=getattr(chunk, "page", None),
                        source_format=getattr(chunk, "source_format", "pdf"),
                        scope=fact_scope,
                    )
                )
    return facts


def extract_facts_from_sources(
    sources: list[Any],
    selected_by_source: dict[str, list[Any]],
    *,
    repeated_lines: set[str] | None = None,
) -> list[NumericFact]:
    """Extract deduplicated structured quantitative facts across all selected source chunks."""
    all_facts: list[NumericFact] = []
    for source in sources:
        chunks = selected_by_source.get(source.source_id, [])
        if not chunks:
            continue
        default_entity = _default_entity_for_source(source)
        default_period = _default_period_for_source(source)
        src_facts: list[NumericFact] = []
        seq = 0
        # Tables first (highest confidence), then prose.
        for chunk in chunks:
            if chunk.is_table:
                extracted = _extract_table_facts(
                    source, chunk, default_entity, default_period, seq
                )
                src_facts.extend(extracted)
                seq += len(extracted)
        for chunk in chunks:
            if not chunk.is_table:
                extracted = _extract_prose_facts(
                    source,
                    chunk,
                    default_entity,
                    default_period,
                    seq,
                    repeated_lines=repeated_lines,
                )
                src_facts.extend(extracted)
                seq += len(extracted)

        # Equal values can occur in different years or for distinct indicators.
        best_by_key: dict[tuple[str, str, str, float, str | None, str, str], NumericFact] = {}
        for f in src_facts:
            key = (fold_text(f.entity), f.scope, f.unit, f.value, f.period, f.metric_norm, f.approx)
            existing = best_by_key.get(key)
            if existing is None or (
                (f.period is not None, f.confidence)
                > (existing.period is not None, existing.confidence)
            ):
                best_by_key[key] = f
        all_facts.extend(best_by_key.values())
    return all_facts
