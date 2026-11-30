# K岷?ho岷h kh岷痗 ph峄 44 l峄梚 E2E, t峄慽 瓢u hi峄噓 n膬ng truy v岷 & n芒ng cao 膽峄?ch铆nh x谩c r脿 so谩t m芒u thu岷玭

> **Tr岷g th谩i:** B岷 k岷?ho岷h thi岷縯 k岷?(**ch瓢a ch峄塶h s峄璦 code**).  
> **膼峄慽 t瓢峄g g峄慶:** B谩o c谩o ki峄僲 th峄?E2E ng脿y 29/11/2026 (`L01`鈥揱L44`, hi峄噓 n膬ng 38s DB / timeout AI CPU, v脿 c谩c h岷g m峄 ch瓢a ki峄僲 th峄?膽瓢峄) tr锚n commit `d36a1f9`.  
> **Cho agent th峄眂 thi:** S峄?d峄g `superpowers:executing-plans` ho岷穋 th峄眂 thi tu岷 t峄?t峄玭g task b锚n d瓢峄沬; ho脿n th脿nh test v脿 c峄昻g ki峄僲 tra tr瓢峄沜 khi 膽谩nh d岷 `[x]`. L瓢u 媒 quy t岷痗 workspace: gi峄?th峄眂 thi tu岷 t峄?(kh么ng spawn subagent song song), giao ti岷縫 ti岷縩g Vi峄噒, ch峄?c岷璸 nh岷璽 code sau khi k岷?ho岷h 膽瓢峄 duy峄噒.  
> **B岷 s峄璦 2 (29/11/2026, sau khi 膽峄慽 chi岷縰 l岷 v峄沬 m茫 ngu峄搉 `d36a1f9`):** t谩ch 膽煤ng v峄?tr铆 l峄梚 timeout `L07` (adapter + runtime + tr岷 `EndpointPolicy`); b峄?ph瓢啤ng 谩n `SECURITY DEFINER`/b岷g t岷 session cho RLS; s峄璦 膽煤ng l峄沺 k媒 t峄?regex `L16`; thu h岷筽 ph岷 vi `L31`; n锚u r玫 ph峄慽 c岷h tr岷g th谩i `L35` (Kh贸a vs V么 hi峄噓 h贸a); b峄?sung 膽i峄乽 ki峄噉 ch岷 test PostgreSQL v脿 k峄媍h b岷 c脿i m峄沬/n芒ng c岷.

**M峄 ti锚u:** Kh岷痗 ph峄 tri峄噒 膽峄?to脿n b峄?44 l峄梚 (`L01`鈥揱L44`), gi岷 th峄漣 gian truy v岷 DB H峄廼 膽谩p/T矛m ki岷縨 t峄?~38 gi芒y xu峄憂g d瓢峄沬 m峄ヽ timeout m岷穋 膽峄媙h trong m么i tr瓢峄漬g `FORCE RLS` + non-superuser, x峄?l媒 d峄﹖ 膽i峄僲 timeout AI tr锚n CPU kh么ng c贸 GPU, v脿 t峄慽 瓢u h峄?th峄憂g R脿 so谩t m芒u thu岷玭 theo h瓢峄沶g **phi l末nh v峄眂 (谩p d峄g cho m峄峣 lo岷 v膬n b岷)** v峄玜 kh么ng b峄?s贸t c岷穚 (`0/0`), v峄玜 kh么ng b谩o nh岷 d瓢啤ng t铆nh gi岷?tr锚n v膬n b岷 chu岷﹏ th岷璽.

**Ki岷縩 tr煤c & Ph岷 vi:** Thay 膽峄昳 tr岷 r峄檔g tr锚n Migration SQL (`0023` + `.down.sql`), Backend (`backend/app/...`), Frontend (`frontend/src/...`) v脿 膽峄搉g b峄?`docs/openapi.json` c霉ng b峄?test h峄搃 quy. Tuy峄噒 膽峄慽 **kh么ng** s峄璦 h岷?t岷g/bypass c啤 ch岷?b岷 m岷璽 RLS/ACL hay hardcode t峄?kh贸a theo t峄玭g ng脿nh v膬n b岷.

---

## R脿ng bu峄檆 to脿n c峄 (Global Constraints)

1. **B岷 to脿n 100% ki峄僲 so谩t truy c岷璸 (RLS & 4 c岷 膽峄?m岷璽):** M峄峣 t峄慽 瓢u hi峄噓 n膬ng SQL/RLS v岷玭 ph岷 gi峄?`FORCE ROW LEVEL SECURITY`, ch岷穘 r貌 r峄?ti锚u 膽峄?s峄?膽岷縨/tr铆ch d岷玭 t脿i li峄噓 `MAT`, `TOI_MAT`, `TUYET_MAT` ho岷穋 ngo脿i danh m峄/ACL 膽铆ch danh.
2. **Kh么ng hardcode t峄?kh贸a chuy锚n ng脿nh:** R脿 so谩t m芒u thu岷玭 v脿 g谩n nh茫n nh贸m n峄檌 dung ch峄?d峄盿 tr锚n c岷 tr煤c v膬n b岷 ph谩p quy (`Ch瓢啤ng`/`M峄`/`膼i峄乽`/`Kho岷`), 11 nh贸m ch峄ヽ n膬ng ph谩p l媒 ph峄?qu谩t (`content_taxonomy`), ph芒n b峄?IDF 膽峄檔g v脿 vector ng峄?ngh末a.
3. **C岷穚 migration & OpenAPI 膽峄搉g b峄?** M峄峣 migration m峄沬 (`0023_*.sql`) b岷痶 bu峄檆 c贸 file rollback t瓢啤ng 峄﹏g (`0023_*.down.sql`) v瓢峄 qua `scripts/validate_migrations.py`; m峄峣 thay 膽峄昳 API schema b岷痶 bu峄檆 ch岷 `scripts/export_openapi.py` c岷璸 nh岷璽 `docs/openapi.json`.
4. **H岷?t岷g local-only & CPU-safe:** H峄?tr峄?c岷 h矛nh m岷穋 膽峄媙h ho岷 膽峄檔g 峄昻 膽峄媙h tr锚n m谩y 8 CPU kh么ng GPU (nh瓢 `qwen3:1.7b` ~18 tok/s, `qwen3-embedding:0.6b`).

---

## Tr峄峮g t芒m ki峄僲 tra l岷 (Review Focus)

1. **An to脿n qu岷 tr峄?cu峄慽 c霉ng:** S峄璦/kh贸a ch铆nh m矛nh, h岷?quy峄乶 ho岷穋 g峄?`SYS_ADMIN` kh峄廼 t脿i kho岷 qu岷 tr峄?cu峄慽 c霉ng 膽ang ho岷 膽峄檔g qua c岷?API l岷玭 UI 膽峄乽 ph岷 b峄?ch岷穘; s峄璦 xong `handleToggleUserLock` kh么ng 膽瓢峄 l脿m m岷 **c岷?* `category_ids` **v脿** `all_categories` c峄 user.
2. **B岷 m岷璽 khi phi锚n b峄?thu h峄搃 & r貌 r峄?tr霉ng t峄噋:** Khi HTTP `401` x岷 ra 峄?b岷 k峄?tab n脿o (vd. b峄?h岷?膽峄?m岷璽 khi 膽ang 膽膬ng nh岷璸), DOM/state ph岷 x贸a ngay d峄?li峄噓 c农; khi b谩o tr霉ng PDF hash `409 DUPLICATE_PDF_HASH`, kh么ng tr岷?t锚n/s峄?hi峄噓 v膬n b岷 m岷璽 n岷縰 ng瓢峄漣 upload kh么ng 膽峄?`clearance_rank` ho岷穋 quy峄乶 膽峄峜 v膬n b岷 g峄慶; th么ng tin v膬n b岷 g峄慶 膽岷穞 峄?`details.duplicate_of`.
3. **Truy v岷 d瓢峄沬 role non-superuser + `FORCE RLS`:** C谩c test t铆ch h峄 PostgreSQL cho `SearchService`, `ComprehensiveSearch` v脿 `ConflictScanWorker` ph岷 ch岷 v峄沬 connection non-superuser ch峄媢 `FORCE RLS`, x谩c nh岷璶 kh么ng x岷 ra `0/0 c岷穚` treo 300 s (`L03`) hay timeout 5 s (`L06`). B峄?test ph岷 c贸 `EVIDENCE_TEST_DATABASE_URL` (kh么ng 膽瓢峄 skip) v脿 gi峄?nguy锚n `FORCE RLS` 鈥?kh么ng d霉ng `SECURITY DEFINER` hay b岷g t岷 session 膽峄?鈥渓谩ch鈥?RLS.
4. **Ch铆nh x谩c AI & kh么ng b峄媋 ph峄?膽峄媙h:** `SynthesisService` trong ch岷?膽峄?`focused` ("Di峄卬 gi岷 AI") kh么ng bao gi峄?膽瓢峄 l岷 l岷 JSON b峄?`accepts()` t峄?ch峄慽 (`or seen.get("canonical")`) ho岷穋 gi峄?nh岷璶 膽峄媙h `"kh么ng quy 膽峄媙h..."` khi c膬n c峄?th峄眂 t岷?c贸 b岷g/s峄?li峄噓 (`L08`).
5. **Ch峄憂g d瓢啤ng t铆nh gi岷?tr锚n v膬n b岷 chu岷﹏:** Ch岷 qu茅t m芒u thu岷玭 tr锚n t岷璸 v膬n b岷 th岷璽 nh岷 qu谩n (nhi峄乽 m峄ヽ ti峄乶/th峄漣 h岷 kh谩c nhau theo t峄玭g tr瓢峄漬g h峄, ph芒n c岷 B峄欌€揢BND, c芒u gh茅p nhi峄乽 h脿nh vi) ph岷 th峄眂 s峄?gh茅p v脿 膽谩nh gi谩 c岷穚 (`candidate_pairs_evaluated > 0`) nh瓢ng kh么ng b谩o oan `contradiction`/`overlap`.

---

## B岷g 谩nh x岷?nhanh 44 l峄梚 v脿o c谩c Task

| Task | C谩c l峄梚 & h岷g m峄 x峄?l媒 |
|---|---|
| **Task 1** | `L03`, `L05`, `L06` + t峄慽 瓢u hi峄噓 n膬ng 38s DB (SQL, kh么ng 膽峄昳 h脿m RLS) |
| **Task 2** | `L01`, `L02`, `L04`, `L09`, `L10`, `L32`, `L35`, `L36`, `L38` |
| **Task 3** | `L18`, `L19`, `L33`, `L34`, `L37` |
| **Task 4** | `L07`, `L08`, `L44` |
| **Task 5** | `L11`, `L12`, `L15`, `L16`, `L23`, `L30`, `L31` |
| **Task 6** | `L13`, `L14`, `L28`, `L29` |
| **Task 7** | `L20`, `L21`, `L22`, `L24`, `L25`, `L26`, `L39`, `L40`, `L41`, `L42`, `L43` |
| **Task 8** | `L17`, `L27` + 膽峄?ch铆nh x谩c Stage 1鈥? r脿 so谩t m芒u thu岷玭 phi l末nh v峄眂 |
| **Task 9** | OpenAPI, verification suite (`scripts/verify.ps1`) & ki峄僲 th峄?c谩c m峄 ch瓢a test 膽瓢峄 |

---

### Task 1: V谩 RLS Worker R脿 so谩t m芒u thu岷玭, S峄璦 SQL `browse.py` & T峄慽 瓢u Hi峄噓 n膬ng DB (`L03`, `L05`, `L06`)

**Files:**
- Modify: `backend/app/conflicts/worker.py:246-280,657-660`
- Modify: `backend/app/documents/browse.py:162-213,379-395`
- Modify: `backend/app/storage/search.py:354-417,695`
- Modify: `backend/app/storage/search_paging.py:92-193`
- Modify: `backend/app/storage/comprehensive.py:262-323,678,820-842`
- Modify: `backend/app/config.py:31,106`
- Test: `backend/tests/test_conflict_ai_and_worker.py`, `backend/tests/test_search_postgres.py`, `backend/tests/test_conflict_quality_and_browse.py`

**Interfaces:**
- Consumes: `set_system_security_context(conn)` (`backend/app/storage/security_context.py`), `document_versions(publication_date, effective_from, valid_from)` (`0001_core.sql` + `0011_effectivity.sql`).
- Produces: `_checkpoint` 膽峄峜 膽瓢峄 `conflict_review_runs` d瓢峄沬 role non-superuser; `browse_authorized_documents` & `list_related_documents` tr岷?ng脿y t峄?`document_versions`; CTE `_BASE_SQL` pre-filter node FTS tr瓢峄沜 khi join span/page/lateral; `ComprehensiveSearch._concept_hits` g峄檖 truy v岷 v脿 b峄?膽岷縨 `missing_vectors` m峄梚 l瓢峄.

- [x] **Step 1: Vi岷縯 test t谩i hi峄噉 cho `L03`, `L05`, `L06`**
  - Trong `backend/tests/test_conflict_ai_and_worker.py`: th锚m test d峄眓g schema t岷 r峄搃 ch岷 d瓢峄沬 role `NOBYPASSRLS` + `FORCE RLS` (theo 膽煤ng m岷玼 `tests/test_security_classification.py:495-518`, d霉ng `SET LOCAL ROLE`), g峄峣 `ConflictScanWorker._checkpoint` v脿 x谩c nh岷璶 tr岷?`"ok"`/`principal` ch峄?kh么ng ph岷 `"abort"`. 膼峄搉g th峄漣 test nh谩nh `live is None` (sau khi 膽茫 set system context) ph岷 ghi `logger.error` k猫m `run_id`, kh么ng im l岷穘g.
  - Trong `backend/tests/test_conflict_quality_and_browse.py`: th锚m test ch岷 SQL th岷璽 c峄 `browse_authorized_documents` v脿 `list_related_documents` tr锚n schema th峄眂 (n啤i `documents` kh么ng c贸 `publication_date`/`effective_from`) 鈥?t峄噋 n脿y hi峄噉 **kh么ng** k岷縯 n峄慽 DB, n锚n ph岷 th锚m fixture pool t瓢啤ng t峄?`test_search_postgres.py` (skip n岷縰 thi岷縰 `EVIDENCE_TEST_DATABASE_URL`).
  - Trong `backend/tests/test_search_postgres.py`: th锚m test ki峄僲 tra `ComprehensiveSearch._concept_hits` g峄檖 truy v岷 v脿 `_BASE_SQL` l峄峜 node tr瓢峄沜 khi join `source_spans`.

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail hi峄噉 tr岷g**
  - Run: `$env:EVIDENCE_TEST_DATABASE_URL="postgresql://..."; pytest backend/tests/test_conflict_ai_and_worker.py backend/tests/test_conflict_quality_and_browse.py backend/tests/test_search_postgres.py -q`
  - Expected: Test m峄沬 FAIL v峄沬 l媒 do thi岷縰 c峄檛 tr锚n `documents` (`L05`) ho岷穋 `_checkpoint` tr岷?`"abort"` v矛 `live is None` tr瓢峄沜 khi set system context (`L03`). **Kh么ng ch岷 nh岷璶 k岷縯 qu岷?"skipped"**: n岷縰 thi岷縰 DSN th矛 膽贸 l脿 ch瓢a ch岷 test, kh么ng ph岷 b岷眓g ch峄﹏g.

- [x] **Step 3: S峄璦 `L03` trong `backend/app/conflicts/worker.py`**
  - Trong `_check_live_state_in_tx` (`worker.py:246-280`): chuy峄僴 `await set_system_security_context(conn)` l锚n **tr瓢峄沜** c芒u `SELECT *, (expires_at IS NOT NULL AND expires_at <= now()) AS expired FROM conflict_review_runs WHERE id = $1 FOR UPDATE`. Vi峄嘽 n脿y ch峄?膽煤ng v矛 `_checkpoint` (`worker.py:315-321`) 膽茫 m峄?`conn.transaction()` v脿 `set_config(..., true)` l脿 transaction-local 鈥?ph岷 gi峄?nguy锚n 膽i峄乽 ki峄噉 n脿y, kh么ng g峄峣 ngo脿i transaction.
  - **Kh么ng** b峄峜 th锚m `try/except` quanh `_execute_run`: `_run_locked_once` (`worker.py:335-368`) 膽茫 b岷痶 `TimeoutError`, `CancelledError`, `Exception` v脿 ghi `status='failed'` + `error_message`. Ch峄?b峄?sung nh谩nh `live is None` (sau khi 膽茫 set system context) ghi `logger.error("conflict run %s not visible", run_id)` 膽峄?kh么ng t谩i di峄卬 treo im l岷穘g; nh谩nh `status != 'running'`/lease mismatch v岷玭 tr岷?`"abort"` h峄 l峄?(worker kh谩c 膽茫 nh岷璶 l瓢峄).
  - Kh么ng c岷 s峄璦 frontend: `ConflictReviewPage.tsx:1150-1154` 膽茫 render `activeScan.error_message` trong `role="alert"`; ch峄?c岷 backend ghi `error_message` (膽茫 c贸 s岷祅 峄?c谩c nh谩nh `expired`/`revoked`/`failed`) v脿 kh么ng x贸a n贸 khi poll.

- [x] **Step 4: S峄璦 `L05` trong `backend/app/documents/browse.py`**
  - T岷 c岷?3 truy v岷 (`browse.py:162-213`, `:379-395`): JOIN `LATERAL` l岷 phi锚n b岷 `review_status = 'approved'`, `retired_at IS NULL`, `ORDER BY version_number DESC LIMIT 1` 鈥?theo 膽煤ng pattern `worker.py:437-447`; ch峄峮 th岷硁g `dv.publication_date, dv.effective_from`.
  - **Kh么ng** d霉ng `COALESCE(dv.effective_from, dv.valid_from)`: theo `0011_effectivity.sql:7-9`, `valid_from` l脿 m峄慶 ch峄峮 phi锚n b岷, kh么ng ph岷 ng脿y hi峄噓 l峄眂; tr峄檔 v脿o s岷?hi峄僴 th峄?sai ng脿y.
  - **Kh么ng** l岷 `management_read.py:49-53` l脿m m岷玼: 膽o岷 膽贸 l岷 b岷 m峄沬 nh岷 **b岷 k峄?* `review_status`/`retired_at`, s岷?tr岷?ng脿y c峄 b岷 nh谩p ho岷穋 b岷 膽茫 ngh峄? C农ng **kh么ng** sao ch茅p 膽i峄乽 ki峄噉 `source_provenance.verified_at IS NOT NULL` c峄 `worker.py` v脿o browse 鈥?browse hi峄噉 kh么ng y锚u c岷 provenance v脿 th锚m v脿o s岷?芒m th岷 thu h岷筽 danh s谩ch kho.
  - 膼峄昳 to脿n b峄?`d.publication_date`/`d.effective_from` sang alias `dv.*`, k峄?c岷?`ORDER BY ... publication_date DESC NULLS LAST`; gi峄?nguy锚n c芒u `count(*)` (kh么ng ch峄峮 ng脿y).

- [x] **Step 5: T峄慽 瓢u SQL cho `L06` (`search.py` + `search_paging.py` + `comprehensive.py` + `config.py`)**
  - **Trong `search.py` & `search_paging.py`:** T谩ch `_BASE_SQL` th脿nh 2 b瓢峄沜:
    1. CTE `matched_nodes`: **ch峄?膽峄峜 `document_nodes n`** l峄峜 `n.document_version_id = ANY($11::uuid[]) AND n.review_status = 'approved'` k岷縯 h峄 tr峄眂 ti岷縫 膽i峄乽 ki峄噉 FTS (`{condition}`) + `$13..$16` / `LIMIT` s啤 b峄?(t岷璶 d峄g GIN index 峄?`0006_search_index.sql`, kh么ng join `source_spans`/`source_pages`/`EFFECTIVE_STATUS_LATERAL` tr锚n c谩c node kh么ng kh峄沺).
    2. Ch峄?JOIN `documents`, `document_versions`, `source_spans`, `source_pages`, ki峄僲 tra `substring(...)` v脿 `LEFT JOIN LATERAL EFFECTIVE_STATUS_LATERAL` cho c谩c d貌ng 膽茫 qua l峄峜 峄?`matched_nodes`.
  - **Trong `comprehensive.py`:**
    - Trong `_concept_hits` (`comprehensive.py:820-842`): thay v貌ng l岷穚 g峄峣 `_exact` tu岷 t峄?t峄慽 膽a 6 l岷 b岷眓g **1 c芒u SQL duy nh岷** d霉ng `OR` c峄 c谩c expansion `phraseto_tsquery`/`plainto_tsquery`.
    - B峄?ho岷穋 kh么ng ch岷 `missing_vectors` 膽岷縨 `NOT EXISTS` n岷穘g m峄梚 l瓢峄 search (`comprehensive.py:275-277`), ch峄?l岷 c峄?s岷祅 s脿ng t峄?`embedding_indices`.
  - **Kh么ng 膽峄昳 h脿m RLS trong b瓢峄沜 n脿y; kh么ng d霉ng `SECURITY DEFINER` v脿 kh么ng d霉ng b岷g t岷 session.**
    - `app_effective_clearance` (`0021:18`) v脿 `app_document_row_readable` (`0021:54`) 膽峄乽 l脿 **plpgsql** 鈥?PostgreSQL kh么ng bao gi峄?inline h脿m plpgsql, n锚n l媒 do 鈥渃ho ph茅p inlining鈥?l脿 sai. `SECURITY DEFINER` c貌n **ch岷穘** inlining c峄 h脿m SQL v脿 m峄?th锚m b峄?m岷穞 膽岷穋 quy峄乶 (h脿m ch岷 b岷眓g quy峄乶 ch峄?s峄?h峄痷), kh么ng gi岷 chi ph铆 g峄峣 h脿m theo d貌ng.
    - B岷g t岷 s峄憂g theo **session**, `RESET ALL` kh么ng x贸a b岷g t岷, n锚n connection trong pool c贸 th峄?d霉ng l岷 t岷璸 quy峄乶 c峄 ng瓢峄漣 tr瓢峄沜. Kh么ng d霉ng `app_session_allowed_docs` ki峄僽 temp/session.
    - Ch峄?sau khi 膽o l岷 3 t峄慽 瓢u tr锚n m脿 `app_document_readable` v岷玭 l脿 膽i峄僲 n贸ng, m峄沬 xem x茅t: truy峄乶 t岷璸 `document_id` 膽茫 膽瓢峄 ph茅p b岷眓g **GUC transaction-local** (`SET LOCAL app.allowed_documents`, t峄?h岷縯 hi峄噓 l峄眂 khi commit) v脿 th锚m nh谩nh `document_id = ANY((SELECT app_allowed_documents()))` v脿o policy 鈥?v岷玭 gi峄?nguy锚n `FORCE RLS` v脿 kh么ng 膽峄昳 ng峄?ngh末a v峄沬 truy v岷 ngo脿i transaction.
  - **Trong `config.py`:** 膼i峄乽 ch峄塶h `search_statement_timeout_ms` m岷穋 膽峄媙h t峄?`5000` l锚n `15000` (`config.py:31,106`). Ghi r玫 ng峄?ngh末a khi test: `SearchService` d霉ng gi谩 tr峄?n脿y l脿m **t峄昻g ng芒n s谩ch** c岷?l瓢峄 (`search.py:695`), `ComprehensiveSearch` d霉ng 4脳 (`comprehensive.py:678`), `AuthorizedSearch` d霉ng l脿m `statement_timeout` + 1 s; `EVIDENCE_QUERY_TIMEOUT_SECONDS` v岷玭 l脿 tr岷 ngo脿i 45 s. Ph岷 膽o l岷 theo t峄玭g d峄媍h v峄? kh么ng suy t峄?m峄檛 truy v岷 膽啤n l岷?

- [x] **Step 6: Ki峄僲 ch峄﹏g `L03`, `L05`, `L06`**
  - Run: `$env:EVIDENCE_TEST_DATABASE_URL="postgresql://..."; pytest backend/tests/test_conflict_ai_and_worker.py backend/tests/test_conflict_quality_and_browse.py backend/tests/test_search_postgres.py backend/tests/test_authorized_search.py -q`
  - Ch岷 l岷 **c霉ng b峄?test** d瓢峄沬 role `NOBYPASSRLS` (`SET LOCAL ROLE`, m岷玼 `test_security_classification.py:495-518`) 鈥?kh么ng d霉ng t脿i kho岷 DB 膽岷穋 quy峄乶 c峄 fixture.
  - Expected: PASS to脿n b峄? **kh么ng c贸 test PostgreSQL n脿o b峄?skip**, th峄漣 gian truy v岷 kh么ng ch岷 `statement_timeout`; ghi l岷 s峄?膽o tr瓢峄沜/sau cho `_DF_SQL`, `missing_vectors`, `_concept_hits` v脿 `_BASE_SQL`.

---

### Task 2: Kh岷痗 ph峄 Ph芒n quy峄乶 User & Danh m峄, B岷 to脿n T脿i kho岷 Qu岷 tr峄?& Kh么i ph峄 M峄乵 (`L01`, `L02`, `L04`, `L09`, `L10`, `L32`, `L35`, `L36`, `L38`)

**Files:**
- Create: `backend/app/migrations/0023_admin_safeguards.sql`
- Create: `backend/app/migrations/0023_admin_safeguards.down.sql`
- Modify: `backend/app/admin_services.py:59,116-145,320-465`
- Modify: `backend/app/api/v1/admin.py:159-177,620-690`
- Modify: `backend/app/auth_acl/service.py:16-17,85-105`
- Modify: `backend/app/api/v1/errors.py:130-150`
- Modify: `scripts/seed_local_runtime.py:39-55`
- Modify: `frontend/src/api/client.ts` & `frontend/src/types.ts` (API lock user ri锚ng, restore category, tr岷?`category_ids` & `all_categories` c峄 user)
- Modify: `frontend/src/pages/AdminPortal.tsx:440-560,970-1380`
- Test: `backend/tests/test_auth_and_admin_portal.py`, `backend/tests/test_session_boundaries.py`, `frontend/src/pages/AdminPortal.test.tsx`

**Interfaces:**
- Produces:
  - `PATCH /api/v1/admin/users/{user_id}/lock` (`{ "disabled": bool, "reason": str | None }`) ch峄?c岷璸 nh岷璽 tr岷g th谩i kh贸a v脿 thu h峄搃 session, gi峄?nguy锚n roles/categories/clearance; ghi `lock_kind='admin_locked'` khi kh贸a.
  - `POST /api/v1/admin/categories/{category_id}/restore` kh么i ph峄 danh m峄 膽茫 x贸a m峄乵 c霉ng to脿n b峄?`category_acl` c貌n gi峄?l岷.
  - M茫 l峄梚: `CANNOT_DISABLE_SELF` (409), `LAST_SYS_ADMIN_REQUIRED` (409), `CANNOT_SELF_ELEVATE` (403), `CATEGORY_IN_USE` (409), `ACCOUNT_ADMINISTRATIVELY_LOCKED` (403), `ACCOUNT_LOCKED` (429 k猫m `details: { locked_until, retry_after_seconds }` + header `Retry-After`).
- Ghi ch煤 thi岷縯 k岷?`lock_kind`: UI hi峄噉 c贸 **hai** thao t谩c kh谩c ngh末a nh瓢ng c霉ng ghi `disabled_at` 鈥?鈥淜h贸a鈥?(`handleToggleUserLock`) v脿 鈥淰么 hi峄噓 h贸a鈥?(`delete_user`). C岷 c峄檛 `users.lock_kind TEXT NOT NULL DEFAULT 'disabled'` v峄沬 `CHECK (lock_kind IN ('admin_locked','disabled'))` 膽峄?膽膬ng nh岷璸 ph芒n bi峄噒 膽瓢峄 鈥溎慳ng b峄?kh贸a鈥?v峄沬 鈥溎懨?b峄?v么 hi峄噓 h贸a鈥? Kh么ng d霉ng `locked_until` cho kh贸a qu岷 tr峄?v矛 tr瓢峄漬g 膽贸 thu峄檆 kh贸a do sai m岷璽 kh岷﹗.

- [x] **Step 1: Vi岷縯 unit/integration tests cho nh贸m ph芒n quy峄乶 & danh m峄**
  - Trong `backend/tests/test_auth_and_admin_portal.py`:
    - Test `L01`: `create_or_update_user` t峄?ch峄慽 khi `user_id == actor_id and disabled`; t峄?ch峄慽 kh贸a/g峄?`SYS_ADMIN` c峄 `SYS_ADMIN` ho岷 膽峄檔g cu峄慽 c霉ng; `delete_user` c农ng t峄?ch峄慽 `SYS_ADMIN` cu峄慽 c霉ng.
    - Test `L02`: endpoint `lock` gi峄?nguy锚n `all_categories=False` v脿 `category_ids`; upsert user l瓢u **膽煤ng c岷?* `all_categories` **v脿** `category_ids` (hi峄噉 `AdminPortal.tsx:494` g峄璱 c峄﹏g `category_ids: []`).
    - Test `L04`: `delete_category` ch岷穘 khi c貌n v膬n b岷 (`CATEGORY_IN_USE`), kh么ng x贸a `category_acl` khi x贸a danh m峄 r峄梟g, cho ph茅p kh么i ph峄 ho岷穋 t谩i s峄?d峄g m茫 `code` 膽茫 x贸a m峄乵.
    - Test `L09`: ch岷穘 `SYS_ADMIN` t峄?th锚m role `USER` ho岷穋 n芒ng `clearance_rank`/`all_categories` cho ch铆nh `actor_id`; m峄峣 thay 膽峄昳 role/category thu h峄搃 session ngay.
    - Test `L35`, `L36`: 鈥淜h贸a鈥?ghi `lock_kind='admin_locked'` v脿 膽膬ng nh岷璸 tr岷?`ACCOUNT_ADMINISTRATIVELY_LOCKED`; 鈥淰么 hi峄噓 h贸a鈥?gi峄?`lock_kind='disabled'` v脿 tr岷?`ACCOUNT_DISABLED`; `ACCOUNT_LOCKED` tr岷?v峄?`locked_until`, `retry_after_seconds` v脿 header `Retry-After`.
  - Trong `frontend/src/pages/AdminPortal.test.tsx`:
    - Test `L01` + `L02` + `L10`: form User hi峄僴 th峄?& l瓢u 膽煤ng `uAllCategories`/`uCategoryIds`, **payload kh么ng 膽瓢峄 c贸 `category_ids: []` c峄?膽峄媙h**, reset s岷h role v峄?`["USER"]` sau khi s峄璦 `admin`, disable t峄?kh贸a b岷 th芒n, n煤t Kh贸a/M峄?kh贸a g峄峣 endpoint lock.
    - Test `L38`: 膽峄昳 t锚n danh m峄 gi峄?d岷 highlight d貌ng v峄玜 s峄璦 v脿 x谩c nh岷璶 x贸a ghi r玫 t锚n + s峄?v膬n b岷.

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_auth_and_admin_portal.py backend/tests/test_session_boundaries.py -q` v脿 `pnpm --dir frontend test -- AdminPortal.test.tsx`
  - Expected: C谩c test m峄沬 FAIL.

- [x] **Step 3: C岷璸 nh岷璽 migration `0023_admin_safeguards` + `admin_services.py` + `auth_acl/service.py` + `errors.py` + `seed_local_runtime.py`**
  - **Migration `0023_admin_safeguards.sql` (vi岷縯 idempotent, ch岷 l岷 膽瓢峄):**
    - `ALTER TABLE categories DROP CONSTRAINT IF EXISTS categories_code_key;` r峄搃 `CREATE UNIQUE INDEX IF NOT EXISTS categories_code_active_uidx ON categories (code) WHERE deleted_at IS NULL;`. T锚n `categories_code_key` l脿 t锚n chu岷﹏ c峄 UNIQUE inline 峄?`0001_core.sql:34`; v岷玭 d霉ng `IF EXISTS` 膽峄?an to脿n khi DB 膽铆ch 膽茫 b峄?ch峄塶h tay.
    - `ALTER TABLE users ADD COLUMN IF NOT EXISTS lock_kind TEXT;` r峄搃 chu岷﹏ h贸a 膽峄?ch岷 l岷 膽瓢峄 c岷?khi c峄檛 膽茫 t峄搉 t岷 thi岷縰 r脿ng bu峄檆: `UPDATE users SET lock_kind = 'disabled' WHERE lock_kind IS NULL;`, `ALTER TABLE users ALTER COLUMN lock_kind SET DEFAULT 'disabled';`, `ALTER TABLE users ALTER COLUMN lock_kind SET NOT NULL;`, sau 膽贸 th锚m CHECK b岷眓g kh峄慽 `DO $$ ... IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'users_lock_kind_check') THEN ALTER TABLE users ADD CONSTRAINT users_lock_kind_check CHECK (lock_kind IN ('admin_locked','disabled')); END IF; END $$;` (PostgreSQL kh么ng c贸 `ADD CONSTRAINT IF NOT EXISTS`).
    - Backfill: m岷穋 膽峄媙h `'disabled'` cho m峄峣 user hi峄噉 c贸. Kh么ng th峄?ph芒n lo岷 l岷 c谩c user 膽茫 b峄?鈥淜h贸a鈥?tr瓢峄沜 b岷 s峄璦 鈥?ghi r玫 trong ghi ch煤 migration.
    - `.down.sql`: `DROP INDEX IF EXISTS categories_code_active_uidx;` r峄搃 ch峄?`ALTER TABLE categories ADD CONSTRAINT categories_code_key UNIQUE (code);` khi kh么ng c貌n m茫 tr霉ng 鈥?d霉ng kh峄慽 `DO` ki峄僲 tra `count(*) > count(DISTINCT code)` v脿 b峄?qua k猫m `RAISE NOTICE` thay v矛 l脿m h峄弉g rollback; `ALTER TABLE users DROP COLUMN IF EXISTS lock_kind;`.
  - **`admin_services.py`:**
    - `create_or_update_user`: ch岷穘 t峄?kh贸a (`user_id == actor_id and disabled`), ch岷穘 b峄?kh贸a `SYS_ADMIN` cu峄慽 c霉ng, ch岷穘 `user_id == actor_id` t峄?th锚m role (`USER`, v.v.), n芒ng `clearance_rank` ho岷穋 t峄?b岷璽 `all_categories`. Khi `disabled=True` t峄?form, ghi `lock_kind='admin_locked'`. Thu h峄搃 `auth_sessions` khi b岷 k峄?`roles`, `all_categories`, `category_ids`, `clearance_rank`, `disabled` ho岷穋 m岷璽 kh岷﹗ thay 膽峄昳 (hi峄噉 ch峄?thu h峄搃 khi `disabled`/膽峄昳 m岷璽 kh岷﹗/h岷?quy峄乶).
    - Th锚m `set_user_lock_state` cho `PATCH /admin/users/{id}/lock`: ch峄?膽峄g `disabled_at` + `lock_kind` (`'admin_locked'` khi kh贸a, `'disabled'` khi m峄? v脿 session, tuy峄噒 膽峄慽 kh么ng g峄峣 l岷 `create_or_update_user` v峄沬 `all_categories`/`category_ids`.
    - `delete_user`: 膽岷穞 `lock_kind='disabled'` (V么 hi峄噓 h贸a) c霉ng `disabled_at`, th锚m ch岷穘 `SYS_ADMIN` cu峄慽 c霉ng.
    - `delete_category`: ki峄僲 tra `SELECT count(*) FROM document_categories WHERE category_id = $1` -> n岷縰 `> 0` raise `AdminServiceError("CATEGORY_IN_USE", 409)`; **b峄?`DELETE FROM category_acl`** 膽峄?b岷 to脿n quy峄乶 khi kh么i ph峄; th锚m `restore_category(pool, category_id=..., actor_id=...)` 鈥?n岷縰 膽茫 c贸 danh m峄 膽ang ho岷 膽峄檔g c霉ng `code` th矛 tr岷?`409 CATEGORY_CODE_CONFLICT`.
  - **`auth_acl/service.py` & `errors.py`:**
    - L瓢u v脿 tr岷?`details={"locked_until": ..., "retry_after_seconds": ...}` khi kh贸a 5 l岷 sai (`429 ACCOUNT_LOCKED`, g岷痭 `Retry-After` trong `api/v1/auth.py`).
    - Tr岷?`ACCOUNT_ADMINISTRATIVELY_LOCKED` (403, th么ng b谩o 鈥淭脿i kho岷 膽ang b峄?kh贸a b峄焛 qu岷 tr峄?vi锚n.鈥? khi `disabled_at IS NOT NULL AND lock_kind = 'admin_locked'`; gi峄?`ACCOUNT_DISABLED` (鈥淭脿i kho岷 膽茫 b峄?v么 hi峄噓 h贸a.鈥? cho `lock_kind = 'disabled'`.
  - **`seed_local_runtime.py` (`L32`):** Ch峄?t岷 `PUBLIC_PDF_TEST` khi ch岷 flag/env test ri锚ng (`--seed-sample-category` / test), ho岷穋 m岷穋 膽峄媙h kh么ng c岷 v脿o danh m峄 hi峄僴 th峄?user cu峄慽 峄?m么i tr瓢峄漬g v岷璶 h脿nh. K猫m ghi ch煤: b岷 s峄璦 n脿y **kh么ng** d峄峮 danh m峄 膽茫 t峄搉 t岷 tr锚n DB c农 鈥?vi峄嘽 d峄峮 thu峄檆 Task 9.

- [x] **Step 4: C岷璸 nh岷璽 `AdminPortal.tsx` & API client (`L01`, `L02`, `L09`, `L10`, `L38`)**
  - Th锚m state `uAllCategories` (`false` m岷穋 膽峄媙h) & `uCategoryIds` (`string[]`) k猫m fieldset checkbox danh m峄 tra c峄﹗ v脿 checkbox `"Truy c岷璸 t岷 c岷?danh m峄"` trong form User; khi b岷 "S峄璦" user n岷 膽岷 膽峄?t峄?`u.all_categories` & `u.category_ids`.
  - Trong `handleUpsertUser` (`AdminPortal.tsx:489-502`): thay `category_ids: []` (d貌ng 494) b岷眓g `category_ids: uCategoryIds`, v脿 `all_categories: uAllCategories` (b峄?hardcode `true` d貌ng 499). 膼芒y l脿 **hai v岷?膽峄檆 l岷璸** c峄 `L02`; s峄璦 m峄檛 v岷?v岷玭 m岷 danh m峄.
  - S峄璦 `handleToggleUserLock` g峄峣 `PATCH /api/v1/admin/users/{id}/lock` thay v矛 g峄璱 `upsertAdminUser` hardcode `all_categories: true` (`AdminPortal.tsx:534`).
  - Th锚m helper `resetUserForm()` g峄峣 sau `handleUpsertUser` v脿 n煤t `"Th锚m t脿i kho岷 m峄沬"` (`uRoles = ["USER"]`, `uReviewCats = []`, `uCategoryIds = []`, `uAllCategories = false`, `uMustChange = true`).
  - Disable checkbox `Kh贸a t脿i kho岷` v脿 c岷h b谩o kh么ng cho t峄?n芒ng `USER` / `all_categories` khi `editingSelf`.
  - Hi峄僴 th峄?tr岷g th谩i t脿i kho岷 theo `lock_kind`: 鈥溎恆ng ho岷 膽峄檔g鈥?/ 鈥溎恆ng b峄?kh贸a鈥?/ 鈥溎惷?v么 hi峄噓 h贸a鈥?(`L35`), kh么ng g峄檖 chung th脿nh 鈥溎惷?kh贸a鈥?
  - 峄?tab Danh m峄: l瓢u `lastEditedCategoryId` highlight 4 gi芒y + `scrollIntoView` tr谩nh nh岷 h脿ng b岷 nh岷 (`L38`), m峄?modal/confirm n锚u r玫 t锚n + m茫 + `cat.document_count` v脿 n煤t kh么i ph峄 danh m峄 膽茫 x贸a m峄乵.

- [x] **Step 5: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_auth_and_admin_portal.py backend/tests/test_session_boundaries.py -q` v脿 `pnpm --dir frontend test -- AdminPortal.test.tsx`
  - Expected: PASS.

---

### Task 3: Qu岷 l媒 Phi锚n 膼膬ng nh岷璸, X峄?l媒 401 To脿n c峄 & UX 膼岷 trang (`L18`, `L19`, `L33`, `L34`, `L37`)

**Files:**
- Modify: `frontend/src/api/client.ts:142-177`
- Modify: `frontend/src/App.tsx:87-170,545-670`
- Modify: `frontend/src/components/LoginPanel.tsx:30-115`
- Modify: `frontend/src/pages/AdminPortal.tsx:172-186,1387-1417`
- Test: `frontend/src/App.test.tsx`, `frontend/src/api/client.test.ts`, `frontend/src/pages/AdminPortal.test.tsx`

**Interfaces:**
- Produces: `registerUnauthorizedHandler(handler: (code?: string) => void)` trong `client.ts`; `sessionStorage` key `evidence_access_token` k岷縯 h峄 bootstrap qua `getMe(token)` trong `App.tsx`; prop `onPendingPasswordChange?: (username?: string) => void` 峄?`LoginPanel.tsx`.

- [x] **Step 1: Vi岷縯 tests Frontend cho `L18`, `L19`, `L33`, `L34`, `L37`**
  - Trong `client.test.ts` & `App.test.tsx`:
    - Gi岷?l岷璸 API tr岷?`401 AUTH_REQUIRED` khi 膽ang m峄?Search/Chat v峄沬 d峄?li峄噓 m岷璽 鈫?x谩c minh `session` b峄?x贸a, `sessionEpoch` t膬ng l脿m unmount DOM ch峄゛ k岷縯 qu岷?c农, quay v峄?form 膽膬ng nh岷璸 k猫m th么ng b谩o h岷縯 phi锚n (`L18`).
    - Gi岷?l岷璸 mount l岷 `App` khi `sessionStorage` c贸 token h峄 l峄?v脿 `/api/v1/auth/me` tr岷?user 鈫?phi锚n 膽瓢峄 gi峄?nguy锚n kh么ng b岷痶 膽膬ng nh岷璸 l岷 (`L19`).
    - Khi `LoginPanel` 膽ang 峄?b瓢峄沜 膽峄昳 m岷璽 kh岷﹗ b岷痶 bu峄檆, header kh么ng hi峄噉 n煤t `"膼膬ng nh岷璸"` (`L33`).
    - N煤t chuy峄僴 giao di峄噉 c贸 nh茫n text/tooltip r玫 r脿ng (`L34`), v脿 th么ng b谩o `statusMsg`/`errorMsg` kh么ng t峄搉 t岷 sang thao t谩c k岷?ti岷縫 tr锚n **c霉ng tab** (kh么ng ch峄?khi 膽峄昳 tab), theo `L37`.

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pnpm --dir frontend test -- App.test.tsx client.test.ts AdminPortal.test.tsx`
  - Expected: C谩c test m峄沬 FAIL.

- [x] **Step 3: Implement**
  - Trong `client.ts`: th锚m hook `onUnauthorized`; khi `response.status === 401` 峄?m峄峣 route tr峄?`/api/v1/auth/login`, g峄峣 `onUnauthorized(body.code)`.
  - Trong `App.tsx`: l瓢u/膽峄峜 `accessToken` trong `sessionStorage` (ho岷穋 n芒ng c岷 sang HttpOnly cookie n岷縰 b岷璽), l煤c mount g峄峣 `getMe` kh么i ph峄 `session` (n岷縰 `must_change_password` b岷璽 modal 膽峄昳 m岷璽 kh岷﹗); g岷痭 `key={sessionEpoch}` l锚n container nghi峄噋 v峄?膽峄?401/logout d峄峮 s岷h state & DOM. Hi峄僴 th峄?tr岷g th谩i `pendingAuthUser` tr锚n header khi `LoginPanel` 膽ang 峄?m脿n h矛nh 膽峄昳 m岷璽 kh岷﹗ l岷 膽岷 (`L33`), th锚m nh茫n ch峄?g峄峮 c岷h icon `THEME_OPTIONS` (`L34`).
  - Trong `AdminPortal.tsx` (`L37`): x贸a `statusMsg`/`errorMsg` 峄?**膽岷 m峄梚 thao t谩c**, kh么ng ch峄?khi 膽峄昳 tab. C谩ch g峄峮 nh岷: 膽岷穞 `setStatusMsg(undefined); setErrorMsg(undefined);` ngay trong `runMutation` (`AdminPortal.tsx:567`) 膽峄?m峄峣 mutation d霉ng chung 膽峄乽 s岷h th么ng b谩o c农; gi峄?th锚m ph岷 x贸a trong `setTab` (`:172`) v脿 khi 膽峄昳 `aiSubTab` (`:228`). Th么ng b谩o th脿nh c么ng n锚n t峄?岷﹏ sau v脿i gi芒y, kh么ng d霉ng chung m峄檛 state t峄搉 t岷 v末nh vi峄卬.

- [x] **Step 4: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pnpm --dir frontend test -- App.test.tsx client.test.ts AdminPortal.test.tsx`
  - Expected: PASS.

---

### Task 4: Kh岷痗 ph峄 Timeout AI tr锚n CPU, T谩ch Cooldown & 膼峄?trung th峄眂 c峄 "Di峄卬 gi岷 AI" (`L07`, `L08`, `L44`)

**Files:**
- Modify: `backend/app/model_registry/adapters/openai_compatible.py:262-267`
- Modify: `backend/app/model_registry/stages.py:45-55`
- Modify: `backend/app/model_registry/runtime.py:124-165,403-447,700-775`
- Modify: `backend/app/comparison/summarize.py:33,195-225`
- Modify: `backend/app/synthesis/service.py:314-367`
- Modify: `backend/app/synthesis/focused.py:39-100,190-219,363-372`
- Modify: `backend/app/synthesis/checks.py:278-349`
- Modify: `frontend/src/api/client.ts:110-131`
- Modify: `frontend/src/components/ai/ModelProfilesPanel.tsx:58-63`
- Modify: `docs/ai-model-recommendations.md:24` (膽ang ghi 鈥渢峄慽 膽a 30鈥?cho `EVIDENCE_AI_TIMEOUT_SECONDS`)
- Test: `backend/tests/test_ai_runtime.py`, `backend/tests/test_comparison_engine.py`, `backend/tests/test_ai_interpretation.py`, `backend/tests/test_synthesis_checks.py`, `frontend/src/api/client.test.ts`, `frontend/src/components/ai/ModelProfilesPanel.test.tsx`

**Interfaces:**
- Consumes: `check_point`, `verify_claim`.
- Produces: tr岷 timeout `120s` cho stage sinh/t贸m t岷痶 CPU (`stages.py` + `EndpointPolicy` + `EVIDENCE_AI_TIMEOUT_SECONDS`); `GenerationOutcome` mang th锚m `error_code` (`"ai_timeout"` / `"ai_unavailable"`); `TimeoutError`/`ReadTimeout` **kh么ng** c貌n b峄?coi l脿 `unreachable` v脿 **kh么ng** k铆ch ho岷 cooldown 60 s; `verify_claim` 膽峄慽 chi岷縰 ph峄?膽峄媙h theo c芒u ngu峄搉 g岷 nh岷 (`_closest_sentence`) thay v矛 ch峄?ki峄僲 to脿n 膽o岷; `_cut` b岷 to脿n ranh gi峄沬 d貌ng/b岷g khi c岷痶 ng峄?c岷h d脿i.

- [x] **Step 1: Vi岷縯 tests t谩i hi峄噉 cho `L07`, `L08`, `L44`**
  - Trong `test_ai_runtime.py` & `test_comparison_engine.py`:
    - Test `StagePolicy(timeout_seconds=120)` h峄 l峄?v脿 `EndpointPolicy(timeout_seconds=120)`/`EVIDENCE_AI_TIMEOUT_SECONDS=120` h峄 l峄?(hi峄噉 cap c峄﹏g 30 峄?c岷?`stages.py:49-53` v脿 `runtime.py:134-154`).
    - Test adapter: `httpx.ConnectError`/`ConnectTimeout` 鈫?`AdapterError.unreachable is True`; `httpx.ReadTimeout`/`WriteTimeout` v脿 `asyncio` `TimeoutError` 鈫?`AdapterError.unreachable is False` (`L07`).
    - Test runtime: l峄梚 `ReadTimeout` tr锚n `summarize` **kh么ng** g峄峣 `_start_cooldown`, v脿 stage `expand`/`chat` d霉ng c霉ng profile v岷玭 ch岷 ngay sau 膽贸; `GenerationOutcome.error_code == "ai_timeout"` (`L07`).
  - Trong `test_ai_interpretation.py` & `test_synthesis_checks.py`:
    - Test `L08`: khi model tr岷?c芒u kh岷硁g 膽峄媙h ph峄?膽峄媙h quy 膽峄媙h (*"kh么ng quy 膽峄媙h c峄?th峄?m峄ヽ l瓢啤ng t峄慽 thi峄僽 th谩ng"*) trong khi 膽o岷 tr铆ch c贸 ch峄゛ b岷g/m峄ヽ l瓢啤ng ho岷穋 `accepts()` tr岷?`False`, `SynthesisService._interpret_batch` **kh么ng** 膽瓢峄 fallback `seen["canonical"]` **v脿 kh么ng** fallback `retry_seen.get("canonical")` 峄?l瓢峄 s峄璦 l峄梚; `verify_claim` ph岷 lo岷 b峄?thay v矛 gi峄?l岷 峄?tr岷g th谩i `needs_review`.
  - Trong `ModelProfilesPanel.test.tsx`: ki峄僲 tra n煤t c贸 nh茫n `"Ki峄僲 tra k岷縯 n峄慽"` (`L44`).

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_ai_runtime.py backend/tests/test_comparison_engine.py backend/tests/test_ai_interpretation.py backend/tests/test_synthesis_checks.py -q` v脿 `pnpm --dir frontend test -- client.test.ts ModelProfilesPanel.test.tsx`
  - Expected: C谩c test m峄沬 FAIL.

- [x] **Step 3: Implement s峄璦 `L07`, `L08`, `L44`**
  - **`adapters/openai_compatible.py:262-267` (b岷痶 bu峄檆 s峄璦 鈥?plan c农 b峄?s贸t):** t谩ch timeout kh峄廼 l峄梚 k岷縯 n峄慽 ngay t岷 adapter:
    - `except AdapterError: raise` gi峄?nguy锚n.
    - `except (httpx.ConnectError, httpx.ConnectTimeout) as exc:` 鈫?`AdapterError("MODEL_REQUEST_FAILED", unreachable=True)`.
    - `except (httpx.TimeoutException, TimeoutError) as exc:` 鈫?`AdapterError("MODEL_REQUEST_TIMEOUT")` **kh么ng** 膽岷穞 `unreachable` (膽芒y l脿 `ReadTimeout`, `WriteTimeout`, `PoolTimeout`, `asyncio.timeout`).
    - `except httpx.HTTPError as exc:` 鈫?`MODEL_REQUEST_FAILED` kh么ng unreachable.
  - **`runtime.py:752-760`:** b峄?suy lu岷璶 t峄?ki峄僽 exception; ch峄?d霉ng c峄?c峄 adapter: `unreachable = isinstance(exc, AdapterError) and exc.unreachable`. Ch峄?`unreachable` m峄沬 g峄峣 `_start_cooldown(profile)`; timeout ghi `outcome = "timeout"` (c峄檛 `ai_usage_events.outcome` l脿 TEXT, kh么ng c岷 migration) v脿 gi峄?profile cho stage kh谩c. Ghi log ph芒n bi峄噒 `timeout` v峄沬 `unreachable`.
  - **`runtime.py:403-447`:** th锚m `error_code: str | None = None` v脿o `GenerationOutcome` v脿 tr岷g th谩i `_CallState` (`:442-447`) 膽峄?mang l媒 do ra ngo脿i; `_send` 膽岷穞 `"ai_timeout"` khi timeout v脿 `"ai_unavailable"` khi unreachable/kh么ng c贸 profile. **Kh么ng** d霉ng `outcome.timed_out` 鈥?`GenerationOutcome` hi峄噉 ch峄?c贸 `content`.
  - **`stages.py:49-53` & `runtime.py:124-165`:** n芒ng tr岷 `30.0` 鈫?`120.0` 峄?**c岷?ba** ch峄? `StagePolicy.__post_init__`, `EndpointPolicy.__post_init__`, v脿 `EndpointPolicy.from_env` (`EVIDENCE_AI_TIMEOUT_SECONDS`, m岷穋 膽峄媙h 30 鈫?120). Ghi r玫 `runtime.py:707-710` l岷 `min(stage_policy.timeout_seconds, policy.timeout_seconds)` 鈥?n岷縰 ch峄?n芒ng stage m脿 gi峄?policy 30 th矛 v岷玭 timeout 峄?30. Gi峄?tr岷 `ocr` ri锚ng nh瓢 hi峄噉 t岷.
  - **`comparison/summarize.py:33`:** 膽岷穞 `_AI_TIMEOUT_SECONDS = 125.0` 鈥?**guard ngo脿i** cao h啤n ng芒n s谩ch stage 120 s 膽峄?timeout c峄 runtime k峄媝 tr岷?l媒 do s岷h, 膽峄搉g th峄漣 ch岷穘 tr瓢峄漬g h峄 x岷 nh岷 `max_attempts = 2 脳 120 s = 240 s` (guard 125 s b岷 膽岷 t峄昻g th峄漣 gian AI kh么ng v瓢峄 ng芒n s谩ch client). Trong `_ai_summary` (`:195-225`) 膽峄峜 `outcome.error_code` thay v矛 ch峄?`outcome.content is None`: `"ai_timeout"` 鈫?`_fallback(base, "ai_timeout")` v峄沬 c芒u 鈥淢odel AI x峄?l媒 qu谩 th峄漣 gian cho ph茅p; 膽茫 chuy峄僴 sang t贸m t岷痶 x谩c 膽峄媙h.鈥? `"ai_unavailable"` 鈫?`ai_unavailable`. 膼峄搉g th峄漣 thu g峄峮 payload khi diff qu谩 l峄沶 (瓢u ti锚n `high`/`medium`, `amounts_changed`/`deadlines_changed`).
  - **`frontend/src/api/client.ts:110-131`:** n芒ng timeout `/api/v1/compare/summarize` t峄?90 s l锚n 200 s. L媒 do: t峄昻g x岷 nh岷 ph铆a server = so s谩nh l岷 (statement timeout 60 s, `comparison/service.py:36`) + model (125 s) + audit; 150 s kh么ng 膽峄? Ghi comment n锚u r玫 chu峄梚 `stage 120 鈫?summarize guard 125 鈫?client 200`; gi峄?`/search/comprehensive` 60 s v脿 c谩c m峄ヽ kh谩c.
  - **`synthesis/service.py`, `focused.py`, `checks.py` (`L08`):**
    - T岷 `service.py:333`: b峄?fallback `or seen.get("canonical")`; n岷縰 `outcome.content is None` (k峄?c岷?do `accepts()` t峄?ch峄慽), **kh么ng** 膽瓢a n峄檌 dung ch瓢a ki峄僲 ch峄﹏g v脿o `state.points`/`state.lead` m脿 gi峄?th么ng b谩o s岷h 峄?`focused.py:450-454`.
    - Trong `checks.py`: b峄?l峄?thu峄檆 danh s谩ch c峄 t峄?ph峄?膽峄媙h c峄?膽峄媙h; trong `verify_claim`, khi nh岷璶 膽峄媙h ch峄゛ d岷 hi峄噓 ph峄?膽峄媙h (`_NEGATION`) th矛 膽峄慽 chi岷縰 tr峄眂 ti岷縫 tr锚n c芒u ngu峄搉 g岷 nh岷 (`_closest_sentence`) thay v矛 ch峄?ki峄僲 tra xem t峄?`"kh么ng"` c贸 xu岷 hi峄噉 b岷 k峄?膽芒u trong c岷?膽o岷 d脿i `900` k媒 t峄?鈥?n岷縰 c芒u ngu峄搉 g岷 nh岷 kh么ng mang ngh末a ph峄?膽峄媙h t瓢啤ng 峄﹏g (ch峄?n锚u quy 膽峄媙h/s峄?li峄噓 d瓢啤ng t铆nh) th矛 **lo岷 b峄?ho脿n to脿n** (`keep=False`, l媒 do `NEGATION_REVERSED`).
    - Trong `focused.py`: kh么ng b峄?sung aspect theo ch峄?膽峄?c峄?th峄?(gi峄?c啤 ch岷?tra c峄﹗ to脿n v膬n `fits = True` khi c芒u h峄廼 kh么ng r啤i v脿o aspect th峄?t峄/th岷﹎ quy峄乶/th峄漣 h岷/x峄?ph岷); s岷痯 x岷縫 瓢u ti锚n c谩c clause c贸 膽i峄僲 kh峄沺 t峄?kh贸a/ng峄?ngh末a cao nh岷 v脿 trong `_cut` c岷痶 theo ranh gi峄沬 d貌ng/b岷g 膽岷 膽峄?膽峄?kh么ng l脿m 膽峄﹖ b岷g s峄?li峄噓 ho岷穋 膽i峄乽 kho岷 d脿i.
  - **`ModelProfilesPanel.tsx` (`L44`):** 膼峄昳 `"Ki峄僲 tra"` t岷 d貌ng 61 th脿nh `"Ki峄僲 tra k岷縯 n峄慽"`.

- [x] **Step 4: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_ai_runtime.py backend/tests/test_comparison_engine.py backend/tests/test_ai_interpretation.py backend/tests/test_synthesis_checks.py -q` v脿 `pnpm --dir frontend test -- client.test.ts ModelProfilesPanel.test.tsx`
  - Expected: PASS.

---

### Task 5: 膼峄?ch铆nh x谩c T矛m ki岷縨, Truy v岷 S峄?hi峄噓 `QH15`, H峄廼 膽谩p & Hi峄僴 th峄?膼峄?m岷璽 (`L11`, `L12`, `L15`, `L16`, `L23`, `L30`, `L31`)

**Files:**
- Modify: `backend/app/storage/relevance.py:173-246,359-390,505-525`
- Modify: `backend/app/storage/comprehensive.py:175-193,262-289,389-439`
- Modify: `backend/app/api/v1/comprehensive.py:30-55,89-101`
- Modify: `backend/app/vietnamese_nlp/legal_citation_parser.py:20-28` (ch峄?`_DOCUMENT_RE`)
- Modify: `backend/app/storage/authorized_search.py:151-162` (h脿m `query_document_number_key` v脿 regex `bare` 峄?`:159-161`)
- Modify: `backend/app/workflow/chat_answer.py:33,444-524`
- Modify: `backend/app/effectivity/extract.py:18-24` (b岷g `TYPE_WORDS`)
- Modify: `frontend/src/components/DocumentBrowser.tsx:128-220`
- Modify: `frontend/src/components/documentDisplay.ts:52-64,169-206`
- Modify: `frontend/src/components/AiAnswerView.tsx:72-95`
- Modify: `frontend/src/pages/AdminPortal.tsx:102-110`
- Modify: `frontend/src/pages/SearchPage.tsx:49-80,364-455`
- Test: `backend/tests/test_relevance.py`, `backend/tests/test_search_parser.py`, `backend/tests/test_authorized_search.py`, `backend/tests/test_legal_citation_parser.py`, `backend/tests/test_chat_answer.py`, `frontend/src/components/AiAnswerView.test.tsx`, `frontend/src/pages/SearchPage.test.tsx`

**Interfaces:**
- Produces: `ComprehensiveSearchRequest` h峄?tr峄?`publication_date_from: date | None = None`, `publication_date_to: date | None = None`; `doc_type` h峄?tr峄?`"official_letter"` ("C么ng v膬n"); `query_document_number_key("47/2024/QH15") == "47/2024/qh15"`.

- [x] **Step 1: Vi岷縯 tests t谩i hi峄噉 cho `L11`, `L12`, `L15`, `L16`, `L23`, `L30`, `L31`**
  - `test_relevance.py`:
    - Test `L12`: c芒u h峄廼 ch峄゛ thu岷璽 ng峄?c贸 `df = 0` trong t岷璸 膽瓢峄 膽峄峜 (c芒u h峄廼 ngo脿i kho *"b膬ng t岷 膽瓢峄漬g s岷痶"* ho岷穋 thu岷璽 ng峄?thu峄檆 t脿i li峄噓 M岷璽 v峄沬 user rank 0) **kh么ng** b峄?x贸a kh峄廼 `WordPlan` (`weight > 0`), do 膽贸 v膬n b岷 ch峄?kh峄沺 t峄?ph峄?th么ng ho岷穋 l峄峵 top semantic (`Lu岷璽 C膬n c瓢峄沜 膼i峄乽 9 kho岷 25`) ph岷 nh岷璶 `tier = "weak"` thay v矛 `"related"`.
    - Test `L15`: truy v岷 ch峄?g峄搈 s峄?hi峄噓 `"399/2026/N膼-CP"` (`terms.empty == True`) v岷玭 膽i qua b瓢峄沜 膽谩nh d岷 `tier = "direct", match = "number"` cho c谩c node c峄 `399/2026/N膼-CP`.
  - `test_authorized_search.py` (kh么ng ph岷 `test_legal_citation_parser.py` 鈥?h脿m n岷眒 峄?`storage/authorized_search.py`): `query_document_number_key("47/2024/QH15") == "47/2024/qh15"`, `("144/2025/QH15") == "144/2025/qh15"`, `("74/2025/Q膼-UBND") == "74/2025/q膽-ubnd"`, `("399/2026/N膼-CP")` gi峄?nguy锚n k岷縯 qu岷?hi峄噉 t岷.
  - `test_legal_citation_parser.py`: ch峄?ki峄僲 `_DOCUMENT_RE` cho d岷g c贸 ti峄乶 t峄?(鈥渟峄?47/2024/QH15鈥? 鈥淣gh峄?膽峄媙h s峄?74/2025/Q膼-UBND鈥? 鈥?kh么ng import `query_document_number_key` t峄?module n脿y.
  - `test_chat_answer.py`: v膬n b岷 膽ang hi峄噓 l峄眂 膽瓢峄 x岷縫 tr瓢峄沜 b岷 b峄?thay th岷?v脿 c芒u t贸m t岷痶 n锚u r玫 tr岷g th谩i 膽ang 谩p d峄g (`L11`).
  - `AiAnswerView.test.tsx` & `SearchPage.test.tsx`: ki峄僲 tra `ClassificationBadge` hi峄噉 tr锚n th岷?c膬n c峄?H峄廼 膽谩p/Di峄卬 gi岷 AI (`L30`), b峄?l峄峜 ng脿y ban h脿nh m峄沬 (`from`/`to`, `L31`), v脿 lo岷 `"official_letter"` / C么ng v膬n (`L23`). V峄沬 `L31`: **kh么ng** test 鈥渢h锚m b峄?l峄峜 膽峄?m岷璽鈥?v矛 b峄?l峄峜 膽贸 膽茫 c贸 s岷祅 (`SearchPage.tsx:365-388`) 鈥?ch峄?test r岷眓g n贸 v岷玭 hi峄噉 v峄沬 user rank 鈮?1 v脿 g峄璱 膽煤ng `classification_levels`.

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_relevance.py backend/tests/test_authorized_search.py backend/tests/test_legal_citation_parser.py backend/tests/test_chat_answer.py -q` v脿 `pnpm --dir frontend test -- AiAnswerView.test.tsx SearchPage.test.tsx`
  - Expected: FAIL tr锚n c谩c test v峄玜 th锚m.

- [x] **Step 3: Implement s峄璦 Backend (`L11`, `L12`, `L15`, `L16`, `L23`, `L31`)**
  - **`relevance.py` (`L12`):** Trong `unit_weights` (`:241-245`): v峄沬 膽啤n v峄?c贸 `count == 0` (`df == 0`), b峄?nh谩nh `0.0` v脿 d霉ng c么ng th峄ヽ chung `math.log((total + 1) / (count + 0.5)) + 0.1` (khi `count = 0` ch铆nh b岷眓g `math.log((total + 1) / 0.5) + 0.1`), gi峄?膽啤n v峄?膽贸 trong `WordPlan.owners` v脿 `WordPlan.rare` 膽峄?膽i峄僲 ph峄?ph岷 谩nh 膽煤ng vi峄嘽 t峄?kh贸a c峄憈 l玫i v岷痭g m岷穞 trong t岷璸 k岷縯 qu岷? 膼芒y l脿 thay 膽峄昳 膽峄昳 x岷縫 h岷g to脿n h峄?th峄憂g: ch岷 l岷 `evaluation/` tr瓢峄沜 khi ch峄憈, kh么ng ch峄?d峄盿 v脿o test 膽啤n v峄?
  - **`comprehensive.py` (`L15`, `L31`):**
    - Trong `_assess` (`:400`): 膽峄昳 膽i峄乽 ki峄噉 tho谩t s峄沵 th脿nh `if not fused or not versions: return 0` 鈥?**gi峄?* `not fused`/`not versions`, ch峄?b峄?`terms.empty`; v貌ng g谩n `tier="direct", match="number"` (`:424-427`) ph岷 ch岷 膽瓢峄 c岷?khi c芒u h峄廼 ch峄?c贸 s峄?hi峄噓. N岷縰 kh么ng c贸 `number_key` th矛 tho谩t s峄沵 nh瓢 c农.
    - Khi truy v岷 ch峄?l脿 s峄?hi峄噓 v膬n b岷 (`terms.empty and parsed.document_number`), 瓢u ti锚n k锚nh `exact` theo s峄?hi峄噓, t岷痶/b峄?nhi峄卽 t峄?`semantic` 膽峄?tr岷?k岷縯 qu岷?trong <1s.
    - 膼岷穞 ng瓢峄g s脿n cosine tuy峄噒 膽峄慽 cho k锚nh `semantic` (`SEMANTIC_MIN_COSINE`, vd. `0.45`) 膽峄?c芒u h峄廼 ngo脿i kho kh么ng l峄峵 v脿o top semantic v么 ngh末a. Ng瓢峄g `0.45` 膽茫 d霉ng 峄?`browse.py:376` cho 鈥淰膬n b岷 li锚n quan鈥?n锚n gi峄?c霉ng m峄檛 h岷眓g s峄?d霉ng chung, kh么ng hardcode hai n啤i.
    - B峄?sung l峄峜 `publication_date_from` / `publication_date_to` tr锚n `document_versions` t岷 `_selected_version_ids` / `_BASE_SQL`. **膼芒y l脿 ph岷 duy nh岷 c貌n thi岷縰 c峄 `L31`**: b峄?l峄峜 膽峄?m岷璽 膽茫 t峄搉 t岷 (`SearchPage.tsx:365-388`, `schemas.py:94`, `storage/comprehensive.py:249-257`) v脿 b峄?岷﹏ v峄沬 rank 0 theo thi岷縯 k岷?鈥?kh么ng th锚m b峄?l峄峜 th峄?hai.
  - **`authorized_search.py` & `legal_citation_parser.py` (`L16`):**
    - S峄璦 膽煤ng **l峄沺 k媒 t峄?膽岷 ti锚n** (ngay sau `\d{4}/`) c峄 regex `bare` t岷 `authorized_search.py:159-161`: `[A-Za-z脌-峄鼓惸慮+` 鈫?`[A-Za-z脌-峄鼓惸?-9]+`; gi峄?nguy锚n nh贸m h岷璾 t峄?`(?:-[A-Za-z脌-峄鼓惸?-9]+)*` v脿 **kh么ng** 膽瓢a `-` v脿o trong l峄沺 k媒 t峄? 膼芒y m峄沬 l脿 ch峄?l脿m `47/2024/QH15` tr岷?`None` (k媒 t峄?`1` kh么ng thu峄檆 l峄沺 n锚n `\b` kh么ng kh峄沺 sau `QH`).
    - 膼峄搉g b峄?`_DOCUMENT_RE` (`legal_citation_parser.py:20-28`) theo b岷g `TYPE_WORDS` th岷璽 峄?`effectivity/extract.py:18-24` khi th锚m lo岷 C么ng v膬n (`L23`) 鈥?`TYPE_WORDS` **kh么ng** n岷眒 trong `legal_citation_parser.py`.
  - **`chat_answer.py` (`L11`, `L23`), `extract.py` (`L23`):** Th锚m `"official_letter": "C么ng v膬n"` v脿o `TYPE_WORDS` (`effectivity/extract.py:18-24`) v脿 `DOC_TYPE_LABELS` (`workflow/chat_answer.py:33` 鈥?t锚n th岷璽, kh么ng c贸 d岷 `_` 膽岷); trong `_answer`, 瓢u ti锚n v膬n b岷 `active` tr瓢峄沜 `replaced`/`repealed`, ghi ch煤 r玫 v膬n b岷 膽ang hi峄噓 l峄眂 t岷 `as_of`, v脿 tr铆ch k猫m 膽o岷 kh峄沺 c峄憈 l玫i (`clause.excerpt`) c峄 v膬n b岷 膽ang hi峄噓 l峄眂 ngay trong ph岷 t贸m t岷痶/膽i峄僲 tr岷?l峄漣 (ho岷穋 h峄?tr峄?t贸m t岷痶 AI ng岷痭 c贸 ki峄僲 ch峄﹏g cho c芒u h峄廼 to脿n v膬n b岷 k峄?.

- [x] **Step 4: Implement s峄璦 Frontend (`L16`, `L23`, `L30`, `L31`)**
  - **`documentDisplay.ts` & `AiAnswerView.tsx` (`L23`, `L30`):** B峄?sung `official_letter: "C么ng v膬n"` v脿o `DOC_TYPE_LABELS`; sao ch茅p `classificationLevel` & `classificationRank` trong `fromAnswerDocument`; render `<ClassificationBadge>` trong `SupportDocument`.
  - **`AdminPortal.tsx` & `SearchPage.tsx` (`L23`, `L31`):** Th锚m `"official_letter"` (v脿 膽峄搉g b峄?c谩c lo岷 chu岷﹏ kh谩c) v脿o `DOC_TYPE_OPTIONS` (`AdminPortal.tsx:102`); th锚m 2 input date `Ban h脿nh t峄?ng脿y` / `膼岷縩 ng脿y` g岷痭 v峄沬 `PublicationDateFrom/To` v脿 hi峄僴 th峄?膽煤ng ng脿y ban h脿nh tr锚n k岷縯 qu岷? **Kh么ng** th锚m b峄?l峄峜 膽峄?m岷璽 m峄沬: fieldset 膽峄?m岷璽 膽茫 c贸 峄?`SearchPage.tsx:364-388` v脿 膽茫 g峄璱 `classification_levels` (`:223-224`) 鈥?ch峄?c岷 ki峄僲 tra n贸 v岷玭 hi峄僴 th峄?ho岷 膽峄檔g sau khi th锚m date picker.
  - **`DocumentBrowser.tsx` (`L16`):** D霉ng `requestSeq` / `AbortController` cho `handleSearchSubmit` 膽峄?kh么ng b峄?race b峄焛 `loadBrowsePage`, v脿 h峄 nh岷 tr岷 nghi峄噈 t矛m s峄?hi峄噓/t峄?kh贸a nh岷 qu谩n gi峄痑 `browse` v脿 `comprehensive`.

- [x] **Step 5: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_relevance.py backend/tests/test_authorized_search.py backend/tests/test_legal_citation_parser.py backend/tests/test_chat_answer.py backend/tests/test_search_api.py -q` v脿 `pnpm --dir frontend test -- AiAnswerView.test.tsx SearchPage.test.tsx`
  - Expected: PASS.

---

### Task 6: So s谩nh V膬n b岷 & Tr铆ch xu岷 Quan h峄?Hi峄噓 l峄眂 (`L13`, `L14`, `L28`, `L29`)

**Files:**
- Modify: `backend/app/analysis/signals.py:57,241-299`
- Modify: `backend/app/comparison/diff.py:125-155`
- Modify: `backend/app/comparison/service.py:355-370`
- Modify: `backend/app/effectivity/extract.py:26-35,166-204`
- Modify: `frontend/src/components/CompareDiffView.tsx:100-120`
- Modify: `frontend/src/pages/DocumentComparePage.tsx:130-200,690-725`
- Modify: `frontend/src/components/DocumentBrowser.tsx` (th锚m prop `excludedIds`)
- Test: `backend/tests/test_comparison_engine.py`, `backend/tests/test_effectivity_rules.py`, `frontend/src/pages/DocumentComparePage.test.tsx`

- [x] **Step 1: Vi岷縯 tests t谩i hi峄噉 cho `L13`, `L14`, `L28`, `L29`**
  - `test_comparison_engine.py`:
    - `L13`: so s谩nh 2 膽o岷 c贸 b岷g ho岷穋 danh s谩ch s峄?li峄噓 thay 膽峄昳 (nh瓢 `4.960.000` vs `5.700.000`, `60` vs `50`, 膽啤n v峄?膽岷穞 峄?ti锚u 膽峄?c峄檛/c芒u d岷玭 ho岷穋 vi岷縯 t岷痶 `膽`, `VN膼`, `km/h`, `ha`...) ph岷 膽瓢峄 膽瓢a ra 峄?`numbers_changed` / `amounts_changed` thay v矛 m岷 d岷 s峄?li峄噓 trong `ChangeSignals`.
    - `L28`: node thi岷縰 `citation_label` nh瓢ng c贸 `structural_key` d岷g `dieu:4:`, `chuong:I`, `phuluc::`, `doan` ph岷 hi峄僴 th峄?nh茫n ti岷縩g Vi峄噒 (`膼i峄乽 4`, `Ch瓢啤ng I`, `Ph峄?l峄`, `膼o岷 v膬n`).
  - `test_effectivity_rules.py`:
    - `L14`: c芒u `"s峄璦 膽峄昳, b峄?sung m峄檛 s峄?膽i峄乽 c峄 Lu岷璽 Quy ho岷h 膽么 th峄?v脿 n么ng th么n s峄?47/2024/QH15"` ph岷 tr铆ch 膽瓢峄 `47/2024/QH15`; chu峄梚 b峄?ng岷痶 d貌ng `"74/2025/Q膼-\nUBND"` ho岷穋 `"74/2025/Q膼 鈥?UBND"` ch峄?ra 膽煤ng `74/2025/Q膼-UBND`, kh么ng 膽岷?th锚m 膽铆ch c峄 `74/2025/Q膼`.
  - `DocumentComparePage.test.tsx`: ch峄峮 A 峄?ch岷?膽峄?so s谩nh ch茅o/s峄璦 膽峄昳 th矛 v岷?B kh么ng cho ch峄峮 tr霉ng A (`L29`), v脿 nh茫n `L28` hi峄僴 th峄?ti岷縩g Vi峄噒.

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_comparison_engine.py backend/tests/test_effectivity_rules.py -q` v脿 `pnpm --dir frontend test -- DocumentComparePage.test.tsx`
  - Expected: FAIL.

- [x] **Step 3: Implement s峄璦 `L13`, `L14`, `L28`, `L29`**
  - **`signals.py`, `diff.py` & `DocumentComparePage.tsx` (`L13`):**
    - Trong `diff.py`: hi峄噉 `plain_numbers` 膽茫 膽瓢峄 tr铆ch 峄?`signals.py:199` v脿 t铆nh 峄?`diff.py:138` (`left.plain_numbers != right.plain_numbers`), nh瓢ng b峄?b峄?r啤i kh峄廼 dataclass `ChangeSignals` (`L142-149`). B峄?sung tr瓢峄漬g t峄昻g qu谩t `numbers_changed` t峄?`left.plain_numbers ^ right.plain_numbers` (l峄峜 b峄?s峄?th峄?t峄?膼i峄乽/Kho岷 v脿 s峄?膽茫 n岷眒 trong `dates_changed`/`deadlines_changed`/`amounts_changed`) v脿o `ChangeSignals` & `ChangeSignalsView`, hi峄僴 th峄?m峄 `"s峄?li峄噓 thay 膽峄昳"` tr锚n `DocumentComparePage.tsx` cho **m峄峣 lo岷 b岷g/s峄?li峄噓 thu峄檆 b岷 k峄?l末nh v峄眂 n脿o**.
    - Trong `signals.py`: m峄?r峄檔g `_MONEY` theo c岷 tr煤c t峄昻g qu谩t `<膽啤n v峄?ti峄乶>(/<膽啤n v峄?chia b岷 k峄?)?` (nh瓢 `膽峄搉g`, `VN膼`, `VND`, `膽` k猫m `/th谩ng`, `/m虏`, `/ng瓢峄漣`...) v脿 h峄?tr峄?k岷?th峄玜 膽啤n v峄?膽o t峄?d貌ng ti锚u 膽峄?c峄檛 b岷g / c芒u d岷玭 tr峄眂 ti岷縫 ngay ph铆a tr锚n (kh么ng d霉ng t峄?kh贸a ch峄?膽峄?hay danh s谩ch 膽啤n v峄?膽贸ng).
  - **`effectivity/extract.py` (`L14`):**
    - M峄?r峄檔g `DOC_REF` h峄?tr峄?t锚n v膬n b岷 (0鈥?8 t峄? kh么ng v瓢峄 qua d岷 ch岷/ch岷 ph岷﹜) n岷眒 gi峄痑 `<type>` v脿 `s峄?<number>`.
    - Trong `_clean()`: n峄慽 g岷h n峄慽 xu峄憂g d貌ng (`-\s*\n\s*` 鈫?`-`) v脿 chu岷﹏ h贸a kho岷g tr岷痭g quanh d岷 g岷h n峄慽 theo c岷 tr煤c s峄?hi峄噓 t峄昻g qu谩t (`(\d{1,5}[a-z]?/(?:\d{4}/)?[A-Z膼0-9]+)\s*[-鈥撯€擼\s*([A-Z膼0-9]+)` 鈫?`\1-\2`) thay v矛 li峄噒 k锚 m茫 c峄?膽峄媙h; trong `find_doc_refs`, kh峄?tr霉ng c谩c prefix ng岷痭 b峄?c岷痶 c峄 n岷縰 s峄?hi峄噓 膽岷 膽峄?h啤n bao ph峄?c霉ng v峄?tr铆/c芒u.
  - **`comparison/service.py`, `CompareDiffView.tsx`, `DocumentComparePage.tsx`, `DocumentBrowser.tsx` (`L28`, `L29`):**
    - B峄?sung `format_structural_key_vi()` (BE) v脿 `formatStructuralKeyVi()` (FE) 谩nh x岷?`chuong:*`, `muc:*`, `dieu:*`, `khoan:*`, `diem:*`, `phuluc:*`, `doan` sang ti岷縩g Vi峄噒 c贸 d岷 b岷 k峄?`citation_label` c贸 tr峄憂g hay kh么ng.
    - Truy峄乶 `excludedIds={mode !== "versions" && leftPick ? [leftPick.id] : []}` v脿o `DocumentPicker` v岷?B.

- [x] **Step 4: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_comparison_engine.py backend/tests/test_effectivity_rules.py -q` v脿 `pnpm --dir frontend test -- DocumentComparePage.test.tsx`
  - Expected: PASS.

---

### Task 7: Quy tr矛nh Upload Batch, N峄檖 l岷 B岷 b峄?t峄?ch峄慽, Ng脿y ban h脿nh, Ti峄乶 x峄?l媒 OCR, ACL & Embedding (`L20`鈥揱L22`, `L24`鈥揱L26`, `L39`鈥揱L43`)

**Files:**
- Modify: `backend/app/effectivity/extract.py:50-56,217-265`
- Modify: `backend/app/documents/native_pdf.py:108-136` & `backend/app/documents/ocr.py` (helper ti峄乶 x峄?l媒 岷h scan)
- Modify: `backend/app/api/v1/admin.py:331-383,1158-1202`
- Modify: `backend/app/api/v1/errors.py:95`
- Modify: `backend/app/storage/embeddings.py:318-334` & `backend/app/storage/embedding_jobs.py:173-237,330-380`
- Modify: `frontend/src/pages/AdminPortal.tsx:112-145,272-395,428-438,699-945,1464-1485`
- Modify: `frontend/src/components/AdminDocumentDetail.tsx:160-178,361-415,660-722`
- Modify: `frontend/src/components/EmbeddingManager.tsx:240-265,348-355,480-487`
- Modify: `frontend/src/components/roleLabels.ts:87-125`
- Test: `backend/tests/test_effectivity_rules.py`, `backend/tests/test_native_pdf.py`, `backend/tests/test_document_draft.py`, `backend/tests/test_document_management.py`, `backend/tests/test_embedding_jobs_postgres.py`, `frontend/src/pages/AdminPortal.test.tsx`, `frontend/src/components/EmbeddingManager.test.tsx`

- [x] **Step 1: Vi岷縯 tests t谩i hi峄噉 cho nh贸m nh岷璸 li峄噓, OCR, ACL, Embedding & Audit**
  - `test_effectivity_rules.py`: `detect_dates` 膽峄峜 膽瓢峄 ng脿y th么ng qua Lu岷璽 峄?cu峄慽 trang cu峄慽 (`nodes[-1]` / `source_pages[-1]`) v脿 nh岷璶 c啤 quan ban h脿nh chu岷﹏ khi c贸 ti锚u ng峄?ph铆a tr锚n (`L22`).
  - `test_native_pdf.py`: pipeline render 岷h scan c贸 b瓢峄沜 ti峄乶 x峄?l媒 t谩ch m峄眂 膽峄?con d岷 / c芒n b岷眓g t瓢啤ng ph岷 kh么ng l峄梚 tr锚n 岷h PNG x谩m & m脿u (`L24`).
  - `test_document_draft.py`: `DUPLICATE_PDF_HASH` tr岷?`details.duplicate_of` khi user 膽峄?quy峄乶 膽峄?m岷璽, v脿 岷﹏ ti锚u 膽峄?n岷縰 t脿i li峄噓 g峄慶 v瓢峄 quy峄乶 (`L40`).
  - `test_document_management.py`: `GET /documents/{id}/acl` tr岷?metadata ACL k猫m `is_deleted: true` cho v膬n b岷 膽茫 x贸a m峄乵 (`L26`).
  - `test_embedding_jobs_postgres.py`: `embedding_overview` tr岷?`active_vectors` 膽煤ng b岷眓g s峄?vector c峄 t脿i li峄噓 hi峄噓 l峄眂 (kh么ng c峄檔g 35 vector t脿i li峄噓 膽茫 x贸a m峄乵, `L25`) v脿 `preflight.estimated_seconds` t铆nh theo 膽峄?d脿i m岷玼 th峄眂 t岷?(`L42`).
  - `AdminPortal.test.tsx`: ki峄僲 tra n峄檖 l岷 b岷 `rejected`, upload batch gi峄?danh s谩ch c峄檔g d峄搉 + tr瓢峄漬g `publication_date`/`issuing_body`, l媒 do t峄?ch峄慽 ri锚ng b岷痶 bu峄檆 (`L41`), hi峄僴 th峄?nh茫n `authority_rule.created/updated` + metadata (`L43`), v脿 n煤t t岷 ng峄玭g 峄?chi ti岷縯 (`L39`).

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_effectivity_rules.py backend/tests/test_native_pdf.py backend/tests/test_document_draft.py backend/tests/test_document_management.py backend/tests/test_embedding_jobs_postgres.py -q` v脿 `pnpm --dir frontend test -- AdminPortal.test.tsx EmbeddingManager.test.tsx`
  - Expected: FAIL tr锚n c谩c case m峄沬.

- [x] **Step 3: Implement s峄璦 Backend (`L22`, `L24`, `L25`, `L26`, `L40`, `L42`)**
  - **`effectivity/extract.py` & `effectivity/store.py` (`L22`):** M峄?r峄檔g `detect_dates` nh岷璶 th锚m v膬n b岷 `source_pages[0]` v脿 `source_pages[-1]` (t矛m ng脿y k媒/th么ng qua 峄?膽岷 ho岷穋 cu峄慽 v膬n b岷); nh岷璶 di峄噉 c啤 quan ban h脿nh theo **c岷 tr煤c th峄?th峄ヽ h脿nh ch铆nh** tr锚n `source_pages[0]` (kh峄慽 ch峄?in hoa n岷眒 ngay ph铆a tr锚n `"S峄?"` v脿 b锚n tr谩i/c霉ng h脿ng qu峄慶 hi峄噓 `"C峄楴G H脪A X脙 H峄業 CH峄?NGH抹A VI峄員 NAM"`), 谩p d峄g cho m峄峣 c啤 quan ban h脿nh m脿 kh么ng l峄?thu峄檆 danh s谩ch t锚n c啤 quan c峄?膽峄媙h.
  - **`native_pdf.py` & `ocr.py` (`L24`):** Render trang scan 峄?RGB (250鈥?00 DPI trong gi峄沬 h岷 `_MAX_RENDER_PIXELS`), l峄峜 b峄?k锚nh m峄眂 膽峄?con d岷 (n啤i `R` v瓢峄 tr峄檌 `G, B` 膽瓢a v峄?n峄乶 tr岷痭g) tr瓢峄沜 khi chuy峄僴 grayscale + chu岷﹏ h贸a 膽峄?t瓢啤ng ph岷 / adaptive threshold r峄搃 膽瓢a qua Tesseract.
  - **`api/v1/admin.py` (`L26`, `L40`):**
    - Trong `create_draft`: khi tr霉ng SHA-256, truy v岷 `d.id, d.title, d.document_number, d.classification_rank, dv.version_number` (`set_system_security_context`); ch峄?膽铆nh th么ng tin v膬n b岷 g峄慶 v脿o `details` c峄 `409 DUPLICATE_PDF_HASH` n岷縰 `doc.classification_rank <= principal.clearance_rank` (v脿 nh芒n vi锚n 膽峄?quy峄乶). **膼岷穞 kh贸a `details.duplicate_of`**, kh么ng d霉ng t锚n `existing_document` 鈥?trong `create_document_draft` bi岷縩 `existing_document` (`api/v1/admin.py:307-317`, `:370`) 膽茫 mang ngh末a 鈥渂岷 m峄沬 n峄檖 cho document_id/revision鈥? d霉ng l岷 t锚n s岷?che khu岷 lu峄搉g 膽贸.
    - Trong `admin_get_document_acl`: b峄?`AND deleted_at IS NULL` 膽峄?xem 膽瓢峄 ACL c峄 b岷 膽茫 x贸a m峄乵, b峄?sung c峄?`deleted: doc["deleted_at"] is not None` trong response.
  - **`embedding_jobs.py` & `embeddings.py` (`L25`, `L42`):**
    - T谩ch 膽岷縨 `active_vectors` (JOIN `document_nodes` + `document_versions` + `documents` kh峄沺 `ELIGIBLE_NODES_SQL`) so v峄沬 `raw_vectors`; t铆nh `estimated_seconds` trong `preflight` d峄盿 tr锚n t峄?l峄?膽峄?d脿i trung b矛nh th峄眂 t岷?c峄 node trong kho (ho岷穋 ch岷 th峄?1 mini-batch m岷玼) v脿 c岷璸 nh岷璽 ETA theo `rate_per_minute` th峄眂 t岷?sau khi ch岷.

- [x] **Step 4: Implement s峄璦 Frontend (`L20`, `L21`, `L22`, `L25`, `L26`, `L39`, `L40`, `L41`, `L42`, `L43`)**
  - **`AdminPortal.tsx` & `AdminDocumentDetail.tsx`:**
    - Upload (`L21`, `L22`, `L40`): th锚m `publicationDate` & `issuingBody` cho c岷?form 膽啤n v脿 t峄玭g item trong `batchFiles`, cho ph茅p ch峄塶h `classificationLevel` ri锚ng t峄玭g item batch, 膽峄昳 `choosePdfFiles` sang c峄檔g d峄搉 (tr谩nh ghi 膽猫 m岷 t峄噋 khi ch峄峮 nhi峄乽 l岷) + h峄?tr峄?k茅o-th岷? hi峄僴 th峄?link/t锚n v膬n b岷 g峄慶 khi g岷穚 `DUPLICATE_PDF_HASH`.
    - Duy峄噒 & N峄檖 l岷 (`L20`, `L41`): tr锚n th岷?nh谩p `rejected` hi峄噉 `review_note` v脿 n煤t `"M峄?s峄璦 & N峄檖 l岷"` (cho ph茅p s峄璦/n岷 b岷 m峄沬 v峄沬 modal b谩o r玫 s岷?t岷 `B岷 N`); khi Reviewer b岷 `"T峄?ch峄慽"` tr锚n h脿ng 膽峄 t峄昻g h峄, m峄?么 nh岷璸 l媒 do t峄?ch峄慽 ri锚ng b岷痶 bu峄檆.
    - Chi ti岷縯 v膬n b岷 (`L26`, `L39`): th锚m n煤t `"T岷 ng峄玭g tra c峄﹗"` / `"M峄?l岷 tra c峄﹗"` (k猫m 么 nh岷璸 l媒 do g峄峣 API `/documents/actions`); hi峄僴 th峄?tr岷g th谩i ACL read-only r玫 r脿ng khi v膬n b岷 膽茫 x贸a m峄乵; 膽岷穞 th么ng b谩o x谩c nh岷璶 l瓢u ACL inline ngay c岷h n煤t `"L瓢u ph芒n quy峄乶 v膬n b岷"`.
  - **`EmbeddingManager.tsx` (`L25`, `L42`):** Hi峄僴 th峄?`active_vectors` kh峄沺 kho hi峄噉 h脿nh (k猫m ch煤 th铆ch ph岷 vector c农 膽茫 x贸a m峄乵 n岷縰 kh谩c), v脿 hi峄僴 th峄?瓢峄沜 t铆nh d岷g kho岷g ho岷穋 ETA th峄眂 t岷?
  - **`roleLabels.ts` & `AdminPortal.tsx` (`L43`):** Map `"authority_rule.created"` / `"authority_rule.updated"` sang nh茫n ti岷縩g Vi峄噒 r玫 r脿ng v脿 hi峄僴 th峄?t贸m t岷痶 `ev.metadata` (t锚n quy t岷痗, tr瓢峄漬g s峄璦) trong Nh岷璽 k媒 ki峄僲 to谩n.

- [x] **Step 5: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_effectivity_rules.py backend/tests/test_native_pdf.py backend/tests/test_document_draft.py backend/tests/test_document_management.py backend/tests/test_embedding_jobs_postgres.py -q` v脿 `pnpm --dir frontend test -- AdminPortal.test.tsx EmbeddingManager.test.tsx`
  - Expected: PASS.

---

### Task 8: N芒ng c岷 膼峄?ch铆nh x谩c R脿 so谩t M芒u thu岷玭 Phi l末nh v峄眂 (`L17`, `L27`, Stage 1鈥? `conflicts/`)

**Files:**
- Modify: `backend/app/analysis/signals.py:93-177` (th锚m `parent_heading` v脿 t谩ch so kh峄沺 theo c芒u/v岷?
- Modify: `backend/app/synthesis/labels.py:38-80` & `backend/app/documents/review.py` (ch岷 rule+signal tagging t峄?膽峄檔g l煤c duy峄噒)
- Modify: `backend/app/conflicts/worker.py:474-565,693`
- Modify: `backend/app/conflicts/detector.py:429-635,665-805,1005-1119`
- Modify: `backend/app/conflicts/ai_screen.py:279-303`
- Modify: `frontend/src/pages/ConflictReviewPage.tsx:146,360-395,445-457,654-680`
- Test: `backend/tests/test_conflict_detector.py`, `backend/tests/test_conflict_ai_and_worker.py`, `frontend/src/pages/ConflictReviewPage.test.tsx`

**Interfaces:**
- Produces:
  - `LogicalNode` c贸 `parent_heading: str | None = None` (ch峄?d霉ng cho ch峄?th峄?& taxonomy, kh么ng d霉ng tr铆ch t铆n hi峄噓 s峄?li峄噓).
  - `_idf_weighted_overlap(words_a, words_b, idf_map) -> float` 谩p d峄g phi l末nh v峄眂 cho m峄峣 lo岷 v膬n b岷.
  - `generate_candidate_pairs` h峄?tr峄?4 k锚nh t峄昻g qu谩t (`vector_strong`, `hybrid_semantic_lexical`, `normative_signal_pair`, `structural_taxonomy_lexical`).

- [x] **Step 1: Vi岷縯 tests v峄?c岷?Recall phi l末nh v峄眂 l岷玭 Precision ch峄憂g d瓢啤ng t铆nh gi岷?*
  - `test_conflict_detector.py`:
    - Test gh茅p c岷穚 phi l末nh v峄眂: hai `Kho岷` ng岷痭 峄?hai v膬n b岷 thu峄檆 l末nh v峄眂 b岷 k峄?(vd. Y t岷?ho岷穋 X芒y d峄眓g, kh么ng n岷眒 trong t峄?kh贸a c农) c贸 c霉ng `parent_heading` / l峄嘽h 膽峄?d脿i v岷玭 gh茅p 膽瓢峄 c岷穚 峄﹏g vi锚n qua IDF overlap + vector/signal (`candidate_pairs_evaluated > 0`).
    - Test **ch峄憂g d瓢啤ng t铆nh gi岷?(`0 findings` tr锚n v膬n b岷 chu岷﹏ th岷璽)**:
      1. Kho岷 A quy 膽峄媙h 2 m峄ヽ (`05 ng脿y` c岷 m峄沬, `03 ng脿y` c岷 l岷), Kho岷 B ch峄?quy 膽峄媙h `05 ng脿y` c岷 m峄沬 (t岷璸 con h峄 l峄?ho岷穋 kh谩c 膽峄慽 t瓢峄g trong c芒u) 鈫?**kh么ng** b谩o `deadline_divergence` (`high`).
      2. M峄檛 膽i峄乽 kho岷 v峄玜 c贸 c芒u *"Nghi锚m c岷 h脿nh vi X"* v峄玜 c贸 c芒u *"T峄?ch峄ヽ Y c贸 tr谩ch nhi峄噈 Z"* 鈫?**kh么ng** b谩o `deontic_polarity_conflict` khi h脿nh vi kh谩c nhau.
      3. Ph芒n c岷 ph峄慽 h峄 (*B峄?X h瓢峄沶g d岷玭; UBND t峄塶h t峄?ch峄ヽ ki峄僲 tra*) 鈫?**kh么ng** b谩o `authority_divergence`.
      4. Hai v膬n b岷 nh岷痗 l岷 c霉ng nguy锚n t岷痗 khung Lu岷璽 m岷?nh瓢ng ti锚u 膽峄?膼i峄乽/v膬n b岷 kh谩c 膽峄慽 t瓢峄g 鈫?**kh么ng** b谩o `overlap`.
  - `test_conflict_ai_and_worker.py`: AI `screen_conflict_finding` ph芒n lo岷 `"unrelated"` v峄沬 `confidence >= 0.85` (k猫m quote x谩c th峄眂) c贸 th峄?lo岷 b峄?ho岷穋 h岷?m峄ヽ ph谩t hi峄噉 y岷縰 ngay c岷?khi rule ban 膽岷 g岷痭 `high`, ho岷穋 chuy峄僴 sang `exception_refinement`.
  - `ConflictReviewPage.test.tsx`: `handleSearchByTopic` truy峄乶 `tier: ["direct", "related"]` (`L17`), chuy峄僴 `scopeMode` sang `"category"` kh么ng mang theo `topic_query` (`L27`).

- [x] **Step 2: Ch岷 test x谩c nh岷璶 fail**
  - Run: `pytest backend/tests/test_conflict_detector.py backend/tests/test_conflict_ai_and_worker.py -q` v脿 `pnpm --dir frontend test -- ConflictReviewPage.test.tsx`
  - Expected: C谩c test precision v脿 gh茅p c岷穚 phi l末nh v峄眂 m峄沬 FAIL.

- [x] **Step 3: Implement s峄璦 Backend Stage 1鈥? (kh么ng hardcode t峄?kh贸a ng脿nh)**
  - **Stage 1 (`labels.py`, `review.py`, `worker.py`, `detector.py`):**
    - N岷 `parent_heading` (`膼i峄乽`/`M峄`/`Ch瓢啤ng` cha) khi t岷 node trong `worker.py:474-483`.
    - Ch岷 `ensure_labels()` t峄?膽峄檔g (rule c岷 tr煤c + t铆n hi峄噓 `extract_normative_signals`/`authorities` cho 11 nh贸m `content_taxonomy`) l煤c `approve_document_version` v脿 b峄?sung tr瓢峄沜 khi qu茅t trong `worker.py`. V峄沬 50 v膬n b岷 **膽茫 duy峄噒 tr瓢峄沜 b岷 s峄璦**, l岷 qu茅t 膽岷 ph岷 backfill nh茫n: ghi log s峄?nh茫n t岷 m峄沬, 膽o ri锚ng th峄漣 gian backfill (kh么ng t铆nh v脿o `candidate_pairs_evaluated`), v脿 x谩c nh岷璶 backfill ch岷 膽瓢峄 d瓢峄沬 role non-superuser + `FORCE RLS`.
    - Thay `_jaccard` trong `detector.py:429-434` b岷眓g tr峄峮g s峄?IDF 膽峄檔g t铆nh tr锚n ch铆nh t岷璸 `scoped_nodes` (`math.log((N + 1) / (df + 0.5))`) k岷縯 h峄 Containment/Overlap v脿 TF-IDF Cosine; n芒ng c岷 `fetch_pgvector_candidate_similarities` l岷 top-K h脿ng x贸m cross-doc 峄?ng瓢峄g `>= 0.58` qua HNSW v脿 ph峄慽 h峄 4 膽瓢峄漬g trong `generate_candidate_pairs`.
  - **Stage 2 & 3 (`detector.py`, `ai_screen.py`):**
    - S峄璦 `_has_deadline_divergence` & `_has_numeric_threshold_divergence`: 膽峄慽 chi岷縰 theo t峄玭g c芒u/v岷?c贸 overlap ch峄?th峄?xung quanh span thay v矛 `set != set` to脿n 膽o岷; b峄?qua n岷縰 b锚n 铆t h啤n l脿 t岷璸 con nh岷 qu谩n c峄 b锚n nhi峄乽 h啤n.
    - S峄璦 `_has_deontic_polarity_conflict`: 膽貌i h峄廼 ph岷 h脿nh vi/t芒n ng峄?ngay sau t峄?kh贸a c岷/cho ph茅p/b岷痶 bu峄檆 ph岷 tr霉ng ch峄?th峄?tr锚n c霉ng c芒u.
    - S峄璦 `_has_authority_divergence`: g谩n c岷穚 `(c啤 quan 鈫?nh贸m h脿nh 膽峄檔g)`, ch峄?b谩o m芒u thu岷玭 khi **c霉ng nh贸m h脿nh 膽峄檔g** giao cho 2 c啤 quan kh谩c nhau kh么ng ph岷 quan h峄?ph峄慽 h峄.
    - Tinh ch峄塶h nh谩nh `overlap`: y锚u c岷 s峄?t瓢啤ng 膽峄搉g 膽峄慽 t瓢峄g tr锚n ti锚u 膽峄?膼i峄乽/v膬n b岷 膽峄?kh么ng b谩o oan nguy锚n t岷痗 chung l岷穚 l岷.
    - S峄璦 `ai_screen.py:279-293`: khi AI ch岷痗 ch岷痭 `"unrelated"` (`confidence >= 0.85` + tr铆ch d岷玭 nguy锚n v膬n kh峄沺) tr锚n finding d峄盿 v脿o t铆n hi峄噓 s峄?li峄噓/c峄眂 t铆nh kh么ng ch岷痗 ch岷痭 鈫?cho ph茅p `dropped=True` ho岷穋 h岷?m峄ヽ; khi AI tr岷?`"exception_refinement"` 鈫?h岷?t峄?`contradiction` v峄?`exception_refinement`.

- [x] **Step 4: Implement s峄璦 Frontend (`L17`, `L27`)**
  - Trong `ConflictReviewPage.tsx`: truy峄乶 `tier: ["direct", "related"]` 峄?`handleSearchByTopic` (`L360-368`) k猫m hi峄僴 th峄?膽峄?li锚n quan; reset/kh么ng g峄璱 `topic_query` khi `scopeMode !== "topic"` (`L445-456`, `L654-678`).

- [x] **Step 5: Ch岷 test x谩c nh岷璶 pass**
  - Run: `pytest backend/tests/test_conflict_detector.py backend/tests/test_conflict_ai_and_worker.py backend/tests/test_conflicts_api_pg.py -q` v脿 `pnpm --dir frontend test -- ConflictReviewPage.test.tsx`
  - Expected: PASS.

---

### Task 9: 膼峄搉g b峄?OpenAPI, Ch岷 B峄?Ki峄僲 ch峄﹏g To脿n c峄 & Ki峄僲 th峄?B峄?sung c谩c H岷g m峄 Ch瓢a Test

**Files:**
- Modify: `docs/openapi.json` (t峄?sinh t峄?`scripts/export_openapi.py`)
- Test / Verify: to脿n b峄?`scripts/verify.ps1` + ki峄僲 th峄?th峄?c么ng b峄?sung

- [x] **Step 1: C岷璸 nh岷璽 & ki峄僲 tra schema OpenAPI + c岷穚 migration**
  - Run: `python scripts/export_openapi.py`
  - Run: `python scripts/export_openapi.py --check`
  - Run: `python scripts/validate_migrations.py`
  - Run: `python scripts/validate_no_literal_runtime_paths.py`
  - Expected: T岷 c岷?exit code `0`.

- [x] **Step 2: Ch岷 to脿n b峄?b峄?ki峄僲 ch峄﹏g t末nh & unit/integration test**
  - **B岷痶 bu峄檆** 膽岷穞 `EVIDENCE_TEST_DATABASE_URL` tr瓢峄沜 khi ch岷; n岷縰 kh么ng, kho岷g 20 module PostgreSQL s岷?t峄?skip (`pytest.mark.skipif` 峄?`tests/test_search_postgres.py:29-32` v脿 c谩c t峄噋 t瓢啤ng t峄? v脿 k岷縯 qu岷?"PASS" **kh么ng** ch峄﹏g minh g矛 cho `L03`/`L05`/`L06`.
  - 膼岷穞 th锚m `CI=1` 膽峄?`tests/conftest.py:5-7` ch岷穘 tr瓢峄漬g h峄 qu锚n DSN; tr锚n PowerShell: `$env:EVIDENCE_TEST_DATABASE_URL="postgresql://..."; $env:CI="1"`.
  - Run: `python -m ruff check backend/app backend/tests scripts`
  - Run: `python -m mypy --config-file backend/pyproject.toml backend/app`
  - Run: `python -m pytest backend/tests -q --tb=short`
  - Run: `python evaluation/scripts/polarity_tests.py`
  - Run: `python evaluation/scripts/temporal_graph_tests.py`
  - Run: `pnpm --dir frontend lint`
  - Run: `pnpm --dir frontend test`
  - Run: `pnpm --dir frontend build`
  - Ch岷 l岷 ri锚ng c谩c test PostgreSQL d瓢峄沬 role **kh么ng ph岷 superuser** d霉ng `SET LOCAL ROLE` (m岷玼 `tests/test_security_classification.py:495-518`): fixture m岷穋 膽峄媙h k岷縯 n峄慽 b岷眓g role 膽岷穋 quy峄乶 (`README.md:179` d霉ng `evidence_dev_admin`) n锚n s岷?**kh么ng** t谩i hi峄噉 膽瓢峄 `L03`.
  - Expected: Kh么ng l峄梚, kh么ng warning ESLint, TypeScript build s岷h, v脿 **kh么ng c贸 test PostgreSQL n脿o b峄?skip** trong l瓢峄 ch岷 nghi峄噈 thu.

- [ ] **Step 3: Ki峄僲 th峄?E2E b峄?sung cho c谩c h岷g m峄 c貌n b峄?tr峄憂g 峄?b谩o c谩o 29/11/2026**
  - Ch岷 **c岷?hai** k峄媍h b岷 tr锚n m么i tr瓢峄漬g Linux non-superuser + `FORCE RLS` v峄沬 c岷 h矛nh m岷穋 膽峄媙h (kh么ng d霉ng 4 b岷 v谩 t岷): (a) **c脿i m峄沬 t峄?migration `0001`** 鈥?膽芒y l脿 c谩ch l峄?ra `L05`; (b) **n芒ng c岷 tr锚n DB hi峄噉 c贸** (`0022 鈫?0023`, k猫m d峄?li峄噓 膽茫 b峄?`L02`/`L04` l脿m sai).
    1. 膼o l岷 膽峄?tr峄?DB H峄廼 膽谩p/T矛m ki岷縨 v峄沬 ng瓢峄g timeout m岷穋 膽峄媙h (`L06`), "T贸m t岷痶 b岷眓g AI" (`L07`), "Di峄卬 gi岷 AI" (`L08`, `L11`, `L12`), t矛m s峄?hi峄噓 `399/2026/N膼-CP` & `47/2024/QH15` (`L15`, `L16`).
    2. **Qu茅t & th岷﹎ 膽峄媙h m芒u thu岷玭:** X谩c nh岷璶 `candidate_pairs_evaluated > 0`, `total_findings = 0` tr锚n t岷璸 chu岷﹏ hi峄噉 h脿nh, v脿 test th锚m 1 c岷穚 t脿i li峄噓 gi岷?l岷璸 m芒u thu岷玭 c贸 ch峄?膽铆ch 膽峄?ki峄僲 tra tr峄峮 v岷筺 lu峄搉g **Th岷﹎ 膽峄媙h m芒u thu岷玭** c峄 `reviewer` (x谩c nh岷璶/b谩c b峄?ph谩t hi峄噉).
    3. **Qu岷 tr峄?Embedding & Ch铆nh s谩ch AI:** Th峄眂 hi峄噉 t岷 l岷 embedding th峄?c么ng (`rebuild = true`) tr锚n giao di峄噉 v脿 l瓢u thay 膽峄昳 ch铆nh s谩ch AI.
    4. **OCR AI (`EVIDENCE_OCR_AI_ENABLED=true`):** G谩n th峄?m峄檛 profile vision c峄 b峄?cho c么ng 膽o岷 `"OCR AI 膽峄峜 trang scan"` v脿 ch岷 duy峄噒 膽峄?xu岷 trang scan.
    5. **Ki峄僲 th峄?t岷 nhi峄乽 ng瓢峄漣 d霉ng 膽峄搉g th峄漣:** Ch岷 concurrent smoke test ki峄僲 tra gi峄沬 h岷 `_slots` (`ComprehensiveSearch`, `SearchService`) v脿 pool DB d瓢峄沬 5鈥?0 k岷縯 n峄慽 song song.
    6. **S峄璦 d峄?li峄噓 膽茫 h峄弉g tr瓢峄沜 khi 膽o l岷:**
       - R脿 audit `admin.update_user` / `security.clearance_updated` 膽峄?t矛m c谩c user b峄?`L02` b岷璽 鈥渢岷 c岷?danh m峄鈥? tr岷?l岷 膽煤ng `category_ids`/`all_categories`.
       - C岷 l岷 `category_acl` 膽茫 b峄?`L04` x贸a 鈥?kh么ng c貌n b岷 ghi 膽峄?kh么i ph峄, ph岷 c岷 tay theo audit `admin.delete_category`; ghi r玫 trong bi锚n b岷.
       - Ki峄僲 tra danh m峄 `PUBLIC_PDF_TEST` tr锚n DB c农 (`L32`) v脿 g峄?kh峄廼 ph岷 vi user cu峄慽; b岷 s峄璦 `seed_local_runtime.py` ch峄?t谩c d峄g v峄沬 b岷 c脿i m峄沬.
    7. **膼o l岷 hi峄噓 n膬ng theo b岷g 鈥淗i峄噓 n膬ng 膽o 膽瓢峄鈥?* trong b谩o c谩o (H峄廼 膽谩p, T矛m ki岷縨, T矛m s峄?hi峄噓, T贸m t岷痶 AI) v峄沬 c岷 h矛nh m岷穋 膽峄媙h m峄沬 (`search_statement_timeout_ms=15000`, tr岷 AI 120 s) v脿 ghi k猫m t峄昻g th峄漣 gian so v峄沬 `EVIDENCE_QUERY_TIMEOUT_SECONDS=45` (H峄廼 膽谩p 膽o 膽瓢峄 40 s n锚n r岷 s谩t ng瓢峄g).
    8. **X谩c nh岷璶 lu峄搉g tr岷g th谩i worker `L03`:** l瓢峄 qu茅t l峄梚/h岷縯 h岷 ph岷 hi峄噉 `error_message` tr锚n giao di峄噉 trong v脿i gi芒y (d霉ng banner s岷祅 c贸 峄?`ConflictReviewPage.tsx:1150-1154`), kh么ng ch峄?5 ph煤t; ki峄僲 tra c岷?tr瓢峄漬g h峄 quy峄乶 b峄?thu h峄搃 gi峄痑 l瓢峄 qu茅t.
  - **Trạng thái môi trường hiện tại (Windows, không có trình duyệt UI/model thật):** đã chạy bản E2E tự động hóa `evaluation/scripts/e2e_release_check.py` — **31/31 check pass**: cài mới đủ 23 migration + FORCE RLS; nâng cấp `0022 → 0023` với dữ liệu bẩn (backfill `lock_kind`, giữ `category_acl`, tái dùng mã danh mục đã xóa, chặn mã trùng khi còn hoạt động); hợp đồng `L06` timeout 15 s + tìm đúng số hiệu `31/2024/NĐ-CP` và truy vấn chủ đề qua `ComprehensiveSearch` (27–32 ms, trong hạn 45 s); 6 lượt tìm song song + 10 kết nối DB; scan + worker `L03` tạo đúng 1 mâu thuẫn chủ đích; **reviewer xác nhận finding** qua `review_conflict_finding`; gắn nhãn taxonomy khi duyệt + backfill khi quét (thời gian đo riêng); slot `ComprehensiveSearch` giữ đúng 2; seed `L32` mặc định chỉ tạo `CHUNG`, chỉ tạo `PUBLIC_PDF_TEST` khi bật cờ; perf quét 400 nút tổng hợp (~2–3 s). Kết quả: `evaluation/reports/e2e_local_report.json`.
  - **Phần chưa thực hiện được (cần môi trường khác):** đo Hiệu đáp/Tìm kiếm **qua trình duyệt** trên corpus thật 4.796 nút; model thật cho Tóm tắt/Diễn giải (`L07`, `L08`, `L11`, `L12`) và OCR AI vision; rebuild embedding thật qua provider; reviewer triage **trên UI**; kiểm thử Linux non-superuser. Các mục này vẫn để bước chưa đánh dấu và cần chạy tại môi trường có model/UI.
