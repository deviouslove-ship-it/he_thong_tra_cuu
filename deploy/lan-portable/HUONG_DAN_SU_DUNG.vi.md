# Hệ thống tra cứu — Windows Web LAN Portable: Hướng dẫn sử dụng đầy đủ

**Ngôn ngữ / Language:** Tiếng Việt · English: `USER_GUIDE.en.md` (cùng thư mục)

Tài liệu này đi kèm bản **Windows Web LAN Portable** (phiên bản nguồn `1.8.5`, đối chiếu nguồn ngày 16/12/2026) và mô tả đúng hệ thống: khởi động, cấu hình IIS HTTPS `443`, đăng nhập, sử dụng USER và ADMIN, quản lý tài liệu, OCR, cấu hình mô hình AI nội bộ / LAN, sao lưu/phục hồi và xử lý lỗi. Tên nút theo giao diện tiếng Việt hiện tại. Chỉ thực hiện thao tác quản trị, thay model, phục hồi hoặc đổi cấu hình khi có quyền và sau khi hiểu ảnh hưởng tới hệ thống. Hệ thống chỉ hỗ trợ tra cứu: kết quả AI luôn cần chuyên viên kiểm tra, không thay thế văn bản gốc đã duyệt.

> Tài liệu này áp dụng cho cả **gói All-in-One Clean Portable** (`scripts/build-clean-portable.ps1` — khởi tạo DB sạch lần đầu với 31 danh mục và 4 tài khoản, kèm IIS HTTPS `443` SNI) và **gói LAN có dữ liệu sẵn** (`seed\`). Luôn đối chiếu `MANIFEST.json` của gói thực nhận để biết chế độ đóng gói, danh sách model và dung lượng thực tế.

## Mục lục

0. [Bản Portable này (đọc trước)](#0-bản-portable-này-đọc-trước)
1. [Đăng nhập và tra cứu](#1-đăng-nhập-và-tra-cứu)
2. [Nhập, OCR và duyệt nguồn](#2-nhập-ocr-và-duyệt-nguồn) · [Quản lý văn bản](#quản-lý-văn-bản)
3. [Danh mục, tài khoản và kiểm toán](#3-danh-mục-tài-khoản-và-kiểm-toán)
4. [Cấu hình mô hình AI nội bộ / LAN](#4-cấu-hình-mô-hình-ai-nội-bộ--lan)
5. [Phân công AI và embedding](#5-phân-công-ai-và-embedding)
6. [Model local cho Portable offline](#6-model-local-cho-portable-offline)
7. [Khởi động, dừng, sao lưu và phục hồi](#7-khởi-động-dừng-sao-lưu-và-phục-hồi)
8. [Xử lý lỗi](#8-xử-lý-lỗi)
## 0. Bản Portable này (đọc trước)

**Gói gồm gì.** Giao diện web, máy chủ FastAPI, PostgreSQL + pgvector (cơ sở dữ liệu, chỉ mục, vector), kho tài liệu gốc (tên tệp là SHA-256 của nội dung), Tesseract OCR (`vie`, `eng`, `osd`), Ollama và hai model AI cục bộ (`qwen3.5:4b` cho diễn giải/mở rộng/gán nhãn/quan hệ và OCR AI từng trang, `qwen3-embedding:0.6b` 1024 chiều cho tìm theo nghĩa). Chạy hoàn toàn offline; không cần cài Python, PostgreSQL, Ollama, Tesseract hay Node.js. Máy trạm chỉ cần trình duyệt.

**Yêu cầu máy chủ.** Windows 10 / Windows Server 2016 trở lên, x64, PowerShell 5.1. Cần đủ chỗ cho toàn bộ gói, database sau khôi phục và bản sao lưu; kiểm dung lượng thực trong `MANIFEST.json`. RAM và thời gian xử lý phải đo với model và tải sử dụng thực tế; mốc 8 GB của cấu hình cũ chưa được xác nhận cho bản nâng cấp `qwen3.5:4b`. Không cần quyền Administrator để chạy.

**Khởi động nhanh.**
1. Giải nén TOÀN BỘ gói ZIP (bằng Windows Explorer hoặc 7-Zip) vào một thư mục ngắn không dấu trên ổ bất kỳ (không chạy trong tệp nén).
2. Bấm đúp **Khoi_Dong_He_Thong.bat** (hoặc **Start-Server.bat**). Cửa sổ lần lượt kiểm tra thành phần, tạo/xác thực chứng chỉ HTTPS bắt buộc, khởi động PostgreSQL (`55433`), Ollama (`21434`, hỗ trợ cả `manifests` và `manifests-v2`) và máy chủ web HTTPS (`8800`), rồi in địa chỉ dạng `https://<IP LAN>:8800/`.
   - **Với gói Clean Portable (không có thư mục `seed\`):** lần đầu chạy `scripts\bootstrap_clean_portable.py` để áp đủ 31 migration, tạo sẵn 31 danh mục văn bản chuẩn Việt Nam, 4 tài khoản khởi tạo (`admin`, `curator`, `reviewer`, `chuyenvien` — mật khẩu ban đầu ghi tại `secrets\first-login.txt`, buộc đổi ở lần đăng nhập đầu), 3 hồ sơ Ollama cục bộ (`ollama-qwen35-4b`, `ollama-qwen35-4b-ocr`, `ollama-qwen3-embed-06b`), 8 định tuyến AI và chỉ mục HNSW `1024` chiều (ghi dấu hoàn tất tại `data\.clean-bootstrapped`).
   - **Với gói có sẵn `seed\`:** lần đầu mất thêm 1–3 phút để khôi phục cơ sở dữ liệu từ `seed\` và đối chiếu từng bảng; tài liệu, OCR, vector và chỉ mục giữ nguyên.
3. **Tùy chọn IIS HTTPS cổng 443 (Windows Server):** chạy **Tu_Dong_Cau_Hinh_IIS_DNS.bat** (Run as Administrator) để đăng ký tác vụ nền `EvidenceRAG_Server`, tạo chứng chỉ IIS Local CA (`secrets\tls\evidence-iis-ca.crt`) + chứng chỉ SAN máy chủ, cấu hình IIS Site `EvidenceRAG_System` trên **HTTPS cổng 443 (SNI)** mặc định `https://tonghop.p11.bca` (HTTP cổng 80 tự chuyển hướng `301` sang HTTPS) và giữ nguyên các vùng DNS / IIS site sẵn có trên máy chủ.
4. Gửi địa chỉ `https://tonghop.p11.bca` (qua IIS) hoặc `https://<IP LAN>:8800/` (trực tiếp) cho người dùng trong LAN. Để máy trạm không hiện cảnh báo chứng chỉ, cài một lần tệp CA công khai `secrets\tls\evidence-iis-ca.crt` (IIS) hoặc `secrets\tls\evidence-local-ca.crt` (cổng `8800`) vào **Trusted Root Certification Authorities**, hoặc chạy `tools\Trust-LAN-CA.bat` với quyền Administrator / đẩy qua GPO. Gói **không tự mở cổng tường lửa** (dùng `tools\Allow-LAN-Firewall.bat` nếu truy cập trực tiếp cổng `8800`).
5. Dừng bằng **Dung_He_Thong.bat** (hoặc **Stop-Server.bat**); chỉ dừng các tiến trình chạy từ thư mục này, không ảnh hưởng PostgreSQL/Ollama/Python/IIS khác trên máy.

**Các thư mục.** `app\` (web và backend), `runtime\` (Python, PostgreSQL, Ollama, Tesseract), `models\ollama\` (model AI), `iis_site\` (ASP.NET 4.x Reverse Proxy `EvidenceReverseProxy.dll` + `web.config`, nếu đóng gói IIS), `data\documents\` (tài liệu gốc), `data\postgres\` (cơ sở dữ liệu, tạo ở lần chạy đầu), `seed\` (chỉ có ở gói kèm dữ liệu mẫu), `config\evidence.env` (cấu hình, mục 7.6), `secrets\` (mật khẩu DB, khóa riêng TLS và tệp `first-login.txt`; không chia sẻ), `logs\`, `backups\`, `tools\`.

**Tài khoản trong gói và quyền theo danh mục (ABAC).**
- **Gói Clean Portable (`bootstrap_clean_portable.py`):** khởi tạo 4 tài khoản `admin` (`SYS_ADMIN`, `AUDITOR`), `curator` (`CURATOR`, `USER`), `reviewer` (`REVIEWER`, `USER`) và `chuyenvien` (`USER`) kèm 31 danh mục chuẩn Việt Nam; mật khẩu ban đầu lưu ở `secrets\first-login.txt` và bắt buộc đổi ở lần đăng nhập đầu tiên.
- **Gói có dữ liệu mẫu (`seed\`):** chứa 5 tài khoản demo (thông tin đăng nhập nằm trong `Acount_Demo.md` nếu đi kèm gói thử nghiệm; đổi ngay trước khi vận hành thật):

| Tài khoản | Vai trò | Quyền trên danh mục |
|---|---|---|
| `chuyenvien` | USER (hỏi đáp, tìm kiếm) | Tra cứu cả 9 danh mục |
| `curator` | CURATOR + USER (nạp, sửa bản nháp, OCR, gửi duyệt; Hỏi đáp, Tìm kiếm) | Tra cứu cả 9 danh mục |
| `reviewer` | REVIEWER + USER (duyệt, xác nhận hiệu lực; Hỏi đáp, Tìm kiếm) | Tra cứu cả 9 danh mục và quyền xác nhận hiệu lực (`can_review`) trên cả 9 danh mục |
| `admin` | SYS_ADMIN + AUDITOR | Quản trị hệ thống và kiểm toán; không có vai trò USER và không được cấp danh mục nên không tự có quyền đọc nội dung văn bản |
| `ocr_tester` | USER (tài khoản thử OCR) | Tra cứu cả 9 danh mục |

Chín danh mục: Luật, Nghị định, Thông tư, Thông tư liên tịch, Quyết định, Chỉ thị, Các loại văn bản khác, Tài liệu thử chưa duyệt (PUBLIC_PDF_TEST), Thử nghiệm OCR (THU_NGHIEM_OCR). Hai danh mục cuối là dữ liệu thử, chưa xác minh nghiệp vụ. Người duyệt không được duyệt bản nháp do chính mình chuẩn bị. Tài khoản có hai vai trò (`curator`, `reviewer`) mở được cả trang người dùng (Hỏi đáp, Tìm kiếm, mở tài liệu gốc) và Admin Portal; quyền nhìn thấy tài liệu luôn do danh mục được cấp (ABAC) quyết định, vai trò quản trị không tự cấp quyền đọc. Quyền có thể sửa trong Admin Portal → Tài khoản & Phân quyền. Phiên đăng nhập cũ không được mang theo trong gói.

**Dữ liệu trong gói.** 105 văn bản, 7.447 đoạn có vector (qwen3-embedding:0.6b, 1024 chiều), 1.566 trang nguồn, 191 tệp tài liệu gốc. Không dùng bộ câu hỏi Gold để chấm điểm AI (ADR-010); AI chỉ hỗ trợ và cán bộ chuyên môn quyết định. Không dùng gói này làm căn cứ khẳng định độ chính xác hay mức sẵn sàng triển khai.

**OCR trong gói.** Tesseract đi kèm trong `runtime\tesseract` được backend dùng tự động (ngôn ngữ `vie+eng`); không cần cài hay cấu hình đường dẫn. Thời gian chờ mỗi trang và mỗi PDF chỉnh bằng `EVIDENCE_OCR_PAGE_TIMEOUT_SECONDS`, `EVIDENCE_PDF_TIMEOUT_SECONDS` trong `config\evidence.env`. Quy trình duyệt trang OCR ở mục 2.

**Chế độ AI.** Hệ thống chỉ chạy `LOCAL`: mọi xử lý AI thực hiện trên máy chủ bằng Ollama đi kèm (hoặc máy chủ AI trong LAN được khai báo), không gửi dữ liệu ra Internet.
## 1. Đăng nhập và tra cứu

**Điều hướng.** Tab trình duyệt và thanh bên hiển thị **Hệ thống tra cứu**. Các mục hiện theo vai trò của tài khoản. Trên màn hình hẹp, mở menu điều hướng rồi chọn trang. Có thể đóng bằng **Đóng menu** hoặc phím Esc. Thao tác này giữ nguyên lựa chọn thu gọn thanh bên trên máy tính.

**Soạn câu hỏi.** Nhập ở cuối khung **Hỏi đáp**. Dùng **Chọn danh mục** để thu hẹp phạm vi rồi bấm **Xong**. Màn hình hẹp có hai thẻ **Hỏi đáp** và **Kết quả**. Sau khi tra cứu, **Câu hỏi mới** bỏ chọn kết quả và xóa phần chữ đã gửi. Nếu đang gõ nội dung khác, hệ thống giữ bản nháp và bộ lọc. Bấm câu hỏi trong lịch sử để xem lại.

1. Mở địa chỉ do người vận hành cung cấp trên trình duyệt, chọn **Đăng nhập**, nhập tài khoản và mật khẩu được cấp. Nếu được yêu cầu, dùng **Đổi mật khẩu** trước khi tiếp tục. Không dùng chung tài khoản.
2. Tại **Hỏi đáp có căn cứ**, nhập câu hỏi rõ nội dung, số hiệu và Điều nếu biết; gửi câu hỏi. Mặc định hệ thống tách các văn bản đã **Hết hiệu lực** (`repealed`) hoặc **Bị thay thế** (`replaced`) và ẩn điều khoản bãi bỏ, đồng thời vẫn giữ văn bản **Tạm ngưng hiệu lực** (gắn nhãn rõ và xếp sau); tích **Bao gồm văn bản đã hết hiệu lực** ở thanh phạm vi nếu cần tra cứu cả văn bản đã hết hiệu lực. Trên thẻ văn bản có nút **Đề xuất báo hết hiệu lực** để người dùng gửi báo cáo cho `REVIEWER`/`SYS_ADMIN` thẩm định. Có thể dừng hoặc thử lại lượt đang xử lý. Đọc câu trả lời và từng thẻ văn bản, nhãn Điều/Khoản, trích đoạn và hiệu lực. “Chưa tìm thấy” nghĩa là không tìm thấy căn cứ phù hợp trong phạm vi và kho hiện tại, không chứng minh quy định không tồn tại.
3. Chọn **Xem tất cả kết quả tìm kiếm** để chuyển câu hỏi sang **Tìm kiếm văn bản** hoặc nhập trực tiếp nội dung, số hiệu hay ngày. Chọn **Tìm theo nghĩa (toàn diện)**, **Tìm đủ các từ** hoặc **Tìm chính xác cụm từ**. Ở chế độ theo nghĩa, có thể bật **Mở rộng thêm khái niệm bằng AI (chậm hơn)**. Trong **Bộ lọc tra cứu**, chọn **Danh mục**, **Loại văn bản**, **Độ mật**, **Ban hành từ ngày**, **Ban hành đến ngày**, **Hiệu lực tại ngày**, **Phạm vi thời gian** và **Bao gồm văn bản đã hết hiệu lực** nếu cần. Bấm **Tìm kiếm**. Khi có kết quả, dùng **Trạng thái hiệu lực** và **Trạng thái xác minh** để lọc tiếp. Mỗi lần đổi hai bộ lọc này, danh sách trở về trang đầu. Lượt tìm mới đặt lại cả hai.
4. Tại **Hỏi đáp có căn cứ**, **Tổng quan AI** tự động chạy song song mặc định ở khung trái (tắt/bật bằng công tắc **Tự động tổng quan AI**, tự động tắt khi vượt ngưỡng độ mật AI); ở kết quả tìm kiếm hoặc khi tắt chế độ tự động, chọn **Diễn giải AI** để tổng hợp từ những căn cứ phù hợp. Đọc phần thiếu căn cứ, cảnh báo và các nguồn đối chiếu; dùng **Diễn giải tiếp** nếu có. Các ý được kiểm tự động vẫn cần đối chiếu lại với văn bản gốc trước khi sử dụng.
5. Chọn **Mở văn bản gốc** trên thẻ căn cứ. PDF mở riêng tại trang nguồn; Word/TXT tải đúng tệp gốc. Nếu bị từ chối, không có nghĩa tệp bị xóa: phiên, quyền, trạng thái nguồn hoặc kiểm tra toàn vẹn có thể không đạt.
**Đọc căn cứ.** “Trích đoạn liên quan” chỉ giúp tìm thêm thông tin. Với trích đoạn trực tiếp, kiểm tra chủ thể và phạm vi áp dụng ngay trong câu hoặc điều khoản chứa số liệu. Hiệu lực và mức độ liên quan là hai thông tin riêng. Nếu chưa có xác minh, hãy xem tình trạng hiệu lực trước khi sử dụng.

### Tổng hợp & Báo cáo

1. Mở **Tổng hợp & Báo cáo**. Chọn **Kho hệ thống**, **Tệp máy tính** hoặc **Kết hợp**. Một lượt dùng từ 1 đến 20 nguồn, tính cả tệp tạm.
2. Trong **Kho hệ thống**, bấm **Tìm nguồn phù hợp**. Có hai cách tìm.

   - Để trống câu hỏi và chọn ít nhất một danh mục, loại văn bản, **Ban hành từ ngày** hoặc **Ban hành đến ngày**. Chỉ đặt **Hiệu lực tại ngày** hay bật **Bao gồm văn bản đã hết hiệu lực** chưa đủ để tìm khi ô yêu cầu trống.
   - Nhập từ 2 ký tự để tìm bằng câu hỏi. Nêu chỉ tiêu, địa phương và kỳ số liệu. Nếu tên viết tắt trùng nhiều đơn vị, hãy dùng tên đầy đủ. Ngày ban hành có thể khác kỳ báo cáo.

3. Kiểm tra các ô đã tích. Giao diện yêu cầu tối đa 100 kết quả tìm nguồn. Nếu số tài liệu vượt chỗ còn lại hoặc chưa đủ căn cứ để tự chọn, hãy thu hẹp bộ lọc hoặc chọn tay. Ví dụ, khi lọc được 27 báo cáo, chỉ chọn những báo cáo cần cho phép tính.
4. Với **Tệp máy tính** hoặc **Kết hợp**, có thể thêm PDF, DOCX, DOC, TXT, XLSX hoặc CSV. Giới hạn là 25 MiB mỗi tệp và 64 MiB cho cả yêu cầu tải lên, kể cả phần đóng gói. Tệp tạm nằm trong RAM theo tài khoản, thời hạn mặc định 60 phút. Đăng xuất sẽ xóa tệp tạm và lịch sử báo cáo của tài khoản trên tiến trình phục vụ. Lưu kết quả cần giữ trước khi đăng xuất.
5. Nhập yêu cầu từ 3 đến 1.500 ký tự để chạy báo cáo. Chọn **Trích xuất nhanh** để xử lý không dùng AI hoặc **AI cục bộ** để có thêm tùy chọn **Đề xuất phương án (AI tham khảo)**. Kiểm tra số nguồn và thời gian dự kiến, bấm **Bắt đầu tổng hợp**. Có thể bấm **Dừng** trong khi chạy. Thời gian thực tế phụ thuộc máy và nguồn.
6. Đọc **Trả lời nhanh**, đối chiếu công thức, phạm vi, kỳ và đơn vị. Thiếu một kỳ hoặc gặp số xấp xỉ có thể khiến hệ thống chưa kết luận được mức chênh lệch. **Khớp nội dung nguồn** là kết quả kiểm tra tự động. Bấm trích dẫn để xem đoạn nguồn. Với nguồn hệ thống có liên kết, chọn **Mở PDF gốc** hoặc **Tải tệp gốc**. Với tệp tạm, đối chiếu bản trên máy. Dùng **Sao chép báo cáo** để lấy Markdown.

### Đọc riêng một trang PDF trong Hỏi đáp

Sau khi tra cứu và chọn một lượt có văn bản nguồn, nhập “Cho tôi nội dung text trang 17 của văn bản này”, hoặc nêu rõ tên/số hiệu văn bản. Nếu có nhiều văn bản, chọn đúng tài liệu được hỏi. “Trang 17” là trang thứ 17 trong PDF; nếu hỏi “trang in 17”, giao diện yêu cầu xác nhận số trang PDF tương ứng.

Hệ thống trả nguyên chữ đã trích xuất/duyệt của đúng trang khi có, không cần gọi model. Khi thiếu chữ hoặc khi yêu cầu “Đọc lại từ ảnh trang 17 của văn bản này”, chỉ ảnh trang được chọn được gửi tới OCR AI cục bộ. Khung kết quả ghi rõ **AI đọc từ ảnh — chưa đối chiếu thủ công**, giữ cảnh báo và phần không đọc rõ. Dùng **Sao chép nội dung trang**, **Mở trang gốc** để đối chiếu hoặc **Hủy đọc trang** khi đang chờ; **Dừng**, xóa dữ liệu tạm và đăng xuất cũng hủy tác vụ đang theo dõi. Kết quả AI có TTL một giờ, không sửa bản nguồn, không tự tạo vector và không trở thành trích dẫn đã xác minh. Thao tác chỉnh kho phải đi qua đề xuất quản trị và quy trình duyệt riêng.

### So sánh văn bản (trên source mới)

1. Mở tab **So sánh văn bản** hoặc bấm **So sánh** trên thẻ kết quả tìm kiếm / **So sánh chi tiết 2 văn bản này** từ kết quả rà soát mâu thuẫn.
2. Chọn **So sánh phiên bản**, **So sánh gốc – sửa đổi/bổ sung** hoặc **So sánh 2 văn bản cùng chủ đề**. Trong trình chọn, lọc theo danh mục, loại văn bản hoặc từ khóa. Bật **Bao gồm văn bản đã hết hiệu lực** nếu cần tìm cả trong gợi ý của Vế B. Dùng **Tải thêm** để xem tiếp. Chọn hai phiên bản hoặc hai văn bản phù hợp, đặt **Hiệu lực tại ngày** nếu cần rồi bấm **So sánh**.
3. Lọc theo **Chỉ xem điểm thay đổi** / **Mức tác động**, chuyển chế độ xem **Song song (2 cột)** hoặc **Gộp dòng (Inline)**, bấm **Mở gốc vế A** / **Mở gốc vế B** để đối chiếu tệp gốc, hoặc xuất báo cáo Markdown. Nút **Tóm tắt bằng AI** là tùy chọn tham khảo; ý thiếu căn cứ được gắn nhãn **Cần thẩm định**.

### Rà soát mâu thuẫn (trên source mới)

1. Mở tab **Rà soát mâu thuẫn**, chọn phạm vi **Chọn trực tiếp 2–20 văn bản**, **Tìm nhanh theo chủ đề** hoặc **Quét theo 1 danh mục** được cấp quyền; có thể lọc theo loại văn bản, nhóm nội dung, **Hiệu lực tại ngày**, hoặc bật bao gồm văn bản hết hiệu lực.
2. Tùy chọn **Bổ sung phân tích AI** mặc định tắt; khi bật, lượt quét chạy nền qua model AI nội bộ. Hệ thống tự lọc các đoạn khuôn mẫu thể thức. Đề xuất sửa đổi ở dạng nháp vẫn phải qua thẩm định.
3. Theo dõi hoặc **Hủy lượt quét**, lọc phát hiện (*Trái ngược tiềm ẩn*, *Chồng chéo*, *Ngoại lệ / chi tiết hóa*, *Đã có quan hệ sửa đổi*), xem trích dẫn gốc và **Đánh giá thứ bậc hiệu lực tham khảo** (luôn là gợi ý tham khảo, cần chuyên viên thẩm định).

## 2. Nhập, OCR và duyệt nguồn

Các mục hiện theo quyền `CURATOR`/`REVIEWER` được cấp (riêng tab **Thẩm định mâu thuẫn** trong Admin Portal chỉ hiển thị với `REVIEWER`).

1. Vào Admin Portal → **Tài liệu & Duyệt nguồn**. Trong **Nhập văn bản nguồn** chọn tệp PDF, DOC, DOCX hoặc TXT; nhập tiêu đề, loại văn bản, số hiệu và đường dẫn chính thức HTTPS nếu có. Với nhiều tệp, kiểm từng thông tin trước khi tạo các nháp; hệ thống xử lý lần lượt, cho phép dừng và thử lại các tệp chưa thành công. Nếu kết quả không rõ sau mất kết nối, kiểm hàng đợi trước khi gửi lại.
2. Chọn **Tạo bản nháp**, rồi **Mở PDF & rà soát** để xem nội dung và tác vụ. Sửa/kiểm metadata, bản gốc, trang và cảnh báo. Nếu cần, bấm **Trích xuất lại PDF gốc** khi có quyền và OCR đã được cấu hình; không tự coi chữ OCR là đúng.
3. Với PDF scan, reviewer mở từng trang trong màn hình rà soát, so chữ OCR và các cảnh báo với ảnh trang rồi xác nhận. Không xác nhận trang không đọc được hoặc sai; cấu hình OCR và trích xuất lại, hoặc từ chối nháp theo tình huống. Chữ OCR đã duyệt vẫn cần đối chiếu ảnh khi dùng.
4. Biên tập viên chọn **Gửi duyệt**. Reviewer khác mở hàng đợi bản nháp (có nút **Tải thêm bản nháp** nếu vượt 50 bản chờ duyệt), xử lý từng tác vụ hoặc bấm **Xác nhận xử lý tất cả tác vụ mở**, chọn danh mục áp dụng (phân 5 nhóm có tìm nhanh) và nhập ghi chú thẩm định. Bấm **Phê duyệt & Phát hành** khi đủ điều kiện, hoặc **Từ chối**. Trùng byte bị chặn; cảnh báo nội dung trùng cần được xem xét.
5. Vào **Hiệu lực văn bản** để rà soát đề xuất hiệu lực, quan hệ, nhãn và hàng đợi **Đề xuất báo hết hiệu lực từ người dùng** khi có quyền (`REVIEWER` trong danh mục được giao); có thể đánh dấu trực tiếp văn bản hết hiệu lực toàn bộ (`repealed`/`replaced`, mở vô thời hạn) hoặc thu hồi tại đây và tại **Chi tiết văn bản**. Một đề xuất chưa được xác minh không phải kết luận về hiệu lực pháp lý.
6. Vào **Thẩm định mâu thuẫn** (trên giao diện Admin chỉ hiển thị cho vai trò **Thẩm định nguồn** / `REVIEWER`; backend `require_document_reviewer` cho phép `CURATOR` hoặc `REVIEWER`) để **Xác nhận** hoặc **Bỏ qua** phát hiện và có thể đánh dấu **Tạo đề xuất sửa đổi (bản nháp)**; bản ghi sinh ra luôn ở trạng thái **draft** và phải duyệt lại trong **Hiệu lực**.
7. Với **SYS_ADMIN**, vào **Thứ bậc văn bản** để xem 36 quy tắc chuẩn Việt Nam (có icon đồng bộ theo loại văn bản & ô lọc nhanh), thêm mới hoặc **Sửa** quy tắc thứ bậc hiệu lực theo loại văn bản và mẫu regex cơ quan ban hành (`authority_rank` nhỏ hơn có thẩm quyền cao hơn).

### Quản lý văn bản

1. Mở **Admin Portal → Quản lý văn bản**. Tìm theo số hiệu hoặc trích yếu, hoặc lọc theo loại,
   cơ quan ban hành, ngày, trạng thái xử lý, hiệu lực và trạng thái tra cứu. Bấm **Áp dụng bộ lọc**.
2. Chọn **Chi tiết** để xem metadata, danh mục và các phiên bản. Nếu có quyền đọc, mở tệp
   gốc, chuyển trang OCR, xem Điều/Khoản/Điểm và số mục đã có embedding trong chỉ mục
   đang dùng. Mở **Lịch sử xử lý** để xem thao tác gần đây.
3. CURATOR có quyền dùng **Sửa thông tin** (rồi **Lưu thông tin**), **Sửa chữ OCR** của trang scan (rồi **Lưu sửa OCR**), **Đọc lại trang này bằng OCR AI** (đọc từng trang bằng model Ollama vision cục bộ `qwen3.5:4b`, hiện khác biệt để đối chiếu rồi mới **Áp dụng đề xuất vào bản nháp**, không tự thay văn bản đã duyệt và vẫn cần REVIEWER khác xác nhận) hoặc **Xử lý lại từ tệp gốc** (rồi **Xác nhận xử lý lại**). Xử lý lại chạy bộ trích xuất/OCR đã cấu hình và đưa kết quả về nháp. Khi đã duyệt
   hoặc từ chối, thao tác tạo phiên bản nháp mới. Có thể **Thêm phiên bản từ tệp mới** để đính một PDF, Word hoặc TXT mới vào cùng văn bản, rồi chọn **Tạo phiên bản nháp**. Xác minh thông tin của tệp trước khi
   gửi duyệt.
4. Trong hồ sơ văn bản chọn **Gửi duyệt**, hoặc chọn nhiều bản nháp trong danh sách rồi **Gửi duyệt các bản đã chọn** (xác nhận bằng **Xác nhận gửi duyệt**). Kiểm tra kết quả từng bản. REVIEWER khác mở phiên bản đang chờ, chọn **Mở PDF và thẩm định**, xem tệp nguồn, xử lý tác vụ và xác nhận lại từng
   trang OCR có chỉnh sửa. Ghi lý do rồi chọn **Phê duyệt phiên bản** hoặc **Từ chối phiên bản**. Các danh mục đã gán được
   giữ lại. Reviewer cần quyền duyệt trên tất cả danh mục đã gán. Nếu có thông báo phiên
   bản thay đổi, tải lại chi tiết rồi tiếp tục. Bản đã duyệt trước đó tiếp tục được tra cứu
   trong khi bản sửa chờ duyệt, nếu văn bản đang hoạt động và người dùng có quyền.
5. SYS_ADMIN chọn một hoặc nhiều văn bản để **Tạm ngừng**, **Mở lại tra cứu**,
   **Xóa mềm** hoặc **Khôi phục văn bản**. Kiểm danh sách đã chọn, nhập lý do và xác
   nhận. Dùng bộ lọc **Đã xóa** để khôi phục văn bản xóa mềm. Văn bản từng bị tạm ngừng
   cần **Mở lại tra cứu** riêng. Bản đang chờ duyệt vẫn phải qua thẩm định trước khi phát hành.

Nếu bản sửa làm thay đổi căn cứ của quan hệ cấp Điều/Khoản/Điểm, rà soát lại ở mục
**Hiệu lực**. Khi hệ thống chưa ghép được đích theo đường dẫn pháp lý, quan hệ cần được
xác định đúng nút đích qua API rà soát trước khi phê duyệt. Giao diện hiện chưa có bộ chọn
nút đích. Quyền xem nội dung được cấp riêng cho từng phạm vi, kể cả với tài khoản quản trị.

**Đề xuất hiệu lực cấp Điều/Khoản (bản này).** Hệ thống chỉ *đề xuất*; người có quyền xác nhận hiệu lực quyết định.
- Mục có ghi "kể từ ngày D" riêng (ví dụ "Thay thế khoản 2 Điều 4 … kể từ ngày 01/01/2027") dùng đúng ngày D đó; không có thì mới dùng ngày hiệu lực của cả văn bản. Mục ghi nhiều ngày khác nhau để trống ngày, người duyệt phải nhập.
- "Điều 5 và Điều 6 thay thế Điều 3 và Điều 4" được tách thành một đề xuất cho mỗi Điều đích (nguồn giữ nguyên là nhóm "Điều 5 và Điều 6").
- "Thay thế một phần / một số điều của văn bản X" mà không nêu Điều cụ thể tạo đề xuất *thay thế* có đích để trống: không thể duyệt cho đến khi chọn nút đích (hệ thống trả lỗi `RELATION_TARGET_REQUIRED`).
- "Sửa đổi khoản 2 Điều 4 của văn bản X" hoặc "Bãi bỏ Điều 3 của văn bản X" được gắn đúng nút đích. Sau khi duyệt, Điều bị bãi bỏ hiện **đã hết hiệu lực** nên không xuất hiện trong kết quả tìm kiếm mặc định; khoản được sửa hiện **đã sửa đổi**.

**Đối chiếu ngày.** Trong hàng đợi duyệt, **Nhận diện tự động** là kết quả đọc từ nội dung. Trong chi tiết văn bản, **Hồ sơ** là ngày đã lưu. Khi máy chưa nhận diện được hoặc hai ngày khác nhau, đối chiếu bản gốc trước khi duyệt. Xử lý các tác vụ mở, chọn danh mục áp dụng và ghi chú thẩm định. Sau khi duyệt, tìm theo số hiệu trong **Quản lý văn bản** để kiểm tra trạng thái.

**Xóa mềm.** Chọn đúng hồ sơ, kiểm tra số mục đã chọn, bấm **Xóa mềm**, nhập lý do rồi xác nhận. Lọc **Trạng thái tra cứu** theo **Đã đưa vào thùng rác** để tìm lại. Tài khoản đủ quyền có thể chọn **Khôi phục văn bản**. Tệp gốc và lịch sử vẫn được giữ.

## 3. Danh mục, tài khoản và kiểm toán

**Trước khi lưu.** Kiểm tra tên tài khoản và danh sách thay đổi phía trên **Lưu tài khoản**. Chọn **Hủy chỉnh sửa** để bỏ thay đổi hoặc lưu rồi mở lại tài khoản để đối chiếu. Khi tắt **Truy cập tất cả danh mục**, danh sách cấp riêng vẫn có thể bao gồm toàn bộ danh mục hiện có. Kiểm toán viên không kiêm `SYS_ADMIN` mở trực tiếp **Nhật ký kiểm toán** trên thanh bên.

- **Danh mục**: SYS_ADMIN tạo/sửa/xóa mềm danh mục (mã, tên). Giao diện phân theo **5 nhóm màu & 38 icon Lucide đồng bộ toàn app**, nút Sửa/Xóa hiện khi hover/Tab (menu `⋯` trên thiết bị cảm ứng hoặc màn hình hẹp), kèm công tắc **Ẩn danh mục trống** và **Ưu tiên danh mục có văn bản** (mặc định tắt). Với gói có sẵn 9 danh mục gốc, có thể mở rộng đủ 31 danh mục chuẩn Việt Nam bằng `scripts/sync_vietnam_categories.py`. Xóa mềm danh mục ảnh hưởng quyền truy cập tương ứng.
- **Tài khoản & Phân quyền**: tạo hoặc sửa tài khoản, vai trò, trạng thái và danh mục được phép (xem mục "Quyền theo danh mục" ngay dưới); kiểm tra nhu cầu thực trước khi cấp. Vai trò quản trị không tự cấp quyền đọc mọi tài liệu. Tài khoản mới/đặt lại có thể phải đổi mật khẩu.
- **Quyền theo danh mục**: admin cấp quyền cho từng tài khoản trong **Tài khoản & Phân quyền**, ở hai ô **Danh mục được tra cứu** (mặc định tài khoản mới không bật **Truy cập tất cả danh mục** `all_categories = false`, chỉ tra cứu danh mục được gán trừ khi bật `all_categories = true` theo bậc độ mật) và **Danh mục được xác nhận hiệu lực (người duyệt)** (ô này chỉ hiện khi tài khoản có vai trò **Thẩm định nguồn** / `REVIEWER`), rồi bấm **Lưu tài khoản**. Tài khoản chưa được cấp danh mục nào thì không thấy văn bản nào. Khi khởi tạo, `chuyenvien` đã được sẵn quyền tra cứu các danh mục thử; `curator` và `reviewer` thấy danh sách trống cho đến khi admin cấp. Vai trò (RBAC) quyết định được làm gì, danh mục (ABAC) quyết định thấy văn bản nào; người dùng không thể tự duyệt bản do chính mình gửi duyệt. Riêng gói Portable này đã cấp sẵn cả 9 danh mục cho `chuyenvien`, `curator` và `reviewer` (và `reviewer` có thêm quyền xác nhận hiệu lực), xem mục 0.
- **Mô hình AI & Kiểm toán** → **Nhật ký Kiểm toán**: người có quyền xem hoạt động quản trị và kiểm tra chuỗi audit. Không đưa mật khẩu hay token vào ghi chú hoặc trao đổi thông thường.

## 4. Cấu hình mô hình AI nội bộ / LAN

Hệ thống chỉ vận hành chế độ `LOCAL` (cục bộ hoặc LAN đã khai báo); tính năng AI API ngoài và kho khóa API đã được loại bỏ.

Điều kiện: dịch vụ model đã chạy và model có sẵn; backend phải truy cập được địa chỉ đó. Với máy chủ LAN, endpoint cần nằm trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` với đường dẫn `/v1`. Endpoint `localhost`/`127.0.0.1` được hiểu từ **máy chủ backend**, không phải máy trạm.

1. Đăng nhập SYS_ADMIN, mở **Mô hình AI & Kiểm toán** → **1. Mô hình AI** → **Thêm mô hình AI** (**Cấu hình mô hình AI nội bộ**).
2. Nhập **Tên hồ sơ**; chọn **Runtime** Ollama, vLLM hoặc llama.cpp; nhập **Địa chỉ máy chủ** theo endpoint thực tế và **Model ID** đúng tên dịch vụ cung cấp. Giá trị tự điền là gợi ý, cần đối chiếu cổng và đường dẫn API (`/v1`).
3. Mở **Nâng cao** nếu cần chọn vai trò/khả năng, phiên bản, giới hạn hoặc số chiều; model embedding có vai trò riêng. Không tùy ý thay tham số nếu chưa biết ảnh hưởng.
4. Bấm **Kiểm tra kết nối** để thử mà chưa lưu, rồi **Kiểm tra & Lưu**. Đọc kết quả từng bước; lựa chọn **Vẫn lưu (chưa dùng được)** chỉ giữ cấu hình khi kiểm tra thất bại, không làm model sẵn sàng. Sau khi sửa dịch vụ, dùng **Kiểm tra** trên thẻ hồ sơ.
5. Vào **2. Phân công AI**, chọn model cho chức năng muốn dùng và bấm **Kiểm tra & Áp dụng**. Có thể xem **Nâng cao** để cấu hình dự phòng hoặc giới hạn gọi nội bộ.

LAN Portable đi kèm Ollama sử dụng cổng riêng và launcher có thể đồng bộ endpoint hồ sơ local với cổng gói. Nếu dự định dùng máy model LAN khác có bật `--api-key`, có thể đặt biến `EVIDENCE_LOCAL_AI_TOKEN` trong `config\evidence.env`.

## 5. Phân công AI và embedding

Để chỉnh giới hạn mà vẫn giữ mô hình, vào **2. Phân công AI**, tìm đúng tác vụ rồi mở **Nâng cao**. Ghi lại bốn trường, chỉnh giới hạn cần thiết và chọn **Lưu giới hạn**. Các ô tùy chọn để trống dùng mặc định máy chủ. Tải lại trang, mở đúng tác vụ và kiểm tra giá trị đã lưu. Nếu chỉ thử tạm thời, khôi phục các giá trị ban đầu.

| Việc cần đổi | Thao tác | Ảnh hưởng vector |
|---|---|---|
| Model cho **Diễn giải AI** / **Tổng hợp & Báo cáo** / **OCR AI** | Trong **2. Phân công AI**, chọn dòng Diễn giải AI (`summarize`), Tổng hợp & Báo cáo (`report` — hỗ trợ timeout tới 120 giây và 8.192 token trong **Nâng cao**; nếu chưa gán riêng sẽ hiển thị **Dùng chung Diễn giải AI** và vẫn áp dụng giới hạn riêng của `report`) hoặc chức năng `ocr` (chỉ dùng hồ sơ Ollama cục bộ có projector vision), kiểm tra và áp dụng | Không tự tạo lại vector/index. |
| Model tìm theo nghĩa | Tạo hồ sơ vai trò embedding; mở **Embedding (tìm theo nghĩa)** | Preflight và xác nhận tác vụ tạo/bổ sung vector, kiểm chỉ mục mới rồi chuyển; giữ chỉ mục cũ trong thời gian xây dựng và sau khi chuyển. |

Để đổi embedding: tại **Chọn / đổi model embedding**, chọn hồ sơ, quy mô lô và chỉ chọn **Tạo chỉ mục mới từ đầu** khi thực sự cần; bấm **Kiểm tra kết nối**. Xem số chiều, số nút cần tạo, ước tính và các kiểm tra. Nếu đạt, xác nhận tạo tác vụ. Theo dõi tiến độ, lỗi và dùng tạm dừng/tiếp tục/thử lại/hủy theo trạng thái. Worker phải bật; nếu thất bại, chỉ mục đang phục vụ được giữ. Các nút duyệt mới có thể cần **Kiểm tra và bổ sung vector còn thiếu**. Không xóa thủ công chỉ mục cũ để “sửa” lỗi.

**Bật OCR AI có chủ đích.** Worker mặc định tắt. Sau khi kiểm tra hồ sơ Ollama vision và phân công chức năng `ocr`, người vận hành đặt `EVIDENCE_OCR_AI_ENABLED=true` trong cấu hình máy chủ rồi khởi động lại. Với Portable, bỏ dấu `#` ở dòng tương ứng trong `config/evidence.env`. Khi tắt, chữ trang đã duyệt và Tesseract vẫn dùng được; yêu cầu đọc ảnh mới trả lỗi `OCR_AI_DISABLED`, không bị treo trong hàng đợi. Đổi cấu hình/model hoặc phiên bản prompt khiến đề xuất cũ không còn hợp lệ để áp dụng; tạo yêu cầu mới. Không cần tạo lại embedding khi chỉ đổi model sinh chữ/OCR.

## 6. Model local cho Portable offline

Trước khi chuyển, kiểm `MANIFEST.json` của **gói thực tế**: gói LAN theo source đặt Ollama tại `runtime/ollama` và kho model tại `models/ollama`; launcher đặt `OLLAMA_MODELS` trỏ đến kho này và kiểm model có trong manifest phát hành. Không phải mọi gói Portable đều bao gồm Ollama hay cùng cấu trúc.

1. Trên một máy có Internet và được phép, chuẩn bị đúng model, phiên bản và runtime tương thích trong kho Ollama; kiểm tên model và giấy phép. Chuyển bằng thiết bị lưu trữ được phép. Model Ollama gồm manifest và các blob nội dung; chỉ chép một tệp GGUF hoặc một thư mục tên model không đủ để Ollama nhận diện.
2. Trên máy offline, sao lưu gói/kho model, dừng bằng **Stop-Server.bat**. Chuyển đủ manifest và blob tương ứng vào kho `models/ollama` của gói, giữ cấu trúc thư mục và không ghi đè blob/manifest đang dùng nếu chưa kiểm tra. Không chép database, secrets hoặc dữ liệu máy nguồn kèm model.
3. Khởi động lại, xác nhận dịch vụ của gói nhận diện đúng Model ID, sau đó thêm hồ sơ theo mục 4 và **Kiểm tra kết nối**. Nếu model là embedding, tiếp tục preflight và xác nhận tác vụ riêng ở mục 5; model diễn giải chỉ cần phân công chức năng.

**Giới hạn:** source launcher xác minh các model được liệt kê trong manifest phát hành; model được thêm thủ công không tự trở thành một thành phần được manifest/checksum phát hành chứng thực. Quy trình chép thêm model sau phát hành chưa có bằng chứng kiểm thử riêng trong tài liệu dự án. Nếu yêu cầu xác minh toàn vẹn phát hành hoặc model không được nhận, dùng quy trình phát hành do người vận hành quản lý và kiểm chứng lại gói; không tự sửa checksum để che lỗi. Việc thêm model không đòi hỏi tạo lại vector trừ khi chọn model đó cho embedding.

## 7. Khởi động, dừng, sao lưu và phục hồi

**7.1 Khởi động.** Bấm đúp **Start-Server.bat**, chờ đến khi cửa sổ in địa chỉ truy cập HTTPS bắt buộc (mọi địa chỉ IP LAN của máy chủ được liệt kê, ví dụ `https://192.168.1.15:8800/`). Chạy lại khi máy chủ đang chạy không tạo tiến trình thứ hai. Gói tự bỏ dấu "blocked" của Windows nếu tải qua Internet/email. Nếu có lỗi, cửa sổ nêu thành phần lỗi; chi tiết ở `logs\launcher.log`. Gói chỉ dùng thành phần trong thư mục của nó và bỏ qua biến môi trường Python/PostgreSQL/Ollama/Tesseract/proxy của máy.

**7.2 Dừng.** Bấm đúp **Stop-Server.bat** và chờ hoàn tất (PostgreSQL dừng bằng `pg_ctl stop -m fast`). Dừng bằng Stop-Server.bat trước khi tắt máy hoặc chép thư mục. Không xóa thư mục `data\` hoặc chép đè `data\postgres` khi đang chạy.

**7.3 Trạng thái và kiểm tra gói.** `tools\Status.bat` hiện tiến trình, cổng, số tài liệu/vector. `tools\Verify-Package.bat` đối chiếu SHA-256 của runtime, model, ứng dụng và tài liệu gốc với `checksums.sha256` (mất vài phút). `MANIFEST.json` liệt kê phiên bản và thành phần.

**7.4 Cho máy khác truy cập (IIS HTTPS 443, tường lửa & tin cậy CA).**
- **Qua IIS HTTPS cổng 443 (SNI, khuyến nghị trên Windows Server):** chạy `Tu_Dong_Cau_Hinh_IIS_DNS.bat` (Run as Administrator) để gắn tên miền nội bộ mặc định `https://tonghop.p11.bca` (HTTP `80` tự chuyển `301` sang HTTPS `443`, dùng `EvidenceReverseProxy.dll` chuyển tiếp vào `https://127.0.0.1:8800`, không cần ARR/URL Rewrite và giữ nguyên các IIS site sẵn có). Chi tiết kiểm tra xem `logs\iis-setup.log`.
- **Truy cập trực tiếp cổng 8800:** gói không tự đổi Windows Firewall. Chạy `tools\Allow-LAN-Firewall.bat` với quyền Administrator (một lần) để mở cổng web HTTPS (mặc định `8800`) cho mạng con Private/Domain; gỡ bằng `tools\Allow-LAN-Firewall.bat remove`.
- PostgreSQL (`55433`) và Ollama (`21434`) chỉ nghe `127.0.0.1`, không mở ra LAN. Kết nối **bắt buộc HTTPS (TLS 1.2+)** kèm HSTS; không hỗ trợ HTTP không mã hóa. Để trình duyệt trên máy trạm tin cậy không báo cảnh báo, cài tệp công khai `secrets\tls\evidence-iis-ca.crt` (khi vào qua IIS `443`) hoặc `secrets\tls\evidence-local-ca.crt` (khi vào trực tiếp `:8800`), hoặc chạy `tools\Trust-LAN-CA.bat` / triển khai qua GPO (script tự cài cả 2 CA nếu có).

**7.5 Sao lưu và phục hồi.**
- **Backup-Data.bat** [thư mục đích]: sao lưu nhất quán cơ sở dữ liệu (gồm vector, quyền, nhật ký) và toàn bộ kho tài liệu gốc kèm SHA-256 từng tệp; chạy được khi máy chủ đang chạy. Mặc định ghi vào `backups\backup-<ngày-giờ>\`. Hãy chép bản sao sang ổ khác và bảo vệ quyền truy cập, vì bản sao chứa dữ liệu và phân quyền.
- **Restore-Data.bat** [thư mục sao lưu]: kiểm toàn vẹn, hiện nội dung, yêu cầu gõ `KHOI PHUC`, sao lưu dữ liệu hiện tại vào `backups\pre-restore-*`, dựng cơ sở dữ liệu mới, đối chiếu từng bảng rồi mới chuyển. Dữ liệu cũ giữ ở `data\postgres.before-restore-*` (xóa tay khi chắc chắn). Kho tài liệu chỉ được bổ sung, không xóa tệp. Sau khi phục hồi, kiểm lại tài khoản, quyền, tài liệu và tìm kiếm.

**7.6 Cấu hình (`config\evidence.env`).** Địa chỉ nghe (`EVIDENCE_LISTEN_HOST`), cổng web HTTPS/PostgreSQL/Ollama (`EVIDENCE_HTTPS_PORT`, `EVIDENCE_PG_PORT`, `EVIDENCE_OLLAMA_PORT`), chứng chỉ TLS riêng tùy chọn thay CA nội bộ (`EVIDENCE_TLS_CERTFILE`, `EVIDENCE_TLS_KEYFILE`), danh sách endpoint LAN (`EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`), token tùy chọn (`EVIDENCE_LOCAL_AI_TOKEN`), giới hạn tải lên và thời gian chờ. Sửa xong chạy Stop-Server.bat rồi Start-Server.bat. Đổi cổng nếu bị chương trình khác chiếm (thông báo lỗi nêu tên chương trình). Địa chỉ model cục bộ trong Model Registry được bộ khởi động tự đồng bộ với cổng Ollama của gói. Mật khẩu cơ sở dữ liệu và khóa riêng TLS lưu trong `secrets\`.

**7.7 Chuyển sang máy khác.** Cách an toàn: trên máy cũ chạy Backup-Data.bat và chép thư mục sao lưu; trên máy mới giải nén gói, chạy Start-Server.bat (hoặc Khoi_Dong_He_Thong.bat), rồi Restore-Data.bat. Cách nhanh: Stop-Server.bat rồi chép TOÀN BỘ thư mục sang máy mới (đổi ổ, thư mục hoặc tên máy đều được vì đường dẫn tương đối và IP được dò lại mỗi lần chạy); nếu PostgreSQL báo không tương thích thì dùng cách an toàn. Gói All-in-One Clean Portable kèm IIS HTTPS `443` SNI đã được kiểm chứng thực tế trên máy chủ Windows Server offline riêng biệt; khi chuyển sang máy mới vẫn cần chạy lại `Tu_Dong_Cau_Hinh_IIS_DNS.bat` (nếu dùng IIS) và kiểm tra `tools\Status.bat`.

## 8. Xử lý lỗi

| Hiện tượng | Cách kiểm tra |
|---|---|
| Không đăng nhập | Kiểm tài khoản, trạng thái khóa, mật khẩu và yêu cầu đổi mật khẩu; liên hệ quản trị viên. |
| Không thấy căn cứ | Kiểm quyền danh mục, nguồn đã duyệt, bộ lọc, cách tìm và ngày hiệu lực; không tự cấp quyền chỉ để có kết quả. |
| Bản gốc không mở | Kiểm phiên và ACL, tình trạng phiên bản, nguồn và hash; đối chiếu log server với người vận hành. |
| PDF bị từ chối `PDF_ACTIVE_CONTENT_FORBIDDEN` | Tệp PDF chứa thành phần thực thi/chủ động (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData` hoặc `/OpenAction`/`/AA` nguy hiểm). Hãy xuất lại bản PDF tĩnh sạch trước khi nạp (không sửa byte gốc trên server để bảo toàn SHA-256). |
| Trình duyệt báo cảnh báo chứng chỉ hoặc lỗi `HTTPS_REQUIRED` | Dùng đúng giao thức `https://` (hệ thống không hỗ trợ HTTP trong LAN; IIS cổng `80` tự chuyển `301` sang HTTPS). Trên máy trạm, cài `secrets\tls\evidence-iis-ca.crt` (IIS `443`) hoặc `secrets\tls\evidence-local-ca.crt` (cổng `8800`), hoặc chạy `tools\Trust-LAN-CA.bat` / GPO; hoặc nạp PEM cơ quan trong `config\evidence.env`. Kiểm `logs\iis-setup.log` nếu lỗi cấu hình IIS. |
| Scan không có chữ / không duyệt được | Kiểm Tesseract và dữ liệu ngôn ngữ của gói, tác vụ và xác nhận OCR từng trang. |
| AI kết nối lỗi / `MODEL_NOT_FOUND` | Kiểm dịch vụ, địa chỉ nhìn từ backend, Model ID, adapter, cổng, `EVIDENCE_LOCAL_AI_TOKEN` và danh sách model; chạy lại **Kiểm tra kết nối**. |
| `AI_LOCAL_ENDPOINT_DENIED` / `AI_ENDPOINT_INVALID` | Kiểm tra endpoint kết thúc bằng `/v1`, dùng loopback hoặc IP LAN đã khai báo trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. |
| Không tìm theo nghĩa | Xem tab **Embedding**: model, chỉ mục đang hoạt động, worker, vector thiếu và lỗi preflight. Tìm từ khóa có thể vẫn hoạt động. |
| Kết quả chậm / timeout / quá tải | Thu hẹp truy vấn và bộ lọc, thử lại; kiểm tài nguyên máy chủ, DB và model. Lần đầu model local có thể phải nạp vào RAM. |
| Không vào được LAN | Kiểm `tools/Status.bat`, IP/cổng in lúc chạy, mạng Private/Domain và firewall. Không mở cổng PostgreSQL/Ollama ra LAN. |
| Gói báo thiếu tệp hoặc cổng bận | Xem `logs/launcher.log`, chạy Verify-Package; kiểm cấu hình cổng trong `config/evidence.env` và tài liệu gói. Chỉ thay cấu hình khi được phép, sau đó dừng/khởi động lại. |

