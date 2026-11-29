# Kế hoạch triển khai: Nâng cao Độ chính xác Rà soát Mâu thuẫn, Sửa lỗi Không dấu AI, Tô màu Điểm xung đột & Chọn Văn bản Thông minh

> **Trạng thái:** Hoàn tất và đã kiểm thử (29/11/2026).  
> **Phạm vi:** Backend (`backend/app/conflicts/`, `backend/app/comparison/`, `backend/app/api/v1/`) và Frontend (`frontend/src/components/`, `frontend/src/pages/`, `frontend/src/api/`, `frontend/src/styles.css`). Không thêm migration CSDL mới (tận dụng đầy đủ bảng/chỉ mục `documents`, `document_nodes`, `node_embeddings`, `conflict_review_runs.scope_json`, `conflict_findings.signals_json` hiện có).

---

## 1. Mục tiêu

1. **Sửa triệt để lỗi hiển thị tiếng Việt không dấu ở cả *Rà soát mâu thuẫn* và *So sánh văn bản*:**
   - Trong `detector.py`: giữ tên cơ quan **tiếng Việt có dấu gốc** để hiển thị trong `explanation` (chỉ dùng chuỗi bỏ dấu `fold_text()` cho đối chiếu nội bộ).
   - Trong `conflicts/ai_screen.py` và `comparison/summarize.py`: ràng buộc prompt viết tiếng Việt chuẩn có đầy đủ dấu thanh điệu + bổ sung hàm hậu kiểm `has_vietnamese_diacritics()` (từ chối đầu ra AI bị mất dấu tiếng Việt, tự động lùi về fallback sạch).
2. **Tăng mạnh độ chính xác rà soát mâu thuẫn (loại bỏ ghép nhầm 2 văn bản khác lĩnh vực như `02/VBHN-BCA` vs `05/VBHN-BCA`):**
   - Lọc bỏ đoạn khuôn mẫu hành chính (boilerplate) trước khi ghép cặp: *Lời dẫn VBHN*, *Căn cứ ban hành*, *Điều khoản hiệu lực thi hành*, *Trách nhiệm thi hành*, *Nơi nhận / Chữ ký*.
   - Mở rộng từ dừng pháp lý chung khi tính `subject_overlap` và siết điều kiện báo `overlap` (yêu cầu đồng thời `similarity >= 0.88` **VÀ** `subject_overlap >= 0.35`, hoặc `subject_overlap >= 0.62` **VÀ** `lexical_bigram >= 0.40`).
   - Đưa **Tiêu đề văn bản A & B** vào prompt `ai_screen.py` để AI kiểm tra bước 1 xem 2 điều khoản có cùng đối tượng/lĩnh vực điều chỉnh không (khác hẳn lĩnh vực thì phân loại `unrelated` và tự động lọc bỏ).
   - Suy luận cơ quan ban hành chuẩn từ hậu tố số hiệu (`-CP` → Chính phủ, `-TTg` → Thủ tướng Chính phủ, `-BCA` → Bộ Công an, `-BTC` → Bộ Tài chính, `-BTP` → Bộ Tư pháp…) khi `issuing_body` trống.
   - Hỗ trợ tham số tùy chọn `topic_query` (Chủ đề / nội dung cần rà soát) trên `POST /api/v1/conflicts/scans` để lọc chỉ giữ các điều khoản liên quan đúng chủ đề trước khi ghép cặp.
3. **Đánh dấu màu trực tiếp cho đoạn mâu thuẫn & hiển thị phân tích AI thật:**
   - Trên `ConflictFindingCard.tsx` (và `ConflictTriagePanel.tsx`):
     - Tô màu trực tiếp trong trích đoạn Vế A & Vế B theo loại xung đột (có chú giải màu gọn 1 dòng):
       - **Đỏ nhạt / chữ đỏ đậm:** thời hạn, mức tiền, tỷ lệ, ngưỡng số xung đột.
       - **Cam hổ phách:** từ khóa nghĩa vụ/cấm/cho phép trái ngược (*nghiêm cấm*, *không được*, *phải*, *được phép*…).
       - **Xanh lam dịu:** cơ quan có thẩm quyền khác nhau.
       - **Vàng nổi bật gạch chân:** trích dẫn nguyên văn `quote_a` / `quote_b` từ AI đã hậu kiểm.
     - Hiển thị rõ khối **Phân tích của AI (`signals_json.ai_screen.summary_vi`)** ngay trên thẻ phát hiện khi `detection_method === "rule_plus_ai"`.
4. **Thiết kế lại trải nghiệm chọn văn bản (không cần nhớ số hiệu) cho cả *Rà soát mâu thuẫn* & *So sánh văn bản*:**
   - Bổ sung API `GET /api/v1/documents/browse` (duyệt danh sách văn bản đã duyệt trong quyền & độ mật, có lọc nhanh tức thời theo từ khóa/số hiệu/tiêu đề, loại văn bản, danh mục, phân trang + trả tổng số `total`) và `GET /api/v1/documents/{document_id}/related` (gợi ý văn bản liên quan cùng chủ đề dựa trên vector/từ khóa trong phạm vi quyền).
   - Tạo component dùng chung `frontend/src/components/DocumentBrowser.tsx` hiển thị sẵn danh sách văn bản có thể bấm chọn ngay (không phải nhớ số hiệu), kèm nút **Gợi ý văn bản liên quan**.
   - Trên `ConflictReviewPage.tsx`:
     - 3 chế độ trực quan: **Theo chủ đề cần rà soát** (mặc định: gõ chủ đề → xem trước & tick chọn Top văn bản liên quan + lọc điều khoản theo chủ đề), **Duyệt & chọn văn bản** (dùng `DocumentBrowser`), **Theo danh mục/nhóm** (hiển thị trước số lượng văn bản khớp trước khi bấm Quét, ẩn ô *Lọc loại văn bản* trùng lặp khi ở chế độ chọn thủ công hoặc khi danh mục đã chọn cùng tên loại).
   - Trên `DocumentComparePage.tsx`: thay `DocumentPicker` cũ bằng `DocumentBrowser` để chọn Văn bản A / Văn bản B trực tiếp từ danh sách có sẵn mà không cần nhớ số hiệu.

---

## 2. Danh sách tác vụ triển khai (Tasks M1–M8)

- [x] **Task M1: Chống mất dấu tiếng Việt dùng chung (`backend/app/vietnamese_nlp/diacritics.py` hoặc trong `synthesis/checks.py`) & sửa lỗi không dấu ở `detector.py`, `ai_screen.py`, `summarize.py`**
  - Thêm helper `has_valid_vietnamese_diacritics(text: str) -> bool`: với văn bản tiếng Việt dài ≥ 20 ký tự chữ cái, kiểm tra tỷ lệ từ/ký tự có dấu tiếng Việt hợp lệ để chặn đầu ra AI không dấu.
  - Sửa `_extract_authority_phrases` trong `backend/app/conflicts/detector.py`: trả về cả khóa chuẩn hóa (để so sánh) và **nhãn tiếng Việt có dấu** (để lưu vào `authorities_a/b` và in trong `_build_explanation`).
  - Cập nhật `backend/app/conflicts/ai_screen.py` và `backend/app/comparison/summarize.py`: yêu cầu tiếng Việt chuẩn đủ dấu trong system prompt + gọi `has_valid_vietnamese_diacritics()` ở bước hậu kiểm (reject nếu mất dấu).

- [x] **Task M2: Lọc boilerplate hành chính, mở rộng từ dừng pháp lý, siết `overlap`, ngữ cảnh tiêu đề cho AI & suy luận cơ quan (`detector.py`, `ai_screen.py`, `precedence.py`, `worker.py`)**
  - Trong `detector.py`:
    - Thêm `is_boilerplate_normative_node(node)` lọc bỏ: Lời dẫn VBHN, Căn cứ ban hành, Điều khoản hiệu lực thi hành, Trách nhiệm thi hành, Tổ chức thực hiện rập khuôn, Nơi nhận/Chữ ký.
    - Mở rộng từ dừng pháp lý chung khi tính `subject_overlap` và `lexical_bigram`.
    - Siết điều kiện `overlap`: `(similarity >= 0.88 and subject_overlap >= 0.35)` hoặc `(subject_overlap >= 0.62 and lexical_bigram >= 0.40)`.
    - Thêm lọc `topic_query` (khi có) trên `scoped_nodes` (ưu tiên/lọc các điều khoản chứa từ khóa chủ đề trước khi ghép cặp).
    - Gắn thêm `document_title` vào `ScopedLogicalNode` để truyền sang `ai_screen.py`.
  - Trong `ai_screen.py`: truyền **Tiêu đề văn bản A & B** vào prompt, yêu cầu bước 1 xác định 2 điều khoản có cùng đối tượng/lĩnh vực điều chỉnh không; nếu `unrelated` và `confidence >= 0.75` trên tín hiệu `overlap` hoặc `medium/low` thì loại bỏ.
  - Trong `precedence.py`: thêm `infer_issuing_body(doc_type, document_number, issuing_body)` suy luận cơ quan từ hậu tố số hiệu (`-CP`, `-TTg`, `-BCA`, `-BTC`, `-BTP`, `-BGTVT`, `-BYT`, `-BGDĐT`, `-BLĐTBXH`, `-BNNPTNT`, `-BTNMT`, `-QH…`) khi `issuing_body` trống.

- [x] **Task M3: Thêm API duyệt kho văn bản (`GET /api/v1/documents/browse`), gợi ý văn bản liên quan (`GET /api/v1/documents/{document_id}/related`) & tham số `topic_query` cho conflict scans**
  - `backend/app/storage/authorized_search.py` (hoặc `backend/app/documents/browse.py`) + `backend/app/api/v1/user.py`:
    - `GET /api/v1/documents/browse`: trả danh sách văn bản đã duyệt trong `ALLOWED_DOCUMENTS_SQL` (tôn trọng tuyệt đối RLS + 4 cấp độ mật), hỗ trợ `q` (tìm theo số hiệu/tiêu đề có dấu & không dấu), `doc_type`, `category_id`, `limit`, `offset`, trả `{ total, items: [{ id, document_number, title, doc_type, issuing_body, publication_date, classification_level, classification_rank, category_ids }] }`.
    - `GET /api/v1/documents/{document_id}/related`: tìm tối đa `limit` (mặc định 12) văn bản khác liên quan nhất trong phạm vi quyền đọc dựa trên pgvector embedding trung bình/top-k hoặc trùng từ khóa tiêu đề/chủ đề (fallback an toàn khi không có embedding).
  - `backend/app/api/v1/conflicts.py`, `backend/app/conflicts/store.py`, `backend/app/conflicts/worker.py`:
    - Thêm trường tùy chọn `topic_query: str | None = Field(default=None, max_length=200)` vào `CreateConflictScanRequest`, lưu trong `scope_json["topic_query"]`, sử dụng trong `worker.py` để lọc điều khoản theo chủ đề.
  - Đồng bộ `docs/openapi.json` (`python scripts/export_openapi.py`).

- [x] **Task M4: Tô màu trực tiếp đoạn mâu thuẫn & hiển thị phân tích AI thật trên `ConflictFindingCard.tsx` và `ConflictTriagePanel.tsx`**
  - Tạo tiện ích `frontend/src/components/conflictHighlight.ts`: phân đoạn văn bản Vế A / Vế B thành các đoạn `<mark>` không chồng lấn theo thứ tự ưu tiên: trích dẫn AI (`ai_screen.quote_a/b`), thời hạn/ngưỡng số (`deadlines_a/b`, `amounts_a/b`), tính chất bắt buộc/cấm/cho phép, cơ quan có thẩm quyền (`authorities_a/b`).
  - Cập nhật `ConflictFindingCard.tsx` và `ConflictTriagePanel.tsx`:
    - Render nội dung Vế A / Vế B qua component highlight kèm thanh chú giải màu gọn 1 dòng.
    - Hiển thị khối **Phân tích của AI** (`signals_json.ai_screen.summary_vi`) ngay dưới câu giải thích khi có dữ liệu AI đã đối chiếu.
  - Bổ sung CSS màu highlight tương phản cao (đạt WCAG AA) cho cả 2 theme `civic` và `archival` trong `frontend/src/styles.css`.

- [x] **Task M5: Xây dựng `DocumentBrowser.tsx` dùng chung & cải tiến UX chọn văn bản trên `ConflictReviewPage.tsx` và `DocumentComparePage.tsx`**
  - Thêm `browseDocuments()` và `listRelatedDocuments()` trong `frontend/src/api/client.ts` + kiểu dữ liệu trong `frontend/src/types.ts`.
  - Tạo `frontend/src/components/DocumentBrowser.tsx`:
    - Hỗ trợ chế độ chọn 1 văn bản (cho *So sánh văn bản*) và chọn nhiều 2–20 văn bản (cho *Rà soát mâu thuẫn*).
    - Tự động tải danh sách văn bản sẵn trong kho, lọc tức thời theo ô tìm kiếm + loại văn bản + danh mục (tự động ẩn dropdown lặp nếu danh mục trùng loại), có phân trang *Xem thêm* và nút **Gợi ý văn bản liên quan**.
  - Nâng cấp `ConflictReviewPage.tsx`:
    - 3 chế độ rõ ràng: **Theo chủ đề cần rà soát** (nhập chủ đề → tự tìm & hiện trước danh sách văn bản liên quan để tick chọn), **Chọn trực tiếp văn bản** (dùng `DocumentBrowser`), **Theo danh mục** (hiện số lượng văn bản khớp trước khi bấm Quét, bỏ khối *Lọc loại văn bản* dư thừa ở chế độ chọn thủ công).
    - Thêm ô `Chủ đề trọng tâm (tùy chọn)` khi quét theo văn bản/danh mục để gửi `topic_query`.
  - Nâng cấp `DocumentComparePage.tsx`: dùng `DocumentBrowser` để chọn Văn bản A và Văn bản B trực tiếp từ danh sách kho có sẵn (giữ nguyên tương thích tìm theo từ khóa/số hiệu).

- [x] **Task M6: Cập nhật test tự động (Backend + Frontend) & đồng bộ OpenAPI / tài liệu**
  - Backend: thêm test cho `has_valid_vietnamese_diacritics`, tên cơ quan có dấu trong `detector.py`, lọc boilerplate VBHN (`02/VBHN-BCA` vs `05/VBHN-BCA` không còn báo `overlap`), suy luận cơ quan từ số hiệu, `topic_query`, `browse` & `related`.
  - Frontend: thêm test cho `conflictHighlight.ts`, hiển thị `ai_screen.summary_vi` trên `ConflictFindingCard`, `DocumentBrowser` và luồng chọn chủ đề trên `ConflictReviewPage` & `DocumentComparePage`.
  - Chạy toàn bộ kiểm định: `pytest`, `ruff`, `mypy`, `export_openapi.py --check`, `validate_no_literal_runtime_paths.py`, `npm run lint`, `npm test`, `npm run build`.
