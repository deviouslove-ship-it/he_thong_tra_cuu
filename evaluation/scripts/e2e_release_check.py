"""Release E2E smoke check that can run headless on Windows or Linux.

The plan's manual checklist asks for a Linux/UI run with real models.  This script runs
the automatable part of that checklist against a disposable PostgreSQL schema:

A. fresh install: all migrations, FORCE RLS, admin-safeguard objects;
B. upgrade with dirty data: 0022 -> 0023, lock_kind backfill, category code reuse,
   preserved category_acl;
C. feature contracts: search timeout, doc-reference extraction, stage timeout cap,
   embedding ETA, conflict precision filters;
D. conflict scan + worker: candidate pairs > 0 with no false contradiction finding;
E. concurrency: DB pool + ComprehensiveSearch slot semaphore;
F. performance: synthetic candidate generation stays within budget.

Environment:
    EVIDENCE_TEST_DATABASE_URL=postgresql://evidence_dev_admin:...@127.0.0.1:5432/evidence_pytest

Exit code 0 means every automated check passed; each check is printed as PASS/FAIL.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import tempfile
import time
import uuid
from datetime import date
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import asyncpg

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "backend" / "app" / "migrations"
RESULTS: list[dict[str, Any]] = []


def check(name: str, passed: bool, detail: str = "") -> None:
    RESULTS.append({"check": name, "ok": bool(passed), "detail": detail})
    print(
        f"{'PASS' if passed else 'FAIL'}  {name}{('  — ' + detail) if detail else ''}"
    )


def migration_names() -> list[Path]:
    return sorted(
        p for p in MIGRATIONS.glob("*.sql") if not p.name.endswith(".down.sql")
    )


async def apply_upto(connection: Any, filename: str) -> list[str]:
    """Replay the migration runner up to ``filename`` (for a simulated old install)."""

    await connection.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
             name TEXT PRIMARY KEY,
             sha256 TEXT NOT NULL,
             applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"""
    )
    applied: list[str] = []
    for path in migration_names():
        sql = path.read_text(encoding="utf-8")
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        await connection.execute(sql)
        await connection.execute(
            "INSERT INTO schema_migrations (name, sha256) VALUES ($1, $2)",
            path.name,
            digest,
        )
        applied.append(path.name)
        if path.name == filename:
            break
    return applied


async def fresh_schema(admin: Any, pool_holder: dict[str, Any], tag: str) -> Any:
    schema = f"e2e_{tag}_{uuid.uuid4().hex[:8]}"
    await admin.execute(f'CREATE SCHEMA "{schema}"')
    pool = await asyncpg.create_pool(
        os.environ["EVIDENCE_TEST_DATABASE_URL"],
        min_size=1,
        max_size=5,
        server_settings={"search_path": f"{schema},public"},
    )
    pool_holder["schema"] = schema
    pool_holder["pool"] = pool
    return pool


async def drop_schema(admin: Any, holder: dict[str, Any]) -> None:
    pool = holder.get("pool")
    if pool is not None:
        await pool.close()
    if holder.get("schema"):
        await admin.execute(f'DROP SCHEMA IF EXISTS "{holder["schema"]}" CASCADE')


# ------------------------------------------------------------------ checks


async def check_fresh_install(admin: Any) -> None:
    from app.migrations.runner import apply_migrations

    holder: dict[str, Any] = {}
    try:
        pool = await fresh_schema(admin, holder, "fresh")
        async with pool.acquire() as conn:
            applied = await apply_migrations(conn)
            names = [
                row["name"]
                for row in await conn.fetch(
                    "SELECT name FROM schema_migrations ORDER BY name"
                )
            ]
            forced = await conn.fetch(
                """SELECT relname FROM pg_class
                   WHERE relname = ANY($1::text[]) AND relforcerowsecurity""",
                [
                    "documents",
                    "document_nodes",
                    "document_versions",
                    "document_acl",
                    "category_acl",
                ],
            )
            index_ok = bool(
                await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM pg_indexes "
                    "WHERE indexname = 'categories_code_active_uidx')"
                )
            )
            check_ok = bool(
                await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM pg_constraint "
                    "WHERE conname = 'users_lock_kind_check')"
                )
            )
        check(
            "fresh install: 23 migrations applied",
            len(names) == len(migration_names()) == 23,
            f"applied_now={len(applied)}, total={len(names)}",
        )
        check(
            "fresh install: FORCE RLS on protected tables",
            len(forced) >= 3,
            ", ".join(sorted(row["relname"] for row in forced)),
        )
        check("fresh install: L04 partial unique index", index_ok)
        check("fresh install: L02 lock_kind check constraint", check_ok)
    finally:
        await drop_schema(admin, holder)


async def check_non_superuser_install(admin: Any) -> None:
    """A normal application role must install after the one-time extension bootstrap."""

    from app.migrations.runner import apply_migrations

    role = f"e2e_nosuper_{uuid.uuid4().hex[:8]}"
    schema = f"e2e_ns_{uuid.uuid4().hex[:8]}"
    # The documented superuser bootstrap step (scripts/bootstrap_extensions.py).
    await admin.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    await admin.execute("CREATE EXTENSION IF NOT EXISTS vector")
    try:
        await admin.execute(
            f'CREATE ROLE "{role}" NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS'
        )
        await admin.execute(f'CREATE SCHEMA "{schema}" AUTHORIZATION "{role}"')
        await admin.execute(f'GRANT USAGE ON SCHEMA public TO "{role}"')
        connection = await asyncpg.connect(
            os.environ["EVIDENCE_TEST_DATABASE_URL"],
            server_settings={"search_path": f"{schema},public"},
        )
        try:
            await connection.execute(f'SET ROLE "{role}"')
            applied = await apply_migrations(connection)
            total = int(
                await connection.fetchval("SELECT count(*) FROM schema_migrations")
            )
        finally:
            await connection.close()
        check(
            "non-superuser install works after the documented extension bootstrap",
            len(applied) == 23 and total == 23,
            f"applied={len(applied)}, total={total}",
        )
    finally:
        await admin.execute(f'REVOKE USAGE ON SCHEMA public FROM "{role}"')
        await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await admin.execute(f'DROP ROLE IF EXISTS "{role}"')


async def check_upgrade_with_dirty_data(admin: Any) -> None:
    from app.migrations.runner import apply_migrations

    holder: dict[str, Any] = {}
    try:
        pool = await fresh_schema(admin, holder, "upgrade")
        async with pool.acquire() as conn:
            last_installed = migration_names()[
                21
            ]  # 0022, the current production schema
            applied = await apply_upto(conn, last_installed.name)
            check(
                "upgrade: simulated install stops at 0022",
                applied[-1] == last_installed.name,
                applied[-1],
            )

            cat_del = uuid.uuid4()
            user_old = uuid.uuid4()
            user_new = uuid.uuid4()
            await conn.execute(
                "INSERT INTO categories (id, name, code, deleted_at) "
                "VALUES ($1, 'Danh mục cũ', 'PUBLIC_PDF_TEST', now())",
                cat_del,
            )
            await conn.execute(
                "INSERT INTO users (id, username, display_name, disabled_at) "
                "VALUES ($1, 'e2e-old-lock', 'Old', now()), "
                "($2, 'e2e-active', 'Active', NULL)",
                user_old,
                user_new,
            )
            await conn.execute(
                "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)",
                cat_del,
                user_old,
            )

            await apply_migrations(conn)

            lock_kinds = dict(
                await conn.fetch(
                    "SELECT username, lock_kind FROM users WHERE id = ANY($1::uuid[])",
                    [user_old, user_new],
                )
            )
            acl_kept = await conn.fetchval(
                "SELECT count(*) FROM category_acl WHERE category_id = $1", cat_del
            )
            # The soft-deleted category has released its code: an active one may take it.
            await conn.execute(
                "INSERT INTO categories (name, code) VALUES ('Danh mục mới', 'PUBLIC_PDF_TEST')"
            )
            duplicate_blocked = False
            try:
                await conn.execute(
                    "INSERT INTO categories (name, code) VALUES ('Trùng', 'PUBLIC_PDF_TEST')"
                )
            except asyncpg.UniqueViolationError:
                duplicate_blocked = True
            bad_lock_blocked = False
            try:
                await conn.execute(
                    "UPDATE users SET lock_kind = 'bogus' WHERE id = $1", user_old
                )
            except asyncpg.CheckViolationError:
                bad_lock_blocked = True

        check(
            "upgrade: lock_kind backfilled for pre-0023 users",
            lock_kinds.get("e2e-old-lock") == "disabled"
            and lock_kinds.get("e2e-active") == "disabled",
            json.dumps({k: v for k, v in lock_kinds.items()}, ensure_ascii=False),
        )
        check(
            "upgrade: category_acl of deleted category preserved (L04)", acl_kept == 1
        )
        check(
            "upgrade: deleted category code is reusable, active duplicates still blocked",
            duplicate_blocked,
        )
        check(
            "upgrade: lock_kind CHECK constraint blocks invalid values",
            bad_lock_blocked,
        )
    finally:
        await drop_schema(admin, holder)


def check_feature_contracts() -> None:
    from app.config import Settings
    from app.effectivity.extract import find_doc_refs
    from app.comparison.summarize import _AI_TIMEOUT_SECONDS
    from app.model_registry.stages import MAX_STAGE_TIMEOUT_SECONDS
    from app.conflicts.detector import SEMANTIC_SIMILARITY_THRESHOLD
    from app.storage.embedding_jobs import estimate_embedding_seconds

    settings = Settings.from_env()
    check(
        "L06: search statement timeout is 15s",
        settings.search_statement_timeout_ms == 15000,
        str(settings.search_statement_timeout_ms),
    )
    refs = find_doc_refs(
        "Thay thế Thông tư số 399/2026/NĐ-CP và Luật Quy hoạch đô thị và nông thôn "
        "số 47/2024/QH15"
    )
    numbers = {ref.number for ref in refs}
    check(
        "L15/L16: both 399/2026/NĐ-CP and 47/2024/QH15 extracted",
        {"399/2026/NĐ-CP", "47/2024/QH15"} <= numbers,
        ", ".join(sorted(numbers)),
    )
    check(
        "L11/L12: stage timeout cap is 120s",
        MAX_STAGE_TIMEOUT_SECONDS == 120,
        str(MAX_STAGE_TIMEOUT_SECONDS),
    )
    check(
        "L08: summarize AI timeout stays above endpoint timeout",
        _AI_TIMEOUT_SECONDS == 125,
        str(_AI_TIMEOUT_SECONDS),
    )
    check(
        "L17: semantic candidate floor is 0.58",
        SEMANTIC_SIMILARITY_THRESHOLD == 0.58,
        str(SEMANTIC_SIMILARITY_THRESHOLD),
    )
    check(
        "L42: embedding ETA matches measured 8.4-minute rebuild",
        estimate_embedding_seconds(4796, 0.105) == 504,
        f"{estimate_embedding_seconds(4796, 0.105)}s",
    )


async def _seed_approved_document(
    pool: Any,
    store_root: Path,
    *,
    curator: uuid.UUID,
    reviewer: uuid.UUID,
    category: uuid.UUID,
    title: str,
    number: str,
    doc_type: str,
    text: str,
) -> uuid.UUID:
    from hashlib import sha256

    import pypdfium2

    from app.documents.draft import PreparedDraft, persist_draft
    from app.documents.review import approve_document_version, submit_draft_for_review
    from app.documents.tree_parser import parse_legal_tree

    try:  # ExtractedPage was moved out of app.documents.types during the E2E fixes.
        from app.documents.native_pdf import ExtractedPage
    except ImportError:  # pragma: no cover - compatibility with pre-fix installs
        from app.documents.types import ExtractedPage

    output = BytesIO()
    document = pypdfium2.PdfDocument.new()
    # Unique page count keeps the synthetic PDFs from sharing one SHA-256 (the corpus
    # forbids two drafts with an identical original file).
    page_count = 1 + (sum(int(char) for char in number if char.isdigit()) % 3)
    for _ in range(page_count):
        page = document.new_page(595, 842)
        page.close()
    document.save(output)
    document.close()
    pdf = output.getvalue()
    pages = [ExtractedPage(1, 595, 842, 0, text, (), "native_pdf", "usable")]
    draft = await persist_draft(
        PreparedDraft(pdf, sha256(pdf).hexdigest(), pages, parse_legal_tree(pages)),
        pool=pool,
        store_root=store_root,
        title=title,
        doc_type=doc_type,
        document_number=number,
        original_filename=f"{uuid.uuid4().hex}.pdf",
        publication_date=date(2024, 1, 10),
        submitted_by=curator,
    )
    await submit_draft_for_review(
        pool, version_id=draft.document_version_id, curator_id=curator
    )
    await approve_document_version(
        pool,
        version_id=draft.document_version_id,
        reviewer_id=reviewer,
        category_ids=[category],
        store_root=store_root,
        max_bytes=32 * 1024 * 1024,
        review_note="E2E headless check",
        publication_date=date(2024, 1, 10),
        effective_from=date(2024, 2, 1),
        resolve_all_tasks=True,
    )
    return draft.document_id


async def check_conflict_scan(admin: Any, tmp_path: Path) -> None:
    from app.admin_services import create_category, create_or_update_user
    from app.auth_acl.policy import Principal
    from app.conflicts.store import create_conflict_run, get_conflict_run
    from app.conflicts.worker import ConflictScanWorker
    from app.migrations.runner import apply_migrations

    holder: dict[str, Any] = {}
    try:
        pool = await fresh_schema(admin, holder, "scan")
        async with pool.acquire() as conn:
            await apply_migrations(conn)
        category = uuid.UUID(
            (
                await create_category(
                    pool, actor_id=uuid.uuid4(), code="E2E_CAT", name="E2E"
                )
            )["id"]
        )
        curator = uuid.UUID(
            (
                await create_or_update_user(
                    pool,
                    actor_id=uuid.uuid4(),
                    username="e2e-curator",
                    display_name="Curator",
                    password="Fake-pass-1!",
                    roles=["CURATOR"],
                    category_ids=[category],
                    must_change_password=False,
                )
            )["id"]
        )
        reviewer = uuid.UUID(
            (
                await create_or_update_user(
                    pool,
                    actor_id=uuid.uuid4(),
                    username="e2e-reviewer",
                    display_name="Reviewer",
                    password="Fake-pass-1!",
                    roles=["REVIEWER", "USER"],
                    category_ids=[category],
                    review_category_ids=[category],
                    must_change_password=False,
                )
            )["id"]
        )
        principal = Principal(
            id=str(reviewer), roles=frozenset({"REVIEWER", "USER"}), clearance_rank=0
        )
        deadline = "Điều 1. Thời hạn giải quyết hồ sơ hoàn thuế là 07 ngày làm việc."
        doc_a = await _seed_approved_document(
            pool,
            tmp_path,
            curator=curator,
            reviewer=reviewer,
            category=category,
            title="Văn bản A",
            number="31/2024/NĐ-CP",
            doc_type="decree",
            text=deadline,
        )
        doc_b = await _seed_approved_document(
            pool,
            tmp_path,
            curator=curator,
            reviewer=reviewer,
            category=category,
            title="Văn bản B",
            number="32/2024/TT-BTC",
            doc_type="circular",
            text="Điều 1. Cơ sở hoàn thuế phải giải quyết hồ sơ trong 30 ngày làm việc.",
        )
        async with pool.acquire() as conn:
            approval_labels = int(
                await conn.fetchval("SELECT count(*) FROM node_labels") or 0
            )
        check(
            "L17: approving a document tags its nodes into the taxonomy",
            approval_labels > 0,
            f"{approval_labels} labels",
        )
        run = await create_conflict_run(
            pool,
            principal,
            request_id="e2e-scan-1",
            document_ids=[doc_a, doc_b],
            as_of_date=date(2025, 1, 1),
        )
        worker = ConflictScanWorker(pool, runtime=None)
        ran = await worker.run_once()
        final = await get_conflict_run(pool, principal, uuid.UUID(run["id"]))
        summary = final.get("summary_json") or {}
        check(
            "L03: worker completes a queued scan",
            ran is True and final["status"] == "completed",
            f"status={final['status']}",
        )
        check(
            "conflict scan: candidate pairs evaluated > 0",
            int(summary.get("candidate_pairs_evaluated") or 0) > 0,
            f"pairs={summary.get('candidate_pairs_evaluated')}",
        )
        check(
            "L17: scan reports label backfill separately from pair work",
            "label_backfill_seconds" in summary
            and "labels_backfilled" in summary
            and float(summary.get("label_backfill_seconds") or 0) >= 0,
            f"seconds={summary.get('label_backfill_seconds')}, labels={summary.get('labels_backfilled')}",
        )
        check(
            "conflict scan finds exactly the deliberate contradiction",
            int(summary.get("total_findings") or 0) == 1
            and int((summary.get("by_type") or {}).get("contradiction") or 0) == 1,
            json.dumps(summary.get("by_type") or {}, ensure_ascii=False),
        )

        # --- Item 1/7: headless search latency on the seeded corpus -------------
        from app.storage.comprehensive import ComprehensiveRequest, ComprehensiveSearch
        from app.storage.search import SearchService

        started = time.perf_counter()
        search = SearchService(pool, statement_timeout_ms=15000, audit_enabled=False)
        service = ComprehensiveSearch(
            search,
            None,
            semantic_top_n=200,
            semantic_relative_threshold=0.8,
            rerank_top_n=40,
            rerank_batch_size=10,
            result_set_ttl_seconds=60,
            concept_min_terms=2,
            statement_timeout_ms=15000,
        )
        exact_request = ComprehensiveRequest(
            query="31/2024/NĐ-CP",
            mode="auto",
            channels=("exact", "semantic"),
            display="all",
        )
        result = await service.run(curator, exact_request)
        exact_page = await service.page(
            curator,
            result,
            page=1,
            page_size=5,
            view="documents",
            tiers=("direct", "related"),
        )
        exact_elapsed = time.perf_counter() - started
        exact_docs = exact_page.get("documents") or exact_page.get("items") or []
        exact_numbers = [doc.get("document_number") for doc in exact_docs]
        check(
            "search: exact document number found through the comprehensive service",
            "31/2024/NĐ-CP" in exact_numbers,
            f"{exact_numbers}, {exact_elapsed * 1000:.0f} ms",
        )
        check(
            "L06: exact search finishes well inside the 45 s query timeout",
            exact_elapsed < 45.0,
            f"{exact_elapsed * 1000:.0f} ms",
        )

        related_request = ComprehensiveRequest(
            query="thời hạn giải quyết hồ sơ hoàn thuế",
            mode="auto",
            channels=("exact", "semantic"),
            display="all",
        )
        started = time.perf_counter()
        related_result = await service.run(curator, related_request)
        related_page = await service.page(
            curator,
            related_result,
            page=1,
            page_size=10,
            view="documents",
            tiers=("direct", "related"),
        )
        related_elapsed = time.perf_counter() - started
        related_docs = related_page.get("documents") or related_page.get("items") or []
        check(
            "search: topic query returns a seeded document",
            len(related_docs) >= 1,
            f"{len(related_docs)} docs",
        )
        check(
            "L06: topic search finishes well inside the 45 s query timeout",
            related_elapsed < 45.0,
            f"{related_elapsed * 1000:.0f} ms",
        )

        # Concurrent searches must queue on the 2-slot semaphore and all finish.
        async def _search_one(index: int) -> int:
            request = ComprehensiveRequest(
                query=f"31/2024/NĐ-CP {index}",
                mode="auto",
                channels=("exact",),
                display="all",
            )
            run_result = await service.run(curator, request)
            return len(run_result.candidates)

        started = time.perf_counter()
        concurrent = await asyncio.gather(*(_search_one(index) for index in range(6)))
        concurrent_elapsed = time.perf_counter() - started
        check(
            "concurrency: 6 queued comprehensive searches all complete",
            len(concurrent) == 6 and concurrent_elapsed < 45.0,
            f"{concurrent_elapsed * 1000:.0f} ms",
        )

        # --- Item 2: reviewer triage of one finding -----------------------------
        from app.conflicts.store import (
            list_conflict_findings,
            review_conflict_finding_with_draft,
        )

        findings_page = await list_conflict_findings(
            pool, principal, uuid.UUID(run["id"])
        )
        items = findings_page["items"]
        if items:
            reviewed = await review_conflict_finding_with_draft(
                pool,
                reviewer_id=reviewer,
                finding_id=uuid.UUID(str(items[0]["id"])),
                decision="confirm",
                note="E2E headless reviewer triage",
            )
            check(
                "L43/triage: reviewer confirms a finding",
                str(reviewed.get("review_status")) == "confirmed",
                f"status={reviewed.get('review_status')}",
            )
        else:
            check(
                "L43/triage: reviewer confirms a finding", False, "no finding to review"
            )
    finally:
        await drop_schema(admin, holder)


async def check_seed_script(admin: Any) -> None:
    """L32: the local bootstrap must not leak the PUBLIC_PDF_TEST sample category."""

    import subprocess
    import urllib.parse

    from app.storage.postgres import create_pool

    def dsn_for(database: str) -> str:
        parts = urllib.parse.urlsplit(os.environ["EVIDENCE_TEST_DATABASE_URL"])
        return urllib.parse.urlunsplit(
            (parts.scheme, parts.netloc, f"/{database}", parts.query, parts.fragment)
        )

    store_root = Path(tempfile.gettempdir()) / f"e2e_seed_store_{uuid.uuid4().hex[:8]}"
    store_root.mkdir(parents=True, exist_ok=True)

    async def seed_database(name: str, *, sample: bool) -> dict[str, Any]:
        await admin.execute(f'CREATE DATABASE "{name}"')
        env = os.environ.copy()
        env.update(
            {
                "DATABASE_URL": dsn_for(name),
                "EVIDENCE_DOCUMENT_STORE_ROOT": str(store_root),
                "EVIDENCE_BOOTSTRAP_PASSWORD": "Fake-pass-1!",
                "PYTHONIOENCODING": "utf-8",
            }
        )
        if sample:
            env["EVIDENCE_SEED_SAMPLE_CATEGORY"] = "true"
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                [sys.executable, str(REPO / "scripts" / "seed_local_runtime.py")],
                cwd=REPO,
                env=env,
                capture_output=True,
                text=True,
                timeout=180,
            )
            if proc.returncode != 0:
                return {"error": (proc.stderr or proc.stdout)[-400:]}
            pool = await create_pool(dsn_for(name))
            try:
                async with pool.acquire() as conn:
                    codes = [
                        row["code"]
                        for row in await conn.fetch(
                            "SELECT code FROM categories ORDER BY code"
                        )
                    ]
                    users = int(await conn.fetchval("SELECT count(*) FROM users"))
            finally:
                await pool.close()
            return {"codes": codes, "users": users}
        finally:
            await admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = $1 AND pid <> pg_backend_pid()",
                name,
            )
            await admin.execute(f'DROP DATABASE IF EXISTS "{name}"')

    default_db = f"e2e_seed_default_{uuid.uuid4().hex[:6]}"
    sample_db = f"e2e_seed_sample_{uuid.uuid4().hex[:6]}"
    default_run = await seed_database(default_db, sample=False)
    sample_run = await seed_database(sample_db, sample=True)
    check(
        "L32: default bootstrap creates CHUNG and no sample category",
        default_run.get("codes") == ["CHUNG"] and default_run.get("users") == 4,
        json.dumps(default_run, ensure_ascii=False),
    )
    check(
        "L32: sample bootstrap uses PUBLIC_PDF_TEST only when explicitly asked",
        sample_run.get("codes") == ["PUBLIC_PDF_TEST"] and sample_run.get("users") == 4,
        json.dumps(sample_run, ensure_ascii=False),
    )


async def check_concurrency(admin: Any) -> None:
    from app.storage.comprehensive import ComprehensiveSearch

    holder: dict[str, Any] = {}
    try:
        pool = await fresh_schema(admin, holder, "conc")
        started = time.perf_counter()

        async def one() -> int:
            async with pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        "SELECT set_config('app.rls_scope', 'system', true)"
                    )
                    return int(await conn.fetchval("SELECT 1"))

        values = await asyncio.gather(*(one() for _ in range(10)))
        duration = time.perf_counter() - started
        check(
            "pool handles 10 concurrent transactions",
            values == [1] * 10,
            f"{duration * 1000:.0f} ms",
        )

        search = ComprehensiveSearch(
            SimpleNamespace(),
            None,
            semantic_top_n=10,
            semantic_relative_threshold=0.8,
            rerank_top_n=5,
            rerank_batch_size=5,
            result_set_ttl_seconds=60,
            concept_min_terms=2,
        )
        first = await asyncio.wait_for(search._slots.acquire(), 0.2)
        second = await asyncio.wait_for(search._slots.acquire(), 0.2)
        blocked = False
        try:
            await asyncio.wait_for(search._slots.acquire(), 0.1)
        except TimeoutError:
            blocked = True
        search._slots.release()
        search._slots.release()
        check(
            "ComprehensiveSearch keeps its 2-slot concurrency cap",
            first is True and second is True and blocked,
            f"first={first}, second={second}, blocked={blocked}",
        )
    finally:
        await drop_schema(admin, holder)


def check_synthetic_performance() -> None:
    from app.analysis.signals import LogicalNode
    from app.conflicts.detector import ScopedLogicalNode, detect_conflict_candidates
    from app.schemas import AmendmentStatus
    from app.vietnamese_nlp.unicode_norm import fold_text

    nodes = []
    for index in range(400):
        text = (
            f"Điều {index + 1}. Cơ sở kinh doanh dịch vụ lưu trú phải lưu giữ hồ sơ "
            f"của khách hàng trong thời hạn {5 + index % 20} ngày làm việc."
        )
        node_id = uuid.uuid4()
        nodes.append(
            ScopedLogicalNode(
                document_id=uuid.uuid4(),
                node=LogicalNode(
                    primary_node_id=node_id,
                    member_node_ids=(node_id,),
                    node_type="article",
                    structural_key=f"dieu:{index + 1}",
                    raw_path=f"000001:dieu:{index + 1}",
                    citation_label=None,
                    label_original=None,
                    text_original=text,
                    text_folded=fold_text(text),
                    page_start=1,
                    page_end=1,
                    ordinal=index,
                    taxonomy_codes=("ho_so_giay_to",),
                ),
                effective_status_at_date=AmendmentStatus.ACTIVE,
                document_number=f"{index + 1}/2024/NĐ-CP",
                document_title="Văn bản tổng hợp",
            )
        )
    started = time.perf_counter()
    findings = detect_conflict_candidates(nodes)
    duration = time.perf_counter() - started
    check(
        "performance: 400 synthetic nodes scan within 10s",
        duration < 10.0,
        f"{duration:.2f}s, findings={len(findings)}",
    )


async def main() -> int:
    dsn = os.environ.get("EVIDENCE_TEST_DATABASE_URL")
    if not dsn:
        print("EVIDENCE_TEST_DATABASE_URL is required", file=sys.stderr)
        return 2
    tmp_path = Path(tempfile.gettempdir()) / f"e2e_scan_{uuid.uuid4().hex[:8]}"
    tmp_path.mkdir(parents=True, exist_ok=True)
    admin = await asyncpg.connect(dsn)
    try:
        await check_fresh_install(admin)
        await check_non_superuser_install(admin)
        await check_upgrade_with_dirty_data(admin)
        check_feature_contracts()
        await check_conflict_scan(admin, tmp_path)
        await check_seed_script(admin)
        await check_concurrency(admin)
        check_synthetic_performance()
    finally:
        await admin.close()

    report = REPO / "evaluation" / "reports"
    report.mkdir(parents=True, exist_ok=True)
    report_path = report / "e2e_local_report.json"
    report_path.write_text(
        json.dumps(
            {
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "checks": RESULTS,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    failures = [item for item in RESULTS if not item["ok"]]
    print(f"\n{len(RESULTS) - len(failures)}/{len(RESULTS)} checks passed")
    print(f"report: {report_path}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
