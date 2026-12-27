"""Unit tests for Phase 1: httpx pooling, group-commit audit (Q1) and resolve_token (Q5)."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest

from app.audit import _verify_rows
from app.audit_batch import AuditBatchWriter, AuditUnavailableError
from app.auth_acl.service import resolve_token
from app.model_registry.adapters.openai_compatible import OpenAICompatibleAdapter
from app.model_registry.profiles import ModelProfile, PrivacyZone


class _FakeAuditConn:
    def __init__(self, rows: list[dict[str, Any]], *, fail: bool = False) -> None:
        self._rows = rows
        self._fail = fail
        self.lock_calls = 0

    @asynccontextmanager
    async def transaction(self) -> Any:
        yield

    async def execute(self, sql: str, *args: Any) -> str:
        if "pg_advisory_xact_lock" in sql:
            self.lock_calls += 1
        return "OK"

    async def fetchval(self, sql: str, *args: Any) -> Any:
        if self._fail:
            raise RuntimeError("DB_DOWN")
        if "audit_events" in sql:
            return self._rows[-1]["event_hash"] if self._rows else None
        return None

    async def fetchrow(self, sql: str, *args: Any) -> dict[str, Any]:
        return {"now": datetime(2026, 12, 5, 1, 0, 0, tzinfo=UTC)}

    async def executemany(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        if self._fail:
            raise RuntimeError("DB_DOWN")
        for row in rows:
            principal_id, action, target_type, target_id, meta, prev, digest, occurred = row
            self._rows.append(
                {
                    "principal_id": principal_id,
                    "action": action,
                    "target_type": target_type,
                    "target_id": target_id,
                    "metadata": meta,
                    "previous_hash": prev,
                    "event_hash": digest,
                    "occurred_at": occurred,
                }
            )


class _FakePool:
    def __init__(self, *, fail: bool = False) -> None:
        self.rows: list[dict[str, Any]] = []
        self.fail = fail
        self.lock_calls = 0

    @asynccontextmanager
    async def acquire(self) -> Any:
        conn = _FakeAuditConn(self.rows, fail=self.fail)
        try:
            yield conn
        finally:
            self.lock_calls += conn.lock_calls


async def test_audit_batch_writer_coalesces_and_preserves_hash_chain() -> None:
    pool = _FakePool()
    writer = AuditBatchWriter(pool, batch_size=50, flush_interval_ms=15)
    writer.start()
    try:
        uid = uuid4()
        await asyncio.gather(
            *(
                writer.enqueue(
                    principal_id=uid,
                    action="search.query",
                    target_type="search",
                    target_id=str(i),
                    metadata={"seq": i, "max_classification_rank": 1},
                    durable=True,
                )
                for i in range(25)
            )
        )
    finally:
        await writer.stop()

    assert len(pool.rows) == 25
    assert pool.lock_calls < 25  # Coalesced into far fewer locks than events
    verified = _verify_rows(pool.rows, 100)
    assert verified["valid"] is True
    assert verified["checked"] == 25


async def test_audit_batch_writer_fail_closed_for_durable_and_tolerant_for_non_durable() -> None:
    pool = _FakePool(fail=True)
    writer = AuditBatchWriter(pool, batch_size=10, flush_interval_ms=5)
    writer.start()
    try:
        with pytest.raises(AuditUnavailableError):
            await writer.enqueue(
                principal_id=uuid4(),
                action="search.query",
                target_type="search",
                metadata={"max_classification_rank": 2},
                durable=True,
            )
        # Non-durable (regular rank=0) logs & increments counter without raising
        await writer.enqueue(
            principal_id=uuid4(),
            action="search.query",
            target_type="search",
            metadata={"max_classification_rank": 0},
            durable=False,
        )
        assert writer.dropped_non_durable == 1
    finally:
        await writer.stop()


async def test_openai_adapter_reuses_shared_http_client() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 1},
            },
        )

    transport = httpx.MockTransport(handler)
    profile = ModelProfile(
        profile_id="local-test",
        adapter="openai_compatible",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="qwen3.5:4b",
        capabilities=frozenset({"answer"}),
        privacy_zone=PrivacyZone.INTERNAL,
        revision="rev1",
        provider_approved=True,
        health="ready",
    )
    async with httpx.AsyncClient(transport=transport) as shared:
        adapter = OpenAICompatibleAdapter(timeout_seconds=5.0, http_client=shared)
        assert await adapter.generate([{"role": "user", "content": "hi"}], profile) == "ok"
        assert await adapter.generate([{"role": "user", "content": "hi2"}], profile) == "ok"
        assert not shared.is_closed
    assert calls == 2


async def test_resolve_token_single_read_and_throttles_last_activity_update() -> None:
    now = datetime.now(UTC)
    uid = uuid4()
    executed: list[str] = []

    class _AuthConn:
        def __init__(self, last_activity: datetime) -> None:
            self._last = last_activity

        async def fetchrow(self, sql: str, *args: Any) -> dict[str, Any]:
            executed.append("SELECT")
            return {
                "id": uid,
                "username": "secret_user",
                "display_name": "Secret",
                "must_change_password": False,
                "clearance_rank": 2,
                "clearance_expires_at": None,
                "all_categories": True,
                "token_hash": args[0],
                "expires_at": now + timedelta(hours=2),
                "last_activity_at": self._last,
                "clearance_rank_snapshot": 2,
                "roles": ["USER"],
            }

        async def execute(self, sql: str, *args: Any) -> str:
            executed.append(sql.split()[0])
            return "UPDATE 1"

    class _AuthPool:
        def __init__(self, last_activity: datetime) -> None:
            self._last = last_activity

        @asynccontextmanager
        async def acquire(self) -> Any:
            yield _AuthConn(self._last)

    # Recent activity (5s ago < 30s throttle) -> only 1 SELECT, no UPDATE
    user = await resolve_token(
        _AuthPool(now - timedelta(seconds=5)), "tok", secret_idle_timeout_seconds=900
    )
    assert user is not None and user.roles == frozenset({"USER"})
    assert executed == ["SELECT"]

    # Older activity (45s ago >= 30s throttle) -> 1 SELECT + 1 UPDATE
    executed.clear()
    user2 = await resolve_token(
        _AuthPool(now - timedelta(seconds=45)), "tok", secret_idle_timeout_seconds=900
    )
    assert user2 is not None
    assert executed == ["SELECT", "UPDATE"]
    assert json.dumps(list(user2.roles)) == '["USER"]'


@pytest.mark.parametrize("queued_wait", [None, 0.01])
async def test_audit_batch_writer_wait_timeout_persists_without_drop_count(
    queued_wait: float | None,
) -> None:
    pool = _FakePool(fail=False)
    writer = AuditBatchWriter(pool, batch_size=50, flush_interval_ms=120)
    writer.start()
    try:
        await asyncio.gather(
            *[
                writer.enqueue(
                    principal_id=uuid4(),
                    action="search.comprehensive",
                    target_type="search",
                    metadata={"idx": idx},
                    durable=False,
                    timeout_seconds=0.01 if queued_wait is None else 1.0,
                    queued_wait_seconds=queued_wait,
                )
                for idx in range(5)
            ]
        )
        assert writer.wait_timed_out_non_durable == 5
        assert writer.dropped_non_durable == 0
    finally:
        await writer.stop()

    assert len(pool.rows) == 5
    assert writer.flushed_events == 5


async def test_short_queue_wait_never_applies_to_classified_or_direct_writes() -> None:
    pool = _FakePool()
    writer = AuditBatchWriter(pool, flush_interval_ms=40)
    await writer.enqueue(
        principal_id=uuid4(), action="search.comprehensive", target_type="search",
        queued_wait_seconds=0,
    )
    assert len(pool.rows) == 1
    writer.start()
    try:
        await writer.enqueue(
            principal_id=uuid4(), action="search.comprehensive", target_type="search",
            durable=True, queued_wait_seconds=0,
        )
        assert len(pool.rows) == 2
        assert writer.wait_timed_out_non_durable == 0
    finally:
        await writer.stop()


async def test_sliding_window_rate_limiter_refund_restores_quota_on_busy() -> None:
    from app.state_store.memory import MemoryStateStore
    from app.storage.search import SearchQueryError, SlidingWindowRateLimiter

    uid = uuid4()
    store = MemoryStateStore()
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60.0, state_store=store)
    await limiter.check(uid)
    await limiter.check(uid)
    # Simulate a SEARCH_BUSY rejection refunding one hit
    await limiter.refund(uid)
    await limiter.check(uid)
    with pytest.raises(SearchQueryError) as exc_info:
        await limiter.check(uid)
    assert exc_info.value.code == "RATE_LIMITED"
    await store.close()
