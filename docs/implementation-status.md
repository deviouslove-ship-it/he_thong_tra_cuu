# Trạng thái triển khai

> **[Không triển khai – xem ADR-010]** Mọi nội dung về bộ câu hỏi Gold, trap set, calibration và held-out trong tài liệu này không được triển khai theo [ADR-010](architecture-decisions/ADR-010-khong-trien-khai-bo-cau-hoi-gold.md). Phần còn lại giữ nguyên.

Cập nhật 05/12/2026. Tài liệu này chỉ ghi trạng thái **hiện hành**; diễn biến từng đợt nằm
trong các báo cáo ở mục “Lịch sử”. Không coi ứng dụng là đã nghiệm thu: chưa có văn bản
nghiệp vụ được duyệt, chưa có Gold [Không triển khai – xem ADR-010]; model thật mới chỉ được thử trên DB tạm (G1–G5 & UAT 20 văn bản `chinhphu.vn`).

## Tối ưu hiệu năng 10.000 người dùng, nâng độ chính xác tìm kiếm, Từ điển khái niệm & chuẩn hóa UI toàn app (04–05/12/2026)

- **Pha 1 — Nút cổ chai hiệu năng & Audit Fail-Closed (`0025_perf_auth_rls_triggers.sql`):**
  - Bổ sung `AuditBatchWriter` (`backend/app/audit_batch.py`, `append_audit_batch` trong `audit.py`): gom lô ghi audit trong 1 transaction vẫn bảo toàn chuỗi băm SHA-256 (`verify_audit_chain` 100% hợp lệ); bắt buộc **fail-closed** (`503 AUDIT_UNAVAILABLE`) nếu không ghi bền được audit cho truy vấn chạm tài liệu `classification_rank >= 1`.
  - Tối ưu `resolve_token` về 1 truy vấn SQL duy nhất (giữ nguyên thu hồi 0 giây, giãn cập nhật `last_activity_at` mỗi 30 giây); tách pool DB tương tác (`EVIDENCE_DB_POOL_MAX=16`) và pool worker nền (`EVIDENCE_BG_DB_POOL_MAX=4`); dùng chung `httpx.AsyncClient` cho adapter AI và cross-encoder; tắt mặc định `think=False` trên `ollama_local` và đặt `ai_label_budget=0` mặc định khi tổng hợp; nâng `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`.
- **Pha 2 — Độ chính xác tìm kiếm & Từ điển khái niệm (`0026_search_tsvector_and_df_cache.sql`):**
  - Chuẩn hóa dấu tiếng Việt `vietnamese-tone-v4` (`unicode_norm.py`, giữ `"lí"`), bộ tách dẫn chiếu pháp lý 2 chiều (`legal_citation_parser.py`), cột `tsvector` sinh sẵn kèm chỉ mục GIN + bảng IDF `corpus_term_df` (`app_refresh_corpus_stats()`), không hạ bậc kết quả ngữ nghĩa/khái niệm điểm cao (`relevance.py`), tăng `EVIDENCE_EMBED_TEXT_CHARS=2000` kèm tiêu đề phân cấp, HNSW `m=16, ef_construction=128`, cache embedding truy vấn single-flight + LRU, RRF có trọng số theo ý định truy vấn.
  - Mặc định tắt tự gọi LLM mở rộng (`EVIDENCE_AI_EXPAND_ON_SEARCH=false`), dùng từ điển `concept_terms` đã duyệt (kèm `scripts/seed_legal_abbreviations.py` và tab quản trị **Từ điển khái niệm** `ConceptDictionaryPanel.tsx` tách bạch người đề xuất và duyệt); người dùng có thể tích chọn mở rộng AI theo từng lượt tìm trên `SearchPage`.
- **Pha 3 & 4 — Đa worker RAM-only & gói cấu hình sản xuất R760:**
  - Bổ sung lớp `StateStore` (`backend/app/state_store/`: `MemoryStateStore` mặc định và `RedisRamStateStore` qua `EVIDENCE_STATE_STORE_URL` cho Valkey/Redis RAM-only `save ""` / `appendonly no`), mở rộng giới hạn cấu hình (`EVIDENCE_SEARCH_SLOTS=8`, `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS=3.0`, `EVIDENCE_MAX_CHAT_SESSIONS=2000`, `EVIDENCE_MAX_RESULT_SETS=2000`, `EVIDENCE_MAX_SYNTHESIS_STATES=1000`), thêm `_PublicPdfCache` chỉ cache PDF `classification_rank = 0`, retry có giới hạn theo `Retry-After` ở frontend, và bộ mẫu triển khai 1–2 server Dell PowerEdge R760 (`deploy/r760-production/`).
- **Hoàn thiện UI/UX toàn app & sửa trích xuất cơ quan (05/12/2026):**
  - Vá tách cơ quan ban hành trong `conflicts/detector.py` (ghép dòng ngắt mềm trước từ thường như `ban\nhành` và lọc đuôi `ban` không thuộc `Ủy ban`).
  - Khóa khung App Shell thống nhất `100dvh` (`styles.css`), thay `overflow-x: hidden` trên `#root` bằng vùng cuộn duy nhất `.app-main` (`overflow-y: auto; overflow-x: clip; scrollbar-gutter: stable;`) giúp `.app-sidebar`, `.app-topbar`, `.search-filter-rail`, `.search-pagination` và `.admin-user-editor-card` dính chuẩn xác khi cuộn sâu; thu gọn chân trang 1 dòng (~29px); sửa cắt lề ở `DocumentComparePage` 2 cột, bảng `Tài khoản & Phân quyền`, nút lọc `Nhật ký Kiểm toán` (tự động làm mới khi chuyển tab + nút **Làm mới nhật ký**), và bỏ bullet/thụt lề thừa ở `ul.admin-list`.
- **Kiểm chứng (04–05/12/2026):**
  - Backend: `ruff` sạch, `mypy` sạch (**128** file), **26** cặp migration (`0001`–`0026`), toàn bộ `pytest` trên PostgreSQL 18.6 đạt **627 passed**; `evaluate_search.py --self-test` đạt.
  - Benchmark `scripts/load_test_baseline.py` (PG 18.6, 200 văn bản × 50 khoản, đồng thời 24): Audit durable `748 → 6.241 req/s` (p95 `53,8 → 5,24 ms`); Auth secret `2.824 → 4.511 req/s` (p95 `26,4 → 6,63 ms`); RLS `681 → 992 req/s`; Tìm kiếm đồng thời `8/80 OK (72 lỗi 429) → 80/80 OK (0 lỗi 429)`.
  - Frontend: `vitest` **30 tệp / 177 passed**, `tsc --noEmit && vite build` thành công.
  - Kiểm thử thực tế trên trình duyệt (`1280×800` & `1440×900`, DB clone tạm đã dọn sạch): nạp hàng loạt **20/20** PDF thật tải từ `chinhphu.vn` (tối đa `31,57 MB`, phát hiện 6 PDF scan và chặn phát hành đúng Fail-Closed HTTP 409 khi chưa OCR), kiểm đủ 6 tài khoản / 5 vai trò (`USER` thường vs `USER` mật, `CURATOR`, `REVIEWER`, `AUDITOR`, `SYS_ADMIN`), xác minh `verify_audit_chain()` hợp lệ `1.545/1.545` sự kiện, và đo DOM xác nhận 0 tràn ngang, sidebar/topbar/bộ lọc/phân trang dính chuẩn khi cuộn `+1000px`.

## Sửa 14 lỗi retest, 3 lỗi phát hiện khi thực nghiệm & dọn mã chết (01/12/2026)

Đợt này xuất phát từ báo cáo retest trên `05c972a`, rồi đo lại trên `fbb9647` bằng dữ liệu thật
(105 văn bản BCA, `qwen3:1.7b`, `qwen3-embedding:0.6b`) trước khi sửa.

- **Tải lên và duyệt:** sau lỗi trùng PDF, tệp bị từ chối không còn được giữ ngầm (`AdminPortal.tsx`), nên lần chọn sau không còn bị hỏi "đưa vào lô"; `OCR_AI_DISABLED`/`OCR_AI_NOT_CONFIGURED` được báo trước khi kiểm phạm vi tài liệu thay vì trả `DOCUMENT_NOT_FOUND` (`api/v1/ocr_ai.py`, `documents/ocr_ai_store.py`); hộp thoại sửa văn bản đã từ chối chỉ hứa tạo Bản mới khi thực sự có field cấp phiên bản (`AdminDocumentDetail.tsx`); ô ghi chú thẩm định và tick danh mục được gắn theo từng bản nháp thay vì dùng chung cả hàng đợi (`AdminPortal.tsx`).
- **Tìm kiếm và Hỏi đáp:** số hiệu gõ thừa dấu cách (`47/2024/QH 15`) được chuẩn hoá về đúng số hiệu trước khi tra metadata (`storage/authorized_search.py`, `storage/relevance.py`); câu tóm tắt của Hỏi đáp cắt theo vị trí con số thay vì cắt cứng 240 ký tự (`workflow/chat_answer.py`).
- **OCR:** dòng chữ rác bị loại khỏi chữ trang và khỏi text đưa vào AI, kèm cảnh báo trang có bảng (`documents/ocr.py`, `documents/native_pdf.py`, `documents/ocr_ai.py`, `synthesis/checks.py`).
- **So sánh, mâu thuẫn và hiệu lực:** thay đổi số liệu tiền lương được tính là tác động cốt lõi (`comparison/diff.py`); "Tìm văn bản liên quan" ưu tiên tier `direct` trước khi nới `related` (`ConflictReviewPage.tsx`); lượt quét 0 cặp nêu rõ lý do thay vì câu "không có mâu thuẫn" (`conflicts/worker.py`); khối "Nơi nhận:" không còn bị đọc thành chủ thể thẩm quyền (`conflicts/detector.py`); dẫn chiếu hiệu lực nhận đủ biến thể gạch nối Unicode, không lấy luật căn cứ làm đích và không sinh dòng trùng (`effectivity/extract.py`).
- **Quản trị tài khoản:** khoá tự động do sai mật khẩu hiển thị đúng trạng thái và mở khoá được bằng một thao tác (`admin_services.py` trả thêm `locked_until` và `auto_locked`; `AdminPortal.tsx` hiển thị 3 trạng thái riêng).
- **Ba lỗi chỉ lộ ra khi chạy app thật:** (1) `_SPLIT_RE` coi `.` và `,` là dấu ngắt câu nên `5.700.000` bị chẻ thành `5`/`700`/`000`, hỏi về một con số trong văn bản không khớp gì — đã giữ số nguyên vẹn ở `storage/relevance.py` và `storage/search.py`; (2) exact channel dùng danh sách từ chưa lọc stopword nên câu hỏi tự nhiên rơi về 0 dòng — đã dùng danh sách từ đã lọc ở `storage/comprehensive.py`; (3) thiếu `auto_locked` trong response danh sách tài khoản (như mục Quản trị ở trên).
- **Dọn mã chết:** xoá `generate_password`, `Principal.can_access_category/document/classification`, `source_file_name`, `_extract_authority_phrases`, `OVERLAP_LEXICAL_THRESHOLD`, lớp `Provenance` không dùng và tệp rỗng `store.py` ở thư mục gốc.
- **Kiểm chứng:** Backend `pytest` (**558 passed, 1 skipped** với PostgreSQL), `ruff` sạch, `mypy` sạch (`123` file); Frontend `vitest` (**172 passed / 29 tệp**), `tsc --noEmit`, `eslint --max-warnings=0`, `vite build` đều đạt. Đo trước/sau trên dữ liệu thật: exact channel của câu hỏi tự nhiên từ `0` lên `110`/`134` dòng; `5.700.000` từ `['5','700','000']` thành một token; `auto_locked` từ thiếu thành `true`.
- **Giới hạn đã biết:** corpus thật không có văn bản bảng lương và không có cặp "Nơi nhận" vừa mâu thuẫn, nên 3 fix (tác động số liệu, lọc "Nơi nhận", biến thể gạch nối) được chứng minh bằng test đơn vị chứ chưa đo được trên dữ liệu thật.

## Bắt buộc HTTPS mạng LAN, chặn nội dung chủ động PDF & gỡ bỏ hoàn toàn Tauri (29/11/2026 — ADR-012)

- **Bắt buộc HTTPS (TLS 1.2+) cho mọi bản triển khai LAN (không tùy chọn HTTP):** bổ sung `backend/app/tls.py` (không thêm dependency ngoài, gọi trực tiếp OpenSSL `libcrypto` đi kèm Python) tự tạo và xoay vòng bộ Local LAN CA + chứng chỉ máy chủ ECDSA P-256 có đủ `SAN` (IP LAN hiện tại, `127.0.0.1`, `::1`, `localhost`, tên máy) trong `secrets\tls\`, hoặc nạp cặp PEM cơ quan qua `EVIDENCE_TLS_CERTFILE`/`EVIDENCE_TLS_KEYFILE`; bổ sung Pure ASGI middleware `_TransportSecurityMiddleware` (`backend/app/main.py`) trả mã `426 HTTPS_REQUIRED` cho yêu cầu không qua HTTPS và gắn `Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy`; cập nhật bắt buộc HTTPS trên `deploy/lan-portable/`, `deploy/portable/`, `scripts/start-local-stack.ps1 -Lan` và thêm `deploy/lan-portable/tools/Trust-LAN-CA.bat`.
- **Chặn nội dung chủ động PDF chỉ đọc & gắn CSP đầu ra:** bổ sung `inspect_pdf_active_content()` trong `backend/app/documents/provenance.py` chặn `/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA` và `/OpenAction`/`/AA` nguy hiểm (kể cả giải mã hex-escape `#XX` và `/ObjStm` nén `FlateDecode`) với mã `PDF_ACTIVE_CONTENT_FORBIDDEN` (`HTTP 422`), giữ nguyên byte gốc (bảo toàn `SHA-256`, chữ ký số, metadata và lớp chữ OCR `Tr=3`); gắn `Content-Security-Policy` cấm script cho toàn bộ endpoint trả `application/pdf`.
- **Gỡ bỏ hoàn toàn `src-tauri/` và mã desktop Orb:** xóa toàn bộ thư mục `src-tauri/`, `frontend/src/desktop/bridge.ts`, `DesktopOrb.tsx`, `ChatAgentDock.tsx`, các nhánh Tauri/Orb trong `frontend/`, các origin `tauri://` khỏi CORS mặc định và `-LaunchDesktop` trong `scripts/start-local-stack.ps1`; chuẩn hóa 100% Web LAN.
- **Kiểm chứng (29/11/2026):** Backend `ruff check`, `mypy` (`123` file), `pytest` (`404 passed, 77 tích hợp PG skip khi chưa đặt EVIDENCE_TEST_DATABASE_URL`, gồm `test_tls.py` và `test_pdf_security.py` kiểm chứng cả 12 PDF Nghị định thật); Frontend `eslint` (`0` cảnh báo), `vitest` (`141 passed`), `vite build`; `validate_no_literal_runtime_paths.py`, `validate_migrations.py`, `export_openapi.py --check`, `polarity_tests.py`, `temporal_graph_tests.py` và kiểm cú pháp PowerShell AST (`4` file `.ps1`) đều đạt.

## Nâng cấp Rà soát mâu thuẫn, So sánh văn bản, Chọn văn bản thông minh & Quản lý lịch sử quét (29/11/2026)

- **Chống mất dấu tiếng Việt dùng chung & chuẩn hóa diễn giải:** bổ sung `has_valid_vietnamese_diacritics()` (`backend/app/synthesis/checks.py`) hậu kiểm đầu ra AI ở cả **Rà soát mâu thuẫn** (`conflicts/ai_screen.py`) và **So sánh văn bản** (`comparison/summarize.py`); giữ tên cơ quan **tiếng Việt có dấu** trong `conflicts/detector.py` thay vì rò rỉ chuỗi bỏ dấu.
- **Tăng độ chính xác & tốc độ rà soát mâu thuẫn:** lọc bỏ các đoạn khuôn mẫu pháp lý chung theo thể thức VBQPPL (*Quốc hiệu / Tiêu ngữ*, *Lời dẫn VBHN*, *Căn cứ ban hành*, *Hiệu lực & Trách nhiệm thi hành*, *Nơi nhận*, tiêu đề `Điều` đơn lẻ không có thân điều khoản), mở rộng từ dừng pháp lý, siết ngưỡng báo chồng chéo (`overlap`), đưa tiêu đề văn bản vào prompt AI sàng lọc, suy luận cơ quan ban hành từ hậu tố số hiệu (`conflicts/precedence.py`), hỗ trợ lọc điều khoản theo chủ đề trọng tâm (`topic_query`) và ghi tiến độ `progress_done` ngay sau mỗi lần gọi AI (`conflicts/worker.py`).
- **Tô màu điểm xung đột & hiển thị phân tích AI:** bổ sung `frontend/src/components/conflictHighlight.ts` tô màu không chồng lấn 5 nhóm màu đạt chuẩn WCAG AA (*trích dẫn AI*, *thời hạn/ngưỡng số*, *nghĩa vụ/cấm/cho phép*, *cơ quan thẩm quyền*, *cụm trùng lặp*) kèm thanh chú giải 1 dòng và khối **Phân tích từ AI** (`signals_json.ai_screen.summary_vi`) trên `ConflictFindingCard` và `ConflictTriagePanel`.
- **Duyệt kho văn bản thông minh (không cần nhớ số hiệu) & quản lý lịch sử lượt quét:**
  - Thêm API tôn trọng tuyệt đối RLS + 4 cấp độ mật: `GET /api/v1/documents/browse`, `GET /api/v1/documents/{document_id}/related` (`backend/app/documents/browse.py`, `api/v1/user.py`), `DELETE /api/v1/conflicts/scans/{run_id}` và `POST /api/v1/conflicts/scans/cleanup` (`conflicts/store.py`, `api/v1/conflicts.py`), đồng bộ `docs/openapi.json`.
  - Tạo `frontend/src/components/DocumentBrowser.tsx` dùng chung cho cả **Rà soát mâu thuẫn** (3 chế độ: *Chọn trực tiếp 2–20 văn bản*, *Tìm nhanh theo chủ đề*, *Quét theo 1 danh mục* kèm đếm trước số văn bản và tự ẩn bộ lọc loại văn bản trùng tên danh mục) và **So sánh văn bản** (kèm gợi ý văn bản liên quan cho Vế B).
  - Làm gọn **Lượt quét gần đây** (mặc định 5 lượt mới nhất trong hộp cuộn `max-height: 320px`, có nút *Thu gọn / Xem tất cả*, hiển thị rõ *Danh mục / Chủ đề / Văn bản* đã quét ở cả lịch sử lẫn **Chi tiết lượt quét**, cùng nút **Xóa** từng lượt và **Dọn lịch sử** an toàn, chặn xóa lượt đã gắn đề xuất sửa đổi).
- **Kiểm chứng (29/11/2026):** Backend `ruff check app tests`, `mypy app` (`122` file), `export_openapi.py --check`, `validate_no_literal_runtime_paths.py`, và `pytest` (`105 passed` cho bộ rà soát mâu thuẫn/thứ bậc/so sánh/duyệt kho); Frontend `npm run lint` (`0` cảnh báo), `npm test` (`143 passed`) và `npm run build` đều đạt.

## Cải tiến giao diện đồng nhất, 2 bộ màu tùy chọn & chữ đỏ cho độ mật (29/11/2026)

- **2 chủ đề màu sắc tùy chọn (`tokens.css`, `themeStore.ts`):** người dùng tự chuyển đổi 1 chạm giữa **Xanh Công Vụ (`civic`, mặc định)** và **Xanh Ngọc & Giấy Ngà (`archival`)** qua 2 nút biểu tượng gọn ngay trong Menu tài khoản (hoặc trước khi đăng nhập), lưu qua `localStorage` không chớp màu khi tải lại.
- **Chữ màu đỏ nhất quán cho độ mật:** toàn bộ nhãn, badge, banner, bộ lọc và hộp chọn `Mật`, `Tối mật`, `Tuyệt mật` dùng chữ màu đỏ (`#b91c1c` / `#991b1b` / `#7f1d1d`) đạt chuẩn tương phản WCAG AA/AAA (`contrast.test.ts` kiểm tra tự động cả 2 theme).
- **Bố cục Sidebar trái thu gọn được + Topbar tối giản:** hợp nhất điều hướng *Tra cứu & Phân tích* và *Quản trị & Kiểm duyệt* theo đúng vai trò vào Sidebar trái thu gọn được; Topbar gọn sạch kèm Menu tài khoản thả xuống (*Cấp độ mật*, *Giao diện màu sắc*, *Đổi mật khẩu cá nhân*, *Đăng xuất*); trang *Tìm kiếm văn bản* có cột lọc cố định trái + thanh chọn chế độ 1 chạm; trang *Tài khoản & Phân quyền* dạng bảng lọc nhanh + khung chỉnh sửa (đã nâng cấp đồng bộ khung `100dvh`, Topbar `54px`, chân trang 1 dòng và bộ lọc trái `236–300px` ngày 05/12/2026).
- **Kiểm chứng Frontend (29/11/2026):** `npm run lint` (`0` lỗi/cảnh báo), `npm test` đạt **27 file / 143 passed**, `npm run build` thành công, `validate_no_literal_runtime_paths.py` sạch.

## Bảo mật 4 cấp độ mật, RLS, chuẩn hóa tiếng Việt & nâng cấp icon (28/11/2026)

- **Phân cấp độ mật 4 bậc & kiểm soát truy cập ở tầng CSDL (`0020`–`0022`):** áp dụng 4 bậc độ mật tài liệu và mức thẩm quyền tài khoản (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`), hạn hiệu lực clearance, lọc *No Read Up* trên mọi kênh tìm kiếm/hỏi đáp/so sánh/rá soát mâu thuẫn/hiệu lực, phân vùng partial HNSW theo `classification_rank`, PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY` (`app_current_user_id()`, `app_document_readable()`), thu hồi phiên và `ResultSetStore` ngay khi hạ bậc mật.
- **Mã hóa tệp nguồn & ngưỡng AI cục bộ:** áp dụng Envelope Encryption (`AES-256-GCM`) cho PDF/tệp gốc lưu mới (`enc_version=1`, giữ tương thích ngược `enc_version=0`), AI High-Water Mark, ép `ephemeral` và che log khi phiên chạm tài liệu `>= Mật`, cùng `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3` (mặc định dùng AI cục bộ cho cả 4 cấp, cấu hình được). Chi tiết xem [phương án bảo mật](phuong-an-bao-mat-va-phan-cap-do-mat.md).
- **Giữ kiểm soát danh mục tra cứu theo ABAC, chuẩn hóa tiếng Việt & nâng cấp icon:** giữ khối **Danh mục được tra cứu** (`users.all_categories = false` mặc định trong `0020`, `0022` chỉ mở rộng view `authorized_categories` khi bật `all_categories = true`, giữ `review_category_ids` cho **Thẩm định nguồn** `REVIEWER` và ngoại lệ `explicit_acl_only`), chuẩn hóa 100% tiếng Việt (tên vai trò theo `roleLabels.ts`, nhật ký, nhãn cơ quan trong thứ bậc hiệu lực), ẩn tab **Thẩm định mâu thuẫn** với tài khoản không có vai trò `REVIEWER` (`canReview`, API backend `require_document_reviewer` vẫn chấp nhận `CURATOR`/`REVIEWER`), bổ sung chọn tài liệu ở màn hình hiệu lực và đóng gói offline bộ icon `lucide-react` (`^1.83.0`).
- **Bảo mật quản trị & tối ưu tìm kiếm dưới RLS (`0023`–`0024`) + rà soát thực nghiệm & đồng bộ tài liệu (02/12/2026):** nâng tổng số lên **24 cặp migration** (`0001`–`0024` với `0023_admin_safeguards` và `0024_rls_search_performance`); rà soát toàn bộ luồng AI cục bộ/UI/dead code và đồng bộ toàn diện tài liệu VI/EN.
- **Kiểm chứng gần nhất (02/12/2026, không đặt `EVIDENCE_TEST_DATABASE_URL`):** Backend đạt `ruff check app tests` sạch, `mypy app` sạch trên **123** file nguồn, `pytest` đạt **517 passed, 98 skipped** (98 kiểm thử PostgreSQL tích hợp bỏ qua khi không đặt `EVIDENCE_TEST_DATABASE_URL`); Frontend đạt `npm run lint` (0 lỗi/cảnh báo), `tsc --noEmit && vite build` sạch và Vitest **29 tệp / 176 passed**; `export_openapi.py --check`, `validate_migrations.py` (**24** cặp), `validate_no_literal_runtime_paths.py`, `evaluation/search_eval/self_test.py` (**27** test), `polarity_tests.py` (**4** case) và `temporal_graph_tests.py` đều đạt. (Mốc chạy PostgreSQL 18.6 + `pgvector` trước đó vào 28/11/2026 đạt `451 passed, 1 warning`.)

## Hỏi đáp hai khung và gói Portable (11/11/2026)

- Màn hình Hỏi đáp chia hai khung: lịch sử câu hỏi/trả lời của phiên hiện tại ở bên trái, câu trả lời và căn cứ ở bên phải. Danh sách căn cứ tự tính số thẻ vừa chiều cao khung và tính lại khi đổi kích thước; bấm `[n]` trong câu trả lời để cuộn đến căn cứ tương ứng và đánh dấu thẻ đó.
- Quan hệ hiệu lực cấp Điều/Khoản/Điểm hỗ trợ thay thế, sửa đổi, bổ sung và bãi bỏ; cán bộ được phân quyền duyệt đề xuất, xác nhận ngày áp dụng riêng. Tra cứu có thể chọn ngày để xem trạng thái tại thời điểm đó. Ngày hiệu lực của quan hệ thay thế có thể lùi về trước; ghi chú cảnh báo màu vàng cho biết tình trạng cấp nút chưa được xác minh hoặc ngày truy vấn vượt ngày dữ liệu.
- Bản đóng gói Windows LAN Portable đợt đó gồm 105 văn bản và 7.447 vector. Bản đóng gói này đã ngừng phát hành và không còn được đóng gói lại từ source hiện tại.
- Mã nguồn được mô tả tại commit `861fa34`. Số liệu G5 ở phần lịch sử bên dưới dùng DB thử nghiệm cũ.

## Tinh chỉnh đề xuất và phạm vi node cho hiệu lực cấp Điều/Khoản/Điểm (11/11/2026)

- **Phân biệt `replace` và `modify`, bảo toàn `source_path`/`target_path`** (`backend/app/effectivity/extract.py`, `store.py`, `node_paths.py`):
  mẫu câu chủ động/bị động thay thế đơn vị cụ thể ("Điều X thay thế Điều Y", "Thay thế khoản 2 Điều 4 như sau",
  "Quy định tại Điều 5 thay thế quy định tại Điều 3", Phụ lục, Mẫu) tạo đề xuất `action="replace"`, `scope="node"`,
  giữ đủ cả `source_path` và `target_path`; chỉ hạ xuống `modify` khi câu là `thay thế (cụm )từ`. Hai đề xuất thay thế
  cùng một đích từ hai nguồn hoặc hai ngày khác nhau đều được giữ lại qua khóa phân biệt (`|src=...|from=...`).
- **Ngày hiệu lực riêng của từng mục**: mỗi mục sửa đổi/thay thế/bãi bỏ ưu tiên đọc `"từ ngày D"` trong chính lời dẫn
  của mục đó (bỏ qua phần trích dẫn trong ngoặc kép và phần sau `"như sau"`), không có mới dùng `effective_from` của cả
  văn bản; nếu một mục nêu nhiều ngày khác nhau thì để `valid_from=None` để người duyệt nhập.
- **Tách nhiều đích trong cùng câu**: câu dạng `"Điều 5 và Điều 6 thay thế Điều 3 và Điều 4"` hoặc `"khoản 1 và khoản 2 Điều 4"`
  được tách thành một đề xuất riêng cho từng đơn vị đích, giữ nguyên nhóm nguồn (`"Điều 5 và Điều 6"`).
- **Thay thế một phần không nêu Điều cụ thể**: câu `"Thay thế một phần / một số điều của Thông tư X"` (khi các khoản con
  chưa bao phủ qua `covered_by_items`) tạo bản nháp `replace` với `scope="node"` và `target_path=None` (độ tin cậy `0.7`,
  khóa `|partial`); hệ thống chặn phê duyệt (`RELATION_TARGET_REQUIRED`) cho đến khi người duyệt gắn `target_node_id`.
- **Phạm vi `node` cho `modify` và `repeal_partial`** (`extract.py`, `store.py`, `storage/chat_retrieval.py`, `storage/comprehensive.py`):
  khi câu nêu rõ Điều/Khoản/Điểm đích ("Sửa đổi khoản 2 Điều 4 của Thông tư X", "Bãi bỏ Điều 3 của Thông tư X"), quan hệ
  mang `scope="node"` và gắn vào nút đích. Sau khi duyệt, nút bị bãi bỏ nhận trạng thái `repealed` (`verified`, ẩn khỏi
  kết quả tìm kiếm mặc định qua `lookup_visibility.py`), nút bị sửa nhận `modified` (`unverified`); nhãn quan hệ và nhóm
  văn bản trong tìm kiếm toàn diện/chat vẫn tính các quan hệ cấp nút này.
- **Kiểm thử**: bộ kiểm thử backend đạt **312 passed** với PostgreSQL (`277 passed, 35 skipped` khi không đặt `EVIDENCE_TEST_DATABASE_URL`),
  bổ sung kiểm thử đơn vị trong `backend/tests/test_effectivity_rules.py` và kiểm thử tích hợp PostgreSQL trong
  `backend/tests/test_effectivity_node_scope_pg.py`.

## Quản lý văn bản (09/11/2026)

- Admin Portal có danh sách lọc và phân trang, chi tiết phiên bản, sửa metadata/OCR,
  xử lý lại, gửi duyệt và quản lý trạng thái tra cứu theo quyền. Xem
  [hướng dẫn quản lý văn bản](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md#quản-lý-văn-bản).
- Migration `0016` giữ dữ liệu cũ và thêm trạng thái tạm ngừng, phiên bản hiệu chỉnh,
  nhật ký OCR và bộ đếm vô hiệu hóa cache tra cứu. Kiểm thử với PostgreSQL 18.6 và
  pgvector 0.8.7 trên dữ liệu hư cấu, gồm nâng cấp giữ nguyên hash và vector cũ.
- `verify.ps1` đạt 12/12 bước, backend 295 kiểm thử và frontend 94 kiểm thử đạt.
  Chrome kiểm tra cổng Admin tại 360, 768 và 1280 px. Chưa đo chất lượng truy xuất
  trên bộ dữ liệu và model AI của máy nhà. OCR Tesseract trên tài liệu scan thật cũng
  chưa được kiểm chứng trong môi trường này.
- Quan hệ hiệu lực cấp nút bị ảnh hưởng bởi bản hiệu chỉnh được đưa lại vào hàng đợi
  duyệt. API hỗ trợ xác định nút đích, còn giao diện Hiệu lực chưa có bộ chọn nút đích.

## Diễn giải AI và PDF scan OCR (08/11/2026)

Báo cáo: [evidence/2026-11-08-ai-ocr/REPORT.md](evidence/2026-11-08-ai-ocr/REPORT.md).

- Diễn giải AI (`synthesis/focus.py`, `focused.py`, `checks.verify_claim`): tách vấn đề hỏi và nội
  dung; chỉ khoản đủ nội dung và đúng vấn đề được diễn giải; vấn đề “chặt” (phạt, thời hạn, thẩm
  quyền, điều kiện, hiệu lực…) không có khoản thì trả lời “chưa tìm thấy”, không gọi model. Mỗi ý
  qua các lớp kiểm từ ngữ (sự kiện, chủ đề, mức hỗ trợ, phủ định/ngoại lệ/điều kiện, hiệu lực,
  trùng); sai số/ngày/Điều là loại. Giao diện `AiAnswerView`: câu trả lời trước, căn cứ hỗ trợ sau.
- OCR (`documents/ocr.py`, migration `0015`): Tesseract qua cấu hình, chẩn đoán từng trang, tự xoay
  trang; reviewer xác nhận từng trang trước khi chữ OCR thành căn cứ; parser không tách dòng xuống
  hàng “Điều N của …” thành Điều mới. Đã thử 5 nghị định scan thật qua HTTP.
- `verify.ps1` 12/12: backend 257 passed, frontend 60 passed. 50 câu G5: R@toàn bộ 0,960 (không đổi).

## Tra cứu của USER sau rà soát 08/11/2026

Báo cáo: [evidence/2026-11-08-user-lookup/REPORT.md](evidence/2026-11-08-user-lookup/REPORT.md).

- Hỏi đáp chạy trên bộ kết quả G2 (câu có số hiệu/Điều giữ tra cứu tham chiếu); mức liên quan theo
  cụm từ (`storage/relevance.py`): `direct`, `related`, `weak`; danh mục liệt kê văn bản là “chỉ nhắc
  đến”. Câu trả lời có cấu trúc viết từ siêu dữ liệu (`workflow/chat_answer.py`), mỗi văn bản một thẻ,
  trích đoạn nguyên văn ≤ 520 ký tự, mở rộng được. Diễn giải AI là nút riêng (G4, `only_relevant`).
- Một trang “Tìm kiếm văn bản” trên G2 (bỏ trang “Tìm toàn diện”); `GET /api/v1/search` giữ cho tương thích.
- `GET /api/v1/citations/{id}/original`: tệp đã nạp (PDF, kể cả scan) hoặc tệp Word/TXT gốc, kiểm ACL và
  SHA-256. Giao diện mở PDF ở tab riêng tại trang, tải Word/TXT đúng định dạng; bỏ PDF nhúng.
- RRF, ngưỡng theo nghĩa 0,8, rerank tắt: không đổi. 50 câu G5: R@toàn bộ 0,960 (không đổi), MRR@10
  0,780 → 0,792, NDCG@10 0,589 → 0,629, R@10 0,865 → 0,851–0,865 (dao động của bước `expand`).
- `verify.ps1` 12/12: backend 239 passed, frontend 57 passed.

## Thành phần đã triển khai

| Hạng mục | Vị trí chính | Trạng thái |
|---|---|---|
| Xác thực, RBAC/ACL, phân cấp độ mật & vòng đời tài khoản | `backend/app/auth_acl/`, `admin_services.py`, `api/v1/auth.py`, `admin.py`, `0020`–`0023`, `0025` | scrypt, khóa sau 5 lần sai, buộc đổi mật khẩu, `resolve_token` 1 truy vấn (thu hồi 0 giây, giãn `last_activity_at` 30 s), clearance 4 bậc (`0..3`), mặc định `all_categories = false` |
| Danh mục và ngoại lệ ACL | `admin_services.py`, Admin Portal, `0020`, `0022`, `0023` | CRUD danh mục, xóa mềm thu hồi ACL & tái sử dụng mã; giữ **Danh mục được tra cứu** (`category_acl`) và `review_category_ids` cho `REVIEWER`; ngoại lệ `explicit_acl_only` / `document_acl` |
| Nạp PDF, chống trùng, duyệt nguồn & bảo vệ PDF | `documents/`, `documents/provenance.py`, Admin Portal | Nạp theo lô tuần tự (tối đa 50 tệp/lô, `32 MB`/tệp); quét chỉ đọc chặn nội dung chủ động (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`...) giữ nguyên `SHA-256` & lớp OCR `Tr=3`; trùng byte bị chặn (409), trùng nội dung cảnh báo trong phạm vi `<= clearance_rank`; tách `CURATOR`/`REVIEWER`; 12 loại văn bản; gắn độ mật `<= clearance_rank` |
| Nạp Word và TXT | `documents/convert.py`, migration `0008` | `.docx`, `.doc` (Word 97–2003, đọc bảng đoạn văn), `.txt` (UTF-8/UTF-16/cp1258) được vẽ thành PDF có lớp chữ, cùng đầu vào cho cùng PDF (chống trùng vẫn đúng). Tệp gốc lưu ở `sources/` kèm `source_format`, `source_file_sha256`. Không có OCR cho Word chỉ chứa ảnh; không hỗ trợ RTF/HTML đổi đuôi `.doc` |
| Nạp hàng loạt theo cây thư mục | `scripts/import_official_corpus.py`, `test-data/` | Mỗi thư mục là một danh mục; dry-run trước; chạy lại không nạp trùng. Xem `test-data/README.md` (lưu ý `--no-remote` cũ) |
| Tìm kiếm văn bản & Tìm toàn diện | `storage/search.py`, `comprehensive.py`, `relevance.py`, `unicode_norm.py`, `0024`–`0026` | Chuẩn hóa `vietnamese-tone-v4`, stored `tsvector` + GIN, bảng IDF `corpus_term_df`, dẫn chiếu 2 chiều, RRF có trọng số theo ý định, từ điển `concept_terms` đã duyệt + tùy chọn mở rộng AI `ai_expand` (tắt mặc định), lọc `clearance_rank` + RLS, giới hạn đếm 8.000 khoản, `EVIDENCE_SEARCH_SLOTS=8` |
| Truy xuất căn cứ cho chat | `storage/authorized_search.py`, `chat_retrieval.py`, `embeddings.py` | Kênh ứng viên có giới hạn, `EMBED_TEXT_CHARS=2000`, partial HNSW (`m=16, ef_construction=128`) theo `classification_rank`, cache embedding single-flight + LRU, RLS `app_document_readable`, High-Water Mark & `EVIDENCE_MAX_AI_CLASSIFICATION_RANK`, `statement_timeout` (`8000 ms`) |
| Pipeline cố định | `workflow/fixed_pipeline.py` | Analyze → Retrieve → Validate → Explain; quy tắc hiệu lực phương án C (ADR-006) |
| AI cục bộ / LAN (Local-only) | `model_registry/`, `workflow/ai_selection.py` | Chỉ chạy `LOCAL` (`ollama_local` mặc định `think=False`, `vllm_local`, `llama_cpp_local`, `openai_compatible` `/v1` trên loopback hoặc `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`); dùng chung `httpx.AsyncClient`, `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`; token tùy chọn `EVIDENCE_LOCAL_AI_TOKEN`; tạm bỏ qua model không kết nối được 60 s (ADR-011) |
| So sánh văn bản, Rà soát mâu thuẫn & Từ điển khái niệm | `comparison/`, `conflicts/`, `effectivity/`, `ConceptDictionaryPanel.tsx`, `DocumentComparePage.tsx`, `ConflictReviewPage.tsx` | 3 chế độ so sánh, 23 quy tắc thứ bậc mặc định, quét nền `ConflictScanWorker` lọc theo `clearance_rank`, tab **Thẩm định mâu thuẫn** & **Từ điển khái niệm** (`REVIEWER`, tách bạch người đề xuất/duyệt, `scripts/seed_legal_abbreviations.py`) |
| OCR AI theo yêu cầu | `documents/page_text.py`, `documents/ocr_ai_jobs.py`, `ollama_local.py` | Đọc ảnh từng trang qua Ollama vision loopback (tắt mặc định `EVIDENCE_OCR_AI_ENABLED=false`) |
| Bộ nhớ phiên, `StateStore` & SSE | `memory/service.py`, `state_store/`, `main.py`, `EvidenceChat.tsx` | Thuần RAM (`MemoryStateStore` hoặc tùy chọn `RedisRamStateStore` qua `EVIDENCE_STATE_STORE_URL` tắt RDB/AOF cho đa worker), giới hạn cấu hình (`2000`/`2000`/`1000`), tự ép `ephemeral` & che log khi chạm bằng chứng `>= Mật` |
| Trích dẫn và PDF gốc | `storage/citations.py`, `documents/provenance.py`, `encryption.py`, `original_response.py` | Envelope Encryption (`AES-256-GCM`, tương thích ngược `enc_version=0`), `_PublicPdfCache` chỉ cache tài liệu `rank = 0`, header `Content-Security-Policy` cấm script, kiểm lại `app_document_readable`, `can_export`, provenance, span và SHA-256 |
| Nhật ký kiểm toán chuỗi băm | `audit.py`, `audit_batch.py`, `0021` | `AuditBatchWriter` gom lô trong 1 transaction (`pg_advisory_xact_lock`), **fail-closed `503 AUDIT_UNAVAILABLE`** cho `rank >= 1`; tự làm mới & nút **Làm mới nhật ký** trên UI; kiểm chuỗi chạy ngoài event loop |
| Giao diện & Biểu tượng offline (100% Web) | `frontend/src/`, `styles.css`, `ClassificationBadge.tsx` | Chuẩn hóa 100% tiếng Việt, 2 bộ màu tùy chọn, khung khóa `100dvh` thống nhất (sidebar/topbar/bộ lọc dính chuẩn), đóng gói offline `lucide-react` (`^1.83.0`); đã gỡ bỏ bản desktop Tauri (ADR-012) |
| Bảo mật truyền tải HTTPS & Triển khai sản xuất | `backend/app/tls.py`, `main.py`, `deploy/lan-portable/`, `deploy/r760-production/` | Tự tạo/xoay vòng Local LAN CA + cert ECDSA P-256 (hoặc PEM riêng), `426 HTTPS_REQUIRED` + HSTS (ADR-012); bộ mẫu sản xuất 1–2 server Dell R760 Windows Server 2025 |

Quyết định kiến trúc: `docs/architecture-decisions/ADR-000` … `ADR-012`. Vận hành tìm
kiếm và chat: `docs/search-v1-runbook.md`.

## Kiểm chứng gần nhất (06/11/2026)

- Sau khi thêm Word/TXT: `verify.ps1` đạt 12/12 (backend **193 passed** với
  PostgreSQL thật, frontend **73 passed**, `ruff`/`mypy` sạch, 8 cặp migration, OpenAPI cập nhật).
- Bộ chuyển đổi chạy trên 242 tệp `.doc`/`.docx` thật không lỗi (2 tệp `.doc` thực chất là HTML bị từ chối
  rõ ràng); văn bản trích từ `.doc` khớp bản Word tự xuất ở mức 99,9% (3 tệp đối chiếu); không phát hiện
  tệp mã hóa chữ cũ (TCVN3/VNI).
- HTTP thật (uvicorn, DB tạm): xem trước và tạo bản nháp từ `.docx`, `.doc`, `.txt`; từ chối đúng
  (`INVALID_PDF_MAGIC`, `UNSUPPORTED_FILE_TYPE`, `DOCUMENT_TEXT_EMPTY`, `TXT_ENCODING_UNSUPPORTED`); nạp lại
  cùng tệp bị chặn `DUPLICATE_PDF_HASH` giữa hai tiến trình khác nhau; duyệt TXT, tìm thấy qua tìm kiếm,
  mở PDF trích dẫn đúng.

## Kiểm chứng ngày 05/11/2026

- Backend: **193 passed** với PostgreSQL 18.6 thật (schema tạm), không skip; `ruff`,
  `mypy`, kiểm OpenAPI, cặp migration (7) đạt.
- Frontend: **73 passed** (14 file), `eslint` 0 cảnh báo, `vite build` đạt.
- HTTP thật qua uvicorn (schema tạm, dữ liệu HƯ CẤU): đăng nhập, tìm kiếm, SSE, 35 lượt
  chat liên tiếp, 20 health đồng thời, đăng xuất thu hồi token; không lỗi.
- Giao diện: chụp Chrome headless với backend thật — hỏi đáp ở 1024/1366/1920 px, tìm
  kiếm ở 1024/1366 px, các tab Admin Portal ở 1366 px; không tràn ngang, không lỗi console.
- Gói chạy sẵn (`scripts/package-portable.ps1`, 06/11/2026): thư mục tự chứa, sạch, chép sang
  máy khác chạy `start.cmd`; chi tiết và phạm vi kiểm chứng ở `deploy/windows/README.md`.
- Chế độ LAN (`start-local-stack.ps1 -Lan`, 06/11/2026): backend phục vụ bản web cùng
  origin, nghe `0.0.0.0`. Đã kiểm qua IP LAN của chính máy dev: trang hiển thị đủ (Chrome
  headless), tài nguyên băm tên được cache, đăng nhập/danh mục/tìm kiếm/đăng xuất đạt,
  đường dẫn thoát thư mục trả 404, PostgreSQL không truy cập được qua IP LAN. **Chưa kiểm
  từ máy khác** (tường lửa chưa mở vì cần quyền quản trị). Từ 29/11/2026 chế độ này bắt buộc HTTPS (ADR-012).
- Vỏ desktop Tauri thời điểm đó: 17 test đạt; build release lại 05/11, mở được cửa sổ
  “Evidence RAG”; chưa tạo/ký bộ cài NSIS. **Vỏ desktop Tauri đã bị gỡ bỏ hoàn toàn ngày 29/11/2026** (ADR-012); mục này chỉ còn giá trị lịch sử.

Số đo kỹ thuật (HƯ CẤU, 100.000 node, máy dev): truy xuất chat 0,15–0,35 s; tìm kiếm từ
khóa hẹp khoảng 0,1 s; không kết quả 15–40 ms; từ có trong 99% khoản 1,1–1,3 s (đã chạm
giới hạn đếm). Đây không phải số trên máy Windows đích hay chất lượng nghiệp vụ.

## G0: cây Điều/Khoản/Điểm và neo nhiều trang (07/11/2026)

Thiết kế chốt: [thiet-ke-tra-cuu-hieu-luc.md](thiet-ke-tra-cuu-hieu-luc.md) (G0 → G5).

- Khoản vắt qua trang được neo vào nhiều đoạn nguồn, mỗi trang một đoạn, theo thứ tự đọc
  (`node_source_spans`, migration `0009`); lời trích vẫn khớp từng ký tự với PDF. Duyệt văn bản và
  mở trích dẫn kiểm mọi đoạn (`node_source_text_valid`); đường tìm kiếm kiểm đoạn đầu.
- Dòng lặp lại (ví dụ "Điều 5") được đặt theo thứ tự đọc khi nó nối liền khoản trước; nếu không
  nối liền thì chỉ nhận khi duy nhất trong trang.
- Ghi parent_id (Chương → Mục → Điều → Khoản → Điểm), page_end, path có cấu trúc và
  citation_label ("Điểm a khoản 2 Điều 5"); nhãn này hiện trên thẻ căn cứ, kết quả tìm kiếm, trích dẫn.
- Khoản dài hơn 4.000 ký tự được chia "(phần N)" để một lượt hỏi đáp không vượt giới hạn bộ nhớ phiên.
- Trang có lớp chữ gần như không dấu (OCR dở của máy quét) tạo tác vụ rà soát
  page_N_text_layer_suspect; không chặn duyệt.
- Giới hạn chữ mỗi văn bản thành cấu hình EVIDENCE_MAX_DOCUMENT_CHARACTERS (mặc định 2.000.000);
  tiến trình đọc PDF không gửi hộp ký tự về nữa (giảm bộ nhớ).
- scripts/rebuild_node_tree.py: dựng lại cây cho bản nháp và bản chờ duyệt (chạy thử, rồi --apply);
  dữ liệu cũ không lưu chữ trang được đọc lại từ PDF gốc. Không đụng bản đã duyệt.

Kiểm chứng: backend **193 passed** (PostgreSQL thật, gồm chạy xuống rồi lên lại cả 9 migration),
ruff/mypy sạch. Nạp và duyệt 293 văn bản thử vào DB tạm: **286 duyệt được** (trước G0: 14),
0 khoản không neo được trong 21.724 khoản, 2.553 khoản nhiều trang, khoản dài nhất 4.486 ký tự. 7 văn
bản không duyệt được vì có trang cần OCR (DOCUMENT_TEXT_NOT_READY), đúng quy tắc. HTTP thật: tìm
bằng cụm từ nằm ở trang thứ hai của khoản ra đúng "Khoản 1 Điều 1" (trang 4); mở trích dẫn trả đủ
lời trích hai trang và PDF; lượt hỏi đáp chạy bình thường. DB dev: 12 phiên bản cũ đọc lại từ PDF,
648 khoản không neo được còn 0 (sao lưu trước ở .agents/backup-2026-11-07-g0/).

Chưa làm trong G0 (theo thiết kế, thuộc G1 trở đi): hiệu lực, nhóm văn bản, tìm theo nghĩa, tổng hợp.

## G1.0: chính sách gọi model theo giai đoạn (07/11/2026 — phần Hybrid Auto/API đã bỏ ở v1.6.0)

> **Lưu ý:** Chế độ `API`, Hybrid Auto (`escalation_profile_id`), trần chi phí và `external_ai_used` ghi ở mục lịch sử này đã được loại bỏ hoàn toàn trong bản `1.6.0` (28/11/2026, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.md)) qua migration `0019_local_only_cleanup.sql`.

Quyết định gốc: [ADR-007](architecture-decisions/ADR-007-stage-policy-hybrid-auto.md) (thay "tối đa 2 lượt LLM").

- Migration `0010_ai_policy`: `stage_policies` (số lần gửi 1–10, token ra, thời gian chờ, đồng thời theo
  chế độ và giai đoạn) và `ai_usage_events` (không lưu nội dung). Thiếu chính sách thì vẫn dùng
  `LLM_ATTEMPT_BUDGET` (mặc định 2).
- `LOCAL` = Local Only: tuyến LOCAL không nhận hồ sơ nâng cấp; hồ sơ `public` bị từ chối. Đây là chế độ
  duy nhất còn lại từ `1.6.0`.
- Phần đã bị bỏ: chế độ `API` (Hybrid Auto), hồ sơ nâng cấp, giá/trần chi phí, `ai_limited` và
  `external_ai_used`, cùng các ô tương ứng trong Admin Portal. `POST /api/v1/admin/model-registry/policies`
  vẫn tồn tại nhưng chỉ còn cấu hình chính sách theo giai đoạn (số lần gửi, token ra, thời gian chờ, đồng thời)
  cho chế độ `LOCAL`.

Kiểm chứng: `verify.ps1` đạt 12/12 (backend **206 passed** với PostgreSQL thật, gồm
`test_ai_policy.py` và kiểm tuyến nâng cấp/chính sách/trần chi phí trên DB; frontend **74 passed**,
`ruff`/`mypy`/`eslint` sạch, 10 cặp migration, OpenAPI cập nhật). HTTP thật (schema tạm, dữ liệu HƯ CẤU):
tìm kiếm, SSE, 5 lượt chat liên tiếp, 20 health đồng thời, đăng xuất thu hồi token, không lỗi
(`docs/evidence/2026-11-07-g1-0/http-smoke.json`). Chưa gọi model thật (không có khóa API, chưa có model local).

Sau G4, mọi giai đoạn của Registry đều được ứng dụng gọi (xem G1–G4 bên dưới).

## G1–G5: hiệu lực, tìm toàn diện, nhóm nội dung, tổng hợp, bao phủ (07/11/2026)

Quyết định: [ADR-008](architecture-decisions/ADR-008-effectivity-two-axes.md) (hiệu lực hai trục,
G1, G3), [ADR-009](architecture-decisions/ADR-009-comprehensive-search-synthesis.md) (G2, G4, G5).
Migration mới `0011_effectivity`, `0012_comprehensive_search`, `0013_content_groups` (đều có `.down.sql`).

**G1 — hiệu lực cấp văn bản** (`backend/app/effectivity/`, `api/v1/effectivity.py`, tab "Hiệu lực"
trong Admin Portal). Bảng `document_effective_intervals`, `effectivity_attestations`; cột
`verification_state`; `node_amendments`/`node_references` mở rộng; `category_acl.can_review` (ô
"Danh mục được xác nhận hiệu lực" khi sửa tài khoản REVIEWER). Ngày ban hành, ngày hiệu lực, cơ quan
đọc bằng quy tắc khi tạo bản nháp, hiện ở màn duyệt nguồn và được xác nhận cùng lúc duyệt (sửa được qua
`publication_date`, `effective_from`). Duyệt nguồn tự đọc quan hệ (thay thế, bãi bỏ toàn bộ/một phần,
sửa đổi, danh mục hết hiệu lực, phần đầu Văn bản hợp nhất), khớp số hiệu, khớp lại đích "chưa có trong
kho" và xuất bản snapshot. Hàng đợi duyệt theo lô nhóm theo văn bản nguồn; mỗi quan hệ một bản ghi
kiểm toán chung mã lô; người đề xuất không tự duyệt. Bản xác nhận "còn hiệu lực" chỉ khẳng định đến
ngày xác minh; quan hệ mới chạm đích chuyển nó sang "cần xác minh lại" (trigger). Tìm kiếm, thẻ căn cứ,
hỏi đáp có trường `effectivity` (hai trục, ghi chú, người/thời điểm xác minh, ngày dữ liệu); tìm kiếm có
`clause_level_warning`, `data_date`. Hỏi đáp không bị chặn khi chưa xác minh, có ghi chú (D12).
Script: `scripts/extract_effectivity.py` (chạy lại không thêm trùng). Giai đoạn AI `relation`
(`POST /api/v1/admin/effectivity/ai-proposals`) chỉ đề xuất cho câu quy tắc không đọc được; số hiệu
phải có nguyên văn trong câu.

**G2 — tìm toàn diện** (`storage/comprehensive.py`, `storage/embeddings.py`; giao diện là trang
"Tìm kiếm văn bản").
`POST /api/v1/search/comprehensive` + `GET …/{result_set_id}`: bốn kênh (chính xác, theo nghĩa, khái
niệm, quan hệ) hợp RRF, bộ kết quả cố định trong RAM, phân trang đọc lại quyền, rerank theo lô bằng
LLM local, phạm vi tìm trung thực, ba nhóm D9, lọc trạng thái/xác minh trên toàn tập, nhóm văn bản.
Từ điển khái niệm `concept_terms` (đề xuất → người khác duyệt). Vector không cố định 768 chiều; chỉ mục
HNSW theo chiều model; `scripts/build_embeddings.py` (tiếp tục được, `--rebuild` khi đổi model). Cấu hình:
`EVIDENCE_SEMANTIC_TOP_N` (200), `EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD` (0,8), `EVIDENCE_RERANK_TOP_N`
(40), `EVIDENCE_RERANK_BATCH_SIZE` (10), `EVIDENCE_RESULT_SET_TTL_SECONDS` (1800),
`EVIDENCE_CONCEPT_MIN_TERMS` (1). Rerank mặc định tắt (`EVIDENCE_RERANK_DEFAULT=false`) và chỉ chạy qua
hồ sơ AI cục bộ/LAN đã phân công (xem "Quản lý embedding" bên dưới).

**Quản lý embedding trong Admin Portal (07/11/2026)** (`storage/embedding_jobs.py`, `storage/embeddings.py`,
`components/EmbeddingManager.tsx`, migration `0014_embedding_jobs` có `.down.sql`; báo cáo
[evidence/2026-11-07-embedding-admin/REPORT.md](evidence/2026-11-07-embedding-admin/REPORT.md)).
Hồ sơ model có vai trò "embedding" riêng (tùy chọn số chiều yêu cầu). Mục "Embedding": kiểm tra model (kết nối,
model có trên dịch vụ, vector thử, số chiều, lưu trữ `vector` ≤ 2000 / `halfvec` ≤ 4000, chính sách dữ liệu), đếm
nút cần tạo, xác nhận rồi xếp hàng tác vụ nền trong tiến trình API (`EVIDENCE_EMBEDDING_WORKER`, mặc định bật):
tiến độ, tốc độ, thời gian còn lại, lỗi; tạm dừng/tiếp tục/thử lại/hủy; thử lại có giãn cách và giảm lô; tác vụ
mất tiến trình được chạy tiếp sau ~60 giây. Tìm theo nghĩa luôn dùng hồ sơ của chỉ mục đang hoạt động; chỉ mục
mới dựng HNSW `CONCURRENTLY`, kiểm tra (đủ nút, đúng chiều, HNSW hợp lệ, tạo lại một vector mẫu) rồi chuyển trong
một transaction; lỗi thì giữ chỉ mục cũ. Trạng thái chỉ mục: đang sử dụng, đang tạo, tạm dừng, lỗi, hoàn thành,
đã thay thế; không tự xóa vector/chỉ mục; đổi về model cũ dùng lại vector đã có. Embedding chỉ chạy qua hồ sơ
AI cục bộ/LAN (ADR-011); đã bỏ nhánh embedding qua API ngoài. `scripts/build_embeddings.py` dùng chung các bước.

**G3 — cấp Điều/Khoản/Điểm.** Đọc "Sửa đổi/Bổ sung/Bãi bỏ/Thay thế cụm từ … khoản X Điều Y như sau",
ghép đích theo cây G0 (parent_id); ngày hiệu lực riêng cấp Điều ("Điều 2 của Thông tư này có hiệu lực
từ …"); ngoại lệ cấp nút ghi cho cả cây con; mức rà soát cấp điều khoản tính tự động; cảnh báo chung
và ghi chú "chưa xác định khoản này có bị ảnh hưởng" tự gỡ khi đủ.

**G4 — nhóm nội dung, tổng hợp** (`backend/app/synthesis/`, `api/v1/synthesis.py`, khung "Tổng hợp
theo nhóm" dưới kết quả tìm toàn diện, khung rà soát nhãn trong tab "Hiệu lực"). 11 nhóm ban đầu và 27
quy tắc cụm từ trong CSDL; nhãn AI gán lười khi tổng hợp, duyệt theo lô. Tổng hợp theo nhóm/đợt trong
trần của quản trị viên (`/api/v1/admin/synthesis-settings`), báo "Đã tổng hợp N trong M căn cứ, K nhóm
còn lại", nút "Tổng hợp tiếp", "Mở rộng phạm vi", "Phân tích sâu". Ba lớp Nguyên văn / Diễn giải / Gợi ý;
mọi ý AI qua kiểm tra bằng mã (mã căn cứ, số, ngày, số hiệu, Điều/Khoản, từ kết luận nghiệp vụ).

**G5 — chất lượng** (`evaluation/coverage/`): 8 chủ đề, 24 cách hỏi, 42 lượt căn cứ bắt buộc; đo theo
kênh; đo quan hệ G3; công cụ đổi model và tính lại vector. Rerank chuyên dụng: bổ sung 07/11/2026 ở mức
**thử nghiệm, tắt theo mặc định** (xem mục dưới).

**G5 bổ sung — thử Qwen3-Reranker-0.6B trên CPU** (`docs/evidence/2026-11-07-g5-rerank/REPORT.md`, 100 tệp
thử, cùng 24 câu hỏi và 42 căn cứ bắt buộc, chưa được cán bộ xác nhận). Cấu hình: `EVIDENCE_RERANK_BACKEND`
(`llm` mặc định, hoặc `cross_encoder`), `EVIDENCE_CROSS_ENCODER_URL` (chỉ loopback),
`EVIDENCE_CROSS_ENCODER_TIMEOUT_SECONDS` (120), `EVIDENCE_CROSS_ENCODER_INSTRUCTION`. Dịch vụ:
`scripts/local_reranker_server.py` (venv riêng, không thêm gói vào venv ứng dụng). Kết quả: RRF thuần
Recall@10 0,762, MRR@10 0,674, NDCG@10 0,554, 2,5 giây; rerank LLM hiện tại 0,691 / 0,729 / 0,549, 47,7 giây,
Ollama 11,2 GB; Qwen3-Reranker 0,810 / 0,713 / 0,536, 32,3 giây, dịch vụ rerank đỉnh 4,8 GB. Mọi chênh
lệch MRR/NDCG so với RRF có khoảng tin cậy 95% chứa 0. Chưa đổi mặc định. Hai căn cứ chưa tìm thấy
(58/2026 Điều 11, 96/2026 Điều 3) là lỗi truy xuất ứng viên do ngưỡng kênh theo nghĩa 0,8; hạ xuống 0,6
đưa 42/42 căn cứ vào nhóm ứng viên nhưng chúng đứng ngoài top 40, và cả hai reranker đều không đưa vào top 10.
Giao diện không gửi `rerank`; trước đây API mặc định `true`.

**G5 bổ sung 2 — RRF thuần mặc định, 50 câu, dữ liệu 100 tệp lưu lâu dài** (`docs/evidence/2026-11-07-g5-rerank/REPORT-50-cau.md`,
`DATA-INVENTORY.md`). `rerank` của tìm kiếm toàn diện nhận `true`/`false`/vắng; vắng dùng `EVIDENCE_RERANK_DEFAULT` (mặc định `false`):
mặc định thực tế là RRF thuần, rerank LLM (`EVIDENCE_RERANK_BACKEND=llm`) và Qwen3-Reranker (`cross_encoder`) giữ làm tùy chọn, đã kiểm cả hai
còn chạy khi `rerank:true`. Ngưỡng theo nghĩa giữ 0,8 (`EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD`, 0,6 chỉ để thử). Bộ kiểm thử 17 chủ đề, 50 câu,
74 cặp (26 câu mới soạn từ văn bản, chưa xác nhận nghiệp vụ). RRF thuần trên 50 câu: Recall@10/20/50/toàn bộ 0,865/0,892/0,932/0,960,
MRR@10 0,790, NDCG@10 0,594, trung vị 2,2 giây. DB thử nghiệm G5 cũ `evidence_rerank_eval` (100 văn bản, 7.230 vector) dựng lại một lần (embedding 42 phút),
sao lưu ngay bằng `pg_dump -Fc` (37 MB) và khôi phục thử thành công (`scripts/verify_db_restore.py`: số dòng, tổng kiểm văn bản và vector, 98 chỉ mục,
HNSW đều khớp). Không xóa DB, kho tài liệu, model hay bản sao lưu. Hồi quy `verify.ps1` 12/12 (backend 218, frontend 74).

**G5 bổ sung 3 — khóa phá hòa ổn định** (`docs/evidence/2026-11-07-g5-rerank/REPORT-tiebreak.md`). Khi hai khoản bằng điểm, thay UUID bằng khóa
(số hiệu văn bản, SHA-256 tệp, vị trí khoản theo tiền tố `path`) ở `_rrf`, kênh chính xác (`candidates_sql`) và kênh quan hệ; công thức RRF, kênh,
ngưỡng, embedding không đổi. Hai CSDL nhập độc lập từ cùng 100 tệp: thứ tự giống hệt 50/50 câu (trước 45/50 cho kênh chính xác, 41/50 khi thêm quan hệ).
Recall@10/20/toàn bộ của 50 câu không đổi (0,865/0,892/0,960). Hồi quy `verify.ps1` 12/12 (backend 225, frontend 77, gồm thay đổi khác trong cây mã).
Chưa kiểm qua hai lần nhập: kênh theo nghĩa (HNSW xấp xỉ) và kênh khái niệm (bước `expand` của LLM).

### Kiểm chứng (DB tạm `evidence_scratch`, 293 tệp thử, 286 văn bản duyệt được, 20.749 khoản)

- Đọc quy tắc lần đầu: 671 đề xuất quan hệ cấp văn bản, 293 quan hệ liên quan, 1.557 câu ứng viên AI,
  8,6 giây; lần sau thêm 85 quan hệ cấp nút. Chuỗi thật (HTTP, `docs/evidence/2026-11-07-g1/http-g1.json`,
  27/27 đạt): 66/2023 sửa 55/2021 và 56/2021 từ 01/01/2024; 43/VBHN-BCA nhận ra là hợp nhất của 55, 66,
  56, 53/2025; 110/2021 bãi bỏ 29/2016 từ 15/11/2021 (14/11/2021: "Chưa xác định"; 15/11/2021: "Hết hiệu
  lực, Đã xác minh"); 58/2026 thay 32/2017, 36/2017 và 96/2026 thay 17/2020 từ 01/07/2026 (đích chưa có
  trong kho → "chưa có trong kho", chờ khớp lại); 28/2024: Điều 2 từ 01/08/2024. Không có khoảng nào
  "Còn hiệu lực + Đã xác minh" khi thiếu bản xác nhận (đếm 0 cả cấp văn bản và cấp nút); bản xác nhận
  tự chuyển "cần xác minh lại"; tài khoản không có `can_review` thấy 0 đề xuất; lô 6 quan hệ = 6 bản ghi
  kiểm toán.
- G2 (`docs/evidence/2026-11-07-g2/http-g2.json`, 17/17 đạt): 4 kênh có kết quả (ví dụ 7 / 62 / 213 / 53),
  phân trang 326 mục không trùng không sót, thứ tự giữ nguyên, người khác mở bộ kết quả bị 403, 55 khoản
  chỉ nhờ kênh theo nghĩa, 51 khoản chỉ nhờ kênh quan hệ, tắt từng kênh đo được phần đóng góp, nhóm "Hết
  hiệu lực" đếm 92 và thu gọn, "Đối chiếu lịch sử" gộp một danh sách 732 mục, rerank 40/326.
- G3: 31/31 quan hệ cấp Điều/Khoản đối chiếu (66/2023, 28/2024) đọc đúng, ghép đúng nút (precision 1,0,
  recall 1,0 — `docs/evidence/2026-11-07-g5/g3-relations.json`); HTTP 11/11 đạt: Điều 12 (55/2021) "Hết
  hiệu lực" cấp nút từ 2024; Điều 2 (28/2024) "Chưa có hiệu lực" ngày 15/07/2024, kế thừa văn bản sau
  01/08/2024; mức rà soát cấp điều khoản của 55/2021 tự tính = đã đủ, ghi chú sửa đổi một phần biến mất.
- G4 (`docs/evidence/2026-11-07-g4/`): Local Only 10/10 đạt (kể cả bật "Phân tích sâu": 0 lượt gọi API);
  không có căn cứ → 0 lượt gọi model; "N trong M" đúng; "Tổng hợp tiếp" xử lý đợt sau. Báo cáo cùng thời
  điểm còn đo nhánh Hybrid Auto (gọi model ngoài) — nhánh đó **đã bị loại bỏ ở v1.6.0, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.md)**;
  số liệu Hybrid Auto chỉ còn giá trị lịch sử.
- G5 (`docs/evidence/2026-11-07-g5/coverage.json`): đủ kênh tìm thấy 40/42 căn cứ bắt buộc (0,952); chỉ
  kênh chính xác 0,548; chỉ theo nghĩa 0,786; chỉ khái niệm 0,810; kênh quan hệ không chạy riêng được (cần
  văn bản khớp từ kênh khác làm gốc) nên đo riêng = 0. 7/8 chủ đề đủ ở mọi cách hỏi; thiếu: 58/2026 Điều 11
  và 96/2026 Điều 3 với hai cách hỏi chủ đề nội quy giam giữ.
- Model local: Ollama chạy độc lập (`E:\Programs\EvidenceRAG\tools\ollama`, model ở
  `E:\Programs\EvidenceRAG\models\ollama`), `qwen3-embedding:0.6b` (1.024 chiều, ~2,7 khoản/giây trên CPU,
  20.749 khoản ≈ 2 giờ), `qwen3:1.7b` cho rerank/expand/label/relation/summarize; mọi giá trị chỉ nằm
  trong Registry.
- `verify.ps1 -ProgramsRoot E:\Programs` đạt 12/12 (`docs/evidence/2026-11-07-g5/verify/`): backend
  **218 passed** với PostgreSQL thật (gồm `test_effectivity_rules.py` cho 5 quy tắc cứng,
  `test_synthesis_checks.py`, chạy xuống rồi lên lại cả 13 migration), frontend **74 passed**,
  ruff/mypy/eslint sạch, 13 cặp migration, OpenAPI cập nhật.

### Chưa kiểm chứng / giới hạn

- Danh sách căn cứ bắt buộc, 31 quan hệ đối chiếu G3 và tên 11 nhóm nội dung do tác tử lập từ văn bản,
  **chưa được cán bộ nghiệp vụ xác nhận**; dữ liệu thử được duyệt hàng loạt.
- Tô sáng tọa độ hộp ký tự (PDF bbox highlight) trên trình xem PDF và cổng WP 0.3/1.5: **[Không triển khai]** (trình xem mở đúng trang PDF kèm trích đoạn nguyên văn `quote_exact`, xem [pdf-anchor-coordinate-contract.md](pdf-anchor-coordinate-contract.md)).
- `qwen3:1.7b` trên CPU trả lời chậm (tóm tắt có lượt quá 30 s, bị tính "unreachable" và tạm bỏ qua 60 s);
  chất lượng diễn giải local còn thấp. Chưa đo trên máy Windows đích, chưa có GPU.
- Rate limit mặc định chạy trong RAM một tiến trình (`MemoryStateStore`) và **đã hỗ trợ chia sẻ toàn cụm** qua `EVIDENCE_STATE_STORE_URL` (Valkey/Redis RAM-only tắt RDB/AOF); bộ kết quả cố định (`ResultSetStore`), phiên chat và trạng thái tổng hợp nằm trong RAM từng worker (mở rộng dung lượng cấu hình `2000`/`2000`/`1000`) và dùng sticky cookie (`lb_policy cookie` trong `deploy/r760-production/Caddyfile.example`) khi chạy nhiều worker.
- Giao diện chính (Tìm kiếm, Hỏi đáp, So sánh, Rà soát mâu thuẫn, Quản trị gồm Từ điển khái niệm và Nhật ký Kiểm toán) đã được kiểm thử thực tế trên trình duyệt ở `1280×800` và `1440×900` ngày 05/12/2026; chưa chạy soak test tải cao nhiều giờ trên máy chủ Dell R760 thật.
- Danh mục hết hiệu lực (dạng bảng) cho đề xuất độ tin cậy 0,5 không kèm ngày; người duyệt phải điền ngày.
- DB dev chưa được áp migration 0011–0013 (ứng dụng tự áp khi khởi động; đã sao lưu ở
  `.agents/backup-2026-11-08-g1-g5/dev-db-public.dump`).

## Dữ liệu dev hiện có

- Đợt 07/11/2026: 12 phiên bản tài liệu (9 nháp, 3 chờ duyệt, 0 đã duyệt), 797 node, tất cả đã neo được
  nguồn. Vì vậy tìm kiếm và chat trên DB dev trả `NO_AUTHORIZED_DOCUMENTS` — đúng thiết kế. Các đợt sau
  (28/11–01/12) chạy trên DB thử riêng; xem các mục kiểm chứng phía trên.
- Model Registry dev: trong đợt 05/11/2026, theo chỉ đạo owner, đã xóa 20 provider, 10 hồ sơ và 12 định
  tuyến cũ (adapter/giai đoạn không còn hỗ trợ, tên model không có thật); có sự kiện audit
  `maintenance.delete_legacy_model_registry`. Cấu hình model hiện tại qua Admin Portal → Mô hình AI & Kiểm toán.

## Cổng phụ thuộc bên ngoài

1. **Gold [Không triển khai – xem ADR-010] 150–200 ca và văn bản được duyệt** do người nắm nghiệp vụ duyệt — chưa có;
   chưa có số recall/precision.
2. **Model thật**: đã thử trên DB tạm với Ollama cục bộ (`qwen3-embedding:0.6b`, `qwen3:1.7b`) và
   `qwen3.5:4b`; DB dev vẫn chưa cấu hình model. Hỏi đáp vẫn trích dẫn nguyên văn (`answer_generated: false`).
3. **Máy Windows đích**: đo lại hiệu năng và giới hạn đếm. Hệ thống đã bỏ vỏ desktop (ADR-012) nên không còn
   bước ký số bộ cài MSI/NSIS.
4. Khi chạy nhiều worker, cấu hình `EVIDENCE_STATE_STORE_URL` tới Valkey/Redis RAM-only (`save ""`, `appendonly no`) để chia sẻ rate limit toàn cụm và bật sticky cookie (`lb_policy cookie`) trên Caddy để giữ phiên chat / `ResultSetStore` / trạng thái tổng hợp đúng worker; semaphore đồng thời và cooldown 60 s của model `unreachable` tính riêng theo từng worker.

## Cấu hình AI trên Admin Portal (lịch sử 08/11/2026 — cập nhật 28/11/2026)

> **Cập nhật v1.6.0:** Từ bản `1.6.0` ([ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.md)), form AI API và kho khóa DPAPI (`secret_store.py`) đã bị loại bỏ; giao diện hợp nhất thành một form **Cấu hình mô hình AI nội bộ** qua nút **Thêm mô hình AI**.

Mục lịch sử ngày 08/11/2026 mô tả: **1. Mô hình AI** (trước đây có form AI Local và AI API),
**2. Phân công AI** (gán model cho từng chức năng), **Embedding**, **3. Nhật ký**.
Tham số có giá trị mặc định hoặc suy ra từ hệ thống nằm trong "Nâng cao".
- Trước khi lưu/áp dụng có kiểm tra: cấu hình → kết nối → model có tồn tại → gọi thử
  (JSON hoặc embedding). Endpoint: `POST /api/v1/admin/model-registry/test` (nháp, không lưu)
  và `POST /api/v1/admin/model-registry/{profile_id}/test` (hồ sơ đã lưu, ghi tình trạng `ready`).
- Không còn ô nhập khóa API: hồ sơ cục bộ/LAN không cần khóa; nếu máy chủ AI trong mạng nội bộ
  yêu cầu Bearer token thì đặt `EVIDENCE_LOCAL_AI_TOKEN` trong biến môi trường của backend.
- Một hồ sơ có thể phục vụ nhiều chức năng sinh văn bản; `embedding` luôn đứng riêng.
  Hồ sơ cũ (một chức năng) và route đã lưu không đổi.

## Việc đề xuất tiếp theo

Đo tải soak test 4 giờ (mức S2/S3) trên máy chủ Windows Server đích có GPU (Dell R760 + RTX 5880 Ada), tinh chỉnh mô hình embedding/reranker trên kho nghiệp vụ thật, và hoàn thiện quy trình OCR cho văn bản scan từ nguồn cổng thông tin. *(Các đề xuất cũ ngày 05/11 về lưu sẵn `tsvector`, từ điển viết tắt pháp lý và store dùng chung đa worker đã được triển khai hoàn chỉnh trong đợt 04–05/12/2026 — migration `0026`, `ConceptDictionaryPanel`, `StateStore`.)*

## Lịch sử

| Ngày | Báo cáo |
|---|---|
| 08/11/2026 | [Thiết kế lại giao diện Model Registry](evidence/2026-11-08-model-registry-ui/REPORT.md) |
| 08/11/2026 | [Diễn giải AI và OCR PDF scan](evidence/2026-11-08-ai-ocr/) |
| 05/11/2026 | [Độ chính xác, thời gian truy xuất, AI, giao diện](evidence/2026-11-05-retrieval-accuracy-performance/REPORT.md) |
| 01/11/2026 | [Rà soát độ đúng, độ đầy đủ và độ ổn định](evidence/2026-11-01-app-audit/REPORT.md) |
| 31/10/2026 | [Triển khai Search v1](evidence/2026-10-31-search-v1/REPORT.md), [rà soát Search](evidence/2026-10-31-search-review/REPORT.md) |
| 27/10/2026 | [Rà soát phiên nhớ/SSE/model](evidence/2026-10-27-audit/REPORT.md), [chống trùng nội dung](evidence/2026-10-27-content-dedup/REPORT.md) |
| 22/10/2026 | [Tiếp quản](evidence/2026-10-22-takeover/REPORT.md), [desktop native](evidence/2026-10-22-desktop-native/REPORT.md) |

Số liệu trong các báo cáo cũ phản ánh thời điểm đó; khi khác với tài liệu này, tài liệu
này là bản hiện hành.

## Cập nhật sau nâng cấp Qwen3.5 và OCR AI (17/11/2026)

Source hiện thực luồng USER yêu cầu chữ của một trang PDF trong Hỏi đáp và luồng ADMIN tạo/áp dụng đề xuất OCR AI. Tính năng đọc trang ưu tiên chữ đã trích xuất hoặc được duyệt; khi phải đọc ảnh, chỉ trang được yêu cầu được render và gửi tới hồ sơ Ollama vision local ở stage `ocr`. Kết quả được đánh dấu chưa xác minh, có cảnh báo, có thời hạn một giờ và không tự cập nhật nguồn, citation hoặc embedding.

Luồng ADMIN dùng proposal riêng: CURATOR so sánh ảnh, chữ hiện có và kết quả AI, có thể sửa rồi áp dụng thành bản nháp mới; bản đã duyệt vẫn nguyên vẹn cho tới khi REVIEWER khác kiểm tra và duyệt. Worker OCR AI mặc định tắt (`EVIDENCE_OCR_AI_ENABLED=false`); người vận hành phải kiểm tra/phân công hồ sơ Local phù hợp, bật cờ và khởi động lại. `qwen3.5:4b` đã được dùng để kiểm thử model thật, nhưng Model Registry vẫn chọn model theo cấu hình.

### Kiểm chứng và giới hạn

- Rà soát source ngày 17/11: backend với PostgreSQL thử nghiệm **341 passed, 0 skipped**; frontend **110 passed**; Ruff, mypy, ESLint, TypeScript và Vite build đạt. Model Ollama `qwen3.5:4b` đọc đúng trang 17/20 của một PDF ảnh hư cấu trong lần thử; thời gian và độ chính xác đó không phải benchmark/nghiệm thu nghiệp vụ.
- Chi tiết lỗi đã sửa, phạm vi ACL, hết hạn, cancellation và kết quả kiểm chứng: [báo cáo rà soát OCR AI 17/11](evidence/qwen35-upgrade/REVIEW_FIXES_2026-11-17.md). Các phép thử PostgreSQL dùng cluster tạm, không dùng DB vận hành.
- Bản đóng gói Portable đợt 11/11 dùng `qwen3:1.7b` và đã ngừng phát hành; không suy ra các tính năng của source hiện tại có trong bản đóng gói cũ đó.
- Chưa xác nhận trên máy Windows vật lý khác, GPU/RAM khác, máy trạm LAN, môi trường ZIP offline cô lập, tải đồng thời/soak hoặc độ chính xác trên PDF scan nghiệp vụ. Launcher `ung-dung-test.ps1` mới qua kiểm tra cú pháp; hành vi dừng động chưa được xác nhận.

## Cập nhật So sánh 2 văn bản & Rà soát mâu thuẫn, chồng chéo (27/11/2026)

Source đã bổ sung đầy đủ hai phân hệ **So sánh 2 văn bản & phiên bản** (Pha 1) và **Rà soát mâu thuẫn, chồng chéo & thứ bậc hiệu lực** (Pha 2) và đã hợp nhất lên nhánh `main`:

- **Pha 1 — So sánh 2 văn bản & phiên bản**:
  - Backend: trích xuất tín hiệu quy phạm xác định (`backend/app/analysis/signals.py` — số liệu, tiền tệ, phần trăm, thời hạn, nghĩa vụ/cấm đoán, thẩm quyền), động cơ ghép điều khoản và diff (`backend/app/comparison/`), cùng 5 API endpoint (`GET /api/v1/documents/{document_id}/versions` hỗ trợ cả bản đã rút về lịch sử, `POST /api/v1/compare/documents` với 3 chế độ `versions` / `amendment_pair` / `cross_document`, `GET /api/v1/nodes/{node_id}/diff`, `POST /api/v1/compare/summarize` đối chiếu trích dẫn từ chối câu bịa đặt, và `GET /api/v1/compare/nodes/{node_id}/original` kiểm ACL + kiểm tra SHA-256 trước khi trả trang/tệp gốc).
  - Frontend: trang `DocumentComparePage.tsx`, bảng đối chiếu `CompareDiffView.tsx` (xem song song 2 cột / gộp dòng, lọc điểm thay đổi & mức tác động, xuất Markdown, tóm tắt AI gắn nhãn `Cần thẩm định`), nút tắt **So sánh** trên `SearchPage` / `DocumentCard` và liên kết chéo từ thẻ phát hiện mâu thuẫn.
- **Pha 2 — Rà soát mâu thuẫn, chồng chéo & thứ bậc hiệu lực**:
  - Migration `0018_legal_hierarchy_and_conflict_reviews.sql` (+ `.down.sql`, tổng cộng **18** cặp migration tiến/lùi): tạo bảng `legal_authority_rules` (seed 23 quy tắc VBQPPL mặc định + cơ quan nội bộ bằng `ON CONFLICT DO NOTHING`), `conflict_review_runs` và `conflict_findings`, bảo toàn toàn bộ dữ liệu sẵn có.
  - Backend: động cơ phân định thứ bậc hiệu lực (`backend/app/conflicts/precedence.py` theo *lex superior*, *lex posterior*, *lex specialis* và cờ cảnh báo `undetermined_requires_review`), dò cặp & phát hiện xác định (`detector.py`), sàng lọc AI cục bộ (`ai_screen.py`; ghi chú tại 27/11 trước khi `0019` bỏ cờ xử lý ngoài), hàng đợi nền (`ConflictScanWorker`, giới hạn 1 lượt quét đang chạy mỗi người dùng), 9 endpoint USER / CURATOR / REVIEWER / SYS_ADMIN (`backend/app/api/v1/conflicts.py`).
  - Frontend & Smoke: trang `ConflictReviewPage.tsx`, thẻ phát hiện `ConflictFindingCard.tsx` (luôn hiển thị khuyến cáo thẩm định chuyên viên và khối thứ bậc hiệu lực tham khảo), tab quản trị `ConflictTriagePanel.tsx` (ghi nhận tại 27/11 cho CURATOR/REVIEWER; từ 28/11 giao diện Admin giới hạn tab **Thẩm định mâu thuẫn** cho `REVIEWER`, backend `require_document_reviewer` vẫn chấp nhận `CURATOR`/`REVIEWER` xác nhận/bỏ qua và tạo đề xuất sửa đổi luôn ở trạng thái `draft` trong `node_amendments` để duyệt riêng ở tab **Hiệu lực**), `AuthorityRulesPanel.tsx` (SYS_ADMIN quản lý quy tắc thứ bậc), và `scripts/smoke_compare_and_conflicts.py`.

### Kiểm chứng và giới hạn (27/11/2026)

- **Kiểm tra hợp nhất trên `main`**: `scripts/verify.ps1 -ProgramsRoot E:\Programs` đạt **12/12 bước**; backend pytest **459 passed, 0 skipped** với PostgreSQL 18.6; frontend Vitest **24 tệp / 129 passed**; `mypy` (119 tệp), `ruff`, `eslint --max-warnings=0`, `tsc` / `vite build`, kiểm tra 18 cặp migration, `export_openapi.py --check`, và `validate_no_literal_runtime_paths.py` đều đạt.
- **Bảo toàn dữ liệu**: cơ sở dữ liệu đánh giá hiện có (`evidence_rerank_eval`) được xác minh còn nguyên vẹn **105 văn bản / 7.447 nút / 7.447 vector** (không sửa đổi hay xóa vector/tệp gốc).
- **Giới hạn & ranh giới vận hành**:
  - Mọi phát hiện mâu thuẫn, phân loại và thứ bậc hiệu lực chỉ là **gợi ý tham khảo**, không tạo kết luận pháp lý; thao tác xác nhận tại **Thẩm định mâu thuẫn** (`REVIEWER` trên UI; `CURATOR`/`REVIEWER` qua `require_document_reviewer`) chỉ tạo đề xuất sửa đổi ở trạng thái `draft`.
  - `scripts/smoke_compare_and_conflicts.py` là kịch bản smoke cho live server và cần phiên dịch vụ đang chạy riêng để thực thi end-to-end HTTP.

## Cập nhật v1.6.0 — Định danh hệ thống & Loại bỏ hoàn toàn AI API (28/11/2026)

- **Định danh & Giao diện (`frontend/`)**:
  - Đổi tên hệ thống trên Header, tab trình duyệt và thanh điều hướng thành **Hệ thống tra cứu, tổng hợp và phân tích**, kèm phụ đề *Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản*; màn hình đăng nhập dùng **Đăng nhập Hệ thống tra cứu, tổng hợp và phân tích** cùng phụ đề này.
  - Thêm chân trang 2 dòng (`© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.` và `Phiên bản 1.6.0 (28/11/2026)`); ẩn hoàn toàn `.mode-badge` ở thanh đầu trang và loại bỏ toàn bộ trường, thẻ, nút, chú thích liên quan AI API ngoài, `Phân tích sâu` (`deep_analysis`), `Đã dùng API ngoài cho lượt này.`, cờ `remote_processing_allowed` / `remote_ai_allowed` / `remote_embedding_allowed`, `secret_ref`, `api_key`, hồ sơ nâng cấp và trần chi phí.
  - Nhãn trợ lý **Trợ lý phân tích văn bản** và cửa sổ Orb desktop nêu ở giai đoạn này **đã bị gỡ bỏ hoàn toàn ngày 29/11/2026** cùng toàn bộ vỏ desktop Tauri ([ADR-012](architecture-decisions/ADR-012-mandatory-lan-https-pdf-safety-and-web-only.md)).
- **Backend & Database (`0019_local_only_cleanup.sql`, [ADR-011](architecture-decisions/ADR-011-local-only-ai-runtime.md))**:
  - Khóa `OperatingMode.LOCAL`, thu hẹp `PrivacyZone` về `internal`/`restricted`, giữ `openai_compatible` cục bộ/LAN (`/v1` trên loopback hoặc `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`).
  - Migration `0019_local_only_cleanup.sql` (+ `.down.sql`): xóa dữ liệu `API`/`public`, xóa các cột API/secret/escalation/cost và cập nhật constraint. Chuỗi migration hiện tại đã tới `0026` (**26** cặp migration).
  - Xóa `backend/app/model_registry/secret_store.py`; giữ một biến môi trường tùy chọn `EVIDENCE_LOCAL_AI_TOKEN` ở backend để gửi Bearer token tới máy chủ AI nội bộ/LAN có xác thực.
- **Kiểm chứng (28/11/2026)**:
  - Frontend: `eslint src --max-warnings=0`, Vitest **24 tệp / 126 passed**, `tsc --noEmit` và `vite build` đều đạt.
  - Backend: `ruff check` sạch; `pytest` đạt **368 passed, 76 skipped** (76 kiểm thử tích hợp PostgreSQL được skip do chưa cấu hình `EVIDENCE_TEST_DATABASE_URL`, migration `0019` chưa chạy trực tiếp trên PostgreSQL thật trong phiên kiểm thử này).
  - Sao lưu gốc: giữ nguyên bản sao lưu `Evidence_RAG_Handoff_backup_2026-11-28` trước khi sửa đổi (đường dẫn trên máy lúc kiểm chứng: `E:\Source\Evidence_RAG_Handoff_backup_2026-11-28`).
