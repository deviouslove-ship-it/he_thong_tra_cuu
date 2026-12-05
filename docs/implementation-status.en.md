**Language / Ngôn ngữ:** [Tiếng Việt](implementation-status.md) · English

English counterpart of `docs/implementation-status.md`. The Vietnamese file is the original.

# Implementation status

> **[Not implemented — see ADR-010]** Every passage in this document about the Gold question set, trap set, calibration and held-out is not implemented, per [ADR-010](architecture-decisions/ADR-010-khong-trien-khai-bo-cau-hoi-gold.en.md). The rest remains unchanged.

Updated 2026-12-05. This document records only the **current** status; the course of each round is in the reports under “History”. Do not treat the application as having passed acceptance: no business administrative document (văn bản) has been approved, and there is no Gold [Not implemented — see ADR-010]; real models have so far only been tried on temporary databases (G1–G5 & 20-PDF `chinhphu.vn` UAT).

## 10,000-User Scale Optimization, Search Accuracy, Concept Dictionary & Full-App UI Hardening (2026-12-04–05)

- **Phase 1 — Performance Bottlenecks & Fail-Closed Audit (`0025_perf_auth_rls_triggers.sql`):**
  - Added `AuditBatchWriter` (`backend/app/audit_batch.py`, `append_audit_batch` in `audit.py`) for single-transaction group-commit preserving the SHA-256 hash chain (`verify_audit_chain` 100% valid); enforces **fail-closed** auditing (`503 AUDIT_UNAVAILABLE`) whenever a durable commit fails for any query touching `classification_rank >= 1` documents.
  - Collapsed `resolve_token` to a single SQL query (preserving 0-second revocation while throttling `last_activity_at` updates to 30 s); split interactive (`EVIDENCE_DB_POOL_MAX=16`) and background (`EVIDENCE_BG_DB_POOL_MAX=4`) DB pools; pooled `httpx.AsyncClient` across AI adapters and cross-encoder; defaulted `think=False` on `ollama_local`, `ai_label_budget=0` during synthesis, and `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`.
- **Phase 2 — Retrieval Accuracy & Concept Dictionary (`0026_search_tsvector_and_df_cache.sql`):**
  - Upgraded Vietnamese normalization to `vietnamese-tone-v4` (`unicode_norm.py`, preserving `"lí"`), added bidirectional legal citation parsing (`legal_citation_parser.py`), stored generated `tsvector` + GIN indexes and `corpus_term_df` IDF cache (`app_refresh_corpus_stats()`), prevented demotion of high-cosine semantic/approved concept hits (`relevance.py`), raised `EVIDENCE_EMBED_TEXT_CHARS=2000` with hierarchical headings, tuned HNSW to `m=16, ef_construction=128`, added single-flight + LRU query embedding caching, and weighted RRF by query intent.
  - Turned automatic LLM query expansion off by default (`EVIDENCE_AI_EXPAND_ON_SEARCH=false`), relying on approved `concept_terms` (with `scripts/seed_legal_abbreviations.py` and the Admin **Từ điển khái niệm** panel `ConceptDictionaryPanel.tsx` enforcing separation of duties); users can opt into AI expansion per search on `SearchPage`.
- **Phases 3 & 4 — Multi-Worker RAM-Only `StateStore` & R760 Production Templates:**
  - Added `backend/app/state_store/` (`MemoryStateStore` default + optional RAM-only `RedisRamStateStore` via `EVIDENCE_STATE_STORE_URL` with `save ""` / `appendonly no`), raised configurable per-worker capacities (`EVIDENCE_SEARCH_SLOTS=8`, `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS=3.0`, `EVIDENCE_MAX_CHAT_SESSIONS=2000`, `EVIDENCE_MAX_RESULT_SETS=2000`, `EVIDENCE_MAX_SYNTHESIS_STATES=1000`), added `_PublicPdfCache` strictly for `classification_rank = 0`, added bounded `Retry-After` retries in `frontend/src/api/client.ts`, and added Dell PowerEdge R760 (Windows Server 2025) production templates in `deploy/r760-production/`.
- **Full-App UI/UX Polish & Authority Extraction Fix (2026-12-05):**
  - Fixed trailing `"ban"` authority extraction leaks in `conflicts/detector.py` (unwrapping soft PDF line breaks before lowercase continuations like `ban\nhành` and stripping dangling verb fragments while preserving `Ủy ban`).
  - Unified the web app onto a viewport-locked `100dvh` App Shell (`styles.css`), replacing `#root { overflow-x: hidden }` with a single `.app-main` scroll region (`overflow-y: auto; overflow-x: clip; scrollbar-gutter: stable;`) so `.app-sidebar`, `.app-topbar`, `.search-filter-rail`, `.search-pagination`, and `.admin-user-editor-card` stay properly pinned during deep scrolling; compacted the footer to one row (~29 px); eliminated clipping in 2-column `DocumentComparePage`, `AdminPortal` Users table, `Nhật ký Kiểm toán` filter buttons (with auto-refresh on tab switch + **Làm mới nhật ký** button), and removed default list bullets/indent on `ul.admin-list`.
- **Verification (2026-12-04–05):**
  - Backend: `ruff` clean, `mypy` clean (**128** files), **26** migration pairs (`0001`–`0026`), full PostgreSQL 18.6 `pytest` **627 passed**, `evaluate_search.py --self-test` passing.
  - Benchmark `scripts/load_test_baseline.py` (PG 18.6, 200 docs × 50 nodes, concurrency 24): durable audit `748 → 6,241 req/s` (p95 `53.8 → 5.24 ms`); secret auth `2,824 → 4,511 req/s` (p95 `26.4 → 6.63 ms`); RLS `681 → 992 req/s`; concurrent search `8/80 OK (72 429s) → 80/80 OK (0 429s)`.
  - Frontend: `vitest` **30 files / 177 passed**, `tsc --noEmit && vite build` clean.
  - Live browser UAT (`1280×800` & `1440×900`, disposable DB cleaned up afterward): batch-uploaded **20/20** real PDFs downloaded from `chinhphu.vn` (up to `31.57 MB`; 6 image-only scans properly blocked from approval with HTTP 409 until OCR'd), verified all 6 accounts / 5 roles (`USER` normal vs secret, `CURATOR`, `REVIEWER`, `AUDITOR`, `SYS_ADMIN`), verified `verify_audit_chain()` valid across `1,545` events, and verified zero horizontal overflow and pinned sidebar/topbar/filter rail/pagination across `+1000px` scroll.

## 14 retest fixes, 3 defects found by live experiment & dead-code cleanup (2026-12-01)

This round started from the retest report on `05c972a`, then re-measured on `fbb9647` against real data (105 BCA documents, `qwen3:1.7b`, `qwen3-embedding:0.6b`) before fixing.

- **Upload and review:** after a duplicate-PDF rejection the rejected file is no longer kept behind the scenes (`AdminPortal.tsx`), so the next pick is not offered as "promote into a batch"; `OCR_AI_DISABLED`/`OCR_AI_NOT_CONFIGURED` are reported before document scope is checked instead of returning `DOCUMENT_NOT_FOUND` (`api/v1/ocr_ai.py`, `documents/ocr_ai_store.py`); the edit dialog only promises a new version when a version-level field really changed (`AdminDocumentDetail.tsx`); the review note and category ticks are bound to one draft instead of the whole queue (`AdminPortal.tsx`).
- **Search and Chat:** a document number typed with stray spaces (`47/2024/QH 15`) is normalised before the metadata lookup (`storage/authorized_search.py`, `storage/relevance.py`); the chat summary is cut around the figure instead of a hard 240 characters (`workflow/chat_answer.py`).
- **OCR:** garbage lines are dropped from page text and from the text given to the model, with a table-page warning (`documents/ocr.py`, `documents/native_pdf.py`, `documents/ocr_ai.py`, `synthesis/checks.py`).
- **Comparison, conflicts and effectivity:** a changed wage figure counts as a core change (`comparison/diff.py`); "Find related documents" queries tier `direct` before widening to `related` (`ConflictReviewPage.tsx`); a zero-pair scan states why instead of the "no conflicts" sentence (`conflicts/worker.py`); a "Nơi nhận:" block is no longer read as the clause's authority (`conflicts/detector.py`); citation extraction accepts every Unicode hyphen variant, no longer takes the basis law as a repeal target, and does not emit duplicate rows (`effectivity/extract.py`).
- **Account administration:** an automatic wrong-password lockout shows the right state and unlocks in one action (`admin_services.py` returns `locked_until` and `auto_locked`; `AdminPortal.tsx` renders three separate states).
- **Three defects only live runs exposed:** (1) `_SPLIT_RE` treated `.` and `,` as sentence breaks, so `5.700.000` became `5`/`700`/`000` and a question about an amount matched nothing — figures are now kept whole in `storage/relevance.py` and `storage/search.py`; (2) the exact channel used the unfiltered term list, so a natural question dropped to zero rows — it now uses the filtered list in `storage/comprehensive.py`; (3) `auto_locked` was missing from the user-list response (see the administration item above).
- **Dead-code cleanup:** removed `generate_password`, `Principal.can_access_category/document/classification`, `source_file_name`, `_extract_authority_phrases`, `OVERLAP_LEXICAL_THRESHOLD`, the unused `Provenance` class and the empty root `store.py`.
- **Verification:** backend `pytest` (**558 passed, 1 skipped** with PostgreSQL), `ruff` clean, `mypy` clean (123 files); frontend `vitest` (**172 passed / 29 files**), `tsc --noEmit`, `eslint --max-warnings=0`, `vite build` all pass. Before/after on real data: the natural-question exact channel went from `0` to `110`/`134` rows; `5.700.000` went from `['5','700','000']` to one token; `auto_locked` went from missing to `true`.
- **Known limits:** the real corpus has no wage-table document and no "Nơi nhận" pair that also conflicts, so these three fixes are proven by unit tests rather than measured on real data.

## Mandatory LAN HTTPS, Read-Only PDF Active-Content Blocking & Complete Tauri Removal (2026-11-29 — ADR-012)

- **Mandatory HTTPS (TLS 1.2+) for all LAN deployments (no HTTP option):** added `backend/app/tls.py` (zero extra dependencies, calling OpenSSL `libcrypto` bundled with Python) to auto-provision and rotate a two-tier local LAN CA + ECDSA P-256 server certificate with full `SAN` coverage (current LAN IPs, `127.0.0.1`, `::1`, `localhost`, hostname) under `secrets\tls\`, or validate an institutional PEM pair via `EVIDENCE_TLS_CERTFILE`/`EVIDENCE_TLS_KEYFILE`; added pure-ASGI `_TransportSecurityMiddleware` (`backend/app/main.py`) rejecting non-HTTPS requests with `426 HTTPS_REQUIRED` and setting `Strict-Transport-Security`, `X-Content-Type-Options`, and `Referrer-Policy`; enforced mandatory HTTPS across `deploy/lan-portable/`, `deploy/portable/`, `scripts/start-local-stack.ps1 -Lan`, and added `deploy/lan-portable/tools/Trust-LAN-CA.bat`.
- **Read-only PDF active-content blocking & PDF response CSP:** added `inspect_pdf_active_content()` in `backend/app/documents/provenance.py` blocking `/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, and dangerous `/OpenAction`/`/AA` targets (including `#XX` hex-escape decoding and bounded `/ObjStm` `FlateDecode` inspection) with `PDF_ACTIVE_CONTENT_FORBIDDEN` (`HTTP 422`), without mutating original bytes (`SHA-256`, digital signatures, metadata, and embedded `Tr=3` OCR layers remain intact); attached a script-blocking `Content-Security-Policy` to every `application/pdf` response.
- **Complete removal of `src-tauri/` and desktop Orb code:** deleted `src-tauri/`, `frontend/src/desktop/bridge.ts`, `DesktopOrb.tsx`, `ChatAgentDock.tsx`, frontend Tauri/Orb branches, default `tauri://` CORS origins, and `-LaunchDesktop` in `scripts/start-local-stack.ps1`; standardized on 100% Web LAN.
- **Verification (2026-11-29):** Backend `ruff check`, `mypy` (`123` files), `pytest` (`404 passed, 77 PG integration tests skipped without EVIDENCE_TEST_DATABASE_URL`, including `test_tls.py` and `test_pdf_security.py` covering all 12 real decree PDFs); Frontend `eslint` (`0` warnings), `vitest` (`141 passed`), `vite build`; `validate_no_literal_runtime_paths.py`, `validate_migrations.py`, `export_openapi.py --check`, `polarity_tests.py`, `temporal_graph_tests.py`, and PowerShell AST checks (`4` `.ps1` files) all passing.

## Conflict Review Accuracy, Color Highlighting, Smart Document Browser & Scan History Management (2026-11-29)

- **Shared Vietnamese diacritics guard & clean localization:** added `has_valid_vietnamese_diacritics()` (`backend/app/synthesis/checks.py`) to reject unaccented AI outputs in both **Conflict Review** (`conflicts/ai_screen.py`) and **Document Comparison** (`comparison/summarize.py`); preserved accented Vietnamese agency names in `conflicts/detector.py` explanations instead of folded ASCII tokens.
- **Higher conflict detection accuracy & responsive progress:** filters universal Vietnamese legal boilerplate (*Quốc hiệu / Tiêu ngữ*, VBHN consolidation preambles, legal bases, effective-date & enforcement clauses, recipient headers, and bare single-line `Điều` headings), expands generic legislative stopwords, tightens `overlap` thresholds, passes document titles into AI screening, infers issuing bodies from document-number suffixes (`conflicts/precedence.py`), supports optional `topic_query` filtering, and checkpoints `progress_done` after every AI call (`conflicts/worker.py`).
- **Color-coded conflict highlighting & AI analysis box:** added `frontend/src/components/conflictHighlight.ts` rendering non-overlapping WCAG-AA highlights across 5 categories (*AI quote*, *deadlines/thresholds*, *deontic polarity*, *authority*, *overlap*) with a 1-line legend and a dedicated **Phân tích từ AI** (`signals_json.ai_screen.summary_vi`) callout on `ConflictFindingCard` and `ConflictTriagePanel`.
- **Smart document browsing (no need to memorize numbers) & scan history controls:**
  - Added RLS + 4-level clearance-enforced APIs: `GET /api/v1/documents/browse`, `GET /api/v1/documents/{document_id}/related` (`backend/app/documents/browse.py`, `api/v1/user.py`), `DELETE /api/v1/conflicts/scans/{run_id}`, and `POST /api/v1/conflicts/scans/cleanup` (`conflicts/store.py`, `api/v1/conflicts.py`), synced to `docs/openapi.json`.
  - Built shared `frontend/src/components/DocumentBrowser.tsx` for **Conflict Review** (3 modes: *Direct 2–20 docs*, *Quick topic search*, *Category scan* with pre-scan document count and automatic hiding of duplicate doc-type filters) and **Document Comparison** (with related-document suggestions for Side B).
  - Compacted **Lượt quét gần đây** (default 5 latest runs inside a `320px` scrollable box with *Thu gọn / Xem tất cả*, explicit *Category / Topic / Document* scope labels in both history and detail views, plus per-run **Xóa** and bulk **Dọn lịch sử** while protecting runs linked to amendment drafts).
- **Verification (2026-11-29):** Backend `ruff check app tests`, `mypy app` (`122` files), `export_openapi.py --check`, `validate_no_literal_runtime_paths.py`, and `pytest` (`105 passed` on conflict/precedence/comparison/browse suites); Frontend `npm run lint` (`0` warnings), `npm test` (**27 files / 143 passed**), and `npm run build` all passing.

## Unified UI Redesign, 2 Selectable Themes & Red Secret-Level Text (2026-11-29)

- **2 user-selectable themes (`tokens.css`, `themeStore.ts`):** users can switch live between **Xanh Công Vụ (`civic`, default)** and **Xanh Ngọc & Giấy Ngà (`archival`)** via 2 compact icon buttons inside the account dropdown (or pre-login toggle), persisted in `localStorage` with zero flash on load.
- **Consistent red text for classified levels:** all badges, banners, filter chips, and selectors for `Mật`, `Tối mật`, and `Tuyệt mật` use red text (`#b91c1c` / `#991b1b` / `#7f1d1d`) verified for WCAG `>= 4.5:1` across both themes (`contrast.test.ts`).
- **Collapsible left Sidebar + minimal Topbar:** consolidates *Tra cứu & Phân tích* and RBAC-scoped *Quản trị & Kiểm duyệt* into one collapsible Sidebar; minimal Topbar houses the page breadcrumb and account dropdown (*Cấp độ mật*, theme icon switcher, self password change, logout); Search uses a sticky left filter rail + segmented mode control; Admin Users uses a filterable table + sticky editor card (upgraded to a unified `100dvh` viewport-locked shell, `54px` Topbar, single-row footer, and `236–300px` sticky filter rail on 2026-12-05).
- **Frontend verification (2026-11-29):** `npm run lint` (`0` errors/warnings), `npm test` (**27 files / 143 passed**), `npm run build` passing, and `validate_no_literal_runtime_paths.py` clean.

## 4-Level Classification Security, RLS, Vietnamese UI Localization & Icon Upgrade (2026-11-28)

- **4-level security classification & database-enforced RLS (`0020`–`0022`):** enforces 4 document classification levels and user clearance ranks (`0 = THUONG`, `1 = MAT`, `2 = TOI_MAT`, `3 = TUYET_MAT`), clearance expiration, *No Read Up* across all search/chat/comparison/conflict/effectivity paths, partitioned partial HNSW indexes per `classification_rank`, PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY` (`app_current_user_id()`, `app_document_readable()`), and immediate session/`ResultSetStore` revocation when clearance is lowered.
- **Envelope encryption & local AI threshold:** applies `AES-256-GCM` Envelope Encryption to newly stored PDF/original files (`enc_version=1` with backwards compatibility for `enc_version=0`), AI High-Water Mark labels, automatic `ephemeral` session isolation & log redaction when touching `>= MAT` evidence, and `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3` (local AI enabled for all 4 levels by default, configurable). See [phuong-an-bao-mat-va-phan-cap-do-mat.md](phuong-an-bao-mat-va-phan-cap-do-mat.md).
- **Preserved category ABAC scoping, full Vietnamese localization & offline icons:** retains the **Danh mục được tra cứu** UI controls (`users.all_categories = false` default in `0020`; `0022` expands the `authorized_categories` view when `all_categories = true`, preserving `review_category_ids` for **Thẩm định nguồn** `REVIEWER` and `explicit_acl_only` / `document_acl` exceptions), localizes role names (`roleLabels.ts`), audit logs, and authority-rule issuing bodies into clean Vietnamese without internal notes, restricts the Admin **Thẩm định mâu thuẫn** tab to `REVIEWER` (`canReview`, while backend `require_document_reviewer` also permits `CURATOR`), adds document selection in `EffectivityReviewPanel`, and bundles `lucide-react` (`^1.83.0`) offline.
- **Admin safeguards & RLS search optimization (`0023`–`0024`) + end-to-end audit & doc sync (2026-12-02):** expands to **24 migration pairs** (`0001`–`0024` with `0023_admin_safeguards` and `0024_rls_search_performance`), completes runtime/UI/dead-code hardening, and synchronizes VI/EN documentation.
- **Latest verification (2026-12-02, without `EVIDENCE_TEST_DATABASE_URL`):** Backend passed `ruff check app tests`, `mypy app` clean across **123** source files, and `pytest` **517 passed, 98 skipped** (98 PostgreSQL integration tests skipped without `EVIDENCE_TEST_DATABASE_URL`); Frontend passed `npm run lint` (0 errors/warnings), `tsc --noEmit && vite build`, and Vitest **29 files / 176 passed**; `export_openapi.py --check`, `validate_migrations.py` (**24** pairs), `validate_no_literal_runtime_paths.py`, `evaluation/search_eval/self_test.py` (**27** tests), `polarity_tests.py` (**4** cases), and `temporal_graph_tests.py` all passed. (Prior live PostgreSQL 18.6 + `pgvector` milestone run on 2026-11-28 passed `451 passed, 1 warning`.)

## Two-pane Q&A and the Portable package (2026-11-11)

- The Q&A screen is split into two panes: the current session's question-and-answer history on the left, and the answer and evidence (căn cứ) on the right. The evidence list computes how many cards fit the pane height and recomputes when the size changes; click `[n]` in the answer to scroll to the matching evidence and mark that card.
- Article (Điều)/Clause (Khoản)/Point (Điểm)-level effectivity (hiệu lực) relations support replace (thay thế), amend (sửa đổi), supplement (bổ sung) and repeal (bãi bỏ); an authorized officer approves proposals and confirms a separate application date. Lookup can choose a date in order to see the status at that time. The effectivity date of a replace relation may be moved earlier; a yellow warning note states that the node-level status has not been verified, or that the query date is past the data date.
- The Windows LAN Portable build from that round contained 105 administrative documents and 7,447 vectors. That build is no longer released and has not been rebuilt from the current source.
- The source is described at commit `861fa34`. The G5 figures in the history section below use the old experimental database.

## Refining proposals and node scope for Article (Điều)/Clause (Khoản)/Point (Điểm)-level effectivity (hiệu lực) (2026-11-11)

- **Distinguish `replace` and `modify`, and preserve `source_path`/`target_path`** (`backend/app/effectivity/extract.py`, `store.py`, `node_paths.py`):
  active and passive sentence patterns that replace (thay thế) a specific unit (`"Điều X thay thế Điều Y"` — "Article X replaces Article Y", `"Thay thế khoản 2 Điều 4 như sau"` — "Replace Clause 2 of Article 4 as follows",
  `"Quy định tại Điều 5 thay thế quy định tại Điều 3"` — "The provision at Article 5 replaces the provision at Article 3", Appendix, Form) create a proposal with `action="replace"`, `scope="node"`,
  keeping both `source_path` and `target_path` in full; it is lowered to `modify` only when the sentence is `thay thế (cụm )từ` (replace the word, or replace the phrase). Two replace proposals
  for the same target from two sources or two different dates are both kept, through a distinguishing key (`|src=...|from=...`).
- **A separate effectivity date for each item**: each amend (sửa đổi)/replace (thay thế)/repeal (bãi bỏ) item prefers to read `"từ ngày D"` ("from date D") in that item's own lead-in
  (ignoring the quotation inside double quotes and the part after `"như sau"` — "as follows"), and only if that is absent uses the whole
  administrative document's (văn bản) `effective_from`; if one item states several different dates, leave `valid_from=None` so the reviewer enters it.
- **Split several targets in the same sentence**: a sentence of the form `"Điều 5 và Điều 6 thay thế Điều 3 và Điều 4"` ("Article 5 and Article 6 replace Article 3 and Article 4") or `"khoản 1 và khoản 2 Điều 4"` ("Clause 1 and Clause 2 of Article 4")
  is split into a separate proposal for each target unit, keeping the source group (`"Điều 5 và Điều 6"` — "Article 5 and Article 6").
- **A partial replace that does not name a specific Article**: a sentence `"Thay thế một phần / một số điều của Thông tư X"` ("Replace part of / some articles of Circular (Thông tư) X") (when the child clauses
  are not yet covered via `covered_by_items`) creates a `replace` draft with `scope="node"` and `target_path=None` (confidence `0.7`,
  key `|partial`); the system blocks approval (`RELATION_TARGET_REQUIRED`) until the reviewer attaches `target_node_id`.
- **`node` scope for `modify` and `repeal_partial`** (`extract.py`, `store.py`, `storage/chat_retrieval.py`, `storage/comprehensive.py`):
  when the sentence clearly names the target Article/Clause/Point (`"Sửa đổi khoản 2 Điều 4 của Thông tư X"` — "Amend Clause 2 of Article 4 of Circular X", `"Bãi bỏ Điều 3 của Thông tư X"` — "Repeal Article 3 of Circular X"), the relation
  carries `scope="node"` and is attached to the target node. After approval, a repealed node receives status `repealed` (`verified`, hidden from
  default search results via `lookup_visibility.py`), and an amended node receives `modified` (`unverified`); relation labels and administrative-document
  groups in comprehensive search and chat still count these node-level relations.
- **Tests**: the backend test suite reaches **312 passed** with PostgreSQL (`277 passed, 35 skipped` when `EVIDENCE_TEST_DATABASE_URL` is not set),
  with unit tests added in `backend/tests/test_effectivity_rules.py` and PostgreSQL integration tests in
  `backend/tests/test_effectivity_node_scope_pg.py`.

## Administrative-document (văn bản) management (2026-11-09)

- The Admin Portal has a filterable paginated list, version detail, metadata/OCR editing,
  reprocessing, submission for review, and lookup-status management according to permission. See the
  [administrative-document management guide](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md#quản-lý-văn-bản).
- Migration `0016` keeps the old data and adds a suspended status, a correction version,
  an OCR log and a counter that invalidates the lookup cache. Tested with PostgreSQL 18.6 and
  pgvector 0.8.7 on fictional data, including an upgrade that preserves the old hash and vectors.
- `verify.ps1` passes 12/12 steps, with backend 295 tests and frontend 94 tests passing.
  Chrome checks the Admin portal at 360, 768 and 1280 px. Retrieval quality has not been measured
  on the home machine's dataset and AI model. Tesseract OCR on real scanned documents has also
  not been verified in this environment.
- Node-level effectivity (hiệu lực) relations affected by a correction are put back on the review
  queue. The API can identify the target node, but the "Hiệu lực" (Effectivity) interface does not yet have a target-node picker.

## AI interpretation and scanned-PDF OCR (2026-11-08)

Report: [evidence/2026-11-08-ai-ocr/REPORT.md](evidence/2026-11-08-ai-ocr/REPORT.md).

- AI interpretation (`synthesis/focus.py`, `focused.py`, `checks.verify_claim`): separates the issue being asked from the
  content; only a clause with enough content and the right issue is interpreted; a “strict” issue (penalty, time limit, authority,
  condition, effectivity (hiệu lực)…) that has no clause is answered “chưa tìm thấy” (not found), and the model is not called. Each point
  passes lexical-check layers (facts, topic, level of support, negation/exception/condition, effectivity,
  duplication); a wrong number, date or Article (Điều) is rejected. The `AiAnswerView` interface shows the answer first and the supporting evidence (căn cứ) after.
- OCR (`documents/ocr.py`, migration `0015`): Tesseract through configuration, per-page diagnostics, and automatic page
  rotation; the reviewer confirms each page before OCR text becomes evidence; the parser does not split a line that wraps
  “Điều N của …” (“Article N of …”) into a new Article. Five real scanned decrees (Nghị định) were tried over HTTP.
- `verify.ps1` 12/12: backend 257 passed, frontend 60 passed. 50 G5 questions: R@toàn bộ (recall over the full set) 0.960 (unchanged).

## USER lookup after the 2026-11-08 review

Report: [evidence/2026-11-08-user-lookup/REPORT.md](evidence/2026-11-08-user-lookup/REPORT.md).

- Q&A runs on the G2 result set (a question that has a document number or an Article (Điều) keeps reference lookup); relevance by
  phrase (`storage/relevance.py`): `direct`, `related`, `weak`; a listing of administrative documents (văn bản) is “chỉ nhắc đến” (only mentioned). The structured answer is written from metadata (`workflow/chat_answer.py`), one card per administrative document,
  with a verbatim excerpt of at most 520 characters that can be expanded. AI interpretation is a separate button (G4, `only_relevant`).
- One “Tìm kiếm văn bản” (Administrative-document search) page on G2 (the “Tìm toàn diện” (Comprehensive search) page was removed); `GET /api/v1/search` is kept for compatibility.
- `GET /api/v1/citations/{id}/original`: the ingested file (PDF, including a scan) or the original Word/TXT file, with an ACL check and a
  SHA-256 check. The interface opens the PDF in a separate tab at the page and downloads Word/TXT in the correct format; the embedded PDF was removed.
- RRF, a by-meaning threshold of 0.8, and rerank off: unchanged. 50 G5 questions: R@toàn bộ (recall over the full set) 0.960 (unchanged), MRR@10
  0.780 → 0.792, NDCG@10 0.589 → 0.629, R@10 0.865 → 0.851–0.865 (variation of the `expand` step).
- `verify.ps1` 12/12: backend 239 passed, frontend 57 passed.

## Implemented components

| Item | Main location | Status |
|---|---|---|
| Authentication, RBAC/ACL, security clearance & account lifecycle | `backend/app/auth_acl/`, `admin_services.py`, `api/v1/auth.py`, `admin.py`, `0020`–`0023`, `0025` | scrypt, lock after 5 wrong attempts, forced password change, single-query `resolve_token` (0 s revocation, 30 s throttled `last_activity_at`), 4-level clearance (`0..3`), default `all_categories = false` |
| Categories and exception ACLs | `admin_services.py`, Admin Portal, `0020`, `0022`, `0023` | Category CRUD and soft delete with ACL revocation & code reuse; retains **Danh mục được tra cứu** (`category_acl`) and `review_category_ids` for `REVIEWER`; `explicit_acl_only` / `document_acl` exceptions |
| PDF intake, deduplication, source review & PDF safety | `documents/`, `documents/provenance.py`, Admin Portal | Sequential batch intake (up to 50 files/batch, `32 MB`/file); read-only active-content scan blocking `/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, etc. while preserving immutable `SHA-256` & `Tr=3` OCR layers; byte-identical duplicate blocked (409), content duplicate warned within `<= clearance_rank`; `CURATOR`/`REVIEWER` separation; 12 document types; classification capped at `<= clearance_rank` |
| Word and TXT intake | `documents/convert.py`, migration `0008` | `.docx`, `.doc` (Word 97–2003, reads tables and paragraphs), `.txt` (UTF-8/UTF-16/cp1258) are rendered as a PDF with a text layer, and the same input yields the same PDF (deduplication still holds). The original file is stored under `sources/` with `source_format` and `source_file_sha256`. There is no OCR for a Word file that contains only images; RTF/HTML whose extension was changed to `.doc` is not supported |
| Bulk intake by directory tree | `scripts/import_official_corpus.py`, `test-data/` | Each directory is one category; dry-run first; a rerun does not ingest duplicates. See `test-data/README.en.md` (note legacy `--no-remote` flag) |
| Document & comprehensive search | `storage/search.py`, `comprehensive.py`, `relevance.py`, `unicode_norm.py`, `0024`–`0026` | `vietnamese-tone-v4`, stored `tsvector` + GIN, `corpus_term_df` IDF cache, bidirectional citation parser, intent-weighted RRF, approved `concept_terms` dictionary + opt-in AI `ai_expand` (off by default), `clearance_rank` + RLS, 8,000-clause count cap, `EVIDENCE_SEARCH_SLOTS=8` |
| Evidence (căn cứ) retrieval for chat | `storage/authorized_search.py`, `chat_retrieval.py`, `embeddings.py` | Bounded candidate channels, `EMBED_TEXT_CHARS=2000`, partitioned HNSW (`m=16, ef_construction=128`) per `classification_rank`, single-flight + LRU query embedding cache, RLS `app_document_readable`, High-Water Mark & `EVIDENCE_MAX_AI_CLASSIFICATION_RANK`, `statement_timeout` (`8000 ms`) |
| Fixed pipeline | `workflow/fixed_pipeline.py` | Analyze → Retrieve → Validate → Explain; effectivity rules, option C (ADR-006) |
| Local / LAN AI (Local-only) | `model_registry/`, `workflow/ai_selection.py` | Locked to `LOCAL` mode (`ollama_local` default `think=False`, `vllm_local`, `llama_cpp_local`, `/v1` `openai_compatible` on loopback or `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`); shared `httpx.AsyncClient`, `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`; optional `EVIDENCE_LOCAL_AI_TOKEN`; 60 s cooldown on unreachable hosts (ADR-011) |
| Document comparison, Conflict review & Concept dictionary | `comparison/`, `conflicts/`, `effectivity/`, `ConceptDictionaryPanel.tsx`, `DocumentComparePage.tsx`, `ConflictReviewPage.tsx` | 3 compare modes, 23 seeded authority rules, `ConflictScanWorker` scoped by `clearance_rank`, Admin **Thẩm định mâu thuẫn** & **Từ điển khái niệm** tabs (`REVIEWER`, separation of duties, `scripts/seed_legal_abbreviations.py`) |
| On-demand OCR AI | `documents/page_text.py`, `documents/ocr_ai_jobs.py`, `ollama_local.py` | Single-page local Ollama vision reading (disabled by default via `EVIDENCE_OCR_AI_ENABLED=false`) |
| Session memory, `StateStore` & SSE | `memory/service.py`, `state_store/`, `main.py`, `EvidenceChat.tsx` | RAM-only (`MemoryStateStore` or optional `RedisRamStateStore` via `EVIDENCE_STATE_STORE_URL` with RDB/AOF disabled for multi-worker), configurable caps (`2000`/`2000`/`1000`), forced `ephemeral` mode & log redaction on `>= MAT` evidence |
| Citations and the original PDF | `storage/citations.py`, `documents/provenance.py`, `encryption.py`, `original_response.py` | `AES-256-GCM` Envelope Encryption (`enc_version=0` compatible), `_PublicPdfCache` strictly for `rank = 0`, script-blocking `Content-Security-Policy`, re-check `app_document_readable`, `can_export`, provenance, span and SHA-256 |
| Hash-chain audit log | `audit.py`, `audit_batch.py`, `0021` | `AuditBatchWriter` single-transaction group-commit (`pg_advisory_xact_lock`), **fail-closed `503 AUDIT_UNAVAILABLE`** for `rank >= 1`; auto-refresh & **Làm mới nhật ký** button in UI; chain verification runs outside event loop |
| UI localization & offline icons (100% Web) | `frontend/src/`, `styles.css`, `ClassificationBadge.tsx` | 100% Vietnamese UI labels, 2 selectable themes, unified viewport-locked `100dvh` shell (pinned sidebar/topbar/filter rail), offline `lucide-react` (`^1.83.0`); Tauri desktop shell removed (ADR-012) |
| Mandatory LAN HTTPS & Production Deployment | `backend/app/tls.py`, `main.py`, `deploy/lan-portable/`, `deploy/r760-production/` | Auto-managed Local LAN CA + ECDSA P-256 server cert (or custom PEM), `426 HTTPS_REQUIRED` + HSTS (ADR-012); 1–2 × Dell R760 Windows Server 2025 production templates |

Architecture decisions: `docs/architecture-decisions/ADR-000` … `ADR-012`. Search
and chat operation: `docs/search-v1-runbook.en.md`.

## Latest verification (2026-11-06)

- After Word/TXT support was added: `verify.ps1` passes 12/12 (backend **193 passed** with
  real PostgreSQL, frontend **73 passed**, `ruff`/`mypy` clean, 8 migration pairs, OpenAPI updated).
- The converter ran on 242 real `.doc`/`.docx` files without error (2 `.doc` files that were actually HTML were rejected
  clearly); text extracted from `.doc` matches Word's own export at 99.9% (3 comparison files); no
  old character-encoding files (TCVN3/VNI) were found.
- Real HTTP (uvicorn, temporary DB): preview and create a draft from `.docx`, `.doc` and `.txt`; the correct rejections
  (`INVALID_PDF_MAGIC`, `UNSUPPORTED_FILE_TYPE`, `DOCUMENT_TEXT_EMPTY`, `TXT_ENCODING_UNSUPPORTED`); re-ingesting
  the same file is blocked with `DUPLICATE_PDF_HASH` across two different processes; a TXT file is approved, found through search,
  and the citation PDF opens correctly.

## Verification on 2026-11-05

- Backend: **193 passed** with real PostgreSQL 18.6 (temporary schema), with no skips; `ruff`,
  `mypy`, the OpenAPI check and the migration pairs (7) pass.
- Frontend: **73 passed** (14 files), `eslint` with 0 warnings, `vite build` passes.
- Real HTTP through uvicorn (temporary schema, “HƯ CẤU” (FICTIONAL) data): login, search, SSE, 35 consecutive
  chat turns, 20 concurrent health checks, and logout revokes the token; no errors.
- Interface: Chrome headless screenshots with the real backend — Q&A at 1024/1366/1920 px, search
  at 1024/1366 px, and the Admin Portal tabs at 1366 px; no horizontal overflow and no console errors.
- Ready-to-run package (`scripts/package-portable.ps1`, 2026-11-06): a self-contained, clean directory, copied to
  another machine and run with `start.cmd`; the detail and the verification scope are in `deploy/windows/README.md`.
- LAN mode (`start-local-stack.ps1 -Lan`, 2026-11-06): the backend serves the web build on the same
  origin and listens on `0.0.0.0`. Checked through the dev machine's own LAN IP: the page renders in full (Chrome
  headless), hashed-name assets are cached, login/categories/search/logout pass,
  a path that escapes the directory returns 404, and PostgreSQL is not reachable through the LAN IP. **Not yet checked
  from another machine** (the firewall was not opened, because administrator rights are required). Since 2026-11-29 this mode enforces mandatory HTTPS (ADR-012).
- Tauri desktop shell at that time: 17 tests pass; the release build was made again on 2026-11-05 and the
  “Evidence RAG” window opened; no NSIS installer was created or signed. **The Tauri desktop shell was removed
  completely on 2026-11-29** (ADR-012); this item is historical only.

Technical measurements (“HƯ CẤU” (FICTIONAL), 100,000 nodes, dev machine): chat retrieval 0.15–0.35 s; a narrow keyword
search about 0.1 s; no results in 15–40 ms; a word present in 99% of clauses takes 1.1–1.3 s (the count
limit was reached). These are not figures from the target Windows machine, and they are not business-quality figures.

## G0: the Article (Điều)/Clause (Khoản)/Point (Điểm) tree and multi-page anchors (2026-11-07)

The design is locked: [thiet-ke-tra-cuu-hieu-luc.md](thiet-ke-tra-cuu-hieu-luc.md) (G0 → G5).

- A clause that spans pages is anchored to several source spans, one span per page, in reading order
  (`node_source_spans`, migration `0009`); the quotation still matches the PDF character by character. Approving an administrative document (văn bản) and
  opening a citation check every span (`node_source_text_valid`); the search path checks the first span.
- A repeated line (for example `"Điều 5"` — "Article 5") is placed according to reading order when it continues the previous clause; if it does not
  continue, it is accepted only when it is unique on the page.
- Records parent_id (Chapter → Section → Article → Clause → Point), page_end, a structured path and
  citation_label (`"Điểm a khoản 2 Điều 5"` — "Point a, Clause 2, Article 5"); this label appears on the evidence (căn cứ) card, in search results and in citations.
- A clause longer than 4,000 characters is split into `"(phần N)"` ("(part N)") so that one Q&A turn does not exceed the session-memory limit.
- A page whose text layer is almost unaccented (poor OCR from the scanner) creates a review task
  page_N_text_layer_suspect; it does not block approval.
- The character limit per administrative document becomes the setting EVIDENCE_MAX_DOCUMENT_CHARACTERS (default 2,000,000);
  the PDF-reading process no longer sends character boxes back (lower memory).
- scripts/rebuild_node_tree.py: rebuilds the tree for drafts and for versions awaiting review (a dry run, then --apply);
  old data that did not store page text is read again from the original PDF. Approved versions are not touched.

Verification: backend **193 passed** (real PostgreSQL, including rolling all 9 migrations down and then up again),
ruff/mypy clean. 293 trial administrative documents were ingested and reviewed into a temporary DB: **286 could be approved** (before G0: 14),
0 clauses that could not be anchored out of 21,724 clauses, 2,553 multi-page clauses, and the longest clause is 4,486 characters. 7 administrative
documents could not be approved because they have a page that needs OCR (DOCUMENT_TEXT_NOT_READY), which matches the rule. Real HTTP: a search
for a phrase that sits on the second page of a clause correctly returns `"Khoản 1 Điều 1"` ("Clause 1 of Article 1") (page 4); opening the citation returns the full
two-page quotation and the PDF; a Q&A turn runs normally. Dev DB: 12 old versions were read again from the PDF,
and 648 clauses that could not be anchored are now 0 (a backup was made first at .agents/backup-2026-11-07-g0/).

Not done in G0 (by design, belonging to G1 onward): effectivity (hiệu lực), administrative-document groups, search by meaning, synthesis.

## G1.0: per-stage model-call policy (2026-11-07 — Hybrid Auto/API removed in v1.6.0)

> **Note:** External `API` mode, Hybrid Auto (`escalation_profile_id`), cost caps, and `external_ai_used` described in this historical section were removed in v1.6.0 (2026-11-28, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.en.md)) via migration `0019_local_only_cleanup.sql`.

Decision: [ADR-007](architecture-decisions/ADR-007-stage-policy-hybrid-auto.en.md) (replaces "at most 2 LLM calls").

- Migration `0010_ai_policy`: `stage_policies` (send count 1–10, output tokens, timeout, concurrency by
  mode and stage) and `ai_usage_events` (content is not stored). If a policy is missing, `LLM_ATTEMPT_BUDGET` is still used (default 2).
- `LOCAL` = Local Only: a LOCAL route does not accept an escalation profile and a `public` profile is rejected. This is the
  only mode left since `1.6.0`.
- Removed parts: `API` (Hybrid Auto) mode, escalation profiles, price and cost ceilings, `ai_limited` and
  `external_ai_used`, plus the matching Admin Portal fields. `POST /api/v1/admin/model-registry/policies` still exists but
  only configures per-stage limits (send count, output tokens, timeout, concurrency) for `LOCAL` mode.

Verification: `verify.ps1` passes 12/12 (backend **206 passed** with real PostgreSQL, including
`test_ai_policy.py` and checks of the escalation route, the policy and the cost ceiling on the DB; frontend **74 passed**,
`ruff`/`mypy`/`eslint` clean, 10 migration pairs, OpenAPI updated). Real HTTP (temporary schema, “HƯ CẤU” (FICTIONAL) data):
search, SSE, 5 consecutive chat turns, 20 concurrent health checks, logout revokes the token, and there are no errors
(`docs/evidence/2026-11-07-g1-0/http-smoke.json`). A real model has not been called (no API key, and no local model yet).

After G4, every stage of the Registry is called by the application (see G1–G4 below).

## G1–G5: effectivity (hiệu lực), comprehensive search, content groups, synthesis, coverage (2026-11-07)

Decisions: [ADR-008](architecture-decisions/ADR-008-effectivity-two-axes.md) (two-axis effectivity,
G1, G3), [ADR-009](architecture-decisions/ADR-009-comprehensive-search-synthesis.md) (G2, G4, G5).
New migrations `0011_effectivity`, `0012_comprehensive_search`, `0013_content_groups` (each has `.down.sql`).

**G1 — administrative-document-level (văn bản) effectivity** (`backend/app/effectivity/`, `api/v1/effectivity.py`, the "Hiệu lực" (Effectivity)
tab in the Admin Portal). Tables `document_effective_intervals`, `effectivity_attestations`; column
`verification_state`; `node_amendments`/`node_references` extended; `category_acl.can_review` (the
"Danh mục được xác nhận hiệu lực" (Categories authorized to confirm effectivity) box when editing a REVIEWER account). Issue date, effectivity date and issuing
body are read by rules when a draft is created, shown on the source-review screen, and confirmed at the same time as approval (editable through
`publication_date`, `effective_from`). Source approval reads relations by itself (replace (thay thế), full or partial repeal (bãi bỏ),
amend (sửa đổi), catalogues of expired effectivity, the opening of a Consolidated administrative document), matches document numbers, rematches a target that is "not yet in the
store", and publishes a snapshot. The batch review queue is grouped by the source administrative document; each relation is one audit record
sharing the batch code; the proposer does not approve their own proposal. An attestation of "còn hiệu lực" (still in effect) asserts only up to
the verification date; a new relation that touches the target moves it to "cần xác minh lại" (needs re-verification) (trigger). Search, evidence (căn cứ) cards and
Q&A have an `effectivity` field (two axes, a note, the person and time of verification, the data date); search has
`clause_level_warning` and `data_date`. Q&A is not blocked when verification is still missing, and it carries a note (D12).
Script: `scripts/extract_effectivity.py` (a rerun does not add duplicates). The AI `relation`
stage (`POST /api/v1/admin/effectivity/ai-proposals`) proposes only for sentences the rules cannot read; the document number
must appear verbatim in the sentence.

**G2 — comprehensive search** (`storage/comprehensive.py`, `storage/embeddings.py`; the interface is the
"Tìm kiếm văn bản" page).
`POST /api/v1/search/comprehensive` + `GET …/{result_set_id}`: four channels (exact, by meaning, concept,
relation) merged by RRF, a fixed result set in RAM, pagination that reads permissions again, batch rerank by a
local LLM, an honest search scope, three D9 groups, status and verification filters over the whole set, and administrative-document groups.
The concept dictionary `concept_terms` (a proposal → approved by someone else). Vectors are not fixed at 768 dimensions; an HNSW index
follows the model dimension; `scripts/build_embeddings.py` (it can resume, and `--rebuild` when the model changes). Settings:
`EVIDENCE_SEMANTIC_TOP_N` (200), `EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD` (0.8), `EVIDENCE_RERANK_TOP_N`
(40), `EVIDENCE_RERANK_BATCH_SIZE` (10), `EVIDENCE_RESULT_SET_TTL_SECONDS` (1800),
`EVIDENCE_CONCEPT_MIN_TERMS` (1). Rerank is off by default (`EVIDENCE_RERANK_DEFAULT=false`) and only runs through an
assigned local/LAN AI profile (see "Embedding management" below).

**Embedding management in the Admin Portal (2026-11-07)** (`storage/embedding_jobs.py`, `storage/embeddings.py`,
`components/EmbeddingManager.tsx`, migration `0014_embedding_jobs` with `.down.sql`; report
[evidence/2026-11-07-embedding-admin/REPORT.md](evidence/2026-11-07-embedding-admin/REPORT.md)).
A model profile has a separate "embedding" role (an optional required dimension count). The "Embedding" item: check the model (connection,
whether the model is present on the service, a trial vector, the dimension count, storage as `vector` ≤ 2000 / `halfvec` ≤ 4000, the data policy), count
the nodes that need to be created, confirm, then queue a background task in the API process (`EVIDENCE_EMBEDDING_WORKER`, on by default):
progress, speed, time remaining and errors; pause/resume/retry/cancel; retry with backoff and a smaller batch; a task
that loses its process is continued after about 60 seconds. Search by meaning always uses the profile of the index that is in use; a new index
builds HNSW `CONCURRENTLY`, is checked (enough nodes, the correct dimension, a valid HNSW, one sample vector rebuilt) and then switched inside
one transaction; on failure the old index is kept. Index states: in use, creating, paused, error, completed,
replaced; vectors and indexes are not deleted automatically; switching back to an old model reuses the vectors already stored. Embedding runs only
through a local/LAN AI profile (ADR-011); the external-API embedding branch has been removed. `scripts/build_embeddings.py` shares these steps.

**G3 — Article (Điều)/Clause (Khoản)/Point (Điểm) level.** Reads `"Sửa đổi/Bổ sung/Bãi bỏ/Thay thế cụm từ … khoản X Điều Y như sau"` ("Amend/Supplement/Repeal/Replace the phrase … Clause X Article Y as follows"),
matches the target against the G0 tree (parent_id); a separate Article-level effectivity date (`"Điều 2 của Thông tư này có hiệu lực từ …"` — "Article 2 of this Circular (Thông tư) takes effect from …"); a node-level exception is recorded for the whole subtree; the clause-level review level is computed automatically; the general
warning and the note `"chưa xác định khoản này có bị ảnh hưởng"` ("it has not been determined whether this clause is affected") remove themselves when the data is sufficient.

**G4 — content groups and synthesis** (`backend/app/synthesis/`, `api/v1/synthesis.py`, the "Tổng hợp
theo nhóm" (Synthesize by group) frame under comprehensive-search results, and the label-review frame in the "Hiệu lực" (Effectivity) tab). 11 initial groups and 27
phrase rules in the database; AI labels are assigned lazily at synthesis time and approved in batches. Synthesis by group and by batch stays within
the administrator's ceiling (`/api/v1/admin/synthesis-settings`), and reports "Đã tổng hợp N trong M căn cứ, K nhóm còn lại" ("Synthesized N of M evidence items, K groups remaining"), with the buttons "Tổng hợp tiếp" (Continue synthesizing), "Mở rộng phạm vi" (Widen the scope) and "Phân tích sâu" (Deep analysis). Three layers, "Nguyên văn" (Verbatim) / "Diễn giải" (Interpretation) / "Gợi ý" (Suggestion);
every AI point passes a check written in code (evidence code, numbers, dates, document numbers, Article/Clause, business-conclusion words).

**G5 — quality** (`evaluation/coverage/`): 8 topics, 24 ways of asking, 42 required evidence items; measured by
channel; G3 relations are measured; tools to change the model and recompute vectors. A dedicated rerank was added on 2026-11-07 at the level
**experimental, off by default** (see the section below).

**G5 addendum — a trial of Qwen3-Reranker-0.6B on CPU** (`docs/evidence/2026-11-07-g5-rerank/REPORT.md`, 100 trial files,
the same 24 questions and 42 required evidence items, not yet confirmed by an officer). Settings: `EVIDENCE_RERANK_BACKEND`
(`llm` by default, or `cross_encoder`), `EVIDENCE_CROSS_ENCODER_URL` (loopback only),
`EVIDENCE_CROSS_ENCODER_TIMEOUT_SECONDS` (120), `EVIDENCE_CROSS_ENCODER_INSTRUCTION`. Service:
`scripts/local_reranker_server.py` (its own venv, and no package is added to the application venv). Results: pure RRF
Recall@10 0.762, MRR@10 0.674, NDCG@10 0.554, 2.5 seconds; the current LLM rerank 0.691 / 0.729 / 0.549, 47.7 seconds,
Ollama 11.2 GB; Qwen3-Reranker 0.810 / 0.713 / 0.536, 32.3 seconds, with the rerank service peaking at 4.8 GB. Every
MRR/NDCG difference from RRF has a 95% confidence interval that contains 0. The default was not changed. Two evidence items were not found
(58/2026 Article 11, 96/2026 Article 3); that is a candidate-retrieval failure caused by the by-meaning channel threshold of 0.8; lowering it to 0.6
brings 42/42 evidence items into the candidate pool, but they rank outside the top 40, and neither reranker brings them into the top 10.
The interface does not send `rerank`; previously the API defaulted to `true`.

**G5 addendum 2 — pure RRF by default, 50 questions, and the 100-file data kept long-term** (`docs/evidence/2026-11-07-g5-rerank/REPORT-50-cau.md`,
`DATA-INVENTORY.md`). `rerank` of comprehensive search accepts `true`/`false`/absent; when it is absent, `EVIDENCE_RERANK_DEFAULT` is used (default `false`):
the practical default is pure RRF, while LLM rerank (`EVIDENCE_RERANK_BACKEND=llm`) and Qwen3-Reranker (`cross_encoder`) remain options, and both were checked
to still run when `rerank:true`. The by-meaning threshold stays at 0.8 (`EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD`; 0.6 is only for a trial). The test set has 17 topics, 50 questions
and 74 pairs (26 new questions drafted from the administrative documents, not yet confirmed for business use). Pure RRF on the 50 questions: Recall@10/20/50/toàn bộ (full set) 0.865/0.892/0.932/0.960,
MRR@10 0.790, NDCG@10 0.594, median 2.2 seconds. The old G5 experimental DB `evidence_rerank_eval` (100 administrative documents, 7,230 vectors) was rebuilt once (embedding took 42 minutes),
backed up immediately with `pg_dump -Fc` (37 MB), and a trial restore succeeded (`scripts/verify_db_restore.py`: row counts, administrative-document and vector checksums, 98 indexes,
and HNSW all match). The DB, the document store, the models and the backup copies were not deleted. Regression `verify.ps1` 12/12 (backend 218, frontend 74).

**G5 addendum 3 — a stable tie-break key** (`docs/evidence/2026-11-07-g5-rerank/REPORT-tiebreak.md`). When two clauses have an equal score, the UUID is replaced by a key
(administrative-document number, file SHA-256, clause position by the `path` prefix) in `_rrf`, the exact channel (`candidates_sql`) and the relation channel; the RRF formula, the channels,
the thresholds and the embeddings are unchanged. Two databases imported independently from the same 100 files: the order is identical on 50/50 questions (previously 45/50 for the exact channel, and 41/50 when relations were added).
Recall@10/20/toàn bộ (full set) of the 50 questions is unchanged (0.865/0.892/0.960). Regression `verify.ps1` 12/12 (backend 225, frontend 77, including other changes in the code tree).
Not yet checked across two imports: the by-meaning channel (approximate HNSW) and the concept channel (the LLM `expand` step).

### Verification (temporary DB `evidence_scratch`, 293 trial files, 286 administrative documents that could be approved, 20,749 clauses)

- The first rule read: 671 administrative-document-level (văn bản) relation proposals, 293 related relations, 1,557 AI candidate sentences,
  8.6 seconds; the next run added 85 node-level relations. The real chain (HTTP, `docs/evidence/2026-11-07-g1/http-g1.json`,
  27/27 pass): 66/2023 amends 55/2021 and 56/2021 from 2024-01-01; 43/VBHN-BCA is recognized as the consolidation of 55, 66,
  56 and 53/2025; 110/2021 repeals (bãi bỏ) 29/2016 from 2021-11-15 (2021-11-14: "Chưa xác định" (Not determined); 2021-11-15: "Hết hiệu lực, Đã xác minh" (No longer in effect, Verified)); 58/2026 replaces (thay thế) 32/2017 and 36/2017, and 96/2026 replaces 17/2020, from 2026-07-01 (the targets are not yet
  in the store → "chưa có trong kho" (not yet in the store), waiting to be matched again); 28/2024: Article (Điều) 2 from 2024-08-01. There is no interval
  of "Còn hiệu lực + Đã xác minh" (Still in effect + Verified) when an attestation is missing (the count is 0 at both administrative-document level and node level); an attestation
  moves itself to "cần xác minh lại" (needs re-verification); an account without `can_review` sees 0 proposals; a batch of 6 relations = 6 audit
  records.
- G2 (`docs/evidence/2026-11-07-g2/http-g2.json`, 17/17 pass): the 4 channels have results (for example 7 / 62 / 213 / 53),
  pagination of 326 items with no duplicate and no omission, the order is kept, another person opening the result set receives 403, 55 clauses
  come only from the by-meaning channel, 51 clauses come only from the relation channel, turning each channel off measures its contribution, the "Hết hiệu lực" (No longer in effect) group
  counts 92 and is collapsed, "Đối chiếu lịch sử" (Historical comparison) merges one list of 732 items, and rerank covers 40/326.
- G3: 31/31 Article/Clause-level relations in the comparison set (66/2023, 28/2024) were read correctly and matched to the correct node (precision 1.0,
  recall 1.0 — `docs/evidence/2026-11-07-g5/g3-relations.json`); HTTP 11/11 pass: Article 12 (55/2021) is "Hết hiệu lực" (No longer in effect) at node level from 2024; Article 2 (28/2024) is "Chưa có hiệu lực" (Not yet in effect) on 2024-07-15, and inherits the administrative document after
  2024-08-01; the clause-level review level of 55/2021 computes itself as already sufficient, and the partial-amendment note disappears.
- G4 (`docs/evidence/2026-11-07-g4/`): Local Only passes 10/10 (including with "Phân tích sâu" (Deep analysis) on: 0 API calls);
  when there is no evidence (căn cứ) → 0 model calls; "N trong M" (N of M) is correct; "Tổng hợp tiếp" (Continue synthesizing)
  processes the next batch. The same report also measured a Hybrid Auto branch (external model calls) — that branch was
  **removed in v1.6.0, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.en.md)**; its figures are historical only.
- G5 (`docs/evidence/2026-11-07-g5/coverage.json`): with every channel, 40/42 required evidence items are found (0.952); the exact
  channel alone 0.548; by meaning alone 0.786; concept alone 0.810; the relation channel cannot run on its own (it needs
  an administrative document matched by another channel as the root), so a separate measurement = 0. 7/8 topics are complete for every way of asking; missing: 58/2026 Article 11
  and 96/2026 Article 3, for two ways of asking the detention-rules topic.
- Local models: Ollama runs on its own (`E:\Programs\EvidenceRAG\tools\ollama`, with models at
  `E:\Programs\EvidenceRAG\models\ollama`), `qwen3-embedding:0.6b` (1,024 dimensions, about 2.7 clauses/second on CPU,
  20,749 clauses ≈ 2 hours), `qwen3:1.7b` for rerank/expand/label/relation/summarize; every value lives only
  in the Registry.
- `verify.ps1 -ProgramsRoot E:\Programs` passes 12/12 (`docs/evidence/2026-11-07-g5/verify/`): backend
  **218 passed** with real PostgreSQL (including `test_effectivity_rules.py` for 5 hard rules,
  `test_synthesis_checks.py`, and rolling all 13 migrations down and then up again), frontend **74 passed**,
  ruff/mypy/eslint clean, 13 migration pairs, and OpenAPI updated.

### Not yet verified / limits

- The list of required evidence (căn cứ), the 31 G3 comparison relations and the names of the 11 content groups were compiled by the agent from the administrative documents (văn bản),
  and **have not yet been confirmed by a business officer**; the trial data was approved in bulk.
- Highlighting character-box coordinates (PDF bbox highlight) on the PDF viewer and at gates WP 0.3/1.5: **[Not implemented]** (the viewer opens the correct PDF page together with the verbatim excerpt `quote_exact`; see [pdf-anchor-coordinate-contract.md](pdf-anchor-coordinate-contract.md)).
- `qwen3:1.7b` on CPU answers slowly (some summary turns exceed 30 s, are counted as "unreachable" and are temporarily skipped for 60 s);
  local interpretation quality is still low. It has not been measured on the target Windows machine, and there is no GPU yet.
- Rate limits default to single-process RAM (`MemoryStateStore`) and **now support cluster-wide sharing** via `EVIDENCE_STATE_STORE_URL` (RAM-only Valkey/Redis with RDB/AOF disabled); fixed result sets (`ResultSetStore`), chat sessions, and synthesis states stay in per-worker RAM (with configurable capacities `2000`/`2000`/`1000`) paired with sticky cookie routing (`lb_policy cookie` in `deploy/r760-production/Caddyfile.example`) in multi-worker clusters.
- Main UI screens (Search, Q&A, Compare, Conflict Review, Admin Portal including Concept Dictionary and Audit Log) were verified live in a real browser at `1280×800` and `1440×900` on 2026-12-05; multi-hour soak testing on target Dell R760 hardware remains pending.
- The expired-effectivity catalogue (table form) yields proposals at confidence 0.5 with no date attached; the reviewer must fill in the date.
- The dev DB has not had migrations 0011–0013 applied (the application applies them itself on startup; a backup is at
  `.agents/backup-2026-11-08-g1-g5/dev-db-public.dump`).

## Current dev data

- On 2026-11-07: 12 document versions (9 drafts, 3 awaiting review, 0 approved), 797 nodes, all of which could be
  anchored to a source. Search and chat on the dev DB therefore returned `NO_AUTHORIZED_DOCUMENTS` — as designed. Later
  rounds (2026-11-28 to 2026-12-01) ran against a separate trial database; see the verification sections above.
- Dev Model Registry: on 2026-11-05, per the owner's direction, 20 providers, 10 profiles and 12 old routes were deleted
  (adapters or stages that are no longer supported, model names that do not exist) and an audit event
  `maintenance.delete_legacy_model_registry` was recorded. Current model configuration is done in the Admin Portal →
  AI models & Audit.

## External-dependency gate

1. **Gold [Not implemented — see ADR-010], 150–200 cases, and approved administrative documents (văn bản)**, to be approved by the person who holds the business knowledge — not available yet;
   there are no recall/precision figures yet.
2. **Real models**: tried on a temporary DB with local Ollama (`qwen3-embedding:0.6b`, `qwen3:1.7b`) and `qwen3.5:4b`;
   the dev DB still has no model configured. Q&A still quotes the verbatim text (`answer_generated: false`).
3. **Target Windows machine**: measure performance and the count limit again. The desktop shell is gone (ADR-012), so
   there is no MSI/NSIS installer to sign.
4. For multi-worker deployments, configure `EVIDENCE_STATE_STORE_URL` to a RAM-only Valkey/Redis instance (`save ""`, `appendonly no`) to share cluster-wide rate limits and enable sticky cookie routing (`lb_policy cookie`) on Caddy to pin per-worker RAM chat sessions / `ResultSetStore` / synthesis state; per-worker concurrency semaphores and the 60 s model-unreachable cooldown remain per process.

## AI configuration on the Admin Portal (2026-11-08 historical — updated 2026-11-28)

> **v1.6.0 Update:** In `1.6.0` ([ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.en.md)), the AI API form and DPAPI key store (`secret_store.py`) were removed; the Admin Portal uses a single **Cấu hình mô hình AI nội bộ** form via **Thêm mô hình AI**.

The historical 2026-11-08 entry described: **1. Mô hình AI** (then split into AI Local and AI API forms),
**2. Phân công AI** (2. AI assignment) (assign a model to each function), **Embedding**, and **3. Nhật ký** (3. Log).
Parameters that have a default value, or that the system infers, sit under "Nâng cao" (Advanced).
- Before save or apply there is a check: configuration → connection → the model exists → a trial call
  (JSON or an embedding). Endpoints: `POST /api/v1/admin/model-registry/test` (a draft, not saved)
  and `POST /api/v1/admin/model-registry/{profile_id}/test` (a saved profile, which records the status `ready`).
- There is no API-key field any more: a local/LAN profile needs none. If a server inside the network requires a Bearer
  token, set `EVIDENCE_LOCAL_AI_TOKEN` in the backend environment.
- One profile can serve several text-generation functions; `embedding` always stands on its own.
  Old profiles (one function) and saved routes are unchanged.

## Suggested next work

Run a 4-hour S2/S3 soak test on target GPU-equipped Windows Server hardware (Dell R760 + RTX 5880 Ada), tune embedding/reranker models on approved institutional documents, and finalize operational OCR workflows for scanned government PDFs. *(Prior 2026-11-05 suggestions for stored `tsvector`, a legal abbreviation dictionary, and a shared multi-worker store were implemented on 2026-12-04–05 via migration `0026`, `ConceptDictionaryPanel`, and `StateStore`.)*

## History

| Date | Report |
|---|---|
| 2026-11-08 | [Model Registry interface redesign](evidence/2026-11-08-model-registry-ui/REPORT.md) |
| 2026-11-08 | [AI interpretation and scanned-PDF OCR](evidence/2026-11-08-ai-ocr/) |
| 2026-11-05 | [Accuracy, retrieval time, AI and the interface](evidence/2026-11-05-retrieval-accuracy-performance/REPORT.md) |
| 2026-11-01 | [Review of correctness, completeness and stability](evidence/2026-11-01-app-audit/REPORT.md) |
| 2026-10-31 | [Search v1 implementation](evidence/2026-10-31-search-v1/REPORT.md), [Search review](evidence/2026-10-31-search-review/REPORT.md) |
| 2026-10-27 | [Review of session memory, SSE and models](evidence/2026-10-27-audit/REPORT.md), [content deduplication](evidence/2026-10-27-content-dedup/REPORT.md) |
| 2026-10-22 | [Takeover](evidence/2026-10-22-takeover/REPORT.md), [native desktop](evidence/2026-10-22-desktop-native/REPORT.md) |

Figures in the older reports reflect that point in time; when they differ from this document, this
document is the current version.

## Update after Qwen3.5 and OCR AI upgrade (2026-11-17)

The source now implements both a USER flow for requesting the text of a single PDF page in Q&A and an ADMIN flow for creating/applying OCR AI edit proposals. Page reading prefers stored extracted or reviewed text; when reading from an image is required, only the requested page is rendered and sent to a local Ollama vision profile on stage `ocr`. Outputs are labelled as unverified, carry warnings, expire after one hour, and never mutate sources, citations, or vectors automatically.

The ADMIN flow uses a separate proposal: a CURATOR compares the page image, current stored text, and AI proposal, can edit it, and then applies it into a new draft; the previously approved version stays untouched until a different REVIEWER inspects and approves it. The OCR AI worker is disabled by default (`EVIDENCE_OCR_AI_ENABLED=false`); operators must test/assign a suitable local profile, enable the flag, and restart. `qwen3.5:4b` was used for real-model testing, while the Model Registry still selects active models from configuration.

### Verification and limits (2026-11-17)

- Source review on 2026-11-17: backend tests with a temporary PostgreSQL cluster passed **341 cases, 0 skipped**; frontend passed **110 cases**; Ruff, mypy, ESLint, TypeScript, and Vite build all succeeded. Ollama `qwen3.5:4b` accurately read page 17/20 of a fictional image-only PDF in a functional test; that timing and result are not a production benchmark or domain acceptance.
- Details of fixed issues, ACL scoping, expiry, cancellation, and verification results: [2026-11-17 OCR AI review report](evidence/qwen35-upgrade/REVIEW_FIXES_2026-11-17.md). PostgreSQL tests used a temporary cluster, not the operational DB.
- The Portable build from 2026-11-11 uses `qwen3:1.7b` and is no longer released; do not assume current source features are present in that older build.
- Behavior has not yet been confirmed on another physical Windows host, different GPU/RAM hardware, LAN workstations, an isolated offline ZIP environment, concurrent load/soak testing, or operational scanned PDFs.

## Update: Document Comparison & Conflict/Overlap Review (2026-11-27)

The source now includes both **Document & Version Comparison** (Phase 1) and **Conflict, Overlap & Authority Hierarchy Review** (Phase 2), merged onto `main`:

- **Phase 1 — Document & Version Comparison**:
  - Backend: deterministic normative signal extraction (`backend/app/analysis/signals.py` — quantities, currency, percentages, deadlines, obligations/prohibitions, authorities), clause alignment and diff engine (`backend/app/comparison/`), and 5 API endpoints (`GET /api/v1/documents/{document_id}/versions` including retired approved historical versions, `POST /api/v1/compare/documents` supporting `versions`, `amendment_pair`, and `cross_document`, `GET /api/v1/nodes/{node_id}/diff`, `POST /api/v1/compare/summarize` verifying quotes and rejecting unsupported claims, and `GET /api/v1/compare/nodes/{node_id}/original` checking ACL and SHA-256 provenance before serving original pages/files).
  - Frontend: `DocumentComparePage.tsx`, `CompareDiffView.tsx` (side-by-side and inline diff views, change-only & impact-level filters, Markdown export, AI summary flagging unverified claims as `Cần thẩm định`), **So sánh** (Compare) shortcuts on `SearchPage` / `DocumentCard`, and cross-links from conflict finding cards.
- **Phase 2 — Conflict, Overlap & Authority Hierarchy Review**:
  - Migration `0018_legal_hierarchy_and_conflict_reviews.sql` (+ `.down.sql`, bringing the total to **18** forward/rollback migration pairs): adds `legal_authority_rules` (seeded with 23 default VBQPPL rules plus internal agency rule support via `ON CONFLICT DO NOTHING`), `conflict_review_runs`, and `conflict_findings`, strictly preserving all existing data.
  - Backend: deterministic legal authority precedence evaluator (`backend/app/conflicts/precedence.py` implementing *lex superior*, *lex posterior*, *lex specialis* and `undetermined_requires_review` caveats), candidate pairer and deterministic signal detector (`detector.py`), optional AI screening (`ai_screen.py`; noted on 2026-11-27 prior to `0019` removing remote-processing flags), background queue worker (`ConflictScanWorker`, capped at 1 active running scan per user), and 9 USER / CURATOR / REVIEWER / SYS_ADMIN API routes (`backend/app/api/v1/conflicts.py`).
  - Frontend & Smoke: `ConflictReviewPage.tsx`, `ConflictFindingCard.tsx` (always rendering the human-review disclaimer and advisory authority block), Admin Portal tabs `ConflictTriagePanel.tsx` (2026-11-27 note read CURATOR/REVIEWER; from 2026-11-28 UI restricts **Thẩm định mâu thuẫn** to `REVIEWER` while backend `require_document_reviewer` still permits `CURATOR`/`REVIEWER` confirm/dismiss and optional `draft`-only `node_amendments` creation requiring separate **Hiệu lực** approval), `AuthorityRulesPanel.tsx` (SYS_ADMIN rule management), and `scripts/smoke_compare_and_conflicts.py`.

### Verification and limits (2026-11-27)

- **Merged verification on `main`**: `scripts/verify.ps1` passed **12/12 steps**; backend pytest **459 passed, 0 skipped** on PostgreSQL 18.6; frontend Vitest **24 files / 129 passed**; `mypy` (119 files), `ruff`, `eslint --max-warnings=0`, `tsc` / `vite build`, 18 migration pairs, `export_openapi.py --check`, and `validate_no_literal_runtime_paths.py` all passed.
- **Data preservation**: the existing evaluation database (`evidence_rerank_eval`) was verified untouched with **105 documents / 7,447 nodes / 7,447 vectors**.
- **Operational limits & boundaries**:
  - All conflict findings, classifications, and authority hierarchy assessments are **advisory suggestions only** and do not establish legal authority; triage confirmation (`REVIEWER` in UI; `CURATOR`/`REVIEWER` via `require_document_reviewer`) only creates `node_amendments` in `draft` status.
  - `scripts/smoke_compare_and_conflicts.py` targets a separately running live server for end-to-end HTTP smoke verification.

## Release v1.6.0 — Rebranding & Complete External AI API Removal (2026-11-28)

- **Identity & UI Cleanup (`frontend/`)**:
  - Renamed header, browser tab, and navigation to **Hệ thống tra cứu, tổng hợp và phân tích** with subtitle *Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản*; updated login screen heading to **Đăng nhập Hệ thống tra cứu, tổng hợp và phân tích**.
  - Added 2-line footer (`© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.` and `Phiên bản 1.6.0 (28/11/2026)`); removed `.mode-badge` and all external-API / `deep_analysis` / `remote_processing_allowed` / `remote_ai_allowed` / `remote_embedding_allowed` / `secret_ref` / `api_key` / escalation / cost-cap fields and notes.
  - The **Trợ lý phân tích văn bản** assistant label and the desktop Orb window mentioned in this round were **removed completely on 2026-11-29** together with the whole Tauri desktop shell ([ADR-012](architecture-decisions/ADR-012-mandatory-lan-https-pdf-safety-and-web-only.en.md)).
- **Backend & Database (`0019_local_only_cleanup.sql`, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.en.md))**:
  - Locked `OperatingMode.LOCAL`, narrowed `PrivacyZone` to `internal`/`restricted`, kept local/LAN `openai_compatible` on `/v1` (loopback or allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`).
  - Added migration `0019_local_only_cleanup.sql` (+ `.down.sql`), purging API/public rows and dropping obsolete API/secret/escalation/cost columns. The migration chain now reaches `0024` (**24** migration pairs).
  - Deleted `backend/app/model_registry/secret_store.py`; added optional `EVIDENCE_LOCAL_AI_TOKEN` backend env var for authenticated local/LAN model servers.
- **Verification (2026-11-28)**:
  - Frontend: `eslint src --max-warnings=0`, Vitest **24 files / 126 passed**, `tsc --noEmit`, and `vite build` all passed.
  - Backend: `ruff check` passed cleanly; `pytest` passed **368 passed, 76 skipped** (76 PostgreSQL integration tests skipped because `EVIDENCE_TEST_DATABASE_URL` was unset; migration `0019` has not yet been executed against a live PostgreSQL instance in that run).
  - Pre-change backup `Evidence_RAG_Handoff_backup_2026-11-28` preserved intact (path on the machine used for that check: `E:\Source\Evidence_RAG_Handoff_backup_2026-11-28`).
