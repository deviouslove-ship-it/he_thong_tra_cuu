"""Deterministic analytical operators and direct-answer builder over grounded facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from ..vietnamese_nlp.unicode_norm import fold_text
from .facts import NumericFact, format_vietnamese_number
from .intent import (
    QuerySignals,
    SourceRelevance,
    covers_indicator,
    entity_key,
    indicator_terms,
    named_entities,
    score_text_relevance,
)

DirectAnswerMode = Literal["computed", "extracted", "qualitative"]


@dataclass(frozen=True)
class DerivedCalculation:
    """One transparently computed derivative value backed by exact source facts."""

    operation: str
    summary_text: str
    formula: str
    result_value: float | None
    result_display: str
    unit: str
    derived_from: tuple[str, ...]
    citations: tuple[dict[str, Any], ...]
    is_auto_calculated: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "summary_text": self.summary_text,
            "formula": self.formula,
            "result_value": self.result_value,
            "result_display": self.result_display,
            "unit": self.unit,
            "derived_from": list(self.derived_from),
            "citations": list(self.citations),
            "is_auto_calculated": self.is_auto_calculated,
        }


@dataclass(frozen=True)
class DirectAnswer:
    """Executive direct answer shown at the top of a synthesis report."""

    headline: str
    bullets: tuple[str, ...]
    calculations: tuple[DerivedCalculation, ...]
    citations: tuple[dict[str, Any], ...]
    mode: DirectAnswerMode
    missing_indicator: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "headline": self.headline,
            "bullets": list(self.bullets),
            "calculations": [c.to_dict() for c in self.calculations],
            "citations": list(self.citations),
            "mode": self.mode,
        }


def _fact_citation(fact: NumericFact) -> dict[str, Any]:
    return {
        "source_id": fact.source_id,
        "origin": "system" if fact.source_id.startswith("sys_") else "personal_temp",
        "source_label": fact.source_label,
        "location": fact.location,
        "quote_snippet": fact.quote[:240],
        "viewer_url": fact.viewer_url,
        "page": fact.page,
        "source_format": fact.source_format,
    }


def _fact_label_with_period(fact: NumericFact) -> str:
    if fact.period and fact.period not in fact.entity:
        return f"{fact.entity} ({fact.period})"
    return fact.entity


def _metric_tokens(text: str) -> tuple[str, ...]:
    # Retain order and qualifiers. Shared measurement words do not identify a metric.
    name = re.sub(r"\b(?:ty le|ti le|ty trong|so luong|phan tram)\b", " ", fold_text(text))
    return tuple(re.findall(r"[0-9a-z]+", name))


def _matches_indicator(
    fact: NumericFact, signals: QuerySignals, terms: tuple[str, ...],
) -> bool:
    if signals.years and fact.period not in signals.years:
        return False
    label = fold_text(f"{fact.metric} {fact.unit}")
    if not covers_indicator(terms, label) and not covers_indicator(terms, fact.metric_norm):
        # A row may omit a trailing qualifier already present in the document title.
        # At least a compound measure must be supported by the row itself.
        if not (
            len(terms) >= 3
            and covers_indicator(terms[:-1], label)
            and covers_indicator(terms[-1:], fact.source_title or fact.source_label)
            and re.search(r"\b(?:ty le|ti le|ty trong)\b", signals.folded)
        ):
            return False
    named_measures = [p for p in signals.numeric_phrases if p.split()[-1].isdigit()]
    if named_measures and not any(
        re.search(rf"\b{re.escape(phrase)}\b", label) for phrase in named_measures
    ):
        return False
    # A ratio named in the question must be anchored in the metric itself. Words
    # elsewhere in a paragraph (e.g. the report title) are not evidence of its subject.
    ratio = re.search(r"\b(?:ty le|ti le|ty trong)\s+([a-z]+)\s+([a-z]+)\b", signals.folded)
    if ratio and ratio[1] not in {"cua", "giua", "nay", "cao", "thap", "la", "theo"}:
        if fact.unit != "%" or not re.search(rf"\b{ratio[1]}\s+{ratio[2]}\b", label):
            return False
    return True


_SUB_UNIT_PROMPT_RE = re.compile(
    r"(?<!tang\s)(?<!thi\s)(?<!moi\s)(?<!hieu\s)(?<!thu\s)\b"
    r"(?:so\s+truong|truong\s+(?:hoc|thpt|thcs|tieu\s+hoc|dat)|"
    r"don\s+vi\s+dat|co\s+so\s+dat|xa\s+dat|phuong\s+dat)\b"
)


def _prompt_excludes_national(signals: QuerySignals) -> bool:
    if re.search(r"khong\s+tinh.{0,20}(?:toan\s+quoc|ca\s+nuoc)", signals.folded):
        return True
    if any(k in signals.folded for k in ("dia phuong", "tinh", "thanh pho", "huyen", "don vi")):
        return True
    return "ca nuoc" not in signals.folded and "toan quoc" not in signals.folded


def _prompt_asks_sub_unit(signals: QuerySignals) -> bool:
    return _SUB_UNIT_PROMPT_RE.search(signals.folded) is not None


def _metrics_compatible(a: NumericFact, b: NumericFact, signals: QuerySignals) -> bool:
    """Ensure two facts measure the same indicator, scope, and unit before applying arithmetic."""
    if a.unit != b.unit:
        return False
    if a.scope != b.scope:
        return False
    left = _metric_tokens(a.metric_norm or a.metric)
    right = _metric_tokens(b.metric_norm or b.metric)
    if left and left == right:
        return True
    # A compound counting unit can itself identify the requested measure.
    if any(fold_text(a.unit) == phrase for phrase in signals.numeric_phrases):
        return True
    return False


def _score_fact_for_query(
    fact: NumericFact,
    signals: QuerySignals,
    source_relevance: dict[str, SourceRelevance],
) -> float:
    rel = source_relevance.get(fact.source_id, "primary")
    if rel != "primary":
        return -5.0
    if fact.scope == "national" and _prompt_excludes_national(signals):
        return -15.0
    if fact.scope == "sub_unit" and not _prompt_asks_sub_unit(signals):
        return -12.0
    # Combine metric + entity + period + quote for relevance scoring.
    composite = f"{fact.entity} {fact.period or ''} {fact.metric} {fact.unit} {fact.quote}"
    score = score_text_relevance(composite, fact.metric, signals)
    # Bonus if metric/unit directly matches prompt numeric phrases (e.g. "diem 10").
    folded_mu = fold_text(f"{fact.metric} {fact.unit}")
    for np in signals.numeric_phrases:
        if np in folded_mu:
            score += 8.0
    # Bonus if unit matches explicit unit cues in prompt (e.g. "ty le" -> "%").
    if fact.unit == "%" and ("ty le" in signals.folded or "%" in signals.raw_prompt):
        score += 4.5
    if fact.unit and fact.unit in signals.folded:
        score += 3.5
    # Year match bonus/penalty when user asked specific years.
    if signals.years:
        if fact.period and fact.period in signals.years:
            score += 3.5
        elif fact.period and fact.period not in signals.years:
            score -= 8.0
    # Prefer high-confidence (table/clear prose) facts over national background.
    score += fact.confidence * 2.5
    if fold_text(fact.entity) == "ca nuoc" and _prompt_excludes_national(signals):
        score -= 12.0
    return score


def _dedupe_best_per_entity_period(
    scored_facts: list[tuple[float, NumericFact]],
) -> list[NumericFact]:
    """Keep only the top-scoring fact per (entity, period, scope, unit)."""
    best: dict[tuple[str, str | None, str, str], tuple[float, NumericFact]] = {}
    for sc, fact in scored_facts:
        key = (entity_key(fact.entity), fact.period, fact.scope, fact.unit)
        cur = best.get(key)
        if cur is None or sc > cur[0]:
            best[key] = (sc, fact)
    ordered = sorted(best.values(), key=lambda pair: -pair[0])
    return [f for _, f in ordered]


def _diff_unit_label(unit: str) -> str:
    if unit == "%":
        return "điểm phần trăm"
    return unit


def _filter_by_prompt_years(
    candidates: list[NumericFact],
    signals: QuerySignals,
) -> list[NumericFact]:
    """Hard-filter candidates to requested years without falling back to unrelated periods."""
    if not signals.years:
        return candidates
    matching = [c for c in candidates if c.period in signals.years]
    return matching


def _compute_compare(
    candidates: list[NumericFact],
    signals: QuerySignals,
) -> DerivedCalculation | None:
    pool = _filter_by_prompt_years(candidates, signals)
    if len(pool) < 2:
        return None
    anchor = pool[0]

    def _valid_peer(c: NumericFact) -> bool:
        if not _metrics_compatible(anchor, c, signals):
            return False
        same_entity = entity_key(c.entity) == entity_key(anchor.entity)
        if same_entity:
            # Comparing the same entity is ONLY valid across two distinct, explicit periods.
            return (
                c.period is not None
                and anchor.period is not None
                and c.period != anchor.period
            )
        if c.period != anchor.period:
            return False
        # Distinct entities: require distinct source unless both come from a multi-entity table.
        if c.source_id == anchor.source_id and c.chunk_id != anchor.chunk_id:
            return False
        return True

    peer = next((c for c in pool[1:] if _valid_peer(c)), None)
    if peer is None:
        return None

    lbl_a = _fact_label_with_period(anchor)
    lbl_b = _fact_label_with_period(peer)
    cites = (_fact_citation(anchor), _fact_citation(peer))

    # Respect approximate values: do not emit exact subtraction when either side is approximate.
    if anchor.approx != "exact" or peer.approx != "exact":
        summary = (
            f"So sánh theo nguồn: {lbl_a} ghi nhận {anchor.display_value}, "
            f"{lbl_b} ghi nhận {peer.display_value} "
            "(một trong các số liệu là giá trị ước lượng nên không tính chênh lệch tuyệt đối)."
        )
        return DerivedCalculation(
            operation="compare",
            summary_text=summary,
            formula=f"{anchor.display_value} vs {peer.display_value}",
            result_value=None,
            result_display=f"{anchor.display_value} vs {peer.display_value}",
            unit=anchor.unit,
            derived_from=(anchor.fact_id, peer.fact_id),
            citations=cites,
            is_auto_calculated=False,
        )

    hi, lo = (anchor, peer) if anchor.value >= peer.value else (peer, anchor)
    hi_lbl = _fact_label_with_period(hi)
    lo_lbl = _fact_label_with_period(lo)
    diff = round(hi.value - lo.value, 4)
    diff_unit = _diff_unit_label(hi.unit)
    diff_disp = format_vietnamese_number(diff, diff_unit)
    if abs(diff) < 1e-6:
        summary = f"{hi_lbl} và {lo_lbl} bằng nhau ({hi.display_value})."
    else:
        summary = (
            f"{hi_lbl} ({hi.display_value}) cao hơn {lo_lbl} ({lo.display_value}) "
            f"chênh lệch {diff_disp} (tính tự động)."
        )
    formula = f"{hi.display_value} − {lo.display_value} = {diff_disp}"
    return DerivedCalculation(
        operation="compare",
        summary_text=summary,
        formula=formula,
        result_value=diff,
        result_display=diff_disp,
        unit=diff_unit,
        derived_from=(hi.fact_id, lo.fact_id),
        citations=(_fact_citation(hi), _fact_citation(lo)),
    )


def _compute_trend(
    candidates: list[NumericFact],
    signals: QuerySignals,
) -> DerivedCalculation | None:
    # Find an entity that has >=2 compatible facts across distinct periods.
    by_entity: dict[str, list[NumericFact]] = {}
    for f in candidates:
        if not f.period:
            continue
        by_entity.setdefault(entity_key(f.entity), []).append(f)

    for group in by_entity.values():
        if len(group) < 2:
            continue
        anchor = group[0]
        compat = [f for f in group if _metrics_compatible(anchor, f, signals)]
        # Deduplicate by period (keep highest confidence/order).
        by_period: dict[str, NumericFact] = {}
        for f in compat:
            if f.period and f.period not in by_period:
                by_period[f.period] = f
        if len(by_period) < 2:
            continue
        ordered = sorted(by_period.values(), key=lambda x: str(x.period))
        first, last = ordered[0], ordered[-1]
        cites = tuple(_fact_citation(f) for f in ordered)
        series_str = " → ".join(f"{f.period}: {f.display_value}" for f in ordered)
        if any(f.approx != "exact" for f in ordered):
            return DerivedCalculation(
                operation="trend",
                summary_text=(
                    f"Diễn biến tại {first.entity}: {series_str} "
                    "(có giá trị xấp xỉ nên không tính chênh lệch chính xác)."
                ),
                formula=series_str,
                result_value=None,
                result_display=series_str,
                unit=first.unit,
                derived_from=tuple(f.fact_id for f in ordered),
                citations=cites,
                is_auto_calculated=False,
            )
        if signals.relative_change:
            if first.value <= 0:
                return _uncertain("trend", ordered, "giá trị kỳ gốc không dương")
            delta = round((last.value - first.value) / first.value * 100, 4)
            diff_unit = "%"
        else:
            delta = round(last.value - first.value, 4)
            diff_unit = _diff_unit_label(first.unit)
        abs_disp = format_vietnamese_number(abs(delta), diff_unit)
        if abs(delta) < 1e-6:
            direction = "giữ nguyên"
            summary = f"Tại {first.entity}, hai kỳ đầu và cuối bằng nhau ({series_str})."
        elif delta > 0:
            direction = "tăng"
            summary = (
                f"Tại {first.entity}, xu hướng {direction} {abs_disp} "
                f"từ {first.display_value} ({first.period}) "
                f"lên {last.display_value} ({last.period}) (tính tự động)."
            )
        else:
            direction = "giảm"
            summary = (
                f"Tại {first.entity}, xu hướng {direction} {abs_disp} "
                f"từ {first.display_value} ({first.period}) "
                f"xuống {last.display_value} ({last.period}) (tính tự động)."
            )
        sign = "+" if delta > 0 else ("−" if delta < 0 else "")
        expression = f"{last.display_value} − {first.display_value}"
        if signals.relative_change:
            expression = f"({expression}) / {first.display_value} × 100"
        formula = f"{expression} = {sign}{abs_disp}"
        return DerivedCalculation(
            operation="trend",
            summary_text=summary,
            formula=formula,
            result_value=delta,
            result_display=f"{direction} {abs_disp}" if abs(delta) >= 1e-6 else "0",
            unit=diff_unit,
            derived_from=tuple(f.fact_id for f in ordered),
            citations=cites,
        )
    return None


def _uncertain(kind: str, facts: list[NumericFact], reason: str) -> DerivedCalculation:
    values = ", ".join(f"{_fact_label_with_period(f)}: {f.display_value}" for f in facts)
    return DerivedCalculation(
        operation=kind, summary_text=f"Chưa đủ căn cứ kết luận vì {reason}. {values}.",
        formula=values, result_value=None, result_display="Cần xác minh", unit=facts[0].unit,
        derived_from=tuple(f.fact_id for f in facts),
        citations=tuple(_fact_citation(f) for f in facts), is_auto_calculated=False,
    )


def _compute_extremum(
    candidates: list[NumericFact],
    signals: QuerySignals,
    *,
    kind: Literal["max", "min", "rank"],
) -> DerivedCalculation | None:
    pool = _filter_by_prompt_years(candidates, signals)
    if _prompt_excludes_national(signals):
        non_nat = [c for c in pool if c.scope != "national" and fold_text(c.entity) != "ca nuoc"]
        if non_nat:
            pool = non_nat
    if not _prompt_asks_sub_unit(signals):
        entity_only = [c for c in pool if c.scope == "entity"]
        if entity_only:
            pool = entity_only
    if not pool:
        return None
    anchor = pool[0]
    compat = [c for c in pool if _metrics_compatible(anchor, c, signals)]
    if not compat:
        return None
    # Keep only the highest-scoring fact per (entity, period) so duplicates never clutter rankings.
    seen_ep: set[tuple[str, str | None]] = set()
    unique_compat: list[NumericFact] = []
    for c in compat:
        ep = (entity_key(c.entity), c.period)
        if ep not in seen_ep:
            seen_ep.add(ep)
            unique_compat.append(c)
    if len(unique_compat) < 2:
        return None
    if any(f.approx != "exact" for f in unique_compat):
        return _uncertain(kind, unique_compat, "có số ước lượng hoặc chỉ có giới hạn")
    reverse = kind in {"max", "rank"}
    ordered = sorted(unique_compat, key=lambda f: f.value, reverse=reverse)
    top = ordered[0]
    leaders = [f for f in ordered if f.value == top.value]
    top_lbl = ", ".join(_fact_label_with_period(f) for f in leaders)
    cites = tuple(_fact_citation(f) for f in ordered)
    title = {"max": "Cao nhất", "min": "Thấp nhất", "rank": "Đứng đầu"}[kind]
    summary = f"{title} trong các số liệu đối chiếu được: {top_lbl} với {top.display_value}."
    vals_preview = ", ".join(f.display_value for f in ordered)
    return DerivedCalculation(
        operation=kind,
        summary_text=summary,
        formula=f"{kind.upper()}({vals_preview}) = {top.display_value}",
        result_value=top.value,
        result_display=top.display_value,
        unit=top.unit,
        derived_from=tuple(f.fact_id for f in ordered),
        citations=cites,
    )


def _compute_aggregate(
    candidates: list[NumericFact],
    signals: QuerySignals,
    *,
    kind: Literal["sum", "avg"],
) -> DerivedCalculation | None:
    if len(candidates) < 2:
        return None
    anchor = candidates[0]
    compat = [
        c
        for c in candidates
        if _metrics_compatible(anchor, c, signals)
    ]
    if len(compat) < 2:
        return None
    if any(c.approx != "exact" for c in compat):
        return _uncertain(kind, compat, "có giá trị không chính xác tuyệt đối")
    if kind == "sum" and anchor.unit == "%":
        return _uncertain(kind, compat, "chưa xác minh mẫu số và phần giao giữa các tỷ lệ")
    values = [c.value for c in compat]
    total = round(sum(values), 4)
    result = total if kind == "sum" else round(total / len(values), 4)
    res_disp = format_vietnamese_number(result, anchor.unit)
    parts_str = " + ".join(c.display_value for c in compat)
    if kind == "sum":
        formula = f"{parts_str} = {res_disp}"
        summary = f"Tổng từ {len(compat)} mục cùng chỉ tiêu là {res_disp} (tính tự động)."
    else:
        formula = f"({parts_str}) / {len(compat)} = {res_disp}"
        summary = f"Trung bình của {len(compat)} mục cùng chỉ tiêu là {res_disp} (tính tự động)."
    return DerivedCalculation(
        operation=kind,
        summary_text=summary,
        formula=formula,
        result_value=result,
        result_display=res_disp,
        unit=anchor.unit,
        derived_from=tuple(c.fact_id for c in compat),
        citations=tuple(_fact_citation(c) for c in compat),
    )


_QUARTER = re.compile(r"\bquy\s+(iv|i{1,3}|[1-4])\b")
_ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv"}


def _quarters(text: str) -> set[str]:
    return {_ROMAN.get(q, q) for q in _QUARTER.findall(text)}


def _quarterly_comparison(
    signals: QuerySignals, facts: list[NumericFact],
) -> DirectAnswer | None:
    """Compare like-for-like table rows with exactly two requested periods."""
    if signals.operation != "compare" or signals.relative_change:
        return None
    query = signals.folded
    quarters = _quarters(query)
    same_year = len(signals.years) == 1
    if same_year:
        # The second quarter may omit the shared prefix (e.g. "quý I và II").
        for extra in re.finditer(_QUARTER.pattern + r"\s*(?:va|voi|[,–-])\s*(iv|i{1,3}|[1-4])\b",
                                 query):
            quarters.add(_ROMAN.get(extra[2], extra[2]))
        if len(quarters) != 2:
            return None
        first, last = sorted(quarters, key=lambda q: list(_ROMAN.values()).index(q))
    elif len(signals.years) == 2 and len(quarters) == 1:
        first, last = sorted(signals.years)
    else:
        return None
    table_quarters: dict[tuple[str, str], set[str]] = {}
    for row in facts:
        if row.indicator_row:
            table_quarters.setdefault((row.source_id, row.chunk_id), set()).update(
                _quarters(fold_text(row.metric))
            )
    groups: dict[tuple[str, str, str], dict[str, NumericFact]] = {}
    ambiguous: set[tuple[str, str, str]] = set()
    # Prefer the full row label. In prose require the requested measure to
    # immediately precede an explicit quarter and year in the same sentence.
    table_matched = False
    for fact in sorted(facts, key=lambda row: not row.indicator_row):
        if table_matched and not fact.indicator_row:
            break
        if (fact.period not in signals.years or fact.scope != "entity"
                or not fact.unit or fact.approx in {"gt", "lt"}):
            continue
        metric = fold_text(fact.metric)
        if not fact.indicator_row:
            if not same_year or not re.search(
                _QUARTER.pattern + rf"(?:\s*/\s*|\s+nam\s+){fact.period}\b", metric
            ):
                continue
            metric = metric.rsplit(":", 1)[-1].strip()
        quarter = _QUARTER.search(metric)
        row_quarters = _quarters(metric)
        if quarter and len(row_quarters) == 1 and row_quarters <= quarters:
            name = metric[:quarter.start()].strip()
        elif not same_year and metric.endswith(" quy") and table_quarters.get(
            (fact.source_id, fact.chunk_id)
        ) == quarters:
            # A faint Roman numeral at the end of a scanned label can be lost.
            # Use the period only if the same table has one unambiguous quarter.
            name = metric.removesuffix(" quy").strip()
        else:
            continue
        if not name:
            continue
        if not fact.indicator_row:
            if len(name) < 3 or not re.search(rf"\b{re.escape(name)}\b", query):
                continue
        if not re.search(rf"\b{re.escape(name)}\b", query):
            # Resolve an uppercase abbreviation only against a unique expansion
            # in this query, with the rest of the metric matched literally.
            raw = fact.metric.split()[:len(name.split())]
            patterns = [
                r"\s+".join(re.escape(c) + r"[a-z]*" for c in word)
                if original.isupper() and 3 <= len(word) <= 8 and word.isalpha()
                else re.escape(word)
                for original, word in zip(raw, name.split())
            ]
            if len(patterns) != len(name.split()):
                continue
            pattern = r"\b" + r"\s+".join(patterns) + r"\b"
            expansions = set(re.findall(pattern, query))
            if len(expansions) == 1:
                name = expansions.pop()
            elif same_year:
                # A short question can name the measure by its own acronym.
                # Retain the full label as group key, and reject ambiguity below.
                if not any(len(word) >= 3 and word.isupper() and word.isalpha()
                           and re.search(rf"\b{re.escape(fold_text(word))}\b", query)
                           for word in raw):
                    continue
            else:
                continue
        entity = re.sub(r"(?<!\d)(?:19|20)\d{2}(?!\d)", "", fold_text(fact.entity)).strip()
        entity = re.sub(r"\b(?:q[1-4]|quy\s+(?:iv|i{1,3}|[1-4]))\b", "", entity)
        key = (name, " ".join(entity.split()), fact.unit)
        period = next(iter(row_quarters)) if same_year else str(fact.period)
        pair = groups.setdefault(key, {})
        if period in pair and pair[period].value != fact.value:
            ambiguous.add(key)
        pair[period] = fact
        table_matched = fact.indicator_row
    if not groups or ambiguous or any(len(pair) != 2 for pair in groups.values()):
        return None
    # Never silently pick one organization when the user selected several.
    if len({key[1] for key in groups}) != 1 or (
        len(groups) != 1 if same_year else len(groups) < 2
    ):
        return None
    calculations = []
    for pair in groups.values():
        a, z = pair[first], pair[last]
        metric_label = re.split(r"\s+quý\b", a.metric, flags=re.I)[0]
        if not a.indicator_row:
            metric_label = metric_label.rsplit(":", 1)[-1].strip()
        difference = round(z.value - a.value, 6)
        unit = _diff_unit_label(a.unit)
        display = format_vietnamese_number(difference, unit)
        estimate = any(x.approx != "exact" or "uoc " in fold_text(x.display_value)
                       for x in (a, z))
        qualifier = "ước tính " if estimate else ""
        # Leave parenthesized comparisons and footnotes in the quoted source row.
        earlier = a.display_value.split(" (", 1)[0]
        later = z.display_value.split(" (", 1)[0]
        sign = "≈" if estimate else "="
        q1 = first if same_year else next(iter(quarters))
        later_label = f"quý {last.upper()}" if same_year else f"năm {last}"
        text = (f"{metric_label} quý {q1.upper()} năm {a.period} ghi nhận "
                f"{earlier}, {later_label} ghi nhận {later}, "
                f"chênh lệch {qualifier}{display}.")
        calculations.append(DerivedCalculation(
            operation="compare", summary_text=text,
            formula=f"{later} − {earlier} {sign} {display}",
            result_value=difference, result_display=display, unit=unit,
            derived_from=(z.fact_id, a.fact_id),
            citations=(_fact_citation(z), _fact_citation(a)),
        ))
    return DirectAnswer(
        headline=" ".join(c.summary_text for c in calculations),
        bullets=(), calculations=tuple(calculations),
        citations=tuple(ref for calc in calculations for ref in calc.citations), mode="computed",
    )


def _annual_comparison(
    signals: QuerySignals, facts: list[NumericFact], terms: tuple[str, ...],
) -> DirectAnswer | None:
    """Match annual table series by complete row labels, retaining numeric qualifiers."""
    overview = (
        signals.operation == "none" and len(signals.years) >= 3
        and re.search(r"\btong hop\b", signals.folded)
    )
    if not overview and (signals.operation != "compare" or signals.relative_change):
        return None
    if signals.years and len(signals.years) < 3:
        return None
    rows = [f for f in facts if f.indicator_row and f.period
            and (not signals.years or f.period in signals.years)]
    years = sorted(signals.years or {f.period for f in rows if f.period})
    if len(years) < 3 or not rows:
        return None
    labels = {tuple(re.findall(r"[a-z0-9]+", fold_text(f.metric))): f.metric for f in rows}
    selected = {label for label in labels if label and covers_indicator(label, signals.folded)}
    # A request listing several metrics may repeat a common prefix on its own
    # to ask for the breakdown. Use only prefixes observed in the table.
    if len(selected) > 1:
        remainder = " ".join(re.findall(r"[a-z0-9]+", signals.folded))
        for label in sorted(selected, key=len, reverse=True):
            remainder = re.sub(r"\b" + re.escape(" ".join(label)) + r"\b", " ", remainder)
        selected.update(label for label in labels if len(label) > 2
                        and covers_indicator(label[:2], remainder)
                        and any(other[:2] == label[:2] for other in selected))
    elif not selected and overview:
        # A general annual overview may describe the series in the title.
        # Require the same set of row labels in every requested period.
        selected = set(labels)
        if any({f.metric for f in rows if f.period == year} != set(labels.values())
               for year in years):
            return None
    elif not selected:
        matches = {label for label in labels if terms and covers_indicator(terms, labels[label])}
        if len(matches) != 1:
            return None
        selected = matches
    series: dict[str, dict[str, NumericFact]] = {}
    identities: set[tuple[str, str]] = set()
    for f in rows:
        key = tuple(re.findall(r"[a-z0-9]+", fold_text(f.metric)))
        if key not in selected or not f.period:
            continue
        entity = re.sub(rf"\b{re.escape(f.period)}\b", " ", entity_key(f.entity))
        identities.add((" ".join(entity.split()), f.scope))
        group = series.setdefault(labels[key], {})
        prior = group.get(f.period)
        if prior and (prior.value, prior.unit, prior.approx) != (f.value, f.unit, f.approx):
            return None
        group[f.period] = f
    if len(identities) != 1 or not series:
        return None
    if overview and not all(covers_indicator(tuple(identity.split()), signals.folded)
                            for identity, _ in identities if identity):
        return None
    calculations: list[DerivedCalculation] = []
    citations: list[dict[str, Any]] = []
    bullets: list[str] = []
    for metric, group in series.items():
        if set(group) != set(years) or len({f.unit for f in group.values()}) != 1:
            return DirectAnswer(
                headline=f"Chưa đủ số liệu cùng đơn vị cho {metric} trong các năm được hỏi.",
                bullets=(), calculations=(), citations=(), mode="extracted", missing_indicator=True,
            )
        ordered = [group[year] for year in years]
        citations.extend(_fact_citation(f) for f in ordered)
        bullet = metric + " — " + ", ".join(f"{f.period} đạt {f.display_value}" for f in ordered)
        first, last = ordered[0], ordered[-1]
        if all(f.approx == "exact" for f in ordered):
            delta = round(last.value - first.value, 4)
            unit = _diff_unit_label(first.unit)
            display = format_vietnamese_number(delta, unit)
            amount = format_vietnamese_number(abs(delta), unit)
            change = ("tăng " if delta > 0 else "giảm ") + amount
            bullet += f". So với {first.period}, năm {last.period} " + (
                change if delta else "không đổi")
            calculations.append(DerivedCalculation(
                operation="compare", summary_text=bullet, result_value=delta,
                formula=f"{metric} ({last.period} − {first.period})  "
                        f"{last.display_value} − {first.display_value} = {display}",
                result_display=display, unit=unit,
                derived_from=tuple(f.fact_id for f in ordered),
                citations=tuple(_fact_citation(f) for f in ordered),
            ))
        bullets.append(bullet + ".")
    return DirectAnswer(
        headline=f"Đối chiếu {len(series)} chỉ tiêu từ năm {years[0]} đến năm {years[-1]}.",
        bullets=tuple(bullets), calculations=tuple(calculations), citations=tuple(citations),
        mode="computed" if calculations else "extracted",
    )


def build_direct_answer(
    *,
    signals: QuerySignals,
    facts: list[NumericFact],
    qualitative_items: list[dict[str, Any]],
    source_relevance: dict[str, SourceRelevance],
    source_entities: tuple[str, ...] = (),
) -> DirectAnswer | None:
    """Build a concise, grounded direct-answer block for quantitative and qualitative prompts."""
    scored_facts: list[tuple[float, NumericFact]] = []
    names = {fact.entity for fact in facts} | set(source_entities)
    terms = indicator_terms(signals, names)
    requested, ambiguous = named_entities(names, signals.raw_prompt)
    if ambiguous:
        return DirectAnswer(
            headline="Tên viết tắt trùng nhiều đơn vị. Hãy ghi đầy đủ tên đơn vị.",
            bullets=(), calculations=(), citations=(), mode="extracted", missing_indicator=True,
        )
    eligible = [f for f in facts if not requested or entity_key(f.entity) in requested]
    quarterly = _quarterly_comparison(signals, eligible)
    if quarterly:
        return quarterly
    annual = _annual_comparison(signals, eligible, terms)
    if annual:
        return annual
    for fact in eligible:
        if not terms and not fact.indicator_row and (
            not re.match(r"^[^\W\d_]", fact.metric) or len(fact.metric) > 90
        ):
            continue
        if not _matches_indicator(fact, signals, terms):
            continue
        sc = _score_fact_for_query(fact, signals, source_relevance)
        if sc > 1.5:
            scored_facts.append((sc, fact))
    scored_facts.sort(key=lambda pair: (-pair[0], -pair[1].confidence))
    analytical = {"max", "min", "rank", "compare", "sum", "avg", "trend"}
    if scored_facts and signals.operation in analytical:
        anchor = scored_facts[0][1]
        scored_facts = [
            (sc, f) for sc, f in scored_facts
            if f is anchor or _metrics_compatible(anchor, f, signals)
        ]
    top_facts = _dedupe_best_per_entity_period(scored_facts)
    if terms and not top_facts and (facts or signals.operation in analytical
                                    or signals.operation == "count"):
        missing_period = signals.years and not any(f.period in signals.years for f in facts)
        return DirectAnswer(
            headline=("Chưa đủ căn cứ cho kỳ " + ", ".join(sorted(signals.years))
                      + " trong các nguồn đã chọn." if missing_period else
                      "Chưa đủ căn cứ cho chỉ tiêu được hỏi trong các nguồn đã chọn."),
            bullets=(), calculations=(), citations=(), mode="extracted", missing_indicator=True,
        )

    if top_facts and signals.operation in analytical:
        covered = {(entity_key(f.entity), f.period) for f in top_facts}
        missing: list[str] = []
        for key in sorted(requested):
            name = min(n for n in names if entity_key(n) == key)
            for period in (sorted(signals.years) or [""]):
                if not any(k == key and (not period or year == period) for k, year in covered):
                    missing.append(f"{name} ({period})" if period else name)
        if not requested and signals.operation == "trend":
            missing.extend(sorted(signals.years - {f.period for f in top_facts if f.period}))
        pair_needed = signals.operation in {"compare", "max", "min", "trend", "rank"}
        if missing or (len(top_facts) < 2 and pair_needed):
            reason = ("thiếu số liệu cho " + ", ".join(missing[:10]) if missing else
                      "chưa đủ hai giá trị cùng chỉ tiêu và đơn vị để đối chiếu")
            single = (f" {_fact_label_with_period(top_facts[0])}: {top_facts[0].display_value}."
                      if len(top_facts) == 1 else "")
            return DirectAnswer(
                headline=f"Chưa đủ căn cứ kết luận vì {reason}.{single}",
                bullets=tuple(f"{_fact_label_with_period(f)}: {f.display_value}"
                              for f in top_facts[:10]),
                citations=tuple(_fact_citation(f) for f in top_facts[:10]),
                calculations=(), mode="extracted", missing_indicator=True,
            )

    values = {
        (entity_key(f.entity), f.period, f.scope, f.unit, f.metric_norm): (f.value, f.approx)
        for f in top_facts
    }
    conflicting = [
        f for _, f in scored_facts
        if values.get((entity_key(f.entity), f.period, f.scope, f.unit, f.metric_norm),
                      (f.value, f.approx)) != (f.value, f.approx)
    ]
    ops_to_try = [signals.operation, *signals.secondary_operations]
    calculations: list[DerivedCalculation] = []
    for op in ops_to_try:
        calc: DerivedCalculation | None = None
        if conflicting and op in analytical:
            calc = _uncertain(op, top_facts + conflicting, "cùng chỉ tiêu và kỳ có nhiều giá trị")
        elif op == "compare":
            calc = _compute_compare(top_facts, signals)
        elif op == "trend":
            calc = _compute_trend(top_facts, signals)
        elif op == "max":
            calc = _compute_extremum(top_facts, signals, kind="max")
        elif op == "min":
            calc = _compute_extremum(top_facts, signals, kind="min")
        elif op == "rank":
            calc = _compute_extremum(top_facts, signals, kind="rank")
        elif op == "sum":
            calc = _compute_aggregate(top_facts, signals, kind="sum")
        elif op == "avg":
            calc = _compute_aggregate(top_facts, signals, kind="avg")
        if calc is not None and all(c.operation != calc.operation for c in calculations):
            calculations.append(calc)
            if len(calculations) >= 2:
                break

    if calculations:
        primary_calc = calculations[0]
        bullets: list[str] = []
        seen_b: set[str] = set()
        for c in calculations[1:]:
            if c.summary_text not in seen_b:
                bullets.append(c.summary_text)
                seen_b.add(c.summary_text)
        for f in top_facts[:4]:
            lbl = _fact_label_with_period(f)
            line = f"{lbl}: {f.display_value} — {f.metric} ({f.source_label})."
            if line not in seen_b:
                bullets.append(line)
                seen_b.add(line)
        return DirectAnswer(
            headline=primary_calc.summary_text,
            bullets=tuple(bullets[:4]),
            calculations=tuple(calculations),
            citations=tuple(cite for c in calculations for cite in c.citations),
            mode="computed" if primary_calc.is_auto_calculated else "extracted",
        )

    # Direct quantitative lookup without an explicit arithmetic operator.
    if top_facts and (
        signals.operation == "count"
        or bool(signals.numeric_phrases)
        or (scored_facts and scored_facts[0][0] >= 7.0)
    ):
        if not terms:
            # Interleave periods and sources, preserving row order within each table.
            rows: dict[str, list[NumericFact]] = {}
            scored_ids = {f.fact_id for _, f in scored_facts}
            for fact in eligible:
                if (fact.indicator_row and fact.unit and fact.scope == "entity"
                        and fact.fact_id in scored_ids):
                    rows.setdefault(fact.source_id, []).append(fact)
            if rows:
                top_facts = [items[i] for i in range(4) for items in rows.values()
                             if i < len(items)]
        lead = top_facts[0]
        if len(top_facts) == 1:
            lead_lbl = _fact_label_with_period(lead)
            headline = f"{lead_lbl} ghi nhận {lead.display_value} ({lead.metric})."
        else:
            parts = [
                f"{_fact_label_with_period(f)} — {f.metric}: {f.display_value}"
                for f in top_facts[:4]
            ]
            headline = "Số liệu liên quan trực tiếp: " + "; ".join(parts) + "."
        bullets_q = tuple(
            f"{_fact_label_with_period(f)} — {f.metric}: {f.display_value} ({f.source_label})."
            for f in top_facts[:4]
        )
        cites_q = tuple(_fact_citation(f) for f in top_facts[:4])
        return DirectAnswer(
            headline=headline,
            bullets=bullets_q,
            calculations=(),
            citations=cites_q,
            mode="extracted",
        )

    # Qualitative direct answer: surface the highest-relevance grounded statements.
    if qualitative_items:
        scored_qual: list[tuple[float, dict[str, Any]]] = []
        for item in qualitative_items:
            txt = str(item.get("text") or "").strip()
            if not txt:
                continue
            sc = score_text_relevance(txt, str(item.get("label") or ""), signals)
            scored_qual.append((sc, item))
        scored_qual.sort(key=lambda pair: -pair[0])
        top_q = [it for _, it in scored_qual[:3]]
        if top_q:
            lead_txt = str(top_q[0]["text"]).strip()
            bullets_qual = tuple(
                f"{str(it.get('unit') or '').strip() + ': ' if it.get('unit') else ''}{it['text']}"
                for it in top_q[1:4]
            )
            cites_qual: list[dict[str, Any]] = []
            for it in top_q:
                for c in (it.get("citations") or [])[:1]:
                    if isinstance(c, dict):
                        cites_qual.append(c)
            return DirectAnswer(
                headline=lead_txt,
                bullets=bullets_qual,
                calculations=(),
                citations=tuple(cites_qual[:4]),
                mode="qualitative",
            )

    return None
