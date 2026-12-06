"""Role guards shared by the Admin Portal routers and database access helper."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Request, status

from ...audit import append_audit
from ...audit_batch import AuditUnavailableError
from ...auth_acl.policy import Permission, Principal, require_permission
from .dependencies import get_principal
from .errors import api_error


def _guard(permission: Permission, code: str) -> Any:
    def dependency(principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
        try:
            require_permission(principal, permission)
        except PermissionError as exc:
            raise api_error(status.HTTP_403_FORBIDDEN, code) from exc
        return principal

    return dependency


require_admin = _guard(Permission.ADMIN, "ADMIN_REQUIRED")
require_curator = _guard(Permission.CURATE, "CURATOR_REQUIRED")
require_reviewer = _guard(Permission.REVIEW, "REVIEWER_REQUIRED")
require_auditor = _guard(Permission.AUDIT, "AUDITOR_REQUIRED")


def require_document_reviewer(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not principal.has(Permission.CURATE) and not principal.has(Permission.REVIEW):
        raise api_error(status.HTTP_403_FORBIDDEN, "CURATOR_OR_REVIEWER_REQUIRED")
    return principal


def database_pool(request: Request) -> Any:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_NOT_CONFIGURED")
    return pool


def _parse_principal_uuid(raw_id: str) -> UUID | None:
    try:
        return UUID(raw_id)
    except ValueError:
        return None


async def record_security_audit(
    app_state: Any,
    principal: Principal,
    action: str,
    target_type: str,
    target_id: str | None,
    metadata: dict[str, Any] | None = None,
    *,
    durable: bool = True,
    timeout_seconds: float = 5.0,
) -> None:
    """Record a hash-chained security/access audit event via shared writer or pool.

    When ``durable=True`` (mandatory for classified access ``rank >= 1`` and security
    audit gates), any queue/DB failure raises HTTP 503 ``AUDIT_UNAVAILABLE`` fail-closed.
    """
    principal_uuid = _parse_principal_uuid(principal.id)
    writer = getattr(app_state, "audit_writer", None)
    if writer is not None:
        try:
            await writer.enqueue(
                principal_id=principal_uuid,
                action=action,
                target_type=target_type,
                target_id=target_id,
                metadata=metadata,
                durable=durable,
                timeout_seconds=timeout_seconds,
            )
        except AuditUnavailableError as exc:
            if durable:
                raise api_error(
                    status.HTTP_503_SERVICE_UNAVAILABLE, "AUDIT_UNAVAILABLE"
                ) from exc
        return

    pool = getattr(app_state, "db_pool", None)
    if pool is None or not hasattr(pool, "acquire"):
        return
    try:
        async with pool.acquire() as conn:
            if hasattr(conn, "transaction"):
                async with conn.transaction():
                    await append_audit(
                        conn,
                        principal_id=principal_uuid,
                        action=action,
                        target_type=target_type,
                        target_id=target_id,
                        metadata=metadata,
                    )
            else:
                await append_audit(
                    conn,
                    principal_id=principal_uuid,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    metadata=metadata,
                )
    except Exception as exc:
        if durable:
            raise api_error(
                status.HTTP_503_SERVICE_UNAVAILABLE, "AUDIT_UNAVAILABLE"
            ) from exc
