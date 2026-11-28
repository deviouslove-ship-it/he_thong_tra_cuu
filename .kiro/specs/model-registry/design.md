# Design: Model Registry (Local / LAN Only)

> Reconstructed from implemented code on 2026-11-09 and updated on 2026-11-17 (OCR AI) and 2026-11-28 (v1.6.0 local/LAN-only cleanup per ADR-011).

## Components

| Concern | Files |
|---|---|
| Profiles and routes | `backend/app/model_registry/profiles.py`, `runtime.py` |
| Stages and policy | `model_registry/stages.py`, migration `0010_ai_policy`, `0019_local_only_cleanup`, `backend/app/ai_limits.py` |
| Provider adapter | `model_registry/adapters/base.py`, `openai_compatible.py` |
| Local vision adapter | `model_registry/adapters/ollama_local.py` |
| Diagnostics | `model_registry/diagnostics.py` |
| Stage selection in the pipeline | `backend/app/workflow/ai_selection.py` |
| API | `backend/app/api/v1/admin.py` (`/model-registry*`) |
| UI | `frontend/src/components/ai/` (`ModelProfilesPanel`, `AssignmentsPanel`, `ProfileEditor`, `CheckResult`, `aiConfig.ts`) |
| Config templates | `configs/model-registry.example.yaml`, `ai-runtime.env.example` |
| Guidance | `docs/ai-model-recommendations.md`, `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` |

## Routing

```mermaid
flowchart LR
  S[Stage call] --> O{Stage is ocr?}
  O -->|yes| V[Ollama loopback vision only, one attempt]
  O -->|no| L[LOCAL mode profile + optional local fallback]
  L --> X[EndpointPolicy: loopback or EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS /v1]
  X --> A[Adapter: OpenAI-compatible + optional EVIDENCE_LOCAL_AI_TOKEN]
  A --> U[ai_usage_events]
  V --> I[Native Ollama vision adapter]
  I --> U
```

## Decisions

- Hard rules (loopback/allowlisted LAN `/v1` validation, `LOCAL` mode lock, `internal`/`restricted` zones only) live in code, not in prompts or per-profile switches.
- Endpoint `localhost` is interpreted from the backend host and pinned directly to `127.0.0.1` to prevent DNS rebinding.
- Saving a profile that fails testing is possible only with explicit consent and never makes it usable.
- `ocr` is always loopback `ollama_local` vision, permits one attempt and a stage timeout up to 300 seconds, and has its background worker off by default (`EVIDENCE_OCR_AI_ENABLED=false`).
- Changing a text-generation/OCR profile does not rebuild embeddings. Changing the embedding model uses the separate index job and preserves the serving index until validation succeeds.

## Known limits

The 2026-11-17 audit exercised `qwen3.5:4b` text and vision locally and verified the vision profile snapshot; v1.6.0 removed all external API and DPAPI key-store code on 2026-11-28 (`0019_local_only_cleanup.sql` awaiting live PostgreSQL migration verification where `EVIDENCE_TEST_DATABASE_URL` is configured).
