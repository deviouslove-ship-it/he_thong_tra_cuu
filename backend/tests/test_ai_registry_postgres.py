"""PostgreSQL-backed verification for the local-only model registry and answer runtime."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import date
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
import pytest_asyncio

from app.admin_services import (
    AdminServiceError,
    list_model_registry,
    upsert_model_profile,
    upsert_stage_policy,
    upsert_stage_route,
)
from app.migrations.runner import apply_migrations
from app.model_registry.profiles import OperatingMode
from app.model_registry.runtime import EndpointPolicy, RegistryRuntime
from app.schemas import AnalyzeRequest, Scope, ScopeMode
from app.storage.authorized_search import PostgresAuthorizedNodeSearch
from app.workflow.ai_selection import ConfiguredSelection
from app.workflow.fixed_pipeline import FixedPipeline, PipelineDependencies

DSN = os.environ.get("EVIDENCE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DSN, reason="No disposable PostgreSQL/pgvector test database configured"
)
LAN_ENDPOINT = "http://192.168.1.50:8000/v1"


@pytest_asyncio.fixture
async def database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[Any, Any]]:
    """Create a disposable schema while keeping the connection string private."""

    monkeypatch.setenv("EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS", LAN_ENDPOINT)
    monkeypatch.setenv("EVIDENCE_AI_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("EVIDENCE_LOCAL_AI_TOKEN", "integration-test-key")

    assert DSN
    schema = "test_ai_registry_" + uuid4().hex
    connection = await asyncpg.connect(DSN)
    pool: asyncpg.Pool[Any] | None = None
    try:
        await connection.execute(f'CREATE SCHEMA "{schema}"')
        await connection.execute(f'SET search_path TO "{schema}", public')
        await apply_migrations(connection)
        pool = await asyncpg.create_pool(
            DSN,
            min_size=1,
            max_size=2,
            server_settings={"search_path": f"{schema},public"},
        )
        yield pool, connection
    finally:
        if pool is not None:
            await pool.close()
        with suppress(Exception):
            await connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await connection.close()


async def _insert_user(
    connection: Any,
    user_id: UUID,
    username: str,
    *,
    disabled: bool = False,
) -> None:
    await connection.execute(
        """INSERT INTO users
           (id, username, display_name, disabled_at)
           VALUES ($1, $2, $3, CASE WHEN $4 THEN now() ELSE NULL END)""",
        user_id,
        username,
        username.title(),
        disabled,
    )


async def _insert_document(
    connection: Any,
    *,
    category_id: UUID,
    document_number: str = "381/2026/NĐ-CP",
    classification_level: str = "THUONG",
    label: str = "Điều 3",
    quote: str = "Mức phụ cấp được xác định theo quy định tại Điều 3.",
) -> tuple[UUID, UUID]:
    document_id = uuid4()
    version_id = uuid4()
    node_id = uuid4()
    page_id = uuid4()
    span_id = uuid4()
    source_hash = hashlib.sha256(str(document_id).encode()).hexdigest()
    await connection.execute(
        """INSERT INTO documents
           (id, doc_type, title, document_number, classification_level)
           VALUES ($1, 'decree', 'Nghị định thử nghiệm', $2, $3)""",
        document_id,
        document_number,
        classification_level,
    )
    await connection.execute(
        "INSERT INTO document_categories (document_id, category_id) VALUES ($1, $2)",
        document_id,
        category_id,
    )
    await connection.execute(
        """INSERT INTO document_versions
           (id, document_id, version_number, original_file_path,
            original_file_sha256, original_filename, review_status)
           VALUES ($1, $2, 1, 'fixture.pdf', $3, 'fixture.pdf', 'approved')""",
        version_id,
        document_id,
        source_hash,
    )
    await connection.execute(
        """INSERT INTO source_provenance (document_version_id, verified_at)
           VALUES ($1, now())""",
        version_id,
    )
    await connection.execute(
        """INSERT INTO source_pages
           (id, document_version_id, page_number, width, height,
            extraction_method, text_quality, text_original)
           VALUES ($1, $2, 1, 595, 842, 'native_text', 'usable', $3)""",
        page_id,
        version_id,
        quote,
    )
    await connection.execute(
        """INSERT INTO source_spans
           (id, page_id, original_offset, original_length, text_original)
           VALUES ($1, $2, 0, $3, $4)""",
        span_id,
        page_id,
        len(quote),
        quote,
    )
    await connection.execute(
        """INSERT INTO document_nodes
           (id, document_id, document_version_id, node_type, label_original,
            path, text_original, text_indexed, text_normalized, text_folded,
            page_start, parse_confidence, review_status, source_span_id)
           VALUES ($1, $2, $3, 'article', $4, $4, $5, $5, $5, $5,
                   1, 0.95, 'approved', $6)""",
        node_id,
        document_id,
        version_id,
        label,
        quote,
        span_id,
    )
    return document_id, node_id


async def _insert_profile_without_admin(
    connection: Any,
    *,
    profile_id: str,
    capabilities: list[str],
) -> None:
    provider_id = await connection.fetchval(
        """INSERT INTO providers (adapter, endpoint, approved)
           VALUES ('openai_compatible', 'http://127.0.0.1:11434/v1', FALSE)
           RETURNING id"""
    )
    await connection.execute(
        """INSERT INTO model_profiles
           (profile_key, provider_id, model_id, revision, capabilities,
            privacy_zone, fallback)
           VALUES ($1, $2, 'unsupported-model', 'r1', $3::jsonb,
                   'internal', '[]'::jsonb)""",
        profile_id,
        provider_id,
        json.dumps(capabilities),
    )


async def _create_runtime_profile(
    pool: Any,
    *,
    actor_id: UUID,
    profile_id: str,
) -> None:
    await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id=profile_id,
        adapter="vllm_local",
        endpoint=LAN_ENDPOINT,
        model_id="integration-model",
        capabilities=["answer"],
        privacy_zone="internal",
        revision="integration-r1",
        fallback=[],
        provider_approved=True,
    )
    await upsert_stage_route(
        pool,
        actor_id=actor_id,
        mode="LOCAL",
        stage="answer",
        profile_id=profile_id,
        fallback=[],
    )


@pytest.mark.asyncio
async def test_admin_registry_persistence_and_route_guards(database: tuple[Any, Any]) -> None:
    pool, connection = database
    actor_id = uuid4()
    await _insert_user(connection, actor_id, "registry-admin")

    saved = await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id="local-answer",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="local-model",
        capabilities=["answer"],
        privacy_zone="internal",
        revision="local-r1",
        fallback=[],
        provider_approved=False,
    )
    assert saved["status"] == "saved_unverified"
    row = await connection.fetchrow(
        """SELECT p.approved, mp.health
           FROM model_profiles mp JOIN providers p ON p.id = mp.provider_id
           WHERE mp.profile_key = 'local-answer'"""
    )
    assert row is not None
    assert row["approved"] is False
    assert row["health"] == "unknown"

    with pytest.raises(AdminServiceError):
        await upsert_model_profile(
            pool,
            actor_id=actor_id,
            profile_id="bad-zone",
            adapter="openai_compatible",
            endpoint="https://api.example.test/v1",
            model_id="local-model",
            capabilities=["answer"],
            privacy_zone="public",
            revision="r1",
            fallback=[],
        )

    with pytest.raises(AdminServiceError) as unsupported_stage:
        await upsert_stage_route(
            pool,
            actor_id=actor_id,
            mode="LOCAL",
            stage="verify",
            profile_id="local-answer",
            fallback=[],
        )
    assert unsupported_stage.value.code == "MODEL_STAGE_UNSUPPORTED"

    await _insert_profile_without_admin(
        connection,
        profile_id="embedding-only",
        capabilities=["embedding"],
    )
    with pytest.raises(AdminServiceError) as bad_capability:
        await upsert_stage_route(
            pool,
            actor_id=actor_id,
            mode="LOCAL",
            stage="answer",
            profile_id="embedding-only",
            fallback=[],
        )
    assert bad_capability.value.code == "MODEL_CAPABILITY_UNAVAILABLE"

    await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id="local-fallback",
        adapter="llama_cpp_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="fallback-model",
        capabilities=["answer"],
        privacy_zone="internal",
        revision="r1",
        fallback=[],
    )
    await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id="restricted-fallback",
        adapter="llama_cpp_local",
        endpoint="http://127.0.0.1:11435/v1",
        model_id="restricted-model",
        capabilities=["answer"],
        privacy_zone="restricted",
        revision="r1",
        fallback=[],
    )
    with pytest.raises(AdminServiceError) as zone_mismatch:
        await upsert_stage_route(
            pool,
            actor_id=actor_id,
            mode="LOCAL",
            stage="answer",
            profile_id="restricted-fallback",
            fallback=["local-answer"],
        )
    assert zone_mismatch.value.code == "MODEL_FALLBACK_ZONE_MISMATCH"

    await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id="local-answer",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="local-model",
        capabilities=["answer"],
        privacy_zone="internal",
        revision="local-r1",
        fallback=["local-fallback"],
    )
    with pytest.raises(AdminServiceError) as fallback_cycle:
        await upsert_model_profile(
            pool,
            actor_id=actor_id,
            profile_id="local-fallback",
            adapter="llama_cpp_local",
            endpoint="http://127.0.0.1:11434/v1",
            model_id="fallback-model",
            capabilities=["answer"],
            privacy_zone="internal",
            revision="r1",
            fallback=["local-answer"],
        )
    assert fallback_cycle.value.code == "MODEL_FALLBACK_CYCLE"


@pytest.mark.asyncio
async def test_runtime_acl_probe_selection_and_pipeline(database: tuple[Any, Any]) -> None:
    pool, connection = database
    principal_id = uuid4()
    await _insert_user(connection, principal_id, "runtime-user")

    good_category = uuid4()
    await connection.execute(
        """INSERT INTO categories (id, name, code)
           VALUES ($1, 'Internal', 'INTERNAL')""",
        good_category,
    )
    await connection.execute(
        """INSERT INTO category_acl (category_id, user_id, can_query)
           VALUES ($1, $2, TRUE)""",
        good_category,
        principal_id,
    )
    good_document, _ = await _insert_document(connection, category_id=good_category)

    await _create_runtime_profile(pool, actor_id=principal_id, profile_id="lan-answer")
    calls: list[httpx.Request] = []

    def dispatch(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={"data": [{"id": "integration-model"}]},
                request=request,
            )
        body = json.loads(request.content)
        candidates = json.loads(body["messages"][1]["content"])["candidates"]
        selection = {"evidence_ids": [candidates[0]["id"]]}
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(selection)}}]},
            request=request,
        )

    runtime = RegistryRuntime(
        pool,
        OperatingMode.LOCAL,
        attempt_limit=2,
        policy=EndpointPolicy.from_env(),
        transport=httpx.MockTransport(dispatch),
    )
    probe = await runtime.probe("lan-answer")
    assert probe["status"] == "ready"
    assert probe["health"] == "ready"

    scope = Scope(
        scope_mode=ScopeMode.SELECTED,
        category_ids=[good_category],
        as_of_date=date(2026, 10, 26),
    )
    search = PostgresAuthorizedNodeSearch(pool)
    evidence = await search.search(
        principal_id=principal_id,
        scope=scope,
        query="Điều 3 381/2026/NĐ-CP",
    )
    assert len(evidence) == 1
    expected_id = evidence[0].evidence_id
    selected = await ConfiguredSelection(runtime)(
        "Điều 3 381/2026/NĐ-CP", evidence, principal_id=principal_id
    )
    assert selected.evidence_ids == [expected_id]
    assert [request.method for request in calls] == ["GET", "POST"]
    assert calls[0].url.path == "/v1/models"
    assert calls[1].url.path == "/v1/chat/completions"
    assert json.loads(calls[1].content)["model"] == "integration-model"
    expected_tok = os.environ["EVIDENCE_LOCAL_AI_TOKEN"]
    assert calls[1].headers.get("authorization") == f"Bearer {expected_tok}"

    pipeline = FixedPipeline(
        PipelineDependencies(
            search_authorized_nodes=search,
            select_evidence=ConfiguredSelection(runtime),
        ),
        llm_attempt_budget=2,
    )
    response = await pipeline.execute(
        AnalyzeRequest(question="Điều 3 381/2026/NĐ-CP quy định gì?", scope=scope),
        principal_id=principal_id,
    )
    assert response.ai_selection_applied is True
    assert response.evidence[0].evidence_id == expected_id
    assert response.evidence[0].quote_exact == "Mức phụ cấp được xác định theo quy định tại Điều 3."
    assert response.claims[0].text == response.evidence[0].quote_exact


@pytest.mark.asyncio
async def test_local_route_and_stage_policy_roundtrip(database: tuple[Any, Any]) -> None:
    pool, connection = database
    actor_id = uuid4()
    await _insert_user(connection, actor_id, "policy-admin")
    await upsert_model_profile(
        pool,
        actor_id=actor_id,
        profile_id="loc",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="local-model",
        capabilities=["answer"],
        privacy_zone="internal",
        revision="r1",
        fallback=[],
        provider_approved=True,
    )

    with pytest.raises(AdminServiceError):
        await upsert_stage_route(
            pool,
            actor_id=actor_id,
            mode="API",
            stage="answer",
            profile_id="loc",
            fallback=[],
        )

    await upsert_stage_route(
        pool,
        actor_id=actor_id,
        mode="LOCAL",
        stage="answer",
        profile_id="loc",
        fallback=[],
    )

    with pytest.raises(AdminServiceError) as too_many:
        await upsert_stage_policy(
            pool,
            actor_id=actor_id,
            mode="LOCAL",
            stage="answer",
            max_attempts=11,
            max_output_tokens=None,
            timeout_seconds=None,
            max_concurrency=None,
        )
    assert too_many.value.code == "INVALID_REQUEST"
    await upsert_stage_policy(
        pool,
        actor_id=actor_id,
        mode="LOCAL",
        stage="answer",
        max_attempts=4,
        max_output_tokens=256,
        timeout_seconds=8,
        max_concurrency=3,
    )

    registry = await list_model_registry(pool)
    route = next(item for item in registry["routes"] if item["mode"] == "LOCAL")
    assert route["profile_id"] == "loc"
    assert registry["stage_policies"][0]["max_attempts"] == 4
    assert {item["stage"] for item in registry["stages"]} >= {"answer", "summarize"}

    runtime = RegistryRuntime(
        pool, OperatingMode.LOCAL, attempt_limit=2, policy=EndpointPolicy.from_env()
    )
    plan = await runtime._load_plan("answer")
    assert plan is not None
    assert [item.profile_id for item in plan.candidates] == ["loc"]
    assert plan.policy.max_attempts == 4 and plan.policy.max_output_tokens == 256
