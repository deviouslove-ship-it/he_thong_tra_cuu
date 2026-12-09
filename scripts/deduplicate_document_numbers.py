"""Safely detect and soft-delete true duplicate documents without harming VBHN or appendices.

Why conservative matching matters:
  * Vietnamese consolidated documents (``VBHN``) reset numbering every year without a year
    in ``document_number`` (e.g. ``01/VBHN-BCA`` of 2019, 2021, 2024 are distinct legal docs).
  * Portal imports often store appendices/forms (``Phu_luc_I.doc``, ``Mau_NA19.doc``) as
    separate rows carrying their parent circular's ``document_number``.

Therefore this script ONLY soft-deletes true duplicates:
  1. Same ``canonical_document_number`` + identical ``original_file_sha256`` or
     ``native_text_fingerprint_v1`` (exact duplicate content); OR
  2. Non-VBHN, non-appendix ``pending_review`` / ``draft`` copy with 0 approved nodes
     when an ``approved`` main document with the same ``canonical_document_number`` already
     exists.

Usage:
    python scripts/deduplicate_document_numbers.py --dry-run
    python scripts/deduplicate_document_numbers.py --apply
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.audit import append_audit  # noqa: E402
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.security_context import set_system_security_context  # noqa: E402
from app.vietnamese_nlp.unicode_norm import canonical_document_number, fold_text  # noqa: E402

_ATTACHMENT_RE = re.compile(r"\b(?:mau|phu\s+luc|bieu\s+mau)\b")

_INVENTORY_SQL = """
SELECT d.id::text AS document_id,
       d.document_number,
       d.title,
       d.doc_type,
       d.issuing_body,
       d.created_at,
       dv.id::text AS latest_version_id,
       dv.review_status::text AS review_status,
       dv.publication_date,
       dv.source_format,
       dv.original_filename,
       dv.original_file_sha256,
       dv.native_text_fingerprint_v1,
       COALESCE((
           SELECT count(*) FROM document_nodes n
           WHERE n.document_version_id = dv.id AND n.review_status = 'approved'
       ), 0) AS approved_nodes,
       COALESCE((
           SELECT count(*) FROM source_pages sp
           WHERE sp.document_version_id = dv.id AND sp.text_quality = 'usable'
       ), 0) AS usable_pages,
       EXISTS (
           SELECT 1 FROM effectivity_attestations ea
           WHERE ea.target_document_id = d.id AND ea.status <> 'revoked'
       ) AS has_effectivity_attestation
FROM documents d
LEFT JOIN LATERAL (
    SELECT v.id, v.review_status, v.publication_date, v.source_format,
           v.original_filename, v.original_file_sha256, v.native_text_fingerprint_v1
    FROM document_versions v
    WHERE v.document_id = d.id AND v.retired_at IS NULL
    ORDER BY (v.review_status = 'approved') DESC, v.version_number DESC
    LIMIT 1
) dv ON TRUE
WHERE d.deleted_at IS NULL
  AND d.document_number IS NOT NULL
  AND btrim(d.document_number) <> ''
"""


def _folded(text: str | None) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", fold_text(text or "")))


def _is_appendix_file(row: dict[str, Any]) -> bool:
    return bool(_ATTACHMENT_RE.search(_folded(row.get("original_filename"))))


def _rank_key(row: dict[str, Any]) -> tuple[Any, ...]:
    status_score = {
        "approved": 3,
        "pending_review": 2,
        "draft": 1,
        "rejected": 0,
    }.get(str(row.get("review_status") or ""), 0)
    return (
        status_score,
        1 if row.get("has_effectivity_attestation") else 0,
        int(row.get("approved_nodes") or 0),
        int(row.get("usable_pages") or 0),
        1 if row.get("publication_date") is not None else 0,
    )


def _sort_best_first(members: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        members,
        key=lambda r: (
            tuple(-x for x in _rank_key(r)),
            str(r.get("created_at") or ""),
            str(r["document_id"]),
        ),
    )


def _brief(item: dict[str, Any], reason: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {
        "document_id": item["document_id"],
        "document_number": item["document_number"],
        "review_status": item["review_status"],
        "approved_nodes": int(item.get("approved_nodes") or 0),
        "usable_pages": int(item.get("usable_pages") or 0),
        "original_filename": item.get("original_filename"),
    }
    if reason:
        out["reason"] = reason
    return out


def plan_deduplication(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return conservative deduplication groups (only true duplicates)."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = canonical_document_number(str(row["document_number"] or ""))
        if not key:
            continue
        groups[key].append(row)

    plan: list[dict[str, Any]] = []
    for key, members in sorted(groups.items()):
        if len(members) <= 1:
            continue
        dropped_ids: set[str] = set()
        drop_entries: list[dict[str, Any]] = []
        keeper_ref: dict[str, Any] | None = None

        # Rule 1: Exact file hash or exact native text fingerprint duplicate within same doc_number.
        by_sig: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in members:
            sig = item.get("original_file_sha256") or item.get("native_text_fingerprint_v1")
            if sig:
                by_sig[str(sig)].append(item)
        for sig_members in by_sig.values():
            if len(sig_members) <= 1:
                continue
            ordered = _sort_best_first(sig_members)
            keeper_ref = keeper_ref or ordered[0]
            for dup in ordered[1:]:
                if dup["document_id"] not in dropped_ids:
                    dropped_ids.add(dup["document_id"])
                    drop_entries.append(_brief(dup, "exact_content_duplicate"))

        # Rule 2: Non-VBHN pending/draft 0-node scan copy of an already-approved main document.
        if "vbhn" not in key:
            live_members = [m for m in members if m["document_id"] not in dropped_ids]
            approved_main = _sort_best_first([
                m for m in live_members
                if m.get("review_status") == "approved"
                and int(m.get("approved_nodes") or 0) > 0
                and not _is_appendix_file(m)
            ])
            if approved_main:
                keeper_ref = keeper_ref or approved_main[0]
                for item in live_members:
                    if item["document_id"] == approved_main[0]["document_id"]:
                        continue
                    if (
                        item.get("review_status") in {"pending_review", "draft"}
                        and int(item.get("approved_nodes") or 0) == 0
                        and not _is_appendix_file(item)
                    ):
                        dropped_ids.add(item["document_id"])
                        drop_entries.append(_brief(item, "pending_duplicate_of_approved"))

        if drop_entries and keeper_ref is not None:
            plan.append(
                {
                    "canonical_number": key,
                    "keep": _brief(keeper_ref),
                    "drop": drop_entries,
                }
            )
    return plan


async def run(args: argparse.Namespace) -> int:
    dsn = args.database_url or os.getenv("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL is required (or pass --database-url)", file=sys.stderr)
        return 2
    pool = await create_pool(dsn)
    try:
        async with pool.acquire() as conn, conn.transaction(readonly=True):
            await set_system_security_context(conn)
            raw_rows = [dict(r) for r in await conn.fetch(_INVENTORY_SQL)]
        plan = plan_deduplication(raw_rows)
        drop_ids = [
            UUID(item["document_id"])
            for group in plan
            for item in group["drop"]
        ]
        summary: dict[str, Any] = {
            "mode": "apply" if args.apply else "dry_run",
            "duplicate_groups": len(plan),
            "documents_to_soft_delete": len(drop_ids),
            "groups": plan,
        }
        if args.report_out:
            Path(args.report_out).write_text(
                json.dumps(summary, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if not args.apply or not drop_ids:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        async with pool.acquire() as conn, conn.transaction():
            await set_system_security_context(conn)
            actor_id = await conn.fetchval(
                "SELECT id FROM users ORDER BY created_at ASC LIMIT 1"
            )
            updated = await conn.fetchval(
                """WITH upd AS (
                       UPDATE documents
                       SET deleted_at = now()
                       WHERE id = ANY($1::uuid[]) AND deleted_at IS NULL
                       RETURNING id
                   )
                   SELECT count(*) FROM upd""",
                drop_ids,
            )
            closed_tasks = await conn.fetchval(
                """WITH upd AS (
                       UPDATE curator_review_tasks rt
                       SET status = 'resolved',
                           resolved_at = COALESCE(rt.resolved_at, now()),
                           resolution_note = COALESCE(
                               NULLIF(rt.resolution_note, ''),
                               $2
                           )
                       FROM document_versions dv
                       WHERE rt.document_version_id = dv.id
                         AND dv.document_id = ANY($1::uuid[])
                         AND rt.status = 'open'
                       RETURNING rt.id
                   )
                   SELECT count(*) FROM upd""",
                drop_ids,
                args.reason,
            )
            if actor_id is not None:
                await append_audit(
                    conn,
                    principal_id=actor_id,
                    action="admin.deduplicate_document_numbers",
                    target_type="documents",
                    target_id="bulk_deduplicate",
                    metadata={
                        "reason": args.reason,
                        "duplicate_groups": len(plan),
                        "soft_deleted": int(updated or 0),
                        "closed_review_tasks": int(closed_tasks or 0),
                        "numbers": [g["canonical_number"] for g in plan],
                    },
                )
        async with pool.acquire() as conn:
            await conn.execute("ANALYZE documents")
            await conn.execute("ANALYZE document_versions")
            await conn.execute("ANALYZE document_nodes")
        summary["soft_deleted"] = int(updated or 0)
        summary["closed_review_tasks"] = int(closed_tasks or 0)
        summary["analyzed"] = True
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    finally:
        await pool.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--apply", action="store_true", help="Apply soft-delete to duplicates.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview duplicate groups without modifying the database (default).",
    )
    parser.add_argument(
        "--reason",
        default="Khử bản ghi trùng lặp thật sự (giữ bản đã phê duyệt chất lượng cao nhất)",
    )
    parser.add_argument("--report-out", default=None, help="Optional JSON report path.")
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
