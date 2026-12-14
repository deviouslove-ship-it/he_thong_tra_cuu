"""Batched indicator lookup in the same authorized versions as legal search."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any
from uuid import UUID

from ..auth_acl.policy import Principal
from ..documents.doc_types import DOC_TYPE_LABELS
from ..storage.authorized_search import SELECTED_VERSIONS_SQL
from ..storage.security_context import set_user_security_context
from .intent import QuerySignals, covers_indicator, entity_key, indicator_terms, named_entities

_SCOPE = f"""
WITH eligible AS ({SELECTED_VERSIONS_SQL}),
scoped AS (
 SELECT d.id, d.title, d.doc_type, d.document_number, d.issuing_body,
        d.classification_level, d.classification_rank, v.id AS version_id, v.publication_date
 FROM eligible e
 JOIN document_versions v ON v.id = e.version_id
 JOIN documents d ON d.id = v.document_id
 WHERE d.suspended_at IS NULL AND d.deleted_at IS NULL
   AND ($6::date IS NULL OR v.publication_date >= $6)
   AND ($7::date IS NULL OR v.publication_date <= $7)
   AND d.classification_rank <= $8::int
)
"""

# The ordered measure can be in any approved node. A trailing qualifier may be
# in the title when a row names the compound measure but leaves out its context.
_MATCH = _SCOPE + r"""
, measured AS (
 SELECT s.*, hit.clauses,
        row_number() OVER (PARTITION BY s.issuing_body, substring(s.title FROM $14)
                           ORDER BY s.publication_date DESC NULLS LAST, s.id) AS priority
 FROM scoped s
 JOIN LATERAL (
    SELECT count(*) AS clauses
    FROM document_nodes n
    WHERE n.document_version_id = s.version_id AND n.review_status = 'approved'
      AND to_tsvector('simple', n.text_folded) @@ phraseto_tsquery('simple', $10)
      AND (to_tsvector('simple', n.text_folded) @@ phraseto_tsquery('simple', $11)
           OR s.id = ANY($12::uuid[]))
      AND ($13::text[] IS NULL OR s.title ~ $14 OR n.text_folded ~ $14)
      AND n.text_original ~ '[0-9]' AND node_source_text_valid(n.id)
 ) hit ON hit.clauses > 0
 WHERE ($9::text[] IS NULL OR s.issuing_body = ANY($9))
   AND ($13::text[] IS NULL OR s.title !~ '(?<![0-9])(19|20)[0-9]{2}(?![0-9])'
        OR s.title ~ $14)
)
SELECT *, count(*) OVER () AS matches
FROM measured
ORDER BY priority, publication_date DESC NULLS LAST, id
LIMIT $15
"""


async def discover_measure(
    pool: Any, principal: Principal, signals: QuerySignals, *,
    category_ids: list[UUID] | None, doc_types: list[str] | None, as_of_date: date | None,
    publication_date_from: date | None, publication_date_to: date | None,
    include_expired: bool, limit: int,
) -> dict[str, Any] | None:
    args = (as_of_date or date.today(), category_ids or None, doc_types or None,
            None, include_expired, publication_date_from, publication_date_to,
            principal.clearance_rank)
    async with asyncio.timeout(15), pool.acquire() as conn, conn.transaction():
        await set_user_security_context(conn, principal.id, clearance_rank=principal.clearance_rank)
        rows = await conn.fetch(_SCOPE + "SELECT DISTINCT issuing_body FROM scoped "
                               "WHERE issuing_body IS NOT NULL", *args)
        names = [str(r["issuing_body"]) for r in rows]
        selected, ambiguous = await asyncio.to_thread(named_entities, names, signals.raw_prompt)
        if ambiguous:
            return {"query": signals.raw_prompt, "items": [], "total_found": 0,
                    "notice": "Tên viết tắt trùng nhiều đơn vị. Hãy ghi đầy đủ tên đơn vị."}
        issuers = [n for n in names if entity_key(n) in selected]
        terms = indicator_terms(signals, issuers)
        if not terms:
            return None
        short = terms
        qualified: list[UUID] = []
        if len(terms) >= 3 and signals.is_ratio:
            short = terms[:-1]
            titles = await conn.fetch(_SCOPE + "SELECT id, title FROM scoped WHERE "
                                     "($9::text[] IS NULL OR issuing_body = ANY($9))",
                                     *args, issuers or None)
            qualified = [r["id"] for r in titles if covers_indicator(terms[-1:], r["title"] or "")]
        years = sorted(signals.years)
        pattern = r"(?<![0-9])(" + "|".join(years) + r")(?![0-9])" if years else None
        hits = await conn.fetch(_MATCH, *args, issuers or None, " ".join(short),
                                " ".join(terms), qualified, years or None, pattern, limit)
    if not hits:
        return None
    items = [
        dict(document_id=str(r["id"]), title=r["title"], document_number=r["document_number"],
             doc_type=r["doc_type"], doc_type_label=DOC_TYPE_LABELS.get(r["doc_type"], "Văn bản"),
             issuing_body=r["issuing_body"], classification_level=r["classification_level"],
             classification_rank=r["classification_rank"], matched_clauses=r["clauses"],
             publication_date=r["publication_date"].isoformat() if r["publication_date"] else None,
             indicator_matched=True, snippet="")
        for r in hits
    ]
    missing = selected - {entity_key(r["issuing_body"] or "") for r in hits}
    notice = None
    if missing:
        absent = sorted(n for n in issuers if entity_key(n) in missing)
        notice = "Chưa tìm đủ căn cứ trong kết quả cho " + ", ".join(absent) + "."
        for item in items:
            item["indicator_matched"] = False
    return {"query": signals.raw_prompt, "understood": None, "total_found": hits[0]["matches"],
            "items": items, "notice": notice}
