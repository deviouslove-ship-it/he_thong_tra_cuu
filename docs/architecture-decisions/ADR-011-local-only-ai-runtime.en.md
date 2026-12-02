**Language / Ngôn ngữ:** [Tiếng Việt](ADR-011-local-only-ai-runtime.md) · English

English counterpart of `docs/architecture-decisions/ADR-011-local-only-ai-runtime.md`. The Vietnamese file is the original.

# ADR-011 — Local/LAN-Only AI Runtime (v1.6.0), System Rebranding, and Removal of External AI APIs

- Date: 2026-11-28
- Status: Implemented (version `1.6.0`) — **Tauri/Orb desktop items in section 5 were superseded on 2026-11-29 by [ADR-012](ADR-012-mandatory-lan-https-pdf-safety-and-web-only.en.md)**
- Partially supersedes: external `API` mode, Hybrid Auto, `public` zone profiles, `escalation_profile_id`, `deep_analysis`, cost caps, `remote_ai_allowed` / `remote_processing_allowed` / `remote_embedding_allowed` flags, and DPAPI key storage (`secret_store.py`, `secret_ref`) in ADR-000, ADR-002, ADR-004, and ADR-007.

## 1. Context

The system has been standardized to run strictly on local or allowlisted private-LAN AI models, eliminating all outbound cloud AI API calls. At the same time, UI branding was unified and unused fields, buttons, badges, and configuration panels were removed.

## 2. Decision

1. **Single AI operating mode (`LOCAL`)**:
   - `AI_OPERATING_MODE` is locked to `LOCAL` (`OperatingMode.LOCAL`; `Settings.validate_runtime()` rejects any non-`LOCAL` value).
   - `PrivacyZone` allows only `internal` and `restricted` (`public` removed).
   - Supported adapters remain `ollama_local`, `vllm_local`, `llama_cpp_local`, and `openai_compatible` on `/v1`. `EndpointPolicy.validate_endpoint()` accepts only loopback addresses (`localhost` / `127.0.0.1` / `::1`) or private-LAN base URLs explicitly allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` (refused with `AI_LOCAL_ENDPOINT_DENIED`). Stage `ocr` remains `ollama_local` loopback-only.

2. **Schema cleanup via Method 2B (`0019_local_only_cleanup.sql` + `.down.sql`)**:
   - Removes `API` mode and `public` zone rows from routes, policies, and profiles.
   - Drops obsolete columns: `categories.remote_processing_allowed`, `users.remote_ai_allowed`, `stage_routes.escalation_profile_id`, `model_profiles.secret_ref` plus pricing/cost-limit columns, and `ai_usage_events.estimated_cost` / `escalated`.
   - Tightens check constraints to `mode = 'LOCAL'` and `privacy_zone IN ('internal', 'restricted')`.

3. **Optional Bearer token via Method 3B (`EVIDENCE_LOCAL_AI_TOKEN`)**:
   - Removes `backend/app/model_registry/secret_store.py`, `EVIDENCE_SECRET_STORE_DIR`, `secrets\ai-keys`, `secret_ref`, and UI/API `api_key` inputs.
   - Keeps a single optional backend environment variable `EVIDENCE_LOCAL_AI_TOKEN` (empty by default) to forward `Authorization: Bearer <token>` to authenticated local/LAN model servers without persisting tokens in PostgreSQL, logs, or API responses.

4. **Removal of Hybrid Auto, remote flags, and API/UI cleanup**:
   - Removes `deep_analysis`, `external_ai_used` / `external_api_used`, `ai_limited`, daily/monthly cost caps, and external egress errors (`REMOTE_AI_DENIED`, `AI_EGRESS_DENIED`).
   - Admin Portal model setup uses a single **Thêm mô hình AI** action and **Cấu hình mô hình AI nội bộ** form.
   - Removes `.mode-badge` from the top bar.

5. **System identity and footer (v1.6.0 — Tauri/Orb desktop items below reflect 2026-11-28 before removal on 2026-11-29 per [ADR-012](ADR-012-mandatory-lan-https-pdf-safety-and-web-only.en.md))**:
   - System title (header, browser tab, historical Tauri main window): **Hệ thống tra cứu, tổng hợp và phân tích**.
   - Subtitle (header & login): **Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản**.
   - Login heading: **Đăng nhập Hệ thống tra cứu, tổng hợp và phân tích**.
   - Historical Desktop Orb window (`src-tauri/tauri.conf.json`, removed in ADR-012): **Hệ thống tra cứu, tổng hợp và phân tích — Trợ lý** (`84x84` logical px).
   - Historical Chat assistant label (`ChatAgentDock`, removed in ADR-012): **Trợ lý phân tích văn bản**.
   - Two-line footer: `© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.` and `Phiên bản 1.6.0 (28/11/2026)`.

## 3. Consequences and verification

- Q&A, AI interpretation, semantic search, on-demand OCR AI, document comparison, and conflict screening operate strictly inside the local server and trusted LAN perimeter.
- Verification on 2026-11-28 (v1.6.0): Frontend passed `eslint --max-warnings=0`, Vitest (**24 files / 126 tests**), `tsc --noEmit`, and `vite build`; backend passed `ruff check` and `pytest` (**368 passed, 76 skipped** with `EVIDENCE_TEST_DATABASE_URL` unset; migration `0019` requires execution against a live PostgreSQL instance during deployment).
