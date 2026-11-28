# Implementation Plan: Two-Document Comparison & Conflict / Overlap Review

**Language / Ngôn ngữ:** [Tiếng Việt](2026-11-26-so-sanh-van-ban-va-ra-soat-mau-thuan.md) · English

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add two *evidence-first* legal/administrative cross-analysis capabilities to Evidence RAG:
1. **Comparison of two documents & their versions** — helps users quickly identify the core changes between an official document and its amended/supplemented versions, or between two different documents with the same type of content.
2. **Review of conflicts, overlaps & legal-effect hierarchy** — automatically cross-checks provisions across documents within the permitted scope to point out overlapping or contradictory provisions, and assesses the existing amendment relationships / reference legal-effect hierarchy to help determine which document correctly applies.

**Architecture:** A **Deterministic-first, Bounded AI second** design, split into **2 independent phases delivered sequentially**:
- **Phase 1 (Document comparison — Tasks C1–C4):** No new DB tables, and no LLM required for the core. It leverages the `document_nodes` structure (`path`, `citation_label`, `node_type`, `text_original`, `text_folded`), the `document_versions` history (`based_on_version_id`, `retired_at`), the `node_amendments` relations and `node_embeddings` for 3-tier alignment (explicit amendment links → normalized structural path with `tiep:N` segment stitching → semantic/lexical similarity for renumbered Articles and administrative documents without Articles/Clauses). Optionally calls the `summarize` stage (`qwen3.5:4b`) with a figure/citation verification filter (`synthesis/checks.py`).
- **Phase 2 (Conflict & overlap review — Tasks D1–D6):** Adds migration `0018` (`legal_authority_rules`, `conflict_review_runs`, `conflict_findings`). A 3-tier pipeline runs through a bounded single-process background worker (`ConflictScanWorker`, same safety model as `OcrAiWorker`): (1) cross-document candidate pairing by `content_taxonomy`/`node_labels` + `node_embeddings` (pgvector, no re-embedding) + deterministic conflict-signal detection; (2) assessment of existing amendment relations & legal-effect hierarchy by the rules table `doc_type` + `issuing_body` + `effective_from` (safely falls back to `undetermined_requires_review` when ambiguous); (3) an optional AI tier over the top-K candidate pairs (at most 25 pairs) through the `relation` stage, which only produces suggestions awaiting specialist review and optionally generates a `draft` record in `node_amendments`.

**Tech Stack:** Python 3.12, FastAPI, asyncpg, PostgreSQL 16 + pgvector (`qwen3-embedding:0.6b` 1024 dims), Ollama `0.40.15` (local `qwen3.5:4b`), React + TypeScript + Vite + Vitest.

**Spec / Reference basis in the repo:**
- User requirement (2026-11-26): Feature (1) Compare two documents & versions; Feature (2) Review conflicts, overlaps & determine the document with higher legal effect.
- System handoff dossier: [docs/HOSO_BAN_GIAO.md](../../../docs/HOSO_BAN_GIAO.md) — sections **A5** (compare versions of one Article), **A10** (compare two documents), **L3** (conflicts and exceptions), **K11/K12** (effect as of lookup date & versions), **C.5–C.9** (evidence-first, ACL/ABAC, Local vs API, no fabrication).

---

## 1. Verified Codebase Status & Global Constraints

### 1.1. Existing foundations in the codebase (verified)

| Component | Actual location | Confirmed value / structure |
|---|---|---|
| Provision tree | `backend/app/documents/tree_parser.py`, `node_writer.py`, `0001_core.sql`, `0009_node_structure.sql` | `document_nodes.path` has a 6-digit ordering prefix `000001:chuong:I/dieu:5/khoan:2/diem:a`; nodes longer than `MAX_NODE_CHARACTERS = 4000` are split into `.../tiep:2`, `tiep:3`; has `citation_label`, `text_original`, `text_folded`, `page_start`, `page_end`, `node_source_spans`, and the SQL function `node_source_text_valid(node_id)`. |
| Versions & permissions | `0016_document_management.sql`, `backend/app/storage/authorized_search.py` | `document_versions` has `version_number`, `based_on_version_id`, `retired_at`, `effective_from`, `publication_date`, `review_status`. `ALLOWED_DOCUMENTS_SQL` & the `authorized_nodes` view filter `deleted_at IS NULL`, `suspended_at IS NULL`, `dv.retired_at IS NULL`, `review_status = 'approved'`. |
| Amendments & effect | `0011_effectivity.sql`, `backend/app/effectivity/node_paths.py`, `service.py`, `store.py` | `node_amendments` (`action IN ('modify','replace','add','repeal','repeal_partial','suspend','commence')`, `scope`, `source_document_id`, `target_document_id`, `target_node_id`, `target_path`, `review_status`), `node_references` (`basis`, `guidance`, `consolidation`, `citation`), `document_effective_intervals`, `node_effective_intervals`, `load_effectivity()`, `clause_view()`, `can_review()`. |
| Content labels & vectors | `0013_content_groups.sql`, `0001_core.sql`, `0014_embedding_jobs.sql` | 11 `content_taxonomy` groups (`pham_vi_doi_tuong`, `giai_thich_tu_ngu`, `nguyen_tac`, `dieu_kien_tieu_chuan`, `ho_so_giay_to`, `trinh_tu_thu_tuc`, `thoi_han`, `tham_quyen_trach_nhiem`, `quyen_nghia_vu`, `vi_pham_xu_ly`, `hieu_luc_chuyen_tiep`), `node_labels`, `embedding_indices.is_active = TRUE` (`qwen3-embedding:0.6b`, 7,447 vectors). |
| AI verification & Model Registry | `backend/app/synthesis/checks.py`, `backend/app/model_registry/stages.py` | Already has `_facts()`, `check_point()`, `support_score()`, `similarity()`, and the keyword sets `_NEGATION`, `_EXCEPTION`, `_CONDITION`, `_OBLIGATION`, `_PERMISSION`. Existing stages: `answer`, `summarize`, `expand`, `relation`, `label`, `ocr`, `embedding`, `rerank`. |
| Existing document types | `frontend/src/components/documentDisplay.ts`, `AdminPortal.tsx` | `documents.doc_type`: `code`, `law`, `ordinance`, `resolution`, `decree`, `circular`, `joint_circular`, `decision`, `directive`, `consolidated`, `other`. `documents.issuing_body` is free `TEXT`. **There is no legal-effect hierarchy rules table yet.** |
| Latest migration | `backend/app/migrations/` | Up to `0017_ocr_ai_proposals.sql` (and `.down.sql`). The next migration is **`0018_legal_hierarchy_and_conflict_reviews.sql`**. `backend/tests/test_auth_and_admin_portal.py` checks the explicit list of migration names. |
| Existing UI | `frontend/src/App.tsx`, `pages/AdminPortal.tsx` | Users currently have 2 views `userView: "chat" | "search"`. Admin Portal has `DraftReviewPanel`, `AdminDocumentManager`, `EffectivityReviewPanel`, `LabelReviewPanel`, `EmbeddingManager`, AI panels. |

### 1.2. Global Constraints (Mandatory across every Task)

1. **Absolute ACL/ABAC security & source integrity:**
   - Every document taking part in a comparison or conflict scan must be within the current `principal`'s `ALLOWED_DOCUMENTS_SQL` (`set_config('app.user_id', ..., true)`).
   - Every node that displays a citation must have `n.review_status = 'approved'`, `source_provenance.verified_at IS NOT NULL`, and `node_source_text_valid(n.id)`.
   - When comparing **2 versions of the same document** (e.g. `v1` with `retired_at IS NOT NULL` vs the current `v2`): the parent document must still be within `ALLOWED_DOCUMENTS_SQL`, and both versions must have `dv.review_status = 'approved'` — **never open** `draft`, `pending_review`, `rejected`, or documents with `suspended_at` or `deleted_at`.
2. **Local-first / LAN Portable Offline mode:**
   - No new model download is required; no re-embedding of the 7,447 existing vectors is required.
   - When running the optional AI in `API` mode, data may be sent externally only if **all** documents in the pair/analysis run belong to categories with `remote_processing_allowed = TRUE` and the user has remote-processing permission; if even 1 document is internal/restricted → use only the local model or return the deterministic result.
3. **Never change legal data on your own or draw conclusions on behalf of the user:**
   - The comparison and conflict-review features only read the document repository to produce reports/findings.
   - Every conflict/overlap finding and legal-effect hierarchy assessment clearly displays the reference label *"Automated suggestion — requires specialist review before application"*.
   - A `REVIEWER`/`CURATOR` specialist may click to create an amendment proposal from a confirmed finding, but the record generated in `node_amendments` **is always in `draft` status** so that it goes through the standard effect-approval process.
4. **Support both normative documents (Article/Clause/Point) and administrative documents without Articles/Clauses:**
   - Do not assume every document has `dieu:N`. Must smoothly handle documents that only have `heading`/`paragraph`/`annex` and long nodes split into `tiep:N`.
5. **Quality constraints & repo verification gates:**
   - Do not hardcode absolute paths (`C:\`, `E:\`, `/tmp/`) in source code/tests/scripts (`scripts/validate_no_literal_runtime_paths.py`).
   - Every `.sql` migration must have a corresponding `.down.sql` (`scripts/validate_migrations.py`) and be updated in `backend/tests/test_auth_and_admin_portal.py`.
   - Every new route uses `dependencies=[Depends(no_store)]`, syncs `docs/openapi.json` (`python scripts/export_openapi.py --check`), and writes `audit_events`.
   - The frontend must never use `dangerouslySetInnerHTML`; every diff highlight is rendered with safe React elements; clear all state on `handleLogout()`.

---

## 2. Review Focus (Key risks tied directly to tests)

Every review/test round must prove that the following 6 risks are blocked by specific tests:

| # | Risk / Failure mode | How it is blocked in the design | Verified at |
|---|---|---|---|
| R1 | Exposure of documents outside the ACL, unapproved drafts, suspended documents (`suspended_at`), or conversely wrongly blocking approved historical versions (`retired_at IS NOT NULL`) when comparing `v1` vs `v2` | Clear separation: the parent doc always goes through `ALLOWED_DOCUMENTS_SQL`; reading historical versions is allowed only for `dv.review_status = 'approved'`; the conflict-scan worker re-checks the live principal & ACL before running and before returning results | Task C2, Task C4 (`test_comparison_api_pg.py`), Task D4, Task D5 (`test_conflicts_api_pg.py`) |
| R2 | Inserting 1 extra Article causes later Articles to be renumbered (`Điều 5` → `Điều 6`), a long node over 4,000 characters produces `tiep:2`, or a document without `Điều` makes the diff wrongly report 100% deleted + added | Merge the `tiep:N` segments belonging to the same parent node before comparing (keeping the full list of `node_id`s/original pages); 3-tier alignment has a step recognizing `moved_or_renumbered` by content + label similarity | Task C1 (`test_comparison_engine.py`), Task C4 |
| R3 | Reporting a false "conflict" for a pair of provisions that already has an approved amending/replacing/repealing `node_amendments`, a document that is no longer in effect, or a provision that explicitly states an exception (`"trừ trường hợp"`, "except where") | The precedence tier checks `node_amendments` + `document_effective_intervals` at `as_of_date` **first**; the detector recognizes `_EXCEPTION` cues to attach `exception_refinement` instead of `contradiction` | Task D2 (`test_legal_precedence.py`), Task D3 (`test_conflict_detector.py`), Task D6 |
| R4 | Wrong legal-effect hierarchy when looking only at `doc_type` (e.g. a `resolution` of the National Assembly vs the Government vs a People's Council; a `decision` of the Prime Minister vs a Minister vs a unit Director; internal documents; specialized Law *lex specialis* vs general Law) | The `legal_authority_rules` table combines `doc_type` + `issuing_body_pattern`; if the document type is ambiguous and does not match `issuing_body`, the effective date is missing, or the issuing bodies are of equal level → must return `undetermined_requires_review` + a *lex specialis* warning | Task D2 (`test_legal_precedence.py`) |
| R5 | Multi-document scanning overloading the LAN Portable machine's CPU/RAM, exceeding the 30s HTTP timeout, getting jobs stuck on server restart, or hitting prompt injection embedded in PDF content | Asynchronous job through `ConflictScanWorker` (advisory lock, at most 1 concurrent run, queue of at most 10, caps `max_documents=20`, `max_pairs=120`, `max_ai_pairs=25`); startup recovers stuck jobs as `CONFLICT_SCAN_INTERRUPTED`; the AI prompt accepts only plain text with no tools, a hard JSON schema + quote check | Task D4, Task D5 (`test_conflicts_api_pg.py`) |
| R6 | The action of creating an amendment link from a conflict finding self-approves as `approved` or exceeds `can_review` permission | Must check `can_review(conn, user_id, [doc_a_id, doc_b_id])`; the record generated into `node_amendments` always has `review_status = 'draft'`, `proposed_by = 'conflict_review'`, with `audit_events` | Task D5 (`test_conflicts_api_pg.py`) |

---

## 3. Overall Architecture & Processing Flow

### 3.1. Phase 1 — Two-Document & Version Comparison Flow

```mermaid
flowchart LR
    U["Người dùng chọn nguồn so sánh\n(2 phiên bản / Gốc-Sửa đổi / 2 văn bản)"] --> API["POST /api/v1/compare/documents\nhoặc GET /api/v1/nodes/{id}/diff"]
    API --> ACL["Kiểm tra ALLOWED_DOCUMENTS_SQL\n+ verified_at + node_source_text_valid"]
    ACL --> LOAD["Tải cây nút + gộp đoạn tiep:N\n+ tải node_amendments & effectivity"]
    LOAD --> ALIGN["Căn chỉnh 3 tầng\n1. node_amendments tường minh\n2. Đường dẫn chuẩn hóa (dieu/khoan/diem)\n3. Tương đồng văn bản / embedding"]
    ALIGN --> DIFF["Token Diff tiếng Việt + Trích tín hiệu\n(số liệu, thời hạn, nghĩa vụ/cấm, ngoại lệ)"]
    DIFF --> RESP["Trả kết quả xác định ngay (< 1s)\n+ link Mở trang gốc hai vế A/B"]
    RESP -.->|"Tùy chọn bấm nút"| AI["POST /api/v1/compare/summarize\n(stage summarize + checks.py validator)"]
```

### 3.2. Phase 2 — Conflict, Overlap & Legal-Effect Hierarchy Review Flow

```mermaid
flowchart TD
    S["Người dùng chọn phạm vi\n(2-20 văn bản hoặc 1 danh mục + as_of_date)"] --> Q["POST /api/v1/conflicts/scans\n(Kiểm tra ACL + tạo conflict_review_runs)"]
    Q --> W["ConflictScanWorker\n(1 job active, advisory lock, tái kiểm tra ACL)"]
    W --> CAND["Tầng 1: Ghép cặp liên văn bản xác định\n(content_taxonomy/node_labels + pgvector cosine\n+ tín hiệu số liệu/thời hạn/cấm-cho phép/ngoại lệ)"]
    CAND --> PREC["Tầng 2: Đánh giá quan hệ & thứ bậc hiệu lực\n1. node_amendments & effectivity tại as_of_date\n2. legal_authority_rules (doc_type + issuing_body)\n3. effective_from (lex posterior) hoặc undetermined"]
    PREC --> OPT{"use_ai = true &\nremote policy OK?"}
    OPT -->|"Không"| SAVE["Lưu conflict_findings\n(detection_method = rule)"]
    OPT -->|"Có (Top-K <= 25 cặp)"| AIS["Tầng 3: AI phân loại JSON + quote check\n(stage relation, fallback về rule nếu lỗi)"]
    AIS --> SAVE
    SAVE --> UI["Hiển thị USER kèm cảnh báo tham khảo\n& Hàng đợi thẩm định REVIEWER/CURATOR"]
    UI -.->|"Tùy chọn REVIEWER"| DRAFT["Tạo đề xuất draft vào node_amendments\n(không tự duyệt)"]
```

---

## 4. Planned File Map

### Phase 1 — Document & version comparison

| Status | File | Main responsibility |
|---|---|---|
| Create | `backend/app/analysis/__init__.py` | Shared utility package for normative-content analysis, used by both Phase 1 and Phase 2 |
| Create | `backend/app/analysis/signals.py` | Normalize structural keys (`normalize_structural_key`), stitch `tiep:N` segments (`stitch_logical_nodes`), extract figures/deadlines/ratios/currency/obligation-prohibition/exceptions reusing `synthesis/checks.py` |
| Create | `backend/app/comparison/__init__.py` | Export the public API of the comparison module |
| Create | `backend/app/comparison/align.py` | 3-tier alignment engine (explicit amendment → structural key → lexical/embedding similarity + `moved_or_renumbered` detection) |
| Create | `backend/app/comparison/diff.py` | Vietnamese token-level diff (returns a list of `DiffSegment`), computes `ChangeSignals` (changed figures/deadlines/obligations/exceptions) and the aggregate statistics table |
| Create | `backend/app/comparison/service.py` | ACL-safe data reading (supports approved historical versions), combines `node_amendments` + `load_effectivity`, performs 2-document / 2-version compare & node diff A5 |
| Create | `backend/app/comparison/summarize.py` | Optional AI summary of core changes (`summarize` stage), checks `remote_processing_allowed` on both documents, post-verification with `check_point()`, deterministic fallback |
| Create | `backend/app/api/v1/comparison.py` | Router `/api/v1/documents/{id}/versions`, `/api/v1/compare/documents`, `/api/v1/nodes/{id}/diff`, `/api/v1/compare/summarize` |
| Modify | `backend/app/main.py` | Mount `comparison_router` |
| Modify | `backend/app/api/v1/errors.py` | Add Vietnamese error messages for the `COMPARE_*` error codes |
| Create | `backend/tests/test_comparison_engine.py` | Unit tests for `signals.py`, `align.py`, `diff.py` |
| Create | `backend/tests/test_comparison_api_pg.py` | PostgreSQL integration tests for ACL, historical versions, A5/A10, AI summary fallback & egress |
| Create | `frontend/src/components/CompareDiffView.tsx` | Component displaying XSS-safe side-by-side / inline diff, change-signal badges, buttons to open the original page for both sides |
| Create | `frontend/src/pages/DocumentComparePage.tsx` | Document Comparison screen (3 selection modes, filters, statistics, AI summary button, copy report) |
| Create | `frontend/src/pages/DocumentComparePage.test.tsx` | Vitest for the comparison modes, filters, XSS escaping, AI fallback |
| Modify | `frontend/src/App.tsx`, `api/client.ts`, `types.ts`, `styles.css`, `components/DocumentCard.tsx`, `pages/SearchPage.tsx` | Add the `"So sánh văn bản"` (Compare documents) tab, API client/types, a quick-open compare button from the document card, reset state on logout |

### Phase 2 — Conflict, overlap & legal-effect hierarchy review

| Status | File | Main responsibility |
|---|---|---|
| Create | `backend/app/migrations/0018_legal_hierarchy_and_conflict_reviews.sql` | Table `legal_authority_rules` (+ standard seed), `conflict_review_runs`, `conflict_findings`, indexes & constraints |
| Create | `backend/app/migrations/0018_legal_hierarchy_and_conflict_reviews.down.sql` | Clean rollback of the `0018` migration tables |
| Modify | `backend/tests/test_auth_and_admin_portal.py` | Add `"0018_legal_hierarchy_and_conflict_reviews.sql"` to the expected migration list |
| Create | `backend/app/conflicts/__init__.py` | Export the public API of the conflict-review module |
| Create | `backend/app/conflicts/precedence.py` | 5-step legal-effect hierarchy evaluator (`evaluate_precedence`), issuing-body normalization, *lex posterior* / *lex specialis* notes / `undetermined_requires_review` |
| Create | `backend/app/conflicts/detector.py` | Cross-document candidate pairing (`content_taxonomy`/`node_labels` + `node_embeddings` cosine + lexical) and detection of conflict/overlap/exception signals |
| Create | `backend/app/conflicts/store.py` | CRUD for `conflict_review_runs`, `conflict_findings`, `legal_authority_rules`, `request_id` idempotency, queue limits, creating `node_amendments` drafts |
| Create | `backend/app/conflicts/ai_screen.py` | Optional AI classification & explanation tier (hard JSON schema, prompt-injection defense, post-verification of citations & `remote_processing_allowed`) |
| Create | `backend/app/conflicts/worker.py` | `ConflictScanWorker` single-process background runner (advisory lock, 1 active scan, live ACL check, cancel, restart recovery) |
| Create | `backend/app/api/v1/conflicts.py` | Routers for USER (`/api/v1/conflicts/scans*`), REVIEWER (`/api/v1/admin/conflicts/findings*`), SYS_ADMIN (`/api/v1/admin/authority-rules*`) |
| Modify | `backend/app/config.py`, `backend/app/main.py`, `backend/app/api/v1/errors.py` | `EVIDENCE_CONFLICT_SCAN_*` env configuration, start/stop `ConflictScanWorker` in `lifespan`, register `conflicts_router` & `CONFLICT_*` error codes |
| Modify | `docs/openapi.json` | Export the updated OpenAPI schema (`scripts/export_openapi.py`) |
| Create | `backend/tests/test_legal_precedence.py` | Full unit tests for legal-effect hierarchy, ambiguous cases, *lex posterior*, *lex specialis* caveat, `node_amendments` |
| Create | `backend/tests/test_conflict_detector.py` | Unit tests for detecting deadlines, figures, prohibition-permission, exceptions, overlaps |
| Create | `backend/tests/test_conflicts_api_pg.py` | PostgreSQL integration tests for the worker, ACL revocation, cancellation, queue caps, review triage & creating `draft` amendments |
| Create | `frontend/src/components/ConflictFindingCard.tsx` | Card displaying 1 finding: side-by-side A/B + Open original page + legal-effect hierarchy box + reference warning |
| Create | `frontend/src/pages/ConflictReviewPage.tsx` | Conflict Review screen for USER (choose scope, polling progress, cancel, type/severity filters) |
| Create | `frontend/src/components/ConflictTriagePanel.tsx` | Review queue for `REVIEWER`/`CURATOR` in the Admin Portal (confirm / dismiss / create `draft` amendment proposal) |
| Create | `frontend/src/components/AuthorityRulesPanel.tsx` | Management of the legal-effect hierarchy rules table for `SYS_ADMIN` in the Admin Portal |
| Create | `frontend/src/pages/ConflictReviewPage.test.tsx` | Vitest for the conflict-review UI, reference warning, polling/cancel, triage permission |
| Modify | `frontend/src/App.tsx`, `pages/AdminPortal.tsx`, `api/client.ts`, `types.ts`, `styles.css` | Mount the `"Rà soát mâu thuẫn"` (Conflict review) tab for USER and an admin sub-tab in `AdminPortal` |
| Create | `scripts/smoke_compare_and_conflicts.py` | Combined smoke/eval script with no hardcoded paths, verifying both features end-to-end |
| Modify | `docs/HUONG_DAN_NGUOI_DUNG.md`, `docs/HUONG_DAN_QUAN_TRI.md`, `docs/en/USER_GUIDE.md`, `docs/en/ADMIN_GUIDE.md` | User & operations guides for the 2 new features |

---

