"""End-to-end discovery and arithmetic using synthetic rows in a disposable schema."""

from datetime import date
from typing import Any
from uuid import uuid4

import httpx
import pytest
from test_ai_registry_postgres import DSN, _insert_document, _insert_user
from test_ai_registry_postgres import database as registry_database

from app.main import create_app
from app.reports.engine import ReportService
from app.schemas import Scope, ScopeMode
from app.storage.chat_retrieval import ChatRetrieval
from app.storage.comprehensive import ComprehensiveSearch
from app.storage.search import SearchService
from app.vietnamese_nlp.unicode_norm import fold_text

report_database = registry_database


@pytest.mark.skipif(not DSN, reason="Disposable PostgreSQL required")
async def test_report_discovery_across_entities_and_periods(
    report_database: tuple[Any, Any],
) -> None:
    pool, connection = report_database
    user, category = uuid4(), uuid4()
    await _insert_user(connection, user, "analyst")
    await connection.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Báo cáo mẫu', 'bc')", category
    )
    await connection.execute(
        "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)", category, user
    )
    for i, (issuer, year, indicator, value) in enumerate([
        ("Thành phố Hồ Chí Minh", 2025, "Tăng trưởng GRDP", "7,8%"),
        ("Hà Nội", 2025, "Tăng trưởng GRDP", "7,4%"),
        ("Đà Nẵng", 2025, "Tăng trưởng GRDP", "8,1%"),
        ("Hà Nội", 2025, "Quy mô GRDP", "150 tỷ đồng"),
        ("Hà Nội", 2024, "Tỷ lệ tốt nghiệp", "98%"),
        ("Bắc Giang", 2025, "Tăng trưởng GRDP", "9,5%"),
    ]):
        quote = f"| Chỉ tiêu | Giá trị |\n| --- | --- |\n| {indicator} | {value} |"
        doc, node = await _insert_document(connection, category_id=category,
                                           document_number=f"{i+1}/BC-QA", quote=quote)
        await connection.execute(
            "UPDATE documents SET title=$2, issuing_body=$3, doc_type='report' WHERE id=$1",
            doc, f"Báo cáo {issuer} năm {year}", issuer,
        )
        await connection.execute(
            "UPDATE document_nodes SET text_folded=$2 WHERE id=$1", node, fold_text(quote)
        )
        await connection.execute(
            "UPDATE document_versions SET publication_date='2026-01-02' WHERE document_id=$1", doc
        )
    app = create_app()
    app.state.db_pool = pool
    search = ComprehensiveSearch(
        SearchService(pool, audit_enabled=False), None, semantic_top_n=10,
        semantic_relative_threshold=0.8, rerank_top_n=10, rerank_batch_size=5,
        result_set_ttl_seconds=300, concept_min_terms=1,
    )
    service = ReportService(pool, None, comprehensive_search=search)
    app.state.report_service = service
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
        headers={"X-Principal-Id": str(user), "X-Roles": "USER"},
    ) as client:
        async def lookup(q: str, **filters: Any) -> list[dict[str, Any]]:
            response = await client.post("/api/v1/reports/discover", json={
                "q": q, "category_ids": [str(category)], "as_of_date": date.today().isoformat(),
                **filters,
            })
            assert response.status_code == 200, response.text
            return [d for d in response.json()["items"] if d.get("indicator_matched", not q)]

        assert len(await lookup("")) == 6
        q = "So sánh tốc độ tăng trưởng GRDP Hà Nội và TP.HCM năm 2025"
        docs = await lookup(q)
        assert {d["issuing_body"] for d in docs} == {"Hà Nội", "Thành phố Hồ Chí Minh"}
        assert len(docs) == 2
        assert not await lookup(q.replace("2025", "2035"))
        assert not await lookup(q, publication_date_to="2025-12-31")
        assert len(await lookup(
            "Trong Hà Nội, Đà Nẵng và TP.HCM, nơi nào có tăng trưởng GRDP cao nhất năm 2025?"
        )) == 3
        response = await client.post("/api/v1/reports/runs", json={
            "prompt": q, "document_ids": [d["document_id"] for d in docs],
            "use_ai": False, "include_proposals": False,
        })
        assert response.status_code == 202, response.text
        run = service.store.get_run(response.json()["run_id"], str(user))
        assert run and run.task
        await run.task
        assert run.result
        assert "0,4 điểm phần trăm" in run.result["direct_answer"]["headline"]
        assert len(run.result["direct_answer"]["citations"]) == 2

    title = "Báo cáo kết quả kỳ thi tốt nghiệp THPT Đà Nẵng năm 2025"
    doc, _ = await _insert_document(
        connection, category_id=category, document_number="11/BC-QA",
        quote="Kỳ thi tốt nghiệp có hai đợt kiểm tra.",
    )
    await connection.execute(
        "UPDATE documents SET title=$2, issuing_body='Đà Nẵng', doc_type='report' WHERE id=$1",
        doc, title,
    )
    await connection.execute(
        "UPDATE document_versions SET publication_date='2026-01-02' WHERE document_id=$1", doc
    )
    chat = ChatRetrieval(search)
    result = await chat.run(
        principal_id=user,
        scope=Scope(
            scope_mode=ScopeMode.SELECTED, category_ids=[category], as_of_date=date.today()
        ),
        question="Báo cáo nào đề cập đến kết quả thi tốt nghiệp THPT của Đà Nẵng năm 2025?",
    )
    direct = [d for d in result.composition.documents if d.role == "direct"]
    assert [d.document_id for d in direct] == [doc]
