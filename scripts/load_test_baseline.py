"""Baseline concurrency benchmark (HƯ CẤU — disposable schema, không chạm dữ liệu thật).

Đo 4 đường nóng trước/sau tối ưu trên cùng máy:
1. resolve_token đồng thời (auth_sessions + users + roles + UPDATE last_activity_at).
2. append_audit đồng thời (pg_advisory_xact_lock tuần tự vs Group Commit).
3. ALLOWED_DOCUMENTS_SQL (RLS per-row vs set-based).
4. SearchService.search_documents đồng thời (throughput, p50/p95, tỷ lệ 429).

Usage:
    $env:EVIDENCE_TEST_DATABASE_URL = "postgresql://..."
    python scripts/load_test_baseline.py --documents 200 --nodes-per-document 50 --concurrency 32
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import asyncpg  # noqa: E402

from app.audit import append_audit, verify_audit_chain  # noqa: E402
from app.audit_batch import AuditBatchWriter  # noqa: E402
from app.auth_acl.service import resolve_token, token_digest  # noqa: E402
from app.migrations.runner import apply_migrations  # noqa: E402
from app.storage.authorized_search import ALLOWED_DOCUMENTS_SQL  # noqa: E402
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.search import SearchQueryError, SearchService  # noqa: E402
from app.storage.security_context import set_user_security_context  # noqa: E402
from app.vietnamese_nlp.unicode_norm import NORMALIZER_REVISION  # noqa: E402


def _pct(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


async def _seed_disposable(
    conn: asyncpg.Connection, *, docs: int, nodes: int
) -> tuple[UUID, UUID, str, str]:
    user_regular = uuid4()
    user_secret = uuid4()
    await conn.execute(
        """INSERT INTO users (id, username, display_name, clearance_rank, all_categories)
           VALUES ($1, 'bench_regular', 'Bench Regular', 0, FALSE),
                  ($2, 'bench_secret', 'Bench Secret', 2, TRUE)""",
        user_regular,
        user_secret,
    )
    await conn.execute(
        "INSERT INTO user_roles (user_id, role_code) VALUES ($1, 'USER'), ($2, 'USER')",
        user_regular,
        user_secret,
    )
    tok_regular = f"bench-reg-{uuid4().hex}"
    tok_secret = f"bench-sec-{uuid4().hex}"
    now = datetime.now(UTC)
    exp = now + timedelta(hours=8)
    await conn.execute(
        """INSERT INTO auth_sessions
             (user_id, token_hash, expires_at, client_kind, last_activity_at,
              clearance_rank_snapshot)
           VALUES ($1, $3, $5, 'web', $6, 0),
                  ($2, $4, $5, 'web', $6, 2)""",
        user_regular,
        user_secret,
        token_digest(tok_regular),
        token_digest(tok_secret),
        exp,
        now,
    )
    cat_id = uuid4()
    await conn.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Bench Cat', 'bench-cat')",
        cat_id,
    )
    await conn.execute(
        "INSERT INTO category_acl (category_id, user_id, can_query) VALUES ($1, $2, TRUE)",
        cat_id,
        user_regular,
    )
    await conn.execute(
        """INSERT INTO documents (id, doc_type, title, document_number, issuing_body,
                                  classification_level, classification_rank)
           SELECT ('00000000-0000-0000-0001-' || lpad(i::text, 12, '0'))::uuid,
                  'decree',
                  'Văn bản hư cấu số ' || i,
                  'HC/2026/' || lpad(i::text, 5, '0'),
                  'Cơ quan hư cấu',
                  CASE WHEN i % 10 = 0 THEN 'MAT' ELSE 'THUONG' END,
                  CASE WHEN i % 10 = 0 THEN 1 ELSE 0 END
           FROM generate_series(1, $1) AS i""",
        docs,
    )
    await conn.execute(
        """INSERT INTO document_categories (document_id, category_id)
           SELECT id, $1 FROM documents""",
        cat_id,
    )
    await conn.execute(
        """INSERT INTO document_versions
             (id, document_id, version_number, review_status, valid_from,
              original_file_sha256, original_file_path, original_filename)
           SELECT ('00000000-0000-0000-0002-' || lpad(i::text, 12, '0'))::uuid,
                  ('00000000-0000-0000-0001-' || lpad(i::text, 12, '0'))::uuid,
                  1, 'approved', DATE '2025-01-01',
                  repeat(lpad(i::text, 8, '0'), 8),
                  'bench/' || i || '.pdf',
                  'bench-' || i || '.pdf'
           FROM generate_series(1, $1) AS i""",
        docs,
    )
    await conn.execute(
        """INSERT INTO source_provenance (document_version_id, verified_at)
           SELECT id, now() FROM document_versions"""
    )
    await conn.execute(
        """INSERT INTO source_pages
             (id, document_version_id, page_number, width, height,
              extraction_method, text_original, text_quality)
           SELECT ('00000000-0000-0000-0003-' || lpad(i::text, 12, '0'))::uuid,
                  ('00000000-0000-0000-0002-' || lpad(i::text, 12, '0'))::uuid,
                  1, 595, 842, 'native_text',
                  'Điều 1. Quy định chế độ báo cáo định kỳ và thường xuyên về công tác kiểm tra.',
                  'usable'
           FROM generate_series(1, $1) AS i""",
        docs,
    )
    await conn.execute(
        """INSERT INTO source_spans
             (id, page_id, original_offset, original_length, text_original)
           SELECT ('00000000-0000-0000-0004-' || lpad(i::text, 12, '0'))::uuid,
                  ('00000000-0000-0000-0003-' || lpad(i::text, 12, '0'))::uuid,
                  0,
                  length('Điều 1. Quy định chế độ báo cáo định kỳ và thường xuyên về công tác kiểm tra.'),
                  'Điều 1. Quy định chế độ báo cáo định kỳ và thường xuyên về công tác kiểm tra.'
           FROM generate_series(1, $1) AS i""",
        docs,
    )
    await conn.execute(
        """INSERT INTO document_nodes
             (document_id, document_version_id, node_type, label_original, citation_label,
              path, text_original, text_indexed, text_normalized, text_folded,
              page_start, page_end, source_span_id, parse_confidence, review_status, normalization_revision)
           SELECT ('00000000-0000-0000-0001-' || lpad(d::text, 12, '0'))::uuid,
                  ('00000000-0000-0000-0002-' || lpad(d::text, 12, '0'))::uuid,
                  'clause',
                  'Khoản ' || n || ' Điều 1',
                  'Điều 1 khoản ' || n,
                  lpad(n::text, 6, '0') || ':dieu:1/khoan:' || n,
                  'Điều 1. Quy định chế độ báo cáo định kỳ và thường xuyên về công tác kiểm tra.',
                  CASE WHEN n <= 5 THEN 'dieu 1 quy dinh che do bao cao dinh ky va thuong xuyen ve cong tac kiem tra'
                       ELSE 'dieu 1 quy dinh chung ve ho so tai lieu luu tru noi bo ' || n END,
                  CASE WHEN n <= 5 THEN 'Điều 1. Quy định chế độ báo cáo định kỳ và thường xuyên về công tác kiểm tra.'
                       ELSE 'Điều 1. Quy định chung về hồ sơ tài liệu lưu trữ nội bộ ' || n END,
                  CASE WHEN n <= 5 THEN 'dieu 1 quy dinh che do bao cao dinh ky va thuong xuyen ve cong tac kiem tra'
                       ELSE 'dieu 1 quy dinh chung ve ho so tai lieu luu tru noi bo ' || n END,
                  1, 1,
                  ('00000000-0000-0000-0004-' || lpad(d::text, 12, '0'))::uuid,
                  0.95,
                  'approved',
                  $3
           FROM generate_series(1, $1) AS d, generate_series(1, $2) AS n""",
        docs,
        nodes,
        NORMALIZER_REVISION,
    )
    await conn.execute("ANALYZE")
    return user_regular, user_secret, tok_regular, tok_secret


async def _bench_resolve(pool: Any, token: str, *, total: int, concurrency: int) -> dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    lat: list[float] = []

    async def one() -> None:
        async with sem:
            t0 = time.perf_counter()
            user = await resolve_token(pool, token)
            assert user is not None
            lat.append((time.perf_counter() - t0) * 1000)

    t_start = time.perf_counter()
    await asyncio.gather(*(one() for _ in range(total)))
    elapsed = time.perf_counter() - t_start
    return {
        "total": total,
        "concurrency": concurrency,
        "rps": round(total / elapsed, 1),
        "p50_ms": _pct(lat, 50),
        "p95_ms": _pct(lat, 95),
        "mean_ms": round(statistics.mean(lat), 2),
    }


async def _bench_audit(
    pool: Any, principal_id: UUID, *, total: int, concurrency: int
) -> dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    lat: list[float] = []

    async def one(i: int) -> None:
        async with sem:
            t0 = time.perf_counter()
            async with pool.acquire() as conn, conn.transaction():
                await append_audit(
                    conn,
                    principal_id=principal_id,
                    action="bench.event",
                    target_type="bench",
                    target_id=str(i),
                    metadata={"seq": i},
                )
            lat.append((time.perf_counter() - t0) * 1000)

    t_start = time.perf_counter()
    await asyncio.gather(*(one(i) for i in range(total)))
    elapsed = time.perf_counter() - t_start
    async with pool.acquire() as conn:
        verified = await verify_audit_chain(conn, limit=total + 50)
    return {
        "total": total,
        "concurrency": concurrency,
        "rps": round(total / elapsed, 1),
        "p50_ms": _pct(lat, 50),
        "p95_ms": _pct(lat, 95),
        "chain_valid": bool(verified.get("valid")),
    }


async def _bench_rls_allowed(
    pool: Any, principal_id: UUID, *, total: int, concurrency: int
) -> dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    lat: list[float] = []
    counts: list[int] = []

    async def one() -> None:
        async with sem:
            t0 = time.perf_counter()
            async with pool.acquire() as conn, conn.transaction():
                await set_user_security_context(conn, principal_id)
                rows = await conn.fetch(ALLOWED_DOCUMENTS_SQL)
            counts.append(len(rows))
            lat.append((time.perf_counter() - t0) * 1000)

    t_start = time.perf_counter()
    await asyncio.gather(*(one() for _ in range(total)))
    elapsed = time.perf_counter() - t_start
    return {
        "total": total,
        "concurrency": concurrency,
        "docs_returned": counts[0] if counts else 0,
        "rps": round(total / elapsed, 1),
        "p50_ms": _pct(lat, 50),
        "p95_ms": _pct(lat, 95),
    }


async def _bench_audit_batch(
    pool: Any, principal_id: UUID, *, total: int, concurrency: int
) -> dict[str, Any]:
    writer = AuditBatchWriter(pool, batch_size=100, flush_interval_ms=10)
    writer.start()
    sem = asyncio.Semaphore(concurrency)
    lat: list[float] = []

    async def one(i: int) -> None:
        async with sem:
            t0 = time.perf_counter()
            await writer.enqueue(
                principal_id=principal_id,
                action="bench.batch",
                target_type="bench",
                target_id=str(i),
                metadata={"seq": i, "max_classification_rank": 1},
                durable=True,
            )
            lat.append((time.perf_counter() - t0) * 1000)

    t_start = time.perf_counter()
    try:
        await asyncio.gather(*(one(i) for i in range(total)))
    finally:
        await writer.stop()
    elapsed = time.perf_counter() - t_start
    async with pool.acquire() as conn:
        verified = await verify_audit_chain(conn, limit=total + 250)
    return {
        "total": total,
        "concurrency": concurrency,
        "rps": round(total / elapsed, 1),
        "p50_ms": _pct(lat, 50),
        "p95_ms": _pct(lat, 95),
        "batches": writer.flushed_batches,
        "chain_valid": bool(verified.get("valid")),
    }


async def _bench_search(
    pool: Any, principal_id: UUID, *, total: int, concurrency: int
) -> dict[str, Any]:
    writer = AuditBatchWriter(pool, batch_size=100, flush_interval_ms=10)
    writer.start()
    svc = SearchService(
        pool,
        statement_timeout_ms=8000,
        audit_enabled=True,
        audit_writer=writer,
        max_concurrent_searches=8,
        queue_wait_seconds=3.0,
    )
    sem = asyncio.Semaphore(concurrency)
    lat: list[float] = []
    busy = 0
    errors = 0

    async def one() -> None:
        nonlocal busy, errors
        async with sem:
            t0 = time.perf_counter()
            try:
                await svc.search_documents(
                    principal_id=principal_id,
                    raw_query='"báo cáo định kỳ"',
                    as_of_date=date(2026, 12, 4),
                )
                lat.append((time.perf_counter() - t0) * 1000)
            except SearchQueryError as exc:
                if exc.status_code == 429:
                    busy += 1
                else:
                    errors += 1
            except Exception:
                errors += 1

    t_start = time.perf_counter()
    try:
        await asyncio.gather(*(one() for _ in range(total)))
    finally:
        await writer.stop()
    elapsed = time.perf_counter() - t_start
    return {
        "total": total,
        "concurrency": concurrency,
        "ok": len(lat),
        "busy_429": busy,
        "errors": errors,
        "rps_ok": round(len(lat) / elapsed, 1) if elapsed else 0.0,
        "p50_ms": _pct(lat, 50),
        "p95_ms": _pct(lat, 95),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--documents", type=int, default=200)
    parser.add_argument("--nodes-per-document", type=int, default=50)
    parser.add_argument("--concurrency", type=int, default=24)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    dsn = os.getenv("EVIDENCE_TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not dsn:
        raise SystemExit("Set EVIDENCE_TEST_DATABASE_URL or DATABASE_URL")

    schema = f"bench_load_{uuid4().hex[:10]}"
    admin_conn = await asyncpg.connect(dsn)
    try:
        await admin_conn.execute(f'CREATE SCHEMA "{schema}"')
        sep = "&" if "?" in dsn else "?"
        schema_dsn = f"{dsn}{sep}options=-csearch_path%3D{schema}%2Cpublic"
        setup_conn = await asyncpg.connect(schema_dsn)
        try:
            await apply_migrations(setup_conn)
            user_reg, user_sec, tok_reg, tok_sec = await _seed_disposable(
                setup_conn, docs=args.documents, nodes=args.nodes_per_document
            )
        finally:
            await setup_conn.close()

        pool = await create_pool(schema_dsn)
        try:
            report = {
                "timestamp": datetime.now(UTC).isoformat(),
                "documents": args.documents,
                "nodes_per_document": args.nodes_per_document,
                "total_nodes": args.documents * args.nodes_per_document,
                "concurrency": args.concurrency,
                "resolve_token_regular": await _bench_resolve(
                    pool, tok_reg, total=200, concurrency=args.concurrency
                ),
                "resolve_token_secret": await _bench_resolve(
                    pool, tok_sec, total=200, concurrency=args.concurrency
                ),
                "audit_append": await _bench_audit(
                    pool, user_reg, total=150, concurrency=args.concurrency
                ),
                "audit_batch_durable": await _bench_audit_batch(
                    pool, user_reg, total=150, concurrency=args.concurrency
                ),
                "rls_allowed_regular": await _bench_rls_allowed(
                    pool, user_reg, total=100, concurrency=args.concurrency
                ),
                "search_concurrent": await _bench_search(
                    pool, user_reg, total=80, concurrency=args.concurrency
                ),
            }
        finally:
            await pool.close()
    finally:
        await admin_conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await admin_conn.close()

    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
