"""Search v1: authorized document/clause search over approved sources.

Design decisions (see docs/architecture-decisions/ADR-005-search-v1.md):

* PostgreSQL FTS only; no tokenizer, embedding or external search engine.
* ``text_indexed`` is the indexed content (breadcrumb + title + number + label +
  node text) and ``text_folded`` is the accent-folded content.  The two GIN
  indexes in migration 0006 must match the expressions below exactly.
* ``exact_phrase`` is only assigned after the phrase is verified on the node's
  own content, never on ``text_indexed`` alone.
* Chat keeps its historical behaviour when the question has no quoted phrase;
  the legacy search is delegated unchanged.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import re
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any
from uuid import UUID

from ..audit import append_audit
from ..audit_batch import AuditBatchWriter, AuditUnavailableError
from ..documents.tree_parser import source_label
from ..effectivity.node_paths import parse_target_path
from ..effectivity.store import (
    CLAUSE_LEVEL_WARNING,
    DOC_NOT_EXPIRED_SQL,
    EFFECTIVE_STATUS_LATERAL,
    clause_view,
    load_effectivity,
)
from ..schemas import (
    AmendmentStatus,
    EvidenceRef,
    ScopeMode,
    SearchApproximate,
    SearchClause,
    SearchDocument,
    SearchEmptyReason,
    SearchHighlight,
    SearchMatchType,
    SearchQueryInfo,
    SearchResponse,
    SearchTotals,
)
from ..state_store import StateStore
from ..vietnamese_nlp.unicode_norm import (
    NORMALIZER_REVISION,
    canonical_document_number,
    fold_text,
    normalize_text,
)
from .authorized_search import (
    ALLOWED_DOCUMENTS_SQL,
    PostgresAuthorizedNodeSearch,
    parse_classification_rank_filter,
    query_document_number_key,
    query_publication_date_hint,
    query_short_document_number,
)
from .relevance import _SPLIT_WORDS as _FILLER_WORDS
from .relevance import analyze_terms, normalize_query_dates
from .search_paging import (
    ANY_TERM_TSQUERY,
    NODE_FILTER,
    TERMS_FOLDED_EXPR,
    TIER_KIND,
    document_page_sql,
    number_key_sql,
    number_match_sql,
)
from .security_context import set_user_security_context

logger = logging.getLogger(__name__)

MAX_QUERY_CHARS = 500
MAX_TERMS = 20
MAX_PHRASE_CHARS = 200
MAX_PAGE_SIZE = 50
MAX_CANDIDATES = 5000
CLAUSES_PER_DOCUMENT = 5

_TOKEN_RE = re.compile(r"[0-9a-zA-ZÀ-ỹĐđ]+")
# Mirrors the tokeniser used by the lexical index: a date (DD/MM/YYYY) or grouped/decimal
# figure is one token, so query terms and indexed lexemes agree.
_FIGURE_RE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}|[0-9]+(?:[.,][0-9]+)*|[0-9a-zA-ZÀ-ỹĐđ]+")
_EXPIRED_CLAUSE_FILTER = "/*expired_clause_filter*/"
_CLAUSE_NOT_EXPIRED_SQL = "AND COALESCE(eff.status, 'unknown') NOT IN ('repealed', 'replaced')"


class SearchQueryError(ValueError):
    """A validation/rate/timeout error mapped to a stable API error code."""

    def __init__(
        self,
        code: str,
        status_code: int = 422,
        *,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.details = details or {}


@dataclass(frozen=True)
class SearchQuery:
    original: str
    mode: str  # auto | phrase | keywords (resolved)
    phrase: str | None
    phrase_tokens: tuple[str, ...]
    terms: tuple[str, ...]
    document_number: str | None
    normalization_revision: str = NORMALIZER_REVISION
    short_document_number: str | None = None
    inferred_doc_type: str | None = None
    date_hint: date | None = None
    date_doc_type: str | None = None
    trimmed_terms: bool = False

    @property
    def is_phrase(self) -> bool:
        return self.phrase is not None

    @property
    def literal_phrase(self) -> bool:
        return bool(self.phrase and _literal_phrase(self.phrase))

    @property
    def match_kind(self) -> str:
        if self.literal_phrase:
            return "literal"
        return "phrase" if self.is_phrase else "terms"

    @property
    def article_paths(self) -> list[str]:
        """Match the requested provision itself before ranking and paging."""
        if self.is_phrase or not (self.document_number or self.short_document_number):
            return []
        return [
            pattern
            for pattern in parse_target_path(self.original) if "dieu:" in pattern
        ]

    @property
    def terms_text(self) -> str:
        # PostgreSQL indexes paths and fractions as one lexeme. The terms
        # prefilter must see exactly the same separators as the phrase query.
        if self.literal_phrase:
            return self.phrase_normalized
        return " ".join(self.terms)

    @property
    def phrase_normalized(self) -> str:
        if self.literal_phrase and self.phrase:
            return " ".join(normalize_text(self.phrase).casefold().split())
        return _normalize_content(self.phrase) if self.phrase else ""

    @property
    def phrase_folded(self) -> str:
        if self.literal_phrase:
            return fold_text(self.phrase_normalized)
        return _fold_content(self.phrase) if self.phrase else ""


@dataclass
class SearchHit:
    node_id: str
    document_id: str
    document_version_id: str
    document_number: str | None
    title: str
    doc_type: str
    issuing_body: str | None
    official_url: str | None
    source_hash: str
    label: str
    page: int | None
    quote_exact: str
    text_normalized: str
    text_folded: str
    amendment_state: str
    score: float
    tier: int
    match_type: SearchMatchType
    snippet: str = ""
    snippet_start: int = 0
    highlights: list[SearchHighlight] = field(default_factory=list)
    classification_level: str = "THUONG"
    classification_rank: int = 0


def _literal_phrase(phrase: str) -> bool:
    return bool(re.search(r"[/％%]|\d[.,]\d", phrase))


def _tokens(text: str) -> list[str]:
    # A grouped/decimal figure is one lexeme ("5.700.000", "12,5"), matching what
    # to_tsvector stores; splitting it on "." made the term list "5","700","000" and
    # an amount query matched nothing.
    return [token.casefold() for token in _FIGURE_RE.findall(normalize_text(text))]


def _normalize_content(text: str) -> str:
    """Normalize content/phrase for substring verification (tone + NFC + case)."""

    return " ".join(_TOKEN_RE.findall(normalize_text(text).casefold()))


def _fold_content(text: str) -> str:
    return " ".join(_TOKEN_RE.findall(fold_text(text).casefold()))


def _bound_terms(
    raw_terms: list[str], *, max_terms: int = MAX_TERMS
) -> tuple[tuple[str, ...], bool]:
    """Deduplicate and intelligently cap queries > MAX_TERMS instead of rejecting them."""

    unique = list(dict.fromkeys(raw_terms))
    if len(unique) <= max_terms:
        return tuple(unique), False
    significant = [token for token in unique if token not in _FILLER_WORDS]
    chosen = significant if significant else unique
    return tuple(chosen[:max_terms]), True


def _verify_phrase(content: str, phrase: str) -> bool:
    """True only when the normalized phrase appears as whole tokens."""

    if not phrase:
        return False
    if _literal_phrase(phrase):
        return _find_phrase_span(normalize_text(content), normalize_text(phrase)) is not None
    content_norm = _normalize_content(content)
    phrase_norm = _normalize_content(phrase)
    if not phrase_norm:
        return False
    return f" {phrase_norm} " in f" {content_norm} "


def _quoted_phrase(raw: str) -> str | None:
    match = re.search(r"[\"“]([^\"”]+)[\"”]", raw)
    if match is None:
        return None
    value = match.group(1).strip()
    return value or None


def restrict_to_paths(base_sql: str) -> str:
    # The page and exact-candidate queries both bind 17 common parameters.
    return base_sql.replace(
        NODE_FILTER, f"({NODE_FILTER}) AND n.path ~ ANY($18::text[])"
                     " AND node_source_text_valid(n.id)"
    )


def parse_search_query(raw: str, mode: str = "auto") -> SearchQuery:
    """Parse untrusted user text without ever building a tsquery string.

    Quoted text is the only way a user can request a phrase; the phrase is later
    passed as a bind parameter to ``phraseto_tsquery``.
    """

    original = raw.strip()
    if not original:
        raise SearchQueryError("QUERY_EMPTY")
    if len(original) > MAX_QUERY_CHARS:
        raise SearchQueryError("QUERY_TOO_LONG")

    date_normalized = normalize_query_dates(original)
    quoted = _quoted_phrase(date_normalized)
    resolved = mode
    if mode not in {"auto", "phrase", "keywords"}:
        raise SearchQueryError("INVALID_REQUEST")
    if mode == "auto":
        resolved = "phrase" if quoted is not None else "keywords"
    doc_num = _query_document_number(date_normalized)
    short_match = query_short_document_number(date_normalized) if doc_num is None else None
    short_doc_num = short_match[0] if short_match else None
    inferred_type = short_match[1] if short_match else None
    date_hint, date_doc_type = (
        query_publication_date_hint(original)
        if doc_num is None and short_doc_num is None
        else (None, None)
    )
    if resolved == "phrase":
        phrase = quoted or date_normalized
        if _literal_phrase(phrase):
            # A literal inside a clause is not a filter on the issuing document.
            doc_num = short_doc_num = inferred_type = date_hint = date_doc_type = None
        if len(phrase) > MAX_PHRASE_CHARS:
            raise SearchQueryError("QUERY_TOO_LONG")
        phrase_tokens = tuple(dict.fromkeys(_tokens(phrase)))
        raw_terms = _tokens(date_normalized)
        if not raw_terms:
            raise SearchQueryError("QUERY_EMPTY")
        terms, trimmed = _bound_terms(raw_terms)
        return SearchQuery(
            original=original,
            mode="phrase",
            phrase=phrase,
            phrase_tokens=phrase_tokens,
            terms=terms,
            document_number=doc_num,
            short_document_number=short_doc_num,
            inferred_doc_type=inferred_type,
            date_hint=date_hint,
            date_doc_type=date_doc_type,
            trimmed_terms=trimmed,
        )

    raw_terms = _tokens(date_normalized)
    if not raw_terms:
        raise SearchQueryError("QUERY_EMPTY")
    if doc_num is None and short_doc_num is None:
        analyzed = analyze_terms(date_normalized)
        sig_tokens = [token for seg in analyzed.segments for token in seg]
        if sig_tokens and len(sig_tokens) < len(raw_terms):
            raw_terms = sig_tokens
    terms, trimmed = _bound_terms(raw_terms)
    return SearchQuery(
        original=original,
        mode="keywords",
        phrase=None,
        phrase_tokens=(),
        terms=terms,
        document_number=doc_num,
        short_document_number=short_doc_num,
        inferred_doc_type=inferred_type,
        date_hint=date_hint,
        date_doc_type=date_doc_type,
        trimmed_terms=trimmed,
    )


def _query_document_number(raw: str) -> str | None:
    return query_document_number_key(raw)


def _phrase_regex(phrase: str) -> re.Pattern[str] | None:
    if _literal_phrase(phrase):
        literal = r"\s+".join(re.escape(part) for part in phrase.split())
        return re.compile(rf"(?<!\w){literal}(?!\w)", re.IGNORECASE)
    tokens = _tokens(phrase)
    if not tokens:
        return None
    separator = r"[\s\W_]+"
    pattern = separator.join(re.escape(token) for token in tokens)
    return re.compile(rf"(?<!\w){pattern}(?!\w)", re.IGNORECASE)


def _find_phrase_span(original: str, phrase: str) -> tuple[int, int] | None:
    regex = _phrase_regex(phrase)
    if regex is None:
        return None
    match = regex.search(original)
    if match is None:
        return None
    return match.start(), match.end()


def _find_term_spans(
    original: str, terms: tuple[str, ...], limit: int = 12
) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for term in terms:
        if len(term) < 2:
            continue
        for match in re.finditer(rf"(?<!\w){re.escape(term)}(?!\w)", original, re.IGNORECASE):
            spans.append((match.start(), match.end()))
            if len(spans) >= limit:
                return spans
    return spans


def _build_snippet(
    original: str, spans: list[tuple[int, int]]
) -> tuple[str, int, list[SearchHighlight]]:
    """Return snippet, its start offset in ``original`` and absolute highlights.

    When the exact span cannot be located the caller receives an empty highlight
    list, which the UI must render without any <mark>.
    """

    if not spans:
        snippet = re.sub(r"\s+", " ", original).strip()
        if len(snippet) > 240:
            snippet = snippet[:237].rstrip() + "…"
        return snippet, 0, []

    ordered = sorted(spans)
    start = max(0, ordered[0][0] - 60)
    end = min(len(original), ordered[-1][1] + 90)
    # Keep a bounded window without splitting the final highlight.
    if end - start > 320:
        end = min(len(original), start + 320)
    snippet = original[start:end]
    highlights: list[SearchHighlight] = []
    for span_start, span_end in ordered:
        if span_end <= start or span_start >= end:
            continue
        highlights.append(SearchHighlight(start=span_start, end=span_end))
    return snippet, start, highlights


def _row_to_hit(row: Any, tier: int, score: float) -> SearchHit:
    return SearchHit(
        node_id=str(row["node_id"]),
        document_id=str(row["document_id"]),
        document_version_id=str(row["document_version_id"]),
        document_number=row["document_number"],
        title=row["title"],
        doc_type=row["doc_type"],
        issuing_body=row["issuing_body"],
        official_url=row["official_url"],
        source_hash=row["source_hash"],
        label=source_label(row["label"], row.get("page_prefix")) or "",
        page=row["page_number"],
        quote_exact=row["text_original"],
        text_normalized=row["text_normalized"],
        text_folded=row["text_folded"],
        amendment_state=str(row["amendment_state"]),
        score=float(score or 0.0),
        tier=tier,
        match_type={
            1: SearchMatchType.EXACT_PHRASE,
            2: SearchMatchType.PHRASE_FOLDED,
            3: SearchMatchType.ALL_TERMS,
            4: SearchMatchType.ANY_TERM,
        }[tier],
        classification_level=row.get("classification_level") or "THUONG",
        classification_rank=int(row.get("classification_rank") or 0),
    )


# Newest approved version per authorized document that is valid on the
# requested date and has verified provenance.  Resolved in its own statement and
# passed to the page query as an array: as a join inside the page query the
# planner badly under-estimated matching nodes and re-scanned the version list
# once per node (about 30 s for a term present in 100,000 nodes).
_SELECTED_VERSIONS_SQL = (
    """
SELECT sv.version_id
FROM (
    SELECT DISTINCT ON (dv.document_id) dv.document_id, dv.id AS version_id
    FROM document_versions dv
    JOIN documents d ON d.id = dv.document_id
    WHERE dv.review_status = 'approved' AND dv.retired_at IS NULL
      AND dv.document_id = ANY($1::uuid[])
      AND (dv.valid_from IS NULL OR dv.valid_from <= $2::date)
      AND (dv.valid_to IS NULL OR dv.valid_to > $2::date)
      AND ($3::smallint[] IS NULL OR d.classification_rank = ANY($3::smallint[]))
      AND ($4::date IS NULL OR dv.publication_date >= $4::date)
      AND ($5::date IS NULL OR dv.publication_date <= $5::date)
      AND ($6::uuid[] IS NULL OR EXISTS (
            SELECT 1 FROM document_categories dc
            WHERE dc.document_id = dv.document_id
              AND dc.category_id = ANY($6::uuid[])))
      AND ($7::text[] IS NULL OR d.doc_type = ANY($7::text[]))
      AND ($8::text IS NULL OR position(lower($8) in lower(COALESCE(d.issuing_body, ''))) > 0)
      AND ($9::boolean OR """
    + DOC_NOT_EXPIRED_SQL.format(doc_id="dv.document_id", as_of="$2")
    + """)
    ORDER BY dv.document_id, dv.version_number DESC
) sv
JOIN source_provenance prov
  ON prov.document_version_id = sv.version_id AND prov.verified_at IS NOT NULL
"""
)

_MATCHED_NUMBER_VERSIONS_SQL = (
    "SELECT dv.id AS version_id FROM document_versions dv "
    "JOIN documents d ON d.id = dv.document_id "
    "WHERE dv.id = ANY($1::uuid[]) AND d.document_number IS NOT NULL "
    "AND (" + number_key_sql("d.document_number") + " = $2 "
    "OR regexp_replace(" + number_key_sql("d.document_number") + ", '\\([^)]*\\)$', '') = $2)"
)

_MATCHED_SHORT_NUMBER_VERSIONS_SQL = (
    "SELECT dv.id AS version_id, d.document_number FROM document_versions dv "
    "JOIN documents d ON d.id = dv.document_id "
    "WHERE dv.id = ANY($1::uuid[]) AND d.document_number IS NOT NULL "
    "AND ($3::text IS NULL OR d.doc_type = $3) "
    "AND ("
    "  regexp_replace(" + number_key_sql("d.document_number") + ", '^0+(?=[0-9])', '') = $2 "
    "  OR regexp_replace(" + number_key_sql("d.document_number")
    + ", '^0+(?=[0-9])', '') LIKE ($2 || '/%')"
    ")"
)

# $11 holds the version ids returned by ``_SELECTED_VERSIONS_SQL``; nodes are
# restricted to them once, and the version row is then a primary-key lookup.
#
# L06: the FTS condition runs in ``matched_nodes`` (GIN index on document_nodes),
# before the span/page/effectivity joins.  ``NODE_FILTER`` is replaced per tier by
# ``search_paging`` with a node-only superset of the tier condition; the tier
# condition itself still runs in ``candidates`` so scoring stays exact.
_BASE_SQL = """
WITH fts_ids AS MATERIALIZED (
    SELECT node_id FROM app_search_matched_node_ids(
        $11::uuid[], $1::text, $2::text, $3::text[],
        $10::text, """ + TERMS_FOLDED_EXPR + """, $12::text, '""" + TIER_KIND + """', FALSE
    )
), matched_nodes AS MATERIALIZED (
    SELECT n.id, n.document_id, n.document_version_id, n.citation_label,
           n.label_original, n.text_original, n.text_normalized, n.text_folded,
           n.text_indexed, n.tsv_indexed, n.tsv_folded,
           n.page_start, n.page_end, n.source_span_id
    FROM fts_ids f
    JOIN document_nodes n ON n.id = f.node_id
    WHERE n.document_version_id = ANY($11::uuid[])
      AND n.review_status = 'approved'
      AND (
""" + NODE_FILTER + """
      )
), base AS (
    SELECT n.id AS node_id, n.document_id, n.document_version_id,
           COALESCE(n.citation_label, n.label_original) AS label,
           substring(sp.text_original
                  FROM greatest(1, ss.original_offset - 1999)
                  FOR least(ss.original_offset, 2000)) AS page_prefix,
           n.text_original, n.text_normalized,
           n.text_folded, n.text_indexed, n.tsv_indexed, n.tsv_folded, n.page_start,
           d.document_number, d.title, d.doc_type, d.issuing_body,
           d.classification_level, d.classification_rank,
           sv.official_url, sv.original_file_sha256 AS source_hash,
           COALESCE(sp.page_number, n.page_start) AS page_number,
           COALESCE(eff.status, 'unknown') AS amendment_state
    FROM matched_nodes n
    JOIN document_versions sv ON sv.id = n.document_version_id
      AND sv.review_status = 'approved' AND sv.retired_at IS NULL
    JOIN documents d ON d.id = n.document_id
      AND d.deleted_at IS NULL AND d.suspended_at IS NULL
    JOIN source_spans ss
      ON ss.id = n.source_span_id AND (ss.text_original = n.text_original
          OR (n.page_end > n.page_start
              AND starts_with(n.text_original, ss.text_original || E'\n')))
    JOIN source_pages sp
      ON sp.id = ss.page_id AND sp.document_version_id = sv.id
     AND sp.text_quality = 'usable'
     AND substring(sp.text_original FROM ss.original_offset + 1
                   FOR ss.original_length) = ss.text_original
    LEFT JOIN LATERAL (""" + EFFECTIVE_STATUS_LATERAL.format(as_of="$7") + """
    ) eff ON TRUE
    WHERE ($4::uuid[] IS NULL OR EXISTS (
              SELECT 1 FROM document_categories dc
              WHERE dc.document_id = n.document_id
                AND dc.category_id = ANY($4::uuid[])))
      AND ($5::text[] IS NULL OR d.doc_type = ANY($5::text[]))
      AND ($6::text IS NULL OR position(lower($6) in lower(COALESCE(d.issuing_body, ''))) > 0)
      -- N23: a query that names a document number only scans that number's
      -- documents; references to the number come from the relation channel.
      AND ($12::text = '' OR """ + number_match_sql("d.document_number", "$12") + """)
      AND (NOT $8::boolean OR COALESCE(eff.status, 'unknown') = 'active')
      """ + _EXPIRED_CLAUSE_FILTER + """
      -- Type anchors: every prepared statement receives all 11 parameters, so
      -- parameters unused by a specific tier still need a declared type.
      AND ($1::text IS NULL OR TRUE)
      AND ($2::text IS NULL OR TRUE)
      AND ($3::text[] IS NULL OR TRUE)
      AND ($9::int IS NULL OR TRUE)
      AND ($10::text IS NULL OR TRUE)
)
"""

_FAST_EXACT_BASE_SQL = """
WITH fts_ids AS MATERIALIZED (
    SELECT node_id FROM app_search_matched_node_ids(
        $11::uuid[], $1::text, $2::text, $3::text[],
        $10::text, """ + TERMS_FOLDED_EXPR + """, $12::text, '""" + TIER_KIND + """', TRUE
    )
), matched_nodes AS MATERIALIZED (
    SELECT n.id, n.document_id, n.document_version_id, n.citation_label,
           n.label_original, n.text_original, n.text_normalized, n.text_folded,
           n.text_indexed, n.tsv_indexed, n.tsv_folded,
           n.page_start, n.page_end, n.source_span_id
    FROM fts_ids f
    JOIN document_nodes n ON n.id = f.node_id
    WHERE n.document_version_id = ANY($11::uuid[])
      AND n.review_status = 'approved'
      AND n.source_span_id IS NOT NULL
      AND (
""" + NODE_FILTER + """
      )
), base AS (
    SELECT n.id AS node_id, n.document_id, n.document_version_id,
           COALESCE(n.citation_label, n.label_original) AS label,
           substring(sp.text_original
                  FROM greatest(1, ss.original_offset - 1999)
                  FOR least(ss.original_offset, 2000)) AS page_prefix,
           n.text_original, n.text_normalized,
           n.text_folded, n.text_indexed, n.tsv_indexed, n.tsv_folded, n.page_start,
           d.document_number, d.title, d.doc_type, d.issuing_body,
           d.classification_level, d.classification_rank,
           sv.official_url, sv.original_file_sha256 AS source_hash,
           COALESCE(sp.page_number, n.page_start) AS page_number,
           'unknown'::text AS amendment_state
    FROM matched_nodes n
    JOIN document_versions sv ON sv.id = n.document_version_id
      AND sv.review_status = 'approved' AND sv.retired_at IS NULL
    JOIN documents d ON d.id = n.document_id
      AND d.deleted_at IS NULL AND d.suspended_at IS NULL
    JOIN source_spans ss ON ss.id = n.source_span_id
    JOIN source_pages sp
      ON sp.id = ss.page_id AND sp.document_version_id = sv.id
     AND sp.text_quality = 'usable'
    WHERE ($4::uuid[] IS NULL OR EXISTS (
              SELECT 1 FROM document_categories dc
              WHERE dc.document_id = n.document_id
                AND dc.category_id = ANY($4::uuid[])))
      AND ($5::text[] IS NULL OR d.doc_type = ANY($5::text[]))
      AND ($6::text IS NULL OR position(lower($6) in lower(COALESCE(d.issuing_body, ''))) > 0)
      AND ($12::text = '' OR """ + number_match_sql("d.document_number", "$12") + """)
      AND ($7::date IS NULL OR TRUE)
      AND (NOT $8::boolean OR TRUE)
      AND ($1::text IS NULL OR TRUE)
      AND ($2::text IS NULL OR TRUE)
      AND ($3::text[] IS NULL OR TRUE)
      AND ($9::int IS NULL OR TRUE)
      AND ($10::text IS NULL OR TRUE)
)
"""

# Node-only superset of the approximate tier condition, pushed into matched_nodes.
_APPROX_NODE_FILTER = f"""(
    tsv_indexed @@ {ANY_TERM_TSQUERY}
    OR tsv_folded @@ {ANY_TERM_TSQUERY}
)"""

# One OR-tsquery over all terms lets PostgreSQL use the GIN indexes; a per-term
# EXISTS re-parsed every clause once per term (> 5 s on 100,000 nodes when no
# clause matched).
_APPROX_WHERE_SQL = f"""
WHERE $3::text[] IS NOT NULL
      AND (base.tsv_indexed @@ {ANY_TERM_TSQUERY}
        OR base.tsv_folded @@ {ANY_TERM_TSQUERY})
      AND NOT (
            ($1::text <> '' AND base.tsv_indexed
                 @@ phraseto_tsquery('simple'::regconfig, $1))
         OR ($2::text <> '' AND base.tsv_folded
                 @@ phraseto_tsquery('simple'::regconfig, $2))
         OR ($10::text <> '' AND base.tsv_indexed
                 @@ plainto_tsquery('simple'::regconfig, $10))
      )
"""

_APPROX_COUNT_SQL_TEMPLATE = _BASE_SQL + """
SELECT count(*) AS approximate
FROM (
    SELECT 1 FROM base
""" + _APPROX_WHERE_SQL + """
LIMIT /*limit*/
) capped
"""

_MATCHED_DATE_VERSIONS_SQL = """
SELECT dv.id AS version_id
FROM document_versions dv
JOIN documents d ON d.id = dv.document_id
WHERE dv.id = ANY($1::uuid[])
  AND dv.publication_date = $2::date
  AND ($3::text IS NULL OR d.doc_type = $3::text)
"""

_DATE_DIRECT_PAGE_SQL = """
WITH base AS (
    SELECT n.id AS node_id, n.document_id, n.document_version_id,
           COALESCE(n.citation_label, n.label_original) AS label,
           substring(sp.text_original
                  FROM greatest(1, ss.original_offset - 1999)
                  FOR least(ss.original_offset, 2000)) AS page_prefix,
           n.text_original, n.text_normalized, n.text_folded, n.page_start,
           d.document_number, d.title, d.doc_type, d.issuing_body,
           d.classification_level, d.classification_rank,
           sv.official_url, sv.original_file_sha256 AS source_hash,
           COALESCE(sp.page_number, n.page_start) AS page_number,
           COALESCE(eff.status, 'unknown') AS amendment_state,
           2 AS tier, 1.0::float AS score
    FROM document_nodes n
    JOIN document_versions sv ON sv.id = n.document_version_id
      AND sv.review_status = 'approved' AND sv.retired_at IS NULL
    JOIN documents d ON d.id = n.document_id
      AND d.deleted_at IS NULL AND d.suspended_at IS NULL
    JOIN source_spans ss ON ss.id = n.source_span_id
    JOIN source_pages sp
      ON sp.id = ss.page_id AND sp.document_version_id = sv.id
     AND sp.text_quality = 'usable'
    LEFT JOIN LATERAL (""" + EFFECTIVE_STATUS_LATERAL.format(as_of="$2") + """
    ) eff ON TRUE
    WHERE n.document_version_id = ANY($1::uuid[])
      AND n.review_status = 'approved'
      AND (NOT $3::boolean OR COALESCE(eff.status, 'unknown') = 'active')
      """ + _EXPIRED_CLAUSE_FILTER + """
), doc_counts AS (
    SELECT document_id, count(*)::int AS matched_clause_count,
           min(page_number) AS first_page
    FROM base GROUP BY document_id
), doc_order AS (
    SELECT document_id, matched_clause_count,
           row_number() OVER (ORDER BY document_id) AS doc_rank
    FROM doc_counts
), numbered AS (
    SELECT b.*, dc.matched_clause_count, dc.doc_rank,
           row_number() OVER (
               PARTITION BY b.document_id ORDER BY b.page_start NULLS LAST, b.node_id
           ) AS clause_rank
    FROM base b JOIN doc_order dc ON dc.document_id = b.document_id
), totals AS (
    SELECT count(DISTINCT document_id)::int AS total_documents,
           count(*)::int AS total_clauses
    FROM base
)
SELECT t.total_documents, t.total_clauses, FALSE AS phrase_found,
       n.node_id, n.document_id, n.document_version_id, n.label,
       n.text_original, n.text_normalized, n.text_folded, n.page_start,
       n.document_number, n.title, n.doc_type, n.issuing_body,
       n.classification_level, n.classification_rank,
       n.official_url, n.source_hash, n.page_number, n.amendment_state,
       n.tier, n.score, n.matched_clause_count,
       (n.clause_rank BETWEEN $6 AND $7) AS include_clause
FROM totals t
LEFT JOIN numbered n ON n.doc_rank BETWEEN $4 AND $5
  AND n.clause_rank <= $7
ORDER BY n.doc_rank, n.clause_rank
"""

_SNAPSHOT_SQL = """
SELECT EXISTS (SELECT 1 FROM effectivity_snapshot_revisions WHERE is_active) AS is_active
"""




class SearchService:
    def __init__(
        self,
        pool: Any,
        *,
        statement_timeout_ms: int = 5000,
        max_page_depth: int = 1000,
        clauses_per_document: int = CLAUSES_PER_DOCUMENT,
        approximate_count_limit: int = 500,
        audit_enabled: bool = True,
        count_cap: int = 8000,
        audit_writer: AuditBatchWriter | None = None,
        max_concurrent_searches: int = 4,
        queue_wait_seconds: float = 0.1,
    ) -> None:
        self._pool = pool
        self._search_slots = asyncio.Semaphore(max(1, int(max_concurrent_searches)))
        self._queue_wait_seconds = max(0.05, float(queue_wait_seconds))
        self._statement_timeout_ms = max(100, min(int(statement_timeout_ms), 60000))
        self._max_page_depth = max(50, int(max_page_depth))
        self._clauses_per_document = max(1, int(clauses_per_document))
        self._approximate_count_limit = max(1, min(int(approximate_count_limit), 5000))
        self._audit_enabled = audit_enabled
        self._audit_writer = audit_writer
        self._count_cap = max(1, int(count_cap))
        self._legacy = PostgresAuthorizedNodeSearch(
            pool, statement_timeout_ms=self._statement_timeout_ms
        )

    # ------------------------------------------------------------------ chat
    async def search_clauses(
        self,
        *,
        principal_id: UUID,
        scope: Any,
        query: str,
        limit: int = 12,
    ) -> list[EvidenceRef]:
        """Chat adapter: only quoted input changes behaviour (phrase mode)."""

        if (
            getattr(scope, "scope_mode", None) == ScopeMode.SELECTED
            and not getattr(scope, "category_ids", None)
        ):
            raise ValueError("CATEGORY_REQUIRED")
        phrase = _quoted_phrase(query)
        if phrase is None:
            return await self._legacy.search(
                principal_id=principal_id, scope=scope, query=query, limit=limit
            )
        parsed = replace(
            parse_search_query(f'"{phrase}"', mode="phrase"),
            document_number=_query_document_number(query),
        )
        requested = max(1, min(limit, MAX_PAGE_SIZE))
        documents, _, _, _, _ = await self._read_document_page(
            principal_id=principal_id, parsed=parsed,
            category_ids=list(scope.category_ids) or None,
            doc_types=list(scope.document_types) or None,
            issuing_body=None, as_of_date=scope.as_of_date, only_active=False,
            include_expired=bool(getattr(scope, "include_expired", False)),
            page=1, page_size=requested, clause_page=1, clause_page_size=requested,
            approximate_only=False, include_approximate_count=False,
        )
        if not documents:
            return await self._legacy.search(
                principal_id=principal_id, scope=scope, query=query, limit=limit
            )
        refs: list[EvidenceRef] = []
        for document in documents:
            for clause in document.clauses:
                refs.append(
                    EvidenceRef(
                        evidence_id=f"ev_{clause.node_id}",
                        document_id=UUID(document.document_id),
                        document_version_id=UUID(document.document_version_id),
                        node_id=UUID(clause.node_id),
                        document_number=document.document_number,
                        title=document.title,
                        label=clause.label,
                        quote_exact=clause.quote_exact,
                        page=clause.page,
                        source_hash=clause.source_hash,
                        as_of_date=scope.as_of_date,
                        amendment_state=clause.amendment_state,
                        viewer_url=clause.viewer_url,
                        effectivity=clause.effectivity,
                        classification_level=document.classification_level,
                        classification_rank=document.classification_rank,
                    )
                )
        return refs[:limit]

    async def __call__(
        self,
        *,
        principal_id: UUID,
        scope: Any,
        query: str,
        limit: int = 12,
    ) -> list[EvidenceRef]:
        return await self.search_clauses(
            principal_id=principal_id, scope=scope, query=query, limit=limit
        )

    # --------------------------------------------------------------- search
    async def search_documents(
        self,
        *,
        principal_id: UUID,
        raw_query: str,
        mode: str = "auto",
        category_ids: list[UUID] | None = None,
        doc_types: list[str] | None = None,
        issuing_body: str | None = None,
        as_of_date: date | None = None,
        only_active: bool = False,
        include_expired: bool = False,
        classification_levels: list[str] | None = None,
        clearance_rank: int | None = None,
        page: int = 1,
        page_size: int = 20,
        clause_page: int = 1,
        clause_page_size: int = 5,
        include_approximate_count: bool = True,
    ) -> SearchResponse:
        started = time.perf_counter()
        parsed = parse_search_query(raw_query, mode)
        as_of = as_of_date or date.today()
        page = max(1, int(page))
        page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
        clause_page = max(1, int(clause_page))
        clause_page_size = max(1, min(int(clause_page_size), MAX_PAGE_SIZE))
        if page * page_size > self._max_page_depth:
            raise SearchQueryError("PAGE_TOO_DEEP")

        results, totals, authorized_documents, snapshot_ok, phrase_found = (
            await self._read_document_page(
                principal_id=principal_id, parsed=parsed, category_ids=category_ids,
                doc_types=doc_types, issuing_body=issuing_body, as_of_date=as_of,
                only_active=only_active, include_expired=include_expired,
                classification_levels=classification_levels,
                clearance_rank=clearance_rank, page=page, page_size=page_size,
                clause_page=clause_page, clause_page_size=clause_page_size,
                approximate_only=False, include_approximate_count=include_approximate_count,
            )
        )
        approximate_total = totals["approximate"]
        capped = bool(totals["capped"])
        empty_reason = self._empty_reason(
            parsed=parsed,
            results=results,
            total_clauses=totals["clauses"],
            authorized_documents=authorized_documents,
            # Beyond the cap an exact phrase may exist among unexamined clauses.
            phrase_found=phrase_found or capped,
        )
        response = SearchResponse(
            query=self._query_info(parsed),
            phrase_found=phrase_found,
            totals=SearchTotals(
                documents=totals["documents"],
                clauses=totals["clauses"],
                approximate_matches_hidden=approximate_total,
                capped=capped,
                count_cap=self._count_cap,
            ),
            page=page,
            page_size=page_size,
            has_more=page * page_size < totals["documents"],
            effectivity_snapshot_status="ok" if snapshot_ok else "stale",
            results=results,
            approximate=SearchApproximate(
                collapsed=approximate_total > 0,
                total_clauses=approximate_total,
                capped=approximate_total >= self._approximate_count_limit,
            ),
            empty_reason=empty_reason,
            clause_level_warning=_clause_level_warning(results),
            data_date=_data_date(results),
        )
        await self._audit(
            principal_id,
            parsed,
            response,
            started,
            filters={
                "category_ids": [str(item) for item in (category_ids or [])],
                "doc_types": list(doc_types or []),
                "issuing_body": issuing_body or None,
                "as_of_date": as_of.isoformat(),
                "only_active": bool(only_active),
                "classification_levels": list(classification_levels or []),
            },
        )
        return response

    async def search_approximate(
        self,
        *,
        principal_id: UUID,
        raw_query: str,
        mode: str = "auto",
        category_ids: list[UUID] | None = None,
        doc_types: list[str] | None = None,
        issuing_body: str | None = None,
        as_of_date: date | None = None,
        only_active: bool = False,
        include_expired: bool = False,
        classification_levels: list[str] | None = None,
        clearance_rank: int | None = None,
        page: int = 1,
        page_size: int = 20,
        clause_page: int = 1,
        clause_page_size: int = 5,
    ) -> SearchResponse:
        parsed = parse_search_query(raw_query, mode)
        as_of = as_of_date or date.today()
        page = max(1, int(page))
        page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
        clause_page = max(1, int(clause_page))
        clause_page_size = max(1, min(int(clause_page_size), MAX_PAGE_SIZE))
        if page * page_size > self._max_page_depth:
            raise SearchQueryError("PAGE_TOO_DEEP")
        results, totals, _, snapshot_ok, _ = await self._read_document_page(
            principal_id=principal_id, parsed=parsed, category_ids=category_ids,
            doc_types=doc_types, issuing_body=issuing_body, as_of_date=as_of,
            only_active=only_active, include_expired=include_expired,
            classification_levels=classification_levels,
            clearance_rank=clearance_rank, page=page, page_size=page_size,
            clause_page=clause_page, clause_page_size=clause_page_size,
            approximate_only=True, include_approximate_count=False,
        )
        total_documents = totals["documents"]
        approximate_total = totals["clauses"]
        return SearchResponse(
            query=self._query_info(parsed),
            phrase_found=False,
            totals=SearchTotals(
                documents=total_documents,
                clauses=approximate_total,
                approximate_matches_hidden=0,
                capped=bool(totals["capped"]),
                count_cap=self._count_cap,
            ),
            page=page,
            page_size=page_size,
            has_more=page * page_size < total_documents,
            effectivity_snapshot_status="ok" if snapshot_ok else "stale",
            results=results,
            approximate=SearchApproximate(
                collapsed=False,
                total_clauses=approximate_total,
                capped=bool(totals["capped"]),
            ),
            empty_reason=None if results else SearchEmptyReason.NO_RESULTS,
            clause_level_warning=_clause_level_warning(results),
            data_date=_data_date(results),
        )

    # ------------------------------------------------------------- internals
    @asynccontextmanager
    async def _search_connection(
        self, principal_id: UUID, *, clearance_rank: int | None = None
    ) -> AsyncIterator[Any]:
        try:
            await asyncio.wait_for(
                self._search_slots.acquire(), timeout=self._queue_wait_seconds
            )
        except TimeoutError as exc:
            raise SearchQueryError(
                "SEARCH_BUSY", 429, details={"retry_after_seconds": 2}
            ) from exc
        try:
            # One wall-clock budget includes pool acquisition, ACL, counts and
            # all tier queries. PostgreSQL's timeout alone only covers one statement.
            async with asyncio.timeout(self._statement_timeout_ms / 1000):
                async with self._pool.acquire() as connection:
                    async with connection.transaction():
                        await self._set_session(
                            connection, principal_id, clearance_rank=clearance_rank
                        )
                        yield connection
        except Exception as exc:
            if isinstance(exc, TimeoutError) or exc.__class__.__name__ == "QueryCanceledError":
                raise SearchQueryError("SEARCH_TIMEOUT", 504) from exc
            raise
        finally:
            self._search_slots.release()

    async def _read_document_page(
        self, *, principal_id: UUID, parsed: SearchQuery,
        category_ids: list[UUID] | None, doc_types: list[str] | None,
        issuing_body: str | None, as_of_date: date, only_active: bool,
        page: int, page_size: int, clause_page: int, clause_page_size: int,
        approximate_only: bool, include_approximate_count: bool,
        include_expired: bool = False,
        classification_levels: list[str] | None = None,
        clearance_rank: int | None = None,
    ) -> tuple[list[SearchDocument], dict[str, int], int, bool, bool]:
        clause_end = clause_page * clause_page_size
        if clause_end > 2**63 - 1:
            raise SearchQueryError("PAGE_TOO_DEEP")
        totals = {"documents": 0, "clauses": 0, "approximate": 0, "capped": 0}
        candidate_limit = self._count_cap + 1
        async with self._search_connection(
            principal_id, clearance_rank=clearance_rank
        ) as connection:
            snapshot_ok = bool(await connection.fetchval(_SNAPSHOT_SQL))
            allowed = await self._allowed_document_ids(connection)
            if not allowed:
                return [], totals, 0, snapshot_ok, False
            rank_filter: list[int] | None = None
            if classification_levels:
                eff = int(await connection.fetchval(
                    "SELECT app_effective_clearance($1)", principal_id
                ))
                rank_filter = parse_classification_rank_filter(
                    classification_levels, max_rank=eff
                )
                if not rank_filter:
                    return [], totals, len(allowed), snapshot_ok, False
            versions = await self._selected_version_ids(
                connection, allowed, as_of_date, classification_ranks=rank_filter,
                category_ids=category_ids, doc_types=doc_types,
                issuing_body=issuing_body.strip() if issuing_body else None,
                include_expired=include_expired,
            )
            if not versions:
                return [], totals, len(allowed), snapshot_ok, False
            doc_number_filter = parsed.document_number or ""
            if doc_number_filter:
                matched_versions = await self._number_matched_version_ids(
                    connection, versions, doc_number_filter
                )
                if matched_versions:
                    versions = matched_versions
                else:
                    doc_number_filter = ""
            elif parsed.short_document_number:
                short_matches = await self._short_number_matched_versions(
                    connection, versions, parsed.short_document_number,
                    doc_type=parsed.inferred_doc_type,
                )
                if short_matches:
                    versions = [vid for vid, _ in short_matches]
                    unique_nums = {
                        canonical_document_number(num) for _, num in short_matches if num
                    }
                    doc_number_filter = (
                        next(iter(unique_nums))
                        if len(unique_nums) == 1
                        else parsed.short_document_number
                    )
            params = self._params(
                parsed=parsed, category_ids=None, doc_types=None,
                issuing_body=None,
                as_of_date=as_of_date, only_active=only_active, limit=MAX_CANDIDATES,
                terms_array=list(dict.fromkeys([*parsed.terms, *map(fold_text, parsed.terms)])),
                version_ids=versions,
            )
            window_params = (*params, doc_number_filter,
                             (page - 1) * page_size + 1, page * page_size,
                             clause_end - clause_page_size + 1, clause_end,
                             fold_text(parsed.terms_text))
            base_sql = _BASE_SQL.replace(
                _EXPIRED_CLAUSE_FILTER, "" if include_expired else _CLAUSE_NOT_EXPIRED_SQL
            )
            paths = parsed.article_paths if doc_number_filter else []
            if paths:
                base_sql = restrict_to_paths(base_sql)
                window_params = (*window_params, paths)
            kind = "approximate" if approximate_only else parsed.match_kind
            rows = await self._fetch_rows(
                connection, document_page_sql(base_sql, kind, candidate_limit), window_params,
            )
            if kind == "phrase" and not rows[0]["total_clauses"]:
                kind = "terms"
                rows = await self._fetch_rows(
                    connection, document_page_sql(base_sql, kind, candidate_limit),
                    window_params,
                )
            if (
                not rows[0]["total_clauses"]
                and parsed.date_hint is not None
                and not doc_number_filter
                and not parsed.short_document_number
            ):
                date_versions = await self._date_matched_version_ids(
                    connection, versions, parsed.date_hint, doc_type=parsed.date_doc_type
                )
                if not date_versions and parsed.date_doc_type is not None:
                    date_versions = await self._date_matched_version_ids(
                        connection, versions, parsed.date_hint, doc_type=None
                    )
                if date_versions:
                    date_sql = _DATE_DIRECT_PAGE_SQL.replace(
                        _EXPIRED_CLAUSE_FILTER, "" if include_expired else _CLAUSE_NOT_EXPIRED_SQL
                    )
                    rows = await self._fetch_rows(
                        connection,
                        date_sql,
                        (
                            date_versions,
                            as_of_date,
                            only_active,
                            (page - 1) * page_size + 1,
                            page * page_size,
                            clause_end - clause_page_size + 1,
                            clause_end,
                        ),
                    )
            totals["documents"] = int(rows[0]["total_documents"])
            totals["clauses"] = int(rows[0]["total_clauses"])
            if totals["clauses"] > self._count_cap:
                # Owner decision 05/11: above the cap show "more than N" and rank
                # within the clauses examined instead of scoring every match.
                totals["clauses"] = self._count_cap
                totals["capped"] = 1
            phrase_found = bool(rows[0]["phrase_found"])
            if (include_approximate_count and not paths
                    and kind == "terms" and totals["clauses"] <= 200):
                count = await connection.fetchrow(
                    self._approx_count_sql(include_expired=include_expired),
                    *params, doc_number_filter,
                )
                totals["approximate"] = int(count["approximate"] or 0)
            page_rows = [row for row in rows if row["node_id"] is not None]
            doc_views, node_views, data_date = await load_effectivity(
                connection, document_ids=[row["document_id"] for row in page_rows],
                node_ids=[row["node_id"] for row in page_rows], as_of=as_of_date,
            )
            del data_date
        hits = []
        included = set()
        matched_counts = {}
        for row in rows:
            if row["node_id"] is None:
                continue
            hit = _row_to_hit(row, int(row["tier"]), row["score"])
            self._decorate(hit, parsed)
            hits.append(hit)
            matched_counts[hit.document_id] = int(row["matched_clause_count"])
            if row["include_clause"]:
                included.add(hit.node_id)
        groups, _, _ = self._group_hits(
            hits, parsed=parsed, page=1, page_size=page_size, as_of=as_of_date,
            clause_page=1, clause_page_size=MAX_PAGE_SIZE + 1,
        )
        for group in groups:
            group.clauses = [clause for clause in group.clauses if clause.node_id in included]
            group.effectivity = doc_views.get(group.document_id)
            for clause in group.clauses:
                clause.effectivity = clause_view(group.effectivity, node_views.get(clause.node_id))
            group.matched_clause_count = matched_counts[group.document_id]
            group.clause_page = clause_page
            group.clause_page_size = clause_page_size
            group.has_more_clauses = clause_end < group.matched_clause_count
        return groups, totals, len(allowed), snapshot_ok, phrase_found

    async def _fetch_rows(self, connection: Any, sql: str, params: tuple[Any, ...]) -> list[Any]:
        try:
            return list(await connection.fetch(sql, *params))
        except Exception as exc:  # asyncpg.QueryCanceledError and friends
            if exc.__class__.__name__ in {"QueryCanceledError", "TimeoutError"}:
                raise SearchQueryError("SEARCH_TIMEOUT", 504) from exc
            raise

    async def _set_session(
        self, connection: Any, principal_id: UUID, *, clearance_rank: int | None = None
    ) -> None:
        await set_user_security_context(
            connection, principal_id, clearance_rank=clearance_rank
        )
        await connection.execute(
            f"SET LOCAL statement_timeout = {self._statement_timeout_ms}"
        )
        # asyncpg re-uses prepared statements; after five runs PostgreSQL may
        # switch to a generic plan that ignores the actual terms/ids and scans
        # every node (seconds instead of milliseconds).  Always plan per query.
        await connection.execute("SET LOCAL plan_cache_mode = force_custom_plan")

    async def _allowed_document_ids(self, connection: Any) -> list[UUID]:
        return [
            row["document_id"]
            for row in await connection.fetch(ALLOWED_DOCUMENTS_SQL)
        ]

    @staticmethod
    async def _selected_version_ids(
        connection: Any,
        allowed_doc_ids: list[UUID],
        as_of_date: date,
        *,
        classification_ranks: list[int] | None = None,
        publication_date_from: date | None = None,
        publication_date_to: date | None = None,
        category_ids: list[UUID] | None = None,
        doc_types: list[str] | None = None,
        issuing_body: str | None = None,
        include_expired: bool = False,
    ) -> list[UUID]:
        return [
            row["version_id"]
            for row in await connection.fetch(
                _SELECTED_VERSIONS_SQL,
                list(allowed_doc_ids),
                as_of_date,
                classification_ranks or None,
                publication_date_from,
                publication_date_to,
                list(category_ids) if category_ids else None,
                list(doc_types) if doc_types else None,
                issuing_body or None,
                bool(include_expired),
            )
        ]

    @staticmethod
    async def _number_matched_version_ids(
        connection: Any,
        version_ids: list[UUID],
        number_key: str,
    ) -> list[UUID]:
        if not version_ids or not number_key:
            return []
        return [
            row["version_id"]
            for row in await connection.fetch(
                _MATCHED_NUMBER_VERSIONS_SQL,
                list(version_ids),
                number_key,
            )
        ]

    @staticmethod
    async def _short_number_matched_versions(
        connection: Any,
        version_ids: list[UUID],
        short_key: str,
        *,
        doc_type: str | None = None,
    ) -> list[tuple[UUID, str]]:
        if not version_ids or not short_key:
            return []
        return [
            (row["version_id"], str(row["document_number"] or ""))
            for row in await connection.fetch(
                _MATCHED_SHORT_NUMBER_VERSIONS_SQL,
                list(version_ids),
                short_key,
                doc_type,
            )
        ]

    @staticmethod
    async def _date_matched_version_ids(
        connection: Any,
        version_ids: list[UUID],
        pub_date: date,
        *,
        doc_type: str | None = None,
    ) -> list[UUID]:
        if not version_ids:
            return []
        return [
            row["version_id"]
            for row in await connection.fetch(
                _MATCHED_DATE_VERSIONS_SQL,
                list(version_ids),
                pub_date,
                doc_type,
            )
        ]

    def _approx_count_sql(self, *, include_expired: bool = False) -> str:
        return (
            _APPROX_COUNT_SQL_TEMPLATE
            .replace(_EXPIRED_CLAUSE_FILTER, "" if include_expired else _CLAUSE_NOT_EXPIRED_SQL)
            .replace(TIER_KIND, "approximate")
            .replace(TERMS_FOLDED_EXPR, "''::text")
            .replace(NODE_FILTER, _APPROX_NODE_FILTER)
            .replace("/*limit*/", str(self._approximate_count_limit))
        )

    def _params(
        self,
        *,
        parsed: SearchQuery,
        category_ids: list[UUID] | None,
        doc_types: list[str] | None,
        issuing_body: str | None,
        as_of_date: date,
        only_active: bool,
        limit: int,
        terms_array: list[str],
        version_ids: list[UUID],
    ) -> tuple[Any, ...]:
        """Parameter positions are fixed by the SQL constants above."""

        return (
            parsed.phrase_normalized,
            parsed.phrase_folded,
            terms_array or None,
            category_ids or None,
            doc_types or None,
            issuing_body or None,
            as_of_date,
            bool(only_active),
            max(1, min(int(limit), MAX_CANDIDATES)),
            parsed.terms_text,
            list(version_ids),
        )

    def _decorate(self, hit: SearchHit, parsed: SearchQuery) -> None:
        spans: list[tuple[int, int]] = []
        if hit.tier == 1 and parsed.phrase:
            span = _find_phrase_span(hit.quote_exact, parsed.phrase)
            if span is not None:
                spans = [span]
        elif hit.tier == 3:
            spans = _find_term_spans(hit.quote_exact, parsed.terms)
        snippet, snippet_start, highlights = _build_snippet(hit.quote_exact, spans)
        hit.snippet = snippet
        hit.snippet_start = snippet_start
        hit.highlights = highlights

    @staticmethod
    def _verify_phrase(content: str, phrase: str) -> bool:
        return _verify_phrase(content, phrase)

    @staticmethod
    def _query_info(parsed: SearchQuery) -> SearchQueryInfo:
        return SearchQueryInfo(
            original=parsed.original,
            phrase=parsed.phrase,
            mode=parsed.mode,
            normalization_revision=parsed.normalization_revision,
        )

    def _group_hits(
        self,
        hits: list[SearchHit],
        *,
        parsed: SearchQuery,
        page: int,
        page_size: int,
        as_of: date,
        clause_page: int = 1,
        clause_page_size: int = 5,
    ) -> tuple[list[SearchDocument], int, int]:
        documents: dict[str, list[SearchHit]] = {}
        for hit in hits:
            documents.setdefault(hit.document_id, []).append(hit)
        total_clauses = len(hits)
        ordered = sorted(
            documents.items(),
            key=lambda item: min(
                (hit.tier, -hit.score, hit.node_id) for hit in item[1]
            ),
        )
        if parsed.document_number:
            ordered.sort(
                key=lambda item: (
                    canonical_document_number(item[1][0].document_number or "")
                    != parsed.document_number
                )
            )
        total_documents = len(ordered)
        start = (page - 1) * page_size
        page_items = ordered[start : start + page_size]
        results: list[SearchDocument] = []
        for document_id, doc_hits in page_items:
            doc_hits = sorted(doc_hits, key=lambda hit: (hit.tier, -hit.score, hit.node_id))
            first = doc_hits[0]
            clause_start = (clause_page - 1) * clause_page_size
            clause_end = clause_start + clause_page_size
            page_hits = doc_hits[clause_start:clause_end]
            clauses = [
                SearchClause(
                    node_id=hit.node_id,
                    label=hit.label,
                    page=hit.page,
                    match_type=hit.match_type,
                    amendment_state=AmendmentState.of(hit.amendment_state),
                    amendment_as_of=as_of,
                    quote_exact=hit.quote_exact,
                    snippet=hit.snippet,
                    snippet_start=hit.snippet_start,
                    highlights=hit.highlights,
                    viewer_url=self._viewer_url(hit.node_id, as_of),
                    source_hash=hit.source_hash,
                )
                for hit in page_hits
            ]
            results.append(
                SearchDocument(
                    document_id=document_id,
                    document_version_id=first.document_version_id,
                    document_number=first.document_number,
                    title=first.title,
                    doc_type=first.doc_type,
                    issuing_body=first.issuing_body,
                    official_url=first.official_url,
                    matched_clause_count=len(doc_hits),
                    clause_page=clause_page,
                    clause_page_size=clause_page_size,
                    has_more_clauses=clause_end < len(doc_hits),
                    clauses=clauses,
                    classification_level=first.classification_level,
                    classification_rank=first.classification_rank,
                )
            )
        return results, total_documents, total_clauses

    @staticmethod
    def _empty_reason(
        *,
        parsed: SearchQuery,
        results: list[SearchDocument],
        total_clauses: int,
        authorized_documents: int,
        phrase_found: bool,
    ) -> SearchEmptyReason | None:
        if total_clauses == 0:
            if authorized_documents == 0:
                return SearchEmptyReason.NO_AUTHORIZED_DOCUMENTS
            if parsed.is_phrase:
                return SearchEmptyReason.PHRASE_NOT_FOUND
            return SearchEmptyReason.NO_RESULTS
        if parsed.is_phrase and not phrase_found:
            return SearchEmptyReason.PHRASE_NOT_FOUND
        return None

    @staticmethod
    def _viewer_url(node_id: str, as_of: date) -> str:
        return f"/api/v1/citations/ev_{node_id}/pdf?as_of_date={as_of.isoformat()}"

    async def _audit(
        self,
        principal_id: UUID,
        parsed: SearchQuery,
        response: SearchResponse,
        started: float,
        filters: dict[str, Any] | None = None,
    ) -> None:
        if not self._audit_enabled:
            return
        max_rank = max(
            (doc.classification_rank for doc in response.results), default=0
        )
        is_classified = max_rank >= 1
        metadata = {
            "query_sha256": hashlib.sha256(parsed.original.encode("utf-8")).hexdigest(),
            "query_length": len(parsed.original),
            "mode": parsed.mode,
            "filters": {
                **(filters or {}),
                "page": response.page,
                "page_size": response.page_size,
            },
            "documents": response.totals.documents,
            "clauses": response.totals.clauses,
            "max_classification_rank": max_rank,
            "document_ids": [doc.document_id for doc in response.results[:50]],
            # Lets operators tune EVIDENCE_SEARCH_COUNT_CAP from real usage.
            "capped": response.totals.capped,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if self._audit_writer is not None:
            try:
                await self._audit_writer.enqueue(
                    principal_id=principal_id,
                    action="search.query",
                    target_type="search",
                    target_id=None,
                    metadata=metadata,
                    durable=is_classified,
                    timeout_seconds=5.0 if is_classified else 0.5,
                )
            except AuditUnavailableError as exc:
                raise SearchQueryError("AUDIT_UNAVAILABLE", 503) from exc
            return
        try:
            wait = 5.0 if is_classified else 0.25
            async with asyncio.timeout(wait), self._pool.acquire() as connection:
                async with connection.transaction():
                    await append_audit(
                        connection,
                        principal_id=principal_id,
                        action="search.query",
                        target_type="search",
                        target_id=None,
                        metadata=metadata,
                    )
        except TimeoutError as exc:
            if is_classified:
                raise SearchQueryError("AUDIT_UNAVAILABLE", 503) from exc
            logger.warning("search audit append timed out")
        except Exception as exc:
            if is_classified:
                raise SearchQueryError("AUDIT_UNAVAILABLE", 503) from exc
            logger.warning("search audit append failed", exc_info=True)


def _clause_level_warning(results: list[SearchDocument]) -> str | None:
    """Shown while any listed document lacks a computed clause-level review."""

    if any(
        result.effectivity is None or not result.effectivity.clause_level_reviewed
        for result in results
    ):
        return CLAUSE_LEVEL_WARNING
    return None


def _data_date(results: list[SearchDocument]) -> date | None:
    return next(
        (item.effectivity.data_date for item in results if item.effectivity is not None), None
    )


class AmendmentState:
    """Small adapter so invalid stored values fail safe instead of raising."""

    @staticmethod
    def of(value: str) -> AmendmentStatus:
        try:
            return AmendmentStatus(value)
        except ValueError:
            return AmendmentStatus.UNKNOWN


class SlidingWindowRateLimiter:
    def __init__(
        self,
        *,
        limit: int,
        window_seconds: float = 60.0,
        state_store: StateStore | None = None,
    ) -> None:
        self._limit = max(1, int(limit))
        self._window = float(window_seconds)
        self._state_store = state_store
        self._events: dict[str, deque[float]] = {}
        self._lock: asyncio.Lock | None = None

    async def check(self, principal_id: UUID) -> None:
        key = str(principal_id)
        if self._state_store is not None:
            allowed, retry_after = await self._state_store.sliding_window_allow(
                key, limit=self._limit, window_seconds=self._window
            )
            if not allowed:
                raise SearchQueryError(
                    "RATE_LIMITED",
                    429,
                    details={"retry_after_seconds": max(1, retry_after)},
                )
            return
        if self._lock is None:
            self._lock = asyncio.Lock()
        now = time.monotonic()
        async with self._lock:
            if len(self._events) > 256:
                cutoff = now - self._window
                expired = [
                    k for k, q in self._events.items() if not q or q[-1] <= cutoff
                ]
                for k in expired:
                    self._events.pop(k, None)
            bucket = self._events.setdefault(key, deque())
            while bucket and bucket[0] <= now - self._window:
                bucket.popleft()
            if len(bucket) >= self._limit:
                # Seconds until the oldest hit leaves the window (N25).
                remaining = bucket[0] + self._window - now
                retry_after = max(1, int(math.ceil(remaining)))
                raise SearchQueryError(
                    "RATE_LIMITED",
                    429,
                    details={"retry_after_seconds": retry_after},
                )
            bucket.append(now)

    async def refund(self, principal_id: UUID) -> None:
        """Undo the most recent recorded hit (used when rejected by concurrency slots)."""
        key = str(principal_id)
        if self._state_store is not None:
            refund_fn = getattr(self._state_store, "sliding_window_refund", None)
            if callable(refund_fn):
                await refund_fn(key)
            return
        if self._lock is None:
            return
        async with self._lock:
            bucket = self._events.get(key)
            if bucket:
                bucket.pop()
