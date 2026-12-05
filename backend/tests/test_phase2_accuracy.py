"""Unit tests for Phase 2: Vietnamese tone normalization, 2-way citation parser,
semantic/concept relevance gates, hierarchical embedding text & query single-flight cache.
"""

from __future__ import annotations

import asyncio
import math
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import pytest

from app.model_registry.runtime import EmbeddingOutcome
from app.storage.comprehensive import ComprehensiveSearch
from app.storage.embeddings import embedding_text, format_query_for_embedding
from app.storage.relevance import (
    QueryTerms,
    WordPlan,
    analyze_terms,
    assess,
    word_plan,
)
from app.vietnamese_nlp.legal_citation_parser import parse_legal_references
from app.vietnamese_nlp.unicode_norm import normalize_text


def _plan(terms: QueryTerms, df: dict[str, int], total: int = 5000) -> WordPlan:
    weights = {
        unit.tokens: math.log((total + 1) / (df.get(unit.text, 0) + 0.5)) + 0.1
        for unit in terms.units
    }
    return word_plan(terms, weights)


def test_vietnamese_old_to_new_tone_normalization_preserves_li() -> None:
    assert normalize_text("toà án thuỷ sản uỷ ban khoá học thoả thuận kì hạn") == (
        "tòa án thủy sản ủy ban khóa học thỏa thuận kỳ hạn"
    )
    assert normalize_text("hoà thuý lí") == "hòa thúy lí"


def test_legal_citation_parser_supports_reverse_and_forward_order() -> None:
    rev = parse_legal_references("Căn cứ điểm a khoản 2 Điều 15 của Luật số 47/2024/QH15")
    assert rev.is_unique_local_reference
    assert rev.references[0].article == "điều 15"
    assert rev.references[0].clause == "khoản 2"
    assert rev.references[0].point == "điểm a"

    clause_first = parse_legal_references("Theo khoản 3 Điều 12a Nghị định 63/2026/NĐ-CP")
    assert clause_first.is_unique_local_reference
    assert clause_first.references[0].article == "điều 12a"
    assert clause_first.references[0].clause == "khoản 3"
    assert clause_first.references[0].point is None


def test_semantic_high_cosine_and_approved_concept_are_not_demoted_to_weak() -> None:
    terms = analyze_terms("đuổi việc nhân sự")
    plan = _plan(terms, {"đuổi việc": 5, "việc nhân": 10, "nhân sự": 50})
    paraphrase = (
        "2. Người có thẩm quyền quyết định kỷ luật miễn nhiệm đối với cán bộ vi phạm."
    )

    # Without literal overlap, high-confidence semantic similarity promotes to related
    sem = assess(
        terms,
        plan,
        text=paraphrase,
        headings=["Điều 12. Kỷ luật miễn nhiệm"],
        title="Nghị định xử lý kỷ luật",
        ranks={"semantic": 1},
        semantic_similarity=0.81,
    )
    assert sem.tier == "related"
    assert sem.match == "semantic"

    # Low-confidence semantic noise stays weak
    noise = assess(
        terms,
        plan,
        text="Quy định chung về văn phòng phẩm.",
        headings=[],
        title="Thông tư",
        ranks={"semantic": 2},
        semantic_similarity=0.45,
    )
    assert noise.tier == "weak"

    # Approved concept dictionary match promotes to related even without query's literal words
    concept = assess(
        terms,
        plan,
        text=paraphrase,
        headings=[],
        title="Nghị định xử lý kỷ luật",
        ranks={"concept": 1},
        approved_concept=True,
    )
    assert concept.tier == "related"
    assert concept.match == "concept"


def test_embedding_text_includes_title_hierarchy_and_query_prefix() -> None:
    text = embedding_text(
        "Khoản 2 Điều 15",
        "Luật Bảo vệ bí mật nhà nước",
        "117/2025/QH15",
        "Thời hạn bảo vệ bí mật nhà nước độ Mật là 10 năm.",
        headings=["Chương II. Xác định bí mật", "Điều 15. Thời hạn bảo vệ"],
    )
    assert "117/2025/QH15" in text
    assert "Luật Bảo vệ bí mật nhà nước" in text
    assert "Chương II. Xác định bí mật" in text
    assert "Khoản 2 Điều 15" in text

    prefixed = format_query_for_embedding("thời hạn bảo vệ độ mật", "qwen3-embedding:0.6b")
    assert prefixed.startswith("Instruct:")
    assert prefixed.endswith("thời hạn bảo vệ độ mật")
    assert format_query_for_embedding("abc", "qwen3-embedding:0.6b", {"query_prefix": ""}) == "abc"


async def test_query_embedding_single_flight_and_lru_cache() -> None:
    embed_calls = 0

    class _SlowRuntime:
        async def embed(
            self, texts: list[str], *, principal_id: Any = None, profile_key: Any = None
        ) -> EmbeddingOutcome:
            nonlocal embed_calls
            embed_calls += 1
            await asyncio.sleep(0.05)
            return EmbeddingOutcome(
                vectors=[[0.1, 0.2, 0.3, 0.4]],
                profile_key="embed",
                model_id="qwen3-embedding:0.6b",
                revision="rev1",
            )

    class _IdxConn:
        async def fetchrow(self, sql: str, *args: Any) -> dict[str, Any]:
            return {
                "id": uuid4(),
                "model_id": "qwen3-embedding:0.6b",
                "model_revision": "rev1",
                "dimensions": 4,
                "profile_key": "embed",
                "node_count": 100,
                "completed_at": None,
            }

    class _IdxPool:
        @asynccontextmanager
        async def acquire(self) -> Any:
            yield _IdxConn()

    class _StubSearch:
        _pool = _IdxPool()

    comp = ComprehensiveSearch(
        _StubSearch(),  # type: ignore[arg-type]
        _SlowRuntime(),
        semantic_top_n=50,
        semantic_relative_threshold=0.8,
        rerank_top_n=10,
        rerank_batch_size=5,
        result_set_ttl_seconds=300,
        concept_min_terms=1,
    )
    uid = uuid4()
    results = await asyncio.gather(
        *(comp._query_vector_with_index("báo cáo định kỳ", uid) for _ in range(10))
    )
    assert embed_calls == 1
    assert all(vec == [0.1, 0.2, 0.3, 0.4] for _, vec, _ in results)

    # Subsequent call hits LRU cache directly
    _, vec2, note2 = await comp._query_vector_with_index("báo cáo định kỳ", uid)
    assert embed_calls == 1
    assert vec2 == [0.1, 0.2, 0.3, 0.4] and note2 is None


def test_embedding_text_respects_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVIDENCE_EMBED_TEXT_CHARS", "600")
    long_body = "Điều khoản kiểm thử " * 100
    txt = embedding_text("Điều 1", "Thông tư thử nghiệm", "01/2026/TT-BCA", long_body)
    assert len(txt) == 600
