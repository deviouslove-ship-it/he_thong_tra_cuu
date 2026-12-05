"""Unit tests for Phase 3: StateStore (Q4), high session capacity, admission queue & PDF cache."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.capacity import operation_slot
from app.main import _PublicPdfCache
from app.memory.service import EphemeralMemoryService
from app.state_store import MemoryStateStore, create_state_store
from app.storage.search import SearchQueryError, SlidingWindowRateLimiter


async def test_memory_state_store_kv_and_shared_rate_limiter() -> None:
    store = create_state_store(None)
    assert isinstance(store, MemoryStateStore)
    await store.set_bytes("k1", b"payload", ttl_seconds=10)
    assert await store.get_bytes("k1") == b"payload"
    await store.delete("k1")
    assert await store.get_bytes("k1") is None

    # Two independent worker rate limiters sharing one StateStore enforce one global cap
    worker_a = SlidingWindowRateLimiter(limit=2, window_seconds=60.0, state_store=store)
    worker_b = SlidingWindowRateLimiter(limit=2, window_seconds=60.0, state_store=store)
    uid = uuid4()
    await worker_a.check(uid)
    await worker_b.check(uid)
    with pytest.raises(SearchQueryError) as exc_info:
        await worker_a.check(uid)
    assert exc_info.value.code == "RATE_LIMITED"
    assert exc_info.value.status_code == 429
    await store.close()


def test_ephemeral_memory_service_scales_past_old_64_session_cap() -> None:
    svc = EphemeralMemoryService(ttl_seconds=1800, max_sessions=500)
    for i in range(200):
        svc.create_session(f"user-{i}")
    assert len(svc._sessions) == 200


async def test_operation_slot_queues_and_emits_retry_after_header() -> None:
    slots = asyncio.Semaphore(1)
    await slots.acquire()
    try:
        with pytest.raises(HTTPException) as exc_info:
            async with operation_slot(
                slots, "QUERY_BUSY", wait_seconds=0.05, retry_after_seconds=3
            ):
                pass
        assert exc_info.value.status_code == 429
        assert exc_info.value.headers is not None
        assert exc_info.value.headers.get("Retry-After") == "3"
    finally:
        slots.release()


def test_public_pdf_cache_evicts_by_byte_budget() -> None:
    cache = _PublicPdfCache(max_bytes=1024, ttl_seconds=60.0)
    cache.put("doc1", b"a" * 400)
    cache.put("doc2", b"b" * 400)
    assert cache.get("doc1") == b"a" * 400
    cache.put("doc3", b"c" * 400)  # Evicts LRU doc2
    assert cache.get("doc2") is None
    assert cache.get("doc3") == b"c" * 400
