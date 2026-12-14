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
    for fact in facts:
        if requested and entity_key(fact.entity) not in requested:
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
        lead = top_facts[0]
        if len(top_facts) == 1:
            lead_lbl = _fact_label_with_period(lead)
            headline = f"{lead_lbl} ghi nhận {lead.display_value} ({lead.metric})."
        else:
            parts = [
                f"{_fact_label_with_period(f)}: {f.display_value}" for f in top_facts[:4]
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
