# Hệ thống tra cứu

**Ngôn ngữ / Language:** Tiếng Việt · [English](README.en.md)  
**Phiên bản hiển thị** `1.8.5 (14/12/2026)` · `© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.`

Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản bằng tiếng Việt, có căn cứ nguồn. Một backend FastAPI, một PostgreSQL và một kho tài liệu bất biến theo SHA-256 phục vụ hoàn toàn qua trình duyệt web gồm **User Portal** (hỏi đáp, tìm kiếm văn bản, so sánh văn bản, rà soát mâu thuẫn, tổng hợp & báo cáo) và **Admin Portal** (đã gỡ bỏ hoàn toàn bản desktop Windows Tauri). Mọi xử lý AI đều chạy **cục bộ / mạng nội bộ LAN (`LOCAL`)**; triển khai mạng LAN **bắt buộc HTTPS (TLS 1.2+)**.

### Hỏi đáp và tra cứu · 22/12/2026

- Nhập câu hỏi và chọn **Tra cứu** hoặc nhấn **Ctrl + Enter**. Mở **Bộ lọc** để đổi danh mục, loại văn bản, ngày hiệu lực và phạm vi văn bản hết hiệu lực. Khi gửi câu hỏi, bảng thu lại và giữ các lựa chọn.
- Có thể tra thẳng tới khoản bằng số hiệu, ví dụ `31/2024/QH15 khoản 3 Điều 138`. Kiểm tra ngày tra cứu và trạng thái xác minh trên thẻ căn cứ trước khi áp dụng.
- [Hướng dẫn hỏi đáp](docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md) · [Kiểm tra truy xuất và hiệu lực](docs/search-v1-runbook.md)

### Giao diện & triển khai cập nhật ngày 16/12/2026

Tên trên tab trình duyệt và thanh bên là **Hệ thống tra cứu**. Chân trang hiển thị phiên bản `1.8.5 (14/12/2026)`. Với gói Portable phân phối riêng, kiểm tra phiên bản và thành phần trong `MANIFEST.json`.

- Tiêu đề trang hiển thị **duy nhất 1 lần** trên thanh đầu trang (`<h1>`), loại bỏ hàng tiêu đề trùng lặp trong nội dung các trang. Thanh bên máy tính mở rộng đủ hiển thị trọn vẹn tên ứng dụng và toàn bộ mục điều hướng trên 1 dòng; bố cục màn hình PC đã rà soát không vỡ, không cắt chữ và không khuất nút thao tác ở các độ phân giải `1024×768`, `1280×720`, `1366×768` và `1920×1080`.
- Ở **Hỏi đáp**, nhập câu hỏi ở cuối khung bên trái. **Câu hỏi mới** bỏ chọn kết quả cũ, giữ lịch sử trong phiên và nội dung đang soạn. Màn hình hẹp có hai thẻ **Hỏi đáp** và **Kết quả**.
- Thanh bên hiển thị chức năng theo vai trò. Người có vai trò thẩm định thấy **Hiệu lực văn bản**. Kiểm toán viên không kiêm quản trị hệ thống vào thẳng **Nhật ký kiểm toán**.
- Bổ sung bộ đóng gói **All-in-One Clean Portable** (`scripts/build-clean-portable.ps1` + `scripts/bootstrap_clean_portable.py`) kèm trình tự động cấu hình **IIS HTTPS 443 (SNI) & DNS nội bộ** (`deploy/lan-portable/tools/setup_iis_dns.ps1` + `EvidenceReverseProxy.cs`), mặc định tên miền `https://tonghop.p11.bca` với chuyển hướng `301` từ HTTP `80`, chạy song song an toàn với các dịch vụ IIS/Python khác trên cùng Windows Server.
- [Hướng dẫn người dùng và quản trị](docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md) · [Đối chiếu tìm kiếm, hỏi đáp và rerank CPU trên 100 câu](docs/kiem-thu-2026-12-28/toi-uu-truy-xuat/Bao-cao.md) · [Kiểm tra lại 100 câu và giao diện ngày 28/12](docs/kiem-thu-2026-12-28/kiem-tra-lai/Bao-cao.md) · [Nghiệm thu Chrome ngày 15/12](docs/KIEM_THU_GIAO_DIEN_CHROME_20261215.md)

## Chạy cục bộ

Trên Windows, dùng `Mo-ung-dung-test.bat` để mở, `Dung-ung-dung-test.bat` để dừng và `Khoi-dong-lai-ung-dung-test.bat` để khởi động lại. Giữ `scripts/local-postgres.ps1` cùng bộ mã nguồn. Trình khởi động kiểm tra PostgreSQL đã nhận kết nối trước khi truy vấn. Khi máy chủ đang phục hồi, chờ tiến trình hoàn tất. Nếu quá thời gian chờ, kiểm tra đường dẫn nhật ký được thông báo.

Để dùng bản web đã dựng trong `frontend/dist`, mở PowerShell tại thư mục dự án, chạy `.\ung-dung-test.ps1 -Action start`, rồi mở [ứng dụng thử nghiệm](http://127.0.0.1:8000/). Dùng `-Action status` để kiểm tra, `-Action stop` để dừng hoặc `-Action restart` để nạp lại backend sau khi sửa Python. Nếu chỉ đổi gói web, tải lại trang.

### Môi trường phát triển với máy chủ web riêng

Công cụ, runtime và dữ liệu dev nằm dưới `E:\Programs\EvidenceRAG` (truyền qua
`-ProgramsRoot` hoặc `EVIDENCE_PROGRAMS_ROOT`).

```powershell
$env:EVIDENCE_BOOTSTRAP_PASSWORD = "<mật khẩu khởi tạo, chỉ cần ở lần chạy đầu>"
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs
```

Script khởi động PostgreSQL `127.0.0.1:55432`, backend `127.0.0.1:8000`
(`/health`) và web `127.0.0.1:1420`.

Nếu role ứng dụng **không phải superuser**, chạy một lần bằng tài khoản quản trị DB
để tạo hai extension trước khi cài:

```powershell
$env:DATABASE_URL = "postgresql://postgres:<mật khẩu>@127.0.0.1:55432/evidence"
python scripts/bootstrap_extensions.py
```

Migration sẽ báo `DB_EXTENSIONS_REQUIRED` kèm hướng dẫn này nếu thiếu `pgcrypto`/`vector`;
sau khi tạo xong, role ứng dụng thường chạy migration mà không cần quyền superuser.

### Phụ thuộc Python của backend (cài từ file khóa)

Phụ thuộc khai báo trong `backend/pyproject.toml`. Cài vào `EvidenceRAG\backend-venv` **từ file khóa**, không cài tay từng gói và không bỏ `pypdf`:

```powershell
uv sync --project backend --extra dev --extra ocr
# hoặc, cùng tập gói đã khóa hash cho Python 3.11:
uv pip sync backend/requirements-dev.lock
```

`backend/uv.lock` khóa cả cây phụ thuộc (kể cả extra `dev` và `ocr`). `backend/requirements-dev.lock` là bản `uv pip compile --extra dev --generate-hashes --python-version 3.11`. Cả hai đều gồm **`pypdf`** (không kéo thêm gói nào) cùng `pypdfium2`. `pypdf` là phụ thuộc bắt buộc: khi nạp PDF, backend đọc chữ trong appearance của form widget (số hiệu, ngày ban hành điền vào chỗ trống của header). Thiếu `pypdf` thì các trường đó không điền được.

Gói offline và gói LAN (`scripts/package-portable.ps1`, `scripts/build-lan-portable.ps1`, `scripts/build-clean-portable.ps1`) không cài lại từ PyPI. Chúng sao chép `EvidenceRAG\backend-venv\Lib\site-packages` (hoặc `backend\.venv\Lib\site-packages`) — venv phải đã cài từ khóa ở trên — rồi kiểm tra `import pypdf` trước khi đóng gói. Gói thiếu `pypdf` sẽ dừng.

Lần chạy đầu trên DB trống, `scripts/seed_local_runtime.py` tạo một danh mục thử và bốn
tài khoản dùng mật khẩu `EVIDENCE_BOOTSTRAP_PASSWORD`, bắt buộc đổi ở lần đăng nhập đầu:

| Tài khoản | Vai trò | Dùng để |
|---|---|---|
| `admin` | `SYS_ADMIN`, `AUDITOR` | Danh mục, tài khoản, cấu hình AI, nhật ký kiểm toán |
| `curator` | `CURATOR` | Nạp PDF, tạo và gửi bản nháp |
| `reviewer` | `REVIEWER` | Thẩm định, phê duyệt/từ chối bản nháp |
| `chuyenvien` | `USER` | Hỏi đáp và tìm kiếm văn bản |

Quy trình nghiệp vụ mẫu: mặc định tài khoản mới có `all_categories = false` (khi seed lần đầu, chỉ `chuyenvien` được cấp danh mục khởi tạo); `curator` nạp tệp và gửi bản nháp; `reviewer` (phải là người khác) thẩm định rồi phê duyệt — người gửi không thể tự duyệt bản của chính mình. Trong **Tài khoản & Phân quyền**, `admin` cấp cho `curator` và `reviewer` quyền **Truy cập tất cả danh mục** hoặc từng **Danh mục được tra cứu**, và cấp riêng cho `reviewer` **Danh mục được xác nhận hiệu lực (người duyệt)**.

Với gói LAN Portable bàn giao thử kèm `Acount_Demo.md` ở thư mục gốc của gói ZIP, đó là mật khẩu demo, không phải mật khẩu vận hành: đổi ngay sau khi nhận, hoặc đặt lại trong Admin Portal → **Tài khoản & Phân quyền** trước khi dùng thật. Gói sạch từ `deploy/portable/` tự sinh mật khẩu ngẫu nhiên vào `secrets\first-login.txt`.

### Gói chạy sẵn để chép sang máy khác (không cần cài đặt)

Máy phát triển tạo một gói sạch, chạy được trên bất kỳ Windows 64-bit nào (kể cả máy chưa
cài Python, PostgreSQL, Node):

```powershell
.\scripts\package-portable.ps1 -ProgramsRoot E:\Programs -PackageDirectory <thư mục đích> -Zip
```

Chép thư mục (hoặc tệp zip) sang máy đích rồi bấm `start.cmd`. Lần đầu gói tự tạo cơ sở dữ
liệu trống, mật khẩu cơ sở dữ liệu ngẫu nhiên và mật khẩu ban đầu ngẫu nhiên cho bốn tài
khoản (in ra màn hình, lưu ở `secrets\first-login.txt`, buộc đổi ở lần đăng nhập đầu).
Địa chỉ truy cập (IP, tên máy) được dò lúc chạy; cổng, địa chỉ nghe và cấu hình cục bộ nằm ở
`config\evidence.env`. Gói này bắt buộc HTTPS (`https://<IP máy>:8000/`, TLS 1.2+) và tự tạo
CA nội bộ trong `secrets\tls\`. Hướng dẫn cho người vận hành: `README.txt` trong gói
(nguồn: `deploy/portable/`). Gói không chứa dữ liệu hay mật khẩu của máy phát triển.

#### Gói All-in-One Clean Portable kèm Ollama, OCR & IIS HTTPS 443 (khuyên dùng cho Windows Server offline)

Để tạo bản đóng gói tự chứa đầy đủ (Python 3.11, PostgreSQL 18.6 + pgvector, Ollama + 3 model local, Tesseract `vie+eng+osd`, bản web `frontend/dist`, reverse proxy IIS `EvidenceReverseProxy.dll` và các phím tắt `.bat` tiếng Việt), chạy:

```powershell
.\scripts\build-clean-portable.ps1 -OutputDirectory <thư mục đích> -Zip
```

- **Dữ liệu sạch ở lần chạy đầu**: `scripts/bootstrap_clean_portable.py` tự áp đủ 31 migration (`0001`–`0031`), tạo sẵn 31 danh mục văn bản chuẩn Việt Nam, 4 tài khoản khởi tạo (`admin`, `curator`, `reviewer`, `chuyenvien` — buộc đổi mật khẩu ở lần đăng nhập đầu), 3 hồ sơ Ollama cục bộ sẵn sàng (`ollama-qwen35-4b`, `ollama-qwen35-4b-ocr`, `ollama-qwen3-embed-06b`), 8 định tuyến AI (gồm `report` 120s / 8.192 token) và chỉ mục HNSW `1024` chiều đang hoạt động.
- **Vận hành & chạy nền 24/7**: chạy `Khoi_Dong_He_Thong.bat` (mở trực tiếp) hoặc `Cai_Dat_Chay_Tu_Dong.bat` (Scheduled Task `EvidenceRAG_Server`). Các cổng mặc định (`PostgreSQL 55433`, `Ollama 21434`, `Backend HTTPS 8800`) tách biệt hoàn toàn với các hệ thống chạy cổng `8000` / `5432` / `11434`.
- **Tự động cấu hình IIS HTTPS 443 (SNI) & DNS nội bộ**: chạy `Tu_Dong_Cau_Hinh_IIS_DNS.bat` (Run as Administrator) để tự tạo IIS Root CA (`secrets\tls\evidence-iis-ca.crt`), chứng chỉ máy chủ SAN theo tên miền + IP, gắn IIS Site `EvidenceRAG_System` / AppPool `EvidenceRAG_Pool` trên **HTTPS cổng 443 (SNI)** mặc định `https://tonghop.p11.bca` (HTTP cổng 80 tự chuyển hướng `301` sang HTTPS), giữ nguyên các vùng DNS và IIS site sẵn có trên máy chủ. Trên máy trạm LAN, cài một lần `secrets\tls\evidence-iis-ca.crt` (hoặc chạy `tools\Trust-LAN-CA.bat` / triển khai qua GPO) để trình duyệt tin cậy không báo cảnh báo. Xem chi tiết trong [`deploy/lan-portable/HUONG_DAN_SU_DUNG.vi.md`](deploy/lan-portable/HUONG_DAN_SU_DUNG.vi.md).

### Chạy cho người khác test qua mạng LAN từ máy phát triển (web HTTPS bắt buộc)

Người dùng chỉ cần mở **trình duyệt**: không phải cài đặt gì trên máy trạm.

```powershell
# Lần đầu, mở PowerShell "Run as administrator" để mở cổng tường lửa (chỉ mạng nội bộ):
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs -Lan -OpenFirewall
# Các lần sau, shell thường:
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs -Lan
```

Script tự tạo/xoay vòng chứng chỉ TLS nội bộ (CA cục bộ + chứng chỉ máy chủ ECDSA P-256 theo IP LAN hiện tại), bật bắt buộc HTTPS (`EVIDENCE_REQUIRE_HTTPS=true`) và in các địa chỉ dạng `https://<IP máy chủ>:8000/` kèm đường dẫn chứng chỉ CA để gửi cho người dùng. Backend phục vụ luôn bản web đã build (`frontend/dist`) trên cùng cổng nên không cần cấu hình CORS hay địa chỉ API; PostgreSQL vẫn chỉ nghe `127.0.0.1`. Cần build web trước nếu `frontend/dist` chưa có. Đường dẫn lấy từ vị trí script và `-ProgramsRoot`/`EVIDENCE_PROGRAMS_ROOT`; không đặt cứng trong mã.

Seed không tự duyệt văn bản và không tạo hồ sơ model. Chạy lại không đặt lại mật khẩu,
quyền hay trạng thái duyệt.

## Chức năng

- **Hỏi đáp có căn cứ**: giao diện hai khung; khung trái lưu lịch sử câu hỏi/trả lời trong phiên
  (RAM), tự động chạy **Tổng quan AI** song song theo mặc định sau mỗi câu hỏi (tô đậm số hiệu,
  ngày/thời hạn, số liệu trọng tâm; hiển thị huy hiệu `Đã đối chiếu X/Y ý`, thẻ dẫn chứng
  `[số hiệu · Điều]` nhảy trực tiếp sang nguồn tương ứng; có công tắc
  **Tự động tổng quan AI** để tắt/bật và tự động tắt khi tài liệu vượt ngưỡng độ mật AI), khung phải
  hiển thị thẻ căn cứ song song kèm bộ lọc **Tất cả / Nguồn AI viện dẫn**. Khung nhập hỗ trợ bộ chọn
  danh mục thu gọn dạng chip và bộ lọc **Loại văn bản** trực tiếp. Căn cứ tự phân trang theo chiều
  cao khung và tính lại khi khung đổi kích thước; bấm `[n]` hoặc thẻ dẫn chứng để cuộn tới căn cứ
  tương ứng. Câu trả lời hỗ trợ 5 ý định câu hỏi (liệt kê văn bản, mới nhất, tổng quan quy định,
  sửa đổi/bổ sung, số liệu/thời hạn), mỗi văn bản một thẻ (loại, số hiệu, ngày, cơ quan, trích yếu,
  Điều/Khoản hoặc Mục/Phần, trích dẫn nguyên văn ngắn, hiệu lực) và nút “Mở văn bản gốc” (PDF mở
  tab riêng đúng trang, Word/TXT tải đúng tệp đã nạp); SSE có dừng/thử lại; bộ nhớ phiên chỉ trong RAM.
- **Đọc nội dung một trang PDF trong Hỏi đáp**: USER có thể yêu cầu nội dung trang PDF cụ thể
  của tài liệu đã chọn. Hệ thống ưu tiên chữ đã trích xuất/duyệt; khi thiếu chữ hoặc người dùng
  yêu cầu đọc lại từ ảnh, chỉ trang đó được gửi tới hồ sơ Ollama vision cục bộ đã phân công.
  Kết quả AI được đánh dấu chưa đối chiếu thủ công, có thể sao chép hoặc mở trang gốc; không
  tự sửa nguồn, tạo vector hay trở thành trích dẫn đã xác minh. OCR AI mặc định tắt và cần
  người vận hành bật rõ ràng.
- **Tìm kiếm văn bản** (một trang, trên tìm toàn diện G2): **Tìm theo nghĩa (toàn diện)** (mặc định dùng từ điển `concept_terms` đã duyệt không tốn GPU, có tùy chọn bật mở rộng khái niệm bằng AI theo từng lượt), **Tìm đủ các từ**, **Tìm chính xác cụm từ**; tự nhận diện ý định câu hỏi (`QueryIntent`: loại văn bản, năm ban hành, ý định *"mới nhất"* sắp xếp giảm dần theo ngày ban hành), tự lược tiền tố hội thoại (*"Hãy cho tôi xem…"*, *"Vui lòng tóm tắt…"*), từ đệm (*"ban hành"*, *"năm"* trước năm 4 chữ số, *"không"* nghi vấn cuối câu), lọc câu chân trang `"Nơi nhận:"` khỏi xếp hạng, nhận diện số hiệu ngắn (`Luật 59/2014`, `Thông tư 56/2024`), tách riêng ngày ban hành kèm loại văn bản (`Nghị định 15/10/2024`, `Quyết định 22-11-2024`), ưu tiên siêu dữ liệu cơ quan + năm có ngân sách truy vấn tránh quá thời gian, chọn lọc 20 từ khóa trọng tâm cho câu dài >20 từ; bộ chọn danh mục dạng thu gọn, lọc loại văn bản, cấp độ mật (trong giới hạn thẩm quyền), hiệu lực tại ngày, phạm vi thời gian và tùy chọn **Bao gồm văn bản đã hết hiệu lực** (`include_expired`, mặc định tắt — tách văn bản `repealed`/`replaced` và ẩn điều khoản `repealed`, chỉ cảnh báo hết hiệu lực khi thực sự có bản hết hiệu lực khớp truy vấn, vẫn giữ `suspended` có nhãn rõ); gộp theo văn bản, phân trang tất định ổn định ngay cả khi có người duyệt văn bản mới song song; thẻ kết quả có nút **So sánh** và **Đề xuất báo hết hiệu lực**.
- **So sánh 2 văn bản & phiên bản**: 3 chế độ — so sánh hai phiên bản đã duyệt của cùng văn
  bản (gồm cả bản đã rút về lịch sử), so sánh văn bản gốc – sửa đổi/bổ sung hai chiều qua
  `node_amendments` (`GET /api/v1/nodes/{node_id}/diff`), và so sánh 2 văn bản cùng chủ đề;
  cung cấp diff xác định và tín hiệu quy phạm (số liệu, thời hạn, mức phạt, nghĩa vụ/cấm đoán),
  xem song song hoặc gộp dòng, mở tệp gốc theo trang (`GET /api/v1/compare/nodes/{node_id}/original`),
  xuất báo cáo Markdown và tóm tắt AI tùy chọn có kiểm tra căn cứ (`POST /api/v1/compare/summarize`).
- **Rà soát mâu thuẫn và thứ bậc hiệu lực** cho phép chọn trực tiếp 2–20 văn bản, tìm nhanh theo chủ đề hoặc quét một danh mục được phép. Nếu danh mục vượt 20 văn bản, thu hẹp danh sách trước khi quét. Kết quả gồm các điểm có thể trái ngược, chồng chéo, ngoại lệ và quan hệ sửa đổi đã ghi nhận. Chuyên viên thẩm định đánh giá thứ bậc và đề xuất trước khi thay đổi hiệu lực.
- **Tổng hợp & Báo cáo** có ba chế độ nguồn **Kết hợp**, **Kho hệ thống** và **Tệp máy tính**. Có thể lọc thuần theo danh mục, loại văn bản hoặc ngày ban hành. Giao diện yêu cầu tối đa 100 kết quả tìm nguồn. Mỗi lượt tổng hợp dùng 1–20 nguồn. Chọn **Trích xuất nhanh** hoặc **AI cục bộ**, kiểm tra phạm vi số liệu, đơn vị và trích dẫn trước khi dùng. Xem [hướng dẫn thao tác](docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md#tổng-hợp--báo-cáo).
- **Admin Portal**: [Quản lý văn bản](docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md#quản-lý-văn-bản)
  hỗ trợ tìm/lọc, chi tiết, lịch sử phiên bản, sửa OCR, tạm ngừng và xóa mềm theo quyền.
  Cổng quản trị còn có tài liệu & duyệt nguồn (31 loại văn bản chuẩn Việt Nam gồm đủ nhóm quy phạm và hành chính/Đảng như Hiến pháp, Lệnh, Nghị quyết liên tịch, Công điện, Kết luận, Quy định, Quy chế, Chương trình, Đề án, Kế hoạch, Báo cáo, Tờ trình, Thông báo, Hướng dẫn, Biên bản; hỗ trợ đồng bộ danh mục qua `scripts/sync_vietnam_categories.py`, phân trang **Tải thêm bản nháp** với tổng đếm `X-Total-Count` và **Xác nhận xử lý tất cả tác vụ mở** 2 bước có cảnh báo trang OCR rỗng), **Danh mục** (tinh gọn theo 5 nhóm màu & bộ 38 icon Lucide đồng bộ toàn app, có công tắc *Ẩn danh mục trống* / *Ưu tiên danh mục có văn bản* mặc định tắt, nút khi rê chuột hoặc dùng bàn phím và menu `⋯` trên màn hình hẹp hoặc cảm ứng),
  tài khoản RBAC/ABAC, **Hiệu lực văn bản** (thanh bên hiển thị cho `REVIEWER` để đánh dấu hoặc thu hồi hết hiệu lực toàn bộ không giới hạn ngày kết thúc, lọc văn bản nhanh và duyệt hàng đợi **Đề xuất báo hết hiệu lực** từ người dùng), **Thẩm định mâu thuẫn** (hiển thị trong Admin Portal cho `REVIEWER` —
  Kiểm duyệt viên; endpoint hậu kiểm của backend cũng nhận `CURATOR`/`REVIEWER` qua
  `require_document_reviewer` — để xác nhận/bỏ qua và tạo đề xuất sửa đổi luôn ở trạng thái
  `draft` trước khi qua quy trình **Hiệu lực văn bản**), **Từ điển khái niệm** (`REVIEWER` đề xuất & duyệt cặp viết tắt/đồng nghĩa tách bạch người tạo và người duyệt), **Thứ bậc văn bản** (SYS_ADMIN quản lý
  `legal_authority_rules`), **Mô hình AI & Kiểm toán** (hồ sơ Local/LAN, định tuyến theo giai đoạn,
  kiểm tra kết nối, Embedding, nhật ký kiểm toán chuỗi băm tự làm mới).
- **Nạp tài liệu, phân tách đa cấu trúc & bảo vệ PDF**: PDF, Word (`.docx`, `.doc`) và TXT; hỗ trợ parser hai chế độ (`Điều/Khoản/Điểm` cho văn bản quy phạm và đề mục `Phần/I./1./1.1.` kèm tách mềm cho báo cáo, kế hoạch, công văn, thông báo). Word/TXT được vẽ thành một PDF có
  lớp chữ (cùng nội dung, cùng kết quả mỗi lần) để dùng chung một đường trích dẫn; tệp gốc
  được lưu cùng mã băm riêng (`document_versions.source_format`, `source_file_sha256`). PDF
  khi nạp được quét chỉ đọc để chặn thành phần thực thi/chủ động (`/JavaScript`, `/JS`, `/Launch`,
  `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, hành động `/OpenAction`/`/AA` nguy hiểm)
  mà không sửa byte gốc (bảo toàn `SHA-256`, chữ ký số và lớp chữ OCR `Tr=3`); mọi endpoint trả
  PDF đều gắn `Content-Security-Policy` cấm script. PDF scan cần OCR (Tesseract). Nạp hàng loạt
  theo cây thư mục: `scripts/import_official_corpus.py` (xem [`test-data/README.md`](test-data/README.md);
  đã tương thích đầy đủ schema `0019+`, đã bỏ cờ `--no-remote` cũ).
- **AI (chỉ Local / LAN)**: hệ thống chạy duy nhất ở chế độ `LOCAL` (Ollama, vLLM, llama.cpp hoặc endpoint tương thích OpenAI `/v1` trên loopback hoặc IP LAN được phép qua `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`, kèm biến tùy chọn `EVIDENCE_LOCAL_AI_TOKEN` nếu máy chủ LAN yêu cầu Bearer token), định tuyến theo giai đoạn (`answer`, `summarize`, `report`, `expand`, `relation`, `label`, `embedding`, `rerank`, `ocr`; riêng `report` hỗ trợ giới hạn tới **8.192 token đầu ra** và **timeout tối đa 120 giây** theo migration `0031`, khi chưa phân công riêng sẽ dùng chung route của `summarize` nhưng vẫn áp dụng chính sách giới hạn riêng của `report` và ghi nhận log `stage='report'`). Đã loại bỏ hoàn toàn AI API đám mây và kho khóa API. Stage `ocr` chỉ dùng hồ sơ Ollama vision cục bộ (loopback) và worker mặc định tắt. Trong hỏi đáp, model chỉ chọn tối đa 3 căn cứ trong số căn cứ đã kiểm nguồn; ở "Diễn giải AI" (`summarize`), mỗi ý được kiểm bằng mã trên căn cứ đính kèm; model không bao giờ sinh trích dẫn nguyên văn. Source đã kiểm chứng tổ hợp `qwen3.5:4b` (GGUF `Q4_K_M`) + `qwen3-reranker:0.6b` (qua `scripts/local_reranker_server.py --ollama-url`) + `qwen3-embedding:0.6b` (1.024 chiều); model thực tế vẫn do Registry cấu hình. Model lỗi/chậm thì hệ thống vẫn trả căn cứ gốc. Mô hình đề xuất và cấu hình máy: [`docs/ai-model-recommendations.md`](docs/ai-model-recommendations.md).
- **Tách văn bản hết hiệu lực & quan hệ hiệu lực cấp Điều/Khoản/Điểm**: mặc định toàn app (Hỏi đáp, Tìm kiếm, Diễn giải AI, So sánh/Duyệt kho/Gợi ý liên quan, Rà soát mâu thuẫn và Tổng hợp & Báo cáo) tách các văn bản hết hiệu lực toàn bộ (`repealed` / `replaced`) và ẩn từng điều khoản `repealed` trong văn bản hết hiệu lực một phần, đồng thời giữ văn bản **Tạm ngưng hiệu lực** (`suspended`) có nhãn rõ và xếp sau văn bản còn hiệu lực; người dùng có thể tích **Bao gồm văn bản đã hết hiệu lực** khi cần hoặc gửi **Đề xuất báo hết hiệu lực** cho `REVIEWER`/`SYS_ADMIN` thẩm định (tăng tốc bởi các chỉ mục bán phần ở migration `0028`). Hỗ trợ đề xuất thay thế, sửa đổi, bổ sung và bãi bỏ;
  người có quyền duyệt xác nhận quan hệ và ngày áp dụng riêng của từng mục. Quan hệ thay thế có
  thể mang ngày hiệu lực lùi về trước; tra cứu theo thời điểm dùng ngày áp dụng đó. Cảnh báo
  *"hiệu lực chưa được xác minh"* chỉ hiển thị cho **11 loại văn bản quy phạm** (`Hiến pháp`, `Bộ luật`,
  `Luật`, `Pháp lệnh`, `Sắc lệnh`, `Lệnh`, `Nghị quyết liên tịch`, `Nghị định`, `Thông tư`, `Thông tư liên tịch`, `Quyết định`); các loại
  hành chính/Đảng, `Nghị quyết`, `Chỉ thị`, `Văn bản hợp nhất` không hiện cảnh báo chưa xác minh nhưng
  vẫn cảnh báo nếu bị đánh dấu đã bãi bỏ/thay thế/tạm ngưng.
- **Bảo mật truyền tải & 100% Web LAN (`ADR-012`)**: mọi bản triển khai mạng LAN bắt buộc HTTPS (TLS 1.2+) kèm HSTS và chặn truy cập HTTP (`426 HTTPS_REQUIRED`), hỗ trợ CA nội bộ tự tạo (`tools\Trust-LAN-CA.bat`) hoặc chứng chỉ PEM cơ quan; đã gỡ bỏ hoàn toàn vỏ desktop Windows Tauri (`src-tauri/`).
- **Phân cấp độ mật & phân quyền tra cứu**: 4 bậc độ mật (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) với hạn hiệu lực clearance, lọc *No Read Up* trên mọi kênh tìm kiếm/hỏi đáp/so sánh/rà soát mâu thuẫn/hiệu lực, PostgreSQL `ROW LEVEL SECURITY`, mã hóa tệp nguồn `AES-256-GCM` và ngưỡng `EVIDENCE_MAX_AI_CLASSIFICATION_RANK`.

## Kiểm thử

- `Kiem-tra-hoi-dap.bat` chạy kiểm thử cục bộ và kiểm tra tĩnh backend, không cần khởi động lại ứng dụng. Đọc số bài bỏ qua trước khi đánh giá kết quả PostgreSQL.
- `Kiem-tra-va-dong-goi-web.bat` kiểm tra TypeScript, ESLint và Vitest, dựng web ở thư mục riêng, chép tài nguyên trước rồi thay `index.html` cuối cùng. Giữ `previous-index.html` và các tài nguyên mà nó tham chiếu để có thể khôi phục. Nhật ký và bản dựng tạm trong `qa-local/` chỉ dùng trên máy thử.
- Dùng quy trình dưới đây khi có cơ sở dữ liệu kiểm thử riêng.

```powershell
$pw = (Get-Content 'E:\Programs\EvidenceRAG\secrets\postgres-dev.password' -Raw).Trim()
$env:EVIDENCE_TEST_DATABASE_URL = "postgresql://evidence_dev_admin:$pw@127.0.0.1:55432/postgres"
.\scripts\verify.ps1 -ProgramsRoot E:\Programs
```

`verify.ps1` chạy 13 bước gồm kiểm tra phụ thuộc, Ruff, mypy, pytest, chính sách đường dẫn, bất biến kiến trúc, cặp migration, OpenAPI, hai bộ dữ liệu thử và ba bước frontend. Các bài PostgreSQL dùng lược đồ tạm và phải chạy trên CI. Kiểm tra tải bằng `scripts/benchmark_search.py` và `scripts/load_test_baseline.py`. Hai kịch bản kiểm tra qua HTTP là `scripts/smoke_app_runtime.py` và `scripts/smoke_compare_and_conflicts.py`.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| `AGENTS.md` | Nguyên tắc vận hành và bất biến hệ thống ngắn gọn cho công cụ/lập trình viên |
| [Đối chiếu tìm kiếm, hỏi đáp và rerank CPU trên 100 câu](docs/kiem-thu-2026-12-28/toi-uu-truy-xuat/Bao-cao.md) | Đo trước và sau sửa, kèm kiểm tra trích dẫn và diễn giải AI |
| [Kiểm tra lại 100 câu và giao diện ngày 28/12](docs/kiem-thu-2026-12-28/kiem-tra-lai/Bao-cao.md) | AI cục bộ, căn cứ và hiển thị theo kích thước màn hình |
| [Kết quả QA ngày 14/12/2026](docs/KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md) | Bộ 15 câu, đối chứng PDF, bản web đã kiểm tra và giới hạn còn lại |
| `docs/TAI_LIEU_MO_TA_HE_THONG.md` | Mô tả hệ thống và vòng đời văn bản (bản tiếng Anh: [`docs/en/SYSTEM_DESCRIPTION.md`](docs/en/SYSTEM_DESCRIPTION.md)) |
| `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` | Hướng dẫn sử dụng và quản trị, gồm Quản lý văn bản (bản tiếng Anh: [`docs/en/USER_ADMIN_AND_AI_GUIDE.md`](docs/en/USER_ADMIN_AND_AI_GUIDE.md)) |
| `docs/search-v1-runbook.md` | Vận hành tìm kiếm và truy xuất chat (bản tiếng Anh: [`search-v1-runbook.en.md`](docs/search-v1-runbook.en.md)) |
| `docs/ai-model-recommendations.md` | Khuyến nghị model AI cục bộ / LAN (bản tiếng Anh: [`ai-model-recommendations.en.md`](docs/ai-model-recommendations.en.md)) |
| `docs/openapi.json` | Lược đồ hợp đồng OpenAPI chuẩn hóa của backend (`scripts/export_openapi.py --check`) |
| `deploy/lan-portable/README.txt`, `deploy/portable/README.txt`, `deploy/windows/README.md`, `deploy/r760-production/README.md` | Triển khai Windows LAN Portable, gói portable, ghi chú Windows và cụm sản xuất Dell R760 |
| `configs/` | Mẫu cấu hình AI, triển khai, policy |

## Cấu trúc thư mục

```text
backend/          FastAPI: xác thực, RBAC/RLS, TLS LAN, duyệt nguồn, tìm kiếm, pipeline, migrations
frontend/         React + TypeScript: User Portal và Admin Portal (100% web)
evaluation/       Corpus công khai, harness đánh giá tìm kiếm (case HƯ CẤU)
configs/          Mẫu cấu hình
deploy/           Hướng dẫn Windows, nguồn gói portable và LAN portable
tools/            Kiểm egress, hash, footprint
scripts/          verify, seed, khởi động stack, benchmark, smoke
docs/             Mô tả hệ thống, hướng dẫn sử dụng, runbook, khuyến nghị AI, OpenAPI; docs/en chứa bản dịch
```

## Nguyên tắc an toàn

1. Agent chỉ tham mưu, read-only; không có tool ghi hoặc phê duyệt nghiệp vụ.
2. ACL lọc trong SQL theo người dùng trước khi lấy ứng viên; trích dẫn và PDF được kiểm
   lại quyền và mã băm khi mở.
3. Trích dẫn lấy từ `text_original` đã duyệt; LLM không viết trích dẫn hay ID điều khoản.
4. Hệ thống chỉ chạy chế độ AI cục bộ/LAN (`AI_OPERATING_MODE=LOCAL`, loopback hoặc IP LAN được phép trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`, vùng dữ liệu `internal`/`restricted`); không hỗ trợ API AI bên ngoài và không gửi tài liệu ra Internet.
5. Tách biệt nhiệm vụ: `CURATOR` lập/gửi nháp; `REVIEWER` khác người mới được duyệt
   (`SELF_APPROVAL_DENIED`).
6. Bộ nhớ phiên không bao giờ là căn cứ; mặc định chỉ trong RAM.
7. Không dùng bộ câu hỏi Gold để chấm AI (ADR-010): AI chỉ hỗ trợ, cán bộ chuyên môn quyết định.

## Giấy phép & Tác giả
© 2026 Tuấn Anh. Phát hành theo giấy phép Apache License 2.0 (xem `LICENSE` và `NOTICE`).
