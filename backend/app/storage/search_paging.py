"""Page documents and clauses in PostgreSQL before transferring source text."""

from __future__ import annotations

import re

# Placeholder replaced by a node-only (document_nodes column) superset of the tier
# condition; pushing it into ``matched_nodes`` lets PostgreSQL use the GIN index
# before joining spans, pages and effectivity rows (L06).
NODE_FILTER = "/*node_filter*/"
TIER_KIND = "/*tier_kind*/"
TERMS_FOLDED_EXPR = "/*terms_folded*/"

_VI_UPPER = "ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ"
_NUM_FOLD_FROM = (
    "àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩ"
    "òóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    "ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨ"
    "ÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐÐ"
    "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
)
_NUM_FOLD_TO = (
    "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiii"
    "ooooooooooooooooouuuuuuuuuuuyyyyyd"
    "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiii"
    "ooooooooooooooooouuuuuuuuuuuyyyyydd"
    "-------"
)


def number_key_sql(column: str) -> str:
    """SQL search key for a document number; mirrors ``canonical_document_number``."""

    translated = (
        f"lower(translate(regexp_replace(COALESCE({column}, ''), '\\s+', '', 'g'), "
        f"'{_NUM_FOLD_FROM}', '{_NUM_FOLD_TO}'))"
    )
    without_prefix = f"regexp_replace({translated}, '^so:?([0-9])', '\\1')"
    return f"btrim(regexp_replace({without_prefix}, '--+', '-', 'g'), '.-/')"


def number_match_sql(column: str, param: str = "$12") -> str:
    """Match either an exact canonical số hiệu or a short '<num>/<year>' prefix."""

    key = number_key_sql(column)
    stripped = f"regexp_replace({key}, '^0+(?=[0-9])', '')"
    return f"({key} = {param} OR {stripped} = {param} OR {stripped} LIKE ({param} || '/%'))"


def vi_lower_sql(expression: str, *, builtin_unicode: bool = False) -> str:
    """Lower-case Vietnamese text in SQL independent of the database locale.

    Under the ``C`` collation PostgreSQL ``lower()`` and the ``simple`` text
    search parser only fold ASCII, so ``Định`` and ``định`` would not match.
    ``builtin_unicode`` uses the PostgreSQL 17+ ``pg_c_utf8`` collation, which
    applies full Unicode case mapping about 30x faster than ``translate``.
    """

    if builtin_unicode:
        return f"lower(({expression}) COLLATE pg_c_utf8)"
    return f"lower(translate({expression}, '{_VI_UPPER}', '{_VI_UPPER.lower()}'))"


# Stable tie-break for equal-ranked clauses (G2 exact and relation channels, RRF fusion).
# A node UUID is random per import, so two imports of the same files would order equal
# scores differently.  The position of the clause is identical in every import:
#   document number, SHA-256 of the file (separates documents that share a number),
#   then ``document_nodes.path`` whose prefix is the clause's sequence in the text
#   (Điều -> Khoản -> Điểm in reading order, e.g. ``000034:chuong:II/dieu:6/khoan:4``).
# Text is compared bytewise (``COLLATE "C"`` here, code-point order in Python), so the
# result does not depend on the locale of the database server.
_SEQUENCE_PREFIX = re.compile(r"^([0-9]{1,18}):")
NO_STABLE_KEY: tuple[int, str, str, int, int, str] = (1, "", "", 1, 0, "")


def stable_clause_key(
    document_number: str | None, source_hash: str | None, path: str | None
) -> tuple[int, str, str, int, int, str]:
    """Python twin of :func:`stable_order_sql`; the leading 0 ranks known clauses first."""

    match = _SEQUENCE_PREFIX.match(path or "")
    return (0, document_number or "", source_hash or "", 0 if match else 1,
            int(match.group(1)) if match else 0, path or "")


def stable_order_sql(number: str, source_hash: str, path: str, node_id: str) -> str:
    """ORDER BY terms equal to ``stable_clause_key``; ``node_id`` only as the last resort."""

    has_sequence = f"{path} ~ '^[0-9]{{1,18}}:'"
    return (
        f"""COALESCE({number}, '') COLLATE "C", COALESCE({source_hash}, '') COLLATE "C", """
        f"CASE WHEN {has_sequence} THEN 0 ELSE 1 END, "
        f"CASE WHEN {has_sequence} THEN split_part({path}, ':', 1)::bigint ELSE 0 END, "
        f"""COALESCE({path}, '') COLLATE "C", {node_id}"""
    )


_NUMBER_MATCH = number_match_sql("document_number", "$12")
_CONTENT_LOWER = vi_lower_sql("text_normalized")
_EXACT = f"""(
    position(' ' || $1 || ' ' in ' ' || trim(regexp_replace(
        {_CONTENT_LOWER}, '[^0-9a-zA-ZÀ-ỹĐđ]+', ' ', 'g')) || ' ') > 0
)"""
_FOLDED = """(
    position(' ' || $2 || ' ' in ' ' || trim(regexp_replace(
        text_folded, '[^0-9a-zA-ZÀ-ỹĐđ]+', ' ', 'g')) || ' ') > 0
)"""
_ALL_TERMS = """(
    tsv_indexed @@ plainto_tsquery('simple'::regconfig, $10)
    OR tsv_folded @@ plainto_tsquery('simple'::regconfig, $17)
)"""
# Any of the terms ($3, accented + folded variants) as one indexable tsquery.
# Terms are tokenizer output (letters/digits only), so quoting them is safe.
ANY_TERM_TSQUERY = """to_tsquery('simple'::regconfig, array_to_string(ARRAY(
    SELECT '''' || term || '''' FROM unnest($3::text[]) AS term), ' | '))"""
_PARTIAL = f"""(
    tsv_indexed @@ {ANY_TERM_TSQUERY}
    OR tsv_folded @@ {ANY_TERM_TSQUERY}
)"""


def _render_node_filter(
    base_sql: str,
    node_condition: str,
    *,
    kind: str = "phrase",
    terms_folded_expr: str = "$17::text",
) -> str:
    """Push the node-only tier condition into the ``matched_nodes`` CTE (L06)."""

    rendered = (
        base_sql.replace(TIER_KIND, "phrase" if kind == "literal" else kind)
        .replace(TERMS_FOLDED_EXPR, terms_folded_expr)
    )
    if kind in {"phrase", "literal"}:
        # The simple text index can attach punctuation to either edge token.
        # Fetch on the inner phrase when possible. For one or two words include
        # the curly quote forms in a single GIN lookup. The node condition below
        # always checks the full phrase and boundaries against the source text.
        inner = "substring($2::text from '^[^ ]+ (.+) [^ ]+$')"
        rendered = rendered.replace(
            "$2::text, $3::text[],",
            f"""COALESCE({inner}, $2::text),
            CASE WHEN {inner} IS NULL THEN
                ARRAY[split_part($2, ' ', 1), '“' || split_part($2, ' ', 1),
                      $2 || '”', '“' || $2 || '”']
            ELSE $3::text[] END,""",
        ).replace(
            f"$10::text, {terms_folded_expr}, $12::text, 'phrase',",
            f"""$10::text, COALESCE({inner}, {terms_folded_expr}), $12::text,
            CASE WHEN $12::text <> '' OR {inner} IS NOT NULL
                 THEN 'phrase' ELSE 'approximate' END,""",
        )
    if NODE_FILTER not in rendered:
        return rendered
    return rendered.replace(NODE_FILTER, node_condition)


def document_page_sql(base_sql: str, kind: str, candidate_limit: int | None = None) -> str:
    """All values are bound parameters; ``kind`` is an internal constant.

    ``candidate_limit`` bounds how many matching clauses are verified, scored
    and counted (configured integer, rendered as a literal).  Callers pass
    ``cap + 1`` so a total above the cap can be detected.
    """
    condition, node_condition, tier, score = _tier_parts(kind)
    limit_sql = ""
    if candidate_limit is not None:
        limit_sql = (
            f"\n    ORDER BY {tier}, {score} DESC,"
            f""" COALESCE(document_number, '') COLLATE "C","""
            f""" COALESCE(source_hash, '') COLLATE "C", node_id"""
            f"\n    LIMIT {max(1, int(candidate_limit))}"
        )
    folded_title_sql = (
        f"regexp_replace(lower(translate(COALESCE(title, ''), '{_NUM_FOLD_FROM}', "
        f"'{_NUM_FOLD_TO}')), '[^0-9a-z]+', ' ', 'g')"
    )
    folded_query_sql = "btrim(regexp_replace(COALESCE($17::text, ''), '[^0-9a-z]+', ' ', 'g'))"
    return _render_node_filter(base_sql, node_condition, kind=kind) + f"""
, candidates AS MATERIALIZED (
    SELECT base.*, {tier} AS tier, {score} AS score
    FROM base WHERE ({condition}) AND ($17::text IS NULL OR TRUE){limit_sql}
), best_documents AS (
    SELECT DISTINCT ON (document_id) document_id, document_number, source_hash,
           title, tier, score, node_id
    FROM candidates
    ORDER BY document_id, tier, score DESC,
             COALESCE(document_number, '') COLLATE "C",
             COALESCE(source_hash, '') COLLATE "C", node_id
), document_order AS (
    SELECT document_id, row_number() OVER (
        ORDER BY COALESCE($12::text <> '' AND {_NUMBER_MATCH}, FALSE) DESC,
                 COALESCE(length({folded_query_sql}) >= 8
                          AND position({folded_query_sql} in {folded_title_sql}) > 0, FALSE) DESC,
                 tier, score DESC,
                 COALESCE(document_number, '') COLLATE "C",
                 COALESCE(source_hash, '') COLLATE "C",
                 document_id, node_id
    ) AS document_position FROM best_documents
), page_documents AS MATERIALIZED (
    -- At most one page of documents; joined below instead of re-evaluating the
    -- window over every candidate clause.
    SELECT document_id, document_position FROM document_order
    WHERE document_position BETWEEN $13::bigint AND $14::bigint
), totals AS (
    SELECT count(*) AS total_clauses, count(DISTINCT document_id) AS total_documents,
           COALESCE(bool_or(tier = 1), FALSE) AS phrase_found FROM candidates
), ranked AS (
    SELECT c.*, d.document_position,
           count(*) OVER (PARTITION BY c.document_id) AS matched_clause_count,
           row_number() OVER (
               PARTITION BY c.document_id
               ORDER BY c.tier, c.score DESC, c.page_start NULLS LAST, c.node_id
           ) AS clause_position
    FROM candidates c JOIN page_documents d USING (document_id)
), page_rows AS (
    SELECT *, clause_position BETWEEN $15::bigint AND $16::bigint AS include_clause
    FROM ranked WHERE clause_position = 1 OR clause_position BETWEEN $15 AND $16
)
SELECT totals.*, page_rows.* FROM totals LEFT JOIN page_rows ON TRUE
ORDER BY document_position, clause_position
"""


def candidates_sql(base_sql: str, kind: str, limit: int) -> str:
    """Every matching clause (up to ``limit``) in rank order, for the G2 exact channel.

    Same 17 parameters as :func:`document_page_sql`; the window bounds are unused.
    """

    condition, node_condition, tier, score = _tier_parts(kind)
    return _render_node_filter(base_sql, node_condition, kind=kind) + f"""
, candidates AS MATERIALIZED (
    SELECT base.node_id, base.document_id, base.document_number, base.source_hash,
           {tier} AS tier, {score} AS score
    FROM base WHERE ({condition}) AND ($17::text IS NULL OR TRUE)
      AND ($13::bigint IS NULL OR TRUE) AND ($14::bigint IS NULL OR TRUE)
      AND ($15::bigint IS NULL OR TRUE) AND ($16::bigint IS NULL OR TRUE)
    ORDER BY {tier}, {score} DESC,
             COALESCE(base.document_number, '') COLLATE "C",
             COALESCE(base.source_hash, '') COLLATE "C", base.node_id
    LIMIT {max(1, int(limit))}
)
SELECT candidates.node_id, candidates.document_id, candidates.tier, candidates.score
FROM candidates JOIN document_nodes kn ON kn.id = candidates.node_id
ORDER BY COALESCE($12::text <> '' AND EXISTS (
    SELECT 1 FROM documents d WHERE d.id = candidates.document_id
      AND {number_match_sql('d.document_number', '$12')}), FALSE) DESC,
         candidates.tier, candidates.score DESC,
         {stable_order_sql('candidates.document_number', 'candidates.source_hash',
                           'kn.path', 'candidates.node_id')}
"""


def _literal_match(column: str, param: str) -> str:
    # Escape every non-word before testing boundaries. Only whitespace may
    # vary (including soft line breaks). The GIN candidate check runs first.
    return rf"""regexp_replace({column}, '\s+', ' ', 'g') ~
        ('(^|[^0-9a-zA-ZÀ-ỹĐđ])' ||
         regexp_replace({param}, '([^0-9a-zA-ZÀ-ỹĐđ ])', '\\\1', 'g') ||
         '($|[^0-9a-zA-ZÀ-ỹĐđ])')"""


def _tier_parts(kind: str) -> tuple[str, str, str, str]:
    """Return ``(condition, node_condition, tier, score)`` for one internal tier.

    ``condition`` is exact and may reference document columns (number match).
    ``node_condition`` is a node-only superset pushed into ``matched_nodes`` (L06).
    """

    if kind == "literal":
        folded = _literal_match("text_folded", "$2")
        exact = _literal_match(_CONTENT_LOWER, "$1")
        return ("TRUE", folded, f"CASE WHEN {exact} THEN 1 ELSE 2 END",
                "ts_rank_cd(tsv_folded, phraseto_tsquery('simple'::regconfig, $2))")
    if kind == "phrase":
        # Keep any additional terms outside a quoted phrase mandatory.
        terms = f"""({_ALL_TERMS} OR NOT EXISTS (
            SELECT 1 FROM unnest(string_to_array($17::text, ' ')) AS term
            WHERE NOT term = ANY(string_to_array($2::text, ' '))
        ))"""
        condition = (
            f"($1::text <> '' AND {_FOLDED} AND {terms}) "
            f"OR ($12::text <> '' AND {_NUMBER_MATCH})"
        )
        node_condition = (
            f"($1::text <> '' AND {_FOLDED} AND {terms}) OR ($12::text <> '')"
        )
        tier = (
            f"CASE WHEN $12::text <> '' AND {_NUMBER_MATCH} THEN 1 "
            f"WHEN {_EXACT} THEN 1 ELSE 2 END"
        )
        score = """ts_rank_cd(tsv_folded, phraseto_tsquery('simple'::regconfig, $2))"""
    elif kind == "terms":
        condition = f"{_ALL_TERMS} OR ($12::text <> '' AND {_NUMBER_MATCH})"
        node_condition = f"{_ALL_TERMS} OR ($12::text <> '')"
        tier = "3"
        score = """GREATEST(
            ts_rank_cd(tsv_indexed, plainto_tsquery('simple'::regconfig, $10)),
            ts_rank_cd(tsv_folded, plainto_tsquery('simple'::regconfig, $17)))"""
    elif kind == "approximate":
        condition = f"{_PARTIAL} AND NOT {_ALL_TERMS}"
        node_condition = _PARTIAL
        tier = "4"
        score = """(SELECT count(*) FROM unnest($3::text[]) AS term
            WHERE tsv_indexed @@ plainto_tsquery('simple'::regconfig, term)
               OR tsv_folded @@ plainto_tsquery('simple'::regconfig, term))::real"""
    else:
        raise ValueError("Invalid internal search tier")
    return condition, node_condition, tier, score
