"""PostgreSQL pool factory."""

from __future__ import annotations

from typing import Any


async def create_pool(
    database_url: str,
    *,
    min_size: int = 2,
    max_size: int = 16,
    command_timeout: float = 30,
    application_name: str = "vietnamese-evidence-agent",
) -> Any:
    try:
        import asyncpg
    except ImportError as exc:  # pragma: no cover - deployment dependency
        raise RuntimeError("POSTGRES_RUNTIME_NOT_CONFIGURED") from exc
    bounded_min = max(1, int(min_size))
    bounded_max = max(bounded_min, int(max_size))
    return await asyncpg.create_pool(
        dsn=database_url,
        min_size=bounded_min,
        max_size=bounded_max,
        command_timeout=command_timeout,
        server_settings={"application_name": application_name},
    )
