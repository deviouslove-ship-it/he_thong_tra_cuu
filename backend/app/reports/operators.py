"""Deterministic analytical operators and direct-answer builder over grounded facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from ..vietnamese_nlp.unicode_norm import fold_text
from .facts import NumericFact, format_vietnamese_number
from .intent import QuerySignals, SourceRelevance, score_text_relevance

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
    }


def _fact_label_with_period(fact: NumericFact) -> str:
    if fact.period and fact.period not in fact.entity:
        return f"{fact.entity} ({fact.period})"
    return fact.entity


def _metric_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[0-9a-z]+", fold_text(text)) if len(t) >= 2}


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
    # If both facts match the same numeric phrase from the query (e.g. "diem 10"), compatible.
    if signals.numeric_phrases:
        fa = fold_text(f"{a.metric} {a.unit} {a.quote}")
        fb = fold_text(f"{b.metric} {b.unit} {b.quote}")
        for np in signals.numeric_phrases:
            if np in fa and np in fb:
                return True
    toks_a = _metric_tokens(a.metric_norm or a.metric)
    toks_b = _metric_tokens(b.metric_norm or b.metric)
    if not toks_a or not toks_b:
        return bool(a.unit)
    overlap = len(toks_a & toks_b)
    jaccard = overlap / max(1, len(toks_a | toks_b))
    if jaccard >= 0.34 or overlap >= 2:
        return True
    # Also accept when both share >=2 query terms (e.g. "ty le" + "giai ngan").
    shared = toks_a & toks_b
    query_shared = shared & set(signals.unigrams)
    return len(query_shared) >= 2


def _score_fact_for_query(
    fact: NumericFact,
    signals: QuerySignals,
    source_relevance: dict[str, SourceRelevance],
) -> float:
    rel = source_relevance.get(fact.source_id, "primary")
    if rel != "primary" and not signals.is_global_scope:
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
    if fact.unit == "điểm 10" and "diem 10" in signals.folded:
        score += 7.0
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
        key = (fold_text(fact.entity), fact.period, fact.scope, fact.unit)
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
    """Hard-filter candidates to requested years when prompt specifies years and matches exist."""
    if not signals.years:
        return candidates
    matching = [c for c in candidates if c.period in signals.years]
    return matching if matching else candidates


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
        same_entity = fold_text(c.entity) == fold_text(anchor.entity)
        if same_entity:
            # Comparing the same entity is ONLY valid across two distinct, explicit periods.
            return (
                c.period is not None
                and anchor.period is not None
                and c.period != anchor.period
            )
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
        by_entity.setdefault(fold_text(f.entity), []).append(f)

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
        cites = tuple(_fact_citation(f) for f in ordered[:4])
        series_str = " → ".join(f"{f.period}: {f.display_value}" for f in ordered)
        if first.approx != "exact" or last.approx != "exact":
            return DerivedCalculation(
                operation="trend",
                summary_text=(
                    f"Diễn biến tại {first.entity}: {series_str} "
                    "(có giá trị xấp xỉ nên không tính chênh lệch tuyệt đối)."
                ),
                formula=series_str,
                result_value=None,
                result_display=series_str,
                unit=first.unit,
                derived_from=tuple(f.fact_id for f in ordered),
                citations=cites,
                is_auto_calculated=False,
            )
        delta = round(last.value - first.value, 4)
        diff_unit = _diff_unit_label(first.unit)
        abs_disp = format_vietnamese_number(abs(delta), diff_unit)
        if abs(delta) < 1e-6:
            direction = "giữ nguyên"
            summary = f"Tại {first.entity}, chỉ tiêu {direction} qua các kỳ ({series_str})."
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
        formula = f"{last.display_value} − {first.display_value} = {sign}{abs_disp}"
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
        ep = (fold_text(c.entity), c.period)
        if ep not in seen_ep:
            seen_ep.add(ep)
            unique_compat.append(c)
    reverse = kind in {"max", "rank"}
    ordered = sorted(unique_compat, key=lambda f: f.value, reverse=reverse)
    top = ordered[0]
    top_lbl = _fact_label_with_period(top)
    cites = tuple(_fact_citation(f) for f in ordered[:3])
    if kind == "max":
        summary = f"Cao nhất: {top_lbl} với {top.display_value}"
    elif kind == "min":
        summary = f"Thấp nhất: {top_lbl} với {top.display_value}"
    else:
        summary = f"Đứng đầu: {top_lbl} với {top.display_value}"
    if len(ordered) > 1:
        others = "; ".join(
            f"{_fact_label_with_period(f)}: {f.display_value}" for f in ordered[1:4]
        )
        summary = f"{summary} (tiếp theo: {others})."
    else:
        summary = f"{summary}."
    vals_preview = ", ".join(f.display_value for f in ordered[:5])
    return DerivedCalculation(
        operation=kind,
        summary_text=summary,
        formula=f"{kind.upper()}({vals_preview}) = {top.display_value}",
        result_value=top.value,
        result_display=top.display_value,
        unit=top.unit,
        derived_from=tuple(f.fact_id for f in ordered[:5]),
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
        if c.approx == "exact" and _metrics_compatible(anchor, c, signals)
    ]
    if len(compat) < 2:
        return None
    values = [c.value for c in compat]
    total = round(sum(values), 4)
    result = total if kind == "sum" else round(total / len(values), 4)
    res_disp = format_vietnamese_number(result, anchor.unit)
    parts_str = " + ".join(c.display_value for c in compat[:6])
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
        citations=tuple(_fact_citation(c) for c in compat[:4]),
    )


def build_direct_answer(
    *,
    signals: QuerySignals,
    facts: list[NumericFact],
    qualitative_items: list[dict[str, Any]],
    source_relevance: dict[str, SourceRelevance],
) -> DirectAnswer | None:
    """Build a concise, grounded direct-answer block for quantitative and qualitative prompts."""
    scored_facts: list[tuple[float, NumericFact]] = []
    for fact in facts:
        sc = _score_fact_for_query(fact, signals, source_relevance)
        if sc > 1.5:
            scored_facts.append((sc, fact))
    scored_facts.sort(key=lambda pair: (-pair[0], -pair[1].confidence))
    top_facts = _dedupe_best_per_entity_period(scored_facts)

    ops_to_try = [signals.operation, *signals.secondary_operations]
    calculations: list[DerivedCalculation] = []
    for op in ops_to_try:
        calc: DerivedCalculation | None = None
        if op == "compare":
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
            citations=primary_calc.citations,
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
