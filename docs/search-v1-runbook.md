# Runbook — Tìm kiếm văn bản và truy xuất căn cứ cho chat

Cập nhật 22/12/2026 (baseline Search v1 ngày 05/11/2026, đồng bộ cấu hình & schema `0001`–`0031`). Áp dụng cho `GET /api/v1/search`, `GET /api/v1/search/approximate`, `POST /api/v1/search/comprehensive`, trang “Tìm kiếm văn bản” truy xuất căn cứ của chat và tìm nguồn báo cáo. Các bất biến kiến trúc được kiểm tra tự động qua `scripts/validate_architecture_invariants.py`.

## 1. Điều kiện tiên quyết

- PostgreSQL chạy, migration tự áp dụng khi backend khởi động (`apply_migrations`). Kiểm:

```sql
SELECT name FROM schema_migrations ORDER BY name;      -- 0001 … 0031 (Search v1: 0006, 0007; RLS & perf: 0024–0027; hết hiệu lực: 0028; thứ bậc VN: 0029; dọn chỉ mục & tối ưu tra cứu: 0030; timeout stage report: 0031)
SELECT indexname FROM pg_indexes WHERE tablename = 'document_nodes';
-- phải có các chỉ mục stored tsvector của 0026: document_nodes_tsv_indexed_gin, document_nodes_tsv_folded_gin
-- và chỉ mục 0030: document_nodes_parent_id_idx (0030 đã gỡ cặp expression GIN dư thừa của 0006)
-- cùng 0028: document_effective_intervals_expired_idx, node_effective_intervals_expired_idx, effectivity_snapshot_revisions_active_idx
-- và 0030 trên bảng liên quan: document_versions_publication_date_idx, curator_review_tasks_version_status_idx, node_amendments_source_node_id_idx, node_amendments_target_node_id_idx, audit_events_action_occurred_at_idx, audit_events_principal_occurred_at_idx
```

- Phải có văn bản đã duyệt: `document_versions.review_status='approved'`,
  `document_nodes.review_status='approved'`, `source_provenance.verified_at IS NOT NULL`,
  và người dùng có quyền danh mục/văn bản. Thiếu thì trả `NO_AUTHORIZED_DOCUMENTS` — đúng
  thiết kế, không phải lỗi.
- Mỗi văn bản chỉ dùng **một phiên bản**: bản `approved` có `version_number` lớn nhất còn
  hiệu lực tại `as_of_date` (`valid_from`/`valid_to` rỗng nghĩa là không giới hạn) và có
  provenance verified. Áp dụng cho cả tìm kiếm và chat.

## 2. Cấu hình

| Biến môi trường | Mặc định | Phạm vi | Ý nghĩa |
|---|---|---|---|
| `EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS` | `8000` (gói `deploy/portable` có thể đặt `5000`) | 100–60000 | Ngân sách DB của một lượt tìm kiếm và của truy xuất chat |
| `EVIDENCE_SEARCH_COUNT_CAP` | `8000` | 500–100000 | Số khoản tối đa được kiểm nguồn, chấm điểm, đếm (owner chốt 05/11) |
| `EVIDENCE_SEARCH_SLOTS` | `8` | ≥ 1 | Số lượt tìm kiếm DB đồng thời mỗi worker process (hàng đợi chờ `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS`) |
| `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS` | `3.0` | ≥ 0 | Thời gian chờ hàng đợi tối đa trước khi trả `SEARCH_BUSY` (`429`) |
| `EVIDENCE_SEARCH_RATE_PER_MINUTE` | `30` | 1–600 | Lượt tìm kiếm/phút/người dùng (dùng chung toàn cụm khi cấu hình `EVIDENCE_STATE_STORE_URL`) |
| `EVIDENCE_SEARCH_MAX_PAGE_DEPTH` | `1000` | 50–10000 | `page × page_size` tối đa |
| `EVIDENCE_AI_EXPAND_ON_SEARCH` | `false` | `true`/`false` | Mặc định tắt mở rộng truy vấn bằng mô hình. Các khái niệm đã duyệt vẫn dùng được. Có thể bật AI cho từng lượt tìm theo nghĩa. |
| `EVIDENCE_CHAT_RERANK_ENABLED` | `false` | `true`/`false` | Bật/tắt rerank cross-encoder cho truy xuất chat (khuyến nghị bật trên GPU sản xuất) |
| `EVIDENCE_EMBED_TEXT_CHARS` | `2000` | ≥ 200 | Số ký tự tối đa đưa vào embedding mỗi khoản (kèm đường dẫn Chương/Mục/Điều) |
| `EVIDENCE_STATE_STORE_URL` | rỗng (RAM) | `redis://...` | Tùy chọn Valkey/Redis **RAM-only** (`save ""`, `appendonly no`) chia sẻ rate limit toàn cụm giữa nhiều worker (`ResultSetStore`, phiên chat và tổng hợp giữ trong RAM từng worker kết hợp sticky cookie ở reverse proxy) |
| `EVIDENCE_MAX_RESULT_SETS` / `EVIDENCE_MAX_CHAT_SESSIONS` / `EVIDENCE_MAX_SYNTHESIS_STATES` | `2000` / `2000` / `1000` | ≥ 1 | Giới hạn bộ nhớ trạng thái phiên/kết quả mỗi worker |
| `EVIDENCE_DB_POOL_MIN` / `EVIDENCE_DB_POOL_MAX` / `EVIDENCE_BG_DB_POOL_MAX` | `2` / `16` / `4` | ≥ 1 | Kích thước pool DB tương tác và pool tách riêng cho worker nền |
| `EVIDENCE_QUERY_TIMEOUT_SECONDS` | `45` | ≤ 300 | Ngân sách cả lượt chat (AI chọn căn cứ dùng 70%) |
| `DATABASE_URL` | — | — | Bắt buộc; in-memory chỉ cho test |

Giới hạn và cơ chế trong mã:

- Câu tìm ≤ 500 ký tự (câu dài trên 20 từ được tự động chọn lọc tối đa 20 từ khóa trọng tâm thay vì từ chối `422`), cụm từ ≤ 200 ký tự; `page_size` và `clause_page_size` ≤ 50 (mặc định 20 và 5).
- Số lượt tìm kiếm đồng thời mỗi process cấu hình qua `EVIDENCE_SEARCH_SLOTS` (mặc định `8`) và thời gian chờ `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS` (mặc định `3.0` giây; vượt quá trả `SEARCH_BUSY` `429`).
- `approximate_matches_hidden` đếm tối đa 500 và chỉ tính khi tìm từ khóa có ≤ 200 khoản.
- Chat: 12 căn cứ mỗi lượt; tối đa 1.500 ứng viên mỗi kênh; bộ phân tích trích dẫn pháp lý 2 chiều (cả dạng xuôi *Điều X khoản Y điểm Z* và dạng ngược *điểm Z khoản Y Điều X*).
- Audit tìm kiếm (`search.comprehensive` / `search.query`): dùng `AuditBatchWriter` gom lô (giữ nguyên chuỗi băm SHA-256); với kết quả chứa văn bản độ mật `classification_rank >= 1` (`Mật`/`Tối mật`/`Tuyệt mật`), hệ thống chạy chế độ **fail-closed**: nếu không ghi bền được audit thì trả `503 AUDIT_UNAVAILABLE` thay vì trả dữ liệu mật.
- Mọi giao dịch tìm kiếm/chat đặt `plan_cache_mode = force_custom_plan`.
- Chuẩn hóa tiếng Việt dùng `vietnamese-tone-v4` (bảng thanh điệu `oa`/`oe`/`uy`, giữ phân biệt `"lí"`), chỉ mục HNSW cấu hình `m = 16, ef_construction = 128`, cache embedding truy vấn single-flight + LRU, và bảng IDF cache `corpus_term_df` (cập nhật bằng `SELECT app_refresh_corpus_stats();`).

## 3. Hành vi cần biết

### 3.1. Trang tìm kiếm

- Có ngoặc kép → tìm cụm từ: `exact_phrase` (đúng dấu), `phrase_folded` (không dấu); không
  có cụm từ thì chuyển sang đủ từ và trả `PHRASE_NOT_FOUND`. Không ngoặc kép → đủ từ, có
  dấu hoặc không dấu. Bộ phân tích tự nhận diện ý định truy vấn (`QueryIntent`: loại văn bản, năm ban hành và ý định *"mới nhất"* sắp xếp giảm dần theo ngày ban hành `sort_latest`), tự lược các tiền tố hội thoại (*"Cho tôi biết…"*, *"Hãy cho tôi xem…"*, *"Vui lòng tóm tắt…"*, *"Mở giúp tôi…"*), từ đệm (*"ban hành"*, *"năm"* đứng trước năm 4 chữ số, *"không"* nghi vấn cuối câu mà vẫn giữ phủ định giữa câu), loại bỏ câu chân trang `"Nơi nhận:"` khỏi chấm điểm mà không sửa `text_original`, chuẩn hóa ngày dạng gạch ngang/dấu chấm (`DD-MM-YYYY`, `DD.MM.YYYY` → `DD/MM/YYYY`), tách riêng gợi ý ngày ban hành kèm loại văn bản (không nhận nhầm ngày thành số hiệu), nhận diện cả số hiệu đầy đủ (`15/2020/NĐ-CP`, `ND`, chữ thường) lẫn số hiệu ngắn kèm loại văn bản (`Luật 59/2014`, `thông tư 56/2024`, `Văn bản hợp nhất 6/2026`), và cộng điểm ưu tiên siêu dữ liệu cơ quan ban hành + năm (`metadata_match` 2 bước dùng GIN với ngân sách sub-transaction timeout tránh `504`). Phân trang Search v1 (`search_paging.py`) luôn có `ORDER BY` tất định trước `LIMIT`, và nhóm ngoài top 2.000 chấm sâu hiển thị rõ là **Chưa chấm chi tiết**.
- Hiệu lực mặc định (`include_expired=false`): tự động loại văn bản hết hiệu lực toàn bộ (`repealed` / `replaced`) và ẩn từng điều khoản `repealed` trong văn bản hết hiệu lực một phần (`modified`); giữ văn bản `suspended` (**Tạm ngưng hiệu lực**) có gắn nhãn rõ và xếp sau văn bản còn hiệu lực. Khi không có kết quả khớp, bộ dò hết hiệu lực chỉ cảnh báo có văn bản hết hiệu lực bị ẩn khi thực sự có văn bản hết hiệu lực khớp truy vấn (và loại bỏ nhiễu thuần ngữ nghĩa yếu không có khớp từ khóa/khái niệm/quan hệ). Khi bật `include_expired=true`, toàn bộ văn bản hết hiệu lực sẽ hiển thị lại.
- Phiên phân trang (`result_set`) không bị hết hạn khi có văn bản mới khác được phê duyệt song song; hệ thống chỉ trả `410 RESULT_SET_EXPIRED` (fail-closed) khi có văn bản thuộc tập quyền cũ bị tạm ngừng, xóa mềm hoặc thu hồi quyền.
- Dưới `EVIDENCE_SEARCH_COUNT_CAP`: `totals` và thứ tự chính xác. Vượt ngưỡng:
  `totals.capped=true`, `totals.clauses=N`; xếp hạng trong N khoản đầu tiên; giao diện ghi
  “hơn N khoản”, phân trang chỉ ghi số trang hiện tại, số khoản mỗi văn bản ghi “ít nhất”.
  Khi đã vượt ngưỡng không trả `PHRASE_NOT_FOUND`.
- Audit ghi `capped` để chỉnh N: mục tiêu khoảng 95% câu tìm kiếm thực tế được đếm đủ.

### 3.2. Chat

- Câu có ngoặc kép dùng bộ tìm cụm từ của trang tìm kiếm; câu không ngoặc kép dùng các kênh:
  số hiệu (kèm Điều nếu có), “Điều N” (khi không có số hiệu khớp), đủ từ khóa (có dấu và
  không dấu), tiêu đề văn bản; kênh “một trong các từ” và nhãn bản ghi cũ chỉ chạy khi thiếu.
- Cụm nghi vấn phổ quát (“là gì”, “như thế nào”, “bao nhiêu phần trăm”, “bao lâu”…) được loại khi tách cụm trong `relevance.py`, đồng thời giữ nguyên từ ghép tiếng Việt (không cắt cứng trên `"không"`, `"bị"`, `"cho"`); phần Điều/khoản/điểm và số hiệu được tách khỏi từ khóa khi đã có kênh riêng.
- Trích đoạn tóm tắt (`chat_answer.py`) nhận diện cả tỷ lệ `%` nguyên và thập phân, ưu tiên số liệu gắn với chủ thể câu hỏi, chỉ trượt cửa sổ số liệu khi câu hỏi hỏi số liệu, ưu tiên điều hiệu lực/thay thế khi hỏi về hiệu lực, lọc dòng chấm biểu mẫu và chỉ bật cảnh báo *"chưa xác minh hiệu lực"* với 11 loại văn bản quy phạm. Mặc định (`include_expired=false`) loại văn bản `repealed`/`replaced` và ẩn điều khoản `repealed` trong văn bản hết hiệu lực một phần, đồng thời giữ văn bản `suspended` có nhãn cảnh báo rõ và xếp sau văn bản còn hiệu lực; khi người dùng bật `include_expired=true`, văn bản hết hiệu lực được đưa vào truy xuất và gắn nhãn rõ.

### 3.3. Kiểm tra câu trả lời và nguồn báo cáo

- Khi người dùng nêu số hiệu, kiểm tra đúng văn bản đích. Khi hỏi theo kỳ, đối chiếu kỳ dữ liệu trong tiêu đề hoặc nội dung riêng với ngày ban hành. Khi hỏi “mới nhất”, ghi lại phạm vi lọc và đối chiếu thứ tự ngày ban hành trước khi kết luận.
- Đối chiếu nội dung được dùng trong câu trả lời với đoạn trực tiếp. Từ khóa hoặc tỷ lệ xuất hiện trong hai câu khác nghĩa có thể chỉ là thông tin liên quan. Xem `backend/app/synthesis/evidence_check.py` và `backend/app/workflow/chat_answer.py`.
- `POST /api/v1/reports/discover` nhận `q` từ 2 ký tự hoặc một trong các trường `category_ids`, `doc_types`, `publication_date_from`, `publication_date_to`. Chỉ gửi `as_of_date` hoặc `include_expired` khi thiếu cả câu hỏi và bộ lọc trên sẽ gặp `422 REPORT_DISCOVER_EMPTY`.
- So sánh `total_found`, số phần tử `items`, thông báo `notice` và số ô được chọn. `limit` mặc định 20, tối đa 100. Giao diện yêu cầu 100 nhưng chỉ cho chạy với 1–20 nguồn kể cả tệp tạm. Chưa tự tích nguồn có thể do thiếu chỉ tiêu, thiếu đơn vị, kết quả bị giới hạn hoặc vượt số chỗ còn lại.
- Thử câu có tên đầy đủ, tên viết tắt, nhiều địa phương và kỳ không có dữ liệu. Với `POST /api/v1/reports/runs`, kiểm tra riêng phạm vi, đơn vị và dữ liệu xấp xỉ. Xem [bộ 15 ca và bằng chứng](KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md).

### 3.4. Kiểm tra điều khoản và hiệu lực theo ngày

Dùng kho thử có nguồn đã duyệt và tài khoản được phép đọc cả ba luật 45/2013/QH13, 31/2024/QH15 và 43/2024/QH15. Kiểm tra ngày trong **Bộ lọc** trước mỗi lượt. Ghi riêng căn cứ đứng đầu, trạng thái hiệu lực và mức xác minh.

| Phép thử | Kết quả cần kiểm tra |
|---|---|
| Tra `45/2013/QH13 khoản 2 Điều 101` tại 31/07/2024 | Đúng khoản 2 Điều 101. Quan hệ thay thế bắt đầu ngày 01/08 chưa loại luật cũ. |
| Tra `31/2024/QH15 khoản 3 Điều 138` tại 01/08/2024 | Đúng khoản 3 Điều 138 kể cả khi một điểm con cũng khớp nhãn. |
| Hỏi về mốc thời gian sử dụng đất để cấp giấy chứng nhận cho hộ gia đình sử dụng đất từ năm 2008, không có giấy tờ và không tranh chấp | Với hai hồ sơ mới, so sánh lần lượt hai khoản trên. Điều 96 về bồi thường không trả lời câu hỏi này. |
| Hỏi về hồ sơ cấp giấy chứng nhận quyền sử dụng đất đã được tiếp nhận trước khi luật mới có hiệu lực | Kiểm tra khoản 2 Điều 256 và tình trạng giải quyết hồ sơ. |

Khi `only_active=true` trả về rỗng, chạy lại cùng truy vấn và ngày với bộ lọc này tắt. Kiểm tra `status`, `verification` và `notes` trên nguồn. Quan hệ sửa đổi kèm ngoại lệ có thể khiến bộ tính hiệu lực trả `unknown/unverified` dù đã có xác nhận cho ngày đó. Giữ nguyên ngoại lệ và chuyển người thẩm định xem xét. Dùng `backend/tests/test_chat_answer.py` để kiểm tra chọn căn cứ và `backend/tests/test_search_document_number.py` với PostgreSQL thử nghiệm để kiểm tra phân trang.

## 4. Vận hành

### Khởi động

```powershell
# Chạy dev non-LAN (chú ý triển khai LAN / portable dùng HTTPS theo ADR-012)
.\scripts\start-local-stack.ps1 -ProgramsRoot <PROGRAMS_ROOT>
Invoke-RestMethod http://127.0.0.1:8000/health
```

Trang tìm kiếm luôn gọi API backend cùng origin.

### Trạng thái rỗng

| `empty_reason` | Nghĩa | Việc cần làm |
|---|---|---|
| `NO_AUTHORIZED_DOCUMENTS` | Không có văn bản đã duyệt người dùng được xem | Duyệt văn bản; kiểm ACL danh mục |
| `NO_RESULTS` | Có văn bản nhưng không khớp | Bớt từ khóa/bộ lọc |
| `PHRASE_NOT_FOUND` | Không có đúng cụm từ; kết quả kèm là đủ từ | Tắt “Tìm chính xác cụm từ” nếu muốn tìm từ rời |

### Lỗi thường gặp

| Mã | HTTP | Xử lý |
|---|---|---|
| `QUERY_EMPTY` | 422 | Nhập từ khóa hoặc cụm từ |
| `QUERY_TOO_LONG` | 422 | Rút dưới 500 ký tự (cụm từ dưới 200) |
| `TOO_MANY_TERMS` | 422 | Mã tương thích hợp đồng cũ (các truy vấn dài trên 20 từ nay tự động chọn 20 từ khóa trọng tâm thay vì từ chối) |
| `PAGE_TOO_DEEP` | 422 | Thu hẹp bằng bộ lọc hoặc từ khóa cụ thể hơn |
| `RATE_LIMITED` | 429 | Chờ vài giây; theo process hoặc chia sẻ toàn cụm khi bật `EVIDENCE_STATE_STORE_URL` |
| `SEARCH_BUSY` | 429 | Đã đầy `EVIDENCE_SEARCH_SLOTS` và vượt `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS`; frontend tự thử lại có giới hạn theo `Retry-After` |
| `AUDIT_UNAVAILABLE` | 503 | Không thể ghi bền nhật ký kiểm toán cho truy vấn chứa tài liệu `>= Mật` (fail-closed); kiểm kết nối DB và `AuditBatchWriter` |
| `SEARCH_TIMEOUT` | 504 | Thu hẹp từ khóa/bộ lọc; kiểm tải DB và `statement_timeout` |
| `QUERY_TIMEOUT` (SSE chat) | — | Truy xuất hoặc kiểm lại căn cứ vượt ngân sách; thử lại |
| `DATABASE_NOT_CONFIGURED` | 503 | Chưa cấu hình DB |
| `INVALID_REQUEST` | 422 | Tham số sai (`page_size` > 50, UUID sai…) |

### Kiểm tra chỉ mục được dùng

```sql
SET enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT 1 FROM document_nodes n
WHERE n.tsv_indexed @@ plainto_tsquery('simple'::regconfig, 'báo cáo');
-- plan phải chứa document_nodes_tsv_indexed_gin (tương tự document_nodes_tsv_folded_gin cho n.tsv_folded)
```

Không thêm b-tree trên `document_nodes(document_version_id)`: planner sẽ dùng nó thay GIN
và làm truy vấn chậm hàng giây.

### Chuẩn hóa dữ liệu

- `GET /api/v1/system/mode` trả `search_normalization_status`
  (`current|stale|unavailable`), revision và số node cũ. `stale` nghĩa là có node chuẩn
  hóa bằng bảng biến thể dấu cũ; tìm kiếm có thể bỏ sót biến thể.
- Backfill: `python scripts/backfill_search_normalization.py --dry-run`, rồi chạy không
  `--dry-run`; chỉ tính lại `text_normalized`/`text_folded` theo `vietnamese-tone-v4`, không đổi chứng cứ gốc.
- Nạp từ điển viết tắt pháp lý khởi đầu: `python scripts/seed_legal_abbreviations.py` (tạo các mục `proposed` trong `concept_terms` để `REVIEWER` duyệt tại tab **Từ điển khái niệm**).
- Sau mỗi lượt phê duyệt văn bản, backend tự kích hoạt `refresh_corpus_stats()` ở tác vụ nền (coalesced sau commit) để không làm chậm `/approve`; sau đợt nạp hàng loạt lớn bằng script, nên chạy thêm `SELECT app_refresh_corpus_stats();` và `ANALYZE document_nodes;` để làm mới bảng IDF `corpus_term_df` và thống kê planner.
- Kiểm tải chuẩn nhiều luồng đồng thời: `python scripts/load_test_baseline.py --documents 200 --nodes-per-document 50 --concurrency 24`.
- Dọn số hiệu trùng lặp an toàn (giữ nguyên các VBHN khác năm và phụ lục/biểu mẫu kèm theo): `python scripts/deduplicate_document_numbers.py` (mặc định `--dry-run`, thêm `--apply` để xóa mềm các bản nháp trùng thực sự).
- Sửa tiêu đề/số hiệu mất dấu còn tồn đọng trong DB cũ: `python scripts/repair_ascii_metadata.py` (mặc định `--dry-run`, thêm `--apply` để khôi phục tiêu đề có dấu từ trang 1 và chuẩn hóa `/QĐ-`, `/NĐ-`).

## 5. Hiệu năng tham chiếu

Đo trên máy dev, dữ liệu HƯ CẤU 1.000 văn bản × 100 khoản, không ép tắt seqscan:

| Luồng | p50 |
|---|---:|
| Tìm kiếm từ khóa, 1.000 khoản khớp | khoảng 100–140 ms |
| Tìm kiếm không kết quả | 15–40 ms |
| Tìm kiếm từ có trong 99% khoản (chạm giới hạn 8.000) | 1,1–1,3 s |
| Truy xuất chat | 0,15–0,35 s |

Mục tiêu tạm p95 300 ms chỉ chốt sau khi đo trên máy Windows đích. Chạy lại:
`python scripts/benchmark_search.py --documents 1000 --nodes-per-document 100`.

## 6. Kiểm thử

```powershell
# Thư mục gốc của repo và runtime trên máy đang chạy
$repo = "<REPO_ROOT>"
$env:PYTHONPATH = "$repo\backend"
$env:EVIDENCE_TEST_DATABASE_URL = "postgresql://evidence_dev_admin:<password>@127.0.0.1:55432/postgres"
backend\.venv\Scripts\python.exe -m pytest backend/tests -q

pnpm --dir frontend lint
pnpm --dir frontend test
pnpm --dir frontend build
```

Kiểm thử PostgreSQL tạo rồi xóa lược đồ tạm. CI yêu cầu `EVIDENCE_TEST_DATABASE_URL`. Khi chạy cục bộ thiếu biến này, hãy đọc số bài bỏ qua. Dùng `Kiem-tra-hoi-dap.bat` để kiểm tra cục bộ hoặc `scripts/verify.ps1` khi có cơ sở dữ liệu kiểm thử. Để kiểm tra giao diện với API mô phỏng, đặt `$env:CHROME_PATH="<chrome.exe>"` rồi chạy `pnpm --dir frontend run e2e:search`.

## 7. Đánh giá chất lượng

Chỉ chạy khi có Gold [Không triển khai – xem ADR-010] đã được người nắm nghiệp vụ duyệt và văn bản đã duyệt:

```powershell
# Đánh giá kỹ thuật trên bộ HƯ CẤU (không triển khai Gold QA — xem ADR-010)
python evaluation/scripts/evaluate_search.py `
  --base-url https://<HOST>:<PORT> --token-env EVIDENCE_ACCESS_TOKEN `
  --queries evaluation/search_eval/queries_hucau.json --output evaluation/search_eval/reports
```

Case `approved_by=null` bị tách vào `hucau_metrics`; không có case duyệt thì
`quality_status=not_evaluated`. Không báo “đúng/đủ” khi chưa có báo cáo Gold [Không triển khai – xem ADR-010].

## 8. Sao lưu và rollback

- Migration `0030` gỡ cặp expression GIN dư thừa của `0006` và bổ sung các chỉ mục hỗ trợ; rollback bằng `0030_search_perf_and_missing_indexes.down.sql` trước khi rollback các bản trước (`0006_search_index.down.sql`). Không rollback schema khi chưa sao lưu.
- Không xóa `document_nodes`, `source_spans`, `source_pages` để “làm sạch” tìm kiếm.
- Tạm tắt trang tìm kiếm: ẩn mục điều hướng ở frontend hoặc chặn `/api/v1/search` ở reverse
  proxy; chat vẫn hoạt động.

## 9. Việc còn chờ owner

- Duyệt Gold [Không triển khai – xem ADR-010], chốt p95 trên máy đích; định nghĩa `exact_phrase_precision` (tử số: khoản
  gắn `exact_phrase` có đúng cụm từ; mẫu số: tổng khoản gắn `exact_phrase`; ca âm = 0).
- Danh mục `doc_type` đã được chuẩn hóa tập trung gồm **31 loại chuẩn hệ thống văn bản Việt Nam** tại `backend/app/documents/doc_types.py` và `frontend/src/components/documentDisplay.ts` (gồm 11 loại VBQPPL có cảnh báo hiệu lực, 3 loại điều hành/hợp nhất và 17 loại hành chính/văn bản Đảng/nội bộ); các bản ghi cũ dạng free-text vẫn hiển thị an toàn qua nhãn fallback.
- OCR cho PDF scan (đã nối Tesseract OCR kèm rà soát từng trang ở migration `0015_ocr_page_review.sql` và `documents/ocr.py` từ 08/11/2026); highlight bbox trong PDF (**[Không triển khai]** — trình xem mở đúng trang PDF kèm trích đoạn nguyên văn).
- Rate limit tìm kiếm đã hỗ trợ store dùng chung RAM-only qua `EVIDENCE_STATE_STORE_URL` (Valkey/Redis tắt RDB/AOF); `ResultSetStore`, phiên chat và trạng thái tổng hợp giữ trong RAM từng worker và được định tuyến cố định bằng sticky cookie (`lb_policy cookie` trong `deploy/r760-production/Caddyfile.example`) khi chạy nhiều worker; semaphore giới hạn đồng thời tại chỗ và cooldown 60 s của model `unreachable` vẫn tính theo từng process.

### Xếp hạng lại trên CPU ngày 28/12/2026

Tìm kiếm và Hỏi đáp có cấu hình xếp hạng lại độc lập, mặc định đều tắt. Với Qwen3-Reranker qua Ollama trong danh mục mô hình, ứng dụng chấm từng cặp câu hỏi và đoạn theo xác suất yes/no. Mặc định xét 40 ứng viên theo nhóm 10. Đầu vào lấy tối đa 280 ký tự quanh nơi tập trung nhiều vị trí khớp nhất. Nếu thiếu vị trí khớp, ứng dụng lấy phần đầu đoạn. Văn bản trích dẫn và tọa độ PDF vẫn giữ nguyên. Dịch vụ cross-encoder riêng có đầu vào riêng. Khi so sánh thời gian, giữ nguyên mô hình, số đoạn và tải CPU.
