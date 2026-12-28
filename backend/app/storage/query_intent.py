"""Structured intent cues extracted from natural Vietnamese legal queries.

Extracts target document types (e.g. "Tìm các công văn liên quan Bộ Xây dựng" ->
``official_letter``), explicit publication year filters (e.g. "thông tư mới nhất năm 2026
của Bộ Xây dựng" -> ``circular``, ``year=2026``, ``sort_latest=True``), and removes those
control phrases from the content query so full-text search does not demand the literal
words "công văn" or "mới nhất" inside every clause body.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..documents.doc_types import DOC_TYPE_SPECS, TITLE_KEEP_WORDS
from ..vietnamese_nlp.unicode_norm import fold_text

# Leading verbs / quantifiers that introduce a target document type in a listing/lookup query.
_LEAD_INTRO_RE = re.compile(
    r"^(?:"
    r"(?:hay|xin|vui\s+long)\s+|"
    r"(?:cho\s+(?:toi|em|minh|anh|chi)?\s*(?:xem|biet|hoi))\s+|"
    r"(?:tim(?:\s+kiem|\s+giup(?:\s+(?:toi|em|minh))?)?|tra\s+cuu|liet\s+ke(?:\s+giup)?|"
    r"danh\s+sach|tong\s+hop|xem(?:\s+giup)?|co)\s+|"
    r"(?:toan\s+bo|tat\s+ca|moi|cac|nhung|mot\s+so)\s+"
    r")*",
    re.IGNORECASE,
)

# Explicit search/list verbs required before generic title-keep nouns ("báo cáo", "kế hoạch",
# "quy định", "hướng dẫn", ...) so a topical question like "Chế độ báo cáo định kỳ..." or
# "Hướng dẫn thủ tục..." is never mistaken for a doc_type filter.
_EXPLICIT_LIST_VERB_RE = re.compile(
    r"^(?:(?:hay|xin|vui\s+long)\s+)?"
    r"(?:cho\s+(?:toi|em|minh)?\s*xem\s+|"
    r"tim(?:\s+kiem|\s+giup(?:\s+(?:toi|em|minh))?)?\s+|"
    r"tra\s+cuu\s+|liet\s+ke(?:\s+giup)?\s+|danh\s+sach\s+)"
    r"(?:(?:toan\s+bo|tat\s+ca|cac|nhung)\s+)+",
    re.IGNORECASE,
)

# Context cues right before a doc_type word that mean the doc_type is a referenced target,
# NOT the type of document the user wants returned (e.g. "văn bản sửa đổi Thông tư ...").
_REFERENCE_PRECEDING_RE = re.compile(
    r"(?:sua\s+doi(?:\s+bo\s+sung)?|bo\s+sung|bai\s+bo|thay\s+the|"
    r"huong\s+dan\s+thi\s+hanh|thi\s+hanh|dan\s+chieu|can\s+cu|"
    r"quy\s+dinh\s+tai|ban\s+hanh\s+kem\s+theo|theo)\s*$",
    re.IGNORECASE,
)

# Recency cues ("mới nhất", "gần đây nhất", "vừa ban hành", "mới ban hành").
_LATEST_CUE_RE = re.compile(
    r"\b(?:moi\s+nhat|gan\s+day\s+nhat|vua\s+ban\s+hanh|moi\s+ban\s+hanh|"
    r"ban\s+hanh\s+moi\s+nhat|ban\s+hanh\s+gan\s+day)\b",
    re.IGNORECASE,
)

# Explicit publication year cues ("năm 2026", "ban hành 2026", "ban hành năm 2026").
_YEAR_CUE_RE = re.compile(
    r"\b(?:(?:ban\s+hanh\s+)?(?:trong\s+)?nam\s+|ban\s+hanh\s+)((?:19|20)\d{2})\b",
    re.IGNORECASE,
)

# Bare trailing or contextual 4-digit year used with a target doc_type / recency cue.
_BARE_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")

# Extra synonyms mapped to standard doc_type codes (folded, lowercase).
_EXTRA_DOC_TYPE_ALIASES: tuple[tuple[str, str], ...] = (
    ("cong van", "official_letter"),
    ("van ban hop nhat", "consolidated"),
    ("thong tu lien tich", "joint_circular"),
    ("nghi quyet lien tich", "joint_resolution"),
)


def _folded_space(text: str) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", fold_text(text)))


def _build_doc_type_entries() -> tuple[tuple[str, str, bool], ...]:
    """Return ``(folded_label, code, is_generic_title_noun)`` longest-first."""
    seen: set[str] = set()
    entries: list[tuple[str, str, bool]] = []
    for spec in DOC_TYPE_SPECS:
        if spec.code == "other":
            continue
        folded = _folded_space(spec.label_vi)
        if not folded or folded in seen:
            continue
        seen.add(folded)
        entries.append((folded, spec.code, folded in TITLE_KEEP_WORDS))
    for alias, code in _EXTRA_DOC_TYPE_ALIASES:
        if alias not in seen:
            seen.add(alias)
            entries.append((alias, code, alias in TITLE_KEEP_WORDS))
    entries.sort(key=lambda item: (-len(item[0].split()), -len(item[0])))
    return tuple(entries)


_DOC_TYPE_ENTRIES = _build_doc_type_entries()

# Generic nouns in TITLE_KEEP_WORDS should never act as a bare doc_type filter unless
# preceded by an explicit list verb ("tìm các báo cáo ...").  Even for regular doc types,
# single-syllable "luật" / "lệnh" are too ambiguous inside topical phrases ("luật sư",
# "lệnh bắt") unless followed by a document-lookup cue ("của", "về", "năm", "mới nhất",
# "liên quan", "ban hành").
_AMBIGUOUS_SINGLE_WORD_TYPES = frozenset({"luat", "lenh"})
_LOOKUP_AFTER_TYPE_RE = re.compile(
    r"^(?:moi\s+nhat|gan\s+day|nam\s+(?:19|20)\d{2}|(?:19|20)\d{2}|"
    r"cua|ve|lien\s+quan|ban\s+hanh|hien\s+hanh|dang\s+co\s+hieu\s+luc|"
    r"quy\s+dinh|huong\s+dan)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class QueryIntent:
    """Inferred structural filters and ordering cues from a natural-language query."""

    doc_types: tuple[str, ...] = ()
    doc_type_phrase_folded: str | None = None
    year: int | None = None
    sort_latest: bool = False
    cleaned_query: str = ""

    @property
    def has_structural_filter(self) -> bool:
        return bool(self.doc_types or self.year is not None or self.sort_latest)


def _remove_folded_phrase(original: str, phrase_folded: str) -> str:
    """Remove the first occurrence of ``phrase_folded`` from ``original`` preserving accents."""
    target_tokens = phrase_folded.split()
    if not target_tokens:
        return original
    matches = list(re.finditer(r"[0-9A-Za-zÀ-ỹĐđ]+", original))
    folded_tokens = [_folded_space(m.group(0)) for m in matches]
    size = len(target_tokens)
    for idx in range(len(folded_tokens) - size + 1):
        if folded_tokens[idx : idx + size] == target_tokens:
            start = matches[idx].start()
            end = matches[idx + size - 1].end()
            return (original[:start] + " " + original[end:]).strip()
    return original


def extract_query_intent(
    raw_query: str,
    *,
    has_document_number: bool = False,
    has_date_hint: bool = False,
) -> QueryIntent:
    """Extract target doc_type, publication year, and recency intent safely."""
    original = " ".join((raw_query or "").split())
    if not original or has_document_number or has_date_hint:
        return QueryIntent(cleaned_query=original)

    folded = _folded_space(original)
    if not folded:
        return QueryIntent(cleaned_query=original)

    sort_latest = bool(_LATEST_CUE_RE.search(folded))

    # 1. Target doc_type detection at the leading lookup position.
    inferred_types: tuple[str, ...] = ()
    matched_type_phrase: str | None = None
    intro_match = _LEAD_INTRO_RE.match(folded)
    prefix = intro_match.group(0) if intro_match else ""
    remainder = folded[len(prefix) :].strip() if intro_match else folded
    has_explicit_list_verb = bool(_EXPLICIT_LIST_VERB_RE.match(prefix))
    if remainder and not _REFERENCE_PRECEDING_RE.search(prefix):
        for label_folded, code, is_generic in _DOC_TYPE_ENTRIES:
            if not (remainder == label_folded or remainder.startswith(label_folded + " ")):
                continue
            after = remainder[len(label_folded) :].strip()
            # A provision can occur in any instrument. Only constrain the
            # document type on an explicit request to list regulations.
            if code == "regulation" and not has_explicit_list_verb:
                break
            if is_generic and not has_explicit_list_verb and not after.startswith("nao "):
                break
            if label_folded in _AMBIGUOUS_SINGLE_WORD_TYPES and after and not (
                _LOOKUP_AFTER_TYPE_RE.match(after) or has_explicit_list_verb
            ):
                break
            # Require at least one lookup context token after the doc_type OR an explicit list verb
            # so searching just "thông tư" keeps normal keyword search behaviour.
            if not after and not has_explicit_list_verb:
                break
            # Guard against "thông tư 80/2026" or "điều 5 nghị định..." already handled elsewhere.
            if after and re.match(r"^(?:so\s+)?\d{1,5}\b", after) and not re.match(
                r"^(?:19|20)\d{2}\b", after
            ):
                break
            inferred_types = (code,)
            matched_type_phrase = label_folded
            break

    # A question may target an instrument without being a list query.
    if not inferred_types:
        for label, code, generic in _DOC_TYPE_ENTRIES:
            if generic or label in _AMBIGUOUS_SINGLE_WORD_TYPES:
                continue
            if re.search(rf"(?:^theo |^can cu |dieu nao cua |dieu nao trong ){label}\b",
                         folded):
                inferred_types = (code,)
                break

    # 2. Publication year detection:
    #    - Explicit "năm 2026" / "ban hành năm 2026" / "ban hành 2026" when combined with a
    #      target doc_type, recency cue, or explicit "ban hành năm YYYY".
    #    - Bare 4-digit year only when target doc_type or recency cue is also present.
    inferred_year: int | None = None
    year_match = _YEAR_CUE_RE.search(folded)
    content_period = inferred_types == ("report",) and not has_explicit_list_verb and not re.search(
        r"\bban hanh (?:trong )?(?:nam )?\d{4}\b", folded
    )
    if year_match and not content_period and (
        inferred_types
        or sort_latest
        or "ban hanh" in year_match.group(0)
    ):
        year_val = int(year_match.group(1))
        if 1945 <= year_val <= 2100:
            inferred_year = year_val
    elif inferred_types and sort_latest and not content_period:
        bare = _BARE_YEAR_RE.search(folded)
        if bare:
            year_val = int(bare.group(1))
            if 1945 <= year_val <= 2100:
                inferred_year = year_val

    # 3. Clean control phrases out of the content query when structural filters apply.
    cleaned = original
    if matched_type_phrase is not None:
        cleaned = _remove_folded_phrase(cleaned, matched_type_phrase)
        # The question scaffold is not part of the title or the subject.
        scaffold = re.match(
            r"^nao (?:co )?(?:de cap den|noi ve|neu ro|lien quan den|quy dinh ve)\b",
            _folded_space(cleaned),
        )
        if scaffold:
            cleaned = _remove_folded_phrase(cleaned, scaffold.group(0))
    if sort_latest:
        for cue_match in _LATEST_CUE_RE.finditer(folded):
            cleaned = _remove_folded_phrase(cleaned, cue_match.group(0))
    if inferred_year is not None and year_match is not None:
        cleaned = _remove_folded_phrase(cleaned, year_match.group(0))
    elif inferred_year is not None:
        cleaned = _remove_folded_phrase(cleaned, str(inferred_year))
    cleaned = " ".join(cleaned.split()).strip(" ,.;:?!-")

    return QueryIntent(
        doc_types=inferred_types,
        doc_type_phrase_folded=matched_type_phrase,
        year=inferred_year,
        sort_latest=sort_latest,
        cleaned_query=cleaned,
    )


@dataclass(frozen=True)
class QueryPlan:
    """Structural constraints of the original question, before keyword reduction."""

    question: str
    intent: QueryIntent
    number: str | None
    periods: frozenset[str]


def plan_query(question: str, *, date_hint: bool = False,
               number_hint: bool = False) -> QueryPlan:
    from .authorized_search import query_document_number_key

    number = query_document_number_key(question)
    intent = extract_query_intent(
        question, has_document_number=bool(number or number_hint), has_date_hint=date_hint
    )
    # A year embedded in an identifier or an explicit publication constraint
    # is not an observation period. Keep the punctuation for interval recognition.
    text = re.sub(r"\b\d+/\d{4}/\S+", " ", fold_text(question))
    text = re.sub(r"\b(?:ban hanh|hieu luc)(?: trong)?(?: nam)? \d{4}\b", " ", text)
    years = set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", text))
    for match in re.finditer(
        r"(?<!\d)((?:19|20)\d{2})\s*(?:[-–—]|den(?:\s+het)?|toi)\s*"
        r"(?:nam\s+)?((?:19|20)\d{2})(?!\d)", text
    ):
        start, end = int(match[1]), int(match[2])
        if start < end:
            years.update(str(year) for year in range(start, end + 1))
    if intent.year is not None:
        years.discard(str(intent.year))
    return QueryPlan(question, intent, number, frozenset(years))
