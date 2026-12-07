"""Embedding policy and storage rules that need no database (G5)."""

from __future__ import annotations

import math

import pytest

from app.model_registry.profiles import OperatingMode
from app.model_registry.runtime import EmbeddingOutcome, EndpointPolicy
from app.schemas import ModelParams
from app.storage.embedding_jobs import EmbeddingWorker
from app.storage.embeddings import EmbeddingIndexError, node_text, vector_type, vectors_valid


def test_vector_storage_follows_model_size() -> None:
    assert vector_type(1) == vector_type(2000) == "vector"
    assert vector_type(2001) == vector_type(4000) == "halfvec"
    for size in (0, 4001):
        with pytest.raises(EmbeddingIndexError):
            vector_type(size)


def test_vectors_must_be_finite_sized_and_non_zero() -> None:
    assert vectors_valid([[0.1, 0.2], [0.3, -0.4]], 2)
    assert not vectors_valid([[0.1, 0.2, 0.3]], 2)
    assert not vectors_valid([[0.0, 0.0]], 2)
    assert not vectors_valid([[math.nan, 1.0]], 2)


def test_requested_dimensions_are_stored_for_the_adapter() -> None:
    assert ModelParams(embedding_dimensions=256).to_stored() == {"dimensions": 256}
    assert ModelParams().to_stored() == {}


def test_local_embedding_policy_enforces_loopback_or_allowlisted_lan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS", "http://10.0.0.5:11434/v1/")
    policy = EndpointPolicy.from_env()
    assert policy.allows_endpoint("http://127.0.0.1:11434/v1", OperatingMode.LOCAL)
    assert policy.allows_endpoint("http://10.0.0.5:11434/v1", OperatingMode.LOCAL)
    assert not policy.allows_endpoint("http://10.0.0.6:11434/v1", OperatingMode.LOCAL)
    assert not policy.allows_endpoint("https://api.example.test/v1", OperatingMode.LOCAL)


@pytest.mark.asyncio
async def test_sample_check_joins_parent_headings_to_match_batch_embedding() -> None:
    captured_sql: list[str] = []
    embedded_texts: list[str] = []
    sample_row = {
        "vector": "[1,0]",
        "citation_label": "Khoản 1 Điều 2",
        "label_original": "1. Trách nhiệm phối hợp",
        "text_original": "Các đơn vị tổ chức thực hiện đúng tiến độ.",
        "title": "Quy định phối hợp",
        "document_number": "10/2026/TT-BCA",
        "parent1": "Điều 2. Tổ chức thực hiện",
        "parent2": "Chương I. Quy định chung",
        "parent3": None,
    }

    class _Tx:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *_args: object) -> None:
            return None

    class _Conn:
        def transaction(self) -> _Tx:
            return _Tx()

        async def execute(self, *_args: object) -> None:
            return None

        async def fetchrow(self, sql: str, *_args: object) -> dict[str, object]:
            captured_sql.append(sql)
            return sample_row

    class _Acquire:
        async def __aenter__(self) -> _Conn:
            return _Conn()

        async def __aexit__(self, *_args: object) -> None:
            return None

    class _Pool:
        def acquire(self) -> _Acquire:
            return _Acquire()

    class _Runtime:
        async def embed(
            self, texts: list[str], *, profile_key: str, purpose: str,
        ) -> EmbeddingOutcome:
            assert profile_key == "local-embed"
            assert purpose == "index"
            embedded_texts.extend(texts)
            return EmbeddingOutcome(
                vectors=[[1.0, 0.0]],
                model_id="qwen3-embedding:0.6b",
            )

    worker = EmbeddingWorker(_Pool(), _Runtime())
    err = await worker._sample_check(
        {"profile_key": "local-embed"},
        {"id": "idx-1", "model_id": "qwen3-embedding:0.6b"},
        2,
    )
    assert err is None
    assert len(captured_sql) == 1
    assert "parent1" in captured_sql[0]
    assert "parent2" in captured_sql[0]
    assert "parent3" in captured_sql[0]
    assert embedded_texts == [node_text(sample_row)]
    assert "Điều 2. Tổ chức thực hiện" in embedded_texts[0]
    assert "Chương I. Quy định chung" in embedded_texts[0]
