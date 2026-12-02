# ADR-011 — Chỉ sử dụng AI cục bộ / LAN (v1.6.0), đổi định danh hệ thống và dọn sạch cấu hình AI API ngoài

- Ngày: 28/11/2026
- Trạng thái: Đã triển khai (phiên bản `1.6.0`) — **phần vỏ desktop Tauri/Orb ở mục 5 đã được thay thế bởi [ADR-012](ADR-012-mandatory-lan-https-pdf-safety-and-web-only.md) (29/11/2026)**
- Thay thế một phần: các quy định về chế độ `API`, Hybrid Auto, hồ sơ `public`, nâng cấp `escalation_profile_id`, `deep_analysis`, trần chi phí, cờ `remote_ai_allowed` / `remote_processing_allowed` / `remote_embedding_allowed` và kho khóa API (`secret_store.py`, DPAPI `secret_ref`) trong ADR-000, ADR-002, ADR-004 và ADR-007.

## 1. Bối cảnh

Hệ thống được chuẩn hóa để vận hành hoàn toàn bằng mô hình AI cục bộ hoặc trong mạng nội bộ LAN được kiểm soát, loại bỏ hoàn toàn khả năng gửi dữ liệu tài liệu hay truy vấn ra dịch vụ AI đám mây bên ngoài. Đồng thời, giao diện được đồng bộ tên gọi mới và dọn bỏ toàn bộ trường dữ liệu, nút bấm, huy hiệu trạng thái và cấu hình không còn sử dụng.

## 2. Quyết định

1. **Chế độ AI duy nhất (`LOCAL`)**:
   - `AI_OPERATING_MODE` được khóa ở `LOCAL` (`OperatingMode.LOCAL`; `Settings.validate_runtime()` từ chối mọi giá trị khác `LOCAL`).
   - `PrivacyZone` chỉ còn `internal` và `restricted`; loại bỏ `public`.
   - Các adapter được hỗ trợ gồm `ollama_local`, `vllm_local`, `llama_cpp_local` và `openai_compatible` với đường dẫn chuẩn `/v1`. `EndpointPolicy.validate_endpoint()` chỉ chấp nhận địa chỉ loopback (`localhost` / `127.0.0.1` / `::1`) hoặc endpoint mạng LAN riêng nằm trong danh sách cho phép `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` (lỗi từ chối: `AI_LOCAL_ENDPOINT_DENIED`). Giai đoạn `ocr` giữ nguyên yêu cầu `ollama_local` loopback-only.

2. **Dọn schema CSDL theo Phương án 2B (`0019_local_only_cleanup.sql` + `.down.sql`)**:
   - Xóa các hàng tuyến, chính sách và hồ sơ thuộc chế độ `API` / vùng `public`.
   - Loại bỏ các cột không còn dùng: `categories.remote_processing_allowed`, `users.remote_ai_allowed`, `stage_routes.escalation_profile_id`, `model_profiles.secret_ref` cùng các cột giá/trần chi phí, và `ai_usage_events.estimated_cost` / `escalated`.
   - Siết ràng buộc kiểm tra chỉ cho phép `mode = 'LOCAL'` và `privacy_zone IN ('internal', 'restricted')`.

3. **Xác thực Bearer tùy chọn theo Phương án 3B (`EVIDENCE_LOCAL_AI_TOKEN`)**:
   - Xóa hoàn toàn `backend/app/model_registry/secret_store.py`, `EVIDENCE_SECRET_STORE_DIR`, thư mục `secrets\ai-keys`, tham chiếu `secret_ref` và trường nhập `api_key` khỏi schema, API và giao diện Admin.
   - Giữ duy nhất biến môi trường tùy chọn `EVIDENCE_LOCAL_AI_TOKEN` (mặc định rỗng) trên máy chủ backend để truyền `Authorization: Bearer <token>` tới các máy chủ AI nội bộ/LAN có bật xác thực. Token không được lưu vào DB và không xuất hiện trong response hay log.

4. **Loại bỏ Hybrid Auto, cờ từ xa và cập nhật API/UI**:
   - Loại bỏ `deep_analysis` (**Phân tích sâu**), `external_ai_used` / `external_api_used`, `ai_limited`, trần chi phí theo ngày/tháng và mọi hàm/lỗi gắn egress ngoài (`REMOTE_AI_DENIED`, `AI_EGRESS_DENIED`).
   - Giao diện Admin quản trị mô hình hợp nhất về nút **Thêm mô hình AI** và biểu mẫu **Cấu hình mô hình AI nội bộ**, bỏ phân tách Local/API và bỏ cấu hình nâng cấp API.
   - Ẩn hoàn toàn `.mode-badge` ở thanh đầu trang.

5. **Định danh hệ thống và chân trang phiên bản (v1.6.0 — mục cửa sổ desktop Tauri & Orb bên dưới là lịch sử 28/11, đã gỡ hoàn toàn từ 29/11 theo [ADR-012](ADR-012-mandatory-lan-https-pdf-safety-and-web-only.md))**:
   - Tên hệ thống (Header, tab trình duyệt, cửa sổ chính Tauri): **Hệ thống tra cứu, tổng hợp và phân tích**.
   - Phụ đề (Header và màn hình đăng nhập): **Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản**.
   - Tiêu đề đăng nhập: **Đăng nhập Hệ thống tra cứu, tổng hợp và phân tích**.
   - Cửa sổ desktop Orb (`src-tauri/tauri.conf.json`): **Hệ thống tra cứu, tổng hợp và phân tích — Trợ lý** (`84x84` px).
   - Nhãn trợ lý hội thoại (`ChatAgentDock`): **Trợ lý phân tích văn bản**.
   - Chân trang 2 dòng: `© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.` và `Phiên bản 1.6.0 (28/11/2026)`.

## 3. Hệ quả và kiểm chứng

- Mọi luồng Hỏi đáp, Diễn giải AI, Tìm kiếm theo nghĩa, Đọc ảnh/OCR AI, So sánh văn bản và Rà soát mâu thuẫn hoạt động độc lập trong phạm vi máy chủ và mạng LAN tin cậy.
- Kiểm chứng tại thời điểm phát hành `1.6.0` (28/11/2026): Frontend đạt `eslint --max-warnings=0`, Vitest **24 tệp / 126 kiểm thử**, `tsc --noEmit` và `vite build`; Backend đạt `ruff check` sạch và `pytest` **368 passed, 76 skipped** (76 kiểm thử tích hợp PostgreSQL được skip khi chưa đặt `EVIDENCE_TEST_DATABASE_URL`; migration `0019` cần kiểm chạy thực tế trên PostgreSQL đích khi triển khai).
