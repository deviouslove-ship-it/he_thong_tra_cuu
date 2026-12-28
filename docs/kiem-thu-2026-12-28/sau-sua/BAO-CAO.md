# Kết quả sửa lỗi và kiểm thử lại ngày 28/12/2026

**Bản sửa đã chạy tại [máy chủ thử 8000](http://127.0.0.1:8000/).** Tùy chọn [bao gồm văn bản đã hết hiệu lực vẫn tắt](installed-default.png). Báo cáo Hà Nội lấy đúng 4/4 số liệu và tính đúng 2/2 chênh lệch. Hỏi đáp đã có thể sử dụng phần nguồn hợp lệ khi kho thiếu tệp. Chưa đủ cơ sở để xác nhận toàn bộ kho hoặc mọi nội dung OCR.

Đối chiếu với [báo cáo trước sửa](../BAO-CAO.md). Đã dùng Edge tự động trên UI chuyên viên 1.8.5, backend thật, PostgreSQL và Ollama trên CPU. Các mô hình gồm qwen3.5:4b, qwen3-embedding:0.6b và qwen3-reranker:0.6b. Dùng chỉ mục vector hiện có. Bật rerank riêng ở các lượt đo, giữ thiết lập mặc định của ứng dụng. Mỗi thời gian dưới đây là số đo từng lượt, có ảnh hưởng của bộ nhớ đệm và tải đồng thời trên máy.

## 1. Kết quả có ảnh hưởng trực tiếp đến công việc

| Ca kiểm thử | Trước sửa | Sau sửa |
|---|---|---|
| Tìm theo nghĩa “cấp hộ chiếu phổ thông” trên 720 văn bản | 24,11 giây, 0 đoạn được xếp lại | [35,11 giây, xếp lại 40/40 đoạn đầu](tim-kiem.json). Riêng rerank 34,33 giây. Top 1 vẫn là TTLT 08/2009. Chậm hơn 11,00 giây |
| Tìm chính xác cùng cụm | 4 văn bản, 9 điều khoản trên phạm vi 187 | 4 văn bản, 9 điều khoản trên 189, 123,4 ms. Phạm vi tăng vì đã có thêm 3 PDF luật trước khi lọc hiệu lực |
| Nhãn đoạn “Sau khi cấp hộ chiếu phổ thông mới…” | Khoản 1 Điều 3 | [Khoản 1 Điều 31a, bổ sung tại khoản 10 Điều 3](explain-end.txt). [Bản gốc trang 9](page9.png). Chỉ bổ sung nhãn khi nhận diện được điều lồng trong trích đoạn cùng trang, giữ nguyên lời trích và mã căn cứ |
| Hỏi “Văn bản nào quy định về cải cách hành chính?” | Lỗi nguồn trên bản sao đầy đủ | [17 căn cứ, 6 văn bản có điều khoản nêu trực tiếp](hc-live.txt). App cảnh báo đã loại nguồn không đối chiếu được với tệp gốc |
| Hỏi việc cấp hộ chiếu ở nước ngoài, lọc Thông tư liên tịch | Chỉ nêu mở đầu và Điều 6, AI hết giờ nhưng báo đã diễn giải | [Bản sao đầy đủ](tt-final.txt) và [nhóm có tệp đối chiếu](tt-verified.txt) đều có 4 căn cứ và 5/5 ý qua kiểm tra. Đã nêu nơi nộp và điều kiện tính thời hạn tại điểm b khoản 1 Điều 2. Lượt đầy đủ khoảng 96,5 giây cho phần AI |
| Khi mô hình hết giờ | Hiện nhầm đã hoàn tất và đã kiểm tra | [Lượt quá hạn trong lúc dựng UI](pass-ai.txt) báo rõ chưa có tổng quan, vẫn hiển thị căn cứ. Đã thu hẹp nội dung đưa vào mô hình và thử lại thành công |
| Diễn giải từ chính cụm tìm kiếm | 2/2 ý, xử lý 2/3 văn bản, có câu suy diễn “chỉ áp dụng” | [1/1 ý, xử lý 1/3 văn bản, còn 2](explain-end.txt). Không còn câu suy diễn trong lượt này. Phạm vi hẹp hơn, mới nêu căn cứ chung. Muốn xem thủ tục cần đọc thêm hoặc dùng câu hỏi cụ thể |
| So sánh 43 và 42/VBHN-BCA | 247 mục, AI quá hạn, dễ nhầm “xóa” với bãi bỏ | [247 mục và 3 ý AI còn lại sau kiểm tra](so-sanh.json), ghi riêng nội dung vế A và B. [Màn hình AI](summary-final.txt). Cả chọn cùng chủ đề lẫn [chọn thủ công gốc – sửa đổi](unlinked.png) đều cảnh báo khi không có liên kết được duyệt |
| Luật 31/2024 và 43/2024 tại 22/12/2026 | HTTP 422, hướng dẫn lặp, không có ô giới hạn phạm vi | [Toàn văn](fulllaw-final.png) vẫn áp dụng giới hạn 1.500 nút/vế và chỉ dẫn một lần. [Chọn Điều 252 vế A và Điều 1 vế B](law-final.png) trả 11 mục, 1 liên kết được duyệt. Phạm vi được ghi khi sao chép báo cáo |

Số liệu tìm theo nghĩa trước và sau giống nhau về quy mô. Embedding trả 200 ứng viên, độ tương đồng cao nhất 0,7635. API ghi nhận 59 văn bản và 198 điều khoản, chia thành 165 trực tiếp, 3 liên quan và 30 khớp một phần. Giao diện có 46 văn bản ở chế độ hiển thị mặc định. Reranker đã đọc được xác suất token yes/no của Qwen. Chưa có tập nhãn độc lập để kết luận độ chính xác xếp hạng tăng.

So sánh 43 và 42 có 94 mục chỉ ở B, 120 chỉ ở A, 31 khác nội dung, 2 đổi vị trí và 62 điểm tác động lớn. Xem thêm tăng từ 40 lên 80. Không suy ra quan hệ bãi bỏ từ 120 mục chỉ ở A. [Chế độ phiên bản](version.txt) báo đúng chỉ có một phiên bản. [Rà soát theo quy tắc](conflict.txt) hoàn tất 120/120 cặp, 0 gợi ý, chưa kiểm chứng ngoài 120 cặp đó.

## 2. Kiểm soát hiệu lực

[CSV 7 lượt kiểm tra](hieu-luc.csv) ghi ngày, số văn bản trong phạm vi, số điều khoản, trạng thái và thời gian. Ngày máy là 28/12/2026, dữ liệu hiệu lực trong kho đến 22/12/2026. Nhãn xác minh phản ánh dữ liệu thử của kho.

| Truy vấn | Mặc định | Chỉ khi chủ động bật xem lịch sử |
|---|---|---|
| 45/2013/QH13 | 0. Ngày 31/07/2024 có 1 luật đã xác minh trong kho, sang 01/08/2024 còn 0 | 1 luật bị thay thế, 1.638 điều khoản |
| 11/2015/TT-BCA | [0, có hướng dẫn](live-off11.png), trước đây còn 3 kết quả rời rạc | [1 thông tư bị thay thế](live-on11.png), 96 điều khoản |
| Hỏi đáp 45/2013/QH13 | [0 căn cứ và hướng dẫn bật xem lịch sử](off-end.txt) | [4 căn cứ, có thông tin thay thế](on-end.txt) |

Cả hai số hiệu mặc định đều trả 0 khi thử lại trên phạm vi 720. Chuỗi không tồn tại QAZX987654321 trả rỗng. Đã kiểm tra trực tiếp trên cổng 8000 sau khi nạp bản mới, ô xem văn bản đã hết hiệu lực không được chọn.

## 3. PDF, bảng, TXT và tổng hợp

| Dữ liệu và thao tác | Trước sửa | Sau sửa |
|---|---|---|
| 8 PDF Hà Nội và 8 PDF TP.HCM có lớp chữ | 106 trang dùng được | [106/106 trang, 179.699 ký tự](pdf.log), không đổi |
| 5 scan thật, số đầu văn bản 75, 45, 42, 43, 54 | 14/14 trang có chữ. Số đầu đúng 3/5 | 14/14 trang, 24.390 ký tự. Đúng 5/5 sau đọc lại vùng số hiệu ở hai tỷ lệ. [45](ocr2-1.txt) và [43](ocr4-1.txt) đã sửa được. Toàn bộ vẫn cần rà soát |
| Tải Thông tư 75 vào Báo cáo | 0 mục, hoàn tất rỗng | [Đọc cả hai trang qua OCR](scanfinal.txt), trích đúng mục 3.1.7 về giấy bán, cho, tặng xe. Có cảnh báo đối chiếu ảnh và chặn nguồn rỗng |
| Trang 2 của hai báo cáo Hà Nội kết xuất lại chỉ ảnh 216 dpi | 0/2 bảng có cấu trúc, bản 2026 tách cột | [2/2 bảng được nhận diện](table2.log). [Hàng 2025](table2025.txt) và [hàng 2026](table2026.txt) giữ quan hệ chỉ tiêu – giá trị – ghi chú. [Tải cả hai bản ảnh](tables-review.txt) trả đúng 4 số, 2 chênh lệch |
| TXT 243 byte về Luật 43/2024/QH15 | Nhanh thiếu ngày. AI trả đủ sau 104,7 giây | [Nhanh](txt.txt) và [AI 83,5 giây](txtai.txt) đều lấy được Quốc hội và 29/06/2024 |
| Kết hợp 43/VBHN-BCA và TXT | 2 nguồn, 9/9 ý | [2 nguồn, 9/9 ý](mixed.txt) |
| Hai PDF Hà Nội quý I, trích nhanh | 0,4 giây, báo thiếu căn cứ | [0,2 giây, 32/32 ý](quick-end.txt), có công thức và vị trí bảng |
| Cùng hai PDF, AI local | 210,8 giây, chỉ xử lý thành công 1/2 nguồn, tổng hợp thất bại | [11,7 giây, 32/32 ý](ai-end.txt). App trích và tính trước, AI diễn giải trực tiếp kết quả rồi hoàn tất. Không chạy lại hai lượt đọc riêng bằng mô hình |
| Tổng hợp chung về kinh tế, giáo dục và an ninh trật tự | 33/34 ý, thiếu 215.000, nhãn bị cắt | [34/34 ý](broad-end.txt), đủ bốn số. Kiểm tra ngữ cảnh của năm lặp lại tới cả trang 10 |

**Số đã đối chiếu trên trang 2** của BC-HANOI-2025-Q1.pdf và BC-HANOI-2026-Q1.pdf theo câu hỏi “So sánh tăng trưởng GRDP và thu ngân sách nhà nước Hà Nội quý I/2025 với quý I/2026. Nêu số liệu từng kỳ, chênh lệch và nguồn.”

| Chỉ tiêu | Quý I/2025 | Quý I/2026 | Chênh lệch |
|---|---:|---:|---:|
| Tăng trưởng GRDP | 7,41% | 7,87% | +0,46 điểm phần trăm |
| Thu ngân sách, số ước tính nội bộ | 172.000 tỷ đồng | 215.000 tỷ đồng | +43.000 tỷ đồng |

[Số đo 8 lượt báo cáo](bao-cao.json) dùng thời gian tác vụ do app trả, chưa gồm thời gian tải và OCR. Các tỷ lệ đối chiếu chỉ đếm ý qua kiểm tra tự động. Ví dụ TXT nhanh trước đây cũng có 3/3 ý nhưng thiếu ngày. Đã kiểm tra riêng các trường đích bên trên.

## 4. Dữ liệu, triển khai và giới hạn

- Đăng nhập bằng tài khoản chuyên viên trên bản sao thử với mật khẩu tạm. Đã kiểm thử cả phạm vi đầy đủ 720 văn bản được phép và nhóm 191 tệp khớp SHA-256, mặc định 189. Không đặt lại mật khẩu thật, không đổi ACL, không ghi xác minh hiệu lực, không sửa lời trích đã duyệt. Đã dừng các máy chủ tạm, xóa hai CSDL thử và khóa tạm.
- Trên kho thử gốc evidence_audit_700, bổ sung 188 PDF đúng SHA-256 vào kho tệp mà không ghi đè. Có 191 PDF khớp. [Cập nhật chỉ mục](backfill-main.log) đưa số nút chuẩn hóa cũ từ 7.447 về 0 trên 42.326 nút. Không thay đổi nội dung văn bản gốc.
- **Còn 532 tài liệu với 534 phiên bản chưa có PDF khớp trong kho đang dùng**. Theo định dạng nguồn có 442 TXT, 64 DOC, 12 DOCX, 16 PDF. Chưa thể khẳng định các tệp đã mất trên ổ D. Để khôi phục đủ cần tệp đúng mã băm hoặc quy trình nhập và duyệt lại nguồn. Các nguồn này không được dùng để tạo trích dẫn hỏi đáp khi không xác minh được tệp.
- Điểm a khoản 1 Điều 2 TTLT 08/2009 đi qua hai trang và không đạt kiểm tra liên kết văn bản nguồn. Không dùng điểm này để khẳng định đã có đủ thành phần hồ sơ. Vẫn có lỗi dấu và ngày trong [bản scan 45](ocr2-1.txt). Nhãn “quý” ở dòng ngân sách bản ảnh 2025 mất chữ I, app dùng quý duy nhất có trong các dòng cùng bảng. Mẫu thử nhỏ, chưa đánh giá mọi loại bảng hoặc OCR toàn kho.
- Đã dựng giao diện từ mã nguồn và lockfile trong thư mục thử do liên kết node_modules tại dự án trỏ nơi cũ. Đã cập nhật frontend/dist và nạp lại Web/API bằng bộ khởi động của dự án. Cổng 8000 trả HTTP 200, đúng tệp giao diện và API mới có tham số giới hạn điều. Đã kiểm tra [màn hình rộng 390 px](mobile.png), Tab chuyển từ A sang B, không tràn ngang khi bật giảm chuyển động.
- [Các kiểm tra](kiem-tra.txt) gồm 7 lệnh bắt buộc thành công, backend cuối 1.031 đạt, 100 bỏ qua khi không cấu hình PostgreSQL. Lượt riêng với PostgreSQL trong quá trình sửa đạt 1.128, bỏ qua 2 do thiếu mẫu ngoài kho mã. Ca hồi quy năm lặp lại được thêm sau lượt PostgreSQL và đã đạt ở bộ cuối. Cả hai có một cảnh báo deprecation của Starlette/AnyIO. Frontend 203/203 trên 33 tệp. Không cộng số ca giữa các lượt.
- Phạm vi là các nghiệp vụ và lỗi trong báo cáo trước. Chưa đo tải ổn định, chưa thử mọi tổ hợp quyền, toàn bộ luồng quản trị, hay rà soát mâu thuẫn bằng AI. Kết quả không xác nhận hiệu lực pháp lý thực tế hoặc độ chính xác của số liệu thử ngoài kho.
