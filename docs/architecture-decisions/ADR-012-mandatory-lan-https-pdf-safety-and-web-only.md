# ADR-012 — Bắt buộc HTTPS mạng LAN, kiểm soát nội dung chủ động PDF (giữ nguyên SHA-256) và loại bỏ bản desktop Tauri

- Ngày: 29/11/2026
- Trạng thái: Đã triển khai
- Thay thế một phần: các quy định về vỏ desktop Windows Tauri 2 / cửa sổ Orb nổi trong ADR-000, ADR-004, ADR-011 (và trong hồ sơ bàn giao đã gỡ khỏi repo — mục C.12 / D.5 S14); thay thế hoàn toàn chế độ HTTP không mã hóa của gói LAN Portable.

## 1. Bối cảnh

Sau khi chuẩn hóa phân cấp độ mật 4 bậc, Row-Level Security và mã hóa phong bì tệp nguồn (`AES-256-GCM`), ba điểm cần được siết đồng bộ trước khi vận hành thực tế trên mạng nội bộ:

1. Đường truyền mạng LAN vẫn chạy HTTP thuần, khiến mật khẩu đăng nhập, Bearer Token và nội dung tài liệu `>= Mật` đi dạng văn bản rõ.
2. Tệp PDF nạp vào cần được chặn thành phần thực thi/chủ động (như JavaScript, Launch, XFA) và siết `Content-Security-Policy` khi trình chiếu, nhưng **không được sửa đổi tệp gốc** để không phá vỡ hợp đồng chứng cứ bất biến `SHA-256`, chữ ký số hoặc lớp chữ OCR (`Tr=3`).
3. Vỏ desktop Windows Tauri 2 (`src-tauri/`) không chứa nghiệp vụ riêng, chưa được kiểm thử theo các phân hệ mới và tạo gánh nặng bảo trì toolchain Rust/WebView2 cũng như cập nhật từng máy trạm.

## 2. Quyết định

1. **Bắt buộc HTTPS (TLS 1.2+) cho mọi bản triển khai mạng LAN — không tùy chọn HTTP**:
   - Thêm `backend/app/tls.py` (không thêm dependency ngoài, sử dụng trực tiếp OpenSSL `libcrypto` đi kèm Python) để tự tạo và duy trì CA nội bộ 2 tầng (`secrets\tls\evidence-local-ca.crt` + `server.crt`/`server.key`, ECDSA P-256) có đầy đủ `SAN` (`localhost`, tên máy chủ, `127.0.0.1`, `::1` và toàn bộ IP LAN hiện tại). Khi IP LAN đổi hoặc chứng chỉ sắp hết hạn, máy chủ tự xoay vòng `server.crt` ký bằng cùng CA cũ để máy trạm không phải cài lại CA.
   - Cho phép đơn vị thay bằng cặp chứng chỉ PEM riêng qua `EVIDENCE_TLS_CERTFILE` + `EVIDENCE_TLS_KEYFILE`; nếu thiếu một trong hai hoặc chứng chỉ không hợp lệ thì dừng khởi động, tuyệt đối không rơi về HTTP.
   - Bổ sung `EVIDENCE_REQUIRE_HTTPS` trong `Settings` (bị khóa trong `$ReservedKeys` của các launcher LAN) và middleware FastAPI trả mã `426` (`HTTPS_REQUIRED`) với mọi yêu cầu không đi qua `https`, đồng thời gắn `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
   - Bổ sung `deploy/lan-portable/tools/Trust-LAN-CA.bat` hỗ trợ quản trị viên cài CA nội bộ vào Windows Trusted Root CA trên máy trạm (hoặc triển khai qua GPO).

2. **Chặn nội dung chủ động PDF chỉ đọc (không sửa tệp gốc) và gắn CSP cho phản hồi PDF**:
   - Bổ sung `inspect_pdf_active_content()` trong `backend/app/documents/provenance.py`, chạy trong `validate_pdf_bytes()` khi nạp/preview/tạo nháp.
   - Quét cấu trúc PDF ngoài stream và giải nén an toàn các `/ObjStm` (`FlateDecode`, có giới hạn chống zip bomb), giải mã ký tự hex-escape (`#XX`) của tên đối tượng PDF để chặn: `/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, cũng như `/OpenAction` / `/AA` trỏ tới hành động ngoài (`/URI`, `/GoToR`, `/GoToE`, `/Named`, `/Sound`, `/Movie`, `/Rendition`). Cho phép `/OpenAction /GoTo` định vị trang mở đầu thông thường.
   - Không ghi đè tệp PDF gốc, không xóa metadata và không xóa chữ ẩn đại trà (`Tr=3`) để giữ nguyên 100% mã `SHA-256`, chữ ký số và lớp chữ OCR nhúng sẵn.
   - Gắn `Content-Security-Policy: default-src 'none'; script-src 'none'; object-src 'self'; frame-ancestors 'self'` cho mọi endpoint trả `application/pdf`.

3. **Loại bỏ hoàn toàn bản desktop Windows (`src-tauri/`) — chuẩn hóa 100% Web LAN**:
   - Xóa toàn bộ thư mục `src-tauri/`, cầu nối `frontend/src/desktop/bridge.ts`, thành phần `DesktopOrb.tsx`, `ChatAgentDock.tsx`, các nhánh xử lý `#/orb` / `isTauriDesktop()` / `alwaysOnTop` trong `frontend/`, các origin `tauri://` khỏi CORS mặc định (`backend/app/config.py`) và tham số `-LaunchDesktop` trong `scripts/start-local-stack.ps1`.
   - Toàn bộ người dùng và quản trị viên truy cập trực tiếp qua trình duyệt web hiện đại (Edge/Chrome) trên địa chỉ `https://<IP LAN>:<cổng>/`.

## 3. Hệ quả

- Loại bỏ hoàn toàn nguy cơ lộ mật khẩu, Bearer Token và tài liệu mật trên đường truyền mạng LAN.
- Chặn PDF mang mã thực thi/chủ động ngay từ cửa nạp mà vẫn bảo toàn tính chứng cứ nguyên bản (`SHA-256` + chữ ký số) và lớp chữ OCR sẵn có.
- Giảm chi phí bảo trì (không còn Rust/Cargo/Tauri/WebView2), cập nhật ứng dụng tập trung duy nhất trên máy chủ LAN.
