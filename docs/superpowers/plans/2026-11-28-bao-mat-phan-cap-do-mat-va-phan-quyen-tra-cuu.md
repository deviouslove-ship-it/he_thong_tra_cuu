# Kế hoạch triển khai: Bảo mật dữ liệu, Phân cấp độ mật văn bản & Phân quyền tra cứu

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai đầy đủ ở tầng mã nguồn phương án phân cấp 4 độ mật văn bản (`Thường`, `Mật`, `Tối mật`, `Tuyệt mật`), phân quyền tra cứu/nhập/duyệt 4 bậc cho tài khoản (không bắt gán tay từng văn bản ở mức Tối mật/Tuyệt mật), khóa cứng bằng PostgreSQL RLS, cô lập vector/AI/cache và mã hóa tệp nguồn theo phương án đã chốt.

**Architecture:** Thiết kế phòng thủ nhiều lớp ở tầng ứng dụng & CSDL, chia thành **4 Phase triển khai tuần tự (Tasks S1–S12)**:
- **Phase 1 — Schema, Clearance & PostgreSQL RLS (`S1–S3`):** Bổ sung migration `0020` & `0021`, chuẩn hóa thứ bậc `classification_rank (0..3)`, bổ sung `users.clearance_rank` & `users.all_categories`, giữ nguyên 5 vai trò (bao gồm giữ nguyên quyền `SYS_ADMIN`), tập trung hóa `set_security_context()`, bật `FORCE ROW LEVEL SECURITY` dưới DB role `NOBYPASSRLS`, thu hồi phiên tức thì khi hạ bậc.
- **Phase 2 — Tìm kiếm 4 kênh, Partial HNSW, AI High-Water Mark & Vá 5 điểm rò rỉ (`S4–S7`):** Cập nhật `ALLOWED_DOCUMENTS_SQL`, `authorized_nodes`, 4 kênh tìm kiếm & `ResultSetStore`; tách partial HNSW index theo `classification_rank`; gắn High-Water Mark + `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3` (Phương án 1B) + phiên `ephemeral` cho nội dung mật; vá `deduplication`, `management_access`, `comparison`, `conflicts`, `effectivity`/`ocr_ai`.
- **Phase 3 — Mã hóa tệp nguồn, Kiểm soát truy cập bản gốc & Audit (`S8–S9`):** Triển khai `KeyProvider` + Envelope Encryption `AES-256-GCM` tại `provenance.py` (giữ tương thích đọc file cũ); giữ nguyên cách hiển thị văn bản gốc hiện tại theo đúng mức độ mật của user (Phương án 2) kèm kiểm soát `can_export` và mở rộng `audit_events`.
- **Phase 4 — Frontend & Bộ kiểm thử bảo mật toàn diện (`S10–S12`):** Cập nhật UI phân cấp độ mật, bộ lọc tìm kiếm, quản trị `clearance_rank`/`all_categories` trong Admin Portal, hoàn thiện bộ test ma trận 4×4, RLS, Anti-Oracle, mã hóa đĩa & audit.

**Tech Stack:** Python 3.12, FastAPI, asyncpg, PostgreSQL 16 + pgvector, `cryptography` (AES-256-GCM), Ollama local, React + TypeScript + Vite + Vitest.

**Tài liệu phương án & đối chiếu trong repo:**
- Phương án kiến trúc đã chốt: [docs/phuong-an-bao-mat-va-phan-cap-do-mat.md](../../../docs/phuong-an-bao-mat-va-phan-cap-do-mat.md)
- Threat model nền tảng: [docs/threat-model.md](../../../docs/threat-model.md)

---

## 1. Hiện trạng mã nguồn đã đối chiếu & Ràng buộc toàn cục (Global Constraints)

### 1.1. Thành phần hiện hữu liên quan trực tiếp trong codebase

| Thành phần | Vị trí thực tế | Hiện trạng đã xác nhận |
| :--- | :--- | :--- |
| Schema cốt lõi & phân quyền | `backend/app/migrations/0001_core.sql`, `0002_auth_admin.sql`, `0016_document_management.sql`, `0019_local_only_cleanup.sql` | `documents.classification_level` đã có (`DEFAULT 'internal'`) nhưng chưa được thực thi; `category_acl` / `document_acl` có `can_query`, `can_export`; đã có view `authorized_categories`, `authorized_nodes` và trigger `bump_document_lookup_revision()`; migration `0019` đã khóa `mode = 'LOCAL'` và `privacy_zone IN ('internal', 'restricted')`. **Migration kế tiếp là `0020` và `0021`.** |
| Chính sách vai trò & xác thực | `backend/app/auth_acl/policy.py`, `backend/app/auth_acl/service.py`, `backend/app/api/v1/auth.py`, `backend/app/api/v1/guards.py` | Có 5 role `USER`, `CURATOR`, `REVIEWER`, `SYS_ADMIN`, `AUDITOR`; `scrypt` + lockout 5 lần; token opaque SHA-256; `Principal` hiện chỉ có `id`, `roles`, `category_ids`, `document_ids`. |
| Tìm kiếm & truy xuất RAG | `backend/app/storage/authorized_search.py`, `search.py`, `comprehensive.py`, `chat_retrieval.py`, `embeddings.py`, `citations.py`, `lookup_visibility.py` | Dùng `set_config('app.user_id', ..., true)` rời rạc theo từng service; `ResultSetStore` lưu kết quả trong RAM chưa khóa theo `clearance_rank`; `node_embeddings` chưa phân vùng HNSW theo độ mật. |
| Quản lý văn bản & rò rỉ nháp | `backend/app/documents/draft.py`, `deduplication.py`, `management_access.py`, `management_read.py`, `management_write.py`, `review.py`, `page_text.py`, `ocr_ai_jobs.py`, `provenance.py` | `find_content_matches` mở tất cả `draft`/`pending_review` không lọc độ mật; `STAFF_SCOPE` cho `REVIEWER` thấy mọi bản nháp `unassigned`; `management_read.py` cho `SYS_ADMIN` xem danh sách metadata toàn kho; `provenance.py` lưu PDF/source nguyên bản kiểm tra SHA-256 chưa mã hóa. |
| Phân tích & AI | `backend/app/comparison/service.py`, `comparison/summarize.py`, `conflicts/store.py`, `conflicts/worker.py`, `effectivity/service.py`, `synthesis/service.py`, `memory/service.py` | Kiểm tra theo `ALLOWED_DOCUMENTS_SQL` / `set_config('app.user_id', ...)`, chưa có High-Water Mark độ mật và chưa có `EVIDENCE_MAX_AI_CLASSIFICATION_RANK`. |
| Audit, Config & API chính | `backend/app/audit.py`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/admin_services.py`, `backend/app/api/v1/admin.py`, `backend/app/api/v1/original_response.py` | `audit_events` dùng chuỗi băm SHA-256 + `pg_advisory_xact_lock`; `/citations/{id}/pdf` và `/original` trả `no-store` nhưng chưa kiểm tra `classification_rank` hay `can_export`. |
| Frontend & Cổng kiểm định | `frontend/src/types.ts`, `api/client.ts`, `pages/AdminPortal.tsx`, `pages/SearchPage.tsx`, `pages/EvidenceChat.tsx`, `components/DocumentCard.tsx`, `AiAnswerView.tsx`, `DraftReviewPanel.tsx`, `AdminDocumentManager.tsx`, `AdminDocumentDetail.tsx`, `CompareDiffView.tsx`, `ConflictFindingCard.tsx`; `scripts/validate_migrations.py`, `scripts/validate_no_literal_runtime_paths.py`, `scripts/export_openapi.py`, `backend/tests/test_auth_and_admin_portal.py` | `test_auth_and_admin_portal.py` kiểm tra danh sách file migration tường minh; repo có script kiểm tra migration, đường dẫn cứng và OpenAPI schema. |

### 1.2. Global Constraints (Bắt buộc tuân thủ trong suốt quá trình code)

1. **Thứ bậc độ mật bất biến:** `0 = THUONG` < `1 = MAT` < `2 = TOI_MAT` < `3 = TUYET_MAT`. Mọi so sánh trong Python, SQL và RLS phải sử dụng `classification_rank` (`0..3`), luôn đồng bộ với `classification_level`.
2. **Giữ nguyên quyền hiện tại của `SYS_ADMIN` & 5 vai trò gốc:** Không thêm role mới làm xáo trộn luồng hiện hữu nếu không được yêu cầu; giữ nguyên quyền quản trị tài khoản, kho metadata, `suspend`/`resume`/`delete`/`restore`, model và embedding của `SYS_ADMIN` như hiện tại (và giữ nguyên nguyên tắc không tự suy ra `can_read` nội dung nếu không được cấp).
3. **Không bắt gán tay từng văn bản cho Tối mật / Tuyệt mật:** Người dùng có `clearance_rank = 2` hoặc `3` xem được toàn bộ văn bản `<= clearance_rank` thuộc `category_acl` hoặc `all_categories = TRUE`. Cờ `documents.explicit_acl_only` mặc định `FALSE`, chỉ dùng cho ngoại lệ đặc biệt.
4. **Phương án AI & Hiển thị bản gốc đã chốt:**
   - **1B:** `EVIDENCE_MAX_AI_CLASSIFICATION_RANK` mặc định `3` (AI cục bộ chạy cho cả 4 cấp, cấu hình hạ ngưỡng được qua env).
   - **2:** Giữ nguyên cơ chế hiển thị văn bản gốc hiện tại (`/pdf`, `/original` và UI viewer), kiểm soát chặt quyền xem/tải theo từng mức độ mật của tài khoản.
5. **Ràng buộc chất lượng & cổng kiểm định repo:**
   - Mỗi migration `.sql` bắt buộc có `.down.sql` tương ứng và cập nhật danh sách trong `backend/tests/test_auth_and_admin_portal.py` (`python scripts/validate_migrations.py`).
   - Không hardcode đường dẫn tuyệt đối trong code/test/script (`python scripts/validate_no_literal_runtime_paths.py`).
   - Mọi endpoint đọc/ghi dữ liệu nhạy cảm dùng `dependencies=[Depends(no_store)]`, đồng bộ `docs/openapi.json` (`python scripts/export_openapi.py --check`).
   - Frontend không dùng `dangerouslySetInnerHTML`, xóa state phiên khi logout.

---

## 2. Review Focus (Các rủi ro trọng yếu cần kiểm chứng bằng test)

1. **Rò rỉ qua bỏ sót RLS hoặc dùng role DB có `BYPASSRLS`:** Phải kiểm chứng bằng test chạy `SELECT` trực tiếp trên bảng `documents` / `document_nodes` dưới vai trò DB ứng dụng (`NOBYPASSRLS`) mà không gọi qua service Python.
2. **Rò rỉ qua `deduplication.py` & `STAFF_SCOPE`:** Curator/Reviewer bậc Thường upload file trùng nội dung hoặc mở hàng đợi nháp không được nhìn thấy tiêu đề, số hiệu hay tồn tại của văn bản `MAT`/`TOI_MAT`/`TUYET_MAT`.
3. **Rò rỉ qua liên kết sửa đổi (`node_amendments`) & `ResultSetStore`:** Khi một văn bản Thường bị sửa bởi văn bản Mật, người dùng bậc Thường không thấy thông tin văn bản Mật; khi hạ `clearance_rank`, `ResultSet` và token phiên cũ phải mất hiệu lực ngay.
4. **Chính xác thứ bậc `TOI_MAT (2) < TUYET_MAT (3)`:** Test ma trận 4×4 bắt buộc khẳng định người dùng `TOI_MAT (2)` đọc được `0, 1, 2` và bị chặn `3 (TUYET_MAT)`.
5. **Tương thích ngược tệp nguồn cũ:** Tệp gốc đã upload trước khi bật Envelope Encryption (`enc_version = 0`) vẫn đọc và kiểm tra SHA-256 bình thường không lỗi.

---

## 3. Kế hoạch triển khai chi tiết theo 4 Phase (Tasks S1–S12)

### Phase 1: Schema, Clearance, Auth/Session & PostgreSQL RLS

- [x] **Task S1: Migration `0020_classification_and_clearance.sql` (+ `.down.sql`)**
  - Chuẩn hóa dữ liệu và thêm ràng buộc trên `documents`:
    - Cập nhật giá trị `classification_level` hiện có (`'internal'`/`'public'` → `'THUONG'`, ánh xạ hợp lệ sang `THUONG`, `MAT`, `TOI_MAT`, `TUYET_MAT`).
    - Thêm `classification_rank SMALLINT NOT NULL DEFAULT 0 CHECK (classification_rank BETWEEN 0 AND 3)` kèm `CHECK` ràng buộc khớp 1-1 với `classification_level`.
    - Thêm `classification_state TEXT NOT NULL DEFAULT 'active' CHECK (classification_state IN ('active', 'extended', 'declassified', 'recalled'))`, `secret_registry_no TEXT`, `protect_until DATE`, `classified_by UUID REFERENCES users(id)`, `classified_at TIMESTAMPTZ`, `declassified_by UUID REFERENCES users(id)`, `declassified_at TIMESTAMPTZ`, `classification_note TEXT`, `explicit_acl_only BOOLEAN NOT NULL DEFAULT FALSE`.
    - Index hỗ trợ lọc nhanh: `documents (classification_rank) WHERE deleted_at IS NULL AND suspended_at IS NULL`.
  - Bổ sung trên `users`:
    - `clearance_rank SMALLINT NOT NULL DEFAULT 0 CHECK (clearance_rank BETWEEN 0 AND 3)`, `clearance_expires_at TIMESTAMPTZ`, `clearance_granted_by UUID REFERENCES users(id)`, `clearance_note TEXT`, `all_categories BOOLEAN NOT NULL DEFAULT FALSE`.
  - Bổ sung trên `category_acl` và `document_acl`: `expires_at TIMESTAMPTZ`, `grant_reason TEXT`.
  - Bổ sung trên `auth_sessions`: `last_activity_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `clearance_rank_snapshot SMALLINT NOT NULL DEFAULT 0`.
  - Bổ sung trên `document_versions` (phục vụ Task S8): `enc_version SMALLINT NOT NULL DEFAULT 0`, `enc_key_id TEXT`, `enc_dek_wrapped BYTEA`, `enc_nonce BYTEA`.
  - Bổ sung trên `node_embeddings` (phục vụ Task S5): `classification_rank SMALLINT NOT NULL DEFAULT 0` kèm backfill từ `documents` và trigger đồng bộ khi `documents.classification_rank` thay đổi.
  - Mở rộng trigger `bump_document_lookup_revision()` cho các thay đổi `documents.classification_rank`, `classification_state`, `explicit_acl_only`, `users.clearance_rank`, `users.all_categories`, `category_acl`, `document_acl`.

- [x] **Task S2: Migration `0021_rls_and_security_audit.sql` (+ `.down.sql`)**
  - Tạo hàm SQL chuẩn `app_current_user_id() RETURNS UUID` và `app_document_readable(doc_id UUID) RETURNS BOOLEAN` (`STABLE SECURITY DEFINER` hoặc dùng trong policy) thực thi công thức thống nhất:
    - User tồn tại, `disabled_at IS NULL`, `u.clearance_rank >= d.classification_rank`, `(u.clearance_expires_at IS NULL OR u.clearance_expires_at > now())`.
    - Document `deleted_at IS NULL AND suspended_at IS NULL AND classification_state <> 'recalled'`.
    - Phạm vi: nếu `d.explicit_acl_only` thì phải tồn tại `document_acl` (`can_query = TRUE`, còn hạn); ngược lại thỏa `u.all_categories = TRUE` hoặc `category_acl` còn hạn hoặc `document_acl` còn hạn.
  - Cập nhật view `authorized_nodes` sử dụng cùng điều kiện `app_document_readable` + `review_status = 'approved'` + `dv.retired_at IS NULL`.
  - Bật `ENABLE ROW LEVEL SECURITY` và `FORCE ROW LEVEL SECURITY` kèm policy `SELECT` theo `app_document_readable` trên: `documents`, `document_versions`, `document_nodes`, `source_pages`, `source_spans`, `node_embeddings`, `node_amendments`, `document_ocr_edits`, `conflict_runs`, `conflict_findings` *(lưu ý policy cho phép luồng curator/reviewer/admin đọc bản nháp/metadata hợp lệ theo `STAFF_SCOPE` hoặc thiết lập `app.security_bypass_scope` có kiểm soát ở đúng transaction admin/review/worker đã qua guard)*.
  - Cấp quyền đầy đủ cho role ứng dụng không phải superuser (`NOBYPASSRLS`) và tài liệu hóa biến cấu hình DB role trong `configs/` / `backend/tests/test_auth_and_admin_portal.py`.

- [x] **Task S3: Security Context, Auth/Session & Admin User Clearance**
  - `backend/app/auth_acl/policy.py`: thêm hằng số `ClassificationLevel` (`THUONG=0`, `MAT=1`, `TOI_MAT=2`, `TUYET_MAT=3`), hàm chuyển đổi rank/code, mở rộng `Principal` thêm `clearance_rank: int = 0` và `all_categories: bool = False` (cùng helper `can_access_classification(rank)`).
  - Tạo module dùng chung (ví dụ `backend/app/storage/security_context.py`) cung cấp `set_security_context(connection, principal_id, clearance_rank)` gọi `set_config('app.user_id', ...)` và `set_config('app.clearance_rank', ...)`.
  - `backend/app/auth_acl/service.py` & `backend/app/api/v1/auth.py`: nạp `clearance_rank`, `clearance_expires_at`, `all_categories` vào `SessionUser` và `UserInfo` (`/api/v1/auth/me`); kiểm tra `clearance_expires_at` (nếu hết hạn tự hạ hiệu lực phiên về `0` hoặc thu hồi); bổ sung kiểm tra `last_activity_at` cho idle timeout (siết ngắn hơn khi `clearance_rank >= 1`, cấu hình qua `Settings`); ép `clearance_rank = 0` khi `DEV_ALLOW_IN_MEMORY_STORE=true`.
  - `backend/app/config.py`: thêm cấu hình `max_ai_classification_rank: int = 3` (`EVIDENCE_MAX_AI_CLASSIFICATION_RANK`, validate `0..3`), `secret_idle_timeout_seconds: int = 900`, `secret_auth_ttl_seconds: int = 4 * 3600`, `document_encryption_enabled: bool = True`, `document_kek_secret` (qua env).
  - `backend/app/admin_services.py` & `backend/app/api/v1/admin.py`: giữ nguyên quyền `SYS_ADMIN`, mở rộng `UserUpsertRequest` và `create_or_update_user` để cấp/cập nhật `clearance_rank`, `clearance_expires_at`, `all_categories`; khi hạ `clearance_rank` hoặc đổi `all_categories` từ `True`→`False`, tự động thu hồi phiên đang hoạt động trong `auth_sessions`, hủy `execution.cancel_principal` và xóa `memory.delete_principal`.

---

### Phase 2: Tìm kiếm 4 kênh, Partial HNSW, AI High-Water Mark & Vá 5 điểm rò rỉ

- [x] **Task S4: Cập nhật `ALLOWED_DOCUMENTS_SQL`, 4 kênh tìm kiếm & `ResultSetStore`**
  - `backend/app/storage/authorized_search.py`: cập nhật `ALLOWED_DOCUMENTS_SQL` theo `clearance_rank`, `all_categories`, `explicit_acl_only`, `classification_state`, `expires_at`; gọi `set_security_context()`; hỗ trợ bộ lọc `classification_levels` (tự động cắt chỉ giữ mức `<= principal.clearance_rank`, không trả `403` làm lộ tồn tại); bổ sung `classification_rank`/`classification_level` vào `AuthorizedNode` và `EvidenceRef` (`backend/app/schemas.py`).
  - `backend/app/storage/search.py` & `backend/app/storage/comprehensive.py`:
    - Cập nhật `_scope`, `_exact`, `_concepts`, `_relation_hits` lọc theo độ mật + `ALLOWED_DOCUMENTS_SQL` (đặc biệt `_relation_hits` phải kiểm tra **cả 2 đầu** quan hệ đều nằm trong `allowed`).
    - Khóa `ResultSet` trong `ResultSetStore` theo `(principal_id, clearance_rank, lookup_revision)`; khi phân trang/hydrate kiểm tra khớp cả 3 giá trị, nếu lệch thì vô hiệu hóa `ResultSet`.
    - Bảo đảm `documents_in_scope` và mọi bộ đếm thống kê chỉ đếm văn bản user đủ `clearance_rank` + ACL.
  - `backend/app/storage/chat_retrieval.py`: lọc `relations()` bắt buộc cả `source_document_id` và `target_document_id` thuộc `allowed`, gắn độ mật lên item trả về.

- [x] **Task S5: Phân vùng Partial HNSW Vector Index theo `classification_rank`**
  - `backend/app/storage/embeddings.py` & `backend/app/storage/embedding_jobs.py`:
    - Khi insert/upsert `node_embeddings`, ghi kèm `classification_rank` lấy từ bảng `documents`.
    - Tạo 4 partial HNSW index cho mỗi `embedding_index_id`: `node_embeddings_hnsw_{id}_r0` .. `_r3` (hoặc tạo tự động khi có dữ liệu của rank đó).
    - Trong `comprehensive._query_vector()`: tách hoặc union truy vấn ANN chỉ trên các mức `classification_rank <= principal.clearance_rank`, sau đó lọc lại qua `allowed` CTE + RLS.
    - Khi đổi độ mật của một văn bản đã duyệt, cập nhật `node_embeddings.classification_rank` trong cùng transaction (trigger DB đã lo đồng bộ trực tiếp).

- [x] **Task S6: AI High-Water Mark, Ngưỡng AI & Cô lập Memory/Log**
  - `backend/app/synthesis/service.py` & `backend/app/main.py`:
    - Tính `max_classification_rank = max(item.classification_rank)` trên tập bằng chứng đầu vào; gắn vào `AnswerResponse` / kết quả synthesis (`classification_level`, `classification_rank`).
    - Đọc `settings.max_ai_classification_rank` (mặc định `3` theo phương án 1B): chỉ gọi Ollama (`answer`, `summarize`, `rerank`, `ai_concepts`) khi `max_classification_rank <= settings.max_ai_classification_rank`; nếu vượt ngưỡng thì bỏ qua bước LLM, chỉ trả danh sách trích dẫn nguyên văn và gắn cờ `ai_disabled_by_classification = True`.
  - `backend/app/memory/service.py` & `backend/app/main.py`:
    - Nếu một lượt hỏi/đáp chạm bất kỳ bằng chứng có `classification_rank >= 1`, tự động ép phiên đó sang `ephemeral` (không lưu nội dung xuống bảng `conversations`/`messages`/`fact_snapshots`).
    - Thêm redaction filter cho logger để không in `question`, `quote_exact` hay prompt LLM chứa dữ liệu `>= MAT` ra log file/stdout.

- [x] **Task S7: Vá đồng bộ 5 điểm trong luồng nghiệp vụ & quản lý văn bản**
  - `backend/app/documents/deduplication.py`: trong `find_content_matches()`, chỉ trả về các văn bản/bản nháp thỏa `d.classification_rank <= viewer.clearance_rank` (và đúng phạm vi quyền đọc/biên tập).
  - `backend/app/documents/management_access.py`, `draft.py`, `review.py`, `management_read.py`, `management_write.py`:
    - Bổ sung kiểm tra `d.classification_rank <= actor.clearance_rank` vào `STAFF_SCOPE`, `version_scope`, `list_review_tasks`, `approve_document_version`, `reject_document_version`, `apply_version_change_in_tx`.
    - Trong `draft.py` / `api/v1/admin.py`: khi tạo bản nháp mới hoặc sửa đổi độ mật, nhận tham số `classification_level`/`classification_rank`, `secret_registry_no`, `protect_until`, `explicit_acl_only`; chặn `CURATOR` gắn độ mật cao hơn `principal.clearance_rank` của chính mình.
    - Trong `management_read.py`: giữ nguyên khả năng xem danh sách của `SYS_ADMIN` như hiện tại, đồng thời trả về trường `classification_level`, `classification_rank`, `secret_registry_no`, `protect_until`, `explicit_acl_only` trong tóm tắt/chi tiết; với `CURATOR`/`REVIEWER` vẫn chỉ liệt kê văn bản có `can_read` và `<= clearance_rank`.
  - `backend/app/comparison/service.py` & `comparison/summarize.py`: kiểm tra `<= clearance_rank` + `allowed` cho cả 2 văn bản so sánh, trả về `max_classification_rank`, áp dụng ngưỡng `max_ai_classification_rank` cho `summarize`.
  - `backend/app/conflicts/store.py` & `conflicts/worker.py`: lưu `max_classification_rank` trên `conflict_review_runs`, lọc `resolve_scoped_document_ids`, `list_conflict_findings`, `list_admin_conflict_findings` theo `clearance_rank` + `allowed`; kiểm tra ngưỡng `max_ai_classification_rank` trước khi gọi `ai_screen`.
  - `backend/app/effectivity/service.py`, `documents/page_text.py`, `documents/ocr_ai_jobs.py`: thiết lập `set_security_context()` và chặn truy cập/OCR AI đối với bản ghi vượt `clearance_rank`.

---

### Phase 3: Mã hóa tệp nguồn, Kiểm soát truy cập bản gốc & Audit

- [x] **Task S8: Envelope Encryption (`AES-256-GCM`) cho tệp nguồn trong `provenance.py`**
  - Tạo module `backend/app/documents/encryption.py` định nghĩa giao diện `KeyProvider` (tách riêng để sẵn sàng thay bằng adapter Ban Cơ yếu) và `LocalEnvelopeKeyProvider` (dẫn xuất KEK theo từng `classification_rank` từ secret cấu hình, bọc DEK 256-bit ngẫu nhiên cho từng file).
  - Cập nhật `backend/app/documents/provenance.py`, `draft.py`, `management_write.py`, `review.py`:
    - Khi lưu tệp PDF (`originals/`) và tệp gốc Word/TXT (`sources/`), mã hóa `AES-256-GCM` với AAD chứa `(document_version_id, classification_rank, sha256)` khi `document_encryption_enabled = True`; lưu `enc_version = 1`, `enc_key_id`, `enc_dek_wrapped`, `enc_nonce` vào `document_versions`.
    - Khi đọc (`read_immutable_pdf`, `read_original_source_bytes`), tự động nhận diện `enc_version = 0` (đọc thẳng tệp cũ tương thích ngược) hoặc `enc_version = 1` (giải mã trong RAM rồi xác minh lại SHA-256).
    - Đảm bảo xóa an toàn mọi tệp tạm trong quá trình convert/OCR ở khối `finally`.

- [x] **Task S9: Siết kiểm soát `/pdf`, `/original` & Mở rộng chuỗi băm `audit_events`**
  - `backend/app/storage/citations.py`, `backend/app/main.py`, `backend/app/api/v1/original_response.py`:
    - Giữ nguyên định dạng và luồng hiển thị `/api/v1/citations/{citation_id}/pdf` (inline PDF) và `/api/v1/citations/{citation_id}/original` như hiện tại (Phương án 2).
    - Kiểm tra cứng qua `app_document_readable` (`classification_rank <= clearance_rank` + ACL), đồng thời kiểm tra `can_export = TRUE` trên route `/original` (trả `403 EXPORT_FORBIDDEN` và ghi audit nếu thiếu quyền export).
  - `backend/app/audit.py` & các router `api/v1/`:
    - Bổ sung ghi nhận vào `audit_events` cho các sự kiện với văn bản `classification_rank >= 1` (và các sự kiện thay đổi bảo mật ở mọi cấp):
      - `search.executed` (ghi `query_sha256`, `max_classification_rank`, `hit_count`, `document_ids` — không ghi rõ text câu hỏi mật).
      - `citation.viewed`, `document.pdf_viewed`, `document.original_viewed`.
      - `access.denied` (khi từ chối export hoặc truy cập vượt quyền).
      - `security.clearance_updated`, `security.classification_updated`, `document.declassified`.

---

### Phase 4: Frontend & Bộ kiểm thử bảo mật toàn diện

- [x] **Task S10: Cập nhật Frontend cho người dùng tra cứu & phân tích**
  - `frontend/src/types.ts` & `frontend/src/api/client.ts`: đồng bộ kiểu `UserInfo` (`clearance_rank`, `all_categories`), `EvidenceRef`, `DocumentCard`, kết quả chat/compare/conflict (`classification_level`, `classification_rank`, `ai_disabled_by_classification`).
  - Tạo component `frontend/src/components/ClassificationBadge.tsx` hiển thị 4 cấp độ mật nhất quán (`Thường`, `Mật`, `Tối mật`, `Tuyệt mật`) và nhãn bậc của tài khoản trên thanh header.
  - Gắn `ClassificationBadge` và High-Water Mark trên: `DocumentCard.tsx`, `AiAnswerView.tsx`, `CompareDiffView.tsx`, `ConflictFindingCard.tsx`, `SearchPage.tsx`, `EvidenceChat.tsx`.
  - Cập nhật bộ lọc độ mật trong `SearchPage.tsx` / `EvidenceChat.tsx` chỉ hiển thị các bậc `0..user.clearance_rank`.
  - Giữ nguyên luồng mở văn bản gốc (`OpenOriginalButton.tsx` / viewer PDF hiện tại), ẩn/vô hiệu hóa nút tải bản gốc khi `can_export = false`.

- [x] **Task S11: Cập nhật Frontend Admin Portal cho quản lý độ mật & phân quyền**
  - `frontend/src/pages/AdminPortal.tsx`: trong phần quản lý tài khoản của `SYS_ADMIN`, thêm điều khiển chọn bậc độ mật (`0: Thường`, `1: Mật`, `2: Tối mật`, `3: Tuyệt mật`), ngày hết hạn clearance và checkbox `all_categories` (sau đó tinh gọn theo migration `0022` bằng cách mặc định bật tra cứu mọi danh mục trong bậc độ mật và bỏ ô `Danh mục được phép tra cứu (ABAC)` dư thừa).
  - `frontend/src/components/DraftReviewPanel.tsx`, `AdminDocumentManager.tsx`, `AdminDocumentDetail.tsx`: thêm chọn/hiển thị `classification_level` (giới hạn tới `user.clearance_rank` khi tạo/sửa), `secret_registry_no`, `protect_until`, và tùy chọn ngoại lệ `explicit_acl_only` (kèm bảng gán `document_acl` khi bật cờ này).

- [x] **Task S12: Bộ test bảo mật 4×4 & Cổng kiểm định cuối kỳ**
  - Tạo `backend/tests/test_security_classification.py` kiểm chứng tự động:
    1. **Ma trận 4×4 (4 cấp tài liệu × 4 bậc user):** Khẳng định *No Read Up* trên toàn bộ 9 luồng (Exact, Semantic/partial HNSW, Concept, Relation, Chat, Citations/PDF/Original, Compare, Conflicts, Effectivity).
    2. **PostgreSQL RLS trực tiếp:** Thực thi `SELECT` trực tiếp dưới role không có `BYPASSRLS` khẳng định CSDL chặn 100% văn bản vượt `app.clearance_rank`.
    3. **`all_categories` vs `category_acl` vs `explicit_acl_only`:** User bậc `2`/`3` có `all_categories=True` xem được toàn bộ văn bản `<= clearance_rank` không cần cấu hình từng văn bản; khi bật `explicit_acl_only=True` thì chỉ người có `document_acl` mới xem được.
    4. **Anti-Oracle & Vá 5 điểm:** Tìm số hiệu vượt cấp trả rỗng; upload trùng nội dung trong `deduplication.py` không lộ bản nháp mật; `STAFF_SCOPE` không lộ bản nháp mật; `relations` không lộ tài liệu sửa đổi vượt cấp.
    5. **AI High-Water Mark, Threshold & Revocation:** Trộn nguồn `THUONG + MAT` ra nhãn `MAT`; test hạ `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=1` thì `TOI_MAT` không gọi LLM; hạ `clearance_rank` lập tức thu hồi token phiên và vô hiệu hóa `ResultSetStore`.
    6. **Envelope Encryption & Audit:** File lưu trên đĩa bị mã hóa (không chứa header `%PDF-`), file cũ `enc_version=0` vẫn đọc bình thường, `verify_audit_chain()` hợp lệ sau các thao tác đọc/từ chối/đổi độ mật.
  - Bổ sung unit test frontend cho `ClassificationBadge`, lọc độ mật, form `AdminPortal` & `DraftReviewPanel`.
  - Chạy đầy đủ cổng kiểm định repo sau cùng:
    - `python scripts/validate_migrations.py`
    - `python scripts/validate_no_literal_runtime_paths.py`
    - `python scripts/export_openapi.py --check`
    - `pytest` (toàn bộ backend test), `ruff check`, `mypy`
    - `npm run lint`, `npm test`, `npm run build` trong `frontend/`

---

## Trạng thái hoàn thành & Bổ sung sau triển khai (28/11/2026)

- **Hoàn thành đầy đủ Tasks S1–S12** và bổ sung migration `0022_authorized_categories_all_categories.sql` (+ `.down.sql`):
  - Xóa bỏ phần cấu hình **Danh mục được phép tra cứu (ABAC)** dư thừa trên UI quản lý tài khoản (`all_categories = true` mặc định, chỉ giữ phân vùng **Danh mục được xác nhận hiệu lực** cho vai trò `REVIEWER` và ngoại lệ `explicit_acl_only` trên từng tài liệu).
  - Chuẩn hóa 100% tiếng Việt toàn app (vai trò, nhật ký audit, quy tắc thứ bậc cơ quan ban hành không còn regex/từ tiếng Anh, gỡ text chú thích nội bộ dư thừa).
  - Vá luồng RBAC thẩm định mâu thuẫn (`admin triage` chỉ mở cho `REVIEWER`) và bổ sung chọn tài liệu trong rà soát hiệu lực (`EffectivityReviewPanel`).
  - Nâng cấp hệ thống biểu tượng giao diện bằng `lucide-react` (`^1.83.0`) đóng gói offline.
- **Kết quả kiểm thử xác nhận:** Backend (`451 passed, 1 warning` trên PostgreSQL 18.6 + `pgvector`, `ruff` và `mypy` sạch 121 file), Frontend (`npm run lint`, `npm run build`, `25` file / `132` Vitest tests pass), Repo validators (`22` migration pairs, no literal runtime paths, OpenAPI sync).
