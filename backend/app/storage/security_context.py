"""Transaction-local PostgreSQL security context helpers for RLS and ACL views."""

from __future__ import annotations

from typing import Any
from uuid import UUID


async def set_user_security_context(
    connection: Any,
    principal_id: UUID | str,
    *,
    clearance_rank: int | None = None,
) -> None:
    """Bind current transaction to a user principal and standard user RLS scope."""
    await connection.execute(
        "SELECT set_config('app.user_id', $1, true)", str(principal_id)
    )
    await connection.execute(
        "SELECT set_config('app.rls_scope', 'user', true)"
    )
    await connection.execute(
        "SELECT set_config('app.clearance_rank', $1, true)",
        "" if clearance_rank is None else str(int(clearance_rank)),
    )


async def set_staff_security_context(
    connection: Any,
    principal_id: UUID | str,
    *,
    clearance_rank: int | None = None,
) -> None:
    """Bind current transaction to an admin/curator/reviewer staff principal."""
    await connection.execute(
        "SELECT set_config('app.user_id', $1, true)", str(principal_id)
    )
    await connection.execute(
        "SELECT set_config('app.rls_scope', 'admin_staff', true)"
    )
    await connection.execute(
        "SELECT set_config('app.clearance_rank', $1, true)",
        "" if clearance_rank is None else str(int(clearance_rank)),
    )


async def set_system_security_context(connection: Any) -> None:
    """Bind current transaction to background/system worker RLS scope."""
    await connection.execute("SELECT set_config('app.user_id', '', true)")
    await connection.execute("SELECT set_config('app.rls_scope', 'system', true)")
    await connection.execute("SELECT set_config('app.clearance_rank', '', true)")
