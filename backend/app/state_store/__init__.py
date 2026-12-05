"""Factory for selecting In-Memory (dev/UM690SE) or RAM-only Redis/Valkey (1-2 server R760)."""

from __future__ import annotations

from .base import StateStore
from .memory import MemoryStateStore
from .redis_ram import RedisRamStateStore


def create_state_store(url: str | None = None, *, max_keys: int = 8192) -> StateStore:
    cleaned = (url or "").strip()
    if not cleaned:
        return MemoryStateStore(max_keys=max_keys)
    if cleaned.startswith(("redis://", "rediss://")):
        return RedisRamStateStore(cleaned)
    raise ValueError("EVIDENCE_STATE_STORE_URL must use redis:// or rediss://")


__all__ = [
    "MemoryStateStore",
    "RedisRamStateStore",
    "StateStore",
    "create_state_store",
]
