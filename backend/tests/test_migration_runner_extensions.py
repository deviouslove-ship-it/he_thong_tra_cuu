"""L05: a non-superuser install gets a clear bootstrap hint, not a raw privilege error."""

from __future__ import annotations

import asyncio

import asyncpg
import pytest

from app.migrations.runner import ensure_required_extensions


class _Transaction:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *_exc: object) -> bool:
        return False


class _MissingExtensionConnection:
    async def fetch(self, *_args: object, **_kwargs: object) -> list[dict[str, str]]:
        return []

    def transaction(self) -> _Transaction:
        return _Transaction()

    async def execute(self, _sql: str) -> str:
        raise asyncpg.InsufficientPrivilegeError("permission denied to create extension")


def test_missing_extensions_raise_actionable_bootstrap_hint() -> None:
    with pytest.raises(RuntimeError, match="DB_EXTENSIONS_REQUIRED"):
        asyncio.run(ensure_required_extensions(_MissingExtensionConnection()))
