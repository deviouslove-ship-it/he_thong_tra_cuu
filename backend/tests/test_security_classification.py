"""Security & classification (0..3) tests: unit + PostgreSQL RLS integration."""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import pytest

from app.admin_services import (
    create_category,
    create_or_update_user,
    list_authorized_categories,
)
from app.audit import verify_audit_chain
from app.auth_acl.classification import (
    ClassificationLevel,
    default_protect_until,
    normalize_classification,
)
from app.auth_acl.policy import Principal
from app.auth_acl.service import login, resolve_token
from app.config import Settings
from app.documents.deduplication import find_content_matches
from app.documents.draft import PreparedDraft, persist_draft
from app.documents.encryption import (
    EnvelopeEncryptionError,
    LocalEnvelopeKeyProvider,
    decrypt_envelope,
    encrypt_envelope,
    is_encrypted_envelope,
)
from app.documents.management_write import change_version
from app.documents.native_pdf import ExtractedPage
from app.documents.provenance import (
    read_immutable_pdf,
    read_immutable_source,
    save_immutable_pdf,
    save_source_file,
    verify_immutable_pdf,
)
from app.documents.review import ReviewError, approve_document_version
from app.documents.tree_parser import parse_legal_tree
from app.migrations.runner import apply_migrations
from app.storage.citations import get_authorized_citation
from app.storage.comprehensive import ResultSet, ResultSetStore
from app.storage.security_context import (
    set_staff_security_context,
    set_system_security_context,
    set_user_security_context,
)

DSN = os.environ.get("EVIDENCE_TEST_DATABASE_URL")


def test_classification_normalization_and_protection_periods() -> None:
    assert normalize_classification("THUONG") == ("THUONG", 0)
    assert normalize_classification("MAT") == ("MAT", 1)
    assert normalize_classification("toi_mat") == ("TOI_MAT", 2)
    assert normalize_classification("TUYET_MAT") == ("TUYET_MAT", 3)
    assert normalize_classification("internal") == ("THUONG", 0)
    assert normalize_classification(rank=2) == ("TOI_MAT", 2)

    with pytest.raises(ValueError, match="INVALID_CLASSIFICATION"):
        normalize_classification("TOP_SECRET", allow_legacy=False)
    with pytest.raises(ValueError, match="INVALID_CLASSIFICATION"):
        normalize_classification(level="MAT", rank=3)

    base = date(2026, 5, 1)
    assert default_protect_until(0, base) is None
    assert default_protect_until(1, base) == date(2036, 5, 1)
    assert default_protect_until(2, base) == date(2046, 5, 1)
    assert default_protect_until(3, base) == date(2056, 5, 1)


def test_principal_classification_hierarchy() -> None:
    p0 = Principal(id=str(uuid4()), roles=("USER",), clearance_rank=0)
    p2 = Principal(id=str(uuid4()), roles=("USER",), clearance_rank=2, all_categories=True)

    assert p0.can_access_classification(0) is True
    assert p0.can_access_classification(1) is False
    assert p2.can_access_classification(0) is True
    assert p2.can_access_classification(2) is True
    assert p2.can_access_classification(3) is False


def test_envelope_encryption_and_tamper_detection() -> None:
    provider = LocalEnvelopeKeyProvider.from_secret("secret-kek-material-for-test")
    other = LocalEnvelopeKeyProvider.from_secret("different-secret")
    plaintext = b"%PDF-1.7\nConfidential test content\n%%EOF"

    blob, meta = encrypt_envelope(plaintext, provider, aad=b"doc-sha256")
    assert meta.enc_version == 1
    assert meta.key_id == "local-kek-v1"
    assert is_encrypted_envelope(blob)
    assert decrypt_envelope(blob, provider, aad=b"doc-sha256") == plaintext

    with pytest.raises(EnvelopeEncryptionError):
        decrypt_envelope(blob, provider, aad=b"wrong-aad")
    with pytest.raises(EnvelopeEncryptionError):
        decrypt_envelope(blob, other, aad=b"doc-sha256")
    with pytest.raises(EnvelopeEncryptionError):
        decrypt_envelope(blob, None, aad=b"doc-sha256")

    tampered = bytearray(blob)
    tampered[-1] ^= 0xFF
    with pytest.raises(EnvelopeEncryptionError):
        decrypt_envelope(bytes(tampered), provider, aad=b"doc-sha256")


def test_provenance_encryption_and_legacy_plaintext_compatibility(tmp_path: Path) -> None:
    provider = LocalEnvelopeKeyProvider.from_secret("env-kek-secret-2026")
    pdf_bytes = b"%PDF-1.7\nEncrypted PDF test\n%%EOF"
    plain_pdf_bytes = b"%PDF-1.7\nLegacy Plaintext PDF test\n%%EOF"

    enc_store = tmp_path / "enc_store"
    saved = save_immutable_pdf(pdf_bytes, enc_store / "originals", key_provider=provider)
    assert saved.envelope is not None
    assert saved.envelope.enc_version == 1
    on_disk = saved.path.read_bytes()
    assert is_encrypted_envelope(on_disk)
    assert not on_disk.startswith(b"%PDF-")

    loaded = read_immutable_pdf(
        enc_store,
        f"originals/{saved.sha256}.pdf",
        saved.sha256,
        max_bytes=1024 * 1024,
        key_provider=provider,
    )
    assert loaded == pdf_bytes
    verify_immutable_pdf(
        enc_store,
        f"originals/{saved.sha256}.pdf",
        saved.sha256,
        max_bytes=1024 * 1024,
        key_provider=provider,
    )
    with pytest.raises(ValueError, match="PDF_STORAGE_CONFLICT"):
        read_immutable_pdf(
            enc_store,
            f"originals/{saved.sha256}.pdf",
            saved.sha256,
            max_bytes=1024 * 1024,
            key_provider=LocalEnvelopeKeyProvider.from_secret("wrong-key"),
        )

    # Backwards compatibility: enc_version=0 plaintext files still read with key_provider active.
    legacy = save_immutable_pdf(plain_pdf_bytes, enc_store / "originals", key_provider=None)
    assert legacy.envelope is None
    assert legacy.path.read_bytes() == plain_pdf_bytes
    assert (
        read_immutable_pdf(
            enc_store,
            f"originals/{legacy.sha256}.pdf",
            legacy.sha256,
            max_bytes=1024 * 1024,
            key_provider=provider,
        )
        == plain_pdf_bytes
    )

    src_bytes = b"Tai lieu Word/TXT duoc ma hoa"
    src_digest = save_source_file(src_bytes, "txt", enc_store / "sources", key_provider=provider)
    assert is_encrypted_envelope((enc_store / "sources" / f"{src_digest}.txt").read_bytes())
    assert (
        read_immutable_source(
            enc_store,
            "txt",
            src_digest,
            max_bytes=1024 * 1024,
            key_provider=provider,
        )
        == src_bytes
    )


def test_result_set_store_locks_to_clearance_rank() -> None:
    store = ResultSetStore(ttl_seconds=300)
    uid = str(uuid4())
    now = time.monotonic()
    entry = ResultSet(
        id="rs-1",
        principal_id=uid,
        created=now,
        expires=now + 300.0,
        query="bao mat",
        as_of=date.today(),
        display="default",
        candidates=[],
        effectivity={},
        node_effectivity={},
        groups={},
        summary={},
        lookup_revision=1,
        allowed_documents=frozenset(),
        clearance_rank=2,
    )
    store.put(entry)
    assert store.get("rs-1", uid, clearance_rank=1) is None
    assert store.get("rs-1", uid, clearance_rank=2) is entry
    assert store.get("rs-1", uid, clearance_rank=3) is None


def test_max_ai_classification_rank_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_dir = str(tmp_path / "store")
    monkeypatch.setenv("EVIDENCE_DOCUMENT_STORE_ROOT", store_dir)
    monkeypatch.setenv("DEV_ALLOW_IN_MEMORY_STORE", "true")
    monkeypatch.delenv("EVIDENCE_MAX_AI_CLASSIFICATION_RANK", raising=False)
    s_default = Settings.from_env()
    assert s_default.max_ai_classification_rank == 3
    s_bad = replace(s_default, max_ai_classification_rank=5)
    with pytest.raises(ValueError, match="EVIDENCE_MAX_AI_CLASSIFICATION_RANK"):
        s_bad.validate_runtime()


@asynccontextmanager
async def _temp_pg_schema() -> Any:
    assert DSN is not None
    schema = f"test_sec_{uuid4().hex[:12]}"
    admin_conn = await asyncpg.connect(DSN)
    await admin_conn.execute(f'CREATE SCHEMA "{schema}"')
    await admin_conn.close()
    pool = await asyncpg.create_pool(
        DSN,
        min_size=1,
        max_size=4,
        server_settings={"search_path": f"{schema},public"},
    )
    try:
        async with pool.acquire() as conn:
            applied = await apply_migrations(conn)
            assert "0021_rls_and_security_audit.sql" in applied
        yield pool, schema
    finally:
        await pool.close()
        cleanup = await asyncpg.connect(DSN)
        await cleanup.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await cleanup.close()


async def _seed_approved_doc(
    conn: Any,
    *,
    category_id: Any,
    reviewer_id: Any,
    curator_id: Any,
    title: str,
    level: ClassificationLevel,
    explicit_acl_only: bool = False,
) -> tuple[Any, Any, Any]:
    doc_id = uuid4()
    ver_id = uuid4()
    page_id = uuid4()
    span_id = uuid4()
    node_id = uuid4()
    sha = uuid4().hex + uuid4().hex
    quote = f"Nội dung pháp quy {title} ({level.value})."
    _, rank = normalize_classification(level.value, allow_legacy=False)

    await conn.execute(
        """INSERT INTO documents
           (id, doc_type, title, document_number, issuing_body,
            classification_level, classification_rank, classification_state, explicit_acl_only)
           VALUES ($1, 'decree', $2, $3, 'Chính phủ', $4, $5, 'active', $6)""",
        doc_id,
        title,
        f"01/{doc_id.hex[:6]}",
        level.value,
        rank,
        explicit_acl_only,
    )
    await conn.execute(
        """INSERT INTO document_versions
           (id, document_id, version_number, original_file_path, original_file_sha256,
            original_filename, review_status, submitted_by, reviewed_by, reviewed_at,
            review_note, native_text_fingerprint_v1)
           VALUES ($1, $2, 1, $3, $4, 'doc.pdf', 'approved', $5, $6, now(), 'ok', $7)""",
        ver_id,
        doc_id,
        f"originals/{sha}.pdf",
        sha,
        curator_id,
        reviewer_id,
        doc_id.hex + doc_id.hex,
    )
    await conn.execute(
        """INSERT INTO source_provenance
           (document_version_id, verified_at, authenticity_reviewer, fetched_checksum)
           VALUES ($1, now(), $2, $3)""",
        ver_id,
        reviewer_id,
        sha,
    )
    await conn.execute(
        """INSERT INTO source_pages
           (id, document_version_id, page_number, width, height, rotation,
            extraction_method, text_quality, text_original)
           VALUES ($1, $2, 1, 595, 842, 0, 'native_pdf', 'usable', $3)""",
        page_id,
        ver_id,
        quote,
    )
    await conn.execute(
        """INSERT INTO source_spans (id, page_id, original_offset, original_length, text_original)
           VALUES ($1, $2, 0, $3, $4)""",
        span_id,
        page_id,
        len(quote),
        quote,
    )
    await conn.execute(
        """INSERT INTO document_nodes
           (id, document_id, document_version_id, node_type, label_original, citation_label,
            path, text_original, text_indexed, text_normalized, text_folded,
            page_start, page_end, source_span_id, parse_confidence, review_status)
           VALUES ($1, $2, $3, 'article', 'Điều 1', 'Điều 1', '1',
                   $4, $4, $4, $4, 1, 1, $5, 0.95, 'approved')""",
        node_id,
        doc_id,
        ver_id,
        quote,
        span_id,
    )
    await conn.execute(
        "INSERT INTO document_categories (document_id, category_id) VALUES ($1, $2)",
        doc_id,
        category_id,
    )
    return doc_id, ver_id, node_id


@pytest.mark.asyncio
@pytest.mark.skipif(not DSN, reason="EVIDENCE_TEST_DATABASE_URL is not set")
async def test_pg_4x4_matrix_rls_all_categories_explicit_acl_and_audit(tmp_path: Path) -> None:
    async with _temp_pg_schema() as (pool, schema):
        actor = uuid4()
        cat_a = await create_category(pool, actor_id=actor, code="CAT_A", name="Lĩnh vực A")
        cat_b = await create_category(pool, actor_id=actor, code="CAT_B", name="Lĩnh vực B")
        cat_a_id = UUID(str(cat_a["id"]))
        cat_b_id = UUID(str(cat_b["id"]))

        u0 = await create_or_update_user(
            pool,
            actor_id=actor,
            username="user_thuong",
            display_name="User 0",
            password="StrongPass!2026_0",
            roles=["USER"],
            category_ids=[cat_a_id],
            clearance_rank=0,
            all_categories=False,
            must_change_password=False,
        )
        u1 = await create_or_update_user(
            pool,
            actor_id=actor,
            username="user_mat",
            display_name="User 1",
            password="StrongPass!2026_1",
            roles=["USER", "CURATOR"],
            category_ids=[cat_a_id],
            clearance_rank=1,
            all_categories=False,
            must_change_password=False,
        )
        u2 = await create_or_update_user(
            pool,
            actor_id=actor,
            username="user_toimat",
            display_name="User 2",
            password="StrongPass!2026_2",
            roles=["USER"],
            category_ids=[],
            clearance_rank=2,
            all_categories=True,
            must_change_password=False,
        )
        u3 = await create_or_update_user(
            pool,
            actor_id=actor,
            username="user_tuyetmat",
            display_name="User 3",
            password="StrongPass!2026_3",
            roles=["USER", "REVIEWER"],
            category_ids=[],
            review_category_ids=[cat_a_id, cat_b_id],
            clearance_rank=3,
            all_categories=True,
            must_change_password=False,
        )
        low_reviewer = await create_or_update_user(
            pool,
            actor_id=actor,
            username="rev_low",
            display_name="Low Reviewer",
            password="StrongPass!2026_R",
            roles=["REVIEWER"],
            category_ids=[cat_a_id],
            review_category_ids=[cat_a_id],
            clearance_rank=1,
            must_change_password=False,
        )
        u0_id, u1_id, u2_id, u3_id = (
            UUID(str(u0["id"])),
            UUID(str(u1["id"])),
            UUID(str(u2["id"])),
            UUID(str(u3["id"])),
        )
        rev_low_id = UUID(str(low_reviewer["id"]))

        async with pool.acquire() as conn, conn.transaction():
            await set_system_security_context(conn)
            d0, _, _n0 = await _seed_approved_doc(
                conn, category_id=cat_a_id, reviewer_id=u3_id, curator_id=u1_id,
                title="Văn bản Thường", level=ClassificationLevel.THUONG,
            )
            d1, _, n1 = await _seed_approved_doc(
                conn, category_id=cat_a_id, reviewer_id=u3_id, curator_id=u1_id,
                title="Văn bản Mật", level=ClassificationLevel.MAT,
            )
            d2, _, n2 = await _seed_approved_doc(
                conn, category_id=cat_b_id, reviewer_id=u3_id, curator_id=u1_id,
                title="Văn bản Tối mật", level=ClassificationLevel.TOI_MAT,
            )
            d3, _, n3 = await _seed_approved_doc(
                conn, category_id=cat_b_id, reviewer_id=u3_id, curator_id=u1_id,
                title="Văn bản Tuyệt mật", level=ClassificationLevel.TUYET_MAT,
            )
            d_explicit, _, _ = await _seed_approved_doc(
                conn, category_id=cat_a_id, reviewer_id=u3_id, curator_id=u1_id,
                title="Văn bản Mật Đích Danh", level=ClassificationLevel.MAT,
                explicit_acl_only=True,
            )

            expected = {
                u0_id: {d0},
                u1_id: {d0, d1},
                u2_id: {d0, d1, d2},
                u3_id: {d0, d1, d2, d3},
            }
            for uid, want_ids in expected.items():
                await set_user_security_context(conn, uid)
                visible = {
                    row["id"]
                    for row in await conn.fetch(
                        "SELECT id FROM documents WHERE app_document_readable(id)"
                    )
                }
                assert visible == want_ids

            u0_cats = {
                UUID(item["id"])
                for item in await list_authorized_categories(pool, principal_id=u0_id)
            }
            u2_cats = {
                UUID(item["id"])
                for item in await list_authorized_categories(pool, principal_id=u2_id)
            }
            assert u0_cats == {cat_a_id}
            assert u2_cats == {cat_a_id, cat_b_id}

            await set_system_security_context(conn)
            await conn.execute(
                """INSERT INTO document_acl
                   (document_id, user_id, can_query, granted_by, expires_at)
                   VALUES ($1, $2, TRUE, $3, $4)""",
                d_explicit,
                u2_id,
                u3_id,
                datetime.now(UTC) + timedelta(days=1),
            )
            await set_user_security_context(conn, u2_id)
            assert bool(
                await conn.fetchval("SELECT app_document_readable($1)", d_explicit)
            ) is True

            await set_system_security_context(conn)
            await conn.execute(
                "UPDATE document_acl SET expires_at = $3 WHERE document_id = $1 AND user_id = $2",
                d_explicit,
                u2_id,
                datetime.now(UTC) - timedelta(minutes=1),
            )
            await set_user_security_context(conn, u2_id)
            assert bool(
                await conn.fetchval("SELECT app_document_readable($1)", d_explicit)
            ) is False

            role_name = f"app_nobypass_{schema[-6:]}"
            await set_system_security_context(conn)
            await conn.execute(
                f"""DO $$
                BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role_name}') THEN
                    CREATE ROLE {role_name} NOLOGIN NOSUPERUSER NOBYPASSRLS;
                  END IF;
                END $$;"""
            )
            await conn.execute(f'GRANT USAGE ON SCHEMA "{schema}" TO {role_name}')
            await conn.execute(
                f'GRANT SELECT ON ALL TABLES IN SCHEMA "{schema}" TO {role_name}'
            )
            await conn.execute(f"SET LOCAL ROLE {role_name}")
            await set_user_security_context(conn, u1_id)
            rls_docs = {row["id"] for row in await conn.fetch("SELECT id FROM documents")}
            rls_nodes = {
                row["document_id"]
                for row in await conn.fetch("SELECT document_id FROM document_nodes")
            }
            assert rls_docs == {d0, d1}
            assert rls_nodes == {d0, d1}
            await conn.execute("RESET ROLE")

            await set_staff_security_context(conn, u0_id)
            dups_u0 = await find_content_matches(
                conn, fingerprint=d1.hex + d1.hex, viewer_id=u0_id, lock=False,
            )
            assert dups_u0 == []
            await set_staff_security_context(conn, u1_id)
            dups_u1 = await find_content_matches(
                conn, fingerprint=d1.hex + d1.hex, viewer_id=u1_id, lock=False,
            )
            assert len(dups_u1) == 1

        assert await get_authorized_citation(
            pool, principal_id=u1_id, citation_id=f"ev_{n2}", as_of_date=date.today()
        ) is None
        cit = await get_authorized_citation(
            pool, principal_id=u1_id, citation_id=f"ev_{n1}", as_of_date=date.today()
        )
        assert cit is not None
        assert cit.classification_level == "MAT"
        assert cit.classification_rank == 1
        assert await get_authorized_citation(
            pool, principal_id=u2_id, citation_id=f"ev_{n3}", as_of_date=date.today()
        ) is None

        async with pool.acquire() as conn, conn.transaction():
            await set_system_security_context(conn)
            pv_id = uuid4()
            await conn.execute(
                """INSERT INTO document_versions
                   (id, document_id, original_file_path, original_file_sha256, original_filename,
                    review_status, submitted_by, version_number)
                   VALUES ($1, $2, 'originals/' || $3 || '.pdf', $3, 'p.pdf',
                           'pending_review', $4, 2)""",
                pv_id,
                d2,
                uuid4().hex + uuid4().hex,
                u1_id,
            )
        with pytest.raises(ReviewError, match="CLASSIFICATION_EXCEEDS_CLEARANCE"):
            await approve_document_version(
                pool,
                store_root=tmp_path,
                max_bytes=1024,
                version_id=pv_id,
                reviewer_id=rev_low_id,
                category_ids=[cat_b_id],
                review_note="test",
            )

        logged = await login(
            pool, username="user_toimat", password="StrongPass!2026_2", ttl_seconds=3600
        )
        sess = await resolve_token(pool, logged.token)
        assert sess is not None and sess.clearance_rank == 2
        await create_or_update_user(
            pool,
            actor_id=actor,
            username="user_toimat",
            display_name="User 2",
            password=None,
            roles=["USER"],
            category_ids=[],
            clearance_rank=0,
            all_categories=False,
            must_change_password=False,
        )
        assert await resolve_token(pool, logged.token) is None

        async with pool.acquire() as conn:
            chain_ok = await verify_audit_chain(conn)
            assert chain_ok["valid"] is True


@pytest.mark.asyncio
@pytest.mark.skipif(not DSN, reason="EVIDENCE_TEST_DATABASE_URL is not set")
async def test_patch_classification_returns_200_and_updates_rank() -> None:
    """L13/L35 regression: changing classification must not hit a 500.

    The update statement used $3 for both a smallint column and a CASE comparison,
    which asyncpg rejected as "inconsistent types deduced for parameter $3".
    """

    async with _temp_pg_schema() as (pool, _schema):
        actor = uuid4()
        category = await create_category(pool, actor_id=actor, code="CLS_PATCH", name="M")
        category_id = UUID(str(category["id"]))
        curator = UUID(str((await create_or_update_user(
            pool, actor_id=actor, username="cls-curator", display_name="Curator",
            password="Fake-pass-1!", roles=["CURATOR"], category_ids=[category_id],
            must_change_password=False,
        ))["id"]))
        reviewer = UUID(str((await create_or_update_user(
            pool, actor_id=actor, username="cls-reviewer", display_name="Reviewer",
            password="Fake-pass-1!", roles=["REVIEWER"], category_ids=[category_id],
            review_category_ids=[category_id], must_change_password=False,
        ))["id"]))
        async with pool.acquire() as conn:
            document_id, version_id, _node_id = await _seed_approved_doc(
                conn,
                category_id=category_id,
                reviewer_id=reviewer,
                curator_id=curator,
                title="Văn bản đổi độ mật",
                level=ClassificationLevel.THUONG,
            )
            revision = await conn.fetchval(
                "SELECT source_review_revision FROM document_versions WHERE id=$1",
                version_id,
            )
        principal = Principal(
            id=str(curator), roles=frozenset({"CURATOR"}), clearance_rank=3,
        )
        result = await change_version(
            pool, principal, document_id, version_id,
            revision=int(revision),
            changes={"classification_level": "MAT"},
            ocr_page=None,
            prepared=None,
            as_of=date.today(),
        )
        assert result["classification_level"] == "MAT"
        assert result["classification_rank"] == 1
        async with pool.acquire() as conn:
            level, rank = await conn.fetchrow(
                "SELECT classification_level, classification_rank FROM documents WHERE id=$1",
                document_id,
            )
        assert (level, rank) == ("MAT", 1)


@pytest.mark.asyncio
@pytest.mark.skipif(not DSN, reason="EVIDENCE_TEST_DATABASE_URL is not set")
async def test_new_version_inherits_effective_and_publication_dates(tmp_path: Path) -> None:
    """L20 regression: a resubmitted file keeps the effective/publication dates."""

    from io import BytesIO

    import pypdfium2

    async with _temp_pg_schema() as (pool, _schema):
        actor = uuid4()
        category = await create_category(pool, actor_id=actor, code="EFF_DATES", name="E")
        category_id = UUID(str(category["id"]))
        curator = UUID(str((await create_or_update_user(
            pool, actor_id=actor, username="dates-curator", display_name="Curator",
            password="Fake-pass-1!", roles=["CURATOR"], category_ids=[category_id],
            must_change_password=False,
        ))["id"]))
        reviewer = UUID(str((await create_or_update_user(
            pool, actor_id=actor, username="dates-reviewer", display_name="Reviewer",
            password="Fake-pass-1!", roles=["REVIEWER"], category_ids=[category_id],
            review_category_ids=[category_id], must_change_password=False,
        ))["id"]))
        async with pool.acquire() as conn:
            document_id, version_id, _node_id = await _seed_approved_doc(
                conn,
                category_id=category_id,
                reviewer_id=reviewer,
                curator_id=curator,
                title="Văn bản giữ ngày hiệu lực",
                level=ClassificationLevel.THUONG,
            )
            await conn.execute(
                "UPDATE document_versions SET effective_from=$2, publication_date=$3 WHERE id=$1",
                version_id, date(2026, 2, 1), date(2026, 1, 15),
            )
            revision = await conn.fetchval(
                "SELECT source_review_revision FROM document_versions WHERE id=$1",
                version_id,
            )
        output = BytesIO()
        pdf = pypdfium2.PdfDocument.new()
        page = pdf.new_page(595, 842)
        page.close()
        pdf.save(output)
        pdf.close()
        pages = [ExtractedPage(
            1, 595, 842, 0, "Điều 1. Nội dung mới của bản thay thế.", (), "native_pdf", "usable",
        )]
        principal = Principal(
            id=str(curator), roles=frozenset({"CURATOR"}), clearance_rank=0,
        )
        created = await persist_draft(
            PreparedDraft(
                output.getvalue(),
                __import__("hashlib").sha256(output.getvalue()).hexdigest(),
                pages,
                parse_legal_tree(pages),
            ),
            pool=pool,
            store_root=tmp_path,
            title="Bản thay thế",
            doc_type="decree",
            original_filename="ban-moi.pdf",
            existing_document=(document_id, int(revision), principal),
        )
        async with pool.acquire() as conn:
            dates = await conn.fetchrow(
                "SELECT effective_from, publication_date FROM document_versions WHERE id=$1",
                created.document_version_id,
            )
        assert dates["effective_from"] == date(2026, 2, 1)
        assert dates["publication_date"] == date(2026, 1, 15)
