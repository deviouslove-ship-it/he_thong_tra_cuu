**Language / Ngôn ngữ:** [Tiếng Việt](search-v1-runbook.md) · English

English counterpart of `docs/search-v1-runbook.md`. The Vietnamese file is the original.

# Runbook — Search for administrative documents (văn bản) and evidence (căn cứ) retrieval for chat

Updated 2026-12-22 (Search v1 baseline 2026-11-05, synced to current configuration & migrations `0001`–`0031`). Applies to `GET /api/v1/search`, `GET /api/v1/search/approximate`, `POST /api/v1/search/comprehensive`, the “Tìm kiếm văn bản” (“Search administrative documents”) page, chat evidence retrieval and report source discovery. Architecture invariants are enforced via `scripts/validate_architecture_invariants.py`.

## 1. Prerequisites

- PostgreSQL is running, and migrations apply themselves when the backend starts (`apply_migrations`). Check:

```sql
SELECT name FROM schema_migrations ORDER BY name;      -- 0001 … 0031 (Search v1: 0006, 0007; RLS & perf: 0024–0027; expired: 0028; VN hierarchy: 0029; index cleanup & perf: 0030; report stage timeout: 0031)
SELECT indexname FROM pg_indexes WHERE tablename = 'document_nodes';
-- must include 0026 stored tsvector GIN indexes: document_nodes_tsv_indexed_gin, document_nodes_tsv_folded_gin
-- plus 0030 document_nodes_parent_id_idx (0030 drops redundant 0006 expression GIN indexes)
-- plus 0028 partial indexes: document_effective_intervals_expired_idx, node_effective_intervals_expired_idx, effectivity_snapshot_revisions_active_idx
-- plus 0030 supporting indexes: document_versions_publication_date_idx, curator_review_tasks_version_status_idx, node_amendments_source_node_id_idx, node_amendments_target_node_id_idx, audit_events_action_occurred_at_idx, audit_events_principal_occurred_at_idx
```

- There must be an approved administrative document (văn bản): `document_versions.review_status='approved'`, `document_nodes.review_status='approved'`, `source_provenance.verified_at IS NOT NULL`, and the user has permission on the category or the administrative document. If any of that is missing, the response is `NO_AUTHORIZED_DOCUMENTS` — that is the design, not a fault.
- Each administrative document uses **one version**: the `approved` copy with the greatest `version_number` that is still in effect (hiệu lực) at `as_of_date` (an empty `valid_from`/`valid_to` means there is no bound) and that has verified provenance. This applies to search and to chat.

## 2. Configuration

| Environment variable | Default | Range | Meaning |
|---|---|---|---|
| `EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS` | `8000` (`deploy/portable` may override to `5000`) | 100–60000 | The database budget of one search, and of chat retrieval |
| `EVIDENCE_SEARCH_COUNT_CAP` | `8000` | 500–100000 | The maximum number of clauses (Khoản) that are source-checked, scored, and counted (the owner set this on 2026-11-05) |
| `EVIDENCE_SEARCH_SLOTS` | `8` | ≥ 1 | Concurrent database searches per worker process (queued up to `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS`) |
| `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS` | `3.0` | ≥ 0 | Maximum queue wait before returning `SEARCH_BUSY` (`429`) |
| `EVIDENCE_SEARCH_RATE_PER_MINUTE` | `30` | 1–600 | Searches per minute per user (shared cluster-wide when `EVIDENCE_STATE_STORE_URL` is configured) |
| `EVIDENCE_SEARCH_MAX_PAGE_DEPTH` | `1000` | 50–10000 | The maximum of `page × page_size` |
| `EVIDENCE_AI_EXPAND_ON_SEARCH` | `false` | `true`/`false` | Model-based expansion defaults to off. Approved concepts remain available. Users may request AI expansion for a single meaning-based search. |
| `EVIDENCE_CHAT_RERANK_ENABLED` | `false` | `true`/`false` | Enables optional cross-encoder reranking for chat retrieval (recommended on production GPUs) |
| `EVIDENCE_EMBED_TEXT_CHARS` | `2000` | ≥ 200 | Maximum characters embedded per clause (including hierarchical Chapter/Section/Article headings) |
| `EVIDENCE_STATE_STORE_URL` | empty (in-RAM) | `redis://...` | Optional RAM-only Valkey/Redis (`save ""`, `appendonly no`) sharing cluster-wide rate limits across workers (`ResultSetStore`, chat sessions, and synthesis states stay in per-worker RAM paired with sticky cookie routing at the reverse proxy) |
| `EVIDENCE_MAX_RESULT_SETS` / `EVIDENCE_MAX_CHAT_SESSIONS` / `EVIDENCE_MAX_SYNTHESIS_STATES` | `2000` / `2000` / `1000` | ≥ 1 | Per-worker in-memory capacity limits for result sets, chat sessions, and synthesis states |
| `EVIDENCE_DB_POOL_MIN` / `EVIDENCE_DB_POOL_MAX` / `EVIDENCE_BG_DB_POOL_MAX` | `2` / `16` / `4` | ≥ 1 | Interactive DB pool sizing and isolated background-worker DB pool cap |
| `EVIDENCE_QUERY_TIMEOUT_SECONDS` | `45` | ≤ 300 | The budget of a whole chat turn (AI selection of evidence (căn cứ) uses 70%) |
| `DATABASE_URL` | — | — | Required; in-memory is for tests only |

Code-level limits and runtime behavior:

- A search is ≤ 500 characters (queries longer than 20 words are automatically trimmed to the top 20 significant terms instead of raising `422`), and a phrase is ≤ 200 characters; `page_size` and `clause_page_size` are ≤ 50 (the defaults are 20 and 5).
- Concurrent database searches per worker are governed by `EVIDENCE_SEARCH_SLOTS` (default `8`) and `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS` (default `3.0` s; waiting past that returns `SEARCH_BUSY` `429`).
- `approximate_matches_hidden` counts at most 500, and it is computed only when a keyword search has ≤ 200 clauses.
- Chat: 12 evidence items per turn; at most 1,500 candidates per channel; bidirectional legal citation parsing (both forward *Điều X khoản Y điểm Z* and reverse *điểm Z khoản Y Điều X*).
- Search auditing (`search.comprehensive` / `search.query`) uses `AuditBatchWriter` group-commit while preserving the SHA-256 hash chain; when results include classified documents (`classification_rank >= 1`), auditing is strictly **fail-closed** and returns `503 AUDIT_UNAVAILABLE` if durable commit fails.
- Every search and chat transaction sets `plan_cache_mode = force_custom_plan`.
- Vietnamese normalization uses `vietnamese-tone-v4` (`oa`/`oe`/`uy` tone normalization preserving `"lí"`), HNSW builds with `m = 16, ef_construction = 128`, query embeddings use a single-flight + LRU cache, and relevance scoring reads the `corpus_term_df` IDF cache (`SELECT app_refresh_corpus_stats();`).

## 3. Behavior worth knowing

### 3.1. The search page

- Quotation marks mean a phrase search: `exact_phrase` (diacritics kept) and `phrase_folded` (diacritics folded); if the phrase is absent, the search falls through to all-words and returns `PHRASE_NOT_FOUND`. Without quotation marks the search is all-words, with diacritics or without. Query preprocessing extracts `QueryIntent` (document types, publication year, and *"mới nhất"* `sort_latest` ordering), strips conversational prefixes (*"Cho tôi biết…"*, *"Hãy cho tôi xem…"*, *"Vui lòng tóm tắt…"*, *"Mở giúp tôi…"*), filler phrases (*"ban hành"*, *"năm"* before a 4-digit year, and trailing interrogative *"không"* while preserving mid-sentence negation), strips `"Nơi nhận:"` distribution footers from scoring without mutating `text_original`, normalizes hyphenated/dotted dates (`DD-MM-YYYY`, `DD.MM.YYYY` → `DD/MM/YYYY`), parses `<doc_type> <date>` as a publication-date hint instead of a document number, matches both full document numbers (`15/2020/NĐ-CP`, `ND`, lowercase) and short document numbers without issuing-body suffixes (`Luật 59/2014`, `thông tư 56/2024`, `Văn bản hợp nhất 6/2026`), and boosts issuing-body + year metadata matches via a two-stage GIN lookup with budgeted sub-transaction timeouts to prevent `504`. Search v1 pagination (`search_paging.py`) enforces a deterministic `ORDER BY` before `LIMIT`, and matches outside the top 2,000 deeply scored items are labelled **Chưa chấm chi tiết**.
- Default effectivity filtering (`include_expired=false`): automatically excludes wholly expired documents (`repealed` / `replaced`) and hides individually `repealed` clauses inside partially-expired (`modified`) documents, while keeping `suspended` (**Tạm ngưng hiệu lực**) documents visible with a clear badge and ranked after active documents. When no active document matches, the hidden-expired probe checks actual expired matches (preventing false expired-document alerts on unmatched queries) and suppresses pure weak semantic-only noise when exact/concept/relation signals are absent. Setting `include_expired=true` includes expired documents.
- Active pagination `result_set` snapshots do not expire when unrelated new documents are approved concurrently; the backend still fails closed (`410 RESULT_SET_EXPIRED`) whenever any previously authorized document is suspended, soft-deleted, or ACL-revoked.
- Under `EVIDENCE_SEARCH_COUNT_CAP`: `totals` and the order are exact. Over the threshold: `totals.capped=true` and `totals.clauses=N`; ranking is inside the first N clauses (Khoản); the interface shows “hơn N khoản” (“more than N clauses”), pagination states only the current page, and the clause count of each administrative document shows “ít nhất” (“at least”). Once the threshold has been passed, `PHRASE_NOT_FOUND` is not returned.
- The audit records `capped` so that N can be adjusted: the target is that about 95% of real searches are counted in full.

### 3.2. Chat

- A query in quotation marks uses the phrase search of the search page. A query without quotation marks uses these channels: the document number (together with the Article (Điều) when one is present), “Điều N” (“Article N”) (when no document number matches), all keywords (with diacritics and without), and the title of the administrative document (văn bản). The “one of the words” channel and the label of a legacy record run only when results are short.
- Universal interrogative phrases (“là gì”, “như thế nào”, “bao nhiêu phần trăm”, “bao lâu”…) are stripped during segmentation in `relevance.py` while keeping Vietnamese compound words intact (avoiding hard splits on `"không"`, `"bị"`, `"cho"`); Article/clause/point citations and document numbers are separated into dedicated channels.
- Summary excerpt selection (`chat_answer.py`) recognizes both integer and decimal `%` figures, prioritizes subject-aligned figures, slides to figure windows only on figure questions, prioritizes effectivity/replacement clauses on effectivity questions, filters dotted form templates, and restricts unverified-effectivity warnings to the 11 statutory document types. By default (`include_expired=false`), wholly `repealed`/`replaced` documents and `repealed` clauses are excluded while `suspended` documents stay visible with a clear badge ranked after active documents; enabling `include_expired=true` includes expired documents with clear status labels.

### 3.3. Checking answers and report sources

- For a numbered request, verify the target document. Distinguish a reporting period in the title or content from the publication date. For “latest”, record the filters and verify the publication order before accepting the result.
- Match each conclusion to direct evidence. Keywords and a percentage in unrelated sentences may provide only context. See `backend/app/synthesis/evidence_check.py` and `backend/app/workflow/chat_answer.py`.
- `POST /api/v1/reports/discover` needs a trimmed `q` of at least two characters or one of `category_ids`, `doc_types`, `publication_date_from` and `publication_date_to`. With neither, sending only `as_of_date` or `include_expired` returns `422 REPORT_DISCOVER_EMPTY`.
- Compare `total_found`, the length of `items`, any `notice` and the checked items. The default `limit` is 20 and the maximum is 100. The UI requests 100 candidates. A run uses 1–20 sources including temporary files. Missing indicators, missing entities, truncated results and insufficient slots can prevent automatic selection.
- Test full names, abbreviations, multiple entities and absent reporting periods. For `POST /api/v1/reports/runs`, verify scope, units and approximations separately. See [the 15 cases and evidence in Vietnamese](KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md).

### 3.4. Check provision selection and effectivity by date

Use an approved test corpus and an account authorized to read laws 45/2013/QH13, 31/2024/QH15 and 43/2024/QH15. Check the date in **Bộ lọc** before each run. Record the leading provision, effective status and verification state separately.

| Test | Expected observation |
|---|---|
| Search for `45/2013/QH13 khoản 2 Điều 101` on 31 July 2024 | Clause 2 of Article 101. A replacement starting on 1 August must not exclude the earlier law on 31 July. |
| Search for `31/2024/QH15 khoản 3 Điều 138` on 1 August 2024 | Clause 3 of Article 138, even when a subordinate point also matches the label. |
| Ask in Vietnamese about the time criterion for a household using land since 2008 without papers or a dispute | Compare the two provisions above for separate new applications. Article 96 on compensation does not answer this question. |
| Ask about a land certificate application already received before the new law took effect | Check Clause 2 of Article 256 and the application’s processing status. |

If `only_active=true` yields no results, repeat the same query for the same date with this filter off. Inspect the source’s `status`, `verification` and `notes`. An amendment with exceptions can result in `unknown/unverified` even when an attestation covers that date. Preserve the exception and refer it to a reviewer. Run `backend/tests/test_chat_answer.py` for evidence selection and `backend/tests/test_search_document_number.py` against disposable PostgreSQL for pagination.

## 4. Operations

### Starting

```powershell
# Non-LAN dev startup (note: LAN / portable packages enforce HTTPS per ADR-012)
.\scripts\start-local-stack.ps1 -ProgramsRoot <PROGRAMS_ROOT>
Invoke-RestMethod http://127.0.0.1:8000/health
```

The search page always calls the same-origin backend API.

### An empty state

| `empty_reason` | Meaning | What to do |
|---|---|---|
| `NO_AUTHORIZED_DOCUMENTS` | There is no approved administrative document (văn bản) the user is allowed to see | Approve the administrative document; check the category ACL |
| `NO_RESULTS` | There are administrative documents, and none of them match | Drop keywords or filters |
| `PHRASE_NOT_FOUND` | The exact phrase is not present; the accompanying results are all-words | Turn off “Tìm chính xác cụm từ” (Search for the exact phrase) to search for separate words |

### Common errors

| Code | HTTP | What to do |
|---|---|---|
| `QUERY_EMPTY` | 422 | Enter a keyword or a phrase |
| `QUERY_TOO_LONG` | 422 | Shorten it to under 500 characters (a phrase to under 200) |
| `TOO_MANY_TERMS` | 422 | Legacy error code kept for contract compatibility (queries over 20 words are now smart-trimmed to the top 20 significant terms instead of failing) |
| `PAGE_TOO_DEEP` | 422 | Narrow the search with a filter or a more specific keyword |
| `RATE_LIMITED` | 429 | Wait a few seconds; per process or cluster-wide when `EVIDENCE_STATE_STORE_URL` is set |
| `SEARCH_BUSY` | 429 | All `EVIDENCE_SEARCH_SLOTS` are full past `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS`; frontend performs bounded `Retry-After` retries |
| `AUDIT_UNAVAILABLE` | 503 | Durable audit commit failed for a query returning classified (`>= MAT`) documents (fail-closed); inspect DB and `AuditBatchWriter` |
| `SEARCH_TIMEOUT` | 504 | Narrow the keywords or the filters; check the database load and `statement_timeout` |
| `QUERY_TIMEOUT` (chat over SSE) | — | Retrieval, or the evidence (căn cứ) re-check, went over the budget; try again |
| `DATABASE_NOT_CONFIGURED` | 503 | The database has not been configured |
| `INVALID_REQUEST` | 422 | A parameter is wrong (`page_size` > 50, a bad UUID, …) |

### Check that the index is used

```sql
SET enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT 1 FROM document_nodes n
WHERE n.tsv_indexed @@ plainto_tsquery('simple'::regconfig, 'báo cáo');
-- plan must use document_nodes_tsv_indexed_gin (and document_nodes_tsv_folded_gin for n.tsv_folded)
```

Do not add a b-tree on `document_nodes(document_version_id)`: the planner will use it instead of the GIN index and the query will take seconds.

### Normalizing the data

- `GET /api/v1/system/mode` returns `search_normalization_status` (`current|stale|unavailable`), the revision, and the count of old nodes. `stale` means some nodes were normalized with the old diacritic-variant table; search can miss a variant.
- Backfill: `python scripts/backfill_search_normalization.py --dry-run`, then run it without `--dry-run`. It only recomputes `text_normalized`/`text_folded` at `vietnamese-tone-v4`. It does not change the original source evidence.
- Seed starter legal abbreviations: `python scripts/seed_legal_abbreviations.py` (creates `proposed` rows in `concept_terms` for `REVIEWER` approval in **Từ điển khái niệm**).
- Each document approval schedules `refresh_corpus_stats()` in a coalesced post-commit background task so `/approve` stays responsive; after large bulk script imports, run `SELECT app_refresh_corpus_stats();` and `ANALYZE document_nodes;` to refresh `corpus_term_df` and planner statistics.
- Multi-concurrency load harness: `python scripts/load_test_baseline.py --documents 200 --nodes-per-document 50 --concurrency 24`.
- Safe duplicate document-number cleanup (preserves distinct-year VBHN documents and attached forms/appendices): `python scripts/deduplicate_document_numbers.py` (dry-run by default; pass `--apply` to soft-delete true duplicate drafts).
- Repair legacy accentless titles and `/QD-`/`/ND-` numbers in older corpora: `python scripts/repair_ascii_metadata.py` (dry-run by default; pass `--apply` to recover accented titles from page 1 and normalize `/QĐ-`/`/NĐ-`).

## 5. Reference performance

Measured on the dev machine, on FICTIONAL (HƯ CẤU) data of 1,000 administrative documents (văn bản) × 100 clauses (Khoản), without forcing seqscan off:

| Flow | p50 |
|---|---:|
| A keyword search, 1,000 matching clauses | about 100–140 ms |
| A search with no results | 15–40 ms |
| A search for a word present in 99% of clauses (it hits the limit of 8,000) | 1.1–1.3 s |
| Chat retrieval | 0.15–0.35 s |

The provisional p95 target of 300 ms is fixed only after a measurement on the target Windows machine. Run it again with `python scripts/benchmark_search.py --documents 1000 --nodes-per-document 100`.

## 6. Tests

```powershell
# Repository root on the machine you are on
$repo = "<REPO_ROOT>"
$env:PYTHONPATH = "$repo\backend"
$env:EVIDENCE_TEST_DATABASE_URL = "postgresql://evidence_dev_admin:<password>@127.0.0.1:55432/postgres"
backend\.venv\Scripts\python.exe -m pytest backend/tests -q

pnpm --dir frontend lint
pnpm --dir frontend test
pnpm --dir frontend build
```

PostgreSQL tests create and drop temporary schemas. CI requires `EVIDENCE_TEST_DATABASE_URL`. Check for skipped tests when the variable is absent locally. Use `Kiem-tra-hoi-dap.bat` for local checks or `scripts/verify.ps1` with a test database. For the browser test with an API fixture, set `$env:CHROME_PATH="<chrome.exe>"` and run `pnpm --dir frontend run e2e:search`.

## 7. Quality evaluation

Run this only when there is Gold [Not implemented — see ADR-010] that the person who holds the business knowledge has approved, and the administrative documents (văn bản) have been approved:

```powershell
# Technical check on the FICTIONAL (`HƯ CẤU`) set (Gold QA is not implemented — see ADR-010)
python evaluation/scripts/evaluate_search.py `
  --base-url https://<HOST>:<PORT> --token-env EVIDENCE_ACCESS_TOKEN `
  --queries evaluation/search_eval/queries_hucau.json --output evaluation/search_eval/reports
```

A case with `approved_by=null` is split into `hucau_metrics`. If no case has been approved, `quality_status=not_evaluated`. Do not report “đúng/đủ” (“correct/complete”) before there is a Gold [Not implemented — see ADR-010] report.

## 8. Backup and rollback

- Migration `0030` drops redundant `0006` expression GIN indexes and adds supporting indexes; roll it back with `0030_search_perf_and_missing_indexes.down.sql` before rolling back earlier migrations (`0006_search_index.down.sql`). Do not roll the schema back before there is a backup.
- Do not delete `document_nodes`, `source_spans`, or `source_pages` in order to “clean up” search.
- To turn the search page off for a while: hide the navigation item in the frontend, or block `/api/v1/search` at the reverse proxy. Chat keeps working.

## 9. Still waiting on the owner

- Approve Gold [Not implemented — see ADR-010], and fix p95 on the target machine. Define `exact_phrase_precision` (the numerator: clauses (Khoản) tagged `exact_phrase` that contain the exact phrase; the denominator: every clause tagged `exact_phrase`; a negative case = 0).
- Controlled `doc_type` values are centralized as **31 Vietnamese document types** in `backend/app/documents/doc_types.py` and `frontend/src/components/documentDisplay.ts` (11 statutory types with unverified-effectivity warnings, 3 executive/consolidated types, and 17 administrative/Party/internal types); legacy free-text records remain safely displayed via fallback labels.
- OCR for a scanned PDF (Tesseract OCR is wired, with a review of each page, in migration `0015_ocr_page_review.sql` and `documents/ocr.py` as of 2026-11-08). Highlighting a bbox inside the PDF is **[Not implemented]** — the viewer opens the correct PDF page together with the verbatim excerpt.
- Search rate limiting now supports a shared RAM-only store via `EVIDENCE_STATE_STORE_URL` (Valkey/Redis with RDB/AOF disabled); `ResultSetStore`, chat sessions, and synthesis states stay in per-worker RAM and rely on sticky cookie routing (`lb_policy cookie` in `deploy/r760-production/Caddyfile.example`) in multi-worker clusters; per-worker concurrency semaphores and the 60 s model-unreachable cooldown remain per process.

### CPU reranking on 28 December 2026

Search and chat reranking are independent and both default to off. The registry route for Qwen3-Reranker via Ollama scores each query and passage using yes/no probabilities. The default window is 40 candidates in groups of 10. The model sees up to 280 source characters near the densest cluster of matches, or the beginning when no offsets exist. Citation text and PDF offsets remain intact. The separate cross-encoder service uses its own input. Compare timings with the same model, number of passages and CPU load.
