"""Normalization revision status and backfill for Search v1.

`text_normalized` and `text_folded` are derived at ingest time.  When the
versioned normalization table changes (for example ``kì -> kỳ``), previously
ingested rows keep the old derived text; the query-side normalizer then no
longer agrees with them.  This module detects that state and can recompute the
derived columns without touching ``text_original``.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from ..audit import append_audit
from ..vietnamese_nlp.unicode_norm import (
    NORMALIZER_REVISION,
    fold_text,
    normalize_text,
)
from .relevance import date_index_tokens
from .security_context import set_system_security_context

logger = logging.getLogger(__name__)


async def normalization_status_connection(connection: Any) -> dict[str, Any]:
    rows = await connection.fetch(
        """SELECT normalization_revision, count(*) AS nodes
           FROM document_nodes
           GROUP BY normalization_revision"""
    )
    revisions = {row["normalization_revision"]: int(row["nodes"]) for row in rows}
    total = sum(revisions.values())
    stale = sum(
        count for revision, count in revisions.items() if revision != NORMALIZER_REVISION
    )
    return {
        "current_revision": NORMALIZER_REVISION,
        "total_nodes": total,
        "stale_nodes": stale,
        "revisions": revisions,
    }


async def normalization_status(pool: Any) -> dict[str, Any]:
    async with pool.acquire() as connection, connection.transaction():
        await set_system_security_context(connection)
        return await normalization_status_connection(connection)


async def backfill_normalization(
    pool: Any,
    *,
    batch_size: int = 500,
    dry_run: bool = False,
    actor_id: UUID | None = None,
) -> dict[str, Any]:
    """Recompute derived normalization columns for every stale node.

    The loop reads a bounded batch, recomputes in Python with exactly the same
    functions used at ingest, updates the three derived fields and increments
    only ``normalization_revision``.  ``text_original`` and ``text_indexed`` are
    deliberately not modified.
    """

    batch_size = max(1, min(int(batch_size), 5000))
    scanned = 0
    updated = 0
    async with pool.acquire() as connection:
        if dry_run:
            async with connection.transaction():
                await set_system_security_context(connection)
                stale = int(
                    await connection.fetchval(
                        "SELECT count(*) FROM document_nodes WHERE normalization_revision <> $1",
                        NORMALIZER_REVISION,
                    )
                    or 0
                )
            return {
                "current_revision": NORMALIZER_REVISION,
                "scanned": stale,
                "updated": stale,
                "dry_run": True,
            }
        while True:
            async with connection.transaction():
                await set_system_security_context(connection)
                rows = await connection.fetch(
                    """SELECT n.id, n.text_original, n.label_original,
                              d.title, d.document_number, d.issuing_body, dv.publication_date
                       FROM document_nodes n
                       JOIN documents d ON d.id = n.document_id
                       JOIN document_versions dv ON dv.id = n.document_version_id
                       WHERE n.normalization_revision <> $1
                       ORDER BY n.id
                       LIMIT $2""",
                    NORMALIZER_REVISION,
                    batch_size,
                )
                if not rows:
                    break
                scanned += len(rows)
                for row in rows:
                    exact_text = row["text_original"] or ""
                    date_tokens = date_index_tokens(
                        f"{row['title'] or ''} {exact_text}",
                        publication_date=row["publication_date"],
                    )
                    indexed = " ".join(
                        part
                        for part in (
                            row["title"],
                            row["document_number"],
                            row["issuing_body"],
                            date_tokens,
                            row["label_original"],
                            exact_text,
                        )
                        if part
                    )
                    await connection.execute(
                        """UPDATE document_nodes
                           SET text_indexed = $2,
                               text_normalized = $3,
                               text_folded = $4,
                               normalization_revision = $5
                           WHERE id = $1
                             AND normalization_revision <> $5""",
                        row["id"],
                        indexed,
                        normalize_text(exact_text),
                        fold_text(exact_text),
                        NORMALIZER_REVISION,
                    )
                    updated += 1
                if actor_id is not None:
                    await append_audit(
                        connection,
                        principal_id=actor_id,
                        action="search.normalization_backfill",
                        target_type="document_nodes",
                        target_id=None,
                        metadata={
                            "batch_nodes": len(rows),
                            "normalization_revision": NORMALIZER_REVISION,
                        },
                    )
    return {
        "current_revision": NORMALIZER_REVISION,
        "scanned": scanned,
        "updated": updated,
        "dry_run": dry_run,
    }
