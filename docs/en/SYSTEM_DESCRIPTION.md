# System Description — Hệ thống tra cứu, tổng hợp và phân tích

**Language / Ngôn ngữ:** [Tiếng Việt](../TAI_LIEU_MO_TA_HE_THONG.md) · English

English counterpart of `docs/TAI_LIEU_MO_TA_HE_THONG.md` (the Vietnamese original). Checked against source on 2026-12-07 (version `1.6.0` — local/LAN-only AI standardization per ADR-011; mandatory LAN HTTPS, PDF active-content blocking, and removal of the Tauri desktop shell per ADR-012; plus Document Comparison, Conflict & Hierarchy Review, Concept Dictionary, fail-closed `AuditBatchWriter`, multi-worker RAM-only `StateStore`, `0023`–`0027` RLS/search/scale optimizations, centralized 19-type document catalog, dual-mode outline parser, context-aware AI synthesis profiles, statutory-only effectivity warnings, and bulk source-task confirmation). This document describes the code in the repository; configuration, data, and versions of an actual deployment package may differ. Step-by-step operation is in [USER_ADMIN_AND_AI_GUIDE.md](USER_ADMIN_AND_AI_GUIDE.md).

## Contents

1. [Purpose and scope](#1-purpose-and-scope)
2. [Architecture](#2-architecture)
3. [Users, administration and permissions](#3-users-administration-and-permissions)
4. [Document intake and review](#4-document-intake-and-review)
5. [Q&A, search and interpretation](#5-qa-search-and-interpretation)
6. [Retrieval, effectivity and indexes](#6-retrieval-effectivity-and-indexes)
7. [Model Registry and AI](#7-model-registry-and-ai)
8. [Data and security](#8-data-and-security)
9. [Deployment and operation](#9-deployment-and-operation)
10. [Limits and verification](#10-limits-and-verification)

## 1. Purpose and scope

**Hệ thống tra cứu, tổng hợp và phân tích** (*Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản*) supports grounded lookup of Vietnamese documents. Users ask or search the store they are permitted to read, see the passage and its source location, then open the original file. AI interpretation is a separate action based on retrieved evidence and checked automatically using local/LAN AI; a qualified person must still verify the result. The application does not create legal authority for a conclusion and does not turn a draft into an approved source.

The audience is: lookup users; editors who ingest and prepare documents; reviewers of sources, OCR and effectivity; administrators of accounts, categories and AI; auditors who read the log. One account may hold several roles, but each action is still checked against permission and document scope.

## 2. Architecture

```mermaid
flowchart LR
 U[USER / ADMIN browser] -->|Mandatory HTTPS, Bearer| A[FastAPI]
 A --> P[(PostgreSQL + pgvector)]
 A --> F[(Original and PDF store by SHA-256)]
 A --> O[Tesseract OCR, configured externally]
 A --> R[Model Registry, Local/LAN only]
 R --> L[Ollama / vLLM / llama.cpp local or allowlisted LAN]
 A --> PT[On-demand PDF page text]
 PT --> P
 PT --> F
 PT --> R
 R --> V[Local Ollama vision profile, ocr stage]
```

React/TypeScript in `frontend/` provides Q&A, Search, Document Comparison, Conflict Review and the Admin Portal with an offline-bundled icon set (`lucide-react`), accessed strictly via web browsers (the Windows Tauri desktop shell was removed per ADR-012). `backend/app/` holds the FastAPI API, authentication, 4-level security classification, documents, source envelope encryption (`AES-256-GCM`), PDF active-content scanning, internal LAN HTTPS certificate provisioning (`tls.py`), workflow, search, effectivity, analysis/comparison/conflicts (`analysis/`, `comparison/`, `conflicts/`) and the registry. PostgreSQL stores business state, permissions, extracts, indexes, per-rank partitioned vectors, authority hierarchy rules, conflict scan runs/findings, audit and Row-Level Security (`ENABLE/FORCE ROW LEVEL SECURITY`); the file store keeps PDFs and original sources (encrypted when `document_encryption_enabled` is active). The backend calls OCR or models through configuration; client machines never connect to the database directly. `backend/app/migrations/` holds forward and rollback migrations; `deploy/` and `scripts/` hold deployment and operation sources.

## 3. Users, administration and permissions

| Role (code / display) | Functions and limits |
|---|---|
| `USER` (**Người tra cứu**) | Log in, ask, search, compare documents, run conflict reviews, view evidence and open permitted files; read access is strictly filtered by security clearance (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) and ACL in SQL/RLS, not by role alone. |
| `CURATOR` (**Biên tập nguồn**) | Ingest files, create drafts (classification capped at `<= principal.clearance_rank`), verify/re-extract, submit for review within granted categories. The creator does not approve their own draft. |
| `REVIEWER` (**Thẩm định nguồn**) | Review source tasks and OCR pages, choose categories, add notes, approve or reject documents `<= clearance_rank`; handle effectivity proposals, labels and conflict finding triage (`draft` amendments only) within **Danh mục được xác nhận hiệu lực**. |
| `SYS_ADMIN` (**Quản trị hệ thống**) | Manage categories, accounts, roles, security clearances (`clearance_rank`, expiration), document ACL exceptions (`explicit_acl_only`), authority hierarchy rules (Vietnamese issuing-body labels), the registry, AI assignment and embedding. `SYS_ADMIN` does not by default read document content or use Q&A. |
| `AUDITOR` (**Kiểm toán**) | View audit functions as granted; no implied right to change AI configuration or read all documents. |

The backend checks the session, RBAC action permission, 4-level security clearance (`clearance_rank`) and PostgreSQL Row-Level Security (`app_current_user_id()`, `app_document_readable()`) on the server before retrieval and before opening a citation/source file. Newly created accounts default to `all_categories = false` (except `chuyenvien` receives the initial category at bootstrap); administrators grant **Truy cập tất cả danh mục** (`all_categories = true`, supported across non-deleted categories in `authorized_categories` since migration `0022` within `<= clearance_rank`) or specific **Danh mục được tra cứu** in the Admin Portal, while keeping per-document `explicit_acl_only` / `document_acl` exceptions and **Danh mục được xác nhận hiệu lực (người duyệt)** configuration for **Thẩm định nguồn** (`REVIEWER`). The **Thẩm định mâu thuẫn** (Conflict triage) tab in the Admin Portal is shown to `REVIEWER` (the backend triage endpoints also accept `CURATOR`/`REVIEWER` via `require_document_reviewer`).

## 4. Document intake and review

```mermaid
flowchart TD
 F[PDF, DOC, DOCX, TXT file] --> V[Validate format, size and hash]
 V --> D[Draft and original store]
 D --> E[Extract text, structure and page positions]
 E -->|Scanned page lacks text| O[OCR if configured]
 O --> Q[Review OCR text page by page]
 E --> Q
 Q --> S[Editor submits for review]
 S --> R[Another person reviews, resolves tasks, chooses categories]
 R -->|Pass| A[Approve and publish]
 R -->|Fail| X[Reject]
```

An upload creates a version and a SHA-256; byte-identical files are blocked, content duplicates produce a warning. For text-layer PDFs the extractor creates nodes and links text to pages and source spans. Word/TXT are converted to a text-layer PDF so processing and citation are uniform, while the original and its own hash are kept; a Word file holding only images is not OCR'd like a scanned PDF. A `.doc` that is really HTML/RTF, and empty text, may be rejected.

For scanned PDF pages, OCR runs when the runtime is configured, with diagnostics and rotation handling; the reviewer must compare OCR text with the scan and confirm each page before it is used as evidence. OCR coordinates are described to page level and should not be read as exact word positions. The queue shows tasks needing review; the reviewer chooses categories, adds notes, resolves open tasks individually or via atomic bulk confirmation (`POST /api/v1/admin/documents/drafts/{version_id}/review-tasks/resolve-all` with two-step UI confirmation and empty-OCR-page warnings), then approves or rejects. The process never approves automatically.

On-demand OCR AI is a separate flow from intake OCR. A USER may request the full text of one PDF page in chat. The system checks permission and source version and returns stored page text when usable; if text is missing or the user explicitly asks to reread the scan, the backend renders only that page and sends it to an assigned local Ollama vision profile through stage `ocr`. The whole PDF is not sent and image requests do not fall back to an external API. OCR AI is disabled by default (`EVIDENCE_OCR_AI_ENABLED=false`); when enabled, its temporary result is labelled unverified, carries warnings, expires after one hour and does not edit sources or create vectors. A CURATOR who wants to change stored text submits a separate proposal; applying it creates a new draft, while the approved version remains unchanged until a different REVIEWER approves it.

Document types are managed centrally as 19 controlled types (`backend/app/documents/doc_types.py` and `frontend/src/components/documentDisplay.ts`), covering both statutory texts and administrative records (`decree_law`, `report`, `plan`, `proposal`, `notice`, `guideline`, `minutes`, `official_letter`, `resolution`, `directive`, `consolidated`, etc.) with filename-based metadata auto-suggestion. The parser (`tree_parser.py`) operates in two conservative modes: documents containing `Điều` keep the existing Chapter/Section/Article/Clause/Point legal tree; documents without `Điều` (reports, plans, letters, notices) switch to outline mode (`Phần`, Roman `I./II.`, sequential `1./2.`, decimal `1.1.`), soft-splitting long sections (`1,800` chars aligned with `EMBED_TEXT_CHARS=2000`) and detaching trailing `Nơi nhận:` blocks. All nodes store citation labels, parent links and per-page source spans; a long or multi-page clause may have several anchor spans. Ambiguous cases need review. Source files are immutable by hash; on opening, the backend re-checks permission, version, source and SHA-256 instead of trusting a path from the browser.

### Document management

The Admin Portal has a paginated document list, search by number or title, and filters by body, type, issue date, approval status, effectivity and lookup status. SYS_ADMIN manages the list and lookup status store-wide. Permission to view source files, OCR and the Article/Clause/Point tree is checked separately. For documents with an assigned scope, the system uses category ACL or document ACL. A REVIEWER approves corrections in categories where they hold approval permission. A CURATOR edits their own drafts and resubmits them for another person to review.

For a correction that already has categories, the reviewer needs approval permission on all assigned categories. Changing categories while a correction is being approved is rejected so the reviewer reloads and checks. SYS_ADMIN's list may show store-wide metadata, while content and original files require scoped access permission.

Editing metadata or OCR text of an approved version creates a new draft that reuses the immutable original. After the corrected version is approved, the previous version of the same file is withdrawn from lookup and kept in history. A new file can be ingested into the same document through the existing intake flow. A version from a new file becomes searchable from the confirmed issue date, or from the approval date if there is no issue date. Hand-edited OCR text must be re-confirmed page by page. Node-level effectivity relations pointing to a withdrawn version go back into the review queue; old node-level attestations are marked for re-verification. Metadata and action history use the hash-chained audit log. OCR text before and after editing is stored separately in PostgreSQL.

While a correction awaits approval, the previously approved version keeps serving lookup if the document is active and the user still has permission. Editing a draft that is awaiting approval returns it to draft and requires resubmission. A review revision number detects actions from a stale screen.

Suspending lookup and soft deletion keep the source file, vectors, categories and history. After restoring a deleted document, an earlier suspension flag stays in force. Lookup status is independent of legal effectivity. Migration `0016` adds the management fields and a lookup-version counter in PostgreSQL. Q&A, search, AI interpretation and the citation API re-check accessibility. Old result sets expire when the counter changes across backend processes. Indexes and embedding models continue to be managed by the existing Model Registry flow.

## 5. Q&A, search and interpretation

### Grounded Q&A

1. A USER sends a question from the interface; the API authenticates, determines the permitted scope and analyses any phrase, document number or Article mentioned.
2. The backend retrieves candidates from the approved store, filters by permission and effectivity, checks sources and selects evidence. Results stream over SSE; the interface has stop/retry and manages session content in RAM.
3. A structured answer is built from metadata and evidence, with a document card, Article/Clause/Point (or Section/Part for administrative documents), excerpt and effectivity status. Unverified-effectivity warnings apply strictly to the **8 statutory document types** (`law`, `code`, `ordinance`, `decree_law`, `decree`, `circular`, `joint_circular`, `decision`); `resolution`, `directive`, `consolidated`, and all administrative document types omit unverified-effectivity warnings while still warning if explicitly marked `REPEALED`/`REPLACED`/`SUSPENDED`. Single-document overview questions summarize the main Article/Section headings (filtering out dotted form templates). Provisions that merely mention the topic are distinguished from direct provisions. A question about a penalty, deadline or other strict matter with no suitable clause returns "not found" instead of a guess.
4. **Open original** calls the citation API; PDFs open at the relevant page, Word/TXT download the uploaded file. Permission and hash are re-checked on open.
5. **Request one page's text**: the USER selects the intended document and asks, for example, “Cho tôi nội dung text trang 17”. This means PDF page 17; a printed page number needs a verified mapping. The API checks ACL, source revision and page bounds. Stored extracted/reviewed text is returned directly; if unavailable or the user asks to reread the image, the backend renders only that page and a worker calls the local OCR stage. The interface shows progress, allows cancellation, copying and opening the original page, and preserves warnings or unreadable regions. AI image output is unverified and expires after one hour; it is not approved evidence.

The Admin OCR AI flow is separate from USER page reading. A CURATOR opens a draft version, chooses **Đọc lại trang này bằng OCR AI**, compares the image, existing text and proposal, edits if needed, then applies it as a new draft with an audit record. A different REVIEWER must still check the page and approve it. The source PDF is never overwritten.

### Document search

The page searches by meaning, all words or exact phrase, with filters for category, document type, security classification (within `clearance_rank`), effectivity date and time range. Results are grouped by document, show matching clauses and are paged inside a unified viewport-locked `100dvh` shell that keeps the sidebar, topbar, left filter rail, and pagination bar pinned during long scrolling. Automatic LLM query expansion is off by default (`EVIDENCE_AI_EXPAND_ON_SEARCH=false`), relying on approved `concept_terms` for fast zero-GPU lookup; users may opt in per search via the AI concept expansion toggle. Partial matches or expired documents appear in separate groups or states depending on the result. Semantic search depends on an available index and embedding model; keyword channels still work when it is unavailable. Limits and notices for large counts do not mean the whole store was examined.

### AI interpretation

The **AI interpretation** button takes the evidence relevant to the question, separates what must be answered from what only shares the topic (supporting both legal aspects and 4 administrative aspects: `chi_tieu_so_lieu`, `tien_do_ke_hoach`, `nhiem_vu_phan_cong`, `ton_tai_kien_nghi`), selects a deterministic prompt profile (`normative` / `administrative` / `mixed`, replacing `"hieu_luc": "chưa xác minh"` with `loai_tai_lieu` and `ngay_ban_hanh` for normal administrative documents), and sends the selected clauses to the model of the `summarize` stage. Each returned statement is checked against evidence IDs, numbers, dates, Article/Clause labels, topic, level of support and signs of negation/exception; failing statements may be dropped or marked for checking. The interface shows the answer, citation numbers, parts lacking evidence, supporting evidence and check information; **Continue interpreting** processes more unprocessed documents. If the model fails or evidence is insufficient, the original evidence does not disappear. Rule-based checks do not guarantee a legally correct interpretation.

```mermaid
sequenceDiagram
 participant U as Interface
 participant API as API / workflow
 participant DB as PostgreSQL
 participant M as Assigned model
 U->>API: Question + session
 API->>DB: Permission, approved documents, retrieval and effectivity
 DB-->>API: Candidates + sources
 API-->>U: Evidence cards and structured answer (SSE)
 U->>API: AI interpretation (optional)
 API->>M: Question and permitted evidence
 M-->>API: Proposed statements
 API->>API: Verify and drop / flag
 API-->>U: Interpretation and supporting evidence
 U->>API: Open original
 API->>DB: Check ACL, provenance and hash
 API-->>U: Source file or error
```

The page-reading flow uses the same API/backend and ACL checks; only the requested page image is sent to the local `ocr` profile. That profile must be an approved, tested Ollama vision profile assigned to the stage; the worker is disabled by default. `qwen3.5:4b` was used in a real-model test, but the Model Registry selects the runtime model from configuration; the application does not hard-code it.

### Document and version comparison

Within the user's ACL and 4-level security clearance scope, the comparison module supports three modes: (1) **Version comparison** between two approved versions of the same document (including versions withdrawn into history after a correction approval), (2) **Base vs. amending/supplementing** bidirectional lookup backed by `node_amendments` and node-level diff (`GET /api/v1/nodes/{node_id}/diff`), and (3) **Cross-document comparison** of two documents on the same topic. Users pick documents directly from the shared `DocumentBrowser` (`GET /api/v1/documents/browse`) with related-document recommendations (`GET /api/v1/documents/{document_id}/related`) without memorizing document numbers. Deterministic analysis (`analysis/signals.py`, `comparison/`) aligns clauses and extracts normative signals (quantities, currency, percentages, deadlines, obligations/prohibitions, authorities), enforces ACL/SHA-256 on per-page original links (`GET /api/v1/compare/nodes/{node_id}/original`) and exports Markdown reports. Optional **AI summary** verifies each statement against stored quotes, enforces accented Vietnamese output (`has_valid_vietnamese_diacritics`), and flags unverified claims as `Cần thẩm định` (Needs review).

### Conflict, overlap & authority hierarchy review

A USER selects a scan scope through three modes: **Direct 2–20 documents** (via `DocumentBrowser` with **Gợi ý văn bản liên quan**), **Quick topic search** (pre-selecting matching documents and restricting clauses via `topic_query`), or **Single category scan** (previewing the live document count and warning before exceeding the 20-document cap). Deterministic pair generation and signal analysis (`conflicts/detector.py`) automatically exclude universal Vietnamese legal boilerplate (*Quốc hiệu / Tiêu ngữ*, VBHN consolidation preambles, legal bases, effective-date/enforcement clauses, recipient blocks, bare `Điều` titles), preserve accented Vietnamese agency names, and flag *potential contradictions*, *overlaps*, *exceptions/elaborations* and *existing amendment relations*. `conflicts/precedence.py` infers issuing bodies from document-number suffixes when missing and evaluates advisory hierarchy from `legal_authority_rules` (23 seeded VBQPPL rules plus SYS_ADMIN-managed internal rules). Optional **Add AI analysis** (`ConflictScanWorker`) defaults to off; when enabled it passes document titles to filter unrelated domains, verifies Vietnamese diacritics, checkpoints progress after every AI call, and surfaces both the **Phân tích từ AI** callout and color-coded conflict highlights on Side A / Side B. Recent scan history stays compact with explicit scope labels (*Category / Topic / Documents*) and supports safe deletion/cleanup (`DELETE /api/v1/conflicts/scans/{run_id}`, `POST /api/v1/conflicts/scans/cleanup`, blocking deletion of runs linked to amendment drafts). All findings remain advisory suggestions; Admin triage creates `node_amendments` strictly in `draft` status and never modifies approved effectivity automatically.

## 6. Retrieval, effectivity and indexes

The backend combines lexical channels (`vietnamese-tone-v4`, stored `tsvector` + GIN indexes from `0026`, `corpus_term_df` IDF cache, bidirectional citation parsing, phrases, accented/unaccented keywords, titles and document numbers), the approved `concept_terms` channel (with opt-in LLM expansion), and the semantic channel (`EMBED_TEXT_CHARS=2000` with hierarchical headings, partitioned partial HNSW `m=16, ef_construction=128`, single-flight + LRU query embedding cache). Intent-weighted RRF fuses the channel rankings; LLM or cross-encoder reranking is optional and disabled by default (`EVIDENCE_RERANK_DEFAULT=false`, `EVIDENCE_CHAT_RERANK_ENABLED=false`). Candidate, timeout (`EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS=8000`) and concurrency (`EVIDENCE_SEARCH_SLOTS=8`, `3.0 s` queue wait) limits keep the system responsive under load.

Effectivity is modelled with time intervals, verification state and amendment/replacement relations. The system distinguishes a machine proposal from a verified state and lets reviewers handle it in the **Hiệu lực** (Effectivity) section; unverified information is never presented as a firm conclusion. Node-scoped relations (`replace`, `suspend`, `modify`, `repeal_partial`) read each item's own effective date when stated, split sentences naming multiple target Articles/Clauses into one proposal per target, and leave the target empty (blocking approval with `RELATION_TARGET_REQUIRED`) when a sentence states "replaces part of / some articles" without naming a specific Article; after approval, repealed/replaced/suspended nodes become no longer in force (hidden from default search), while amended nodes receive `modified` (`unverified`). Retrieval picks the version suitable for the date and policy in use; historical comparison may show results different from the default search.

Embedding turns approved nodes into vectors stored in PostgreSQL/pgvector with an HNSW index per model and dimension. When the model changes, preflight tests connectivity, vector output, dimension, permission and node count; after confirmation a worker creates/fills vectors and builds and checks the new index (`_sample_check` joins hierarchical `parent1..3` labels to match `ELIGIBLE_NODES_SQL`). The switch happens only if checks succeed; the old index is kept and keeps serving during the build. A job can be paused, resumed, retried or cancelled. Nodes approved later can be filled in; the query model must match the serving index.

## 7. Model Registry and AI

The registry stores local/LAN model profiles: adapter (`ollama_local`, `vllm_local`, `llama_cpp_local`, `openai_compatible` on `/v1`), endpoint, model ID, capabilities, version, data zone (`internal` or `restricted`), approval status and connection; routes bind each function to a profile in the sole active mode (`LOCAL`). The interface is split into **1. Mô hình AI** (AI models), **2. Phân công AI** (AI assignment), **Embedding (tìm theo nghĩa)**, and **Nhật ký Kiểm toán** (Audit log, accessed via **Mô hình AI & Kiểm toán**). `EndpointPolicy` allows only loopback hosts (`localhost` / `127.0.0.1` / `::1`) or private-LAN endpoints explicitly listed in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. A test evaluates configuration, connection, model list and model response; saving in a not-ready state is allowed only when the administrator explicitly chooses it. If a LAN model server requires a Bearer token, set `EVIDENCE_LOCAL_AI_TOKEN` in the backend environment; no API keys or key store exist in the DB or UI.

An assignment has a primary model and an optional local fallback within stage-policy limits (`stage_policies`); a model that fails or times out may be skipped and the flow returns reduced functionality. Changing the **Diễn giải AI** model changes the text-generation route and does not recreate vectors. Changing the **Embedding** model needs the index creation/verification process above. External cloud AI APIs are completely removed.

Stage `ocr` for PDF page images is loopback-only: the Registry accepts only an `ollama_local` profile with vision capability that passes an image probe. This stage allows one attempt and a timeout of up to 300 seconds; the worker also has a separate total task limit. `qwen3.5:4b` was exercised with the real model/runtime in the 2026-11-17 report, but assignment and worker enablement remain separate operational configuration. The existing reference embedding model (`qwen3-embedding:0.6b`, 1,024 dimensions) was not replaced or regenerated in this source upgrade.

## 8. Data and security

| Group | Main content |
|---|---|
| Identity and permission | Accounts, roles, categories and ACL, sessions; scrypt password hashes, lockout after repeated failures, password change policy. |
| Document store | Document/version, metadata, hash and provenance, originals, drafts, review tasks, structure nodes and source spans. |
| Search | Normalised fields, keyword indexes, vector/model/dimension, index state and embedding jobs. |
| Effectivity | State, dates, relations and review/proposal history. |
| Comparison & Conflicts | Authority hierarchy rules (`legal_authority_rules`), background scan queue (`conflict_review_runs`, `ConflictScanWorker`), findings and triage notes (`conflict_findings`); never mutates approved documents automatically. |
| Administration | Local/LAN model profiles, routes, test state, hash-linked audit. |

The API uses Bearer tokens; permission is checked on the server and again where a source is opened. The system does not store AI API keys in PostgreSQL or an encrypted key store; an optional Bearer token for authenticated local/LAN model servers is supplied strictly via `EVIDENCE_LOCAL_AI_TOKEN` in the backend process environment. Per ADR-012, LAN Portable mode **enforces mandatory HTTPS (TLS 1.2+)** with no plaintext HTTP option: launchers auto-provision/rotate a server certificate signed by a local LAN CA (`secrets\tls\evidence-local-ca.crt`, installable on clients via `tools\Trust-LAN-CA.bat`) or load an institutional PEM pair; the backend rejects non-HTTPS traffic with `426 HTTPS_REQUIRED` and sets `Strict-Transport-Security`. Uploaded PDFs undergo read-only active-content blocking (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData`, dangerous `/OpenAction`/`/AA`) without mutating original bytes (`SHA-256`, digital signatures, and `Tr=3` OCR layers remain intact), and every PDF response sets a script-blocking `Content-Security-Policy`. By design Q&A session data lives in RAM; do not treat it as a backup mechanism.

## 9. Deployment and operation

`deploy/lan-portable/` holds the Windows LAN launcher source and `deploy/r760-production/` provides multi-worker Windows Server 2025 production templates (1–2 × Dell PowerEdge R760 + RTX 5880 Ada, Caddy TLS, PostgreSQL 18.6, RAM-only Valkey/Memurai): start/stop of the mandatory-HTTPS server, PostgreSQL/pgvector, local AI and readiness checks; client machines open the web app at the printed `https://` LAN address. PostgreSQL and local AI services listen on loopback or allowlisted LAN endpoints, while the HTTPS web port serves the LAN. A concrete package needs the runtime, models, tessdata, data and a suitable manifest: launcher source does not prove that every existing package already contains all components or was updated to the same source revision.

Backup creates a snapshot of the database and file store with hashes; restore verifies the copy, requires confirmation and keeps the pre-restore data according to the launcher. Protect backups like business data. Detailed procedures and per-package limits: see the [user guide](USER_ADMIN_AND_AI_GUIDE.md) and `deploy/lan-portable/README.en.txt`.

## 10. Limits and verification

- There is no basis to conclude that the application passed domain acceptance. No Gold question set is used to score the AI (ADR-010): the AI only assists and the domain staff decide. Coverage and quality depend on the store, permissions, metadata, effectivity and questions.
- The 11-08 source reports state that scanned-PDF OCR, local Ollama models, the Chrome UI and the test suites were tried; this is historical evidence, not re-testing in this documentation pass.
- The source reviewed on 2026-11-17 adds one-page chat reading and an Admin OCR AI proposal workflow. PostgreSQL integration tests passed 341 cases and frontend tests passed 110; a real model read page 17/20 from a fictional image-only PDF. This is technical evidence, not business OCR acceptance or validation on another Windows/LAN machine.
- The 2026-11-27 update adds **Document & version comparison**, **Conflict, overlap & authority hierarchy review** and migration `0018`. After merging into `main`, `scripts/verify.ps1` passed 12/12 steps: backend pytest **459 passed, 0 skipped** on PostgreSQL 18.6, frontend **24 files / 129 passed**, `mypy`, `ruff`, `eslint`, `vite build`, 18 migration pairs and `export_openapi.py --check`; the `evidence_rerank_eval` corpus retained 105 documents / 7,447 vectors untouched. Conflict findings and authority hierarchy assessments are advisory suggestions only; Admin triage only creates `draft` `node_amendments`.
- Release `1.6.0` on 2026-11-28 (ADR-011) rebrands the UI to **Hệ thống tra cứu, tổng hợp và phân tích**, hides `.mode-badge`, adds migration `0019_local_only_cleanup.sql` (+ `.down.sql`), removes `secret_store.py`, locks `LOCAL` mode, and removes all external AI API code and UI controls.
- Security hardening & UI polish update on 2026-11-28 adds migrations `0020`–`0022` (`22` pairs at that milestone): 4-level security classification, PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY`, `AES-256-GCM` Envelope Encryption (`enc_version=0` backwards-compatible), AI High-Water Mark & `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3`, forced `ephemeral` session mode and log redaction for `>= MAT` documents, extending `authorized_categories` for `all_categories = true` accounts (keeping `users.all_categories = false` as default and the **Danh mục được tra cứu** UI controls), full Vietnamese UI localization, Reviewer-only conflict triage tab & document selector in `EffectivityReviewPanel`, and offline `lucide-react` (`^1.83.0`) icons.
- Transport, PDF safety & Web-only hardening on 2026-11-29 (ADR-012) enforces mandatory LAN HTTPS (`backend/app/tls.py`, pure-ASGI `_TransportSecurityMiddleware`, `tools\Trust-LAN-CA.bat`), adds read-only PDF active-content blocking + PDF response CSP while preserving immutable `SHA-256`, and removes `src-tauri/` and all desktop Orb code completely. Subsequent updates (2026-12-01–02) add migrations `0023_admin_safeguards.sql` and `0024_rls_search_performance.sql`.
- The 2026-12-04–05 10,000-user scale, accuracy & UI wave adds migrations `0025_perf_auth_rls_triggers.sql` and `0026_search_tsvector_and_df_cache.sql` (followed by `0027_corpus_term_df_refresh.sql`, totaling **27** migration pairs `0001`–`0027`), fail-closed `AuditBatchWriter` (`503 AUDIT_UNAVAILABLE` for `rank >= 1`), single-query `resolve_token` (0 s revocation), `vietnamese-tone-v4`, the **Từ điển khái niệm** (`ConceptDictionaryPanel`) tab with opt-in `ai_expand`, RAM-only multi-worker `StateStore` (`EVIDENCE_STATE_STORE_URL`), `_PublicPdfCache` (`rank = 0` only), `deploy/r760-production/` templates, and a unified `100dvh` web shell.
- The 2026-12-07 multi-document-type, Q&A accuracy & source-review UX wave fixes `EMBEDDING_SAMPLE_MISMATCH` (`_sample_check` joins `parent1..3`), centralizes 19 `doc_type` values (`doc_types.py` / `documentDisplay.ts`), adds conservative outline parsing in `tree_parser.py` for non-`Điều` documents, adds deterministic AI synthesis profiles (`normative`/`administrative`/`mixed`) and 4 administrative aspects, restricts unverified-effectivity warnings to the 8 statutory types (excluding `resolution`, `directive`, `consolidated`, and administrative types), adds atomic bulk review-task confirmation (`resolve-all`), and fixes interrogative/compound-word segmentation (`relevance.py`), integer `%` figure matching, and subject/effectivity excerpt selection (`chat_answer.py`). Local verification passed all 7 backend gates (**563 passed, 97 skipped**), frontend (**30 files / 181 passed**, `eslint`, `vite build`), and a 100-question live evaluation against 551 documents (329 approved).
- The Portable build from 2026-11-11 uses `qwen3:1.7b` and is no longer released. Do not assume OCR AI, Document Comparison, Conflict Review, v1.6.0, or ADR-012 changes are present in that older build.
- The Portable report states that moving to another folder/drive on the development machine was tried; moving to another physical Windows machine is not confirmed. Availability of models, runtime and data must be checked in the actual package.
- OCR can be wrong, especially document numbers and conditions; the reviewer must compare. Automatic interpretation checks do not replace legal review. Retrieval limits, timeouts, concurrency and missing indexes can affect results.
- Executable verification sources: `scripts/verify.ps1`, `scripts/validate_architecture_invariants.py`, `docs/openapi.json`, and the corresponding source code. Always treat deployed code, schemas, and configuration as authoritative.
