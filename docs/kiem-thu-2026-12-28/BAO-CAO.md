# Kiểm thử công việc tra cứu và lập báo cáo • 28/12/2026

**Kết luận** — Có thể dùng để tìm văn bản và mở bản gốc đối chiếu. Chưa nên dùng kết quả tổng hợp tự động để chốt số liệu hoặc trích dẫn điều khoản mà không kiểm tra lại. Bốn rủi ro chính là gắn sai cấp điều khoản, OCR sai số hiệu, mất quan hệ hàng–cột và báo thiếu căn cứ dù nguồn có số liệu.

## 1. Điều kiện tái hiện

- Dùng Edge headless, thao tác qua giao diện web 1.8.5, backend thật, quyền chuyên viên. Ngày máy 28/12/2026, dữ liệu kho đến 22/12/2026. Bộ lọc văn bản hết hiệu lực mặc định **tắt**, chỉ bật ở ca đối chứng. Đây là kết quả kiểm thử phần mềm theo dữ liệu trong kho, không xác nhận hiệu lực pháp lý ngoài kho.
- Máy chạy Ollama trên CPU, RAM hệ thống 31,6 GiB. Đã thấy qwen3.5:4b, qwen3-embedding:0.6b, qwen3-reranker:0.6b nạp trong lúc thử. Cổng 8128 bật rerank dạng LLM để thử, cổng 8129 dùng mặc định tắt rerank khi đối chứng hiệu lực. Tắt worker lập embedding nền, dùng chỉ mục hiện có. Khởi động cảnh báo 7.447 nút chuẩn hóa cũ. [Nhật ký rút gọn](canh-bao.txt)
- Đăng nhập mẫu trên 8000 bị từ chối. Dùng bản sao riêng của evidence_audit_700 với mật khẩu tạm cho chuyên viên, giữ nguyên phân quyền. Không thay đổi dữ liệu nghiệp vụ gốc. Lần đầu có 723 tài liệu, 725 phiên bản, 720 tài liệu trong phạm vi tìm kiếm. Kho probe-bo-congan/store chỉ khớp 188 đường dẫn và SHA-256. Ở bản sao, tạm loại 535 tài liệu thiếu tệp tương ứng để kiểm tra với 187 tài liệu mặc định. Sau đó bổ sung lại 3 tệp Luật từ test-data khớp SHA-256, được 189 mặc định hoặc 191 khi bật xem lịch sử. Không kết luận 535 tài liệu mất trên toàn ổ D. Kho có dữ liệu thử và tài liệu mô phỏng.
- Có lượt AI chạy chồng nhau trên CPU. Thời gian ghi nhận từng lượt, chưa phải số trung bình hay đánh giá tải ổn định. Đã dừng hai máy chủ tạm, xóa CSDL bản sao, tệp dump và khóa tạm. Không sửa mã ứng dụng.

## 2. Văn bản hết hiệu lực

Dùng Tìm kiếm văn bản → Tìm đủ các từ → nhập số hiệu, thay đổi một bộ lọc mỗi lượt. [Kết quả 6 lượt](hieu-luc.csv)

| Truy vấn | Ngày và tùy chọn | Kết quả |
|---|---|---|
| 45/2013/QH13 | 28/12/2026, mặc định | [0 kết quả](default45.png), có hướng dẫn bật xem văn bản hết hiệu lực |
| 45/2013/QH13 | 28/12/2026, bật | [1 luật](all45.png), 1.638 điều khoản khớp, nhãn Bị thay thế. Chưa xác minh tại ngày truy vấn vì sau mốc dữ liệu |
| 45/2013/QH13 | 31/07/2024, mặc định | [1 luật](before45.png), active, verified |
| 45/2013/QH13 | 01/08/2024, mặc định | [0 kết quả](after45.png), đúng mốc thay thế ghi trong kho |
| 11/2015/TT-BCA | 28/12/2026, mặc định | [Ẩn văn bản đích](off11.png), còn 3 kết quả khớp rời rạc, dễ gây nhầm |
| 11/2015/TT-BCA | 28/12/2026, bật | [Đúng 1 văn bản](on11.png), Bị thay thế |

Hỏi đáp cùng số 45/2013/QH13 cho [0 căn cứ mặc định](qadefault.png). Khi bật xem văn bản hết hạn và tắt tổng quan AI để kiểm tra trích dẫn, app trả [4 căn cứ và ghi rõ đã bị thay thế](qaall.png). Bộ lọc hoạt động đúng ở các ca này. Hỏi đáp nên giải thích lý do bị ẩn như màn hình tìm kiếm. Không tính việc ẩn theo mặc định là lỗi.

## 3. Tìm kiếm, hỏi đáp và diễn giải

| Thao tác | Kết quả quan sát |
|---|---|
| Tìm theo nghĩa “cấp hộ chiếu phổ thông” | [Giao diện](search.png) hiển thị 46 văn bản, 165 điều khoản khớp trực tiếp, 3 liên quan, 30 khớp một phần. [API](tim-kiem.json) có 59 văn bản trước phân nhóm hiển thị, 198 điều khoản. Top 1 là TTLT 08/2009. Tổng 24,11 giây, riêng rerank 23,30 giây. Embedding trả 200 ứng viên, độ tương đồng cao nhất 0,7635. Rerank không dùng được đầu ra, 0 mục được xếp lại, giữ thứ tự RRF. |
| Tìm chính xác cùng cụm trên phạm vi 187 | 4 văn bản, 9 điều khoản trực tiếp. Hai lần tìm khác phạm vi nên không dùng số lượng để so chất lượng hai thuật toán. Tìm đủ từ với chuỗi QAZX987654321 không tồn tại trả rỗng. |
| Hỏi “Văn bản nào quy định về cải cách hành chính?” | [Lỗi nguồn không khớp](qa.png) trên bản sao đầy đủ. Hỏi hộ chiếu dưới bộ lọc Thông tư liên tịch cũng gặp lỗi này. Khi chỉ giữ nguồn khớp và thử lại, app trả căn cứ. |
| Hỏi theo TTLT 08/2009 về cấp hộ chiếu ở nước ngoài | Trích Điều 6 và phần mở đầu, chưa giải đáp thủ tục. [Tổng quan AI hết giờ](timeout.png) nhưng vẫn hiện “Đã diễn giải toàn bộ 1 văn bản” và thông báo đã kiểm tra. Cần phân biệt phần trích xuất với phần AI hoàn thành. |
| Diễn giải AI từ tìm chính xác | [Đầu ra](interpret.txt) ghi đối chiếu 2/2 ý, đã xử lý 2/3 văn bản, chỉ 1 văn bản có ý được giữ. Ollama ghi khoảng 80 giây cho lượt sinh. Nội dung tập trung hủy hộ chiếu cũ, chưa bao quát thủ tục cấp. Cụm “chỉ áp dụng” rộng hơn điều có thể suy ra từ riêng trích dẫn [2]. |

**Lỗi cần ưu tiên** — [Xem tại đây](preview2.png) mở đúng [trang 9 Luật 118/2025](original9.png). Đoạn “Sau khi cấp hộ chiếu phổ thông mới…” thuộc khoản 1 Điều 31a được bổ sung tại khoản 10 Điều 3, giao diện gắn “Khoản 1 Điều 3”. Trích dẫn thứ hai đúng vị trí khoản 9 nhưng OCR còn lỗi “Bồ sung”, “phô thông”. Cần kiểm tra cả cây điều khoản lồng nhau và bản ảnh trước khi dùng nhãn đã đối chiếu.

## 4. Phân tích, so sánh và rà soát

- So sánh hai văn bản cùng chủ đề 43/VBHN-BCA và 42/VBHN-BCA cho [247 mục](so-sanh.json), gồm 94 thêm, 120 xóa, 31 sửa, 2 đổi vị trí, 0 giữ nguyên. Có 62 điểm được đánh dấu tác động lớn. Xem thêm tăng từ 40 lên 80. Tóm tắt AI quá hạn, API trả HTTP 200 với deterministic_fallback và ai_timeout. Các điểm nhấn là kết quả quy tắc.
- Chế độ phiên bản báo đúng 43/VBHN-BCA chỉ có một phiên bản đã duyệt. Chọn thủ công cặp 43 và 42 trong chế độ gốc – sửa đổi vẫn cho 247 mục dù không có liên kết sửa đổi rõ ràng trong kết quả cùng chủ đề. Không thể suy ra có 120 điều khoản pháp lý bị bãi bỏ từ phép so sánh này.
- Với cặp Luật 31/2024/QH15 và 43/2024/QH15 tại 22/12/2026, [HTTP 422](law.png) do vế trái vượt 1.500 nút. Hướng dẫn chọn Chương/Điều lặp hai lần. Không tìm thấy điều khiển thu hẹp tương ứng trên màn hình đang thử.
- [Rà soát mâu thuẫn](conflict.png) theo quy tắc, chọn trực tiếp 43 và 42, hoàn tất 120/120 cặp, 0 gợi ý. Kết quả chỉ áp dụng cho 120 cặp đã xét, không chứng minh hai văn bản không có mâu thuẫn.

## 5. Đọc PDF, OCR, bảng và TXT

- [Đo bằng bộ đọc PDF của app](pdf.log) trên 8 báo cáo Hà Nội và 8 TP.HCM năm 2025–2026. Cả 106 trang có lớp chữ đều được đánh dấu usable, tổng 179.699 ký tự. Đây là kiểm tra khả năng lấy chữ, chưa so từng ký tự với bản chuẩn.
- OCR Tesseract cục bộ vie+eng qua bộ đọc của app trên 5 PDF scan thật trong probe-bo-congan/corpus/Thong_tu, 14/14 trang có chữ, tổng 24.390 ký tự, tất cả needs_review. Kiểm tra chữ số đầu số hiệu trên trang 1 đúng 3/5 (75, 42, 54). [45](head2.png) thành [46](ocr2-1.txt), [43](head4.png) thành [44](ocr4-1.txt). Mẫu nhỏ, không ngoại suy tỷ lệ cho toàn kho.
- [Thông tư 75](scan1.png) cho [văn bản OCR](ocr1-1.txt) giữ đúng nội dung “Giấy bán, cho, tặng xe của cá nhân phải có chứng thực hoặc công chứng…” và ngày 10/01/2012. Dấu tiếng Việt sai ở tiêu đề. Tải chính PDF đó lên Báo cáo → Tệp máy tính lại được 0 mục, có cảnh báo thiếu lớp chữ nhưng cho chạy và [hoàn tất rỗng](scan-result.png). Đây là hai đường xử lý khác nhau.
- Đối chứng bảng bằng cách kết xuất trang 2 hai PDF có sẵn thành PDF chỉ ảnh 216 dpi, rồi chạy lại OCR. [Bảng 2025](table2025.png) giữ được hai dòng GRDP và ngân sách trong [chữ OCR](table2025.txt). [Bảng 2026](table2026.png) bị [tách thành từng cột](table2026.txt), mất liên kết trực tiếp giữa tên và giá trị. Cả hai [không gắn cờ bảng, 0 hàng có cấu trúc](table.log). Đây là bản raster hóa kiểm soát, khác 5 scan thật.
- TXT 243 byte của Luật 43/2024/QH15 chỉ gồm thông tin mô tả. Hỏi cơ quan và ngày ban hành. [Trích xuất nhanh](txt.png) đúng Quốc hội, thiếu ngày dù ghi 3/3 ý khớp. [AI local](txt-ai.png) hoàn thành 104,7 giây, đúng Quốc hội và 29/06/2024, khớp 2/2 ý.

## 6. Tổng hợp báo cáo

Tệp máy tính → chọn BC-HANOI-2025-Q1.pdf và BC-HANOI-2026-Q1.pdf → “So sánh tăng trưởng GRDP và thu ngân sách nhà nước Hà Nội quý I/2025 với quý I/2026. Nêu số liệu từng kỳ, chênh lệch và nguồn.” Dữ liệu sau dùng để kiểm thử, có ước tính nội bộ.

| Chỉ tiêu trang 2 | Quý I/2025 | Quý I/2026 | Chênh lệch tự đối chiếu |
|---|---:|---:|---:|
| Tốc độ tăng GRDP | 7,41% | 7,87% | +0,46 điểm phần trăm |
| Thu ngân sách ước tính | 172.000 tỷ đồng | 215.000 tỷ đồng | +43.000 tỷ đồng (+25%) |

App nhận 17 mục và 2 bảng cho 2025, 14 mục và 1 bảng cho 2026. Kết quả ghi đã đọc 8 và 6 mục/bảng. [AI cục bộ](reportAI.png) mất 210,8 giây, xử lý thành công 1/2 nguồn, bước tổng hợp chung không thành công. Trích xuất nhanh mất 0,4 giây. Cả hai trả “Chưa đủ căn cứ” dù số liệu có trong cả phần chữ và bảng. Trạng thái tác vụ completed không bảo đảm trả lời được câu hỏi.

Đổi sang [yêu cầu tổng hợp chung](broad.png) thì app báo 33/34 ý khớp, có 7,41%, 7,87%, 172.000 nhưng thiếu 215.000. Có nhãn chỉ tiêu bị cắt như “), gồm: 26”. Chế độ kết hợp tìm “cư trú” cho 80 ứng viên. Chọn 43/VBHN-BCA và TXT cá nhân cho [báo cáo 2 nguồn](mixed.png), app ghi 9/9 ý khớp. [Số đo 7 lượt báo cáo](bao-cao.json)

## 7. Thứ tự xử lý đề xuất

1. Chặn nhãn hoàn tất gây hiểu nhầm khi nguồn đọc được bằng 0, AI hết giờ hoặc chỉ xử lý một phần. Tách độ phủ câu hỏi khỏi tỷ lệ các ý đã trích dẫn.
2. Kiểm tra nhãn điều khoản lồng nhau, số hiệu viết tay và bảng mất liên kết hàng–cột. Dùng lại bộ mẫu này để kiểm tra hồi quy. Đối chiếu bốn số liệu và hai chênh lệch trước khi chấp nhận báo cáo.
3. Kiểm kê tệp nguồn theo SHA-256 và xử lý 7.447 nút chuẩn hóa cũ. Kiểm tra định dạng đầu ra reranker với backend LLM, đo lại từng tác vụ AI riêng khi máy rảnh.
4. Bổ sung cách thu hẹp so sánh văn bản dài. Làm rõ khác biệt giữa thay đổi văn bản và quan hệ sửa đổi có căn cứ.

## 8. Kiểm tra tự động và giới hạn

[7 lệnh bắt buộc](checks.txt) đều trả mã 0. [Backend](tests.txt) đạt 1.024, bỏ qua 100, 1 cảnh báo deprecation. Frontend đạt 203/203 trên 33 tệp trong bản sao cùng mã và lockfile vì liên kết node_modules hiện tại trỏ về thư mục cũ. Trình duyệt dùng frontend/dist sẵn có. Chưa chứng minh bản dựng này trùng hoàn toàn với mã frontend hiện tại.

Đã chạy cả năm màn hình chuyên viên. Chưa kiểm thử hết mọi tổ hợp bộ lọc, tài khoản quản trị, nhập–duyệt–phân quyền, mọi định dạng Word/Excel/CSV, quét mâu thuẫn AI, mọi trang toàn kho hoặc tải đồng thời có kiểm soát. Không dùng số ca tự động để thay cho đánh giá đúng sai nghiệp vụ.
