# Windows deployment

**Ngôn ngữ / Language:** Tiếng Việt · [English](README.en.md)

Các đường dẫn dưới đây là placeholder cấu hình, không phải giá trị nhúng trong source.

1. Owner cấp `installation.programs_root` qua deployment profile hoặc `EVIDENCE_PROGRAMS_ROOT`.
2. Cài runtime/tool/model theo dependency manifest dưới root; không sửa PATH toàn hệ thống.
   Phụ thuộc Python của backend (kể cả **`pypdf`**, bắt buộc khi đọc chữ form widget lúc nạp PDF) cài từ file khóa, không cài tay từng gói: `uv sync --project backend --extra dev --extra ocr` hoặc `uv pip sync backend/requirements-dev.lock` vào `EvidenceRAG\backend-venv`. `backend/uv.lock` và `backend/requirements-dev.lock` đã khóa `pypdf` (không có phụ thuộc riêng) cùng `pypdfium2`.
3. Cấu hình `DATABASE_URL`, data/log/backup root riêng. Để bật API nhập PDF nháp, đặt `EVIDENCE_DOCUMENT_STORE_ROOT` là đường dẫn tuyệt đối của kho tài liệu có quyền truy cập giới hạn; PDF gốc được lưu theo SHA-256 dưới `originals/`. Đây là dữ liệu triển khai, tách khỏi Core và không được đặt cứng trong mã.
4. Áp migration trong maintenance window.
5. Chạy `verify-egress`, smoke test, backup và restore.
6. Đăng ký backend/worker dưới dạng Windows service bằng wrapper từ manifest.

## Gói chạy sẵn (portable) — cách đơn giản nhất để chạy trên máy khác

`scripts/package-portable.ps1 -PackageDirectory <thư mục đích> [-Zip] [-Force] [-SkipBuild]`
tạo một thư mục tự chứa (khoảng 216 MB, 77 MB khi nén) gồm: Python chuyển vị trí được và các
gói của backend đã cài từ `backend/uv.lock` hoặc `backend/requirements-dev.lock` (gồm **`pypdf`**; script kiểm tra `import pypdf` và dừng nếu thiếu; không dùng venv vì venv ghi cứng đường dẫn), PostgreSQL kèm pgvector và
`vcruntime140*.dll`, bản web đã build, mã backend, bộ khởi chạy (`evidence.ps1` +
`start/stop/status/open-firewall/close-firewall.cmd`), `config\evidence.env` và `README.txt`.

- Không có đường dẫn hay IP cứng: mọi đường dẫn tính từ vị trí `evidence.ps1`; địa chỉ truy
  cập dò lúc chạy; cổng/địa chỉ nghe cấu hình trong `evidence.env`. Script đóng gói tự quét
  tệp văn bản và dừng nếu còn đường dẫn của máy phát triển.
- Gói **sạch**: không có cơ sở dữ liệu, tài liệu, tài khoản hay mật khẩu. Lần chạy đầu tạo
  cụm PostgreSQL mới (UTF8, locale C, `scram-sha-256`, chỉ nghe `127.0.0.1`), cơ sở dữ liệu
  `evidence_rag`, mật khẩu ngẫu nhiên (`secrets\postgres.password`), chạy migration và tạo
  bốn tài khoản `admin/curator/reviewer/chuyenvien` với một mật khẩu ban đầu ngẫu nhiên
  (hoặc `-BootstrapPassword`). Không tự duyệt văn bản nào.
- Bộ khởi chạy bỏ qua `PYTHON*`/`PG*` của máy chủ, dùng Python và PostgreSQL trong gói,
  không ghi registry hay thư mục ngoài gói, không cần quyền Administrator (chỉ
  `open-firewall.cmd` cần). Windows PowerShell 5.1 có sẵn trên Windows 10/Server 2016+.
- Đã kiểm chứng (06/11/2026) trên ổ khác, đường dẫn có khoảng trắng, PATH tối thiểu và biến
  môi trường cố ý sai: lần chạy đầu 12–16 s; 30 bước nghiệp vụ qua HTTP đạt (đăng nhập,
  buộc đổi mật khẩu, nạp PDF qua tiến trình con, duyệt, tìm kiếm, hỏi đáp, mở PDF gốc,
  chuỗi kiểm toán); dừng sạch 1 s; chạy lại 4 s và giữ dữ liệu; đổi cổng/địa chỉ nghe có
  tác dụng. **Chưa kiểm:** máy Windows thật sự trống (chưa từng cài Visual C++/cập nhật hệ
  thống), Windows Server, antivirus của máy đích, truy cập từ máy khác qua tường lửa.
- Giới hạn: một process; chưa là Windows service; không có OCR (Tesseract) trong gói portable tối giản; vận hành 100% qua trình duyệt web (đã gỡ bỏ bản desktop Tauri theo ADR-012). Kể từ ADR-012, `deploy/portable/evidence.ps1` **bắt buộc HTTPS (TLS 1.2+)** thông qua Local LAN CA tự tạo trong `secrets\tls\` hoặc cặp PEM riêng (`EVIDENCE_TLS_CERTFILE`/`EVIDENCE_TLS_KEYFILE`).

## Chạy thử qua LAN từ máy phát triển (giai đoạn test)

`scripts/start-local-stack.ps1 -Lan [-Port 8000] [-OpenFirewall]` cho phép máy khác trong
mạng nội bộ dùng web qua **HTTPS bắt buộc** `https://<IP máy chủ>:<Port>/`:

- Backend nghe `0.0.0.0`, tự tạo/xoay vòng chứng chỉ TLS nội bộ (ECDSA P-256 ký bởi Local LAN CA), bật `EVIDENCE_REQUIRE_HTTPS=true` và phục vụ `frontend/dist` (biến `EVIDENCE_WEB_ROOT`, đường dẫn tuyệt đối tới thư mục có `index.html`, script tự đặt) cùng origin với API; không dùng `pnpm dev` và không cần Node trên máy chủ khi đã có `dist`.
- PostgreSQL vẫn chỉ nghe `127.0.0.1`.
- `-OpenFirewall` (cần PowerShell quyền quản trị) tạo quy tắc “Evidence RAG test (TCP port)”
  cho profile Private/Domain, chỉ từ mạng con cục bộ. Gỡ: `Remove-NetFirewallRule -DisplayName "Evidence RAG test (TCP 8000)"`.
- HTTPS (TLS 1.2+) kèm HSTS là bắt buộc; HTTP không mã hóa bị từ chối (`426 HTTPS_REQUIRED`).
- Cấu hình mặc định mỗi process (cấu hình được qua biến môi trường): tối đa `2.000` phiên bộ nhớ (`EVIDENCE_MAX_CHAT_SESSIONS`), `2.000` bộ kết quả (`EVIDENCE_MAX_RESULT_SETS`), `8` lượt tìm kiếm DB đồng thời (`EVIDENCE_SEARCH_SLOTS`, chờ tối đa `3.0 s` qua `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS`), `8` luồng xác thực (`EVIDENCE_AUTH_SLOTS`), `16` luồng phục vụ PDF (`EVIDENCE_PDF_SERVE_SLOTS`); thừa thì chờ hoặc nhận mã `*_BUSY`. Khi mở rộng đa worker trên Windows Server sản xuất (tối đa 10.000 phiên, dùng Valkey/Redis RAM-only qua `EVIDENCE_STATE_STORE_URL` + Caddy TLS), xem bộ mẫu `deploy/r760-production/README.md`.

Đối với gói **All-in-One Clean Portable** (đóng gói bằng `scripts/build-clean-portable.ps1` kèm PostgreSQL, Ollama, Tesseract, Scheduled Task `EvidenceRAG_Server` và IIS HTTPS `443` SNI `https://tonghop.p11.bca`) hoặc gói Web LAN offline, xem `deploy/lan-portable/README.txt` và `deploy/lan-portable/HUONG_DAN_SU_DUNG.vi.md`; đối với cụm sản xuất Dell PowerEdge R760 xem `deploy/r760-production/README.md`. Không coi ghi chú dev này là bằng chứng nghiệm thu máy đích.

Để kiểm tra POC trên môi trường dev đã cấp, đặt `EVIDENCE_PROGRAMS_ROOT` hoặc truyền `-ProgramsRoot` rồi chạy `scripts/verify.ps1` từ root repo. Script này không triển khai database/service.
