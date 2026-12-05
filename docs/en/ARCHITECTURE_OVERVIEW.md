# Architecture Overview

**Language / Ngôn ngữ:** [Tiếng Việt](../vi/ARCHITECTURE_OVERVIEW.md) · English

A short architecture overview updated on 2026-12-05 (version `1.6.0` — local/LAN-only AI standardization per [ADR-011](../architecture-decisions/ADR-011-local-only-ai-runtime.en.md); mandatory LAN HTTPS, PDF active-content blocking, and removal of the Tauri desktop shell per [ADR-012](../architecture-decisions/ADR-012-mandatory-lan-https-pdf-safety-and-web-only.en.md)) from the repository code and documents; includes one-page OCR AI, Document Comparison, Conflict & Authority Review, Concept Dictionary, fail-closed `AuditBatchWriter`, multi-worker RAM-only `StateStore`, and migrations `0001`–`0026`. Details: [System description](SYSTEM_DESCRIPTION.md) and the ADRs in `docs/architecture-decisions/` (English siblings `ADR-*.en.md`).

## Components

```mermaid
flowchart TB
  subgraph Clients["Clients (100% Web)"]
    W[Browser: User Portal and Admin Portal]
  end
  subgraph Server["FastAPI backend (backend/app)"]
    API[api/v1 + TLS/HSTS middleware]
    AUTH[auth_acl: RBAC/RLS/4 clearance levels]
    DOC[documents: intake, PDF active scan, OCR, review, management]
    SRCH[storage: search, comprehensive, citations]
    EFF[effectivity]
    SYN[synthesis]
    CMP[comparison: documents and versions]
    CNF[conflicts: overlap and hierarchy review]
    REG[model_registry: Local/LAN profiles, stages, LAN policy]
    AUD[audit: hash chain]
  end
  W -->|Mandatory HTTPS, Bearer| API
  API --> AUTH
  API --> DOC
  API --> SRCH
  API --> EFF
  API --> SYN
  API --> CMP
  API --> CNF
  SYN --> REG
  CMP --> REG
  CNF --> REG
  SRCH --> REG
  DOC --> AUD
  CMP --> AUD
  CNF --> AUD
  DB[(PostgreSQL + pgvector)]
  FS[(Originals by SHA-256)]
  AUTH --> DB
  DOC --> DB
  DOC --> FS
  SRCH --> DB
  EFF --> DB
  CMP --> DB
  CNF --> DB
  AUD --> DB
  REG --> LM[Local/LAN models: Ollama, vLLM, llama.cpp]
  REG --> OCRAI[Local Ollama vision, ocr stage]
  DOC --> OCR[Tesseract]
  API --> PAGE[On-demand single-page reading]
  PAGE --> DB
  PAGE --> FS
  PAGE --> REG
```

## Main flows

1. **Intake**: file → format and hash check → draft → extraction/OCR → tree and page spans → human review (a different person) → approval → effectivity proposals → snapshot.
2. **Lookup**: query → normalisation → ACL in SQL → four channels fused with RRF → grouped results → evidence cards.
3. **Open a source**: evidence ID → ACL, availability, version and SHA-256 re-check → PDF page or original file.
4. **AI interpretation** (optional): permitted evidence → `summarize` model → code checks → answer with supporting evidence.
5. **Read one scanned page in chat**: USER selects a document/page → API checks ACL and revision → prefers stored text; if image reading is needed, it renders only that page → local Ollama vision profile → temporary unverified output, without changing sources or vectors. The worker is disabled by default.
6. **Admin OCR correction**: CURATOR selects a page → AI creates a proposal → user compares/edits → apply as a new draft → a different REVIEWER checks and approves.
7. **Document comparison**: USER picks one of 3 modes (versions, base vs. amending/supplementing, cross-document) → API checks ACL → aligns clauses and extracts deterministic normative signals → per-page original view or optional citation-checked AI summary.
8. **Conflict & authority review**: USER selects 2–20 documents or 1 category → API/worker runs deterministic clause matching and evaluates `legal_authority_rules` → optional AI screening runs on configured local/LAN models → `REVIEWER` triages in Admin Portal (**Thẩm định mâu thuẫn**; backend `api/v1/conflicts.py` accepts `require_document_reviewer`), creating `draft` amendment proposals only.

## Principles and where they live

| Principle | Where |
|---|---|
| Permission before retrieval | `storage/authorized_search.py` |
| Quotes come from stored text | `storage/citations.py`, `evidence/validators.py`, `synthesis/checks.py` |
| Immutable, hashed originals + PDF active-content scan & CSP | `documents/provenance.py`, `api/v1/original_response.py`, ADR-012 |
| Mandatory LAN HTTPS (TLS 1.2+) & HSTS (100% Web) | `tls.py`, `main.py`, `deploy/lan-portable/`, ADR-012 |
| Separation of duties in approval | `documents/review.py`, `documents/management_access.py` |
| Two-axis effectivity; human-only "verified" | `effectivity/resolver.py`, ADR-008 |
| Local/LAN-only AI (loopback or allowlisted LAN `/v1`); external APIs removed | `model_registry/runtime.py`, `stages.py`, ADR-011 |
| Tamper-evident audit (group-commit + fail-closed for `rank >= 1`) | `audit.py`, `audit_batch.py` |
| RAM-only session/result/rate-limit state (single or multi-worker) | `state_store/`, `memory/service.py` |
| Only the requested page image uses a local profile; output does not become approved evidence automatically | `documents/page_text.py`, `documents/ocr_ai_jobs.py`, `model_registry/runtime.py` |
| Deterministic diff with quote verification; per-page original check enforces ACL/SHA-256 | `analysis/signals.py`, `comparison/`, `api/v1/comparison.py` |
| Conflict findings & hierarchy are advisory; triage writes `draft` proposals only | `conflicts/precedence.py`, `conflicts/detector.py`, `conflicts/worker.py`, `api/v1/conflicts.py` |

## Deployment shapes

- Development stack: `scripts/start-local-stack.ps1` (`-Lan` mode enforces mandatory HTTPS).
- Clean portable package (mandatory HTTPS): `deploy/portable/`.
- Offline LAN package with local models (mandatory HTTPS): `deploy/lan-portable/`.
- Multi-worker production Windows Server 2025 cluster (1–2 × Dell PowerEdge R760 + RTX 5880 Ada, Caddy TLS, RAM-only Valkey): `deploy/r760-production/`.

The source includes a one-page OCR AI flow (tested with `qwen3.5:4b`), Document & Version Comparison, Conflict & Authority Review, the v1.6.0 local/LAN-only overhaul (2026-11-28), mandatory LAN HTTPS / PDF active-content blocking / 100% Web hardening (2026-11-29), `0023`–`0024` admin/RLS/search optimizations (2026-12-01–02), and the 2026-12-04–05 10k-user scale/accuracy wave (`0025`–`0026`, Concept Dictionary, RAM-only `StateStore`, unified `100dvh` web shell); the active model remains a Model Registry setting. See the [2026-11-17 review report](../evidence/qwen35-upgrade/REVIEW_FIXES_2026-11-17.md), [ADR-011](../architecture-decisions/ADR-011-local-only-ai-runtime.en.md), [ADR-012](../architecture-decisions/ADR-012-mandatory-lan-https-pdf-safety-and-web-only.en.md) and [implementation status](../implementation-status.en.md).
