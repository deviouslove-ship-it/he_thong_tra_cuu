"""Ordered, idempotent migration runner for the single PostgreSQL database.

Every migration runs in its own transaction and is recorded in `schema_migrations`
with the SHA-256 of the SQL text. A changed file that was already applied is
rejected instead of silently re-applied.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import asyncpg

MIGRATIONS_DIR = Path(__file__).resolve().parent

# PostgreSQL extensions are database-level objects and only a superuser (or the
# database owner for trusted extensions) may create them.  A non-superuser install
# therefore needs a one-time bootstrap; the runner checks early and fails with a clear
# instruction instead of a cryptic privilege error inside migration 0001.
REQUIRED_EXTENSIONS = ("pgcrypto", "vector")
EXTENSION_BOOTSTRAP_HINT = (
    "DB_EXTENSIONS_REQUIRED: tài khoản DB hiện tại không thể tạo extension PostgreSQL. "
    "Hãy nhờ quản trị viên DB chạy một lần bằng tài khoản superuser: "
    "python scripts/bootstrap_extensions.py (hoặc CREATE EXTENSION pgcrypto; "
    "CREATE EXTENSION vector;). Sau đó chạy lại cài đặt với tài khoản ứng dụng."
)


async def ensure_required_extensions(connection: Any) -> list[str]:
    """Ensure pgcrypto/vector exist, or raise a clear actionable error."""

    rows = await connection.fetch(
        "SELECT extname FROM pg_extension WHERE extname = ANY($1::text[])",
        list(REQUIRED_EXTENSIONS),
    )
    present = {str(row["extname"]) for row in rows}
    missing = [name for name in REQUIRED_EXTENSIONS if name not in present]
    created: list[str] = []
    for name in missing:
        try:
            async with connection.transaction():
                await connection.execute(f'CREATE EXTENSION IF NOT EXISTS "{name}"')
            created.append(name)
        except asyncpg.InsufficientPrivilegeError as exc:
            raise RuntimeError(EXTENSION_BOOTSTRAP_HINT) from exc
        except asyncpg.DuplicateObjectError:
            # Another installer created it concurrently; the extension exists now.
            continue
    return created


def migration_files() -> list[Path]:
    return sorted(
        path for path in MIGRATIONS_DIR.glob("*.sql") if not path.name.endswith(".down.sql")
    )


async def apply_migrations(connection: Any) -> list[str]:
    """Apply pending migrations on an asyncpg connection; return the names applied."""
    async with connection.transaction():
        await connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended("
            "current_database() || ':' || current_schema() || ':schema_migrations', 0))"
        )
        await ensure_required_extensions(connection)
        return await _apply_locked(connection)


async def _apply_locked(connection: Any) -> list[str]:
    await connection.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
             name TEXT PRIMARY KEY,
             sha256 TEXT NOT NULL,
             applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"""
    )
    applied = {
        row["name"]: row["sha256"]
        for row in await connection.fetch("SELECT name, sha256 FROM schema_migrations")
    }
    done: list[str] = []
    for path in migration_files():
        sql = path.read_text(encoding="utf-8")
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        if path.name in applied:
            if applied[path.name] != digest:
                raise RuntimeError(f"MIGRATION_CHANGED_AFTER_APPLY:{path.name}")
            continue
        async with connection.transaction():
            await connection.execute(sql)
            await connection.execute(
                "INSERT INTO schema_migrations (name, sha256) VALUES ($1, $2)",
                path.name,
                digest,
            )
        done.append(path.name)
    return done
