"""Restore missing continuation spans of approved nodes, without rewriting their text.

Dry-run by default. --apply inserts only exact, ordered anchors backed by the
approved file and usable pages. Existing partial multi-span mappings are left alone.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.audit import append_audit  # noqa: E402
from app.documents.provenance import verify_immutable_pdf  # noqa: E402
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.security_context import set_system_security_context  # noqa: E402


def continuations(
    quote: str, first: str, pages: list[tuple[int, str]],
) -> list[tuple[int, str]]:
    """One verbatim slice per page, with the exact LF separators used by write_nodes."""
    if not first or not quote.startswith(first + "\n") or not pages:
        return []
    rest = quote[len(first) + 1:]
    result = []
    for i, (number, page) in enumerate(pages):
        if not page or not rest:
            return []
        # Middle pages must be consumed in full. A continuation on the last
        # page starts at the page boundary or has one unique occurrence.
        part = page.strip() if i + 1 < len(pages) else rest
        if i + 1 < len(pages) and not rest.startswith(part + "\n"):
            # Page numbers on a separate line are excluded by the legal parser.
            part = re.sub(rf"^{number}[ \t]*\r?\n\s*", "", part)
        if not part or not rest.startswith(part):
            return []
        pos = page.find(part)
        prefix = page[:pos].strip()
        if pos < 0 or (prefix and prefix != str(number) and page.rfind(part) != pos):
            return []
        result.append((pos, part))
        rest = rest[len(part):]
        if i + 1 < len(pages):
            if not rest.startswith("\n"):
                return []
            rest = rest[1:]
    return result


_SQL = """
SELECT n.id, n.document_version_id, n.page_start, n.page_end, n.text_original,
       s.text_original AS first_text, v.original_file_path, v.original_file_sha256
FROM document_nodes n JOIN document_versions v ON v.id=n.document_version_id
JOIN documents d ON d.id=v.document_id AND d.id=n.document_id
JOIN source_spans s ON s.id=n.source_span_id
JOIN source_pages p ON p.id=s.page_id AND p.document_version_id=v.id
JOIN node_source_spans a ON a.node_id=n.id AND a.ordinal=1 AND a.source_span_id=s.id
WHERE n.page_end>n.page_start AND n.review_status='approved'
  AND v.review_status='approved' AND v.retired_at IS NULL
  AND d.classification_rank=0 AND d.suspended_at IS NULL AND d.deleted_at IS NULL
  AND p.text_quality='usable' AND p.page_number=n.page_start
  AND s.original_length=char_length(s.text_original)
  AND substring(p.text_original FROM s.original_offset+1 FOR s.original_length)=s.text_original
  AND EXISTS(SELECT FROM source_provenance pr WHERE pr.document_version_id=v.id
             AND pr.verified_at IS NOT NULL AND pr.fetched_checksum=v.original_file_sha256)
  AND NOT EXISTS(SELECT FROM node_source_spans x WHERE x.node_id=n.id AND x.ordinal<>1)
  AND NOT node_source_text_valid(n.id)
ORDER BY n.document_version_id, n.page_start, n.id
"""


async def repair(apply: bool) -> dict[str, int]:
    root = Path(os.environ["EVIDENCE_DOCUMENT_STORE_ROOT"]).resolve(strict=True)
    max_bytes = int(os.getenv("EVIDENCE_MAX_STORED_PDF_BYTES",
                              os.getenv("EVIDENCE_MAX_UPLOAD_BYTES", str(32 * 1024 * 1024))))
    pool = await create_pool(os.environ["DATABASE_URL"])
    counts: Counter[str] = Counter()
    versions: Counter[str] = Counter()
    checked: dict[tuple[str, str], bool] = {}
    try:
        async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read"):
            await set_system_security_context(conn)
            rows = await conn.fetch(_SQL + (" FOR UPDATE OF n" if apply else ""))
            counts["candidates"] = len(rows)
            for row in rows:
                key = row["original_file_path"], row["original_file_sha256"]
                if key not in checked:
                    try:
                        await asyncio.to_thread(verify_immutable_pdf, root, *key,
                                                max_bytes=max_bytes)
                        checked[key] = True
                    except ValueError:
                        checked[key] = False
                if not checked[key]:
                    counts["file_unavailable"] += 1
                    continue
                pages = await conn.fetch(
                    """SELECT id, page_number, text_original FROM source_pages
                       WHERE document_version_id=$1 AND page_number>$2 AND page_number<=$3
                         AND text_quality='usable' ORDER BY page_number""",
                    row["document_version_id"], row["page_start"], row["page_end"],
                )
                if (len(pages) != row["page_end"] - row["page_start"]
                        or any(p["text_original"] is None for p in pages)
                        or not pages[-1]["text_original"]):
                    counts["unresolved"] += 1
                    continue
                # The parser emits no segment for an explicitly empty usable page.
                pages = [p for p in pages if p["text_original"]]
                parts = continuations(
                    row["text_original"], row["first_text"],
                    [(p["page_number"], p["text_original"]) for p in pages],
                )
                if not parts or len(parts) != len(pages):
                    counts["unresolved"] += 1
                    continue
                counts["matched"] += 1
                if not apply:
                    continue
                for ordinal, (page, (offset, text)) in enumerate(zip(pages, parts, strict=True), 2):
                    span = uuid4()
                    await conn.execute(
                        """INSERT INTO source_spans
                           (id,page_id,original_offset,original_length,text_original)
                           VALUES ($1,$2,$3,$4,$5)""", span, page["id"], offset, len(text), text,
                    )
                    await conn.execute(
                        """INSERT INTO node_source_spans(node_id,ordinal,source_span_id)
                           VALUES ($1,$2,$3)""", row["id"], ordinal, span,
                    )
                    counts["added_spans"] += 1
                if not await conn.fetchval("SELECT node_source_text_valid($1)", row["id"]):
                    raise ValueError("SPAN_REPAIR_FAILED")
                versions[str(row["document_version_id"])] += 1
                counts["repaired"] += 1
            for version_id, count in versions.items():
                await append_audit(
                    conn, principal_id=None, action="maintenance.repair_continuation_spans",
                    target_type="document_version", target_id=version_id,
                    metadata={"repaired_nodes": count},
                )
            if versions:
                await conn.execute(
                    "UPDATE document_lookup_revision SET revision=revision+1 WHERE id"
                )
                counts["versions"] = len(versions)
    finally:
        await pool.close()
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    print(json.dumps(asyncio.run(repair(parser.parse_args().apply))))
