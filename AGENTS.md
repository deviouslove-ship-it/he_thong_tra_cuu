# Agent Instructions

Judgment rules not fully caught by static lints:
1. Read existing code and types directly (`backend/app/api/v1/`, `auth_acl/`, `storage/`, `effectivity/`, `audit_batch.py`) instead of guessing conventions.
2. Anti-oracle & RLS: user-facing document/citation endpoints must use `require_user` + `set_user_security_context` (never bypass RLS), enforce `source_provenance.verified_at IS NOT NULL` + `node_source_text_valid(n.id)` for citable nodes, and return `404` when a document is unauthorized, suspended, or deleted.
3. Classified access (`classification_rank >= 1`) and security denials: attach `Depends(no_store)` and use the shared `record_security_audit()` in `backend/app/api/v1/guards.py` (fail-closed `503 AUDIT_UNAVAILABLE` when `durable=True`).
4. Evidence & effectivity integrity: `quote_exact` must come verbatim from `document_nodes.text_original`; never fabricate `verification="verified"` without human `effectivity_attestations`.
5. Async PostgreSQL tests must use `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), ...)` — never synchronous `TestClient` inside `async def` tests.

Required checks (`<PROGRAMS_ROOT>\EvidenceRAG\backend-venv\Scripts\python.exe` or `backend\.venv\Scripts\python.exe`):
- `python -m ruff check backend/app backend/tests scripts`
- `python -m mypy --config-file backend/pyproject.toml backend/app`
- `python -m pytest backend/tests -q`
- `python scripts/validate_architecture_invariants.py`
- `python scripts/validate_migrations.py`
- `python scripts/validate_no_literal_runtime_paths.py`
- `python scripts/export_openapi.py --check`
