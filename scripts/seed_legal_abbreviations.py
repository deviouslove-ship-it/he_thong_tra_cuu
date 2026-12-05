"""Seed Vietnamese legal abbreviations and standard synonyms into concept_terms.

Usage:
    python scripts/seed_legal_abbreviations.py --status proposed
    python scripts/seed_legal_abbreviations.py --status approved --reviewer-username reviewer
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import asyncpg  # noqa: E402

from app.vietnamese_nlp.unicode_norm import fold_text  # noqa: E402

SEED_CONCEPTS: tuple[tuple[str, str], ...] = (
    ("UBND", "Ủy ban nhân dân"),
    ("HĐND", "Hội đồng nhân dân"),
    ("NĐ-CP", "Nghị định Chính phủ"),
    ("QĐ-TTg", "Quyết định Thủ tướng Chính phủ"),
    ("TT-BTC", "Thông tư Bộ Tài chính"),
    ("TT-BCA", "Thông tư Bộ Công an"),
    ("BLHS", "Bộ luật Hình sự"),
    ("BLDS", "Bộ luật Dân sự"),
    ("BLLĐ", "Bộ luật Lao động"),
    ("BLTTHS", "Bộ luật Tố tụng hình sự"),
    ("BLTTDS", "Bộ luật Tố tụng dân sự"),
    ("BHXH", "bảo hiểm xã hội"),
    ("BHYT", "bảo hiểm y tế"),
    ("BHTN", "bảo hiểm thất nghiệp"),
    ("TTHC", "thủ tục hành chính"),
    ("PCCC", "phòng cháy chữa cháy"),
    ("ANTT", "an ninh trật tự"),
    ("GCNQSDĐ", "Giấy chứng nhận quyền sử dụng đất"),
    ("CCCD", "Căn cước công dân"),
    ("TAND", "Tòa án nhân dân"),
    ("VKSND", "Viện kiểm sát nhân dân"),
    ("CQĐT", "Cơ quan điều tra"),
    ("CBCCVC", "cán bộ công chức viên chức"),
    ("VBQPPL", "văn bản quy phạm pháp luật"),
    ("CAND", "Công an nhân dân"),
    ("QĐND", "Quân đội nhân dân"),
    ("CSGT", "Cảnh sát giao thông"),
    ("QLTT", "Quản lý thị trường"),
    ("ĐKKD", "đăng ký kinh doanh"),
    ("GPKD", "giấy phép kinh doanh"),
    ("cho thôi việc", "miễn nhiệm"),
    ("cho thôi việc", "buộc thôi việc"),
    ("sa thải", "buộc thôi việc"),
    ("đuổi việc", "buộc thôi việc"),
    ("nghỉ hưu sớm", "nghỉ hưu trước tuổi"),
    ("tiền phạt", "phạt tiền"),
    ("tiền phạt", "xử phạt vi phạm hành chính"),
    ("đóng bảo hiểm", "tham gia bảo hiểm xã hội"),
    ("đền bù", "bồi thường thiệt hại"),
    ("sổ đỏ", "Giấy chứng nhận quyền sử dụng đất"),
    ("chứng minh nhân dân", "Căn cước công dân"),
    ("tạm đình chỉ", "đình chỉ công tác"),
)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", choices=("proposed", "approved"), default="proposed")
    parser.add_argument("--reviewer-username", default=None)
    args = parser.parse_args()

    dsn = os.getenv("DATABASE_URL") or os.getenv("EVIDENCE_TEST_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set DATABASE_URL or EVIDENCE_TEST_DATABASE_URL")

    conn = await asyncpg.connect(dsn)
    try:
        reviewer_id = None
        if args.status == "approved":
            if not args.reviewer_username:
                raise SystemExit("--reviewer-username is required when --status=approved")
            reviewer_id = await conn.fetchval(
                "SELECT id FROM users WHERE lower(username) = lower($1)",
                args.reviewer_username,
            )
            if reviewer_id is None:
                raise SystemExit(f"Reviewer user not found: {args.reviewer_username}")

        inserted = 0
        async with conn.transaction():
            for term, expansion in SEED_CONCEPTS:
                folded = " ".join(fold_text(term).split())
                res = await conn.fetchval(
                    """INSERT INTO concept_terms
                         (term, term_folded, expansion, status, source,
                          reviewed_by, reviewed_at)
                       VALUES ($1, $2, $3, $4, 'person', $5,
                               CASE WHEN $4 = 'approved' THEN now() ELSE NULL END)
                       ON CONFLICT (term_folded, expansion) DO NOTHING
                       RETURNING id""",
                    term,
                    folded,
                    expansion,
                    args.status,
                    reviewer_id,
                )
                if res is not None:
                    inserted += 1
        print(f"Seeded {inserted} concept_terms entries (status={args.status}).")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
