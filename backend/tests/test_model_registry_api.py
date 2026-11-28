"""Model Registry Admin API on PostgreSQL: local-only profiles, LAN auth token, checks.

The model server is a mock transport; nothing leaves the machine.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import asyncpg
import httpx
import pytest

from app.admin_services import (
    AdminServiceError,
    create_or_update_user,
    list_model_registry,
    upsert_model_profile,
)
from app.main import create_app
from app.migrations.runner import apply_migrations
from app.model_registry.profiles import OperatingMode
from app.model_registry.runtime import EndpointPolicy, RegistryRuntime

DSN = os.environ.get("EVIDENCE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="No disposable PostgreSQL configured")
KEY = "local-token-invented-98765"
GENERATION = ["answer", "summarize", "expand", "relation", "label", "rerank"]
LAN_ENDPOINT = "http://192.168.1.50:8000/v1"
POLICY = EndpointPolicy(
    allowed_lan_endpoints=frozenset({LAN_ENDPOINT}),
    local_ai_token=KEY,
    timeout_seconds=5,
)


class ModelServer:
    def __init__(self) -> None:
        self.models = ["model-a"]
        self.seen_keys: list[str | None] = []
        self.require_token = True

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.seen_keys.append(request.headers.get("authorization"))
        if self.require_token and request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, request=request)
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                request=request,
                json={"data": [{"id": name} for name in self.models]},
            )
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )


def body(profile_id: str = "lan-1", **changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "profile_id": profile_id,
        "adapter": "vllm_local",
        "endpoint": LAN_ENDPOINT,
        "model_id": "model-a",
        "capabilities": GENERATION[:5],
        "privacy_zone": "internal",
        "revision": "v1",
        "provider_approved": True,
        "params": {"json_mode": True, "max_tokens": 512},
    }
    payload.update(changes)
    return payload


@pytest.fixture
async def client(tmp_path: Path):
    assert DSN
    schema = "test_registry_api_" + uuid4().hex
    admin_connection = await asyncpg.connect(DSN)
    await admin_connection.execute(f'CREATE SCHEMA "{schema}"')
    await admin_connection.close()
    pool = await asyncpg.create_pool(
        DSN,
        min_size=1,
        max_size=4,
        server_settings={"search_path": f"{schema},public"},
    )
    try:
        async with pool.acquire() as connection:
            await apply_migrations(connection)
        for name, roles in (("sysadmin", ["SYS_ADMIN"]), ("reader", ["USER"])):
            await create_or_update_user(
                pool,
                actor_id=uuid4(),
                username=name,
                display_name=name,
                password="RegistryPassword!2026",
                roles=roles,
                category_ids=[],
                must_change_password=False,
            )
        server = ModelServer()
        runtime = RegistryRuntime(
            pool,
            mode=OperatingMode.LOCAL,
            attempt_limit=2,
            policy=POLICY,
            transport=httpx.MockTransport(server.handler),
        )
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
        app.state.ai_runtime = runtime
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as http:
            async def token(name: str) -> dict[str, str]:
                response = await http.post(
                    "/api/v1/auth/login",
                    json={"username": name, "password": "RegistryPassword!2026", "client": "web"},
                )
                assert response.status_code == 200
                return {"Authorization": f"Bearer {response.json()['access_token']}"}

            yield http, await token("sysadmin"), await token("reader"), pool, server
    finally:
        await pool.close()
        cleanup = await asyncpg.connect(DSN)
        await cleanup.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await cleanup.close()


async def _dump(pool: Any) -> str:
    """Every text the database holds about models, audit included."""

    async with pool.acquire() as connection:
        parts = [
            str(
                await connection.fetchval(
                    f"SELECT coalesce(string_agg(row_to_json(t)::text, ' '), '') FROM {table} t"
                )
            )
            for table in ("model_profiles", "providers", "audit_events", "stage_routes")
        ]
    return " ".join(parts)


async def test_local_profile_uses_env_token_and_no_secret_store(client) -> None:
    http, admin, _, pool, server = client
    saved = await http.post("/api/v1/admin/model-registry", headers=admin, json=body())
    assert saved.status_code == 201 and saved.json()["status"] == "saved_unverified"
    registry = (await http.get("/api/v1/admin/model-registry", headers=admin)).json()
    assert registry["effective_mode"] == "LOCAL"
    assert "secret_store" not in registry
    profile = registry["profiles"][0]
    assert "secret_ref" not in profile and profile["capabilities"] == GENERATION[:5]
    checked = await http.post("/api/v1/admin/model-registry/lan-1/test", headers=admin)
    assert checked.json()["health"] == "ready"
    assert f"Bearer {KEY}" in server.seen_keys
    everything = await _dump(pool) + json.dumps(registry) + saved.text
    assert KEY not in everything, "runtime token exists only in process env"


async def test_rejects_public_privacy_zone_and_mixed_stages(client) -> None:
    http, admin, _, _, _ = client
    public_res = await http.post(
        "/api/v1/admin/model-registry",
        headers=admin,
        json=body(privacy_zone="public"),
    )
    assert public_res.status_code == 422
    refused = await http.post(
        "/api/v1/admin/model-registry",
        headers=admin,
        json=body(adapter="not-an-adapter"),
    )
    assert refused.status_code == 422
    mixed = await http.post(
        "/api/v1/admin/model-registry",
        headers=admin,
        json=body(capabilities=["answer", "embedding"]),
    )
    assert mixed.status_code == 422 and mixed.json()["code"] == "MODEL_STAGE_UNSUPPORTED"


async def test_only_administrators_manage_and_test_models(client) -> None:
    http, _, reader, _, _ = client
    for call in (
        http.post("/api/v1/admin/model-registry/test", headers=reader, json=body()),
        http.post("/api/v1/admin/model-registry/lan-1/test", headers=reader),
        http.post("/api/v1/admin/model-registry", headers=reader, json=body()),
    ):
        assert (await call).status_code == 403


async def test_draft_check_stores_nothing_and_reports_codes(client) -> None:
    http, admin, _, pool, server = client
    ok = await http.post("/api/v1/admin/model-registry/test", headers=admin, json=body())
    assert ok.status_code == 200 and ok.json()["usable"] and ok.json()["ok"]
    assert [c["id"] for c in ok.json()["checks"]][:3] == ["config", "connect", "model"]
    server.models = ["only-other"]
    missing = await http.post("/api/v1/admin/model-registry/test", headers=admin, json=body())
    assert missing.json()["checks"][-1]["code"] == "MODEL_NOT_FOUND"
    assert missing.json()["models"] == ["only-other"]
    blocked = await http.post(
        "/api/v1/admin/model-registry/test",
        headers=admin,
        json=body(endpoint="https://not-allowed.example.test/v1"),
    )
    assert blocked.json()["checks"][0] == {
        "id": "config",
        "status": "fail",
        "code": "AI_LOCAL_ENDPOINT_DENIED",
    }
    bad_roles = await http.post(
        "/api/v1/admin/model-registry/test",
        headers=admin,
        json=body(capabilities=["embedding", "answer"]),
    )
    assert bad_roles.status_code == 422
    registry = (await http.get("/api/v1/admin/model-registry", headers=admin)).json()
    assert registry["profiles"] == []
    assert KEY not in await _dump(pool)


async def test_saved_check_records_the_health_the_runtime_requires(client) -> None:
    http, admin, _, _, server = client
    await http.post("/api/v1/admin/model-registry", headers=admin, json=body())
    first = (await http.post("/api/v1/admin/model-registry/lan-1/test", headers=admin)).json()
    assert first["status"] == "ready" and first["health"] == "ready" and first["usable"]
    listed = (await http.get("/api/v1/admin/model-registry", headers=admin)).json()
    assert listed["profiles"][0]["health"] == "ready"
    server.models = []
    gone = (await http.post("/api/v1/admin/model-registry/lan-1/test", headers=admin)).json()
    assert gone["health"] == "unhealthy" and gone["status"] == "unhealthy"
    # Editing the profile resets its health: it must be checked again before use.
    await http.post(
        "/api/v1/admin/model-registry",
        headers=admin,
        json=body(model_id="model-b"),
    )
    after = (await http.get("/api/v1/admin/model-registry", headers=admin)).json()
    assert after["profiles"][0]["health"] == "unknown"
    unapproved = body("lan-2", provider_approved=False)
    await http.post("/api/v1/admin/model-registry", headers=admin, json=unapproved)
    result = (await http.post("/api/v1/admin/model-registry/lan-2/test", headers=admin)).json()
    assert result["status"] == "unapproved" and result["health"] == "unknown"
    assert not result["usable"]
    missing = (await http.post("/api/v1/admin/model-registry/none/test", headers=admin)).json()
    assert missing["status"] == "not_configured"


async def test_multi_role_profile_is_assignable_and_single_role_profiles_work(client) -> None:
    http, admin, _, pool, _ = client
    async with pool.acquire() as connection:
        actor = await connection.fetchval("SELECT id FROM users WHERE username = 'sysadmin'")
    await upsert_model_profile(
        pool,
        actor_id=actor,
        profile_id="legacy-summarize",
        adapter="ollama_local",
        endpoint="http://127.0.0.1:11434/v1",
        model_id="legacy-model",
        capabilities=["summarize"],
        privacy_zone="internal",
        revision="r1",
        fallback=[],
        provider_approved=True,
        params={"max_tokens": 1024, "response_format": {"type": "json_object"}},
    )
    local = body(
        "local-1",
        adapter="vllm_local",
        endpoint="http://127.0.0.1:8000/v1",
        privacy_zone="internal",
        capabilities=GENERATION,
    )
    created = await http.post("/api/v1/admin/model-registry", headers=admin, json=local)
    assert created.status_code == 201
    for stage in ("answer", "summarize", "label"):
        routed = await http.post(
            "/api/v1/admin/model-registry/routes",
            headers=admin,
            json={"mode": "LOCAL", "stage": stage, "profile_id": "local-1", "fallback": []},
        )
        assert routed.status_code == 200, routed.text
    wrong = await http.post(
        "/api/v1/admin/model-registry/routes",
        headers=admin,
        json={"mode": "LOCAL", "stage": "answer", "profile_id": "legacy-summarize", "fallback": []},
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "MODEL_CAPABILITY_UNAVAILABLE"
    api_route = await http.post(
        "/api/v1/admin/model-registry/routes",
        headers=admin,
        json={"mode": "API", "stage": "answer", "profile_id": "local-1", "fallback": []},
    )
    assert api_route.status_code == 422
    registry = await list_model_registry(pool)
    legacy = next(p for p in registry["profiles"] if p["profile_id"] == "legacy-summarize")
    assert legacy["capabilities"] == ["summarize"]
    assert legacy["params"] == {"max_tokens": 1024, "response_format": {"type": "json_object"}}
    with pytest.raises(AdminServiceError, match="MODEL_STAGE_UNSUPPORTED"):
        await upsert_model_profile(
            pool,
            actor_id=actor,
            profile_id="bad",
            adapter="ollama_local",
            endpoint="http://127.0.0.1:11434/v1",
            model_id="m",
            capabilities=["embedding", "label"],
            privacy_zone="internal",
            revision="r1",
            fallback=[],
        )
    with pytest.raises(AdminServiceError, match="MODEL_STAGE_UNSUPPORTED"):
        await upsert_model_profile(
            pool,
            actor_id=actor,
            profile_id="bad",
            adapter="ollama_local",
            endpoint="http://127.0.0.1:11434/v1",
            model_id="m",
            capabilities=["verify"],
            privacy_zone="internal",
            revision="r1",
            fallback=[],
        )
