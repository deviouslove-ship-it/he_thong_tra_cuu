# Tasks: Model Registry (Local / LAN Only)

> Updated against source v1.6.0 on 2026-11-28 (ADR-011). Checkboxes reflect source implementation, not runtime deployment or Portable release acceptance.

- [x] 1. Provider-neutral local/LAN profiles and `/v1` OpenAI-compatible adapter (`model_registry/`)
- [x] 2. Stage definitions and per-stage policy table (`stages.py`, migration `0010`)
- [x] 3. Usage logging without content and per-stage caps (`runtime.py`, `ai_limits.py`)
- [x] 4. Diagnostics for draft and saved profiles without secret inputs (`diagnostics.py`)
- [x] 5. Admin API (`/model-registry`, `/test`, `/routes`, `/policies`, `/probe`) locked to `LOCAL`
- [x] 6. Unified local/LAN profile editor UI (**Thêm mô hình AI**) and assignment panel (`frontend/src/components/ai/*`)
- [x] 7. Local-only policy, diagnostics & registry tests (`test_ai_policy.py`, `test_ai_runtime.py`, `test_model_diagnostics.py`, `test_model_registry_api.py`, `test_ai_registry_postgres.py`)
- [ ] 8. Model Registry UI check inside the Tauri desktop shell (not verified)
- [x] 9. Local-only `ocr` stage, Ollama native vision adapter, single-attempt/300-second policy (`stages.py`, `runtime.py`, `ollama_local.py`)
- [x] 10. Image-based readiness probe validates expected OCR text, model digest/profile revision and vision support (`diagnostics.py`, `runtime.py`)
- [x] 11. OCR AI profile snapshot validation before result apply; embedding model/index workflow remains separate
- [x] 12. External AI API, DPAPI `secret_store.py`, Hybrid Auto, and cost-cap removal (`0019_local_only_cleanup.sql`, `EVIDENCE_LOCAL_AI_TOKEN`, ADR-011)
