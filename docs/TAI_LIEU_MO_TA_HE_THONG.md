# Tài liệu mô tả hệ thống — Hệ thống tra cứu, tổng hợp và phân tích

**Ngôn ngữ / Language:** Tiếng Việt · [English](en/SYSTEM_DESCRIPTION.md)

Đối chiếu source ngày 09/12/2026 (phiên bản `1.6.0` — chuẩn hóa chỉ sử dụng AI cục bộ/LAN theo ADR-011; bắt buộc HTTPS mạng LAN, chặn nội dung chủ động PDF và loại bỏ bản desktop Tauri theo ADR-012; bổ sung phân hệ So sánh văn bản, Rà soát mâu thuẫn & thứ bậc hiệu lực, Từ điển khái niệm, `AuditBatchWriter` fail-closed, `StateStore` RAM-only đa worker, tối ưu RLS/tìm kiếm `0023`–`0030`, mặc định tách văn bản hết hiệu lực toàn bộ (`repealed`/`replaced`) kèm tùy chọn `include_expired` xuyên suốt ứng dụng và luồng đề xuất báo hết hiệu lực, chuẩn hóa truy vấn hội thoại/từ đệm/ngày ban hành kèm loại văn bản/số hiệu ngắn/ưu tiên siêu dữ liệu cơ quan+năm/câu dài >20 từ, bảo toàn quan hệ thay thế/sửa đổi đã duyệt khi sửa thuần thông tin văn bản, phân trang bản nháp chờ duyệt, danh mục **31 loại văn bản chuẩn Việt Nam** + **36 quy tắc thứ bậc hiệu lực**, parser đa cấu trúc cho tài liệu hành chính, hồ sơ Diễn giải AI theo ngữ cảnh, cảnh báo hiệu lực áp dụng 11 loại văn bản quy phạm và duyệt nhanh tác vụ nguồn). Tài liệu mô tả mã trong repository; cấu hình, dữ liệu và phiên bản thực tế của từng gói triển khai có thể khác. Hướng dẫn thao tác ở [HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md).

## Mục lục

1. [Mục tiêu và phạm vi](#1-mục-tiêu-và-phạm-vi)
2. [Kiến trúc](#2-kiến-trúc)
3. [Người dùng, quản trị và phân quyền](#3-người-dùng-quản-trị-và-phân-quyền)
4. [Nhập và duyệt tài liệu](#4-nhập-và-duyệt-tài-liệu)
5. [Hỏi đáp, tìm kiếm và diễn giải](#5-hỏi-đáp-tìm-kiếm-và-diễn-giải)
6. [Truy xuất, hiệu lực và chỉ mục](#6-truy-xuất-hiệu-lực-và-chỉ-mục)
7. [Model Registry và AI](#7-model-registry-và-ai)
8. [Dữ liệu và bảo mật](#8-dữ-liệu-và-bảo-mật)
9. [Triển khai và vận hành](#9-triển-khai-và-vận-hành)
10. [Giới hạn và kiểm chứng](#10-giới-hạn-và-kiểm-chứng)

## 1. Mục tiêu và phạm vi

**Hệ thống tra cứu, tổng hợp và phân tích** (*Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản*) hỗ trợ tra cứu văn bản tiếng Việt có căn cứ. Người dùng hỏi hoặc tìm trong kho được cấp quyền, xem đoạn và vị trí nguồn rồi mở tệp gốc. Diễn giải AI là thao tác riêng, dựa trên căn cứ đã truy xuất và được kiểm tra tự động bằng AI cục bộ/LAN; kết quả vẫn cần người có chuyên môn đối chiếu. Ứng dụng không tự tạo thẩm quyền pháp lý cho một kết luận hay biến một bản nháp thành nguồn đã duyệt.

Đối tượng gồm người tra cứu; biên tập viên nhập và chuẩn bị tài liệu; người thẩm định nguồn, OCR và hiệu lực; quản trị viên tài khoản, danh mục và AI; kiểm toán viên xem nhật ký. Một tài khoản có thể mang nhiều vai trò, nhưng thao tác cụ thể vẫn chịu kiểm tra quyền và phạm vi tài liệu.

## 2. Kiến trúc

```mermaid
flowchart LR
 U[Trình duyệt USER / ADMIN] -->|HTTPS bắt buộc, Bearer| A[FastAPI]
 A --> P[(PostgreSQL + pgvector)]
 A --> F[(Kho tệp gốc và PDF theo SHA-256)]
 A --> O[Tesseract OCR cấu hình ngoài]
 A --> R[Model Registry, chỉ Local/LAN]
 R --> L[Ollama / vLLM / llama.cpp cục bộ hoặc LAN cho phép]
 A --> PT[Đọc chữ trang PDF theo yêu cầu]
 PT --> P
 PT --> F
 PT --> R
 R --> V[Hồ sơ Ollama vision local, stage ocr]
```

React/TypeScript trong `frontend/` cung cấp Hỏi đáp, Tìm kiếm, So sánh văn bản, Rà soát mâu thuẫn và Admin Portal với bộ biểu tượng đóng gói offline (`lucide-react`), truy cập hoàn toàn qua trình duyệt web (đã gỡ bỏ vỏ desktop Windows Tauri theo ADR-012). `backend/app/` chứa API FastAPI, xác thực, phân cấp độ mật 4 bậc, tài liệu, mã hóa tệp nguồn (`AES-256-GCM`), kiểm soát PDF chủ động, cấp chứng chỉ HTTPS nội bộ (`tls.py`), workflow, tìm kiếm, hiệu lực, phân tích/đối chiếu (`analysis/`, `comparison/`, `conflicts/`) và registry. PostgreSQL lưu trạng thái nghiệp vụ, quyền, trích đoạn, chỉ mục, vector phân vùng theo độ mật, quy tắc thứ bậc, phiên quét mâu thuẫn, audit và thực thi Row-Level Security (`ENABLE/FORCE ROW LEVEL SECURITY`); kho tệp lưu bản PDF và nguồn gốc (được mã hóa phong bì khi bật `document_encryption_enabled`). Backend gọi OCR hoặc model qua cấu hình; máy trạm không kết nối trực tiếp cơ sở dữ liệu. `backend/app/migrations/` chứa migration tiến và lùi, `deploy/` và `scripts/` chứa nguồn triển khai/vận hành.

## 3. Người dùng, quản trị và phân quyền

| Vai trò (mã / hiển thị) | Chức năng và giới hạn |
|---|---|
| `USER` (**Người tra cứu**) | Đăng nhập, hỏi đáp, tìm kiếm, so sánh văn bản, chạy rà soát mâu thuẫn, xem căn cứ và mở tệp được phép; quyền đọc lọc cứng theo mức độ mật (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) và ACL ở tầng SQL/RLS. |
| `CURATOR` (**Biên tập nguồn**) | Nhập tệp, tạo nháp (gắn độ mật không vượt quá bậc mật của bản thân), kiểm tra/trích xuất lại, gửi duyệt theo danh mục được cấp. Người tạo không tự phê duyệt nháp của mình. |
| `REVIEWER` (**Thẩm định nguồn**) | Rà soát tác vụ nguồn và trang OCR, chọn danh mục, ghi chú, duyệt hoặc từ chối văn bản `<= clearance_rank`; xử lý đề xuất hiệu lực, nhãn và thẩm định phát hiện mâu thuẫn (chỉ tạo `draft`) trong **Danh mục được xác nhận hiệu lực**. |
| `SYS_ADMIN` (**Quản trị hệ thống**) | Quản lý danh mục, tài khoản, vai trò, bậc độ mật (`clearance_rank`, hạn hiệu lực), ngoại lệ tài liệu (`explicit_acl_only`), quy tắc thứ bậc hiệu lực (nhãn cơ quan tiếng Việt), registry, phân công AI và embedding. `SYS_ADMIN` không mặc nhiên có quyền đọc mọi nội dung hoặc hỏi đáp. |
| `AUDITOR` (**Kiểm toán**) | Xem chức năng kiểm toán theo quyền được cấp; không suy ra quyền sửa cấu hình AI hay đọc mọi tài liệu. |

Backend kiểm tra phiên, quyền thao tác RBAC, mức độ mật 4 bậc (`clearance_rank`) và PostgreSQL Row-Level Security (`app_current_user_id()`, `app_document_readable()`) ở phía server trước truy xuất và trước khi mở trích dẫn/tệp gốc. Tài khoản mới tạo có `all_categories = false` (trừ `chuyenvien` được cấp danh mục khởi tạo khi seed); quản trị viên cấp **Truy cập tất cả danh mục** (`all_categories = true`, được view `authorized_categories` từ migration `0022` hỗ trợ mở rộng trên mọi danh mục chưa xóa trong giới hạn `<= clearance_rank`) hoặc từng **Danh mục được tra cứu** trong Admin Portal, đồng thời giữ ngoại lệ `explicit_acl_only` / `document_acl` trên từng văn bản và cấu hình **Danh mục được xác nhận hiệu lực (người duyệt)** riêng cho **Thẩm định nguồn** (`REVIEWER`). Tab **Thẩm định mâu thuẫn** trong Admin Portal hiển thị cho `REVIEWER` (API hậu kiểm cũng chấp nhận `CURATOR`/`REVIEWER` qua `require_document_reviewer`).

## 4. Nhập và duyệt tài liệu

```mermaid
flowchart TD
 F[Tệp PDF, DOC, DOCX, TXT] --> V[Kiểm định định dạng, kích thước và mã băm]
 V --> D[Bản nháp và kho bản gốc]
 D --> E[Trích chữ, cấu trúc và vị trí trang]
 E -->|Trang scan thiếu chữ| O[OCR nếu cấu hình]
 O --> Q[Rà soát chữ OCR từng trang]
 E --> Q
 Q --> S[Biên tập viên gửi duyệt]
 S --> R[Người khác thẩm định, xử lý tác vụ, chọn danh mục]
 R -->|Đạt| A[Phê duyệt và phát hành]
 R -->|Không đạt| X[Từ chối]
```

Upload tạo phiên bản và mã SHA-256; trùng byte bị chặn, trùng nội dung có cảnh báo. Với PDF có lớp chữ, bộ trích xuất tạo các nút và liên kết văn bản đến trang, đoạn nguồn. Word/TXT được chuyển thành PDF có lớp chữ để xử lý và trích dẫn thống nhất, đồng thời giữ tệp gốc và hash riêng; Word chỉ chứa ảnh không được OCR như PDF scan. `.doc` giả dạng HTML/RTF và văn bản rỗng có thể bị từ chối.

Hàng đợi bản nháp chờ duyệt hỗ trợ phân trang (`GET /api/v1/admin/documents/drafts` kèm header `X-Total-Count`) và nút **Tải thêm bản nháp** trên Admin Portal để không bỏ sót các bản cũ khi số lượng vượt 50. Sau khi phê duyệt văn bản, bước cập nhật thống kê từ vựng `refresh_corpus_stats()` chạy nền (coalesced sau commit) để không chặn phản hồi `/approve` khi kho lớn.

Với trang PDF scan, OCR chạy khi runtime được cấu hình, có chẩn đoán và xử lý xoay trang; chữ OCR phải được reviewer đối chiếu ảnh gốc và xác nhận từng trang trước khi dùng làm căn cứ. Tọa độ của chữ OCR được mô tả tới trang, không nên hiểu là vị trí chính xác từng chữ. Hàng đợi hiển thị tác vụ cần rà soát; người duyệt chọn danh mục, ghi chú, giải quyết từng tác vụ hoặc xác nhận hàng loạt các tác vụ còn mở (`POST /api/v1/admin/documents/drafts/{version_id}/review-tasks/resolve-all` với bước xác nhận 2 lớp và cảnh báo nếu còn trang OCR rỗng) rồi phê duyệt hoặc từ chối. Quy trình không tự phê duyệt.

Nâng cấp OCR AI theo yêu cầu dùng một luồng riêng với OCR lúc nhập: USER có thể xin toàn bộ chữ của một trang cụ thể trong chat. Hệ thống kiểm tra quyền và phiên bản nguồn, trả chữ trang đã lưu nếu đủ dùng; nếu thiếu chữ hoặc người dùng yêu cầu đọc lại từ ảnh, backend render đúng một trang PDF và gửi ảnh đó qua stage `ocr` tới hồ sơ Ollama vision local. Không gửi cả PDF, không fallback ảnh sang API ngoài. OCR AI mặc định tắt (`EVIDENCE_OCR_AI_ENABLED=false`); khi bật, kết quả tạm có nhãn chưa xác minh, cảnh báo và thời hạn một giờ, không tự sửa nguồn hoặc tạo vector. Nếu CURATOR muốn sửa chữ trong kho, họ tạo đề xuất riêng để so sánh/chỉnh sửa và áp dụng thành bản nháp mới; bản đã duyệt vẫn giữ nguyên cho đến khi người REVIEWER khác phê duyệt.

Danh mục loại văn bản được quản lý tập trung gồm **31 loại chuẩn hệ thống văn bản Việt Nam** (`backend/app/documents/doc_types.py` và `frontend/src/components/documentDisplay.ts`), phủ đủ nhóm văn bản quy phạm (`Hiến pháp`, `Bộ luật`, `Luật`, `Pháp lệnh`, `Sắc lệnh`, `Lệnh`, `Nghị quyết`, `Nghị quyết liên tịch`, `Nghị định`, `Thông tư`, `Thông tư liên tịch`, `Quyết định`, `Chỉ thị`, `Văn bản hợp nhất`) và nhóm hành chính/Đảng/nội bộ thiết yếu (`Kết luận`, `Quy định`, `Quy chế`, `Điều lệ`, `Chương trình`, `Đề án`, `Phương án`, `Kế hoạch`, `Công điện`, `Thông cáo`, `Công văn`, `Thông báo`, `Hướng dẫn`, `Báo cáo`, `Tờ trình`, `Biên bản`, `Văn bản khác`), kèm tự gợi ý loại văn bản, danh mục chuẩn (`scripts/sync_vietnam_categories.py`) và số hiệu từ tên tệp. Parser (`tree_parser.py`) chạy hai chế độ bảo thủ: văn bản có `Điều` giữ nguyên cây `Chương/Mục/Điều/Khoản/Điểm`; văn bản không có `Điều` (báo cáo, kế hoạch, công văn, thông báo…) tự động chuyển sang chế độ đề mục (`Phần`, mục La Mã `I./II.`, số thứ tự `1./2.`, phân cấp `1.1.`), tách mềm các đoạn dài (`1.800` ký tự phù hợp `EMBED_TEXT_CHARS=2000`) và tách riêng khối `Nơi nhận:` ở cuối. Mọi nút lưu nhãn trích dẫn, quan hệ cha và các span nguồn theo trang; khoản dài hoặc qua nhiều trang có thể có nhiều đoạn neo. Các trường hợp mơ hồ cần rà soát. Tệp nguồn bất biến theo hash; khi mở, backend kiểm lại quyền, phiên bản, nguồn và SHA-256 thay vì tin đường dẫn do trình duyệt cung cấp.

### Quản lý văn bản

Admin Portal có danh sách văn bản phân trang, tìm theo số hiệu hoặc trích yếu và lọc theo cơ
quan, loại, ngày ban hành, trạng thái duyệt, hiệu lực và trạng thái tra cứu. SYS_ADMIN quản lý
danh sách và trạng thái tra cứu toàn kho. Quyền xem tệp nguồn, OCR và cây Điều/Khoản/Điểm
được kiểm riêng. Với văn bản đã gán phạm vi, hệ thống dùng ACL danh mục hoặc ACL văn bản.
REVIEWER duyệt bản sửa trong các danh mục được giao quyền duyệt. CURATOR sửa bản nháp
của mình, gửi lại để một người khác duyệt.

Với bản sửa đã có danh mục, reviewer phải có quyền duyệt trên tất cả danh mục đang gán.
Thay đổi danh mục trong lúc phê duyệt bản sửa được từ chối để người duyệt tải lại và
kiểm tra. Danh sách của SYS_ADMIN có thể hiển thị metadata toàn kho, còn nội dung và
tệp gốc yêu cầu quyền truy cập theo phạm vi.

Biên tập metadata hoặc chữ OCR trên bản đã duyệt tạo bản nháp mới dùng chung tệp gốc bất
biến. Sau khi phê duyệt bản hiệu chỉnh, phiên bản trước của cùng tệp được rút khỏi tra cứu và
giữ trong lịch sử. Tệp mới có thể nhập vào cùng văn bản qua luồng nhập hiện có. Phiên bản
từ tệp mới có thể tra cứu từ ngày ban hành đã xác nhận hoặc ngày duyệt nếu thiếu ngày ban
hành. Chữ OCR sửa tay phải xác nhận lại từng trang bị sửa. Các quan hệ hiệu lực cấp nút trỏ
tới phiên bản vừa rút được đưa lại vào hàng đợi duyệt. Bản xác nhận cấp nút cũ được đánh dấu
cần xác minh lại. Lịch sử metadata và thao tác dùng audit log chuỗi băm. Chữ OCR trước và
sau khi sửa được lưu riêng trong PostgreSQL.

Trong lúc bản hiệu chỉnh chờ duyệt, bản đã duyệt trước đó tiếp tục phục vụ tra cứu khi
văn bản đang hoạt động và người dùng còn quyền. Khi sửa bản nháp đang chờ duyệt, hệ
thống đưa bản đó về nháp và yêu cầu gửi duyệt lại. Số phiên bản rà soát giúp phát hiện
thao tác từ màn hình đã cũ.

Tạm ngừng tra cứu và xóa mềm giữ tệp nguồn, vector, danh mục và lịch sử. Sau khi khôi phục
văn bản đã xóa, cờ tạm ngừng trước đó vẫn có hiệu lực. Trạng thái tra cứu độc lập với hiệu lực
pháp lý. Migration `0016` bổ sung các trường quản lý và bộ đếm phiên bản tra cứu trong
PostgreSQL. Hỏi đáp, tìm kiếm, Diễn giải AI và API trích dẫn kiểm lại khả năng truy cập.
Các bộ kết quả cũ hết hạn khi bộ đếm thay đổi giữa các tiến trình backend. Chỉ mục và model
embedding tiếp tục do luồng Model Registry hiện có quản lý.

## 5. Hỏi đáp, tìm kiếm và diễn giải

### Hỏi đáp có căn cứ

1. USER gửi câu hỏi từ giao diện; API xác thực, xác định phạm vi được phép và phân tích cụm từ, số hiệu hoặc Điều được nêu.
2. Backend truy xuất ứng viên trong kho đã duyệt, lọc quyền và hiệu lực, kiểm nguồn và chọn căn cứ. Kết quả trả qua luồng SSE; giao diện có dừng/thử lại và quản lý nội dung phiên trong RAM.
3. Câu trả lời có cấu trúc được dựng từ metadata và căn cứ, kèm thẻ văn bản, Điều/Khoản/Điểm (hoặc Mục/Phần với văn bản hành chính), đoạn trích và tình trạng hiệu lực. Cảnh báo *"hiệu lực chưa được xác minh"* chỉ áp dụng cho **11 loại văn bản quy phạm** (`constitution`, `code`, `law`, `ordinance`, `decree_law`, `order`, `joint_resolution`, `decree`, `circular`, `joint_circular`, `decision`); các loại còn lại (gồm `Nghị quyết`, `Chỉ thị`, `Văn bản hợp nhất` và toàn bộ nhóm hành chính/Đảng/nội bộ) không bật cảnh báo chưa xác minh hiệu lực, nhưng vẫn cảnh báo nếu bị đánh dấu tường minh là đã bãi bỏ/thay thế/tạm ngưng. Với câu hỏi tổng quan trên một văn bản duy nhất, câu trả lời liệt kê danh mục các Điều/Mục chính (lọc bỏ tiêu đề dòng chấm biểu mẫu). Trường hợp chỉ nhắc đến chủ đề được phân biệt với điều khoản trực tiếp. Câu hỏi đòi hỏi mức phạt, thời hạn hoặc vấn đề chặt mà không có khoản phù hợp trả “chưa tìm thấy”, không suy đoán.
4. **Mở văn bản gốc** gọi API trích dẫn; PDF mở ở trang liên quan, Word/TXT tải tệp đã nạp. Quyền và hash được kiểm lại khi mở.
5. **Yêu cầu chữ của một trang**: USER chọn đúng văn bản và nhập yêu cầu như “Cho tôi nội dung text trang 17”. Mặc định đây là trang PDF thứ 17; nếu nói số trang in cần xác định ánh xạ. API kiểm ACL, revision và giới hạn trang. Chữ trang đã trích xuất/duyệt được trả trực tiếp; nếu không có chữ dùng được hoặc người dùng nói “đọc lại từ ảnh”, backend render trang được chọn, rồi worker gọi stage OCR local. Giao diện cho biết đang xử lý, cho hủy, sao chép chữ, giữ cảnh báo/vùng không đọc rõ và mở trang gốc. Kết quả ảnh AI là nội dung chưa đối chiếu, hết hạn sau một giờ, không được coi là căn cứ đã duyệt.

Luồng quản trị OCR AI tách khỏi yêu cầu đọc của USER. CURATOR mở chi tiết bản nháp, chọn trang **Đọc lại trang này bằng OCR AI**, xem ảnh/chữ hiện tại/đề xuất và sửa nội dung trước khi áp dụng. Việc áp dụng tạo bản nháp hiệu chỉnh mới và audit; REVIEWER khác vẫn phải rà từng trang và duyệt. Source PDF không bị ghi đè.

### Tìm kiếm văn bản

Trang tìm theo nghĩa, đủ các từ hoặc chính xác cụm từ; có bộ lọc danh mục, loại văn bản, cấp độ mật (trong giới hạn `clearance_rank`), ngày hiệu lực, phạm vi thời gian và tùy chọn **Bao gồm văn bản đã hết hiệu lực** (`include_expired`, mặc định tắt). Mặc định hệ thống loại các văn bản hết hiệu lực toàn bộ (`repealed` / `replaced`) và ẩn từng điều khoản `repealed` trong văn bản hết hiệu lực một phần (`modified`), đồng thời vẫn giữ văn bản **Tạm ngưng hiệu lực** (`suspended`) có gắn nhãn rõ và xếp sau văn bản còn hiệu lực; khi người dùng tích `include_expired`, kết quả (và cả các luồng Hỏi đáp, Diễn giải AI, So sánh/Gợi ý văn bản liên quan, Rà soát mâu thuẫn) sẽ bao gồm cả văn bản đã hết hiệu lực. Bộ tiền xử lý truy vấn tự lược tiền tố hội thoại (*"Cho tôi biết…"*, *"tìm quy định…"*), nhận diện số hiệu ngắn kèm loại văn bản (*"Luật 59/2014"*, *"Thông tư 56/2024"*), chuẩn hóa ngày dạng gạch ngang (`DD-MM-YYYY` → `DD/MM/YYYY`) và tự chọn 20 từ khóa trọng tâm cho câu dài trên 20 từ thay vì báo lỗi `422`. Phiên phân trang (`result_set`) không bị hết hạn khi có văn bản mới khác được duyệt song song, nhưng vẫn fail-closed (`410 RESULT_SET_EXPIRED`) ngay khi có văn bản trong phạm vi cũ bị tạm ngừng, xóa mềm hoặc thu hồi quyền. Kết quả nhóm theo văn bản, hiển thị các khoản khớp và phân trang (khung giao diện khóa `100dvh` giữ cố định sidebar, topbar, cột bộ lọc trái và thanh phân trang khi cuộn dài); thẻ kết quả cho phép người dùng thường gửi **Đề xuất báo hết hiệu lực** để người duyệt thẩm định. Mặc định tắt tự động gọi LLM mở rộng truy vấn (`EVIDENCE_AI_EXPAND_ON_SEARCH=false`), sử dụng từ điển khái niệm `concept_terms` đã duyệt để phản hồi nhanh không tốn GPU; người dùng có thể tích chọn **Gợi ý thêm khái niệm mở rộng bằng AI** khi cần. Tìm theo nghĩa phụ thuộc chỉ mục và model embedding khả dụng; các kênh từ khóa vẫn hoạt động khi kênh này không khả dụng. Giới hạn và thông báo khi số lượng lớn không đồng nghĩa với đã duyệt hết toàn bộ kho.

### Diễn giải AI

Nút **Diễn giải AI** lấy tập căn cứ liên quan đến câu hỏi, phân biệt vấn đề cần trả lời với nội dung chỉ cùng chủ đề (hỗ trợ cả các khía cạnh pháp lý lẫn 4 khía cạnh hành chính/báo cáo: `chi_tieu_so_lieu`, `tien_do_ke_hoach`, `nhiem_vu_phan_cong`, `ton_tai_kien_nghi`), tự chọn hồ sơ prompt xác định theo ngữ cảnh tài liệu (`normative` / `administrative` / `mixed`; với văn bản hành chính thông thường dùng `loai_tai_lieu` và `ngay_ban_hanh` thay vì gắn `"hieu_luc": "chưa xác minh"`) và gửi các khoản được chọn tới model của giai đoạn `summarize`. Mỗi ý trả về được đối chiếu mã căn cứ, con số, ngày, nhãn Điều/Khoản, chủ đề, mức hỗ trợ và dấu hiệu phủ định/ngoại lệ; ý không đạt có thể bị loại hoặc đánh dấu cần đối chiếu. Giao diện hiển thị câu trả lời, số dẫn, phần chưa đủ căn cứ, căn cứ hỗ trợ và thông tin kiểm tra; **Diễn giải tiếp** xử lý thêm văn bản chưa xử lý. Model lỗi hoặc không có đủ căn cứ không làm biến mất các căn cứ gốc. Kiểm tra bằng quy tắc không bảo đảm diễn giải đúng về pháp lý.

```mermaid
sequenceDiagram
 participant U as Giao diện
 participant API as API / workflow
 participant DB as PostgreSQL
 participant M as Model được phân công
 U->>API: Câu hỏi + phiên
 API->>DB: Quyền, văn bản duyệt, truy xuất và hiệu lực
 DB-->>API: Ứng viên + nguồn
 API-->>U: Thẻ căn cứ và câu trả lời có cấu trúc (SSE)
 U->>API: Diễn giải AI (tùy chọn)
 API->>M: Câu hỏi và căn cứ được phép
 M-->>API: Các ý đề xuất
 API->>API: Kiểm chứng và loại / gắn cảnh báo
 API-->>U: Diễn giải và căn cứ hỗ trợ
 U->>API: Mở bản gốc
 API->>DB: Kiểm ACL, provenance và hash
 API-->>U: Tệp nguồn hoặc lỗi
```

Luồng đọc trang dùng cùng API/backend và ACL; chỉ ảnh của trang được yêu cầu mới được gửi cho hồ sơ Local stage `ocr`. Hồ sơ phải là Ollama có vision, đã được kiểm tra và phân công; worker tắt mặc định. Dù model được kiểm tra là `qwen3.5:4b`, Model Registry quyết định model thực tế theo cấu hình, không hard-code trong ứng dụng.

### So sánh 2 văn bản và phiên bản

Phân hệ hỗ trợ 3 chế độ trong phạm vi ACL và cấp độ mật của người dùng: (1) **So sánh phiên bản** giữa hai phiên bản đã duyệt của cùng văn bản (bao gồm phiên bản lịch sử đã rút khi duyệt bản hiệu chỉnh), (2) **So sánh gốc – sửa đổi/bổ sung** hai chiều dựa trên quan hệ `node_amendments` và chi tiết theo nút (`GET /api/v1/nodes/{node_id}/diff`), và (3) **So sánh 2 văn bản cùng chủ đề**. Người dùng chọn trực tiếp văn bản từ trình duyệt kho `DocumentBrowser` (`GET /api/v1/documents/browse`) kèm gợi ý văn bản liên quan (`GET /api/v1/documents/{document_id}/related`) mà không cần nhớ số hiệu. Bộ phân tích (`analysis/signals.py`, `comparison/`) chạy xác định để ghép điều khoản và trích xuất tín hiệu quy phạm (số liệu, tiền tệ, thời hạn, nghĩa vụ/cấm đoán, thẩm quyền), mở tệp gốc qua `GET /api/v1/compare/nodes/{node_id}/original` có kiểm ACL/SHA-256 và xuất báo cáo Markdown. Thao tác **Tóm tắt bằng AI** là tùy chọn, đối chiếu lại từng ý với căn cứ gốc, hậu kiểm tiếng Việt đầy đủ dấu thanh điệu (`has_valid_vietnamese_diacritics`) và gắn nhãn `Cần thẩm định` cho ý chưa đủ xác minh.

### Rà soát mâu thuẫn, chồng chéo và thứ bậc hiệu lực

USER chọn phạm vi theo 3 chế độ: **Chọn trực tiếp 2–20 văn bản** (qua `DocumentBrowser` kèm **Gợi ý văn bản liên quan**), **Tìm nhanh theo chủ đề** (gợi ý sẵn danh sách văn bản khớp và lọc điều khoản theo `topic_query`), hoặc **Quét theo 1 danh mục** (hiển thị trước tổng số văn bản trong danh mục và cảnh báo sớm khi vượt giới hạn 20 văn bản). Bộ phát hiện (`conflicts/detector.py`) tự động lọc bỏ các đoạn khuôn mẫu thể thức VBQPPL (*Quốc hiệu / Tiêu ngữ*, *Lời dẫn VBHN*, *Căn cứ ban hành*, *Hiệu lực & Trách nhiệm thi hành*, *Nơi nhận*, tiêu đề `Điều` đơn lẻ), mở rộng từ dừng pháp lý, giữ tên cơ quan tiếng Việt có dấu và chỉ ra *trái ngược tiềm ẩn*, *chồng chéo*, *ngoại lệ / chi tiết hóa* và *đã có quan hệ sửa đổi*. Bộ đánh giá thứ bậc (`conflicts/precedence.py`) tự suy luận cơ quan ban hành từ hậu tố số hiệu khi metadata trống và tính thứ bậc tham khảo từ `legal_authority_rules` (36 quy tắc VBQPPL & hành chính mặc định từ `0018` + `0029`, cộng quy tắc nội bộ do SYS_ADMIN cấu hình). Tùy chọn **Bổ sung phân tích AI** (`ConflictScanWorker`) mặc định tắt; khi bật sẽ truyền thêm tiêu đề văn bản để lọc cặp khác lĩnh vực, hậu kiểm dấu tiếng Việt, cập nhật tiến độ ngay sau mỗi lệnh AI, hiển thị khối **Phân tích từ AI** cùng tô màu trực tiếp điểm xung đột trên Vế A / Vế B. Lịch sử lượt quét hiển thị gọn theo phạm vi đã quét (*Danh mục / Chủ đề / Văn bản*) và hỗ trợ xóa/dọn dẹp an toàn (`DELETE /api/v1/conflicts/scans/{run_id}`, `POST /api/v1/conflicts/scans/cleanup`, chặn xóa lượt đã gắn đề xuất sửa đổi). Mọi phát hiện đều mang nhãn gợi ý tham khảo; việc xác nhận chỉ tạo đề xuất `node_amendments` trạng thái `draft`, không tự động sửa hiệu lực.

## 6. Truy xuất, hiệu lực và chỉ mục

Backend kết hợp các kênh lexical (chuẩn hóa `vietnamese-tone-v4`, stored `tsvector` + GIN ở `0026`, dọn chỉ mục expression trùng lặp & thêm chỉ mục hỗ trợ ở `0030`, bảng IDF `corpus_term_df`, dẫn chiếu 2 chiều, tách riêng ngày ban hành kèm loại văn bản, cụm từ, từ khóa có/không dấu, tiêu đề, số hiệu, ưu tiên siêu dữ liệu cơ quan + năm), kênh khái niệm (`concept_terms` đã duyệt, mở rộng LLM opt-in) và kênh ngữ nghĩa (embedding `EMBED_TEXT_CHARS=2000` kèm tiêu đề phân cấp, partial HNSW `m=16, ef_construction=128`, cache embedding truy vấn single-flight + LRU). RRF có trọng số theo ý định hợp nhất thứ hạng các kênh; rerank bằng LLM hoặc cross-encoder (`scripts/local_reranker_server.py`, hỗ trợ cả PyTorch lẫn chế độ Ollama `--ollama-url`) là tùy chọn, tắt mặc định (`EVIDENCE_RERANK_DEFAULT=false`, `EVIDENCE_CHAT_RERANK_ENABLED=false`). Các giới hạn ứng viên, thời gian (`EVIDENCE_SEARCH_STATEMENT_TIMEOUT_MS=8000`) và đồng thời (`EVIDENCE_SEARCH_SLOTS=8`, chờ tối đa `3.0 s`) nhằm giữ hệ thống ổn định ở tải cao.

Hiệu lực được mô hình hóa bằng khoảng thời gian, trạng thái xác minh và quan hệ sửa đổi/thay thế, kèm các chỉ mục bán phần ở migration `0028` (`document_effective_intervals_expired_idx`, `node_effective_intervals_expired_idx`, `effectivity_snapshot_revisions_active_idx`) và chỉ mục quan hệ nguồn/đích ở `0030` để tách nhanh văn bản/điều khoản đã hết hiệu lực. Hệ thống phân biệt đề xuất máy đọc với trạng thái đã xác minh, cho reviewer xử lý trong mục **Hiệu lực**; một thông tin chưa xác minh không được trình bày như kết luận chắc chắn. Khi duyệt bản sửa thuần thông tin văn bản (`text_original` của điều khoản không đổi), quy trình kế thừa tự động giữ nguyên trạng thái đã duyệt (`approved`) của các quan hệ đi/đến và bản xác nhận hiệu lực liên quan, chỉ mở lại về `draft`/`needs_reverify` khi lời văn điều khoản thay đổi hoặc bị gỡ bỏ. Chỉ `REVIEWER` (có quyền duyệt trên danh mục) và `SYS_ADMIN` mới được đánh dấu trực tiếp văn bản hết hiệu lực toàn bộ (`repealed` / `replaced`, hỗ trợ `valid_for_to = NULL` không giới hạn ngày kết thúc) hoặc thu hồi trạng thái này tại **Quản lý văn bản** và tab **Hiệu lực**; người dùng thường chỉ có thể gửi **Đề xuất báo hết hiệu lực** (`effectivity_expiry_reports`, `POST /api/v1/effectivity/documents/{document_id}/expiry-reports`, tuân thủ RLS và anti-oracle `404`), không làm thay đổi trạng thái hiệu lực cho tới khi được duyệt. Hàm `publish_snapshot()` nâng ngữ cảnh RLS hệ thống an toàn và khôi phục ngữ cảnh gọi cũ trong khối `finally` để tài khoản `REVIEWER` công bố snapshot hiệu lực không bị lọc rỗng. Quan hệ cấp nút (`replace`, `suspend`, `modify`, `repeal_partial`) đọc ngày hiệu lực riêng của từng mục nếu có, tách từng đích khi một câu nêu nhiều Điều/Khoản đích, và giữ đích rỗng (chặn duyệt với `RELATION_TARGET_REQUIRED`) khi câu chỉ ghi "thay thế một phần/một số điều" mà chưa nêu Điều cụ thể; sau khi duyệt, nút bị bãi bỏ (`repealed`) bị ẩn khỏi kết quả mặc định, văn bản bị `repealed`/`replaced` bị tách mặc định (trừ khi bật `include_expired`), văn bản `suspended` vẫn giữ hiển thị có nhãn **Tạm ngưng hiệu lực** và xếp sau văn bản còn hiệu lực, còn nút bị sửa mang trạng thái `modified` (`unverified`). Truy xuất chọn phiên bản phù hợp theo thời điểm và chính sách đang dùng; đối chiếu lịch sử có thể hiển thị kết quả khác tìm mặc định.

Embedding biến nút đã duyệt thành vector lưu trong PostgreSQL/pgvector với chỉ mục HNSW theo model và số chiều. Khi đổi model, preflight thử kết nối, vector, chiều, quyền và số nút; sau xác nhận, worker tạo/bổ sung vector, xây và kiểm chỉ mục mới (bước `_sample_check` ghép đầy đủ nhãn phân cấp `parent1..3` khớp tuyệt đối với `ELIGIBLE_NODES_SQL`). Chỉ chuyển khi kiểm tra thành công; chỉ mục cũ được giữ và tiếp tục phục vụ trong thời gian tạo. Có thể tạm dừng, tiếp tục, thử lại hoặc hủy tác vụ. Nút được duyệt sau đó có thể được bổ sung; model câu hỏi phải khớp chỉ mục đang phục vụ.

## 7. Model Registry và AI

Registry lưu hồ sơ model cục bộ/LAN: adapter (`ollama_local`, `vllm_local`, `llama_cpp_local`, `openai_compatible` trên `/v1`), endpoint, model ID, khả năng, phiên bản, vùng dữ liệu (`internal` hoặc `restricted`), trạng thái phê duyệt và kết nối; route gắn từng chức năng với hồ sơ trong chế độ duy nhất `LOCAL`. Giao diện chia **1. Mô hình AI**, **2. Phân công AI**, **Embedding (tìm theo nghĩa)** và **Nhật ký Kiểm toán** (điều hướng vào bằng mục **Mô hình AI & Kiểm toán**). Chính sách endpoint (`EndpointPolicy`) chỉ cho phép địa chỉ loopback (`localhost` / `127.0.0.1` / `::1`) hoặc endpoint mạng LAN riêng được khai báo trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. Kiểm tra thử đánh giá cấu hình, kết nối, danh sách model và phản hồi; lưu được phép ở trạng thái chưa sẵn sàng khi người quản trị chọn rõ. Nếu máy chủ LAN yêu cầu Bearer token, có thể đặt biến môi trường `EVIDENCE_LOCAL_AI_TOKEN` ở backend; hệ thống không lưu API key hay kho khóa riêng trong DB/UI.

Phân công có model chính và tùy chọn dự phòng cục bộ trong giới hạn chính sách giai đoạn (`stage_policies`); model lỗi hoặc quá thời gian có thể bị bỏ qua và luồng trả về giảm chức năng. Đổi model **Diễn giải AI** thay route sinh văn bản, không tạo lại vector. Đổi model **Embedding** cần quy trình tạo/kiểm chỉ mục nêu trên. Toàn bộ xử lý AI chỉ diễn ra cục bộ hoặc trong mạng LAN tin cậy; không hỗ trợ AI API bên ngoài.

Stage `ocr` dành cho ảnh trang PDF là loopback-only: Registry chỉ chấp nhận hồ sơ `ollama_local` có capability vision, đã kiểm bằng ảnh probe. Stage này cho phép một lần thử và timeout tối đa 300 giây; tổng thời gian worker được giới hạn riêng. `qwen3.5:4b` đã được thử với model/runtime thật trong báo cáo 17/11, nhưng việc gán model và bật worker là cấu hình vận hành riêng. Model embedding tham chiếu hiện có (`qwen3-embedding:0.6b`, 1.024 chiều) không bị thay hoặc tạo lại trong đợt source này.

## 8. Dữ liệu và bảo mật

| Nhóm | Nội dung chính |
|---|---|
| Danh tính và quyền | Tài khoản, vai trò, danh mục và ACL, phiên; mật khẩu băm scrypt, khóa sau nhiều lần sai, chính sách đổi mật khẩu. |
| Kho văn bản | Document/version, metadata, hash và provenance, bản gốc, nháp, tác vụ duyệt, nút cấu trúc và span nguồn. |
| Tìm kiếm | Trường chuẩn hóa, chỉ mục từ khóa, vector/model/số chiều, trạng thái chỉ mục và tác vụ embedding. |
| Hiệu lực | Trạng thái, ngày, quan hệ và lịch sử rà soát/đề xuất. |
| Đối chiếu & Mâu thuẫn | Quy tắc thứ bậc hiệu lực (`legal_authority_rules`), phiên quét nền (`conflict_review_runs`, `ConflictScanWorker`), phát hiện và ghi chú thẩm định (`conflict_findings`); không tự ghi đè văn bản đã duyệt. |
| Quản trị | Hồ sơ model cục bộ/LAN, route, trạng thái kiểm tra, audit có liên kết hash. |

API dùng Bearer token; kiểm quyền phía server và kiểm lại tại điểm mở nguồn. Hệ thống không lưu khóa AI API trong cơ sở dữ liệu hay kho khóa; token kết nối máy chủ AI nội bộ/LAN (nếu có) chỉ nạp qua biến môi trường `EVIDENCE_LOCAL_AI_TOKEN` ở tiến trình backend. Theo ADR-012, bản triển khai LAN Portable **bắt buộc HTTPS (TLS 1.2+)** không có tùy chọn quay về HTTP: bộ khởi động tự tạo và xoay vòng chứng chỉ ký bởi CA nội bộ (`secrets\tls\evidence-local-ca.crt`, hỗ trợ cài lên máy trạm bằng `tools\Trust-LAN-CA.bat`) hoặc dùng cặp chứng chỉ PEM do cơ quan cấp; backend từ chối yêu cầu HTTP bằng mã `426 HTTPS_REQUIRED` và gắn `Strict-Transport-Security`. Tệp PDF khi nạp được quét chỉ đọc để chặn thành phần chủ động (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData` và `/OpenAction`/`/AA` nguy hiểm) nhưng giữ nguyên byte gốc (bảo toàn `SHA-256`, chữ ký số và lớp chữ OCR `Tr=3`), đồng thời mọi endpoint trả PDF đều gắn `Content-Security-Policy` cấm script. Dữ liệu phiên hỏi đáp theo thiết kế ở RAM; không coi đây là cơ chế sao lưu.

## 9. Triển khai và vận hành

`deploy/lan-portable/` chứa nguồn launcher Windows LAN và `deploy/r760-production/` chứa bộ mẫu cấu hình triển khai sản xuất đa worker (1–2 server Dell PowerEdge R760, Windows Server 2025, Caddy TLS, PostgreSQL 18.6, Valkey/Memurai RAM-only, GPU RTX 5880 Ada): khởi động/dừng server, PostgreSQL/pgvector, AI cục bộ và kiểm sẵn sàng; máy trạm truy cập web theo địa chỉ HTTPS LAN. PostgreSQL và dịch vụ AI nội bộ nghe loopback hoặc LAN cho phép, cổng web nghe LAN qua HTTPS bắt buộc. Gói cụ thể cần có runtime/model/tessdata, dữ liệu và manifest phù hợp: source launcher không chứng minh mọi gói hiện có đã chứa đủ thành phần hay cập nhật cùng revision source.

Backup tạo bản chụp DB và kho tệp kèm hash; restore kiểm bản sao, yêu cầu xác nhận và giữ bản dữ liệu trước phục hồi theo launcher. Cần bảo vệ bản sao lưu như dữ liệu nghiệp vụ. Quy trình thao tác chi tiết và giới hạn từng gói xem [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md) và `deploy/lan-portable/README.txt`.

## 10. Giới hạn và kiểm chứng

- Chưa có cơ sở kết luận ứng dụng đã nghiệm thu nghiệp vụ. Dự án không dùng bộ câu hỏi Gold để chấm AI (ADR-010): AI chỉ hỗ trợ, cán bộ chuyên môn quyết định. Mức bao phủ và chất lượng phụ thuộc kho, quyền, metadata, hiệu lực và câu hỏi.
- Báo cáo source ngày 08/11 ghi đã thử OCR scan, model Ollama local, UI Chrome và bộ kiểm thử; đây là bằng chứng lịch sử, không phải kiểm thử lại trong lần biên soạn này. Báo cáo Model Registry thời điểm đó ghi chưa thử nhà cung cấp AI ngoài thật và chưa kiểm trong Tauri — cả hai hướng đó đã bị gỡ bỏ từ v1.6.0/v1.6.0-ADR-012.
- Bản source được rà soát ngày 17/11/2026 đã bổ sung đọc chữ một trang trong chat và đề xuất OCR AI cho Admin. Kiểm thử tích hợp dùng PostgreSQL tạm đạt 341 passed; frontend 110 passed; model thật đọc đúng trang 17/20 của PDF ảnh hư cấu. Đây là bằng chứng kỹ thuật, không phải nghiệm thu OCR nghiệp vụ hoặc xác nhận trên máy Windows/LAN khác.
- Bản cập nhật ngày 27/11/2026 bổ sung phân hệ **So sánh 2 văn bản & phiên bản**, **Rà soát mâu thuẫn, chồng chéo & thứ bậc hiệu lực** và migration `0018`. Sau khi hợp nhất lên `main`, toàn bộ `scripts/verify.ps1` đạt 12/12 bước: backend **459 passed, 0 skipped** trên PostgreSQL 18.6, frontend **24 tệp / 129 passed**, `mypy`, `ruff`, `eslint`, `vite build`, 18 cặp migration và `export_openapi.py --check` đều đạt; kho `evidence_rerank_eval` giữ nguyên 105 văn bản / 7.447 vector. Phát hiện mâu thuẫn và đánh giá thứ bậc chỉ mang tính gợi ý tham khảo; triage chỉ tạo `node_amendments` trạng thái `draft`.
- Bản phát hành `1.6.0` ngày 28/11/2026 (ADR-011) đổi định danh giao diện sang **Hệ thống tra cứu, tổng hợp và phân tích**, ẩn huy hiệu chế độ, thêm migration `0019_local_only_cleanup.sql` (+ `.down.sql`), xóa `secret_store.py`, khóa chế độ `LOCAL` và loại bỏ toàn bộ cấu hình/giao diện AI API ngoài.
- Bản cập nhật bảo mật & hoàn thiện giao diện ngày 28/11/2026 bổ sung các migration `0020`–`0022`: phân cấp độ mật 4 bậc, PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY`, Envelope Encryption (`AES-256-GCM`) cho tệp nguồn, High-Water Mark & `EVIDENCE_MAX_AI_CLASSIFICATION_RANK=3`, ép `ephemeral` và che log với tài liệu `>= Mật`, mở rộng `authorized_categories` cho `all_categories = true` (giữ `all_categories = false` mặc định và khối **Danh mục được tra cứu** trong Admin), Việt hóa toàn diện tên vai trò/nhật ký/quy tắc thứ bậc, giới hạn tab **Thẩm định mâu thuẫn** trên Admin UI cho `REVIEWER` & chọn tài liệu rà soát hiệu lực, cùng bộ icon offline `lucide-react` (`^1.83.0`).
- Bản cập nhật ngày 29/11/2026 (ADR-012) bắt buộc HTTPS (TLS 1.2+) cho mọi bản triển khai LAN (`backend/app/tls.py`, middleware Pure ASGI `_TransportSecurityMiddleware`, `tools\Trust-LAN-CA.bat`), bổ sung bộ quét chặn nội dung chủ động PDF chỉ đọc + header `Content-Security-Policy` trên phản hồi PDF mà không sửa byte gốc (`SHA-256` và lớp OCR `Tr=3` giữ nguyên), và gỡ bỏ hoàn toàn `src-tauri/` cùng mã desktop Orb. Tiếp theo (01–02/12/2026), chuỗi migration bổ sung `0023_admin_safeguards.sql` và `0024_rls_search_performance.sql`.
- Đợt tối ưu hiệu năng 10.000 người dùng, độ chính xác tìm kiếm & chuẩn hóa UI ngày 04–05/12/2026 bổ sung `0025_perf_auth_rls_triggers.sql` và `0026_search_tsvector_and_df_cache.sql` (sau đó mở rộng thêm `0027_corpus_term_df_refresh.sql`, nâng tổng lên **27** cặp migration `0001`–`0027`), `AuditBatchWriter` fail-closed (`503 AUDIT_UNAVAILABLE` cho mức `>= Mật`), `resolve_token` 1 truy vấn (thu hồi 0 s), `vietnamese-tone-v4`, tab **Từ điển khái niệm** (`ConceptDictionaryPanel`) + `ai_expand` opt-in, `StateStore` thuần RAM hỗ trợ đa worker (`EVIDENCE_STATE_STORE_URL`), `_PublicPdfCache` chỉ `rank = 0`, bộ mẫu `deploy/r760-production/` và khung giao diện khóa `100dvh` thống nhất toàn app.
- Đợt nâng cấp đa loại văn bản, độ chính xác hỏi đáp & UX duyệt nguồn ngày 07/12/2026: sửa lỗi `EMBEDDING_SAMPLE_MISMATCH` (`_sample_check` ghép `parent1..3`); hợp nhất danh mục 19 `doc_type` (`doc_types.py` / `documentDisplay.ts`); bổ sung chế độ phân tách đề mục trong `tree_parser.py` cho tài liệu không có `Điều`; thêm hồ sơ Diễn giải AI theo ngữ cảnh (`normative`/`administrative`/`mixed`) và 4 khía cạnh hành chính; giới hạn cảnh báo hiệu lực chưa xác minh cho đúng 8 loại văn bản quy phạm (bỏ `Nghị quyết`, `Chỉ thị`, `Văn bản hợp nhất` và các loại hành chính); thêm API và giao diện **Xác nhận tất cả tác vụ mở** (`resolve-all`); cải thiện tách cụm nghi vấn không cắt đôi từ ghép tiếng Việt trong `relevance.py`, nhận diện tỷ lệ `%` nguyên và chọn trích đoạn theo chủ thể/hiệu lực trong `chat_answer.py`. Kiểm chứng cục bộ đạt 7/7 cổng backend (**563 passed, 97 skipped**), frontend (**30 tệp / 181 passed**, `eslint`, `vite build`) và bộ kiểm thử trực tiếp 100 câu hỏi trên kho 551 văn bản (329 đã duyệt).
- Đợt nâng cấp tách văn bản hết hiệu lực toàn app & khắc phục 7 lỗi kiểm thử thực chiến ngày 08/12/2026: bổ sung migration `0028_expired_documents_and_expiry_reports.sql` (+ `.down.sql`, 28 cặp tại mốc này) với 3 chỉ mục bán phần cho văn bản/điều khoản hết hiệu lực, `valid_for_to` mở vô thời hạn cho `repealed`/`replaced`/`suspended` và bảng `effectivity_expiry_reports`; mặc định tách văn bản `repealed`/`replaced` và ẩn điều khoản `repealed` trong văn bản hết hiệu lực một phần, đồng thời giữ `suspended` có nhãn rõ và xếp sau văn bản còn hiệu lực; nối tùy chọn `include_expired` xuyên suốt Tìm kiếm, Diễn giải AI, Hỏi đáp, So sánh/Duyệt kho/Gợi ý liên quan và Rà soát mâu thuẫn; bổ sung luồng **Đề xuất báo hết hiệu lực** cho `USER` và nút đánh dấu/thu hồi hết hiệu lực cho `REVIEWER`/`SYS_ADMIN`; khắc phục lỗi RLS khi `REVIEWER` gọi `POST /api/v1/admin/effectivity/snapshots/publish`; sửa trọn bộ 7 lỗi tìm kiếm/duyệt/nạp dữ liệu (lược tiền tố hội thoại, nhận diện số hiệu ngắn đa cơ quan, tự chọn 20 từ khóa trọng tâm cho câu >20 từ, chuẩn hóa ngày `DD-MM-YYYY`, chống hết hạn `result_set` khi duyệt song song, phân trang **Tải thêm bản nháp** với `X-Total-Count`, và sửa `create_category` trong `scripts/import_official_corpus.py`), đồng thời chuyển `refresh_corpus_stats()` sang chạy nền sau commit phê duyệt. Kiểm chứng cục bộ đạt backend **570 passed, 97 skipped** và benchmark 300 câu hỏi ngẫu nhiên trên kho **1.090 văn bản (822 đã duyệt / 80.566 điều khoản)** đạt `300/300 HTTP 200` (Top-5 số hiệu ngắn `30/30`, ngày gạch ngang `30/30`).
- Đợt chuẩn hóa 31 loại văn bản Việt Nam, thứ bậc hiệu lực & tinh gọn giao diện danh mục/icon toàn app ngày 08/12/2026 (`a01a8ef`): mở rộng danh mục trung tâm từ 19 lên **31 loại văn bản chuẩn Việt Nam** (`11` VBQPPL có cảnh báo hiệu lực, `3` điều hành/hợp nhất, `17` hành chính/Đảng/nội bộ) và siết regex nhận diện số hiệu chống nhầm hậu tố đơn vị (`VPCP-PL`, `UBND-SL`); bổ sung migration `0029_vietnam_document_hierarchy_rules.sql` (+ `.down.sql`, nâng tổng lên **29** cặp `0001`–`0029` và **36** quy tắc `legal_authority_rules`); bổ sung công cụ đồng bộ danh mục & phân loại văn bản `scripts/sync_vietnam_categories.py` (`--dry-run`/`--apply` có kế thừa ACL và audit chuỗi băm, đã tách sạch 397 văn bản trên `evidence_rerank_eval`); thiết kế lại giao diện hiển thị danh mục theo **5 nhóm màu & bộ 38 icon Lucide đồng bộ toàn app** (`categoryGroups.ts`, `categoryIcons.ts`, `AdminCategoryDirectory.tsx`, `GroupedCategoryPicker.tsx`), thẻ chiều cao cố định, nút Sửa/Xóa icon-only hiện khi hover/focus (menu `⋯` trên cảm ứng), 2 công tắc mặc định tắt (*Ẩn danh mục trống*, *Ưu tiên danh mục có văn bản*), dropdown `<optgroup>` 5 nhóm, đồng bộ trang **Thứ bậc văn bản** (`AuthorityRulesPanel`) và sửa triệt để lỗi ép dẹp `flex-shrink` ở các khung cuộn. Kiểm chứng cục bộ đạt toàn bộ cổng: backend `ruff`, `mypy`, **570 passed** + PG migration `0001`–`0029` (**2 passed**), **29** cặp migration, `export_openapi.py --check`, frontend **31 tệp / 185 passed**, `eslint --max-warnings=0` và `vite build`.
- Đợt kiểm toán thực nghiệm trên kho 720 văn bản, sửa lỗi tìm kiếm/hiệu lực/RLS/UI & kiểm chứng mô hình cục bộ mới ngày 09/12/2026: khắc phục triệt để 6 lỗi tìm kiếm & hiệu lực (tách riêng `<loại văn bản> <ngày>` gồm cả ngày gạch ngang/chấm không nhận nhầm số hiệu; lược từ đệm `"ban hành"`, `"năm"` trước năm 4 chữ số, `"không"` nghi vấn cuối câu và cụm mở đầu hội thoại mà không phá khớp tiêu đề; dò chính xác văn bản hết hiệu lực ẩn khi 0 kết quả và bỏ nhiễu thuần ngữ nghĩa yếu; ưu tiên siêu dữ liệu cơ quan + năm đưa văn bản đúng lên đầu; giữ nguyên quan hệ thay thế/sửa đổi đã duyệt khi duyệt bản sửa thuần thông tin văn bản có `text_original` không đổi); bổ sung migration `0030_search_perf_and_missing_indexes.sql` (+ `.down.sql`, nâng tổng lên **30** cặp `0001`–`0030`), gỡ cặp expression GIN trùng lặp của `0006` và chuyển toàn bộ truy vấn sang stored `tsv_indexed`/`tsv_folded`, tối ưu `embedding_overview` + tác vụ nền `refresh_corpus_stats` có `lock_timeout`; bổ sung ngữ cảnh RLS hệ thống/nhân sự đầy đủ trên 5 module backend và 4 script vận hành, gỡ vòng import `effectivity/store.py` và cờ chết `--no-remote`; bổ sung chế độ không cần PyTorch (`--ollama-url`/`--ollama-model`) cho `scripts/local_reranker_server.py` chạy trực tiếp `qwen3-reranker:0.6b` GGUF; khắc phục đua đăng xuất, lỗi lọc `include_expired` ở Tìm kiếm/Mâu thuẫn, debounce kiểm toán/hiệu lực, chồng lấn phân trang, căn thẳng checkbox và bảng Tài khoản ở frontend. Kiểm chứng trực tiếp trên kho **720 văn bản** (718 hiệu lực + 2 hết hiệu lực) với bộ mô hình **`qwen3.5:4b` (GGUF `Q4_K_M`) + `qwen3-reranker:0.6b` + `qwen3-embedding:0.6b`**: đạt Rank #1 trên toàn bộ mẫu lỗi #1/#2/#3/#5, 0 cảnh báo hết hiệu lực giả trên lỗi #4, giữ nguyên `status='replaced'` sau duyệt sửa metadata `v3` trên lỗi #6, hỏi đáp/Diễn giải AI (`~48 s`)/rà soát mâu thuẫn AI (`~13,7 s`)/rerank cross-encoder (`~3,4 s`) và kiểm thử trình duyệt thực tế (`1280×800`, 0 lỗi console) đều đạt; bộ kiểm thử tự động đạt backend **667 passed, 2 skipped** trên PostgreSQL 18.6, frontend **31 tệp / 185 passed**, `ruff`, `mypy`, **30** cặp migration và `export_openapi.py --check`.
- Bản đóng gói Portable đợt 11/11/2026 dùng `qwen3:1.7b` và đã ngừng phát hành; không suy ra OCR AI, So sánh văn bản, Rà soát mâu thuẫn, v1.6.0 hay ADR-012 đã có trong bản đóng gói cũ đó.
- Báo cáo Portable ghi đã thử đổi thư mục/ổ trên máy phát triển, chưa xác nhận chuyển sang máy Windows vật lý khác; tính sẵn có của model, runtime và dữ liệu cần kiểm tra gói thực tế.
- OCR có thể sai, đặc biệt số hiệu và điều kiện; reviewer phải đối chiếu. Kiểm tra diễn giải tự động không thay thế thẩm định pháp lý. Có giới hạn truy xuất, timeout, đồng thời và thiếu chỉ mục có thể ảnh hưởng kết quả.
- Nguồn kiểm chứng thực thi: `scripts/verify.ps1`, `scripts/validate_architecture_invariants.py`, `docs/openapi.json` và mã nguồn tương ứng. Ưu tiên mã nguồn, schema và cấu hình đang triển khai khi đối chiếu.
