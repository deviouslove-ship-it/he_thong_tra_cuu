"""Executable tests for architecture and security invariants converted from prose docs."""

from __future__ import annotations

import importlib.util
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.api.v1.guards import record_security_audit
from app.audit_batch import AuditUnavailableError
from app.auth_acl.policy import Permission, Principal
from app.config import Settings
from app.documents.provenance import PDF_CONTENT_SECURITY_POLICY
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]


def _load_invariant_validator() -> Any:
    script = ROOT / "scripts" / "validate_architecture_invariants.py"
    spec = importlib.util.spec_from_file_location("validate_architecture_invariants", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_static_and_route_architecture_invariants_hold() -> None:
    validator = _load_invariant_validator()
    assert validator.collect_violations() == []


def test_sys_admin_and_auditor_do_not_imply_user_query_role() -> None:
    admin_only = Principal(
        id=str(uuid4()),
        roles=frozenset({"SYS_ADMIN", "AUDITOR"}),
        clearance_rank=0,
    )
    assert "USER" not in admin_only.roles
    assert not admin_only.has(Permission.QUERY)


def test_local_only_ai_operating_mode_rejects_non_local() -> None:
    settings = replace(
        Settings.from_env(),
        database_url="postgresql://localhost/test",
        operating_mode="CLOUD",
    )
    with pytest.raises((ValueError, RuntimeError)):
        settings.validate_runtime()


def test_production_cors_excludes_dev_identity_headers_and_tauri_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEV_ALLOW_IN_MEMORY_STORE", "false")
    app = create_app()
    cors_mw = next(
        mw for mw in app.user_middleware if mw.cls is CORSMiddleware
    )
    headers = {h.lower() for h in cors_mw.kwargs.get("allow_headers", ())}
    assert "x-principal-id" not in headers
    assert "x-roles" not in headers
    origins = cors_mw.kwargs.get("allow_origins", ())
    assert all(not origin.lower().startswith("tauri://") for origin in origins)


def test_pdf_csp_enforces_script_none_and_default_none() -> None:
    assert "default-src 'none'" in PDF_CONTENT_SECURITY_POLICY
    assert "script-src 'none'" in PDF_CONTENT_SECURITY_POLICY


async def test_shared_record_security_audit_fails_closed_when_durable() -> None:
    class _FailingWriter:
        async def enqueue(self, **kwargs: Any) -> None:
            raise AuditUnavailableError("AUDIT_WRITE_FAILED")

    principal = Principal(id=str(uuid4()), roles=frozenset({"USER"}), clearance_rank=1)
    state = SimpleNamespace(audit_writer=_FailingWriter(), db_pool=None)

    with pytest.raises(HTTPException) as exc_info:
        await record_security_audit(
            state, principal, "document.viewed", "document", str(uuid4()), durable=True
        )
    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "AUDIT_UNAVAILABLE"

    # Non-durable regular access must not fail closed.
    await record_security_audit(
        state, principal, "document.viewed", "document", str(uuid4()), durable=False
    )


async def test_shared_record_security_audit_pool_fallback_fails_closed_when_durable() -> None:
    class _BrokenPool:
        @asynccontextmanager
        async def acquire(self) -> Any:
            raise RuntimeError("db unavailable")
            yield  # pragma: no cover

    principal = Principal(id=str(uuid4()), roles=frozenset({"USER"}), clearance_rank=1)
    state = SimpleNamespace(audit_writer=None, db_pool=_BrokenPool())

    with pytest.raises(HTTPException) as exc_info:
        await record_security_audit(
            state, principal, "document.viewed", "document", str(uuid4()), durable=True
        )
    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "AUDIT_UNAVAILABLE"
