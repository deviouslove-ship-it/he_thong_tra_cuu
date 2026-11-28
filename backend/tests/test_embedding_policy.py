"""Embedding policy and storage rules that need no database (G5)."""

from __future__ import annotations

import math

import pytest

from app.model_registry.profiles import OperatingMode
from app.model_registry.runtime import EndpointPolicy
from app.schemas import ModelParams
from app.storage.embeddings import EmbeddingIndexError, vector_type, vectors_valid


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
