# Phương án đảm bảo an ninh, an toàn dữ liệu, phân cấp độ mật văn bản và phân quyền tra cứu

> **Trạng thái:** Đã triển khai và kiểm thử (28/11/2026); bổ sung `0023`–`0026`, tối ưu hiệu năng/audit fail-closed & đồng bộ tài liệu 05/12/2026.  
> **Ngày lập:** 2026-11-28 · **Đồng bộ:** 2026-12-05  
> **Tài liệu liên quan:** [threat-model.md](threat-model.md)

---

## 1. Phạm vi & Bối cảnh triển khai

- **Bối cảnh hạ tầng:** Hệ thống vận hành trên **mạng LAN độc lập (không kết nối Internet)** đã tuân thủ quy chuẩn hạ tầng và mật mã của Ban Cơ yếu Chính phủ.
- **Phạm vi phương án:** Tập trung toàn bộ vào **tầng mã nguồn ứng dụng** (`Evidence_RAG_Handoff`) gồm: Cơ sở dữ liệu (PostgreSQL + `pgvector`), Backend API & Worker (FastAPI / Python), Đường tìm kiếm & AI cục bộ (Ollama), Lưu trữ tệp nguồn bất biến, Nhật ký kiểm toán (`audit_events`) và Giao diện người dùng (React/TypeScript).
- **Nguyên tắc bảo toàn hiện trạng:** Các thành phần và quy trình hiện hữu không nằm trong phạm vi điều chỉnh (bao gồm quyền của `SYS_ADMIN`, 5 vai trò gốc, cách hiển thị văn bản gốc trên trình duyệt) được **giữ nguyên**, chỉ bổ sung ràng buộc kiểm soát độ mật và bảo mật dữ liệu theo đúng yêu cầu đã chốt.

---

## 2. Khung pháp lý Việt Nam mới nhất (cập nhật 2024–2026) làm cơ sở đối chiếu

| Lĩnh vực | Văn bản quy phạm pháp luật | Hiệu lực | Yêu cầu đối với thiết kế phần mềm |
| :--- | :--- | :--- | :--- |
| **Bảo vệ bí mật nhà nước** | **Luật Bảo vệ bí mật nhà nước số 117/2025/QH15** *(thay thế Luật 29/2018/QH14)*<br>**Nghị định 63/2026/NĐ-CP** *(thay thế NĐ 26/2020/NĐ-CP; các Phụ lục biểu mẫu thay thế Thông tư 24/2020/TT-BCA)*<br>**Thông tư 39/2026/TT-BCA** *(trong lực lượng CAND)* | 01/03/2026<br>01/03/2026<br>28/04/2026 | Định danh 3 độ mật đúng thứ bậc, khái niệm *"Văn bản điện tử bí mật nhà nước"* và *"Mạng LAN độc lập"*; thời hạn bảo vệ mặc định 10/20/30 năm; ghi nhận số đăng ký mật, giải mật, gia hạn, thu hồi; cấm đưa/lợi dụng AI làm lộ bí mật nhà nước. |
| **An ninh mạng & Cấp độ hệ thống** | **Luật An ninh mạng số 116/2025/QH15** *(hợp nhất Luật ATTTM 2015 & Luật ANM 2018 về một đầu mối **Bộ Công an**)*<br>**Nghị định 331/2026/NĐ-CP** *(bảo vệ an ninh mạng hệ thống thông tin theo cấp độ 1–5)*<br>**Nghị định 333/2026/NĐ-CP** *(hướng dẫn thi hành Luật ANM)*<br>Tham chiếu kỹ thuật: **TCVN 11930:2017** | 01/07/2026<br>19/08/2026<br>19/08/2026 | Áp dụng **cấp độ cao nhất** trên hệ thống dùng chung, cấm chia tách hình thức; kiểm soát truy cập chặt chẽ, mã hóa dữ liệu, lưu vết nhật ký kiểm toán và kiểm tra toàn vẹn. |
| **Quản trị & Phân loại dữ liệu** | **Luật Dữ liệu số 60/2024/QH15**<br>**Nghị định 165/2025/NĐ-CP** | 01/07/2025<br>01/07/2025 | Phân loại dữ liệu theo mức độ quan trọng (Điều 13: dữ liệu cốt lõi, dữ liệu quan trọng, dữ liệu khác); áp dụng kiểm soát truy cập và bảo vệ tương ứng. |
| **Bảo vệ dữ liệu cá nhân** | **Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15**<br>**Nghị định 356/2025/NĐ-CP** | 01/01/2026<br>01/01/2026 | Kiểm soát truy cập, lưu vết nhật ký và không làm lộ dữ liệu cá nhân trong văn bản hành chính/hồ sơ nội bộ. |
| **Trí tuệ nhân tạo & Công nghệ số** | **Luật Trí tuệ nhân tạo số 134/2025/QH15**<br>**Luật Công nghiệp công nghệ số số 71/2025/QH15** | 01/03/2026<br>01/01/2026 | Kiểm soát AI theo mức độ rủi ro, con người giám sát (evidence-first), gắn nhãn nhận diện nội dung do AI tổng hợp. |
| **Cơ yếu & Lưu trữ** | **Luật Cơ yếu 2011**<br>**Luật Lưu trữ số 33/2024/QH15**<br>**Nghị định 30/2020/NĐ-CP** *(công tác văn thư)* | Đang hiệu lực<br>01/07/2025<br>Đang hiệu lực | Chuẩn hóa vòng đời lưu trữ, quản lý phiên bản bất biến, mở rộng giao diện cắm module mật mã Ban Cơ yếu khi cần. |

### Lưu ý pháp lý quan trọng về thứ bậc độ mật

Theo **Luật Bảo vệ bí mật nhà nước số 117/2025/QH15** và **Nghị định 63/2026/NĐ-CP**, thứ bậc độ mật tăng dần là:

$$\text{Thường (0)} < \text{Mật (1 — 10 năm)} < \text{Tối mật (2 — 20 năm)} < \text{Tuyệt mật (3 — 30 năm, cao nhất)}$$

Mọi phép so sánh quyền trong CSDL và ứng dụng đều dùng cột số nguyên `classification_rank` (`0..3`) để tránh sai sót đảo thứ tự giữa **Tối mật (`2`)** và **Tuyệt mật (`3`)**.

---

## 3. Đánh giá hiện trạng hệ thống `Evidence_RAG_Handoff`

### 3.1. Nền tảng sẵn có trong mã nguồn

- **Chế độ AI cục bộ bắt buộc:** Đã khóa `AI_OPERATING_MODE=LOCAL`, loại bỏ route API ngoài và giới hạn `privacy_zone IN ('internal', 'restricted')` tại `backend/app/migrations/0019_local_only_cleanup.sql` và `backend/app/config.py`.
- **Mô hình vai trò & xác thực:** Đã có 5 vai trò (`USER`, `CURATOR`, `REVIEWER`, `SYS_ADMIN`, `AUDITOR`) trong `backend/app/auth_acl/policy.py`; mật khẩu băm bằng `scrypt`, khóa tài khoản sau 5 lần đăng nhập sai (`MAX_FAILED_LOGINS = 5`, khóa 15 phút), bearer token opaque lưu dưới dạng SHA-256 trong `backend/app/auth_acl/service.py`.
- **Truy vấn gắn ngữ cảnh người dùng:** Sử dụng `set_config('app.user_id', ..., true)`, CTE `ALLOWED_DOCUMENTS_SQL` và view `authorized_categories` / `authorized_nodes` tại `backend/app/migrations/0001_core.sql`, `backend/app/migrations/0016_document_management.sql` và `backend/app/storage/authorized_search.py`.
- **Quy trình quản lý văn bản khép kín 4 bước:** Upload PDF/Word/TXT tạo bản nháp (`backend/app/documents/draft.py`) → rà soát OCR & review task → duyệt 2 người (`submitted_by <> reviewer_id` trong `backend/app/documents/review.py`) → sửa đổi qua phiên bản mới (`backend/app/documents/management_write.py`) → tạm ngưng/xóa mềm theo lô có lý do.
- **Chống trùng lặp & Toàn vẹn nguồn:** Chặn trùng SHA-256 file PDF (`409 DUPLICATE_PDF_HASH`) tại `backend/app/api/v1/admin.py`; phát hiện trùng toàn bộ nội dung văn bản gốc qua `native_text_fingerprint_v1` tại `backend/app/documents/deduplication.py`; kiểm tra SHA-256 trước khi trả tệp tại `backend/app/documents/provenance.py` và `backend/app/api/v1/original_response.py`.
- **Nhật ký kiểm toán nối chuỗi băm:** Bảng `audit_events` nối chuỗi SHA-256 có `pg_advisory_xact_lock` và hàm kiểm tra toàn vẹn `verify_audit_chain()` tại `backend/app/audit.py`.

### 3.2. Các khoảng trống bảo mật tầng code trước khi triển khai (đã xử lý trong mục 4)

1. **Cột độ mật chưa được thực thi:** `documents.classification_level` đã tồn tại trong `0001_core.sql` nhưng chưa được kiểm tra ở bất kỳ truy vấn tìm kiếm, API hay giao diện nào.
2. **Thiếu bậc độ mật của tài khoản (`clearance_rank`) & phạm vi toàn kho (`all_categories`):** Tài khoản `USER`, `CURATOR`, `REVIEWER` chưa phân biệt 4 bậc độ mật (`0..3`).
3. **Chưa có PostgreSQL Row-Level Security (RLS):** Hiện kiểm soát mới nằm ở tầng view/SQL ứng dụng — nếu có truy vấn mới quên join `ALLOWED_DOCUMENTS_SQL`, CSDL không tự chặn.
4. **Chỉ mục Vector (`node_embeddings`) dùng chung:** `backend/app/storage/embeddings.py` lập chỉ mục tất cả node vào chung một HNSW index, vừa dễ gây thiếu hụt ứng viên sau lọc vừa chưa tách vùng độ mật.
5. **Hai điểm lộ thông tin bản nháp:**
   - `backend/app/documents/deduplication.py` (`find_content_matches`) cho phép thấy tiêu đề/số hiệu bản nháp `draft`/`pending_review` trùng nội dung mà không kiểm tra độ mật.
   - `backend/app/documents/management_access.py` (`STAFF_SCOPE`) cho phép `REVIEWER` thấy bản nháp chưa gán danh mục (`unassigned`) không phân biệt độ mật.
6. **Các đường phân tích & quản lý mở rộng chưa gắn bậc độ mật:** `comparison/service.py`, `conflicts/store.py`, `effectivity/service.py`, `documents/page_text.py`, `documents/ocr_ai_jobs.py` mới kiểm tra danh mục/ACL, chưa lọc theo độ mật.
7. **Tệp gốc trên đĩa chưa mã hóa Envelope Encryption:** Tệp lưu dưới `EVIDENCE_DOCUMENT_STORE_ROOT` mới có kiểm tra SHA-256, chưa mã hóa khóa theo từng phiên bản/độ mật.
8. **Nhật ký `audit_events` chưa phủ hoạt động tra cứu/đọc/từ chối truy cập văn bản mật.**

---

## 4. Phương án thiết kế chi tiết đã chốt (6 trụ cột tầng code)

### 4.1. Phân cấp 4 mức độ mật văn bản

Chuẩn hóa đồng bộ 1-1 hai cột trên bảng `documents`:

| `classification_rank` | `classification_level` | Nhãn hiển thị | Thời hạn bảo vệ mặc định *(ghi nhận quản lý)* |
| :---: | :--- | :--- | :--- |
| **`0`** | `THUONG` *(mặc định)* | **Thường** | Không giới hạn |
| **`1`** | `MAT` | **Mật** | 10 năm |
| **`2`** | `TOI_MAT` | **Tối mật** | 20 năm |
| **`3`** | `TUYET_MAT` | **Tuyệt mật** *(cao nhất)* | 30 năm |

Metadata bảo mật bổ sung trên `documents`:
- `classification_rank SMALLINT NOT NULL DEFAULT 0 CHECK (classification_rank BETWEEN 0 AND 3)`
- `classification_state TEXT NOT NULL DEFAULT 'active' CHECK (classification_state IN ('active', 'extended', 'declassified', 'recalled'))`
- `secret_registry_no TEXT` *(số đăng ký sổ mật đến/đi)*
- `protect_until DATE` *(ngày hết thời hạn bảo vệ)*
- `classified_by UUID REFERENCES users(id)`, `classified_at TIMESTAMPTZ`
- `declassified_by UUID REFERENCES users(id)`, `declassified_at TIMESTAMPTZ`, `classification_note TEXT`
- `explicit_acl_only BOOLEAN NOT NULL DEFAULT FALSE` *(mặc định `FALSE` — chỉ bật cho văn bản đặc biệt cần giới hạn đích danh từng người)*

### 4.2. Phân quyền 2 trục (Giữ nguyên 5 Role × 4 bậc `clearance_rank`)

Giữ nguyên 5 vai trò hiện tại trong `backend/app/auth_acl/policy.py`: `USER`, `CURATOR`, `REVIEWER`, `SYS_ADMIN`, `AUDITOR`. Bổ sung lên bảng `users`:
- `clearance_rank SMALLINT NOT NULL DEFAULT 0 CHECK (clearance_rank BETWEEN 0 AND 3)`
- `clearance_expires_at TIMESTAMPTZ` *(NULL = không giới hạn)*
- `all_categories BOOLEAN NOT NULL DEFAULT FALSE` *(bật cho phép người dùng tra cứu toàn bộ danh mục trong phạm vi `<= clearance_rank` mà không cần gán từng danh mục hay từng văn bản)*

#### Quy tắc phân quyền theo từng vai trò:
- **`USER` (phân 4 bậc `0..3`):**
  - Bậc `0` (**Thường**): tra cứu văn bản `classification_rank = 0`.
  - Bậc `1` (**Mật**): tra cứu văn bản `classification_rank <= 1` *(Thường + Mật)*.
  - Bậc `2` (**Tối mật**): tra cứu văn bản `classification_rank <= 2` *(Thường + Mật + Tối mật)*.
  - Bậc `3` (**Tuyệt mật**): tra cứu văn bản `classification_rank <= 3` *(Thường + Mật + Tối mật + Tuyệt mật)*.
  - **Cơ chế mở rộng cho kho lớn (hàng trăm văn bản mật/tối mật/tuyệt mật):** Mặc định không yêu cầu gán `document_acl` cho từng văn bản. Người dùng bậc `2` hoặc `3` có `all_categories = TRUE` tự động xem được toàn bộ văn bản ở mức `<= clearance_rank`; người dùng theo mảng chuyên môn có `all_categories = FALSE` thì xem toàn bộ văn bản `<= clearance_rank` thuộc các danh mục trong `category_acl`. Chỉ những văn bản ngoại lệ được bật `explicit_acl_only = TRUE` mới bắt buộc có tên trong `document_acl`.
- **`SYS_ADMIN`:** **Giữ nguyên hoàn toàn như hiện tại** — quản trị tài khoản (thêm quyền thiết lập `clearance_rank`, `clearance_expires_at`, `all_categories`), quản trị danh mục/ACL, quản lý kho văn bản (metadata, `suspend`/`resume`/`delete`/`restore`), model AI và embedding; giữ nguyên nguyên tắc không tự động đọc nội dung trang hay tải tệp gốc khi không có `can_read`.
- **`CURATOR`:** Chỉ nhập, sửa metadata/OCR và gán độ mật trong giới hạn `classification_rank <= clearance_rank` của bản thân.
- **`REVIEWER`:** Chỉ xem và duyệt/từ chối văn bản có `classification_rank <= clearance_rank` của bản thân; giữ nguyên quy tắc `submitted_by <> reviewer_id`.
- **`AUDITOR`:** Giữ nguyên quyền chỉ đọc `audit_events` và chạy `verify_audit_chain()`.

### 4.3. Khóa cứng ở tầng CSDL & Tìm kiếm không rò rỉ

- **Helper ngữ cảnh giao dịch tập trung `set_security_context(connection, principal)`:** Thiết lập đồng bộ `app.user_id` và `app.clearance_rank` trong transaction thay cho các lời gọi rời rạc.
- **PostgreSQL Row-Level Security (RLS):**
  - Tạo vai trò DB ứng dụng không có `SUPERUSER` và `NOBYPASSRLS`.
  - Bật `ENABLE ROW LEVEL SECURITY` và `FORCE ROW LEVEL SECURITY` trên các bảng: `documents`, `document_versions`, `document_nodes`, `source_pages`, `source_spans`, `node_embeddings`, `node_amendments`, `document_ocr_edits`, `conflict_review_runs`, `conflict_findings`.
  - Hàm SQL chuẩn `app_document_readable(doc_id UUID)` kiểm tra đồng thời:
    1. Tài khoản còn hoạt động (`disabled_at IS NULL`), `clearance_rank >= d.classification_rank`, chưa hết `clearance_expires_at`.
    2. Văn bản còn hiệu lực hiển thị (`deleted_at IS NULL`, `suspended_at IS NULL`, `classification_state <> 'recalled'`).
    3. Phạm vi truy cập: nếu `d.explicit_acl_only = TRUE` thì bắt buộc có `document_acl` (`can_query = TRUE`); ngược lại thỏa `u.all_categories = TRUE` hoặc `category_acl` hoặc `document_acl`.
- **Áp dụng đồng bộ trên toàn bộ đường tìm kiếm & phân tích:**
  - Cập nhật `ALLOWED_DOCUMENTS_SQL`, view `authorized_nodes` và toàn bộ các kênh: `authorized_search.py`, `search.py`, `comprehensive.py`, `chat_retrieval.py`, `comparison/service.py`, `conflicts/store.py`, `effectivity/service.py`, `page_text.py`, `ocr_ai_jobs.py`.
  - **Phân vùng chỉ mục Vector (`node_embeddings`):** Bổ sung cột `classification_rank` (đồng bộ từ `documents`) và tạo **partial HNSW index riêng theo từng cấp (`0..3`)** trong `embeddings.py` để truy vấn ngữ nghĩa chỉ duyệt các cấp `<= clearance_rank`.
  - **Chống lộ thông tin (Anti-Oracle):**
    - Tìm đúng số hiệu/ID vượt độ mật trả về rỗng hoặc `404` thống nhất như không tồn tại (không trả `403` làm lộ sự tồn tại).
    - Không cộng văn bản vượt quyền vào `documents_in_scope` hay các bộ đếm tổng hợp.
    - Lọc `chat_retrieval.relations` và `comprehensive._relation_hits` bảo đảm **cả hai đầu** (`source_document_id` và `target_document_id`) đều đọc được.
    - Vá `deduplication.py` (`find_content_matches`) và `management_access.py` (`STAFF_SCOPE`) lọc theo `d.classification_rank <= clearance_rank`.
  - **Vô hiệu hóa cache & Thu hồi phiên tức thì:** Mở rộng trigger `bump_document_lookup_revision()` khi đổi `classification_rank`, `clearance_rank`, `all_categories`, `explicit_acl_only` hoặc ACL; khóa `ResultSetStore` theo `(principal_id, clearance_rank, lookup_revision)`; khi hạ `clearance_rank` hoặc vô hiệu hóa tài khoản thì hủy toàn bộ phiên `auth_sessions` đang hoạt động và xóa RAM `memory`.

### 4.4. Tầng AI cục bộ — Chốt theo phương án 1B

- **Ngưỡng cấu hình `EVIDENCE_MAX_AI_CLASSIFICATION_RANK` (mặc định `3`):** Cho phép AI cục bộ (Ollama) chạy tổng hợp, tóm tắt, rerank, gợi ý khái niệm và rà soát mâu thuẫn cho **cả 4 cấp** (`Thường`, `Mật`, `Tối mật`, `Tuyệt mật`). Quản trị viên có thể hạ ngưỡng xuống `0`/`1`/`2` qua biến môi trường bất kỳ lúc nào mà không cần sửa code.
- **High-Water Mark (Nhãn mực nước cao nhất):** Mọi câu trả lời AI / tổng hợp / so sánh tự động gắn nhãn độ mật cao nhất trong tập bằng chứng được trích dẫn (`max(ev.classification_rank)`).
- **Bảo vệ hội thoại & log:** Phiên chat chạm văn bản có `classification_rank >= 1` bị ép về `persistence_state = 'ephemeral'` (không lưu dài hạn xuống DB) và chặn ghi nội dung prompt/trích đoạn mật vào log ứng dụng.

### 4.5. Hiển thị văn bản gốc & Mã hóa tệp nguồn — Chốt theo phương án 2

- **Hiển thị văn bản gốc như hiện tại:** Giữ nguyên cơ chế mở PDF và tải tệp gốc trên `/api/v1/citations/{citation_id}/pdf`, `/api/v1/citations/{citation_id}/original` và giao diện người dùng hiện có; mọi lượt truy cập đều kiểm tra cứng `document.classification_rank <= principal.clearance_rank` + ACL hợp lệ (kèm kiểm tra `can_export` trên `/original`).
- **Mã hóa tệp trên đĩa (`EVIDENCE_DOCUMENT_STORE_ROOT`):** Áp dụng Envelope Encryption (`AES-256-GCM`) tại `backend/app/documents/provenance.py` qua interface `KeyProvider` trừu tượng (mặc định adapter cục bộ theo từng bậc độ mật, sẵn sàng gắn thư viện/module mật mã Ban Cơ yếu); giữ tương thích ngược đọc tệp cũ chưa mã hóa (`enc_version = 0`); kiểm tra lại `original_file_sha256` sau giải mã và xóa an toàn tệp tạm khi xử lý OCR/convert.

### 4.6. Nhật ký kiểm toán & Giao diện người dùng

- **Mở rộng `audit_events` (`backend/app/audit.py`):** Giữ nguyên cơ chế nối chuỗi SHA-256 hiện có; ghi nhận thêm đối với thao tác liên quan văn bản `>= MAT`: `search.executed` *(chỉ ghi `query_sha256` và `document_ids`, không ghi text truy vấn mật)*, `citation.viewed`, `document.pdf_viewed`, `document.original_viewed`, `access.denied`, `security.clearance_updated`, `security.classification_updated`, `document.declassified`.
- **Frontend (`frontend/src/`):**
  - Hiển thị huy hiệu độ mật (`Thường`, `Mật`, `Tối mật`, `Tuyệt mật`) trên thẻ tài liệu, câu trả lời AI (High-Water Mark), màn hình so sánh, rà soát mâu thuẫn và quản lý tài liệu.
  - Bộ lọc tìm kiếm độ mật chỉ hiển thị các bậc `0..user.clearance_rank`.
  - Trong `AdminPortal.tsx`, `DraftReviewPanel.tsx`, `AdminDocumentDetail.tsx`: thêm trường quản lý `clearance_rank`, `all_categories` cho tài khoản và chọn độ mật / số đăng ký mật / `explicit_acl_only` cho văn bản.

---

## 5. Bảng tổng hợp các quyết định đã chốt

| Hạng mục | Quyết định đã chốt |
| :--- | :--- |
| **Phạm vi thực hiện hiện tại** | Chỉ thiết kế & triển khai ở tầng mã nguồn ứng dụng; hạ tầng mạng LAN độc lập & thẩm định pháp lý do hạ tầng theo chuẩn Ban Cơ yếu đảm nhiệm. |
| **Thứ bậc độ mật** | `0: Thường` < `1: Mật` < `2: Tối mật` < `3: Tuyệt mật` (cao nhất). |
| **Cấp quyền cho `USER` bậc Tối mật / Tuyệt mật** | Xem toàn bộ văn bản ở bậc `<= clearance_rank` theo `category_acl` hoặc bật `all_categories = TRUE`; không bắt gán tay từng văn bản (`explicit_acl_only = FALSE` mặc định). |
| **Vai trò `SYS_ADMIN`** | **Giữ nguyên hoàn toàn như hiện tại** (quản trị tài khoản gồm cả `clearance_rank` & ngoại lệ quyền, quản trị kho metadata & trạng thái, không tự động đọc nội dung/file gốc nếu thiếu `can_read`). |
| **Ngưỡng AI cục bộ (Phương án 1B)** | Mặc định `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3` (chạy AI cục bộ cho cả 4 cấp), cấu hình được qua biến môi trường. |
| **Hiển thị văn bản gốc (Phương án 2)** | Giữ nguyên cách hiển thị văn bản gốc như hiện tại trên trình duyệt, phân quyền truy cập chặt theo từng mức độ mật của tài khoản. |

---

## 6. Bổ sung & cập nhật thực tế khi triển khai (28/11/2026)

Sau khi hoàn thiện mã nguồn bảo mật 4 cấp (`0020`–`0021`), hệ thống đã được tinh chỉnh và hoàn thiện thêm các hạng mục sau:

1. **Mở rộng view tra cứu theo cấp độ mật (`0022_authorized_categories_all_categories.sql`) & giữ ABAC theo danh mục:**
   - Cập nhật view `authorized_categories` để tài khoản bật `all_categories = TRUE` tự động truy cập mọi danh mục đang hoạt động đạt ngưỡng `clearance_rank`; đồng thời **giữ nguyên** mặc định `users.all_categories BOOLEAN NOT NULL DEFAULT FALSE` (`0020_classification_and_clearance.sql`) và khối **Danh mục được tra cứu** (`Truy cập tất cả danh mục` + danh sách danh mục) trên form tài khoản để `SYS_ADMIN` vẫn phân quyền chi tiết từng danh mục khi cần.
   - Khi gắn vai trò `REVIEWER`, form tự chọn sẵn các danh mục đang hoạt động ở ô **Danh mục được xác nhận hiệu lực (người duyệt)** nếu quản trị viên chưa tích chọn, và vẫn giữ cơ chế ngoại lệ `explicit_acl_only` (`document_acl`) trên từng tài liệu khi cần khoanh vùng riêng.
2. **Chuẩn hóa tiếng Việt 100%, rà soát luồng nghiệp vụ và nâng cấp bộ biểu tượng (Phương án A):**
   - Việt hóa toàn bộ tên vai trò đúng theo `roleLabels.ts` (`USER` → `Người tra cứu`, `CURATOR` → `Biên tập nguồn`, `REVIEWER` → `Thẩm định nguồn`, `SYS_ADMIN` → `Quản trị hệ thống`, `AUDITOR` → `Kiểm toán`), nhãn nhật ký kiểm toán, nhãn cơ quan ban hành trong quy tắc thứ bậc (`AuthorityRulesPanel`, xóa mã regex thô và mã quy tắc tiếng Anh) và xóa toàn bộ ghi chú giải thích nội bộ dư thừa trên các trang người dùng/kiểm duyệt.
   - Vá logic luồng: ẩn tab **Thẩm định mâu thuẫn** (`admin triage`) khỏi giao diện quản trị với tài khoản không có vai trò `REVIEWER` (`canReview`; lưu ý API backend dùng `require_document_reviewer` nên vẫn chấp nhận `CURATOR`/`REVIEWER`), bổ sung bộ chọn tài liệu trực tiếp trên màn hình hiệu lực (`EffectivityReviewPanel`).
   - Nâng cấp toàn diện giao diện bằng bộ icon offline `lucide-react` (`^1.83.0`) đóng gói nội bộ qua Vite (không gọi CDN ngoài).
3. **Kết quả kiểm thử & mở rộng migration (`0023`–`0026`) và tối ưu hiệu năng bảo mật (04–05/12/2026):**
   - Tại mốc `28/11/2026` (`22` cặp migration `0001`–`0022`): Backend trên PostgreSQL 18.6 + `pgvector` đạt `451 passed, 1 warning`, `ruff check app tests` và `mypy app` (`121` file nguồn) sạch lỗi.
   - Hiện tại repo có **26** cặp migration (`0001`–`0026`, bổ sung `0023_admin_safeguards`, `0024_rls_search_performance`, `0025_perf_auth_rls_triggers`, `0026_search_tsvector_and_df_cache`).
   - **Bảo toàn 100% nguyên tắc an ninh ở quy mô tải lớn:**
     - **Xác thực thu hồi 0 giây:** `resolve_token` gộp về 1 truy vấn SQL duy nhất (không cache bỏ qua DB) và giãn tần suất cập nhật `last_activity_at` mỗi 30 giây, giữ nguyên hiệu lực thu hồi phiên tức thì cho mọi cấp độ mật.
     - **Audit gom lô Fail-Closed (`AuditBatchWriter`):** gom lô ghi `audit_events` trong một transaction (`append_audit_batch`) vẫn giữ nguyên chuỗi băm SHA-256 liên tục (`verify_audit_chain` 100% hợp lệ); mọi truy vấn trả tài liệu `classification_rank >= 1` (`Mật`/`Tối mật`/`Tuyệt mật`) buộc ghi bền audit thành công hoặc trả **`503 AUDIT_UNAVAILABLE`** (fail-closed, không bao giờ lọt dữ liệu mật khi audit lỗi).
     - **Cache PDF chỉ cho tài liệu công khai (`_PublicPdfCache`):** chỉ cache byte PDF có `classification_rank = 0` (`Thường`); tài liệu `>= Mật` không bao giờ nằm trong cache dùng chung.
     - **StateStore đa worker thuần RAM (`EVIDENCE_STATE_STORE_URL`):** khi triển khai cụm nhiều worker dùng Valkey/Redis, cấu hình bắt buộc tắt lưu đĩa (`save ""`, `appendonly no`) để tuân thủ nguyên tắc dữ liệu phiên chỉ nằm trên RAM.
   - Xem số liệu kiểm thử và benchmark mới nhất tại [implementation-status.md](implementation-status.md).
