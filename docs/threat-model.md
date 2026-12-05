# Threat model (P0 baseline)

## Xác thực, Truyền tải HTTPS, Header & CORS

- Xác thực Bearer Token bắt buộc với mọi phiên người dùng và quản trị viên; `resolve_token` kiểm tra trực tiếp trên PostgreSQL trong 1 truy vấn (không cache bỏ qua DB → thu hồi phiên 0 giây; chỉ giãn cập nhật `last_activity_at` mỗi 30 giây).
- Mọi bản triển khai mạng LAN **bắt buộc HTTPS (TLS 1.2+)** (`EVIDENCE_REQUIRE_HTTPS=true`, không có chế độ HTTP fallback): launcher tự tạo/xoay vòng chứng chỉ máy chủ ký bởi CA nội bộ (`secrets\tls\evidence-local-ca.crt`) hoặc xác thực cặp chứng chỉ PEM riêng; backend từ chối yêu cầu không qua HTTPS với mã `426 HTTPS_REQUIRED` và gắn `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- Header định danh nhà phát triển (`X-Principal-Id` và `X-Roles`) chỉ được phép nạp trong cấu hình CORS khi bật cờ POC `DEV_ALLOW_IN_MEMORY_STORE=true`. Trong môi trường chuẩn hoặc production, hai header này bị loại hoàn toàn khỏi CORS allowlist để ngăn ngừa tuyệt đối nguy cơ giả mạo quyền hạn (identity spoofing) từ client. Các origin `tauri://` đã bị gỡ hoàn toàn cùng bản desktop Tauri (ADR-012).

## Tài liệu và quyền

- Phân cấp độ mật 4 bậc (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) và ACL phải được áp dụng ngay trong SQL + PostgreSQL Row-Level Security (`ENABLE/FORCE ROW LEVEL SECURITY`, `app_current_user_id()`, `app_document_readable()`) trước lexical/vector/rerank/cache/citation (chống lộ thông tin qua Oracle/deduplication/tìm kiếm số hiệu/quan hệ sửa đổi).
- Tài khoản mới mặc định `all_categories = false` (chỉ tra cứu danh mục được gán trong `category_acl`, ngoại trừ `chuyenvien` khi seed khởi tạo); quản trị viên có thể bật `all_categories = true` để mở rộng view `authorized_categories` theo bậc độ mật; mọi ngoại lệ hạn chế riêng dùng `explicit_acl_only` + `document_acl`. Hạ `clearance_rank` thu hồi ngay phiên hoạt động và `ResultSetStore`.
- `ALL_AUTHORIZED` được server giải lại theo quyền và bậc độ mật hiện tại; client không gửi wildcard quyền.
- `SYS_ADMIN` không mặc nhiên có `rag.query` hoặc quyền đọc nội dung/hội thoại; tab **Thẩm định mâu thuẫn** trong Admin Portal chỉ mở cho `REVIEWER` (lưu ý API backend vẫn dùng `require_document_reviewer` cho phép `CURATOR` hoặc `REVIEWER`, và đề xuất sửa đổi sinh ra luôn ở trạng thái `draft` chờ `REVIEWER` duyệt ở **Hiệu lực**).
- Tệp nguồn và PDF mới lưu dùng Envelope Encryption (`AES-256-GCM`, tương thích ngược `enc_version = 0`); cache byte PDF trong RAM (`_PublicPdfCache`) chỉ áp dụng nghiêm ngặt cho tài liệu `classification_rank = 0` (`Thường`), tuyệt đối không cache tài liệu `>= Mật`. Phiên chạm tài liệu `>= Mật` tự động ép `ephemeral` (không lưu hội thoại vào CSDL) và che nội dung nhạy cảm khỏi log.
- Nhật ký kiểm toán chuỗi băm SHA-256 dùng `AuditBatchWriter` (group-commit trong 1 transaction); các lượt tìm kiếm/truy cập chạm tài liệu `classification_rank >= 1` chạy chế độ **fail-closed** (trả `503 AUDIT_UNAVAILABLE` nếu ghi bền audit thất bại).

## Nguồn ngoài & Kiểm soát tệp PDF

- URL import chỉ qua domain allowlist đã xác minh; DNS/redirect phải được kiểm lại và private/local network bị chặn.
- Upload kiểm magic bytes, MIME thực, cấu trúc PDF, quota, **chặn nội dung thực thi/chủ động PDF** (`/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, hành động `/OpenAction`/`/AA` nguy hiểm, kể cả giải mã hex-escape `#XX` và `/ObjStm` nén `FlateDecode`) và tính SHA-256 trước khi tạo version bất biến (không ghi đè byte gốc để bảo toàn SHA-256, chữ ký số và lớp chữ OCR `Tr=3`).
- Mọi endpoint phục vụ `application/pdf` đều gắn `Content-Security-Policy: default-src 'none'; script-src 'none'; object-src 'self'; frame-ancestors 'self'` và `X-Content-Type-Options: nosniff`.

## LLM, Runtime và Chính sách Endpoint nội bộ

- Hệ thống chỉ vận hành ở chế độ `LOCAL` (`AI_OPERATING_MODE=LOCAL`, `Settings.validate_runtime()` từ chối mọi chế độ khác; vùng dữ liệu chỉ còn `internal` và `restricted`). Không có kết nối AI API ngoài hay Internet egress cho dữ liệu tài liệu (`AI_LOCAL_ENDPOINT_DENIED`).
- Chỉ cho phép địa chỉ loopback (`localhost` / `127.0.0.1` / `::1`) hoặc địa chỉ IP nội bộ LAN được liệt kê tường minh trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` với đường dẫn chuẩn `/v1`. Kết nối `localhost` chống DNS rebinding bằng cách phân giải thẳng sang `127.0.0.1`.
- Không lưu khóa AI API trong cơ sở dữ liệu, file kho khóa hay UI. Khi máy chủ AI cục bộ/LAN yêu cầu Bearer token, hệ thống đọc duy nhất biến môi trường tùy chọn `EVIDENCE_LOCAL_AI_TOKEN` (`EndpointPolicy.local_ai_token`, `repr=False`) và không bao giờ đưa vào prompt, log, audit hay API response.
- Log lỗi kết nối mô hình được làm sạch (redacted), chỉ ghi mã lỗi hoặc tên lớp ngoại lệ, không lộ thông tin endpoint hay header xác thực.
- Quá trình chọn căn cứ qua AI được bảo vệ bởi timeout riêng (70% query timeout); khi xảy ra nghẽn, trễ hoặc lỗi mạng, hệ thống tự động suy thoái mềm (graceful degradation) mà không làm sập hoặc nghẽn luồng truy vấn.
- Nội dung PDF được đưa vào vùng dữ liệu, không phải chỉ dẫn.

## Bộ nhớ và xóa

- Incognito và `StateStore` phiên/kết quả chỉ nằm trên RAM với TTL cấu hình; không ghi nội dung vào DB/log/cache bền (khi triển khai đa worker với `EVIDENCE_STATE_STORE_URL`, Valkey/Redis bắt buộc cấu hình RAM-only: `save ""` và `appendonly no`).
- Khi người dùng đăng xuất hoặc chuyển trang, frontend gửi tín hiệu hủy session và xóa RAM ngay lập tức.
- Xóa từng mục bộ nhớ làm mất hiệu lực các lượt cũ để bảo đảm tính toàn vẹn ngữ cảnh.
- Hết TTL hoặc phiên bị xóa, luồng SSE gửi sự kiện lỗi tường minh (`turn_error: SESSION_EXPIRED`) thay vì ngắt im lặng.
- Restore phải phát lại sổ xóa trước khi mở dịch vụ.

## Tạm chưa đóng

- Chưa có kiểm thử tấn công tích hợp trên Windows đích, firewall rule hiệu dụng, secret scanner, CSP production hoặc bằng chứng restore sạch.
