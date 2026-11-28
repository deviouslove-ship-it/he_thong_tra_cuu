# Spec: Model Registry (Chỉ AI cục bộ / LAN — v1.6.0), bản dịch

**Ngôn ngữ / Language:** Tiếng Việt · bản chuẩn: [`.kiro/specs/model-registry/`](../../../../.kiro/specs/model-registry/)

> Cập nhật theo mã nguồn v1.6.0 ngày 28/11/2026 ([ADR-011](../../../architecture-decisions/ADR-011-local-only-ai-runtime.md)). Không phải spec lịch sử do Kiro tạo.

## Giới thiệu
Mỗi lần dùng model là một giai đoạn có tên. Quản trị viên đăng ký hồ sơ AI cục bộ hoặc trong mạng LAN nội bộ, kiểm tra và phân công theo từng giai đoạn trong chế độ duy nhất `LOCAL`.

## Yêu cầu (EARS)

**Y1. Hồ sơ.**
1. WHEN SYS_ADMIN thêm hồ sơ THE SYSTEM SHALL lưu adapter, endpoint, model ID, khả năng, phiên bản, vùng dữ liệu (`internal` hoặc `restricted`), trạng thái phê duyệt và sức khỏe (`model_registry/profiles.py`, `POST /api/v1/admin/model-registry`).
2. THE SYSTEM SHALL cung cấp một biểu mẫu thống nhất (**Thêm mô hình AI** / **Cấu hình mô hình AI nội bộ**) hỗ trợ `ollama_local`, `vllm_local`, `llama_cpp_local` và `openai_compatible` trên `/v1` (`components/ai/ProfileEditor.tsx`).
3. THE SYSTEM SHALL KHÔNG lưu API key hay kho khóa DPAPI trong cơ sở dữ liệu hoặc giao diện; xác thực Bearer tùy chọn cho máy chủ LAN dùng duy nhất biến môi trường `EVIDENCE_LOCAL_AI_TOKEN` (`EndpointPolicy.local_ai_token`).

**Y2. Kiểm tra trước khi dùng.**
1. WHEN quản trị viên kiểm tra hồ sơ nháp hoặc đã lưu THE SYSTEM SHALL kiểm chính sách endpoint, kết nối, sự có mặt của model và phản hồi, báo từng bước (`diagnostics.py`, `POST /model-registry/test`, `/{id}/test`, `/{id}/probe`).
2. IF kiểm tra thất bại THEN THE SYSTEM SHALL chỉ cho lưu khi quản trị viên chọn rõ "Vẫn lưu (chưa dùng được)" và KHÔNG đánh dấu hồ sơ sẵn sàng.

**Y3. Phân công theo giai đoạn.**
1. THE SYSTEM SHALL hỗ trợ các giai đoạn `answer`, `summarize`, `expand`, `relation`, `label`, `embedding`, `rerank`, `ocr` (`stages.py`, `LOCAL_ONLY_STAGES`).
2. WHEN quản trị viên phân công hồ sơ THE SYSTEM SHALL kiểm tra và áp dụng theo giai đoạn trong chế độ `LOCAL` (`POST /model-registry/routes`), kèm hồ sơ dự phòng cục bộ cùng vùng dữ liệu.
3. WHEN model không kết nối được THE SYSTEM SHALL bỏ qua trong một khoảng thời gian và giảm xuống trả căn cứ gốc thay vì để lượt chat treo.
4. THE SYSTEM SHALL tách việc đổi model "Diễn giải AI" hoặc OCR khỏi đổi model embedding: chỉ việc đổi embedding mới cần job chỉ mục; chỉ mục cũ vẫn phục vụ cho tới khi chỉ mục mới được kiểm tra và chuyển trạng thái.
5. IF giai đoạn là `ocr` THEN THE SYSTEM SHALL yêu cầu một lần thử, timeout tối đa 300 giây và hồ sơ `ollama_local` vision loopback-only.

**Y4. Chính sách endpoint cục bộ / LAN.**
1. THE SYSTEM SHALL khóa `AI_OPERATING_MODE=LOCAL`, chỉ chấp nhận vùng dữ liệu `internal`/`restricted`, và từ chối mọi địa chỉ Internet ngoài hoặc LAN chưa khai báo trước khi gửi request (`AI_LOCAL_ENDPOINT_DENIED`, `AI_ENDPOINT_INVALID`).
2. THE SYSTEM SHALL chỉ chấp nhận địa chỉ loopback (`localhost` -> `127.0.0.1`, `127.0.0.1`, `::1`) hoặc URL LAN riêng trên `/v1` nằm trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`.
3. WHEN kiểm tra hồ sơ `ocr` THE SYSTEM SHALL xác nhận capability vision của Ollama và đọc đúng chữ trên ảnh probe tổng hợp (`ollama_local.py`, `diagnostics.py`).

**Y5. Chính sách giai đoạn và nhật ký.**
1. THE SYSTEM SHALL đọc giới hạn theo giai đoạn từ `stage_policies` (chế độ `LOCAL`): số lần gửi 1–10, token ra tối đa 16.384, thời gian chờ tối đa 30 s (hoặc 300 s cho `ocr`), đồng thời 1–64 (`stages.py::StagePolicy`).
2. IF không có căn cứ THEN THE SYSTEM SHALL KHÔNG gọi model.
3. THE SYSTEM SHALL ghi mỗi lần gọi vào `ai_usage_events` (`LOCAL`, stage, profile, outcome, token, duration) không kèm câu hỏi, câu trả lời hay nội dung văn bản.

**Y6. Kiểm toán.**
1. WHEN hồ sơ, tuyến hoặc chính sách thay đổi THE SYSTEM SHALL ghi sự kiện kiểm toán.
