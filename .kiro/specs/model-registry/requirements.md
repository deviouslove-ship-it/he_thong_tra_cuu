# Requirements: Model Registry (Local / LAN AI Only)

> Reconstructed from implemented code on 2026-11-09, updated on 2026-11-17 (OCR AI) and 2026-11-28 (v1.6.0 local/LAN-only cleanup per ADR-011). Not a historical Kiro-generated spec. Evidence is cited by repository path. Decisions: ADR-002, ADR-004, ADR-007, ADR-011.

## Introduction

Every use of a model is a named stage. Administrators register local or private-LAN model profiles, test them, and assign them per stage under `LOCAL` mode only, governed by endpoint allowlisting and per-stage call limits.

## Requirements

### Requirement 1: Profiles

#### Acceptance Criteria

1. WHEN SYS_ADMIN adds a profile THE SYSTEM SHALL store adapter, endpoint, model ID, capabilities, version, privacy zone (`internal` or `restricted`), approval and health (`model_registry/profiles.py`, `POST /api/v1/admin/model-registry`).
2. THE SYSTEM SHALL offer a single local/LAN profile form (**Thêm mô hình AI** / **Cấu hình mô hình AI nội bộ**) supporting `ollama_local`, `vllm_local`, `llama_cpp_local`, and `openai_compatible` on `/v1` (`frontend/src/components/ai/ProfileEditor.tsx`).
3. THE SYSTEM SHALL NOT store AI API keys or a DPAPI key store in PostgreSQL, disk files, or the UI; optional Bearer auth for authenticated local/LAN model servers SHALL be provided only via the backend environment variable `EVIDENCE_LOCAL_AI_TOKEN` (`EndpointPolicy.local_ai_token`).

### Requirement 2: Test before use

#### Acceptance Criteria

1. WHEN the administrator tests a draft or saved profile THE SYSTEM SHALL check config/endpoint policy, connectivity, model presence and a model response, and report each step (`model_registry/diagnostics.py`, `POST /model-registry/test`, `/{id}/test`, `/{id}/probe`).
2. IF a check fails THEN THE SYSTEM SHALL allow saving only when the administrator explicitly chooses "save anyway (not usable)", and SHALL NOT mark the profile ready.

### Requirement 3: Stage assignment

#### Acceptance Criteria

1. THE SYSTEM SHALL support the stages `answer`, `summarize`, `expand`, `relation`, `label`, `embedding`, `rerank`, `ocr` (`model_registry/stages.py`, `LOCAL_ONLY_STAGES`).
2. WHEN the administrator assigns a profile THE SYSTEM SHALL test and apply it per stage in `LOCAL` mode (`POST /model-registry/routes`), with an optional local fallback profile in the same privacy zone.
3. WHEN a model is unreachable THE SYSTEM SHALL skip it for a cool-down period and degrade to returning the original evidence instead of hanging a chat turn.
4. THE SYSTEM SHALL keep changing the "AI interpretation" or OCR model separate from changing the embedding model: only changing the embedding model needs a new index job; the old index remains available until the new one is validated and switched.
5. IF the stage is `ocr` THEN THE SYSTEM SHALL require one attempt, a timeout no greater than 300 seconds and a loopback `ollama_local` vision profile.

### Requirement 4: Local / LAN endpoint policy

#### Acceptance Criteria

1. THE SYSTEM SHALL enforce `AI_OPERATING_MODE=LOCAL`, accept only `internal` or `restricted` privacy zones, and reject external Internet hosts or unlisted LAN endpoints before any network request (`AI_LOCAL_ENDPOINT_DENIED`, `AI_ENDPOINT_INVALID`).
2. THE SYSTEM SHALL accept loopback addresses (`localhost` resolving to `127.0.0.1` without DNS, `127.0.0.1`, `::1`) or private-LAN `/v1` endpoints explicitly allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`.
3. WHEN an `ocr` profile is tested THE SYSTEM SHALL verify Ollama vision capability and read a known synthetic image probe; text-only success or non-empty output alone SHALL NOT make the profile ready (`model_registry/adapters/ollama_local.py`, `diagnostics.py`).

### Requirement 5: Per-stage call limits and usage logging

#### Acceptance Criteria

1. THE SYSTEM SHALL read per-stage limits from `stage_policies` (in `LOCAL` mode): attempts 1 to 10, output tokens up to 16,384, timeout up to 30 s (or up to 300 s for `ocr`), concurrency 1 to 64 (`stages.py::StagePolicy`).
2. IF no evidence exists THEN THE SYSTEM SHALL NOT call any model.
3. THE SYSTEM SHALL log each call in `ai_usage_events` (mode `LOCAL`, stage, profile, outcome, token counts, duration) without question, answer, or document text.

### Requirement 6: Auditability

#### Acceptance Criteria

1. WHEN profiles, routes or policies change THE SYSTEM SHALL append audit events.
