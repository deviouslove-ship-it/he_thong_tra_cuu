# System Description — Hệ thống tra cứu

**Language / Ngôn ngữ:** [Tiếng Việt](../TAI_LIEU_MO_TA_HE_THONG.md) · English

This document covers the `1.8.5` codebase (Q&A and retrieval updated on 2026-12-28, deployment reviewed on 2026-12-16). The app uses local or LAN AI, a browser interface and migrations `0001` through `0031`. Deployment contents and data may differ. See the [user guide](USER_ADMIN_AND_AI_GUIDE.md) and [QA evidence in Vietnamese](../KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md).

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

**Hệ thống tra cứu** (*Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản*) supports grounded lookup of Vietnamese documents. Users ask or search the store they are permitted to read, see the passage and its source location, then open the original file. In Q&A, **AI Overview** runs automatically in parallel by default over retrieved evidence (with a user toggle and automatic shutoff above the AI classification threshold; Search keeps manual **Diễn giải AI**) and is verified automatically using local/LAN AI; a qualified person must still verify the result. The application does not create legal authority for a conclusion and does not turn a draft into an approved source.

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

React/TypeScript in `frontend/` provides Q&A, Search, Document Comparison, Conflict Review, **Report Synthesis** and the Admin Portal with an offline-bundled icon set (`lucide-react`) synchronized across all roles, accessed strictly via web browsers (the Windows Tauri desktop shell was removed per ADR-012). `backend/app/` holds the FastAPI API, authentication, 4-level security classification, documents, source envelope encryption (`AES-256-GCM`), PDF active-content scanning, internal LAN HTTPS certificate provisioning (`tls.py`), workflow, search, effectivity, analysis/comparison/conflicts/reports (`analysis/`, `comparison/`, `conflicts/`, `reports/`) and the registry. PostgreSQL stores business state, permissions, extracts, indexes, per-rank partitioned vectors, authority hierarchy rules, conflict scan runs/findings, audit and Row-Level Security (`ENABLE/FORCE ROW LEVEL SECURITY`); the file store keeps PDFs and original sources (encrypted when `document_encryption_enabled` is active). The backend calls OCR or models through configuration; client machines never connect to the database directly. `backend/app/migrations/` holds forward and rollback migrations; `deploy/` and `scripts/` hold deployment and operation sources.

## 3. Users, administration and permissions

| Role (code / display) | Functions and limits |
|---|---|
| `USER` (**Người tra cứu**) | Log in, ask, search, compare documents, run conflict reviews, compile reports, view evidence and open permitted files; read access is strictly filtered by security clearance (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) and ACL in SQL/RLS, not by role alone. |
| `CURATOR` (**Biên tập nguồn**) | Ingest files, create drafts (classification capped at `<= principal.clearance_rank`), verify/re-extract, submit for review within granted categories. The creator does not approve their own draft. |
| `REVIEWER` (**Thẩm định nguồn**) | Review source tasks and OCR pages, choose categories, add notes, approve or reject documents `<= clearance_rank`; handle effectivity proposals, labels and conflict finding triage (`draft` amendments only) within **Danh mục được xác nhận hiệu lực**. |
| `SYS_ADMIN` (**Quản trị hệ thống**) | Manage categories, accounts, roles, security clearances (`clearance_rank`, expiration), document ACL exceptions (`explicit_acl_only`), authority hierarchy rules (Vietnamese issuing-body labels), the registry, AI assignment and embedding. `SYS_ADMIN` does not by default read document content or use Q&A. |
| `AUDITOR` (**Kiểm toán**) | View audit functions as granted; no implied right to change AI configuration or read all documents. |

The backend checks the session, RBAC action permission, 4-level security clearance (`clearance_rank`) and PostgreSQL Row-Level Security (`app_current_user_id()`, `app_document_readable()`) on the server before retrieval and before opening a citation/source file. Newly created accounts default to `all_categories = false` (except `chuyenvien` receives the initial category at bootstrap); administrators grant **Truy cập tất cả danh mục** (`all_categories = true`, supported across non-deleted categories in `authorized_categories` since migration `0022` within `<= clearance_rank`) or specific **Danh mục được tra cứu** in the Admin Portal, while keeping per-document `explicit_acl_only` / `document_acl` exceptions and **Danh mục được xác nhận hiệu lực (người duyệt)** configuration for **Thẩm định nguồn** (`REVIEWER`). The **Thẩm định mâu thuẫn** (Conflict triage) tab in the Admin Portal is shown to `REVIEWER` (the backend triage endpoints also accept `CURATOR`/`REVIEWER` via `require_document_reviewer`).

The main sidebar combines all roles on the account, and each workspace displays a **single `<h1>` page title** in the topbar (removing duplicate body headings). Across desktop resolutions (`1024×768` through `1920×1080`), the widened sidebar keeps the brand title and every menu item on a single line without truncation. **Quản lý văn bản** is available to `CURATOR`, `REVIEWER` and `SYS_ADMIN`. Source intake and review appear for `CURATOR` and `REVIEWER`. The sidebar shows effectivity, conflict triage and the concept dictionary to `REVIEWER`. The administrator manages document hierarchy, categories, accounts and AI. An auditor without `SYS_ADMIN` opens the audit log directly. Menu visibility and permission to act on a particular document are separate checks.

[Operator guide](USER_ADMIN_AND_AI_GUIDE.md) · [Chrome checks on 15 December](../KIEM_THU_GIAO_DIEN_CHROME_20261215.md)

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

The pending-draft queue supports pagination (`GET /api/v1/admin/documents/drafts` with `X-Total-Count`) and a **Tải thêm bản nháp** (Load more drafts) button in the Admin Portal so older drafts are never hidden past 50 items. After document approval commits, `refresh_corpus_stats()` runs as a coalesced background task instead of blocking `/approve` on large corpora.

For scanned PDF pages, OCR runs when the runtime is configured, with diagnostics and rotation handling; the reviewer must compare OCR text with the scan and confirm each page before it is used as evidence. OCR coordinates are described to page level and should not be read as exact word positions. The queue shows tasks needing review; the reviewer chooses categories, adds notes, resolves open tasks individually or via atomic bulk confirmation (`POST /api/v1/admin/documents/drafts/{version_id}/review-tasks/resolve-all` with two-step UI confirmation and empty-OCR-page warnings), then approves or rejects. The process never approves automatically.

On-demand OCR AI is a separate flow from intake OCR. A USER may request the full text of one PDF page in chat. The system checks permission and source version and returns stored page text when usable; if text is missing or the user explicitly asks to reread the scan, the backend renders only that page and sends it to an assigned local Ollama vision profile through stage `ocr`. The whole PDF is not sent and image requests do not fall back to an external API. OCR AI is disabled by default (`EVIDENCE_OCR_AI_ENABLED=false`); when enabled, its temporary result is labelled unverified, carries warnings, expires after one hour and does not edit sources or create vectors. A CURATOR who wants to change stored text submits a separate proposal; applying it creates a new draft, while the approved version remains unchanged until a different REVIEWER approves it.

Document types are managed centrally as **31 controlled Vietnamese document types** (`backend/app/documents/doc_types.py` and `frontend/src/components/documentDisplay.ts`), covering the full statutory hierarchy (`constitution`, `code`, `law`, `ordinance`, `decree_law`, `order`, `resolution`, `joint_resolution`, `decree`, `circular`, `joint_circular`, `decision`, `directive`, `consolidated`) and essential administrative/Party records (`conclusion`, `regulation`, `statute`, `charter`, `program`, `scheme`, `action_plan`, `plan`, `telegram`, `communique`, `official_letter`, `notice`, `guideline`, `report`, `proposal`, `minutes`, `other`) with filename-based metadata auto-suggestion and standard category synchronization (`scripts/sync_vietnam_categories.py`). The parser (`tree_parser.py`) operates in two conservative modes: documents containing `Điều` keep the existing Chapter/Section/Article/Clause/Point legal tree; documents without `Điều` (reports, plans, letters, notices) switch to outline mode (`Phần`, Roman `I./II.`, sequential `1./2.`, decimal `1.1.`), soft-splitting long sections (`1,800` chars aligned with `EMBED_TEXT_CHARS=2000`) and detaching trailing `Nơi nhận:` blocks. All nodes store citation labels, parent links and per-page source spans; a long or multi-page clause may have several anchor spans. Ambiguous cases need review. Source files are immutable by hash; on opening, the backend re-checks permission, version, source and SHA-256 instead of trusting a path from the browser.

### Document management

The Admin Portal has a paginated document list, search by number or title, and filters by body, type, issue date, approval status, effectivity and lookup status. SYS_ADMIN manages the list and lookup status store-wide. Permission to view source files, OCR and the Article/Clause/Point tree is checked separately. For documents with an assigned scope, the system uses category ACL or document ACL. A REVIEWER approves corrections in categories where they hold approval permission. A CURATOR edits their own drafts and resubmits them for another person to review.

For a correction that already has categories, the reviewer needs approval permission on all assigned categories. Changing categories while a correction is being approved is rejected so the reviewer reloads and checks. SYS_ADMIN's list may show store-wide metadata, while content and original files require scoped access permission.

Editing metadata or OCR text of an approved version creates a new draft that reuses the immutable original. After the corrected version is approved, the previous version of the same file is withdrawn from lookup and kept in history. A new file can be ingested into the same document through the existing intake flow. A version from a new file becomes searchable from the confirmed issue date, or from the approval date if there is no issue date. Hand-edited OCR text must be re-confirmed page by page. Node-level effectivity relations pointing to a withdrawn version go back into the review queue; old node-level attestations are marked for re-verification. Metadata and action history use the hash-chained audit log. OCR text before and after editing is stored separately in PostgreSQL.

While a correction awaits approval, the previously approved version keeps serving lookup if the document is active and the user still has permission. Editing a draft that is awaiting approval returns it to draft and requires resubmission. A review revision number detects actions from a stale screen.

Suspending lookup and soft deletion keep the source file, vectors, categories and history. After restoring a deleted document, an earlier suspension flag stays in force. Lookup status is independent of legal effectivity. Migration `0016` adds the management fields and a lookup-version counter in PostgreSQL. Q&A, search, AI interpretation and the citation API re-check accessibility. Old result sets expire when the counter changes across backend processes. Indexes and embedding models continue to be managed by the existing Model Registry flow.

## 5. Q&A, search and interpretation

### Grounded Q&A

**Updated 22 December 2026.** The question and send button share a row. The **Bộ lọc** panel collapses on submit while preserving the scope and date sent to the API.

1. A USER sends a question from the interface; the API authenticates, determines the permitted scope and analyses any phrase, document number or Article mentioned.
2. The backend retrieves candidates from the approved store, filters by permission and effectivity, checks sources and selects evidence. Results stream over SSE; the interface has stop/retry and manages session content in RAM.
3. A structured answer is built from metadata and evidence, with a document card, Article/Clause/Point (or Section/Part for administrative documents), excerpt and effectivity status. Unverified-effectivity warnings apply strictly to the **11 statutory document types** (`constitution`, `code`, `law`, `ordinance`, `decree_law`, `order`, `joint_resolution`, `decree`, `circular`, `joint_circular`, `decision`); `resolution`, `directive`, `consolidated`, and all administrative/Party document types omit unverified-effectivity warnings while still warning if explicitly marked `REPEALED`/`REPLACED`/`SUSPENDED`. Single-document overview questions summarize the main Article/Section headings (filtering out dotted form templates). Provisions that merely mention the topic are distinguished from direct provisions. A question about a penalty, deadline or other strict matter with no suitable clause returns "not found" instead of a guess. Before labeling an excerpt, `synthesis/evidence_check.py` checks the subject and the requested aspect in local context. For percentages it checks the clause containing the figure. `workflow/chat_answer.py` separates direct and related excerpts. The “Trích đoạn đang áp dụng” label also requires appropriate effectivity and verification. Retrieval rank alone cannot establish legal status.
4. **Open original** calls the citation API; PDFs open at the relevant page, Word/TXT download the uploaded file. Permission and hash are re-checked on open.
5. **Request one page's text**: the USER selects the intended document and asks, for example, “Cho tôi nội dung text trang 17”. This means PDF page 17; a printed page number needs a verified mapping. The API checks ACL, source revision and page bounds. Stored extracted/reviewed text is returned directly; if unavailable or the user asks to reread the image, the backend renders only that page and a worker calls the local OCR stage. The interface shows progress, allows cancellation, copying and opening the original page, and preserves warnings or unreadable regions. AI image output is unverified and expires after one hour; it is not approved evidence.

The Admin OCR AI flow is separate from USER page reading. A CURATOR opens a draft version, chooses **Đọc lại trang này bằng OCR AI**, compares the image, existing text and proposal, edits if needed, then applies it as a new draft with an audit record. A different REVIEWER must still check the page and approve it. The source PDF is never overwritten.

**Evidence selection.** When a query names a document and provision, search matches the structural path before pagination. If Q&A retrieves the requested clause, it prefers that clause over a subordinate point. Before assigning direct evidence, Q&A checks each provision’s status and whether approved relations apply on the lookup date. Future, suspended, repealed or replaced provisions can appear only for context.

**Interpretation limits.** The `direct` label describes relevance. Effectivity and verification are separate checks. For supported questions about when a household without land papers started using land, the system combines the parent article’s conditions with the dates in the clause. A year containing a cutoff requires a more precise date. Applications already received require a separate check of transitional provisions. Timing alone cannot establish eligibility for a certificate.

### Document search

The page searches by meaning, all words or exact phrase, with filters for category, document type, security classification (within `clearance_rank`), publication date bounds, effectivity date, time range, and an opt-in **Bao gồm văn bản đã hết hiệu lực** (`include_expired`, off by default) toggle. By default, wholly expired documents (`repealed` / `replaced`) and individually `repealed` clauses inside partially-expired (`modified`) documents are excluded, while **Tạm ngưng hiệu lực** (`suspended`) documents remain visible with a clear badge and rank after active documents; checking `include_expired` includes expired documents consistently across Search, AI synthesis, Q&A, Document comparison/browsing/related recommendations, and Conflict review. Query normalization strips conversational prefixes (*"Cho tôi biết…"*, *"tìm quy định…"*), matches short document numbers without issuing-body suffixes (*"Luật 59/2014"*, *"Thông tư 56/2024"*), normalizes hyphenated dates (`DD-MM-YYYY` → `DD/MM/YYYY`), and smart-trims queries over 20 words to the top 20 significant terms instead of raising `422`. Active pagination `result_set` snapshots stay valid across unrelated concurrent approvals while remaining fail-closed (`410 RESULT_SET_EXPIRED`) whenever any previously authorized document is suspended, deleted, or ACL-revoked. Results are grouped by document, show matching clauses and are paged inside a unified viewport-locked `100dvh` shell that keeps the sidebar, topbar, left filter rail, and pagination bar pinned during long scrolling; document cards let standard users submit an expiry report (**Đề xuất báo hết hiệu lực**) for reviewer triage.

In meaning-based mode the UI sends `mode=auto`. Model expansion is optional via **Mở rộng thêm khái niệm bằng AI (chậm hơn)**. Keyword channels can work without an embedding index or model. Once results are available, `SearchPage.tsx` sends `status` and `verification` with the page request. The `_filter_scope` method in `backend/app/storage/comprehensive.py` filters the candidate set in SQL before pagination. It does not search the entire corpus again. See the [runbook](../search-v1-runbook.en.md).

### AI interpretation & parallel AI Overview

In **Grounded Q&A**, **AI Overview** (`POST /api/v1/synthesis`, `focused` mode) runs automatically in parallel inside the left pane after each question (enabled by default via the **Tự động tổng quan AI** toggle, automatically disabled whenever results exceed `EVIDENCE_MAX_AI_CLASSIFICATION_RANK`, and still triggerable manually via **Diễn giải AI** when auto-run is off or from Search). It selects up to 6–8 directly relevant clauses, separates what must be answered from what only shares the topic (supporting both legal aspects and 4 administrative aspects: `chi_tieu_so_lieu`, `tien_do_ke_hoach`, `nhiem_vu_phan_cong`, `ton_tai_kien_nghi`), selects a deterministic prompt profile (`normative` / `administrative` / `mixed`, replacing `"hieu_luc": "chưa xác minh"` with `loai_tai_lieu` and `ngay_ban_hanh` for normal administrative documents), and sends the selected clauses to the `summarize` stage model. Each returned statement is checked against evidence IDs, numbers, dates, Article/Clause labels, topic, level of support and signs of negation/exception; failing statements are dropped or marked for checking. The interface renders safe React-node bolding for key figures/dates/document numbers, a verified-claim counter (`Đã đối chiếu X/Y ý`), clickable `[number · Article]` citation pills jumping directly to the right pane, and a **Tất cả / Nguồn AI viện dẫn** filter; **Continue interpreting** processes additional documents. If the model fails or evidence is insufficient, the deterministic Tier 1 summary and original evidence remain intact. Rule-based checks do not guarantee a legally correct interpretation.

```mermaid
sequenceDiagram
 participant U as Interface
 participant API as API / workflow
 participant DB as PostgreSQL
 participant M as Assigned model
 U->>API: Question + session
 API->>DB: Permission, approved documents, retrieval and effectivity
 DB-->>API: Candidates + sources
 API-->>U: Evidence cards and deterministic Tier 1 summary (SSE)
 U->>API: Parallel AI Overview (auto by default unless above clearance cap) / AI interpretation
 API->>M: Question and permitted evidence
 M-->>API: Structured proposed statements
 API->>API: Verify and drop / flag
 API-->>U: AI Overview (with verification counts & citations)
 U->>API: Open original
 API->>DB: Check ACL, provenance and hash
 API-->>U: Source file or error
```

The page-reading flow uses the same API/backend and ACL checks; only the requested page image is sent to the local `ocr` profile. That profile must be an approved, tested Ollama vision profile assigned to the stage; the worker is disabled by default. `qwen3.5:4b` was used in a real-model test, but the Model Registry selects the runtime model from configuration; the application does not hard-code it.

### Document and version comparison

Within the user's ACL and 4-level security clearance scope, the comparison module supports three modes: (1) **Version comparison** between two approved versions of the same document (including versions withdrawn into history after a correction approval), (2) **Base vs. amending/supplementing** bidirectional lookup backed by `node_amendments` and node-level diff (`GET /api/v1/nodes/{node_id}/diff`), and (3) **Cross-document comparison** of two documents on the same topic. Users pick documents directly from the shared `DocumentBrowser` (`GET /api/v1/documents/browse`) with related-document recommendations (`GET /api/v1/documents/{document_id}/related`) without memorizing document numbers. Deterministic analysis (`analysis/signals.py`, `comparison/`) aligns clauses and extracts normative signals (quantities, currency, percentages, deadlines, obligations/prohibitions, authorities), enforces ACL/SHA-256 on per-page original links (`GET /api/v1/compare/nodes/{node_id}/original`) and exports Markdown reports. Optional **AI summary** verifies each statement against stored quotes, enforces accented Vietnamese output (`has_valid_vietnamese_diacritics`), and flags unverified claims as `Cần thẩm định` (Needs review).

### Conflict, overlap & authority hierarchy review

A USER selects a scan scope through three modes: **Direct 2–20 documents** (via `DocumentBrowser` with **Gợi ý văn bản liên quan**), **Quick topic search** (pre-selecting matching documents and restricting clauses via `topic_query`), or **Single category scan** (previewing the live document count and warning before exceeding the 20-document cap). Deterministic pair generation and signal analysis (`conflicts/detector.py`) automatically exclude universal Vietnamese legal boilerplate (*Quốc hiệu / Tiêu ngữ*, VBHN consolidation preambles, legal bases, effective-date/enforcement clauses, recipient blocks, bare `Điều` titles), preserve accented Vietnamese agency names, and flag *potential contradictions*, *overlaps*, *exceptions/elaborations* and *existing amendment relations*. `conflicts/precedence.py` infers issuing bodies from document-number suffixes when missing and evaluates advisory hierarchy from `legal_authority_rules` (36 seeded Vietnamese rules from `0018` + `0029`, plus SYS_ADMIN-managed internal rules). Optional **Add AI analysis** (`ConflictScanWorker`) defaults to off; when enabled it passes document titles to filter unrelated domains, verifies Vietnamese diacritics, checkpoints progress after every AI call, and surfaces both the **Phân tích từ AI** callout and color-coded conflict highlights on Side A / Side B. Recent scan history stays compact with explicit scope labels (*Category / Topic / Documents*) and supports safe deletion/cleanup (`DELETE /api/v1/conflicts/scans/{run_id}`, `POST /api/v1/conflicts/scans/cleanup`, blocking deletion of runs linked to amendment drafts). All findings remain advisory suggestions; Admin triage creates `node_amendments` strictly in `draft` status and never modifies approved effectivity automatically.

### Report Synthesis (`Tổng hợp & Báo cáo`)

**Source selection.** `ReportSynthesisPage.tsx` supports combined, system and local sources. `POST /api/v1/reports/discover` searches authorized documents. The default is 20 candidates, the maximum is 100 and the UI requests 100. A blank question requires a category, a document type or a publication date bound. Effective dates and inclusion of expired documents refine that scope. Reporting periods and publication dates are distinct.

**Evidence selection.** In `backend/app/reports/`, `engine.py` handles browsing and retrieval. For eligible calculations, `discovery.py` checks issuer names within scope, indicators and reporting periods. Ambiguous abbreviations prompt for full names. If an entity is missing from the matched results, candidates remain available for manual review. The UI only auto-selects eligible items when the result list is complete and they fit the remaining slots.

**Temporary files.** `extractors.py` supports PDF, DOCX, DOC, TXT, XLSX and CSV. The API allows 25 MiB per file and 64 MiB per upload request. PDF processing runs in a separate process. Extraction preserves tables, groups headings and handles repeated headers and footers. `ReportStore` holds up to 20 files and 20 runs per account in process memory, with a default 60-minute lifetime. Logout calls `purge_principal` on the serving process.

**Report runs.** `POST /api/v1/reports/runs` takes 1–20 sources in total. Discovery and execution use `as_of_date` and `include_expired`. The service applies access, source verification and audit policies when reading system documents. It disables AI for a run above the classification threshold. Fast extraction uses `use_ai=false`. Local AI uses the `report` stage and separates optional proposals from grounded output.

**Output.** `intent.py`, `facts.py` and `operators.py` analyze indicators, units, periods, entity, sub-unit or national scope and numeric precision. The direct answer shows supported calculations or identifies missing data. Approximate values cannot justify an exact difference. Verification flags items for review with `needs_review`. The source-match badge reports automated checks. Users can open linked system originals or copy Markdown.

**Progress.** `GET /api/v1/reports/estimate` supplies an estimate. **Dừng** requests cancellation. At widths of `1,121 px` and above, source and result panes scroll independently with an opaque sticky submit bar at the bottom of the left pane (`z-index: 12`). At widths `<= 1,120 px`, both panes stack into a single column to prevent clipping on smaller PC screens (such as `1024×768`). Similarly, Document Search moves its filter rail below the search input at `<= 1,180 px` so the search box and **Tìm kiếm** button remain above the fold.

## 6. Retrieval, effectivity and indexes

The backend combines lexical channels (`vietnamese-tone-v4`, stored `tsvector` + GIN indexes from `0026`, `corpus_term_df` IDF cache, `QueryIntent` extraction for doc types/year/latest `sort_latest`, `"Nơi nhận:"` distribution-footer stripping without mutating `text_original`, bidirectional citation parsing, phrases, accented/unaccented keywords, titles, document numbers, budgeted sub-transaction metadata boosts, and deterministic Search v1 paging before `LIMIT`), the approved `concept_terms` channel (with opt-in LLM expansion), and the semantic channel (`EMBED_TEXT_CHARS=2000` with hierarchical headings, partitioned partial HNSW `m=16, ef_construction=128`, single-flight + LRU query embedding cache). Intent-weighted RRF fuses the channel rankings; LLM or cross-encoder reranking is optional and disabled by default (`EVIDENCE_RERANK_DEFAULT=false`, `EVIDENCE_CHAT_RERANK_ENABLED=false`). Candidate, timeout (`EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS=8000`) and concurrency (`EVIDENCE_SEARCH_SLOTS=8`, `3.0 s` queue wait) limits keep the system responsive under load.

Effectivity is modelled with time intervals, verification state and amendment/replacement relations, accelerated by partial indexes in migration `0028` (`document_effective_intervals_expired_idx`, `node_effective_intervals_expired_idx`, `effectivity_snapshot_revisions_active_idx`). The system distinguishes a machine proposal from a verified state and lets reviewers handle it in the **Hiệu lực văn bản** (Effectivity) section; unverified information is never presented as a firm conclusion. Only `REVIEWER` (with review permission on the category) and `SYS_ADMIN` may directly mark a document wholly expired (`repealed` / `replaced`, supporting open-ended `valid_for_to = NULL`) or revoke that status from **Quản lý văn bản** and the **Hiệu lực** tab; regular users may submit advisory expiry proposals (`effectivity_expiry_reports`, `POST /api/v1/effectivity/documents/{document_id}/expiry-reports`, enforcing RLS and anti-oracle `404`), which never mutate legal effectivity until approved. `publish_snapshot()` safely elevates to system RLS context and restores the caller's GUCs in a `finally` block so `REVIEWER`-triggered snapshot publication never builds an empty snapshot. Node-scoped relations (`replace`, `suspend`, `modify`, `repeal_partial`) read each item's own effective date when stated, split sentences naming multiple target Articles/Clauses into one proposal per target, and leave the target empty (blocking approval with `RELATION_TARGET_REQUIRED`) when a sentence states "replaces part of / some articles" without naming a specific Article; after approval, repealed nodes are hidden from default search, wholly `repealed`/`replaced` documents are excluded by default unless `include_expired=true`, `suspended` documents stay visible with a clear **Tạm ngưng hiệu lực** badge ranked after active documents, and amended nodes receive `modified` (`unverified`). Retrieval picks the version suitable for the date and policy in use; historical comparison may show results different from the default search.

Embedding turns approved nodes into vectors stored in PostgreSQL/pgvector with an HNSW index per model and dimension. When the model changes, preflight tests connectivity, vector output, dimension, permission and node count; after confirmation a worker creates/fills vectors and builds and checks the new index (`_sample_check` joins hierarchical `parent1..3` labels to match `ELIGIBLE_NODES_SQL`, evaluates a batch of 5 representative nodes using median cosine similarity to avoid single-node false positives, and synchronizes `embedding_indices.node_count`). The switch happens only if checks succeed; the old index is kept and keeps serving during the build. A job can be paused, resumed, retried or cancelled. Nodes approved later can be filled in; the query model must match the serving index.

## 7. Model Registry and AI

The registry stores local/LAN model profiles: adapter (`ollama_local`, `vllm_local`, `llama_cpp_local`, `openai_compatible` on `/v1`), endpoint, model ID, capabilities, version, data zone (`internal` or `restricted`), approval status and connection; routes bind each function to a profile in the sole active mode (`LOCAL`). The interface is split into **1. Mô hình AI** (AI models), **2. Phân công AI** (AI assignment), **Embedding (tìm theo nghĩa)**, and **Nhật ký Kiểm toán** (Audit log, accessed via **Mô hình AI & Kiểm toán**). `EndpointPolicy` allows only loopback hosts (`localhost` / `127.0.0.1` / `::1`) or private-LAN endpoints explicitly listed in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. A test evaluates configuration, connection, model list and model response; saving in a not-ready state is allowed only when the administrator explicitly chooses it. If a LAN model server requires a Bearer token, set `EVIDENCE_LOCAL_AI_TOKEN` in the backend environment; no API keys or key store exist in the DB or UI.

An assignment has a primary model and an optional local fallback within stage-policy limits (`stage_policies`, updated in migration `0031`): interactive stages allow `timeout_seconds <= 30 s` in `stage_policies` (falling back to `EVIDENCE_AI_TIMEOUT_SECONDS`, default/max `120 s`, when unset), while `report` allows `timeout_seconds <= 120 s` and `max_output_tokens <= 8,192` (defaulting to `4,096` tokens when unset in `stage_policies`, always using `force_max_tokens=True` so small Q&A profile `max_tokens` limits do not truncate multi-section report JSON; if unassigned, `report` reuses `summarize`'s route candidates while preserving `report`'s own stage policy and `ai_usage_events(stage='report')` telemetry). Only an unreachable connection failure (`AdapterError.unreachable`) places a profile on the 60-second cooldown (`UNREACHABLE_COOLDOWN_SECONDS`); a plain read timeout (`ai_timeout`) falls back safely for that turn without triggering the 60-second cooldown. Changing the **Diễn giải AI** or **Tổng hợp & Báo cáo** model changes only the text-generation route and does not recreate vectors. Changing the **Embedding** model needs the index creation/verification process above. External cloud AI APIs are completely removed.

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

`deploy/lan-portable/` holds the Windows LAN launcher source (supporting both `seed\` restore mode and **clean-DB first-boot bootstrap** via `scripts/bootstrap_clean_portable.py`, 24/7 background supervision via Windows Scheduled Task `EvidenceRAG_Server`, and a zero-dependency ASP.NET 4.x IIS Reverse Proxy in `deploy/lan-portable/iis_site/EvidenceReverseProxy.cs` paired with `setup_iis_dns.ps1` for automated **HTTPS 443 SNI** binding defaulting to `https://tonghop.p11.bca`, HTTP `80` → HTTPS `443` `301` redirect, real-time SSE flushing, PDF `Range` forwarding, and safe coexistence alongside existing IIS sites). `scripts/build-clean-portable.ps1` packages the **All-in-One Clean Portable** distribution (Python 3.11, PostgreSQL 18.6 + pgvector, Ollama + 3 local models supporting both `manifests` and `manifests-v2`, Tesseract `vie+eng+osd`, built `frontend/dist`, `EvidenceReverseProxy.dll`, and 1-click Vietnamese `.bat` launchers). `deploy/r760-production/` provides multi-worker Windows Server 2025 production templates (1–2 × Dell PowerEdge R760 + RTX 5880 Ada, Caddy TLS, PostgreSQL 18.6, RAM-only Valkey/Memurai). PostgreSQL (`55433`) and local AI services (`21434`) listen on loopback or allowlisted LAN endpoints, while the web endpoint (`8800` direct or `443` via IIS SNI) enforces mandatory HTTPS. Always verify a concrete package against its delivered `MANIFEST.json` and `checksums.sha256`.

Backup creates a snapshot of the database and file store with hashes; restore verifies the copy, requires confirmation and keeps the pre-restore data according to the launcher. Protect backups like business data. Detailed procedures and per-package limits: see the [user guide](USER_ADMIN_AND_AI_GUIDE.md) and `deploy/lan-portable/README.en.txt`.

## 10. Limits and verification

The [28 December retest](../kiem-thu-2026-12-28/kiem-tra-lai/Bao-cao.md) compares the same 100 queries across two runs. The [QA report](../KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md) records case results, PDF comparisons, session limits and outstanding work. Local tests alone cannot establish PostgreSQL, AI model, sustained load or LAN Portable acceptance.

Earlier milestones introduced page reading and OCR, comparison, conflict review, internal AI, classification levels and LAN HTTPS. December updates added indexes, document type recognition, effectivity relationships, hierarchy rules and report synthesis. See the [migration list](../../backend/app/migrations/README.md) for the schema history.

- The Portable build from 2026-11-11 uses `qwen3:1.7b` and is no longer released. Do not assume OCR AI, Document Comparison, Conflict Review, v1.6.0, or ADR-012 changes are present in that older build.
- The **All-in-One Clean Portable** package (`scripts/build-clean-portable.ps1`) with IIS HTTPS `443` SNI (`https://tonghop.p11.bca`) has been built and verified on a separate offline Windows Server running alongside another IIS service (cleanly bootstrapping 31 migrations, 31 categories, 4 starter accounts, 3 `ready` local Ollama profiles, and an active 1,024-dim HNSW index); nonetheless, model, runtime, and data availability in any delivered archive must always be checked against its `MANIFEST.json` and `checksums.sha256`.
- OCR can be wrong, especially document numbers and conditions; the reviewer must compare. Automatic interpretation checks do not replace legal review. Retrieval limits, timeouts, concurrency and missing indexes can affect results.
- Executable verification sources: `scripts/verify.ps1`, `scripts/validate_architecture_invariants.py`, `docs/openapi.json`, and the corresponding source code. Always treat deployed code, schemas, and configuration as authoritative.
