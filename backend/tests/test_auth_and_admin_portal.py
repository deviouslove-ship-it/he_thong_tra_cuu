"""End-to-end PostgreSQL tests for local auth, review workflow, Admin Portal and audit chain."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest

from app.admin_services import (
    AdminServiceError,
    create_or_update_user,
    delete_user,
    list_users,
)
from app.documents.draft import PreparedDraft, persist_draft
from app.documents.native_pdf import ExtractedPage
from app.documents.tree_parser import ParsedNode
from app.main import create_app
from app.migrations.runner import apply_migrations
from app.storage.authorized_search import PostgresAuthorizedNodeSearch
from app.workflow.fixed_pipeline import FixedPipeline, PipelineDependencies

DSN = os.environ.get("EVIDENCE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DSN, reason="No disposable PostgreSQL/pgvector test database configured"
)


def _sample_pdf() -> bytes:
    pdfium = pytest.importorskip("pypdfium2")
    output = BytesIO()
    document = pdfium.PdfDocument.new()
    page = document.new_page(595, 842)
    page.close()
    document.save(output)
    document.close()
    return output.getvalue()


async def test_auth_admin_review_and_audit_flow_on_postgresql(tmp_path: Path) -> None:
    assert DSN
    schema = "test_portal_" + uuid4().hex
    connection = await asyncpg.connect(DSN)
    pool = None
    try:
        await connection.execute(f'CREATE SCHEMA "{schema}"')
        pool = await asyncpg.create_pool(
            DSN,
            min_size=1,
            max_size=4,
            server_settings={"search_path": f"{schema},public"},
        )
        async with pool.acquire() as conn:
            applied = await apply_migrations(conn)
            assert applied == [
                "0001_core.sql", "0002_auth_admin.sql", "0003_source_integrity.sql",
                "0004_ai_runtime.sql", "0005_pdf_content_fingerprint.sql",
                "0006_search_index.sql",
                "0007_normalization_revision.sql",
                "0008_source_format.sql",
                "0009_node_structure.sql",
                "0010_ai_policy.sql",
                "0011_effectivity.sql",
                "0012_comprehensive_search.sql",
                "0013_content_groups.sql",
                "0014_embedding_jobs.sql",
                "0015_ocr_page_review.sql",
                "0016_document_management.sql",
                "0017_ocr_ai_proposals.sql",
                "0018_legal_hierarchy_and_conflict_reviews.sql",
                "0019_local_only_cleanup.sql",
                "0020_classification_and_clearance.sql",
                "0021_rls_and_security_audit.sql",
                "0022_authorized_categories_all_categories.sql",
                "0023_admin_safeguards.sql",
                "0024_rls_search_performance.sql",
                "0025_perf_auth_rls_triggers.sql",
                "0026_search_tsvector_and_df_cache.sql",
                "0027_corpus_term_df_refresh.sql",
                "0028_expired_documents_and_expiry_reports.sql",
                "0029_vietnam_document_hierarchy_rules.sql",
                "0030_search_perf_and_missing_indexes.sql",
                "0031_report_stage_timeout.sql",
            ]
            assert await apply_migrations(conn) == []

        bootstrap_actor = uuid4()
        admin_record = await create_or_update_user(
            pool,
            actor_id=bootstrap_actor,
            username="sysadmin",
            display_name="Quản trị hệ thống",
            password="AdminPassword!2026",
            roles=["SYS_ADMIN", "AUDITOR"],
            category_ids=[],
            must_change_password=False,
        )
        assert admin_record["username"] == "sysadmin"

        app = create_app()
        app.state.settings = app.state.settings.__class__(
            database_url=DSN,
            programs_root=app.state.settings.programs_root,
            operating_mode="LOCAL",
            llm_attempt_budget=2,
            session_ttl_seconds=1800,
            retention_approved=False,
            dev_allow_in_memory_store=False,
            allowed_origins=app.state.settings.allowed_origins,
            max_upload_bytes=app.state.settings.max_upload_bytes,
            max_preview_pages=app.state.settings.max_preview_pages,
            document_store_root=str(tmp_path),
        )
        app.state.db_pool = pool
        app.state.search_authorized_nodes = PostgresAuthorizedNodeSearch(pool)
        app.state.pipeline = FixedPipeline(
            dependencies=PipelineDependencies(
                search_authorized_nodes=app.state.search_authorized_nodes
            ),
            operating_mode="LOCAL",
            llm_attempt_budget=2,
        )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={"username": "sysadmin", "password": "AdminPassword!2026", "client": "web"},
            )
            assert login_resp.status_code == 200
            admin_token = login_resp.json()["access_token"]
            admin_headers = {"Authorization": f"Bearer {admin_token}"}

            cat_resp = await client.post(
                "/api/v1/admin/categories",
                headers=admin_headers,
                json={
                    "code": "CONG_VU",
                    "name": "Chế độ công vụ",
                },
            )
            assert cat_resp.status_code == 201
            cat_id = cat_resp.json()["id"]

            for uname, dname, rlist, must_change in [
                ("curator1", "Biên tập viên", ["CURATOR", "REVIEWER"], False),
                ("reviewer1", "Người duyệt", ["REVIEWER"], False),
                ("user1", "Chuyên viên tra cứu", ["USER"], True),
            ]:
                resp = await client.post(
                    "/api/v1/admin/users",
                    headers=admin_headers,
                    json={
                        "username": uname,
                        "display_name": dname,
                        "password": f"InitialPass!{uname}",
                        "roles": rlist,
                        "category_ids": [cat_id] if uname == "user1" else [],
                        "must_change_password": must_change,
                        "disabled": False,
                    },
                )
                assert resp.status_code == 201

            user_login = await client.post(
                "/api/v1/auth/login",
                json={"username": "user1", "password": "InitialPass!user1", "client": "desktop"},
            )
            assert user_login.status_code == 200
            user_token = user_login.json()["access_token"]
            user_headers = {"Authorization": f"Bearer {user_token}"}

            blocked = await client.get("/api/v1/categories", headers=user_headers)
            assert blocked.status_code == 403
            assert blocked.json()["code"] == "PASSWORD_CHANGE_REQUIRED"

            pw_change = await client.post(
                "/api/v1/auth/password",
                headers=user_headers,
                json={
                    "current_password": "InitialPass!user1",
                    "new_password": "UpdatedUserPass!2026",
                },
            )
            assert pw_change.status_code == 204

            cats = await client.get("/api/v1/categories", headers=user_headers)
            assert cats.status_code == 200
            assert [c["code"] for c in cats.json()] == ["CONG_VU"]

            curator_token = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "curator1", "password": "InitialPass!curator1"},
                )
            ).json()["access_token"]
            reviewer_token = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "reviewer1", "password": "InitialPass!reviewer1"},
                )
            ).json()["access_token"]
            curator_headers = {"Authorization": f"Bearer {curator_token}"}
            reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
            curator_id = UUID(
                (await client.get("/api/v1/auth/me", headers=curator_headers)).json()["id"]
            )

            pdf_bytes = _sample_pdf()
            quote_text = "Điều 3. Mức phụ cấp công vụ bằng 25% mức lương hiện hưởng."
            prepared = PreparedDraft(
                content=pdf_bytes,
                sha256=sha256(pdf_bytes).hexdigest(),
                pages=[
                    ExtractedPage(
                        page_number=1,
                        width=595.0,
                        height=842.0,
                        rotation=0,
                        text=quote_text,
                        character_boxes=0,
                        extraction_method="native_text",
                        text_quality="usable",
                    )
                ],
                nodes=[
                    ParsedNode(
                        node_type="article",
                        label_original="Điều 3. Mức phụ cấp công vụ",
                        text_original=quote_text,
                        page_start=1,
                        parse_confidence=0.98,
                    )
                ],
            )
            draft = await persist_draft(
                prepared,
                pool=pool,
                store_root=tmp_path,
                title="Nghị định quy định phụ cấp công vụ",
                doc_type="decree",
                original_filename="381.pdf",
                document_number="381/2026/NĐ-CP",
                official_url="https://vanban.chinhphu.vn/381",
                submitted_by=curator_id,
            )
            version_id = str(draft.document_version_id)

            submit_resp = await client.post(
                f"/api/v1/admin/documents/drafts/{version_id}/submit",
                headers=curator_headers,
            )
            assert submit_resp.status_code == 200

            self_approve = await client.post(
                f"/api/v1/admin/documents/drafts/{version_id}/approve",
                headers=curator_headers,
                json={
                    "category_ids": [cat_id],
                    "review_note": "Tự duyệt",
                    "resolve_all_tasks": True,
                },
            )
            assert self_approve.status_code == 403
            assert self_approve.json()["code"] == "SELF_APPROVAL_DENIED"

            unresolved = await client.post(
                f"/api/v1/admin/documents/drafts/{version_id}/approve",
                headers=reviewer_headers,
                json={
                    "category_ids": [cat_id],
                    "review_note": "Duyệt nhưng chưa đóng task",
                    "resolve_all_tasks": False,
                },
            )
            assert unresolved.status_code == 409
            assert unresolved.json()["code"] == "OPEN_REVIEW_TASKS_REMAIN"

            approved = await client.post(
                f"/api/v1/admin/documents/drafts/{version_id}/approve",
                headers=reviewer_headers,
                json={
                    "category_ids": [cat_id],
                    "review_note": "Đã đối chiếu bản gốc và chữ ký số.",
                    "resolve_all_tasks": True,
                },
            )
            assert approved.status_code == 200
            assert approved.json()["status"] == "approved"
            assert approved.json()["approved_nodes"] == 1

            query_resp = await client.post(
                "/api/v1/query/evidence",
                headers=user_headers,
                json={
                    "question": "Điều 3 Nghị định 381/2026/NĐ-CP quy định phụ cấp công vụ thế nào?",
                    "scope": {
                        "scope_mode": "ALL_AUTHORIZED",
                        "category_ids": [],
                        "document_types": [],
                        "as_of_date": "2026-10-22",
                    },
                    "facts": [],
                },
            )
            assert query_resp.status_code == 200
            qbody = query_resp.json()
            assert qbody["status"] == "conditional"
            assert qbody["coverage_checks"]["effective_checked"] == "unknown"
            assert len(qbody["evidence"]) == 1
            ev = qbody["evidence"][0]
            assert ev["quote_exact"] == quote_text

            pdf_resp = await client.get(ev["viewer_url"], headers=user_headers)
            assert pdf_resp.status_code == 200
            assert pdf_resp.content == pdf_bytes

            prof_resp = await client.post(
                "/api/v1/admin/model-registry",
                headers=admin_headers,
                json={
                    "profile_id": "public-cloud-1",
                    "adapter": "openai_compatible",
                    "endpoint": "https://api.example.com/v1",
                    "model_id": "model-x",
                    "capabilities": ["answer"],
                    "privacy_zone": "public",
                    "revision": "2026-10",
                    "fallback": [],
                },
            )
            assert prof_resp.status_code == 422

            audit_resp = await client.get("/api/v1/admin/audit-events", headers=admin_headers)
            assert audit_resp.status_code == 200
            audit_body = audit_resp.json()
            assert audit_body["chain"]["valid"] is True
            assert audit_body["chain"]["checked"] >= 8
    finally:
        if pool is not None:
            await pool.close()
        await connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await connection.close()


async def test_admin_lock_self_guards_categories_and_lockout_details(
    tmp_path: Path,
) -> None:
    """L01/L02/L04/L09/L35/L36 regression: admin safeguards and lock reporting."""

    assert DSN
    schema = "test_admin_guard_" + uuid4().hex
    connection = await asyncpg.connect(DSN)
    pool: asyncpg.Pool | None = None
    try:
        await connection.execute(f'CREATE SCHEMA "{schema}"')
        pool = await asyncpg.create_pool(
            DSN,
            min_size=1,
            max_size=4,
            server_settings={"search_path": f"{schema},public"},
        )
        async with pool.acquire() as conn:
            await apply_migrations(conn)

        bootstrap = uuid4()
        root = await create_or_update_user(
            pool,
            actor_id=bootstrap,
            username="root",
            display_name="Quản trị hệ thống",
            password="RootPassword!2026",
            roles=["SYS_ADMIN", "AUDITOR"],
            category_ids=[],
            must_change_password=False,
        )
        root_id = UUID(root["id"])

        # L01: the service refuses to disable the acting administrator.
        with pytest.raises(AdminServiceError) as self_lock:
            await create_or_update_user(
                pool,
                actor_id=root_id,
                username="root",
                display_name="Quản trị hệ thống",
                password=None,
                roles=["SYS_ADMIN", "AUDITOR"],
                category_ids=[],
                disabled=True,
            )
        assert self_lock.value.code == "CANNOT_DISABLE_SELF"

        # L01: and refuses to remove the last active SYS_ADMIN from any path.
        with pytest.raises(AdminServiceError) as last_admin:
            await create_or_update_user(
                pool,
                actor_id=uuid4(),
                username="root",
                display_name="Quản trị hệ thống",
                password=None,
                roles=["SYS_ADMIN", "AUDITOR"],
                category_ids=[],
                disabled=True,
            )
        assert last_admin.value.code == "LAST_SYS_ADMIN_REQUIRED"
        with pytest.raises(AdminServiceError) as last_admin_delete:
            await delete_user(pool, actor_id=uuid4(), user_id=root_id)
        assert last_admin_delete.value.code == "LAST_SYS_ADMIN_REQUIRED"

        app = create_app()
        app.state.settings = app.state.settings.__class__(
            database_url=DSN,
            programs_root=app.state.settings.programs_root,
            operating_mode="LOCAL",
            llm_attempt_budget=2,
            session_ttl_seconds=1800,
            retention_approved=False,
            dev_allow_in_memory_store=False,
            allowed_origins=app.state.settings.allowed_origins,
            max_upload_bytes=app.state.settings.max_upload_bytes,
            max_preview_pages=app.state.settings.max_preview_pages,
            document_store_root=str(tmp_path),
        )
        app.state.db_pool = pool
        app.state.search_authorized_nodes = PostgresAuthorizedNodeSearch(pool)
        app.state.pipeline = FixedPipeline(
            dependencies=PipelineDependencies(
                search_authorized_nodes=app.state.search_authorized_nodes
            ),
            operating_mode="LOCAL",
            llm_attempt_budget=2,
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"username": "root", "password": "RootPassword!2026"},
            )
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            category_ids: dict[str, str] = {}
            for code in ("CAT_A", "CAT_B", "CAT_C"):
                response = await client.post(
                    "/api/v1/admin/categories",
                    headers=headers,
                    json={"code": code, "name": f"Danh mục {code}"},
                )
                assert response.status_code == 201
                category_ids[code] = response.json()["id"]

            created = await client.post(
                "/api/v1/admin/users",
                headers=headers,
                json={
                    "username": "target",
                    "display_name": "Chuyên viên",
                    "password": "TargetPass!2026",
                    "roles": ["USER"],
                    "category_ids": [category_ids["CAT_A"]],
                    "must_change_password": False,
                },
            )
            assert created.status_code == 201
            target_id = created.json()["id"]
            assert created.json()["category_ids"] == [category_ids["CAT_A"]]
            assert created.json()["all_categories"] is False

            # L02: the dedicated lock endpoint must not touch categories.
            locked = await client.patch(
                f"/api/v1/admin/users/{target_id}/lock",
                headers=headers,
                json={"disabled": True, "reason": "Vi phạm quy trình"},
            )
            assert locked.status_code == 200
            assert locked.json()["lock_kind"] == "admin_locked"
            users = await client.get("/api/v1/admin/users", headers=headers)
            target = next(item for item in users.json() if item["id"] == target_id)
            assert target["disabled"] is True
            assert target["lock_kind"] == "admin_locked"
            assert target["category_ids"] == [category_ids["CAT_A"]]
            assert target["all_categories"] is False

            # L35: login reports an administrator lock, not a permanent disable.
            locked_login = await client.post(
                "/api/v1/auth/login",
                json={"username": "target", "password": "TargetPass!2026"},
            )
            assert locked_login.status_code == 403
            assert locked_login.json()["code"] == "ACCOUNT_ADMINISTRATIVELY_LOCKED"

            unlocked = await client.patch(
                f"/api/v1/admin/users/{target_id}/lock",
                headers=headers,
                json={"disabled": False},
            )
            assert unlocked.status_code == 200
            assert unlocked.json()["lock_kind"] == "disabled"
            assert (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "target", "password": "TargetPass!2026"},
                )
            ).status_code == 200

            # L01: no self-lock through the lock endpoint either.
            self_locked = await client.patch(
                f"/api/v1/admin/users/{root_id}/lock",
                headers=headers,
                json={"disabled": True},
            )
            assert self_locked.status_code == 409
            assert self_locked.json()["code"] == "CANNOT_DISABLE_SELF"

            # L09: no self role elevation through the edit form.
            elevated = await client.post(
                "/api/v1/admin/users",
                headers=headers,
                json={
                    "username": "root",
                    "display_name": "Quản trị hệ thống",
                    "roles": ["SYS_ADMIN", "AUDITOR", "USER"],
                    "category_ids": [],
                },
            )
            assert elevated.status_code == 403
            assert elevated.json()["code"] == "CANNOT_SELF_ELEVATE"

            # L04: a category holding documents cannot be deleted.
            async with pool.acquire() as conn:
                document_id = uuid4()
                await conn.execute(
                    "INSERT INTO documents (id, doc_type, title) VALUES ($1, 'decree', $2)",
                    document_id,
                    "Văn bản thuộc danh mục",
                )
                await conn.execute(
                    "INSERT INTO document_categories (document_id, category_id) "
                    "VALUES ($1, $2)",
                    document_id,
                    UUID(category_ids["CAT_C"]),
                )
            in_use = await client.delete(
                f"/api/v1/admin/categories/{category_ids['CAT_C']}", headers=headers
            )
            assert in_use.status_code == 409
            assert in_use.json()["code"] == "CATEGORY_IN_USE"
            # L38: the error carries the redacted document count for the UI.
            assert in_use.json()["details"]["document_count"] >= 1

            # L04: soft delete keeps the ACL; the code becomes reusable; restore is safe.
            await client.post(
                "/api/v1/admin/users",
                headers=headers,
                json={
                    "username": "target",
                    "display_name": "Chuyên viên",
                    "roles": ["USER"],
                    "category_ids": [category_ids["CAT_A"], category_ids["CAT_B"]],
                },
            )
            deleted = await client.delete(
                f"/api/v1/admin/categories/{category_ids['CAT_B']}", headers=headers
            )
            assert deleted.status_code == 200
            listed = await client.get(
                "/api/v1/admin/categories?include_deleted=true", headers=headers
            )
            deleted_row = next(
                item for item in listed.json() if item["id"] == category_ids["CAT_B"]
            )
            assert deleted_row["deleted"] is True

            recreated = await client.post(
                "/api/v1/admin/categories",
                headers=headers,
                json={"code": "CAT_B", "name": "Danh mục tái sử dụng"},
            )
            assert recreated.status_code == 201
            conflict = await client.post(
                f"/api/v1/admin/categories/{category_ids['CAT_B']}/restore",
                headers=headers,
            )
            assert conflict.status_code == 409
            assert conflict.json()["code"] == "CATEGORY_CODE_CONFLICT"

            await client.delete(
                f"/api/v1/admin/categories/{recreated.json()['id']}", headers=headers
            )
            restored = await client.post(
                f"/api/v1/admin/categories/{category_ids['CAT_B']}/restore",
                headers=headers,
            )
            assert restored.status_code == 200
            users = await client.get("/api/v1/admin/users", headers=headers)
            target = next(item for item in users.json() if item["id"] == target_id)
            assert set(target["category_ids"]) == {
                category_ids["CAT_A"],
                category_ids["CAT_B"],
            }

            # L36: lockout reports how long the user must wait.
            for _ in range(5):
                failed = await client.post(
                    "/api/v1/auth/login",
                    json={"username": "target", "password": "WrongPassword!2026"},
                )
                assert failed.status_code == 401
            blocked_login = await client.post(
                "/api/v1/auth/login",
                json={"username": "target", "password": "WrongPassword!2026"},
            )
            assert blocked_login.status_code == 429
            details = blocked_login.json()["details"]
            assert details["retry_after_seconds"] > 0
            assert details["locked_until"]
            assert int(blocked_login.headers["Retry-After"]) > 0

            # Lỗi 14 (a): an automatic credential lockout sets only locked_until, so the
            # user list must report it instead of falling back to disabled_at alone.
            users = await client.get("/api/v1/admin/users", headers=headers)
            target = next(item for item in users.json() if item["id"] == target_id)
            assert target["disabled"] is False
            assert target["lock_kind"] == "disabled"
            assert target["auto_locked"] is True
            assert target["locked_until"] is not None
            assert datetime.fromisoformat(target["locked_until"]) > datetime.now(UTC)

            # Lỗi 14 (b): one admin unlock call clears the automatic lock, then the
            # account can sign in again without the lock-then-unlock workaround.
            auto_unlocked = await client.patch(
                f"/api/v1/admin/users/{target_id}/lock",
                headers=headers,
                json={"disabled": False},
            )
            assert auto_unlocked.status_code == 200
            users = await client.get("/api/v1/admin/users", headers=headers)
            target = next(item for item in users.json() if item["id"] == target_id)
            assert target["auto_locked"] is False
            assert target["locked_until"] is None
            assert (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "target", "password": "TargetPass!2026"},
                )
            ).status_code == 200

            # L02: locking through the list does not change category scope.
            await client.patch(
                f"/api/v1/admin/users/{target_id}/lock",
                headers=headers,
                json={"disabled": True},
            )
            users = await list_users(pool)
            target = next(item for item in users if item["id"] == target_id)
            assert set(target["category_ids"]) == {
                category_ids["CAT_A"],
                category_ids["CAT_B"],
            }
            assert target["all_categories"] is False
            assert target["lock_kind"] == "admin_locked"
    finally:
        if pool is not None:
            await pool.close()
        await connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await connection.close()
