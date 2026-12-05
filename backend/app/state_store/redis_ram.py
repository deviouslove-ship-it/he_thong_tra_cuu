"""RAM-only Valkey/Memurai/Redis implementation of :class:`StateStore` for multi-server scale.

Requires the optional ``redis`` package only when ``EVIDENCE_STATE_STORE_URL`` is set.
Operators must configure the server with ``save ""`` and ``appendonly no`` so ephemeral
search/session data stays strictly in volatile RAM.
"""

from __future__ import annotations

import math
import time
from typing import Any
from uuid import uuid4

_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff = now - window
redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = redis.call('ZCARD', key)
if count >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry = 1
  if oldest[2] then
    retry = math.max(1, math.ceil(tonumber(oldest[2]) + window - now))
  end
  return {0, retry}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, math.ceil(window * 1000) + 1000)
return {1, 0}
"""


class RedisRamStateStore:
    def __init__(self, url: str, *, key_prefix: str = "evrag:") -> None:
        try:
            import redis.asyncio as aioredis  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional production dep
            raise RuntimeError(
                "STATE_STORE_REDIS_NOT_INSTALLED: install 'redis>=5' to use "
                "EVIDENCE_STATE_STORE_URL"
            ) from exc
        self._prefix = key_prefix
        self._client: Any = aioredis.from_url(
            url,
            decode_responses=False,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
            max_connections=64,
        )
        self._script: Any = self._client.register_script(_SLIDING_WINDOW_LUA)

    def _k(self, key: str) -> str:
        return f"{self._prefix}{key}"

    async def get_bytes(self, key: str) -> bytes | None:
        raw = await self._client.get(self._k(key))
        return bytes(raw) if raw is not None else None

    async def set_bytes(self, key: str, value: bytes, *, ttl_seconds: int) -> None:
        await self._client.set(self._k(key), value, ex=max(1, int(ttl_seconds)))

    async def delete(self, key: str) -> None:
        await self._client.delete(self._k(key))

    async def sliding_window_allow(
        self, key: str, *, limit: int, window_seconds: float
    ) -> tuple[bool, int]:
        now = time.time()
        res = await self._script(
            keys=[self._k(f"rl:{key}")],
            args=[f"{now:.6f}", f"{window_seconds:.6f}", str(limit), uuid4().hex],
        )
        allowed = bool(int(res[0]))
        retry_after = max(0, int(math.ceil(float(res[1]))))
        return allowed, retry_after

    async def sliding_window_refund(self, key: str) -> None:
        await self._client.zremrangebyrank(self._k(f"rl:{key}"), -1, -1)

    async def close(self) -> None:
        await self._client.aclose()
