"""A Hỏi đáp turn that cites a clause spanning two PDF pages must succeed.

The answer opens the page that holds the asked figure. Validation still rejects a
page outside that clause and a citation the caller may no longer read.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from test_ai_registry_postgres import DSN, _insert_user
from test_ai_registry_postgres import database as registry_database

from app.documents.provenance import save_immutable_pdf
from app.main import create_app
from app.memory.service import EphemeralMemoryService
from app.storage.chat_retrieval import ChatRetrieval
from app.storage.comprehensive import ComprehensiveSearch
from app.storage.search import SearchService
from app.synthesis.service import SynthesisService
from app.workflow.fixed_pipeline import FixedPipeline, PipelineDependencies

pytestmark = pytest.mark.skipif(
    not DSN, reason="No disposable PostgreSQL test database configured"
)

database = registry_database

_PAGE_1 = (
    "Phần đầu đoạn báo cáo giới thiệu bối cảnh triển khai kế hoạch trong năm. " * 3
).strip()
_PAGE_2 = "Kết quả cuối kỳ ghi nhận tổng số hồ sơ tồn đọng là 42 hồ sơ cần xử lý."
_NUMBER = "545/BC-VPUBND"


async def _insert_multipage_report(connection: Any, *, category_id: Any, store: Path) -> Any:
    document_id, version_id, node_id = uuid4(), uuid4(), uuid4()
    page1_id, page2_id, span1_id, span2_id = uuid4(), uuid4(), uuid4(), uuid4()
    quote = f"{_PAGE_1}\n{_PAGE_2}"
    original = save_immutable_pdf(b"%PDF-1.4\nfixture\n%%EOF\n", store / "originals")
    await connection.execute(
        """INSERT INTO documents (id, doc_type, title, document_number)
           VALUES ($1, 'other', 'Báo cáo kết quả', $2)""",
        document_id, _NUMBER,
    )
    await connection.execute(
        "INSERT INTO document_categories (document_id, category_id) VALUES ($1, $2)",
        document_id, category_id,
    )
    await connection.execute(
        """INSERT INTO document_versions
           (id, document_id, version_number, original_file_path, original_file_sha256,
            original_filename, review_status)
           VALUES ($1, $2, 1, $3, $4, 'bao-cao.pdf', 'approved')""",
        version_id, document_id, f"originals/{original.sha256}.pdf", original.sha256,
    )
    await connection.execute(
        "INSERT INTO source_provenance (document_version_id, verified_at) VALUES ($1, now())",
        version_id,
    )
    await connection.executemany(
        """INSERT INTO source_pages
           (id, document_version_id, page_number, width, height, extraction_method,
            text_quality, text_original)
           VALUES ($1, $2, $3, 595, 842, 'native_text', 'usable', $4)""",
        [
            (page1_id, version_id, 1, _PAGE_1),
            (page2_id, version_id, 2, _PAGE_2),
        ],
    )
    await connection.executemany(
        """INSERT INTO source_spans
           (id, page_id, original_offset, original_length, text_original)
           VALUES ($1, $2, 0, $3, $4)""",
        [
            (span1_id, page1_id, len(_PAGE_1), _PAGE_1),
            (span2_id, page2_id, len(_PAGE_2), _PAGE_2),
        ],
    )
    await connection.execute(
        """INSERT INTO document_nodes
           (id, document_id, document_version_id, node_type, label_original, path,
            text_original, text_indexed, text_normalized, text_folded,
            page_start, page_end, parse_confidence, review_status, source_span_id)
           VALUES ($1, $2, $3, 'paragraph', 'Đoạn không đánh số', $4,
                   $5, $5, $5, $5, 1, 2, 0.95, 'approved', $6)""",
        node_id, document_id, version_id, "000001:paragraph:1", quote, span1_id,
    )
    await connection.executemany(
        """INSERT INTO node_source_spans (node_id, ordinal, source_span_id)
           VALUES ($1, $2, $3)""",
        [(node_id, 1, span1_id), (node_id, 2, span2_id)],
    )
    return node_id


def _sse_payloads(body: str) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    event = ""
    for line in body.splitlines():
        if line.startswith("event:"):
            event = line.split(":", 1)[1].strip()
        elif line.startswith("data:") and event:
            found.append((event, json.loads(line.split(":", 1)[1])))
            event = ""
    return found


async def test_turn_accepts_figure_on_the_second_page_of_a_clause(
    database: tuple[Any, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool, connection = database
    principal = uuid4()
    category = uuid4()
    await _insert_user(connection, principal, "reader-multipage")
    await connection.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Fixture', 'mp-fixture')",
        category,
    )
    await connection.execute(
        "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)", category, principal,
    )
    node_id = await _insert_multipage_report(connection, category_id=category, store=tmp_path)
    monkeypatch.setenv("EVIDENCE_DOCUMENT_STORE_ROOT", str(tmp_path))
    app = create_app()
    app.state.db_pool = pool
    app.state.memory = EphemeralMemoryService()
    search = SearchService(pool, audit_enabled=False)
    app.state.search_service = search
    app.state.comprehensive_search = ComprehensiveSearch(
        search, None, semantic_top_n=10, semantic_relative_threshold=0.8,
        rerank_top_n=10, rerank_batch_size=5, result_set_ttl_seconds=300, concept_min_terms=1,
    )
    retrieval = ChatRetrieval(app.state.comprehensive_search)
    app.state.pipeline = FixedPipeline(PipelineDependencies(
        search_authorized_nodes=search.search_clauses, chat_retrieval=retrieval,
    ))
    app.state.synthesis = SynthesisService(pool, None, retrieval=retrieval)
    question = {
        "question": f"Tổng số hồ sơ tồn đọng theo {_NUMBER} là bao nhiêu?",
        "scope": {"scope_mode": "ALL_AUTHORIZED", "as_of_date": date.today().isoformat()},
    }
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
        headers={"X-Principal-Id": str(principal), "X-Roles": "USER"},
    ) as client:
        session = (await client.post("/api/v1/agent/sessions", json={})).json()["session_id"]
        turns = f"/api/v1/agent/sessions/{session}/turns"
        turn = await client.post(turns, json=question, headers={"Idempotency-Key": "mp-1"})
        assert turn.status_code == 200, turn.text
        payloads = _sse_payloads(turn.text)
        names = [name for name, _payload in payloads]
        assert "turn_error" not in names, turn.text
        assert "CITATION_INVALID" not in turn.text
        verified = next(payload for name, payload in payloads if name == "evidence_verified")
        evidence = verified["evidence"]
        assert evidence, turn.text
        cited = next(item for item in evidence if item["node_id"] == str(node_id))
        assert cited["page"] == 2
        ready = next(payload for name, payload in payloads if name == "analysis_ready")
        clauses = [
            clause for document in ready.get("documents") or [] for clause in document["clauses"]
            if clause["node_id"] == str(node_id)
        ]
        assert clauses and clauses[0]["page"] == 2
        turn_id = turn.headers["x-turn-id"]
        replay = await client.get(f"{turns}/{turn_id}/events")
        assert replay.status_code == 200, replay.text
        assert "CITATION_INVALID" not in replay.text
        retry = await client.post(
            f"{turns}/{turn_id}/retry", headers={"Idempotency-Key": "mp-retry"},
        )
        assert retry.status_code == 200, retry.text

        await connection.execute(
            "DELETE FROM category_acl WHERE category_id = $1 AND user_id = $2",
            category, principal,
        )
        denied = await client.get(f"{turns}/{turn_id}/events")
        assert denied.status_code == 403
        assert denied.json()["code"] == "CITATION_INVALID"
