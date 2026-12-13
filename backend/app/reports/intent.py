"""Domain-agnostic query intent, n-gram relevance scoring, and source filtering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from ..vietnamese_nlp.unicode_norm import fold_text

QueryOperation = Literal[
    "none",
    "compare",
    "max",
    "min",
    "sum",
    "avg",
    "trend",
    "count",
    "rank",
]
SourceRelevance = Literal["primary", "background"]

_TOKEN_RE = re.compile(r"[0-9a-z]+")
_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_YEAR_RANGE_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*[-–—]\s*((?:19|20)\d{2})(?!\d)")

# General Vietnamese function words / generic report verbs (strictly domain-agnostic).
_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a", "ai", "an", "bao", "bi", "bo", "cac", "cai", "can", "cao", "chi",
        "cho", "co", "con", "cua", "cung", "da", "dang", "de", "den", "di",
        "do", "duoc", "gi", "giai", "giua", "giup", "hay", "het", "hop", "it",
        "khi", "khong", "la", "lai", "lam", "len", "ma", "moi", "mot", "nam",
        "nao", "nay", "neu", "neu", "ngay", "nhau", "nhieu", "nhu", "nhung",
        "noi", "o", "phai", "phuong", "qua", "quyet", "ra", "rat", "sau", "se",
        "so", "su", "tai", "theo", "thi", "thoi", "tiet", "toi", "tong", "tren",
        "trong", "tu", "va", "vao", "ve", "vi", "viec", "voi", "xem", "xuat",
        "du", "lieu", "tai", "lieu", "tep", "file", "thong", "tin", "ke",
        "cu", "the", "nhan", "xet", "danh", "gia", "trinh", "bay", "liet",
        "nhat", "hon", "kem", "bang", "bao", "nhieu", "may", "chenh", "lech",
        "xu", "huong", "tang", "giam", "bien", "dong", "sanh", "xep", "hang",
        "dung", "dau", "cuoi", "trung", "binh", "cong", "hieu", "cac",
    }
)

# Closed mathematical / analytical operation phrases (strictly domain-agnostic).
_OP_PATTERNS: tuple[tuple[QueryOperation, tuple[str, ...]], ...] = (
    (
        "compare",
        (
            "so sanh",
            "chenh lech",
            "cao hon",
            "thap hon",
            "nhieu hon",
            "it hon",
            "hon bao nhieu",
            "lech bao nhieu",
            "khac biet",
            "doi chieu",
        ),
    ),
    (
        "max",
        (
            "cao nhat",
            "nhieu nhat",
            "lon nhat",
            "dan dau",
            "dung dau",
            "toi da",
            "max",
        ),
    ),
    (
        "min",
        (
            "thap nhat",
            "it nhat",
            "nho nhat",
            "toi thieu",
            "dung cuoi",
            "min",
        ),
    ),
    (
        "trend",
        (
            "xu huong",
            "bien dong",
            "tang giam",
            "tang hay giam",
            "qua cac nam",
            "qua cac ky",
            "theo tung nam",
            "thay doi",
        ),
    ),
    (
        "sum",
        (
            "tong cong",
            "cong don",
            "tong so",
            "cong lai",
            "gop lai",
        ),
    ),
    (
        "avg",
        (
            "trung binh",
            "binh quan",
        ),
    ),
    (
        "rank",
        (
            "xep hang",
            "thu hang",
            "top ",
            "sap xep",
        ),
    ),
    (
        "count",
        (
            "bao nhieu",
            "may ",
            "dem so",
            "so luong",
        ),
    ),
)

_GLOBAL_SCOPE_CUES: tuple[str, ...] = (
    "cao nhat",
    "thap nhat",
    "nhieu nhat",
    "it nhat",
    "lon nhat",
    "nho nhat",
    "dan dau",
    "dung dau",
    "xep hang",
    "tat ca",
    "toan bo",
    "tong cong",
    "cac tai lieu",
    "trong cac",
    "trong so",
    "moi tai lieu",
    "tung tai lieu",
)


@dataclass(frozen=True)
class QuerySignals:
    """Normalized linguistic & analytical signals extracted from a user prompt."""

    raw_prompt: str
    folded: str
    operation: QueryOperation
    secondary_operations: tuple[QueryOperation, ...]
    unigrams: frozenset[str]
    bigrams: tuple[str, ...]
    trigrams: tuple[str, ...]
    years: frozenset[str]
    numeric_phrases: tuple[str, ...]
    is_global_scope: bool


def _has_phrase(folded: str, phrase: str) -> bool:
    pat = rf"(?<![0-9a-z]){re.escape(phrase.strip())}(?![0-9a-z])"
    return re.search(pat, folded) is not None


def extract_query_signals(prompt: str) -> QuerySignals:
    """Extract mathematical operation, n-grams, years, and scope cues from a prompt."""
    folded = fold_text(prompt or "")
    raw_tokens = _TOKEN_RE.findall(folded)

    # Expand year ranges like 2024-2026 into {2024, 2025, 2026}.
    years_set: set[str] = set(_YEAR_RE.findall(folded))
    for match in _YEAR_RANGE_RE.finditer(folded):
        y1, y2 = int(match.group(1)), int(match.group(2))
        if y1 < y2 and (y2 - y1) <= 10:
            for yr in range(y1, y2 + 1):
                years_set.add(str(yr))
    years = frozenset(years_set)

    # Detect operations (ordered by specificity; retain secondary ops e.g. compare + trend).
    detected_ops: list[QueryOperation] = []
    for op, cues in _OP_PATTERNS:
        if any(_has_phrase(folded, cue) for cue in cues):
            detected_ops.append(op)
    primary_op: QueryOperation = detected_ops[0] if detected_ops else "none"
    secondary_ops = tuple(detected_ops[1:])

    # Unigrams: keep meaningful content words + years + short numeric labels like "10", "100".
    unigrams = frozenset(
        tok
        for tok in raw_tokens
        if (len(tok) >= 2 and tok not in _STOP_WORDS) or tok in years
    )

    # Bigrams and trigrams from adjacent tokens where at least one token is substantive.
    bigrams_list: list[str] = []
    trigrams_list: list[str] = []
    numeric_phrases_list: list[str] = []
    seen_bg: set[str] = set()
    seen_tg: set[str] = set()

    for idx in range(len(raw_tokens) - 1):
        t1, t2 = raw_tokens[idx], raw_tokens[idx + 1]
        if t1 in years or t2 in years:
            continue
        # Keep number-adjacent phrases such as "diem 10", "100 %", "chuong trinh 2018".
        if (t1.isdigit() and not t2.isdigit() and t2 not in _STOP_WORDS) or (
            t2.isdigit() and not t1.isdigit() and t1 not in _STOP_WORDS
        ):
            np = f"{t1} {t2}"
            if np not in seen_bg:
                numeric_phrases_list.append(np)
                bigrams_list.append(np)
                seen_bg.add(np)
            continue
        if len(t1) < 2 or len(t2) < 2:
            continue
        if t1 in _STOP_WORDS and t2 in _STOP_WORDS:
            continue
        bg = f"{t1} {t2}"
        if bg not in seen_bg:
            bigrams_list.append(bg)
            seen_bg.add(bg)

    for idx in range(len(raw_tokens) - 2):
        t1, t2, t3 = raw_tokens[idx], raw_tokens[idx + 1], raw_tokens[idx + 2]
        if any(t in years for t in (t1, t2, t3)):
            continue
        substantive = sum(1 for t in (t1, t2, t3) if len(t) >= 2 and t not in _STOP_WORDS)
        if substantive < 2:
            continue
        tg = f"{t1} {t2} {t3}"
        if tg not in seen_tg:
            trigrams_list.append(tg)
            seen_tg.add(tg)

    is_global = (
        primary_op in {"max", "min", "rank", "sum", "avg"}
        or any(_has_phrase(folded, cue) for cue in _GLOBAL_SCOPE_CUES)
    )

    return QuerySignals(
        raw_prompt=prompt,
        folded=folded,
        operation=primary_op,
        secondary_operations=secondary_ops,
        unigrams=unigrams,
        bigrams=tuple(bigrams_list),
        trigrams=tuple(trigrams_list),
        years=years,
        numeric_phrases=tuple(numeric_phrases_list),
        is_global_scope=is_global,
    )


def score_text_relevance(
    text: str,
    heading: str,
    signals: QuerySignals,
) -> float:
    """Score a chunk or line using phrase-aware n-gram overlap (domain-agnostic)."""
    folded = fold_text(f"{heading}\n{text}" if heading else text)
    if not folded:
        return 0.0

    score = 0.0
    # Highest weight for numeric-label phrases (e.g. "diem 10" vs unrelated "diem thi").
    for np in signals.numeric_phrases:
        if _has_phrase(folded, np):
            score += 6.5

    # Trigram & bigram matches capture multi-syllable Vietnamese compound terms accurately.
    tg_hits = 0
    for tg in signals.trigrams:
        if _has_phrase(folded, tg):
            score += 5.0
            tg_hits += 1
            if tg_hits >= 5:
                break

    bg_hits = 0
    for bg in signals.bigrams:
        if bg in signals.numeric_phrases:
            continue
        if _has_phrase(folded, bg):
            score += 3.0
            bg_hits += 1
            if bg_hits >= 8:
                break

    # Years explicitly asked in the prompt.
    for yr in signals.years:
        if _has_phrase(folded, yr):
            score += 2.5

    # Individual content tokens (capped so verbose boilerplate cannot outscore concise facts).
    uni_hits = 0
    for term in signals.unigrams:
        if term in signals.years:
            continue
        if _has_phrase(folded, term):
            score += 1.0
            uni_hits += 1
            if uni_hits >= 10:
                break

    return score


def _source_header_text(source: Any) -> str:
    """Build compact identity text for a source bundle (filename/title/issuer/date/first lines)."""
    parts: list[str] = [
        str(getattr(source, "label", "") or ""),
        str(getattr(source, "title", "") or ""),
        str(getattr(source, "issuing_body", "") or ""),
        str(getattr(source, "publication_date", "") or ""),
    ]
    chunks = getattr(source, "chunks", ()) or ()
    for chk in chunks[:2]:
        parts.append(str(getattr(chk, "heading", "") or ""))
        parts.append(str(getattr(chk, "text", "") or "")[:450])
    return fold_text(" ".join(parts))


def _source_identity_bundle(source: Any) -> tuple[str, set[str]]:
    """Build normalized identity text + automatic acronym tokens for a source (no hardcoding).

    Reads label, title, issuing_body, publication_date, and explicit opening metadata lines
    (e.g. ``Địa phương: ...``, ``Đơn vị: ...``) then generates contiguous multi-word initialisms
    (e.g. ``TP Hồ Chí Minh`` -> ``tphcm``, ``hcm``) so abbreviated prompts match automatically.
    """
    parts: list[str] = [
        str(getattr(source, "label", "") or ""),
        str(getattr(source, "title", "") or ""),
        str(getattr(source, "issuing_body", "") or ""),
        str(getattr(source, "publication_date", "") or ""),
    ]
    chunks = getattr(source, "chunks", ()) or ()
    for chk in chunks[:2]:
        for ln in str(getattr(chk, "text", "") or "").splitlines()[:8]:
            m = re.match(
                r"^(?:Địa\s*phương|Đơn\s*vị|Cơ\s*quan|Tỉnh|Thành\s*phố)\s*:\s*(.{2,80})$",
                ln.strip(),
                flags=re.IGNORECASE,
            )
            if m:
                parts.append(m.group(1).split("|")[0].strip())

    folded_raw = fold_text(" ".join(parts))
    tokens = _TOKEN_RE.findall(folded_raw)
    spaced = " ".join(tokens)
    compact_forms: set[str] = set(tokens)
    # Add space-collapsed adjacent bigrams/trigrams (e.g. "tp hcm" -> "tphcm")
    # and initialisms of 2..5 consecutive alpha tokens (e.g. "tp ho chi minh" -> "tphcm", "hcm").
    for i in range(len(tokens)):
        if i + 1 < len(tokens):
            compact_forms.add(tokens[i] + tokens[i + 1])
        # Prefix-kept acronym for administrative prefix + initials (e.g. "tp" + "hcm" -> "tphcm").
        if tokens[i] in {"tp", "tt", "tx", "ubnd", "hdnd", "so", "bo"}:
            initials = ""
            for j in range(i + 1, min(len(tokens), i + 5)):
                if not tokens[j].isalpha():
                    break
                initials += tokens[j][0]
                if len(initials) >= 2:
                    compact_forms.add(initials)
                    compact_forms.add(tokens[i] + initials)
        # Pure initialism of 2..5 consecutive alpha tokens.
        init_seq = ""
        for j in range(i, min(len(tokens), i + 5)):
            if not tokens[j].isalpha():
                break
            init_seq += tokens[j][0]
            if len(init_seq) >= 2:
                compact_forms.add(init_seq)
    return spaced, compact_forms


def _cue_matches_identity(cue: str, spaced_text: str, compact_forms: set[str]) -> bool:
    if _has_phrase(spaced_text, cue):
        return True
    collapsed = cue.replace(" ", "")
    if len(collapsed) >= 3 and collapsed in compact_forms:
        return True
    return False


def classify_source_relevance(
    sources: list[Any],
    signals: QuerySignals,
) -> dict[str, SourceRelevance]:
    """Classify each source as ``primary`` or ``background`` relative to the prompt.

    Fail-open by design: whenever scope is global, or a multi-entity comparison matches
    fewer than 2 sources, or cues do not clearly narrow to a subset, keep broader scope.
    """
    all_primary: dict[str, SourceRelevance] = {
        str(getattr(s, "source_id", "")): "primary" for s in sources
    }
    if len(sources) <= 2 or signals.is_global_scope:
        return all_primary

    header_by_sid: dict[str, str] = {}
    years_by_sid: dict[str, set[str]] = {}
    id_spaced_by_sid: dict[str, str] = {}
    id_compact_by_sid: dict[str, set[str]] = {}
    for src in sources:
        sid = str(getattr(src, "source_id", ""))
        hdr = _source_header_text(src)
        header_by_sid[sid] = hdr
        spaced, compact_forms = _source_identity_bundle(src)
        id_spaced_by_sid[sid] = spaced
        id_compact_by_sid[sid] = compact_forms
        id_years = set(_YEAR_RE.findall(spaced))
        if not id_years:
            id_years = set(_YEAR_RE.findall(hdr[:320]))
        years_by_sid[sid] = id_years

    # 1. Year-based narrowing: exclude sources whose identity year clearly conflicts with prompt.
    year_candidates = set(all_primary.keys())
    if signals.years:
        matched_year = {
            sid
            for sid, sy in years_by_sid.items()
            if (not sy) or bool(sy & signals.years)
        }
        has_conflicting_year = any(
            bool(sy) and not (sy & signals.years) for sy in years_by_sid.values()
        )
        if matched_year and has_conflicting_year and len(matched_year) < len(sources):
            year_candidates = matched_year

    # 2. Identity-token narrowing using both exact phrases and automatic acronyms/collapsed tokens.
    pool_sids = list(year_candidates)
    if len(pool_sids) >= 3:
        discriminating_hits: dict[str, int] = {sid: 0 for sid in pool_sids}
        any_discriminating_cue = False
        prompt_cues: list[str] = list(signals.bigrams) + [
            u for u in signals.unigrams if u not in signals.years and not u.isdigit()
        ]
        used_tokens: set[str] = set()
        for cue in prompt_cues:
            cue_toks = set(cue.split())
            if cue_toks.issubset(used_tokens):
                continue
            hits = [
                sid
                for sid in pool_sids
                if _cue_matches_identity(cue, id_spaced_by_sid[sid], id_compact_by_sid[sid])
            ]
            if 0 < len(hits) < max(len(pool_sids), 2) and (len(hits) / len(pool_sids)) <= 0.65:
                any_discriminating_cue = True
                weight = 3 if " " in cue else 2
                for sid in hits:
                    discriminating_hits[sid] += weight
                used_tokens.update(cue_toks)

        if any_discriminating_cue:
            matched_entity = {sid for sid, sc in discriminating_hits.items() if sc > 0}
            # Fail-open safety: a comparison query needs at least 2 primary sources unless
            # it explicitly asks across multiple years of the same entity.
            needs_multi_source = signals.operation == "compare" and len(signals.years) <= 1
            if matched_entity and (not needs_multi_source or len(matched_entity) >= 2):
                return {
                    sid: ("primary" if sid in matched_entity else "background")
                    for sid in all_primary
                }

    if len(year_candidates) < len(sources):
        return {
            sid: ("primary" if sid in year_candidates else "background")
            for sid in all_primary
        }

    return all_primary
