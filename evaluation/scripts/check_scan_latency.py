"""Measure ASGI search and grounded answers during actual isolated PDF draft extraction.

Run as a separate pytest job against a disposable pgvector database only. No server,
Ollama, vision calls or changes to a live store. Report full overlapping requests.
"""

import asyncio
import hashlib
import io
import json
import math
import os
import sys
import time
from datetime import date
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "backend"),
    str(ROOT / "backend" / "tests"),
    str(Path(__file__).parent),
]

from check_scan_pdf import mixed_pdf  # noqa: E402
from scan_cases import CASES, verify_scan_table  # noqa: E402
from test_ai_registry_postgres import _insert_document, _insert_user  # noqa: E402
from test_ai_registry_postgres import database as lookup_database  # noqa: E402, F401

from app.documents.convert import render_pdf, text_paragraphs  # noqa: E402
from app.documents.draft import prepare_draft  # noqa: E402
from app.documents.provenance import save_immutable_pdf  # noqa: E402
from app.documents.ocr import configured_ocr_engine  # noqa: E402
from app.effectivity.store import publish_snapshot  # noqa: E402
from app.main import create_app  # noqa: E402
from app.memory.service import EphemeralMemoryService  # noqa: E402
from app.reports.extractors import recover_node_table_segments  # noqa: E402
from app.reports.facts import _parse_markdown_table  # noqa: E402
from app.storage.chat_retrieval import ChatRetrieval  # noqa: E402
from app.storage.comprehensive import ComprehensiveSearch  # noqa: E402
from app.storage.search import SearchService  # noqa: E402
from app.workflow.fixed_pipeline import FixedPipeline, PipelineDependencies  # noqa: E402

# Keep load and ordering constant. Rotate first mode each pass to limit cache/order bias.
MODES = ("idle", "legacy", "tables")
INTERVAL = 0.15
MIN_PAIRS = 100
SCANS = CASES["mixedPdf"]["scans"]
COPIES = 3


def scan_pdf():
    original = PdfReader(io.BytesIO(mixed_pdf()))
    writer = PdfWriter()
    for _ in range(COPIES):
        for page in original.pages[1:]:
            writer.add_page(page)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def checked_draft(content, scratch, reader, mode):
    started = time.perf_counter()
    draft = prepare_draft(
        content,
        max_pages=len(SCANS) * COPIES,
        temporary_root=scratch,
        ocr_engine=reader,
        isolate=True,
        timeout_seconds=120,
    )
    finished = time.perf_counter()
    assert draft.sha256 == hashlib.sha256(content).hexdigest()
    assert len(draft.pages) == len(SCANS) * COPIES
    for index, page in enumerate(draft.pages):
        assert (
            page.extraction_method == "local_ocr"
            and page.text_quality == "needs_review"
        )
        assert not page.extraction_error
        if mode == "legacy":
            assert page.ocr_diagnostics["engine"] == "tesseract"
        else:
            assert page.ocr_diagnostics["engine"] == "slanet+tesseract"
            tables = [
                _parse_markdown_table(t, reviewed_pdf=True)
                for ok, t in recover_node_table_segments(page.text)
                if ok
            ]
            assert len(tables) == 1
            verify_scan_table(tables[0], SCANS[index % len(SCANS)])
    return started, finished


async def seed(db, scratch):
    principal, category = uuid4(), uuid4()
    await _insert_user(db, principal, "scan-reader")
    await db.execute(
        "INSERT INTO categories (id,name,code) VALUES ($1,'Fixture','fixture')",
        category,
    )
    await db.execute(
        "INSERT INTO category_acl (category_id,user_id) VALUES ($1,$2)",
        category,
        principal,
    )
    queries = []
    today = date.today().isoformat()
    for case in CASES["server"]:
        quote = case["quote"]
        document, node = await _insert_document(
            db,
            category_id=category,
            document_number=case["document"],
            quote=quote,
        )
        original = save_immutable_pdf(
            render_pdf(text_paragraphs(quote), max_pages=1), scratch / "originals"
        )
        await db.execute(
            """UPDATE document_versions SET original_file_path=$2,original_file_sha256=$3
               WHERE document_id=$1""",
            document,
            f"originals/{original.sha256}.pdf",
            original.sha256,
        )
        queries.append(
            (
                {"q": case["search"], "channels": ["exact"], "as_of_date": today},
                {
                    "question": case["question"],
                    "scope": {"scope_mode": "ALL_AUTHORIZED", "as_of_date": today},
                },
                str(node),
            )
        )
    async with db.transaction():
        await publish_snapshot(db, actor_id=principal)
    return principal, queries


async def pair(client, query):
    search, question, node = query
    start = time.perf_counter()
    found = await client.post("/api/v1/search/comprehensive", json=search)
    search_ms = 1000 * (time.perf_counter() - start)
    assert found.status_code == 200 and found.json()["totals"]["documents"] == 1
    session = await client.post("/api/v1/agent/sessions", json={})
    assert session.is_success
    target = f"/api/v1/agent/sessions/{session.json()['session_id']}/turns"
    t = time.perf_counter()
    answer = await client.post(
        target, json=question, headers={"Idempotency-Key": str(uuid4())}
    )
    end = time.perf_counter()
    assert answer.status_code == 200 and node in answer.text
    return start, end, round(search_ms, 4), round(1000 * (end - t), 4)


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


async def trial(pool, principal, queries, content, reader, scratch, mode):
    app = create_app()
    app.state.db_pool = pool
    app.state.memory = EphemeralMemoryService(
        max_sessions=1000, max_principal_sessions=1000
    )
    search = SearchService(pool)
    app.state.search_service = search
    app.state.comprehensive_search = ComprehensiveSearch(
        search,
        None,
        semantic_top_n=10,
        semantic_relative_threshold=0.8,
        rerank_top_n=10,
        rerank_batch_size=5,
        result_set_ttl_seconds=300,
        concept_min_terms=1,
    )
    app.state.pipeline = FixedPipeline(
        PipelineDependencies(
            search_authorized_nodes=search.search_clauses,
            chat_retrieval=ChatRetrieval(app.state.comprehensive_search),
        )
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Principal-Id": str(principal), "X-Roles": "USER"},
    ) as client:
        for i in range(12):
            await pair(client, queries[i % len(queries)])
        rows = []
        task = None
        if mode != "idle":
            task = asyncio.create_task(
                asyncio.to_thread(checked_draft, content, scratch, reader, mode)
            )
        started = time.perf_counter()
        try:
            while (task is None and len(rows) < MIN_PAIRS) or (
                task is not None and not task.done()
            ):
                row = await pair(client, queries[len(rows) % len(queries)])
                rows.append(row)
                await asyncio.sleep(max(0, INTERVAL - (time.perf_counter() - row[0])))
        finally:
            if task:
                started, finished = await task
                rows = [r for r in rows if r[0] >= started and r[1] <= finished]
            else:
                finished = time.perf_counter()
    assert len(rows) >= MIN_PAIRS, (mode, len(rows))
    return {
        "mode": mode,
        "seconds": round(finished - started, 3),
        "samples": [[round(a - started, 4), s, q] for a, b, s, q in rows],
    }


@pytest.mark.asyncio
async def test_scan_latency(lookup_database, tmp_path, monkeypatch):  # noqa: F811
    out = Path(os.environ["SCAN_LATENCY_RESULT"])
    assert not out.exists(), "Use a fresh result file"
    monkeypatch.setenv("EVIDENCE_OCR_AI_ENABLED", "false")
    monkeypatch.setenv("EVIDENCE_DOCUMENT_STORE_ROOT", str(tmp_path))
    monkeypatch.setenv("EVIDENCE_SEARCH_RATE_PER_MINUTE", "600")
    monkeypatch.setenv("DEV_ALLOW_IN_MEMORY_STORE", "true")
    pool, db = lookup_database
    principal, queries = await seed(db, tmp_path)
    reader = configured_ocr_engine()
    assert reader
    pdf = scan_pdf()
    results = []
    repeats = int(os.getenv("SCAN_LATENCY_REPEATS", "3"))
    assert repeats >= 1
    for i in range(repeats):
        order = MODES[i % 3 :] + MODES[: i % 3]
        for mode in order:
            monkeypatch.setenv(
                "EVIDENCE_SCAN_OCR_MODE", "legacy" if mode == "idle" else mode
            )
            block = await trial(pool, principal, queries, pdf, reader, tmp_path, mode)
            results.append(block)
            out.write_text(json.dumps(results), "utf-8")
            print(
                mode,
                len(block["samples"]),
                block["seconds"],
                [p95([r[col] for r in block["samples"]]) for col in (1, 2)],
                flush=True,
            )
    compare(results)


def compare(results):
    """Use pooled, untrimmed samples. Both endpoints must meet the budget."""
    failures = {}
    for col, name in [(1, "search"), (2, "qa")]:
        times = {
            mode: p95(
                [
                    r[col]
                    for block in results
                    if block["mode"] == mode
                    for r in block["samples"]
                ]
            )
            for mode in MODES
        }
        change = 100 * (times["tables"] / times["legacy"] - 1)
        print(name, times, "change vs legacy (%)", round(change, 3))
        if times["tables"] > 1.05 * times["legacy"]:
            failures[name] = change
    assert not failures, f"p95 regression above 5% vs Tesseract: {failures}"
