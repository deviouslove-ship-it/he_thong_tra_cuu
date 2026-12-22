"""L15/N23: a question that is a document number answers with that document first.

The number may be typed with stray spaces inside its type code ("47/2024/QH 15"),
which is typing noise, not a different citation: the exact document must still come
first and carry the "Đúng số hiệu được hỏi" match type.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import uuid4

import httpx
import pytest
from test_ai_registry_postgres import DSN, _insert_document, _insert_user
from test_ai_registry_postgres import database as registry_database

from app.main import create_app
from app.storage.authorized_search import query_document_number_key
from app.storage.comprehensive import ComprehensiveSearch
from app.storage.relevance import analyze_terms
from app.storage.search import SearchService

pytestmark = pytest.mark.skipif(
    not DSN, reason="No disposable PostgreSQL test database configured"
)

database = registry_database

# The document the user asks for, and documents that must never outrank it.
ASKED = "47/2024/QH15"
OTHER_QH = "115/2025/QH15"
OTHER_DECREE = "141/2025/NĐ-CP"


@pytest.mark.parametrize(
    "typed",
    [
        "47/2024/QH15",
        "47/2024/QH 15",
        "47/2024/QH  15",
    ],
    ids=["plain", "one-space", "two-spaces"],
)
def test_stray_space_inside_the_type_code_keeps_the_same_number_key(typed: str) -> None:
    """The whole typed question is that one number, so no leftover keyword remains."""

    assert query_document_number_key(typed) == "47/2024/qh15"
    # A leftover "15" here would turn the exact lookup back into a keyword search.
    assert analyze_terms(typed).empty


@pytest.mark.parametrize(
    "asked,expected",
    [
        ("399/2026/NĐ-CP", "399/2026/nd-cp"),
        ("12126/VPCP-KGVX", "12126/vpcp-kgvx"),
    ],
)
def test_number_keys_that_already_worked_are_unchanged(asked: str, expected: str) -> None:
    assert query_document_number_key(asked) == expected


def test_a_question_around_the_number_still_yields_the_number() -> None:
    """Typing extra words must not stop the number from being recognised."""

    assert query_document_number_key("Nghị quyết 47/2024/QH 15 quy định gì") == "47/2024/qh15"


async def _search_numbers(pool: Any, principal: Any, question: str) -> list[dict[str, Any]]:
    search = SearchService(pool, audit_enabled=False)
    service = ComprehensiveSearch(
        search, None, semantic_top_n=10, semantic_relative_threshold=0.8,
        rerank_top_n=10, rerank_batch_size=5, result_set_ttl_seconds=300, concept_min_terms=1,
    )
    app = create_app()
    app.state.db_pool = pool
    app.state.search_service = search
    app.state.comprehensive_search = service
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
        headers={"X-Principal-Id": str(principal), "X-Roles": "USER"},
    ) as client:
        response = await client.post("/api/v1/search/comprehensive", json={
            "q": question, "channels": ["exact"], "page_size": 50, "view": "documents",
            "as_of_date": date.today().isoformat(),
        })
        assert response.status_code == 200, response.text
        body = response.json()
        documents = body.get("documents") or []
        return [
            {
                "number": item.get("document_number"),
                "match": (item.get("clauses") or [{}])[0].get("match"),
            }
            for item in documents
        ]


@pytest.mark.parametrize("typed", ["47/2024/QH15", "47/2024/QH 15"], ids=["plain", "spaced"])
async def test_asked_document_comes_first_and_is_labelled(
    typed: str, database: tuple[Any, Any]
) -> None:
    """The asked document is first with match "number", not buried under look-alikes."""

    pool, connection = database
    principal = uuid4()
    category = uuid4()
    await _insert_user(connection, principal, "reader")
    await connection.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Fixture HƯ CẤU', 'hucau')", category,
    )
    await connection.execute(
        "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)", category, principal,
    )
    # The asked document, plus documents whose numbers share its digits or type code.
    await _insert_document(
        connection, category_id=category, document_number=ASKED,
        quote="Hư cấu: Quy định về mức lương tối thiểu vùng.",
    )
    await _insert_document(
        connection, category_id=category, document_number=OTHER_QH,
        quote="Hư cấu: Quy định khác hoàn toàn về mức lương tối thiểu vùng.",
    )
    await _insert_document(
        connection, category_id=category, document_number=OTHER_DECREE,
        quote="Hư cấu: Quy định về mức lương tối thiểu vùng và 15 ngày báo trước.",
    )

    results = await _search_numbers(pool, principal, typed)
    assert results, f"không có kết quả cho {typed!r}"
    assert results[0]["number"] == ASKED, results
    assert results[0]["match"] == "number", results


def test_curator_typed_symbol_is_a_document_number() -> None:
    from app.storage.relevance import analyze_terms

    assert query_document_number_key("BC-TEST-15") == "bc-test-15"
    assert query_document_number_key("bc - test - 15") == "bc-test-15"
    assert analyze_terms("BC-TEST-15").empty
    assert query_document_number_key("lương tối thiểu") is None
    assert not analyze_terms("lương tối thiểu").empty


async def test_stored_symbol_number_ranks_first_even_when_absent_from_the_body(
    database: tuple[Any, Any],
) -> None:
    """A số hiệu typed at upload is metadata, not necessarily text inside the file."""

    pool, connection = database
    principal = uuid4()
    outsider = uuid4()
    category = uuid4()
    await _insert_user(connection, principal, "reader-symbol")
    await _insert_user(connection, outsider, "outsider-symbol")
    await connection.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Fixture HƯ CẤU', 'hucau-sym')",
        category,
    )
    await connection.execute(
        "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)", category, principal,
    )
    asked_id, _node = await _insert_document(
        connection, category_id=category, document_number="BC-TEST-15",
        quote="Hư cấu: Chế độ báo cáo thường kỳ của cơ quan hành chính.",
    )
    await _insert_document(
        connection, category_id=category, document_number="88/2026/NĐ-CP",
        quote="Hư cấu: ghi chú test 15 cho một mục khác hoàn toàn.",
    )

    async def documents_for(user: Any, question: str) -> list[dict[str, Any]]:
        search = SearchService(pool, audit_enabled=False)
        service = ComprehensiveSearch(
            search, None, semantic_top_n=10, semantic_relative_threshold=0.8,
            rerank_top_n=10, rerank_batch_size=5, result_set_ttl_seconds=300,
            concept_min_terms=1,
        )
        app = create_app()
        app.state.db_pool = pool
        app.state.search_service = search
        app.state.comprehensive_search = service
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
            headers={"X-Principal-Id": str(user), "X-Roles": "USER"},
        ) as client:
            response = await client.post("/api/v1/search/comprehensive", json={
                "q": question, "page_size": 20, "view": "documents",
                "tier": ["direct", "related", "unscored"],
                "as_of_date": date.today().isoformat(),
            })
            assert response.status_code == 200, response.text
            return response.json().get("documents") or []

    found = await documents_for(principal, "BC-TEST-15")
    assert found, "số hiệu đã lưu phải ra văn bản"
    assert found[0]["document_number"] == "BC-TEST-15", found
    assert found[0]["document_id"] == str(asked_id)
    assert found[0]["clauses"][0]["match"] == "number"
    spaced = await documents_for(principal, "bc - test - 15")
    assert spaced and spaced[0]["document_number"] == "BC-TEST-15"
    hidden = await documents_for(outsider, "BC-TEST-15")
    assert all(item["document_number"] != "BC-TEST-15" for item in hidden)


async def test_named_provision_is_filtered_before_paging(database: tuple[Any, Any]) -> None:
    pool, connection = database
    principal, category = uuid4(), uuid4()
    await _insert_user(connection, principal, "reader-provision")
    await connection.execute(
        "INSERT INTO categories (id, name, code) VALUES ($1, 'Fixture', 'provision')", category,
    )
    await connection.execute(
        "INSERT INTO category_acl (category_id, user_id) VALUES ($1, $2)", category, principal,
    )
    _, node = await _insert_document(
        connection, category_id=category, document_number=ASKED, label="000042:dieu:138/khoan:3",
    )
    search = SearchService(pool, audit_enabled=False)
    for target, match in [("khoản 3 Điều 138", True), ("khoản 3 Điều 13", False),
                          ("khoản 2 Điều 138", False)]:
        result = await search.search_documents(
            principal_id=principal, raw_query=f"{ASKED} {target}", clause_page_size=1,
        )
        assert [str(c.node_id) for d in result.results for c in d.clauses] == (
            [str(node)] if match else []
        )
