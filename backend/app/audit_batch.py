"""Group-commit hash-chained audit writer.

Coalesces concurrent read/access audit events into one PostgreSQL advisory-lock
transaction while preserving strict SHA-256 chain integrity and fail-closed
durability for classified (rank >= 1) access events.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from .audit import append_audit_batch

_LOG = logging.getLogger(__name__)


class AuditUnavailableError(RuntimeError):
    """Raised when a durable (fail-closed) audit event could not be persisted."""


@dataclass
class _AuditItem:
    entry: dict[str, Any]
    future: asyncio.Future[None]


class AuditBatchWriter:
    """Single-writer group-commit queue for hash-chained audit events."""

    def __init__(
        self,
        pool: Any,
        *,
        batch_size: int = 100,
        flush_interval_ms: int = 10,
        max_queue_size: int = 4096,
    ) -> None:
        self._pool = pool
        self._batch_size = max(1, int(batch_size))
        self._flush_seconds = max(0.001, float(flush_interval_ms) / 1000.0)
        self._max_queue_size = max(16, int(max_queue_size))
        self._queue: asyncio.Queue[_AuditItem | None] | None = None
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self.dropped_non_durable = 0
        self.wait_timed_out_non_durable = 0
        self.flushed_events = 0
        self.flushed_batches = 0

    def start(self) -> None:
        if self._running:
            return
        self._queue = asyncio.Queue(maxsize=self._max_queue_size)
        self._running = True
        self._task = asyncio.create_task(self._run_loop(), name="audit-batch-writer")

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._queue is not None:
            with suppress(asyncio.QueueFull):
                await asyncio.wait_for(self._queue.put(None), timeout=2.0)
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10.0)
            except TimeoutError:
                self._task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._task
            self._task = None
        self._queue = None

    async def enqueue(
        self,
        *,
        principal_id: UUID | None,
        action: str,
        target_type: str,
        target_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        durable: bool = False,
        timeout_seconds: float | None = None,
        queued_wait_seconds: float | None = None,
    ) -> None:
        """Queue one audit event and await commit confirmation.

        When ``durable=True`` (required for classified document access), any
        queue overflow, timeout, or database error raises
        :class:`AuditUnavailableError` so the caller fails closed.
        """
        entry = {
            "principal_id": principal_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "metadata": metadata or {},
        }
        wait = timeout_seconds if timeout_seconds is not None else (5.0 if durable else 0.5)
        if not self._running or self._queue is None:
            await self._direct_write(entry, durable=durable, timeout_seconds=wait)
            return

        loop = asyncio.get_running_loop()
        future: asyncio.Future[None] = loop.create_future()
        item = _AuditItem(entry=entry, future=future)
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull as exc:
            if durable:
                raise AuditUnavailableError("AUDIT_QUEUE_FULL") from exc
            self.dropped_non_durable += 1
            _LOG.warning("non-durable audit event dropped: queue full")
            return

        # Only a successfully queued, best-effort event can finish in the
        # background. Direct writes and fail-closed events keep their full wait.
        if not durable and queued_wait_seconds is not None:
            wait = min(wait, queued_wait_seconds)
        try:
            await asyncio.wait_for(asyncio.shield(future), timeout=wait)
        except TimeoutError as exc:
            if durable:
                raise AuditUnavailableError("AUDIT_TIMEOUT") from exc
            # Item is already enqueued; background _run_loop() still flushes it to DB.
            # Track caller wait timeouts separately from actual drops (QueueFull/write error).
            self.wait_timed_out_non_durable += 1
            # The writer logs a later database failure. Consume the exception
            # here as well because the caller is no longer awaiting the future.
            future.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            _LOG.warning(
                "non-durable audit event wait timed out; event remains queued for background flush"
            )
        except Exception as exc:
            if durable:
                raise AuditUnavailableError("AUDIT_WRITE_FAILED") from exc
            self.dropped_non_durable += 1
            _LOG.warning("non-durable audit event failed", exc_info=True)

    async def _direct_write(
        self, entry: dict[str, Any], *, durable: bool, timeout_seconds: float
    ) -> None:
        try:
            async with asyncio.timeout(timeout_seconds), self._pool.acquire() as conn:
                if hasattr(conn, "transaction"):
                    async with conn.transaction():
                        await append_audit_batch(conn, [entry])
                else:
                    await append_audit_batch(conn, [entry])
            self.flushed_events += 1
            self.flushed_batches += 1
        except Exception as exc:
            if durable:
                raise AuditUnavailableError("AUDIT_WRITE_FAILED") from exc
            self.dropped_non_durable += 1
            _LOG.warning("non-durable direct audit write failed", exc_info=True)

    async def _run_loop(self) -> None:
        assert self._queue is not None
        queue = self._queue
        stopping = False
        while not stopping:
            first = await queue.get()
            if first is None:
                break
            batch: list[_AuditItem] = [first]
            deadline = asyncio.get_running_loop().time() + self._flush_seconds
            while len(batch) < self._batch_size:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    nxt = await asyncio.wait_for(queue.get(), timeout=remaining)
                except TimeoutError:
                    break
                if nxt is None:
                    stopping = True
                    break
                batch.append(nxt)
            await self._flush_batch(batch)

        # Drain any remaining items queued before shutdown sentinel.
        tail: list[_AuditItem] = []
        while True:
            try:
                nxt = queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            if nxt is not None:
                tail.append(nxt)
        for start in range(0, len(tail), self._batch_size):
            await self._flush_batch(tail[start : start + self._batch_size])

    async def _flush_batch(self, batch: list[_AuditItem]) -> None:
        if not batch:
            return
        entries = [item.entry for item in batch]
        try:
            async with self._pool.acquire() as conn:
                if hasattr(conn, "transaction"):
                    async with conn.transaction():
                        await append_audit_batch(conn, entries)
                else:
                    await append_audit_batch(conn, entries)
            self.flushed_events += len(batch)
            self.flushed_batches += 1
            for item in batch:
                if not item.future.done():
                    item.future.set_result(None)
        except Exception as exc:
            _LOG.warning("audit batch flush failed (%d events)", len(batch), exc_info=True)
            for item in batch:
                if not item.future.done():
                    item.future.set_exception(exc)
