"""Create the PostgreSQL extensions required by the migrations.

Run this once with a superuser (or database owner) account before installing the
application with a normal application role:

    $env:DATABASE_URL = "postgresql://postgres:...@127.0.0.1:5432/evidence"
    python scripts/bootstrap_extensions.py

The application role only needs the normal DML/DDL rights after this step; the
migration runner then works without superuser because CREATE EXTENSION IF NOT EXISTS
is a no-op for an existing extension.
"""

from __future__ import annotations

import asyncio
import os
import sys

import asyncpg


async def main() -> int:
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("EVIDENCE_DATABASE_URL")
    if not dsn:
        print("DATABASE_URL or EVIDENCE_DATABASE_URL is required", file=sys.stderr)
        return 2
    connection = await asyncpg.connect(dsn)
    try:
        for extension in ("pgcrypto", "vector"):
            await connection.execute(f'CREATE EXTENSION IF NOT EXISTS "{extension}"')
            print(f"CREATE EXTENSION IF NOT EXISTS {extension}: OK")
        print("PostgreSQL extensions are ready.")
    finally:
        await connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
