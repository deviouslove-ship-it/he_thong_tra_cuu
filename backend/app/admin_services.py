"""Admin Portal persistence services for categories, users, ACL, model registry and audit."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

import asyncpg

from .audit import append_audit, verify_audit_chain
from .auth_acl.passwords import hash_password, password_policy_error
from .auth_acl.policy import level_of, normalize_classification, normalize_roles
from .model_registry.profiles import ModelProfile, OperatingMode, PrivacyZone
from .model_registry.runtime import EndpointPolicy, RegistryRuntimeError, validate_profile
from .model_registry.stages import ACTIVE_STAGES, STAGES, StagePolicy
from .storage.security_context import set_system_security_context, set_user_security_context

_VALID_ROLES = frozenset({"USER", "CURATOR", "REVIEWER", "SYS_ADMIN", "AUDITOR"})
# Vietnam (Asia/Saigon) is UTC+7 year-round; a fixed offset needs no tz database.
_VN_TZ = timezone(timedelta(hours=7))
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


class AdminServiceError(Exception):
    def __init__(
        self, code: str, status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        # L38: redacted context such as document_count for CATEGORY_IN_USE.
        self.details = details or {}


async def list_authorized_categories(pool: Any, *, principal_id: UUID) -> list[dict[str, Any]]:
    async with pool.acquire() as connection, connection.transaction():
        await set_user_security_context(connection, principal_id)
        rows = await connection.fetch(
            """SELECT c.id, c.code, c.name
               FROM categories c
               JOIN authorized_categories ac ON ac.category_id = c.id
               WHERE c.deleted_at IS NULL
               ORDER BY c.name ASC, c.code ASC"""
        )
    return [
        {
            "id": str(row["id"]),
            "code": row["code"],
            "name": row["name"],
        }
        for row in rows
    ]


async def list_all_categories(
    pool: Any, *, include_deleted: bool = False
) -> list[dict[str, Any]]:
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """SELECT c.id, c.code, c.name, c.created_at, c.deleted_at,
                      (SELECT count(*) FROM document_categories dc WHERE dc.category_id = c.id)
                        AS document_count
               FROM categories c
               WHERE $1::boolean OR c.deleted_at IS NULL
               ORDER BY c.name ASC, c.code ASC""",
            include_deleted,
        )
    return [
        {
            "id": str(row["id"]),
            "code": row["code"],
            "name": row["name"],
            "document_count": int(row["document_count"] or 0),
            "created_at": row["created_at"].isoformat(),
            "deleted": row["deleted_at"] is not None,
            "deleted_at": (
                row["deleted_at"].isoformat() if row["deleted_at"] else None
            ),
        }
        for row in rows
    ]


async def create_category(
    pool: Any,
    *,
    actor_id: UUID,
    code: str,
    name: str,
) -> dict[str, Any]:
    clean_code = code.strip().upper()
    clean_name = name.strip()
    if not clean_code or not clean_name:
        raise AdminServiceError("INVALID_REQUEST", 422)
    try:
        async with pool.acquire() as connection, connection.transaction():
            row = await connection.fetchrow(
                """INSERT INTO categories (code, name, deleted_at)
                   VALUES ($1, $2, NULL)
                   RETURNING id, code, name, created_at""",
                clean_code,
                clean_name,
            )
            doc_count = await connection.fetchval(
                "SELECT count(*) FROM document_categories WHERE category_id = $1",
                row["id"],
            )
            await append_audit(
                connection,
                principal_id=actor_id,
                action="admin.create_category",
                target_type="category",
                target_id=str(row["id"]),
                metadata={"code": clean_code},
            )
    except asyncpg.UniqueViolationError as exc:
        raise AdminServiceError("DUPLICATE_RESOURCE", 409) from exc
    return {
        "id": str(row["id"]),
        "code": row["code"],
        "name": row["name"],
        "document_count": int(doc_count or 0),
        "created_at": row["created_at"].isoformat(),
    }


async def delete_category(
    pool: Any,
    *,
    actor_id: UUID,
    category_id: UUID,
) -> dict[str, Any]:
    async with pool.acquire() as connection, connection.transaction():
        document_count = int(
            await connection.fetchval(
                "SELECT count(*) FROM document_categories WHERE category_id = $1",
                category_id,
            )
            or 0
        )
        if document_count > 0:
            raise AdminServiceError(
                "CATEGORY_IN_USE", 409, details={"document_count": document_count}
            )
        row = await connection.fetchrow(
            """UPDATE categories
               SET deleted_at = now()
               WHERE id = $1 AND deleted_at IS NULL
               RETURNING id, code, name""",
            category_id,
        )
        if row is None:
            raise AdminServiceError("CATEGORY_NOT_FOUND", 404)
        # L04: category_acl is kept so a restore brings the grants back; deleted
        # categories never grant access because authorized_categories joins on
        # categories.deleted_at IS NULL.
        await append_audit(
            connection,
            principal_id=actor_id,
            action="admin.delete_category",
            target_type="category",
            target_id=str(row["id"]),
            metadata={
                "code": row["code"],
                "name": row["name"],
                "document_count": document_count,
            },
        )
    return {
        "id": str(row["id"]),
        "code": row["code"],
        "status": "deleted",
        "document_count": document_count,
    }


async def restore_category(
    pool: Any,
    *,
    actor_id: UUID,
    category_id: UUID,
) -> dict[str, Any]:
    """L04: restore a soft-deleted category and the ACL rows kept for it."""

    try:
        async with pool.acquire() as connection, connection.transaction():
            row = await connection.fetchrow(
                """UPDATE categories
                   SET deleted_at = NULL
                   WHERE id = $1 AND deleted_at IS NOT NULL
                   RETURNING id, code, name""",
                category_id,
            )
            if row is None:
                raise AdminServiceError("CATEGORY_NOT_FOUND", 404)
            await append_audit(
                connection,
                principal_id=actor_id,
                action="admin.restore_category",
                target_type="category",
                target_id=str(row["id"]),
                metadata={"code": row["code"], "name": row["name"]},
            )
    except asyncpg.UniqueViolationError as exc:
        raise AdminServiceError("CATEGORY_CODE_CONFLICT", 409) from exc
    return {
        "id": str(row["id"]),
        "code": row["code"],
        "name": row["name"],
        "status": "active",
    }


async def update_category(
    pool: Any, *, actor_id: UUID, category_id: UUID, code: str, name: str,
) -> dict[str, Any]:
    if not code.strip() or not name.strip():
        raise AdminServiceError("INVALID_REQUEST", 422)
    try:
        async with pool.acquire() as connection, connection.transaction():
            row = await connection.fetchrow(
                """UPDATE categories SET code=$2, name=$3
                   WHERE id=$1 AND deleted_at IS NULL RETURNING id, code, name""",
                category_id, code.strip().upper(), name.strip(),
            )
            if row is None:
                raise AdminServiceError("CATEGORY_NOT_FOUND", 404)
            await append_audit(
                connection, principal_id=actor_id, action="admin.update_category",
                target_type="category", target_id=str(category_id),
                metadata={"code": row["code"]},
            )
    except asyncpg.UniqueViolationError as exc:
        raise AdminServiceError("DUPLICATE_RESOURCE", 409) from exc
    return {**dict(row), "id": str(row["id"])}


async def list_users(pool: Any) -> list[dict[str, Any]]:
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """SELECT u.id, u.username, u.display_name, u.must_change_password,
                      u.disabled_at, u.last_login_at, u.created_at,
                      u.clearance_rank, u.clearance_expires_at, u.clearance_note,
                      u.all_categories,
                      u.lock_kind, u.locked_until,
                      COALESCE(
                        ARRAY(
                          SELECT ur.role_code FROM user_roles ur
                          WHERE ur.user_id = u.id ORDER BY ur.role_code
                        ),
                        ARRAY[]::text[]
                      ) AS roles,
                      COALESCE(
                        ARRAY(
                          SELECT ca.category_id::text FROM category_acl ca
                          WHERE ca.user_id = u.id AND ca.can_query
                        ),
                        ARRAY[]::text[]
                      ) AS category_ids,
                      COALESCE(
                        ARRAY(
                          SELECT ca.category_id::text FROM category_acl ca
                          WHERE ca.user_id = u.id AND ca.can_review
                        ),
                        ARRAY[]::text[]
                      ) AS review_category_ids
               FROM users u
               ORDER BY u.username ASC"""
        )
    now = datetime.now(UTC)
    return [
        {
            "id": str(row["id"]),
            "username": row["username"],
            "display_name": row["display_name"],
            "roles": list(row["roles"] or []),
            "category_ids": list(row["category_ids"] or []),
            "review_category_ids": list(row["review_category_ids"] or []),
            "must_change_password": bool(row["must_change_password"]),
            "disabled": row["disabled_at"] is not None,
            "clearance_rank": int(row["clearance_rank"] or 0),
            "clearance_level": level_of(int(row["clearance_rank"] or 0)),
            "clearance_expires_at": (
                row["clearance_expires_at"].isoformat() if row["clearance_expires_at"] else None
            ),
            "clearance_note": row["clearance_note"],
            "all_categories": bool(row["all_categories"]),
            "lock_kind": row["lock_kind"],
            "locked_until": row["locked_until"].isoformat() if row["locked_until"] else None,
            # Lỗi 14: an automatic credential lockout only sets locked_until, so the
            # row must report it separately from disabled_at to render the right state.
            "auto_locked": bool(row["locked_until"] is not None and row["locked_until"] > now),
            "last_login_at": row["last_login_at"].isoformat() if row["last_login_at"] else None,
            "created_at": row["created_at"].isoformat(),
        }
        for row in rows
    ]


async def _active_sys_admin_count(connection: Any, *, excluding: UUID) -> int:
    """Active SYS_ADMIN accounts other than ``excluding`` (last-admin safeguards)."""

    return int(
        await connection.fetchval(
            """SELECT count(*)
               FROM users u
               JOIN user_roles r ON r.user_id = u.id AND r.role_code = 'SYS_ADMIN'
               WHERE u.disabled_at IS NULL AND u.id <> $1""",
            excluding,
        )
        or 0
    )


async def create_or_update_user(
    pool: Any,
    *,
    actor_id: UUID,
    username: str,
    display_name: str,
    password: str | None,
    roles: list[str],
    category_ids: list[UUID],
    must_change_password: bool = True,
    disabled: bool = False,
    review_category_ids: list[UUID] | None = None,
    clearance_rank: int | None = None,
    clearance_level: str | None = None,
    clearance_expires_at: datetime | None = None,
    clearance_note: str | None = None,
    all_categories: bool = False,
) -> dict[str, Any]:
    clean_user = username.strip()
    review_ids = set(review_category_ids or [])
    # Effectivity review scope (D10) only means something for REVIEWER accounts.
    if review_ids and "REVIEWER" not in normalize_roles(roles):
        raise AdminServiceError("INVALID_REQUEST", 422)
    clean_display = display_name.strip()
    norm_roles = sorted(normalize_roles(roles))
    if not clean_user or not clean_display or not norm_roles:
        raise AdminServiceError("INVALID_REQUEST", 422)
    if not set(norm_roles).issubset(_VALID_ROLES):
        raise AdminServiceError("INVALID_REQUEST", 422)
    try:
        norm_level, norm_rank = normalize_classification(
            level=clearance_level,
            rank=0 if (clearance_rank is None and clearance_level is None) else clearance_rank,
            allow_legacy=False,
        )
    except ValueError as exc:
        raise AdminServiceError("INVALID_CLASSIFICATION", 422) from exc
    clean_note = clearance_note.strip() if clearance_note and clearance_note.strip() else None
    if password is not None:
        err = password_policy_error(password, clean_user)
        if err:
            raise AdminServiceError(err, 422)
    pw_hash = await asyncio.to_thread(hash_password, password) if password is not None else None
    async with pool.acquire() as connection, connection.transaction():
        for role_code in norm_roles:
            await connection.execute(
                "INSERT INTO roles (code, name) VALUES ($1, $1) ON CONFLICT DO NOTHING",
                role_code,
            )
        actor_exists = await connection.fetchval(
            "SELECT 1 FROM users WHERE id = $1", actor_id
        )
        granted_by = actor_id if actor_exists else None
        existing = await connection.fetchrow(
            "SELECT id, clearance_rank, clearance_expires_at, all_categories, "
            "disabled_at, lock_kind FROM users "
            "WHERE lower(username) = lower($1) FOR UPDATE",
            clean_user,
        )
        existing_roles: set[str] = set()
        existing_category_ids: set[UUID] = set()
        if existing is not None:
            existing_roles = set(
                await connection.fetchval(
                    "SELECT array_agg(role_code) FROM user_roles WHERE user_id = $1",
                    existing["id"],
                )
                or []
            )
            existing_category_ids = set(
                await connection.fetchval(
                    "SELECT array_agg(category_id) FROM category_acl "
                    "WHERE user_id = $1 AND can_query",
                    existing["id"],
                )
                or []
            )
            existing_review_category_ids = set(
                await connection.fetchval(
                    "SELECT array_agg(category_id) FROM category_acl "
                    "WHERE user_id = $1 AND can_review",
                    existing["id"],
                )
                or []
            )
            # L01/L09: an administrator may not lock themselves or grant themselves
            # roles, clearance or all-category access through the edit form.
            if existing["id"] == actor_id:
                if disabled:
                    raise AdminServiceError("CANNOT_DISABLE_SELF", 409)
                if set(norm_roles) - existing_roles:
                    raise AdminServiceError("CANNOT_SELF_ELEVATE", 403)
                if norm_rank > int(existing["clearance_rank"] or 0):
                    raise AdminServiceError("CANNOT_SELF_ELEVATE", 403)
                if all_categories and not bool(existing["all_categories"]):
                    raise AdminServiceError("CANNOT_SELF_ELEVATE", 403)
            # L01: never remove (or lock) the last active SYS_ADMIN.
            losing_admin = "SYS_ADMIN" in existing_roles and (
                "SYS_ADMIN" not in norm_roles or disabled
            )
            if losing_admin and await _active_sys_admin_count(
                connection, excluding=existing["id"]
            ) == 0:
                raise AdminServiceError("LAST_SYS_ADMIN_REQUIRED", 409)
        clearance_changed = False
        sessions_revoked = False
        if existing is None:
            if pw_hash is None:
                raise AdminServiceError("PASSWORD_TOO_SHORT", 422)
            row = await connection.fetchrow(
                """INSERT INTO users
                   (username, display_name, password_hash, must_change_password, disabled_at,
                    clearance_rank, clearance_expires_at, clearance_granted_by,
                    clearance_note, all_categories, lock_kind)
                   VALUES ($1, $2, $3, $4, CASE WHEN $5 THEN now() ELSE NULL END,
                           $6, $7, $8, $9, $10,
                           CASE WHEN $5 THEN 'admin_locked' ELSE 'disabled' END)
                   RETURNING id, username, display_name, must_change_password,
                             disabled_at, last_login_at, created_at,
                             clearance_rank, clearance_expires_at, clearance_note,
                             all_categories, lock_kind""",
                clean_user,
                clean_display,
                pw_hash,
                must_change_password,
                disabled,
                norm_rank,
                clearance_expires_at,
                granted_by,
                clean_note,
                all_categories,
            )
            user_id = row["id"]
            action = "admin.create_user"
        else:
            user_id = existing["id"]
            prev_rank = int(existing["clearance_rank"] or 0)
            prev_all_cat = bool(existing["all_categories"])
            clearance_changed = (
                prev_rank != norm_rank
                or prev_all_cat != all_categories
                or existing["clearance_expires_at"] != clearance_expires_at
            )
            row = await connection.fetchrow(
                """UPDATE users
                   SET display_name = $2,
                       password_hash = COALESCE($3, password_hash),
                       must_change_password = $4,
                       disabled_at = CASE WHEN $5 THEN COALESCE(disabled_at, now()) ELSE NULL END,
                       failed_login_count = 0,
                       locked_until = NULL,
                       clearance_rank = $6,
                       clearance_expires_at = $7,
                       clearance_granted_by = $8,
                       clearance_note = $9,
                       all_categories = $10,
                       lock_kind = CASE WHEN $5 THEN 'admin_locked' ELSE 'disabled' END
                   WHERE id = $1
                   RETURNING id, username, display_name, must_change_password,
                             disabled_at, last_login_at, created_at,
                             clearance_rank, clearance_expires_at, clearance_note,
                             all_categories, lock_kind""",
                user_id,
                clean_display,
                pw_hash,
                must_change_password,
                disabled,
                norm_rank,
                clearance_expires_at,
                granted_by,
                clean_note,
                all_categories,
            )
            # L09: any change of roles, categories, clearance, lock state or password
            # revokes existing sessions immediately.
            roles_changed = set(norm_roles) != existing_roles
            categories_changed = set(category_ids) != existing_category_ids
            # L09: review scope changes are ACL changes and must revoke sessions too.
            review_categories_changed = review_ids != existing_review_category_ids
            prev_disabled = existing["disabled_at"] is not None
            if (
                disabled
                or pw_hash is not None
                or clearance_changed
                or roles_changed
                or categories_changed
                or review_categories_changed
                or prev_disabled != disabled
            ):
                sessions_revoked = True
                await connection.execute(
                    "UPDATE auth_sessions SET revoked_at = now() "
                    "WHERE user_id = $1 AND revoked_at IS NULL",
                    user_id,
                )
            action = "admin.update_user"

        await connection.execute("DELETE FROM user_roles WHERE user_id = $1", user_id)
        for role_code in norm_roles:
            await connection.execute(
                "INSERT INTO user_roles (user_id, role_code) VALUES ($1, $2)",
                user_id,
                role_code,
            )

        await connection.execute("DELETE FROM category_acl WHERE user_id = $1", user_id)
        query_ids = set(category_ids)
        for cat_id in query_ids | review_ids:
            await connection.execute(
                """INSERT INTO category_acl
                     (category_id, user_id, can_query, can_review, granted_by)
                   VALUES ($1, $2, $3, $4, $5)""",
                cat_id,
                user_id,
                cat_id in query_ids,
                cat_id in review_ids,
                granted_by,
            )

        await append_audit(
            connection,
            principal_id=actor_id,
            action=action,
            target_type="user",
            target_id=str(user_id),
            metadata={
                "username": clean_user,
                "roles": norm_roles,
                "category_ids": [str(c) for c in set(category_ids)],
                "review_category_ids": [str(c) for c in review_ids],
                "disabled": disabled,
                "clearance_rank": norm_rank,
                "clearance_level": norm_level,
                "all_categories": all_categories,
            },
        )
        if clearance_changed:
            await append_audit(
                connection,
                principal_id=actor_id,
                action="security.clearance_updated",
                target_type="user",
                target_id=str(user_id),
                metadata={
                    "username": clean_user,
                    "previous_rank": int(existing["clearance_rank"] or 0) if existing else 0,
                    "clearance_rank": norm_rank,
                    "clearance_level": norm_level,
                    "all_categories": all_categories,
                    "sessions_revoked": sessions_revoked,
                },
            )
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "roles": norm_roles,
        "category_ids": [str(c) for c in set(category_ids)],
        "review_category_ids": [str(c) for c in review_ids],
        "must_change_password": bool(row["must_change_password"]),
        "disabled": row["disabled_at"] is not None,
        "clearance_rank": int(row["clearance_rank"] or 0),
        "clearance_level": level_of(int(row["clearance_rank"] or 0)),
        "clearance_expires_at": (
            row["clearance_expires_at"].isoformat() if row["clearance_expires_at"] else None
        ),
        "clearance_note": row["clearance_note"],
        "all_categories": bool(row["all_categories"]),
        "lock_kind": row["lock_kind"],
        "last_login_at": row["last_login_at"].isoformat() if row["last_login_at"] else None,
        "created_at": row["created_at"].isoformat(),
    }


async def set_user_lock_state(
    pool: Any,
    *,
    actor_id: UUID,
    user_id: UUID,
    disabled: bool,
    reason: str | None = None,
) -> dict[str, Any]:
    """L35: administrator lock/unlock keeps roles, categories and clearance untouched."""

    if user_id == actor_id and disabled:
        raise AdminServiceError("CANNOT_DISABLE_SELF", 409)
    async with pool.acquire() as connection, connection.transaction():
        target = await connection.fetchrow(
            """SELECT u.id, u.username, u.disabled_at,
                      (SELECT array_agg(role_code) FROM user_roles
                       WHERE user_id = u.id) AS roles
               FROM users u WHERE u.id = $1 FOR UPDATE""",
            user_id,
        )
        if target is None:
            raise AdminServiceError("USER_NOT_FOUND", 404)
        if (
            disabled
            and target["disabled_at"] is None
            and "SYS_ADMIN" in set(target["roles"] or [])
            and await _active_sys_admin_count(connection, excluding=user_id) == 0
        ):
            raise AdminServiceError("LAST_SYS_ADMIN_REQUIRED", 409)
        row = await connection.fetchrow(
            """UPDATE users
               SET disabled_at = CASE WHEN $2 THEN COALESCE(disabled_at, now()) ELSE NULL END,
                   lock_kind = CASE WHEN $2 THEN 'admin_locked' ELSE 'disabled' END,
                   failed_login_count = 0,
                   locked_until = NULL
               WHERE id = $1
               RETURNING id, username, display_name, disabled_at, lock_kind""",
            user_id,
            disabled,
        )
        if disabled:
            await connection.execute(
                "UPDATE auth_sessions SET revoked_at = now() "
                "WHERE user_id = $1 AND revoked_at IS NULL",
                user_id,
            )
        await append_audit(
            connection,
            principal_id=actor_id,
            action="admin.lock_user" if disabled else "admin.unlock_user",
            target_type="user",
            target_id=str(user_id),
            metadata={
                "username": row["username"],
                "disabled": disabled,
                "reason": (reason or "").strip() or None,
            },
        )
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "disabled": row["disabled_at"] is not None,
        "lock_kind": row["lock_kind"],
    }


async def delete_user(
    pool: Any,
    *,
    actor_id: UUID,
    user_id: UUID,
) -> dict[str, Any]:
    """Disable access while retaining reviewer identity and audit references."""
    if user_id == actor_id:
        raise AdminServiceError("CANNOT_DELETE_SELF", 409)
    async with pool.acquire() as connection, connection.transaction():
        target = await connection.fetchrow(
            """SELECT u.id, u.username, u.disabled_at,
                      (SELECT array_agg(role_code) FROM user_roles
                       WHERE user_id = u.id) AS roles
               FROM users u WHERE u.id = $1 FOR UPDATE""",
            user_id,
        )
        if target is None:
            raise AdminServiceError("USER_NOT_FOUND", 404)
        # L01: "Vô hiệu hóa" must not remove the last active SYS_ADMIN either.
        if (
            target["disabled_at"] is None
            and "SYS_ADMIN" in set(target["roles"] or [])
            and await _active_sys_admin_count(connection, excluding=user_id) == 0
        ):
            raise AdminServiceError("LAST_SYS_ADMIN_REQUIRED", 409)
        existing = await connection.fetchrow(
            "UPDATE users SET disabled_at = COALESCE(disabled_at, now()), "
            "lock_kind = 'disabled' "
            "WHERE id = $1 RETURNING id, username, display_name", user_id,
        )
        if existing is None:
            raise AdminServiceError("USER_NOT_FOUND", 404)
        await connection.execute(
            "UPDATE auth_sessions SET revoked_at = now() "
            "WHERE user_id = $1 AND revoked_at IS NULL", user_id,
        )
        await append_audit(
            connection, principal_id=actor_id, action="admin.disable_user",
            target_type="user", target_id=str(user_id),
            metadata={"username": existing["username"]},
        )
    return {"id": str(user_id), "username": existing["username"], "status": "disabled"}


async def list_model_registry(pool: Any) -> dict[str, Any]:
    async with pool.acquire() as connection:
        profiles = await connection.fetch(
            """SELECT mp.id, mp.profile_key, p.adapter, p.endpoint, p.approved,
                      mp.model_id, mp.revision, mp.capabilities, mp.privacy_zone,
                      mp.fallback, mp.health, mp.params, mp.created_at
               FROM model_profiles mp
               JOIN providers p ON p.id = mp.provider_id
               ORDER BY mp.profile_key ASC"""
        )
        routes = await connection.fetch(
            """SELECT sr.mode, sr.stage, mp.profile_key, sr.fallback
               FROM stage_routes sr
               JOIN model_profiles mp ON mp.id = sr.profile_id
               ORDER BY sr.mode ASC, sr.stage ASC"""
        )
        policies = await connection.fetch(
            """SELECT mode, stage, max_attempts, max_output_tokens, timeout_seconds,
                      max_concurrency, updated_at
               FROM stage_policies ORDER BY mode ASC, stage ASC"""
        )
        usage = await connection.fetch(
            """SELECT profile_key,
                      COUNT(*) FILTER (WHERE occurred_at >= date_trunc('day', now()))
                        AS calls_today,
                      COUNT(*) AS calls_month
               FROM ai_usage_events
               WHERE occurred_at >= date_trunc('month', now())
               GROUP BY profile_key ORDER BY profile_key"""
        )
    return {
        "profiles": [
            {
                "id": str(row["id"]),
                "profile_id": row["profile_key"],
                "adapter": row["adapter"],
                "endpoint": row["endpoint"],
                "provider_approved": bool(row["approved"]),
                "model_id": row["model_id"],
                "revision": row["revision"],
                "capabilities": json.loads(row["capabilities"])
                if isinstance(row["capabilities"], str)
                else list(row["capabilities"]),
                "privacy_zone": row["privacy_zone"],
                "fallback": json.loads(row["fallback"])
                if isinstance(row["fallback"], str)
                else list(row["fallback"]),
                "health": row["health"],
                "params": _json_object(row["params"]),
            }
            for row in profiles
        ],
        "routes": [
            {
                "mode": row["mode"],
                "stage": row["stage"],
                "profile_id": row["profile_key"],
                "fallback": json.loads(row["fallback"])
                if isinstance(row["fallback"], str)
                else list(row["fallback"]),
            }
            for row in routes
        ],
        "stage_policies": [
            {
                "mode": row["mode"],
                "stage": row["stage"],
                "max_attempts": row["max_attempts"],
                "max_output_tokens": row["max_output_tokens"],
                "timeout_seconds": _number(row["timeout_seconds"]),
                "max_concurrency": row["max_concurrency"],
                "updated_at": row["updated_at"].isoformat(),
            }
            for row in policies
        ],
        "usage": [
            {
                "profile_id": row["profile_key"],
                "calls_today": row["calls_today"],
                "calls_month": row["calls_month"],
            }
            for row in usage
        ],
        "stages": [
            {
                "stage": stage,
                "active": stage in ACTIVE_STAGES,
            }
            for stage in STAGES
        ],
    }


def valid_roles(roles: frozenset[str]) -> bool:
    """A profile serves one or more text stages, or embedding alone, or ocr alone."""

    return (
        bool(roles)
        and roles <= frozenset(STAGES)
        and ("embedding" not in roles or len(roles) == 1)
        and ("ocr" not in roles or len(roles) == 1)
    )


async def upsert_model_profile(
    pool: Any,
    *,
    actor_id: UUID,
    profile_id: str,
    adapter: str,
    endpoint: str,
    model_id: str,
    capabilities: list[str],
    privacy_zone: str,
    revision: str,
    fallback: list[str],
    provider_approved: bool = False,
    params: dict[str, Any] | None = None,
    policy: EndpointPolicy | None = None,
) -> dict[str, Any]:
    """Validate and save one local/LAN model profile inside a transaction."""

    if privacy_zone not in {"internal", "restricted"}:
        raise AdminServiceError("INVALID_REQUEST", 422)
    proposed = ModelProfile(
        profile_id=profile_id.strip(), adapter=adapter.strip(), endpoint=endpoint.strip(),
        model_id=model_id.strip(), capabilities=frozenset(capabilities),
        privacy_zone=PrivacyZone(privacy_zone), revision=revision.strip(),
        fallback=tuple(fallback), params=params or {},
        provider_approved=provider_approved,
    )
    try:
        roles = proposed.capabilities
        if not valid_roles(roles):
            raise AdminServiceError("MODEL_STAGE_UNSUPPORTED", 422)
        stage = sorted(roles)[0]
        validate_profile(proposed, OperatingMode.LOCAL, policy or EndpointPolicy.from_env(), stage)
    except RegistryRuntimeError as exc:
        raise AdminServiceError(str(exc), 422) from exc
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute("LOCK TABLE model_profiles IN SHARE ROW EXCLUSIVE MODE")
        rows = await connection.fetch(
            "SELECT profile_key, privacy_zone, fallback FROM model_profiles"
        )
        profiles = {row["profile_key"]: dict(row) for row in rows}
        profiles[proposed.profile_id] = {
            "privacy_zone": privacy_zone, "fallback": list(fallback),
        }
        _validate_fallbacks(proposed.profile_id, profiles)
        # Re-saving a profile updates its own provider row; a fresh row is created only
        # for a new profile or when the old provider is shared with another profile.
        provider_id = await connection.fetchval(
            """SELECT mp.provider_id FROM model_profiles mp
               WHERE mp.profile_key = $1
                 AND NOT EXISTS (
                     SELECT 1 FROM model_profiles other
                     WHERE other.provider_id = mp.provider_id AND other.profile_key <> $1
                 )""",
            profile_id.strip(),
        )
        if provider_id is not None:
            await connection.execute(
                """UPDATE providers SET adapter = $2, endpoint = $3, approved = $4,
                          approved_by = CASE WHEN $4 THEN $5::uuid ELSE NULL END,
                          approved_at = CASE WHEN $4 THEN now() ELSE NULL END
                   WHERE id = $1""",
                provider_id,
                adapter.strip(),
                endpoint.strip(),
                provider_approved,
                actor_id if provider_approved else None,
            )
        else:
            provider_id = await connection.fetchval(
                """INSERT INTO providers (adapter, endpoint, approved, approved_by, approved_at)
                   VALUES ($1, $2, $3, $4, CASE WHEN $3 THEN now() ELSE NULL END)
                   RETURNING id""",
                adapter.strip(),
                endpoint.strip(),
                provider_approved,
                actor_id if provider_approved else None,
            )
        row = await connection.fetchrow(
            """INSERT INTO model_profiles
               (profile_key, provider_id, model_id, revision, capabilities,
                privacy_zone, fallback, params)
               VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7::jsonb, $8::jsonb)
               ON CONFLICT (profile_key) DO UPDATE SET
                 provider_id = EXCLUDED.provider_id,
                 model_id = EXCLUDED.model_id,
                 revision = EXCLUDED.revision,
                 capabilities = EXCLUDED.capabilities,
                 privacy_zone = EXCLUDED.privacy_zone,
                 fallback = EXCLUDED.fallback,
                 params = EXCLUDED.params,
                 health = 'unknown'
               RETURNING id, profile_key""",
            profile_id.strip(),
            provider_id,
            model_id.strip(),
            revision.strip(),
            json.dumps(capabilities),
            privacy_zone,
            json.dumps(fallback),
            json.dumps(params or {}),
        )
        await append_audit(
            connection,
            principal_id=actor_id,
            action="admin.upsert_model_profile",
            target_type="model_profile",
            target_id=row["profile_key"],
            metadata={
                "adapter": adapter.strip(),
                "endpoint": endpoint.strip(),
                "model_id": model_id.strip(),
                "privacy_zone": privacy_zone,
                "capabilities": sorted(capabilities),
            },
        )
    return {"id": str(row["id"]), "profile_id": row["profile_key"], "status": "saved_unverified"}


async def upsert_stage_route(
    pool: Any,
    *,
    actor_id: UUID,
    mode: str,
    stage: str,
    profile_id: str,
    fallback: list[str],
) -> dict[str, Any]:
    clean_mode = mode.strip().upper()
    clean_stage = stage.strip()
    if clean_mode != "LOCAL":
        raise AdminServiceError("INVALID_REQUEST", 422)
    if clean_stage not in STAGES:
        raise AdminServiceError("MODEL_STAGE_UNSUPPORTED", 422)
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute("LOCK TABLE model_profiles IN SHARE ROW EXCLUSIVE MODE")
        prof = await connection.fetchrow(
            """SELECT mp.id, mp.privacy_zone, mp.capabilities, p.adapter, p.endpoint,
                      mp.profile_key, mp.model_id, mp.revision
               FROM model_profiles mp JOIN providers p ON p.id = mp.provider_id
               WHERE mp.profile_key = $1""",
            profile_id.strip(),
        )
        if prof is None:
            raise AdminServiceError("PROFILE_NOT_FOUND", 404)
        rows = await connection.fetch(
            "SELECT profile_key, privacy_zone, fallback FROM model_profiles"
        )
        profiles = {row["profile_key"]: dict(row) for row in rows}
        _validate_fallbacks(profile_id.strip(), profiles, route_fallback=fallback)
        policy = EndpointPolicy.from_env()
        try:
            validate_profile(
                _route_profile(prof), OperatingMode.LOCAL, policy, clean_stage
            )
        except RegistryRuntimeError as exc:
            raise AdminServiceError(str(exc), 422) from exc
        await connection.execute(
            """INSERT INTO stage_routes (mode, stage, profile_id, fallback)
               VALUES ($1, $2, $3, $4::jsonb)
               ON CONFLICT (mode, stage) DO UPDATE SET
                 profile_id = EXCLUDED.profile_id,
                 fallback = EXCLUDED.fallback""",
            clean_mode,
            clean_stage,
            prof["id"],
            json.dumps(fallback),
        )
        await append_audit(
            connection,
            principal_id=actor_id,
            action="admin.upsert_stage_route",
            target_type="stage_route",
            target_id=f"{clean_mode}:{clean_stage}",
            metadata={"profile_id": profile_id.strip()},
        )
    return {"mode": clean_mode, "stage": clean_stage, "profile_id": profile_id.strip()}


async def upsert_stage_policy(
    pool: Any,
    *,
    actor_id: UUID,
    mode: str,
    stage: str,
    max_attempts: int,
    max_output_tokens: int | None,
    timeout_seconds: float | None,
    max_concurrency: int | None,
) -> dict[str, Any]:
    """Store the call limits of one (mode, stage); replaces the fixed 2 attempts (ADR-007)."""

    clean_mode = mode.strip().upper()
    clean_stage = stage.strip()
    if clean_mode != "LOCAL":
        raise AdminServiceError("INVALID_REQUEST", 422)
    if clean_stage not in STAGES:
        raise AdminServiceError("MODEL_STAGE_UNSUPPORTED", 422)
    try:
        StagePolicy(
            max_attempts=max_attempts, max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds, max_concurrency=max_concurrency,
            stage=clean_stage,
        )
    except ValueError as exc:
        raise AdminServiceError("INVALID_REQUEST", 422) from exc
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute(
            """INSERT INTO stage_policies
               (mode, stage, max_attempts, max_output_tokens, timeout_seconds,
                max_concurrency, updated_by, updated_at)
               VALUES ($1, $2, $3, $4, $5, $6, $7, now())
               ON CONFLICT (mode, stage) DO UPDATE SET
                 max_attempts = EXCLUDED.max_attempts,
                 max_output_tokens = EXCLUDED.max_output_tokens,
                 timeout_seconds = EXCLUDED.timeout_seconds,
                 max_concurrency = EXCLUDED.max_concurrency,
                 updated_by = EXCLUDED.updated_by,
                 updated_at = now()""",
            clean_mode, clean_stage, max_attempts, max_output_tokens, timeout_seconds,
            max_concurrency, actor_id,
        )
        await append_audit(
            connection,
            principal_id=actor_id,
            action="admin.upsert_stage_policy",
            target_type="stage_policy",
            target_id=f"{clean_mode}:{clean_stage}",
            metadata={
                "max_attempts": max_attempts, "max_output_tokens": max_output_tokens,
                "timeout_seconds": timeout_seconds, "max_concurrency": max_concurrency,
            },
        )
    return {
        "mode": clean_mode, "stage": clean_stage, "max_attempts": max_attempts,
        "max_output_tokens": max_output_tokens, "timeout_seconds": timeout_seconds,
        "max_concurrency": max_concurrency,
    }


def _route_profile(row: Any) -> ModelProfile:
    return ModelProfile(
        profile_id=row["profile_key"], adapter=row["adapter"],
        endpoint=row["endpoint"], model_id=row["model_id"],
        revision=row["revision"], privacy_zone=PrivacyZone(row["privacy_zone"]),
        capabilities=frozenset(_json_list(row["capabilities"])),
    )


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _json_object(value: Any) -> dict[str, Any]:
    decoded = json.loads(value) if isinstance(value, str) else value
    return dict(decoded) if isinstance(decoded, dict) else {}


def _json_list(value: Any) -> list[str]:
    decoded = json.loads(value) if isinstance(value, str) else value
    return [item for item in decoded if isinstance(item, str)] if isinstance(decoded, list) else []


def _validate_fallbacks(
    profile_id: str, profiles: dict[str, dict[str, Any]], *,
    route_fallback: list[str] | None = None,
) -> None:
    zone = profiles[profile_id]["privacy_zone"]

    def visit(key: str, ancestors: frozenset[str], depth: int) -> None:
        if key in ancestors or depth > 16:
            raise AdminServiceError("MODEL_FALLBACK_CYCLE", 422)
        profile = profiles.get(key)
        if profile is None:
            raise AdminServiceError("PROFILE_NOT_FOUND", 404)
        if profile["privacy_zone"] != zone:
            raise AdminServiceError("MODEL_FALLBACK_ZONE_MISMATCH", 422)
        keys = _json_list(profile["fallback"])
        if len(keys) > 1 or len(keys) != len(set(keys)):
            raise AdminServiceError("INVALID_REQUEST", 422)
        for fallback_id in keys:
            visit(fallback_id, ancestors | {key}, depth + 1)

    visit(profile_id, frozenset(), 0)
    if route_fallback is not None:
        if len(route_fallback) > 1 or len(route_fallback) != len(set(route_fallback)):
            raise AdminServiceError("INVALID_REQUEST", 422)
        for key in route_fallback:
            visit(key, frozenset({profile_id}), 1)


def _contains_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _document_label(number: str | None, title: str | None) -> str:
    parts = [part.strip() for part in (number, title) if part and part.strip()]
    return " · ".join(parts)


def _collect_uuids(value: Any, found: set[str]) -> None:
    if isinstance(value, str) and _UUID_RE.fullmatch(value):
        found.add(value.lower())
    elif isinstance(value, dict):
        for item in value.values():
            _collect_uuids(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect_uuids(item, found)


def _vn_bounds(
    occurred_from: date | None, occurred_to: date | None,
) -> tuple[datetime | None, datetime | None]:
    """Inclusive calendar dates in Vietnam, as a half-open timestamptz range."""

    start = (
        datetime.combine(occurred_from, time.min, tzinfo=_VN_TZ) if occurred_from else None
    )
    end = (
        datetime.combine(occurred_to, time.min, tzinfo=_VN_TZ) + timedelta(days=1)
        if occurred_to else None
    )
    return start, end


async def _resolve_audit_labels(connection: Any, ids: set[str]) -> dict[str, str]:
    """Map stored ids to the name a person would recognize (N04)."""

    uuids: list[UUID] = []
    for item in ids:
        try:
            uuids.append(UUID(item))
        except ValueError:
            continue
    if not uuids:
        return {}
    labels: dict[str, str] = {}
    documents = await connection.fetch(
        """SELECT id::text AS id, document_number, title
           FROM documents WHERE id = ANY($1::uuid[])""",
        uuids,
    )
    for row in documents:
        label = _document_label(row["document_number"], row["title"])
        if label:
            labels[row["id"]] = label
    versions = await connection.fetch(
        """SELECT v.id::text AS id, v.version_number, d.document_number, d.title
           FROM document_versions v
           JOIN documents d ON d.id = v.document_id
           WHERE v.id = ANY($1::uuid[])""",
        uuids,
    )
    for row in versions:
        base = _document_label(row["document_number"], row["title"])
        if not base:
            continue
        labels.setdefault(row["id"], f"{base} · Bản {int(row['version_number'])}")
    categories = await connection.fetch(
        "SELECT id::text AS id, name, code FROM categories WHERE id = ANY($1::uuid[])",
        uuids,
    )
    for row in categories:
        labels.setdefault(row["id"], f"{row['name']} ({row['code']})")
    users = await connection.fetch(
        """SELECT id::text AS id, username, display_name
           FROM users WHERE id = ANY($1::uuid[])""",
        uuids,
    )
    for row in users:
        username = row["username"] or ""
        display = row["display_name"] or username
        if username and display and display != username:
            labels.setdefault(row["id"], f"{display} ({username})")
        elif username or display:
            labels.setdefault(row["id"], username or display)
    rules = await connection.fetch(
        """SELECT id::text AS id, rule_code, authority_tier_label
           FROM legal_authority_rules WHERE id = ANY($1::uuid[])""",
        uuids,
    )
    for row in rules:
        labels.setdefault(
            row["id"], f"{row['authority_tier_label']} ({row['rule_code']})",
        )
    source_pages = await connection.fetch(
        """SELECT sp.id::text AS id, sp.page_number, v.version_number,
                  d.document_number, d.title
           FROM source_pages sp
           JOIN document_versions v ON v.id = sp.document_version_id
           JOIN documents d ON d.id = v.document_id
           WHERE sp.id = ANY($1::uuid[])""",
        uuids,
    )
    for row in source_pages:
        base = _document_label(row["document_number"], row["title"])
        if base:
            labels.setdefault(
                row["id"],
                f"{base} · Bản {int(row['version_number'])} · Trang {int(row['page_number'])}",
            )
    review_tasks = await connection.fetch(
        """SELECT t.id::text AS id, v.version_number, d.document_number, d.title
           FROM curator_review_tasks t
           JOIN document_versions v ON v.id = t.document_version_id
           JOIN documents d ON d.id = v.document_id
           WHERE t.id = ANY($1::uuid[])""",
        uuids,
    )
    for row in review_tasks:
        base = _document_label(row["document_number"], row["title"])
        if base:
            labels.setdefault(row["id"], f"{base} · Bản {int(row['version_number'])}")
    return labels


async def list_audit_events(
    pool: Any,
    *,
    limit: int = 100,
    offset: int = 0,
    action: str | None = None,
    username: str | None = None,
    occurred_from: date | None = None,
    occurred_to: date | None = None,
) -> dict[str, Any]:
    """Recent audit events, with names resolved and optional filters (N04, paging)."""

    page_limit = min(max(limit, 1), 500)
    page_offset = max(offset, 0)
    action_filter = action.strip() if action and action.strip() else None
    username_filter = _contains_pattern(username.strip()) if username and username.strip() else None
    start, end = _vn_bounds(occurred_from, occurred_to)
    where = """
        WHERE ($1::text IS NULL OR a.action = $1)
          AND ($2::text IS NULL OR u.username ILIKE $2 ESCAPE '\\')
          AND ($3::timestamptz IS NULL OR a.occurred_at >= $3)
          AND ($4::timestamptz IS NULL OR a.occurred_at < $4)
    """
    async with pool.acquire() as connection, connection.transaction(readonly=True):
        await set_system_security_context(connection)
        total = int(await connection.fetchval(
            f"""SELECT count(*) FROM audit_events a
                LEFT JOIN users u ON u.id = a.principal_id
                {where}""",
            action_filter, username_filter, start, end,
        ) or 0)
        rows = await connection.fetch(
            f"""SELECT a.id, a.principal_id, u.username, a.action, a.target_type,
                       a.target_id, a.metadata, a.previous_hash, a.event_hash, a.occurred_at
                FROM audit_events a
                LEFT JOIN users u ON u.id = a.principal_id
                {where}
                ORDER BY a.occurred_at DESC, a.id DESC
                LIMIT $5 OFFSET $6""",
            action_filter, username_filter, start, end, page_limit, page_offset,
        )
        referenced: set[str] = set()
        parsed: list[dict[str, Any]] = []
        for row in rows:
            metadata = json.loads(row["metadata"]) if isinstance(row["metadata"], str) \
                else dict(row["metadata"] or {})
            if row["target_id"]:
                _collect_uuids(row["target_id"], referenced)
            _collect_uuids(metadata, referenced)
            parsed.append({"row": row, "metadata": metadata})
        labels = await _resolve_audit_labels(connection, referenced)
        chain = await verify_audit_chain(connection)
    events = []
    for item in parsed:
        row = item["row"]
        metadata = item["metadata"]
        ids: set[str] = set()
        if row["target_id"]:
            _collect_uuids(row["target_id"], ids)
        _collect_uuids(metadata, ids)
        target_key = row["target_id"].lower() if isinstance(row["target_id"], str) else ""
        raw_doc_num = metadata.get("document_number")
        raw_title = metadata.get("title")
        meta_doc_label = _document_label(
            raw_doc_num if isinstance(raw_doc_num, str) else None,
            raw_title if isinstance(raw_title, str) else None,
        )
        version_key = (
            metadata["document_version_id"].lower()
            if isinstance(metadata.get("document_version_id"), str)
            else ""
        )
        doc_key = (
            metadata["document_id"].lower()
            if isinstance(metadata.get("document_id"), str)
            else ""
        )
        target_label = (
            labels.get(target_key)
            or (meta_doc_label or None)
            or labels.get(version_key)
            or labels.get(doc_key)
        )
        if (
            row["action"] == "document.confirm_page_text"
            and target_label
            and isinstance(metadata.get("page_number"), int)
            and "Trang " not in target_label
        ):
            target_label = f"{target_label} · Trang {metadata['page_number']}"
        events.append({
            "id": str(row["id"]),
            "principal_id": str(row["principal_id"]) if row["principal_id"] else None,
            "username": row["username"],
            "action": row["action"],
            "target_type": row["target_type"],
            "target_id": row["target_id"],
            "target_label": target_label,
            "resolved": {key: labels[key] for key in ids if key in labels},
            "metadata": metadata,
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            "occurred_at": row["occurred_at"].isoformat(),
        })
    return {
        "chain": chain,
        "total": total,
        "limit": page_limit,
        "offset": page_offset,
        "events": events,
    }
