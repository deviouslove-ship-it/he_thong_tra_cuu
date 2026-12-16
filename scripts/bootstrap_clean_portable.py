"""Idempotent first-run bootstrap for clean offline Evidence RAG Portable packages.

Creates:
- All database migrations (0001..latest)
- Standard 31 Vietnamese document categories (from DOC_TYPE_SPECS)
- Four starter accounts (admin, curator, reviewer, chuyenvien) with password change forced
- Local Ollama profiles (qwen3.5:4b + qwen3-embedding:0.6b), stage routes, report policy
  (timeout <= 120s, max_output_tokens <= 8192), and initial active 1024-dim HNSW index.

Re-running on an already initialized database never resets passwords, ACLs, categories,
or administrator-customized AI profiles.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if BACKEND_DIR.is_dir() and str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.admin_services import (  # noqa: E402
    create_category,
    create_or_update_user,
    upsert_model_profile,
    upsert_stage_policy,
    upsert_stage_route,
)
from app.documents.doc_types import DOC_TYPE_SPECS  # noqa: E402
from app.migrations.runner import apply_migrations  # noqa: E402
from app.model_registry.profiles import OperatingMode  # noqa: E402
from app.model_registry.runtime import EndpointPolicy, RegistryRuntime  # noqa: E402
from app.storage.embeddings import (  # noqa: E402
    active_index,
    activate_index,
    ensure_vector_index,
    open_index,
)
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.security_context import set_system_security_context  # noqa: E402


async def bootstrap_clean() -> dict[str, object]:
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError("DATABASE_URL is required")
    ollama_port = int(os.environ.get("EVIDENCE_OLLAMA_PORT", "21434").strip() or "21434")
    ollama_endpoint = f"http://127.0.0.1:{ollama_port}/v1"
    gen_model = os.environ.get("EVIDENCE_PORTABLE_GEN_MODEL", "qwen3.5:4b").strip()
    embed_model = os.environ.get("EVIDENCE_PORTABLE_EMBED_MODEL", "qwen3-embedding:0.6b").strip()
    embed_dims = int(os.environ.get("EVIDENCE_PORTABLE_EMBED_DIMS", "1024").strip() or "1024")
    probe_models = os.environ.get("EVIDENCE_PORTABLE_PROBE_MODELS", "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    pool = await create_pool(dsn)
    created_categories = 0
    created_users = 0
    profiles_created = 0
    routes_created = 0
    probed: dict[str, str] = {}
    index_activated = False

    try:
        async with pool.acquire() as conn:
            await apply_migrations(conn)
            user_count = int(await conn.fetchval("SELECT count(*) FROM users") or 0)
            profile_count = int(await conn.fetchval("SELECT count(*) FROM model_profiles") or 0)

        actor = uuid4()

        if user_count == 0:
            password = os.environ.get("EVIDENCE_BOOTSTRAP_PASSWORD", "").strip()
            if not password:
                raise RuntimeError("EVIDENCE_BOOTSTRAP_PASSWORD is required on first bootstrap")

            category_ids: list[UUID] = []
            seen_codes: set[str] = set()
            for spec in DOC_TYPE_SPECS:
                if spec.category_code in seen_codes:
                    continue
                seen_codes.add(spec.category_code)
                cat = await create_category(
                    pool,
                    actor_id=actor,
                    code=spec.category_code,
                    name=spec.category_name,
                )
                category_ids.append(UUID(cat["id"]))
                created_categories += 1

            starter_users: list[tuple[str, str, list[str], list[UUID], list[UUID]]] = [
                ("admin", "Quản trị hệ thống", ["SYS_ADMIN", "AUDITOR"], [], []),
                ("curator", "Biên tập nguồn", ["CURATOR", "USER"], category_ids, []),
                (
                    "reviewer",
                    "Thẩm định nguồn",
                    ["REVIEWER", "USER"],
                    category_ids,
                    category_ids,
                ),
                ("chuyenvien", "Chuyên viên tra cứu", ["USER"], category_ids, []),
            ]
            for username, display_name, roles, cats, review_cats in starter_users:
                created = await create_or_update_user(
                    pool,
                    actor_id=actor,
                    username=username,
                    display_name=display_name,
                    password=password,
                    roles=roles,
                    category_ids=cats,
                    review_category_ids=review_cats or None,
                    must_change_password=True,
                )
                if username == "admin":
                    actor = UUID(created["id"])
                created_users += 1
        else:
            async with pool.acquire() as conn:
                admin_id = await conn.fetchval(
                    "SELECT id FROM users WHERE username = 'admin' LIMIT 1"
                )
                if admin_id is not None:
                    actor = UUID(str(admin_id))

        if profile_count == 0 and gen_model:
            policy = EndpointPolicy.from_env()
            gen_profile_key = "ollama-qwen35-4b"
            ocr_profile_key = "ollama-qwen35-4b-ocr"
            embed_profile_key = "ollama-qwen3-embed-06b"
            created_profile_keys: list[str] = []

            await upsert_model_profile(
                pool,
                actor_id=actor,
                profile_id=gen_profile_key,
                adapter="ollama_local",
                endpoint=ollama_endpoint,
                model_id=gen_model,
                capabilities=[
                    "answer",
                    "summarize",
                    "report",
                    "expand",
                    "relation",
                    "label",
                ],
                privacy_zone="restricted",
                revision="local-default",
                fallback=[],
                provider_approved=True,
                params={"temperature": 0.1, "max_tokens": 2048, "json_mode": False},
                policy=policy,
            )
            profiles_created += 1
            created_profile_keys.append(gen_profile_key)

            for stage in ("answer", "summarize", "report", "expand", "relation", "label"):
                await upsert_stage_route(
                    pool,
                    actor_id=actor,
                    mode=OperatingMode.LOCAL.value,
                    stage=stage,
                    profile_id=gen_profile_key,
                    fallback=[],
                )
                routes_created += 1

            await upsert_stage_policy(
                pool,
                actor_id=actor,
                mode=OperatingMode.LOCAL.value,
                stage="report",
                max_attempts=2,
                max_output_tokens=8192,
                timeout_seconds=120.0,
                max_concurrency=2,
            )

            await upsert_model_profile(
                pool,
                actor_id=actor,
                profile_id=ocr_profile_key,
                adapter="ollama_local",
                endpoint=ollama_endpoint,
                model_id=gen_model,
                capabilities=["ocr"],
                privacy_zone="restricted",
                revision="local-default",
                fallback=[],
                provider_approved=True,
                params={"temperature": 0.0, "max_tokens": 2048},
                policy=policy,
            )
            profiles_created += 1
            created_profile_keys.append(ocr_profile_key)
            await upsert_stage_route(
                pool,
                actor_id=actor,
                mode=OperatingMode.LOCAL.value,
                stage="ocr",
                profile_id=ocr_profile_key,
                fallback=[],
            )
            routes_created += 1

            if embed_model:
                await upsert_model_profile(
                    pool,
                    actor_id=actor,
                    profile_id=embed_profile_key,
                    adapter="ollama_local",
                    endpoint=ollama_endpoint,
                    model_id=embed_model,
                    capabilities=["embedding"],
                    privacy_zone="restricted",
                    revision="local-default",
                    fallback=[],
                    provider_approved=True,
                    params={"dimensions": embed_dims},
                    policy=policy,
                )
                profiles_created += 1
                created_profile_keys.append(embed_profile_key)
                await upsert_stage_route(
                    pool,
                    actor_id=actor,
                    mode=OperatingMode.LOCAL.value,
                    stage="embedding",
                    profile_id=embed_profile_key,
                    fallback=[],
                )
                routes_created += 1

            if probe_models:
                runtime = RegistryRuntime(
                    pool=pool, mode=OperatingMode.LOCAL, attempt_limit=2, policy=policy
                )
                try:
                    for key in created_profile_keys:
                        try:
                            res = await runtime.probe(key)
                            probed[key] = str(res.get("status") or res.get("health") or "unknown")
                        except Exception as exc:  # pragma: no cover - best-effort live probe
                            probed[key] = f"probe_error:{exc}"
                finally:
                    await runtime.close()

        if embed_model:
            async with pool.acquire() as conn:
                await set_system_security_context(conn)
                existing_idx = await active_index(conn)
            if existing_idx is None:
                async with pool.acquire() as conn, conn.transaction():
                    await set_system_security_context(conn)
                    idx_id = await open_index(
                        conn,
                        model_id=embed_model,
                        revision="local-default",
                        dimensions=embed_dims,
                        profile_key="ollama-qwen3-embed-06b",
                        rebuild=False,
                    )
                await ensure_vector_index(pool, idx_id, embed_dims)
                await activate_index(pool, idx_id)
                index_activated = True

        return {
            "categories_created": created_categories,
            "users_created": created_users,
            "profiles_created": profiles_created,
            "routes_created": routes_created,
            "probed": probed,
            "embedding_index_activated": index_activated,
        }
    finally:
        await pool.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(bootstrap_clean()), ensure_ascii=False))
