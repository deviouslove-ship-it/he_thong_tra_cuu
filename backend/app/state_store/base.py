"""Shared RAM-only ephemeral state store interface (Q4).

Supports two deployment profiles behind one contract:
- Local/dev (UM690SE, portable): ``MemoryStateStore`` (zero external services).
- Multi-worker / 2-server R760 production: ``RedisRamStateStore`` backed by a
  persistence-disabled Valkey/Memurai/Redis instance (``save ""``, ``appendonly no``)
  so ephemeral session/search state never touches disk while staying shared across
  all API workers and servers.
"""

from __future__ import annotations

from typing import Protocol


class StateStore(Protocol):
    """Ephemeral TTL key-value + sliding-window rate-limit store (RAM-only)."""

    async def get_bytes(self, key: str) -> bytes | None: ...

    async def set_bytes(self, key: str, value: bytes, *, ttl_seconds: int) -> None: ...

    async def delete(self, key: str) -> None: ...

    async def sliding_window_allow(
        self, key: str, *, limit: int, window_seconds: float
    ) -> tuple[bool, int]:
        """Atomically record a hit if under ``limit``; return ``(allowed, retry_after_s)``."""
        ...

    async def sliding_window_refund(self, key: str) -> None:
        """Undo the most recent hit (e.g. when a request is rejected by concurrency slots)."""
        ...

    async def close(self) -> None: ...
