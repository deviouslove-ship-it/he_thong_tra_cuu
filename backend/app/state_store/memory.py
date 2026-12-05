"""In-process RAM implementation of :class:`StateStore` (default for dev/UM690SE)."""

from __future__ import annotations

import asyncio
import math
import time
from collections import OrderedDict, deque


class MemoryStateStore:
    def __init__(self, *, max_keys: int = 8192) -> None:
        self._max_keys = max(64, int(max_keys))
        self._kv: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._windows: dict[str, deque[float]] = {}
        self._lock: asyncio.Lock | None = None

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def get_bytes(self, key: str) -> bytes | None:
        now = time.monotonic()
        async with self._get_lock():
            entry = self._kv.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if expires_at <= now:
                self._kv.pop(key, None)
                return None
            self._kv.move_to_end(key)
            return payload

    async def set_bytes(self, key: str, value: bytes, *, ttl_seconds: int) -> None:
        now = time.monotonic()
        expires_at = now + max(1, int(ttl_seconds))
        async with self._get_lock():
            if len(self._kv) >= self._max_keys:
                expired = [k for k, (exp, _) in self._kv.items() if exp <= now]
                for k in expired:
                    self._kv.pop(k, None)
                while len(self._kv) >= self._max_keys:
                    self._kv.popitem(last=False)
            self._kv[key] = (expires_at, value)
            self._kv.move_to_end(key)

    async def delete(self, key: str) -> None:
        async with self._get_lock():
            self._kv.pop(key, None)

    async def sliding_window_allow(
        self, key: str, *, limit: int, window_seconds: float
    ) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._get_lock():
            if len(self._windows) > 512:
                stale = [k for k, q in self._windows.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    self._windows.pop(k, None)
            bucket = self._windows.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                remaining = bucket[0] + window_seconds - now
                return False, max(1, int(math.ceil(remaining)))
            bucket.append(now)
            return True, 0

    async def sliding_window_refund(self, key: str) -> None:
        async with self._get_lock():
            bucket = self._windows.get(key)
            if bucket:
                bucket.pop()

    async def close(self) -> None:
        self._kv.clear()
        self._windows.clear()
