"""Admission control: reject overload instead of queuing unlimited CPU work."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from .errors import api_error


@asynccontextmanager
async def operation_slot(
    slots: asyncio.Semaphore,
    error_code: str,
    *,
    wait_seconds: float = 3.0,
    retry_after_seconds: int = 2,
) -> AsyncIterator[None]:
    try:
        await asyncio.wait_for(slots.acquire(), timeout=max(0.05, float(wait_seconds)))
    except TimeoutError as exc:
        raise api_error(
            429,
            error_code,
            details={"retry_after_seconds": max(1, int(retry_after_seconds))},
            headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
        ) from exc
    try:
        yield
    finally:
        slots.release()
