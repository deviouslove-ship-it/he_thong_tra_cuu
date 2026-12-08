"""Synchronize standard Vietnamese document categories and reclassify misplaced documents.

Usage (dry-run by default):
    $env:DATABASE_URL = "postgresql://..."
    python scripts/sync_vietnam_categories.py
    python scripts/sync_vietnam_categories.py --apply

Design rules:
- Uses ``DOC_TYPE_SPECS`` in ``app.documents.doc_types`` as the single source of truth.
- Creates any missing standard Vietnamese categories without touching custom/test
  categories (such as ``THU_NGHIEM_OCR`` or ``PUBLIC_PDF_TEST``).
- Copies ``category_acl`` grants from ``CAC_LOAI_VAN_BAN_KHAC`` to newly created
  categories so existing users and reviewers never lose lookup/review permissions.
- Reclassifies documents whose ``document_number`` clearly proves a different
  ``doc_type`` / standard category (for example ``VBHN`` -> ``VAN_BAN_HOP_NHAT``,
  ``CĐ-TTg`` -> ``CONG_DIEN``, ``TB-VPCP`` -> ``THONG_BAO``, ``NQ-*`` -> ``NGHI_QUYET``,
  ``QĐ-*`` -> ``QUYET_DINH``, ``KH-*`` -> ``KE_HOACH``, agency letters -> ``CONG_VAN``).
- Never assigns categories to uncategorized drafts; reviewers still choose categories
  at approval time.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from collections import Counter
from pathlib import Path
from uuid import UUID

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.audit import append_audit  # noqa: E402
from app.documents.doc_types import (  # noqa: E402
    DOC_TYPE_BY_CODE,
    DOC_TYPE_SPECS,
    STANDARD_CATEGORY_BY_DOC_TYPE,
    doc_type_from_number,
)
from app.migrations.runner import apply_migrations  # noqa: E402
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.security_context import set_system_security_context  # noqa: E402

STANDARD_CATEGORY_CODES: frozenset[str] = frozenset(
    spec.category_code for spec in DOC_TYPE_SPECS
)
# Preserve special test/OCR categories intact.
PRESERVED_CATEGORIES: frozenset[str] = frozenset({"THU_NGHIEM_OCR", "PUBLIC_PDF_TEST"})

# Plain official-letter numbers like "1972/BCA-V03", "2207/BCA-V19", "1251/TTg-CN",
# "12126/VPCP-KGVX" (number / agency-unit, no statutory type marker).
_AGENCY_LETTER_RE = re.compile(r"^\d{1,6}/[A-ZĐ]{2,12}-[A-ZĐ0-9.]{1,12}$")


def infer_true_doc_type(
    current_doc_type: str | None,
    document_number: str | None,
    title: str | None,
) -> str:
    """Determine the canonical Vietnamese ``doc_type`` from number + title + current value."""

    num = (document_number or "").strip()
    upper_num = num.upper()
    title_clean = (title or "").strip()
    title_upper = title_clean.upper()

    inferred = doc_type_from_number(num)

    # Disambiguate National Assembly numbers like "28/2026/QH16":
    # Luật / Bộ luật have "LUẬT" / "BỘ LUẬT" in the title; otherwise it is a Nghị quyết.
    if inferred == "law" and "/QH" in upper_num:
        if "BỘ LUẬT" in title_upper or "BO LUAT" in title_upper:
            return "code"
        if "LUẬT" in title_upper or "LUAT" in title_upper:
            return "law"
        if current_doc_type == "resolution" or not title_upper.startswith("LU"):
            return "resolution"

    # Disambiguate UBTVQH numbers: Pháp lệnh vs Nghị quyết UBTVQH.
    if inferred == "ordinance" and "UBTVQH" in upper_num and "/PL" not in upper_num:
        if "PHÁP LỆNH" in title_upper or "PHAP LENH" in title_upper:
            return "ordinance"
        return "resolution"

    if inferred is not None:
        return inferred

    # Plain agency official letters with no type code (e.g. 1972/BCA-V03, 2207/BCA-V19).
    if _AGENCY_LETTER_RE.match(upper_num):
        return "official_letter"

    # Keep valid non-other doc_type if already assigned.
    if current_doc_type and current_doc_type in DOC_TYPE_BY_CODE and current_doc_type != "other":
        return current_doc_type

    # Last-resort title prefix inspection for documents with missing/atypical numbers.
    if title_upper.startswith("HIẾN PHÁP"):
        return "constitution"
    if title_upper.startswith("BỘ LUẬT"):
        return "code"
    if title_upper.startswith("LUẬT "):
        return "law"
    if title_upper.startswith("PHÁP LỆNH"):
        return "ordinance"
    if title_upper.startswith("NGHỊ QUYẾT LIÊN TỊCH"):
        return "joint_resolution"
    if title_upper.startswith("NGHỊ QUYẾT"):
        return "resolution"
    if title_upper.startswith("NGHỊ ĐỊNH"):
        return "decree"
    if title_upper.startswith("THÔNG TƯ LIÊN TỊCH"):
        return "joint_circular"
    if title_upper.startswith("THÔNG TƯ"):
        return "circular"
    if title_upper.startswith("QUYẾT ĐỊNH"):
        return "decision"
    if title_upper.startswith("CHỈ THỊ"):
        return "directive"
    if title_upper.startswith("VĂN BẢN HỢP NHẤT"):
        return "consolidated"
    if title_upper.startswith("CÔNG ĐIỆN"):
        return "telegram"
    if title_upper.startswith("KẾT LUẬN"):
        return "conclusion"
    if title_upper.startswith("THÔNG BÁO"):
        return "notice"
    if title_upper.startswith("KẾ HOẠCH"):
        return "plan"
    if title_upper.startswith("CÔNG VĂN") or title_upper.startswith("V/V ") or title_upper.startswith("V V "):
        return "official_letter"
    return current_doc_type if current_doc_type in DOC_TYPE_BY_CODE else "other"


async def run_sync(*, dsn: str, apply: bool) -> None:
    pool = await create_pool(dsn)
    try:
        async with pool.acquire() as conn:
            await set_system_security_context(conn)
            if apply:
                applied_migs = await apply_migrations(conn)
                if applied_migs:
                    print("Applied migrations:", applied_migs)

            existing_cats = await conn.fetch(
                "SELECT id, code, name, deleted_at FROM categories ORDER BY code"
            )
            active_cat_by_code: dict[str, UUID] = {
                r["code"]: r["id"] for r in existing_cats if r["deleted_at"] is None
            }
            missing_specs = [
                spec for spec in DOC_TYPE_SPECS if spec.category_code not in active_cat_by_code
            ]
            print(f"Existing active categories: {len(active_cat_by_code)}")
            print(f"Standard categories to create ({len(missing_specs)}):")
            for spec in missing_specs:
                print(f"  + {spec.category_code:24s} | {spec.category_name} (doc_type={spec.code})")

            # Resolve an admin actor for audit records & ACL grants.
            actor_id = await conn.fetchval(
                """
                SELECT u.id FROM users u
                JOIN user_roles ur ON ur.user_id = u.id
                WHERE ur.role_code = 'SYS_ADMIN' AND u.disabled_at IS NULL
                ORDER BY u.created_at ASC LIMIT 1
                """
            )
            if actor_id is None:
                actor_id = await conn.fetchval("SELECT id FROM users ORDER BY created_at ASC LIMIT 1")

            # Fetch all non-deleted documents with their current active categories.
            docs = await conn.fetch(
                """
                SELECT d.id, d.doc_type, d.document_number, d.title,
                       EXISTS (
                           SELECT 1 FROM document_versions dv
                           WHERE dv.document_id = d.id AND dv.review_status = 'approved'
                       ) AS is_approved,
                       COALESCE(
                           ARRAY_AGG(DISTINCT c.code) FILTER (WHERE c.code IS NOT NULL AND c.deleted_at IS NULL),
                           '{}'
                       ) AS cats
                FROM documents d
                LEFT JOIN document_categories dc ON dc.document_id = d.id
                LEFT JOIN categories c ON c.id = dc.category_id
                WHERE d.deleted_at IS NULL
                GROUP BY d.id
                ORDER BY d.document_number, d.title
                """
            )

            doc_type_updates: list[tuple[UUID, str, str, str | None, str]] = []
            category_moves: list[tuple[UUID, str, str, str | None, str]] = []
            move_summary: Counter[tuple[str, str]] = Counter()
            final_approved_counts: Counter[str] = Counter()

            for d in docs:
                cats = list(d["cats"])
                # Leave special OCR / test categories untouched.
                if any(c in PRESERVED_CATEGORIES for c in cats):
                    if d["is_approved"]:
                        for c in cats:
                            final_approved_counts[c] += 1
                    continue

                true_dt = infer_true_doc_type(d["doc_type"], d["document_number"], d["title"])
                target_cat, _ = STANDARD_CATEGORY_BY_DOC_TYPE.get(
                    true_dt, ("CAC_LOAI_VAN_BAN_KHAC", "Các loại văn bản khác")
                )

                if true_dt != d["doc_type"]:
                    doc_type_updates.append(
                        (d["id"], d["doc_type"], true_dt, d["document_number"], d["title"])
                    )

                # Only move documents that currently belong exclusively to standard type categories.
                if cats and all(c in STANDARD_CATEGORY_CODES for c in cats):
                    if cats != [target_cat]:
                        old_label = ",".join(sorted(cats))
                        category_moves.append(
                            (d["id"], old_label, target_cat, d["document_number"], d["title"])
                        )
                        move_summary[(old_label, target_cat)] += 1
                    if d["is_approved"]:
                        final_approved_counts[target_cat] += 1
                elif d["is_approved"]:
                    for c in cats:
                        final_approved_counts[c] += 1

            print(f"\nPlanned doc_type corrections: {len(doc_type_updates)}")
            dt_summary = Counter((old, new) for _, old, new, _, _ in doc_type_updates)
            for (old, new), cnt in sorted(dt_summary.items(), key=lambda x: (-x[1], x[0])):
                print(f"  doc_type: {old:18s} -> {new:18s} : {cnt}")

            print(f"\nPlanned category moves: {len(category_moves)}")
            for (old, new), cnt in sorted(move_summary.items(), key=lambda x: (-x[1], x[0])):
                print(f"  category: {old:24s} -> {new:24s} : {cnt}")

            print("\nProjected approved document counts per category (non-zero):")
            for code, cnt in sorted(final_approved_counts.items(), key=lambda x: (-x[1], x[0])):
                print(f"  {code:24s} : {cnt}")
            print(f"  TOTAL approved accounted : {sum(final_approved_counts.values())}")

            if not apply:
                print("\n[DRY-RUN] No changes written. Re-run with --apply to execute.")
                return

            async with conn.transaction():
                await set_system_security_context(conn)

                # 1. Create missing standard categories.
                newly_created_ids: list[UUID] = []
                for spec in missing_specs:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO categories (code, name)
                        VALUES ($1, $2)
                        RETURNING id
                        """,
                        spec.category_code,
                        spec.category_name,
                    )
                    cat_id = row["id"]
                    active_cat_by_code[spec.category_code] = cat_id
                    newly_created_ids.append(cat_id)

                # 2. Propagate ACLs from CAC_LOAI_VAN_BAN_KHAC to newly created categories.
                source_acl_cat_id = active_cat_by_code.get("CAC_LOAI_VAN_BAN_KHAC")
                propagated_acls = 0
                if source_acl_cat_id and newly_created_ids:
                    src_acls = await conn.fetch(
                        """
                        SELECT user_id, can_query, can_export, can_review, expires_at
                        FROM category_acl
                        WHERE category_id = $1
                        """,
                        source_acl_cat_id,
                    )
                    for new_cat_id in newly_created_ids:
                        for acl in src_acls:
                            res = await conn.execute(
                                """
                                INSERT INTO category_acl (
                                    category_id, user_id, can_query, can_export,
                                    can_review, granted_by, expires_at, grant_reason
                                )
                                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                                ON CONFLICT (category_id, user_id) DO NOTHING
                                """,
                                new_cat_id,
                                acl["user_id"],
                                acl["can_query"],
                                acl["can_export"],
                                acl["can_review"],
                                actor_id,
                                acl["expires_at"],
                                "Tự động kế thừa quyền khi tách danh mục chuẩn Việt Nam",
                            )
                            if res.endswith("1"):
                                propagated_acls += 1

                # 3. Update corrected doc_types.
                for doc_id, _old_dt, new_dt, _num, _title in doc_type_updates:
                    await conn.execute(
                        "UPDATE documents SET doc_type = $2 WHERE id = $1",
                        doc_id,
                        new_dt,
                    )

                # 4. Move document_categories to target standard category.
                std_ids = [
                    active_cat_by_code[c] for c in STANDARD_CATEGORY_CODES if c in active_cat_by_code
                ]
                for doc_id, _old_cat, target_cat, _num, _title in category_moves:
                    target_id = active_cat_by_code[target_cat]
                    await conn.execute(
                        """
                        DELETE FROM document_categories
                        WHERE document_id = $1 AND category_id = ANY($2::uuid[])
                        """,
                        doc_id,
                        std_ids,
                    )
                    await conn.execute(
                        """
                        INSERT INTO document_categories (document_id, category_id)
                        VALUES ($1, $2)
                        ON CONFLICT (document_id, category_id) DO NOTHING
                        """,
                        doc_id,
                        target_id,
                    )

                # 5. Bump lookup revision & record tamper-evident audit entry.
                await conn.execute("UPDATE document_lookup_revision SET revision = revision + 1 WHERE id")
                if actor_id is not None:
                    await append_audit(
                        conn,
                        principal_id=actor_id,
                        action="category.sync_vietnam_taxonomy",
                        target_type="category",
                        target_id=None,
                        metadata={
                            "categories_created": len(newly_created_ids),
                            "acls_propagated": propagated_acls,
                            "doc_types_updated": len(doc_type_updates),
                            "documents_moved": len(category_moves),
                        },
                    )

            print(
                f"\n[APPLIED] Created {len(newly_created_ids)} categories, "
                f"propagated {propagated_acls} ACL rows, "
                f"updated {len(doc_type_updates)} doc_types, "
                f"moved {len(category_moves)} documents."
            )
    finally:
        await pool.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Vietnam document categories and reclassify documents.")
    parser.add_argument("--apply", action="store_true", help="Write changes to the database.")
    args = parser.parse_args()

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("DATABASE_URL environment variable is required")
    asyncio.run(run_sync(dsn=dsn, apply=args.apply))


if __name__ == "__main__":
    main()
