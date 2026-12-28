# Kiểm thử tra cứu, hỏi đáp, diễn giải và báo cáo
**28/12/2026 · Dữ liệu công khai trên bản sao thử nghiệm · CPU, AI cục bộ**

Trong 95 câu có nguồn, app đưa ra **92 câu trả lời trực tiếp** và 3 câu chỉ dẫn nội dung liên quan. Cả 5 câu đối chứng đều không trả căn cứ. Diễn giải AI hiển thị ở 91/95 lượt đầu và 92/95 khi tính thêm ca đã thử Tiếp tục. Báo cáo tổng hợp từ 3 tệp Word khớp 15/15 giá trị và 5/5 chênh lệch.

[100 câu, truy vấn, câu trả lời và thời gian](100-cau-hoi.csv) · [Các ca diễn giải chạy lặp](Doi-chieu-AI.csv) · [Bản xuất trực tiếp của app](Tong-hop-tu-app.md)

## 1. Phạm vi và cách chấm

- Tạo bản sao từ kho thử evidence_audit_700 trên ổ D. Kho có 42.326 nút nội dung. Phiên người tra cứu được thấy 720 phiên bản trong phạm vi mặc định. Truy vấn qua API có đăng nhập, kiểm tra thêm trên Microsoft Edge. Tách từng phiên hỏi đáp để câu trước không ảnh hưởng câu sau.
- Chọn ngẫu nhiên có thể lặp lại với hạt giống 281226 từ 19.727 đoạn công khai có nguồn đã kiểm tra. Lọc các đoạn có vị trí rõ, dài 90–268 ký tự, không trùng nội dung, chọn 95 số hiệu khác nhau. Đặt câu hỏi theo 5 cách và thêm 5 câu đối chứng không có trong kho. Bộ câu hỏi cố định giữa hai lần chạy. Đây là mẫu có chọn lọc, chưa đại diện cho toàn bộ dữ liệu hoặc mọi loại tài liệu.
- 100 lượt tìm bằng cụm trích hoặc từ khóa và 100 lượt hỏi đáp bằng câu đầy đủ trong **mỗi** đợt. Chấm trên tối đa 10 văn bản với 3 đoạn mỗi văn bản ở trang tìm đầu tiên. Hỏi đáp được chấm trên mọi căn cứ app trả trong lượt đó. Đối chứng đạt khi không có nguồn. Tiêu chí đúng đoạn so sánh mã đoạn gốc, chặt hơn đúng văn bản.
- Qwen 3.5 4B chạy diễn giải, Qwen3 Embedding 0.6B chạy tìm theo nghĩa, Qwen3 Reranker 0.6B được kiểm tra riêng. Tìm cụm chính xác không chạy rerank. Không bật văn bản hết hiệu lực, không chỉnh nội dung kho gốc, không sửa các bản scan đầu vào kém chất lượng.
- Thời gian tính ở máy khách từ lúc gửi đến lúc nhận đủ phản hồi. P95 là giá trị thứ 95 của 100 lượt xếp tăng dần. Không tính thời gian nghỉ giữa lượt hoặc chờ gửi lại do giới hạn tần suất. Máy đồng thời chạy các công việc khác nên số đo phản ánh phiên thử này.

## 2. So sánh cùng bộ 100 câu

| Tiêu chí | Trước | Sau |
|---|---:|---:|
| Tìm đúng văn bản hoặc trả rỗng đúng | 99/100 | 100/100 |
| Tìm đúng đoạn mẫu ở trang đầu hoặc trả rỗng đúng | 96/100 | 97/100 |
| Hỏi đáp dẫn đúng văn bản hoặc trả rỗng đúng | 85/100 | 100/100 |
| Hỏi đáp dẫn đúng đoạn mẫu hoặc trả rỗng đúng | 81/100 | 98/100 |
| Đoạn mẫu đứng đầu căn cứ, chỉ tính câu có nguồn | 60/95 | 73/95 |
| Trả lời trực tiếp | 68 | 92 |
| Chỉ có căn cứ liên quan | 22 | 3 |
| Không tìm thấy, gồm 5 đối chứng | 10 | 5 |
| Tìm kiếm, trung vị / P95 | 0,107 s / 0,582 s | 0,102 s / 0,386 s |
| Hỏi đáp, trung vị / P95 | 1,1 s / 5,88 s | 0,726 s / 2,33 s |

| Nhóm sau sửa | Câu | Trực tiếp | Liên quan | Không thấy | Đúng đoạn hoặc rỗng đúng |
|---|---:|---:|---:|---:|---:|
| Tự nhiên | 33 | 31 | 2 | 0 | 33 |
| Điều khoản | 22 | 21 | 1 | 0 | 22 |
| Trích cụm | 18 | 18 | 0 | 0 | 17 |
| Không dấu | 11 | 11 | 0 | 0 | 10 |
| Từ khóa | 11 | 11 | 0 | 0 | 11 |
| Âm tính | 5 | 0 | 0 | 5 | 5 |

**Kiểm tra căn cứ.** Đối chiếu nguyên văn 324 lượt trích ở Tìm kiếm, 628 ở Hỏi đáp và 157 ở Diễn giải với văn bản gốc trong cơ sở dữ liệu, kể cả lượt trùng. Tất cả khớp nội dung, trạng thái phê duyệt, nguồn và liên kết tới trang hợp lệ theo kiểm tra của hệ thống. Điều này không xác nhận mọi kết luận của mô hình hoặc hiệu lực từng văn bản.

- Các câu hỏi chỉ trả thông tin liên quan gồm 19, 22, 52. Câu 19 và 22 đã có đoạn mẫu nhưng còn thận trọng về kết luận. Câu 52 gặp nhiều mục trùng số khoản trong phụ lục.
- Các câu hỏi thiếu đúng mã đoạn mẫu gồm 72, 74. Câu 72 có 12/12 đoạn chứa cụm hỏi. Câu 74 có 4/4 đoạn chứa cụm khi chuẩn hóa dấu. Ở màn hình tìm, câu 15, 16 và 72 có đúng tài liệu nhưng đoạn mẫu nằm ngoài ba đoạn đầu.
- Câu 17 trên giao diện chuyển từ trích khoản 4 Điều 16 sang khoản 2 Điều 40 đúng với chủ thể được hỏi. Câu 62 hiển thị hai ý tổng quan AI gắn riêng khoản 2 và 3 Điều 4. Câu 99 trước đây trả hai căn cứ chỉ khớp từ khóa. Sau sửa app trả rỗng đúng.
- Ô “Bao gồm văn bản đã hết hiệu lực” đều bỏ chọn ở Tìm kiếm và Hỏi đáp. Tra hai số hiệu đối chứng 45/2013/QH13 và 11/2015/TT-BCA mặc định trả 0 văn bản.

## 3. Diễn giải AI cục bộ

95 tập kết quả có căn cứ được gửi diễn giải. 5 truy vấn âm tính không tạo lời giải khi không có nguồn. Cột truy vấn trong CSV cho biết chính xác chuỗi gửi vào tìm kiếm. Lượt diễn giải lấy tập kết quả tương ứng với chuỗi này, riêng phần Hỏi đáp dùng nguyên câu hỏi. Một số cụm ngẫu nhiên nằm giữa câu nên ít ngữ cảnh.

| Chỉ số | Kết quả |
|---|---:|
| Lượt có nội dung AI hiển thị | 91/95 |
| Không hiển thị lời AI | 4/95 |
| Lần gọi mô hình, gồm thử lại | 108 |
| Ý đạt kiểm tra tự động | 125 |
| Ý gắn cờ cần xem lại | 0 |
| Trung vị / P95 | 9,337 s / 56,16 s |
| Thời gian lâu nhất | 91,97 s |

- Các lượt bị chặn gồm 10, 41, 69, 94. Xem nguyên văn khi mô hình thiếu điều kiện, chép nguyên văn hoặc diễn giải vượt căn cứ. Giữ bộ kiểm tra nguồn ở lần thử lại. Không còn ý bị gắn cờ trong phần diễn giải hiển thị ở các lượt này.
- Bảng trên đo phản hồi đầu. Các câu 16, 22, 23, 36, 44, 72, 85, 86, 87, 92, 93, 94, 95 còn nút tiếp tục do có thêm nhóm tài liệu. Các nhóm còn lại chưa được mở hết, riêng câu 94 đã được kiểm tra đến cuối.
- Câu 94 có 3 lượt đọc. Phản hồi đầu giữ lại căn cứ và chặn lời AI. Sau lần Tiếp tục thứ nhất, app có 4 ý qua kiểm tra sau 24,645 giây. Sau lần thứ hai, app hoàn tất 3/3 nhóm xử lý trong thêm 12,96 giây với 5 ý đạt kiểm tra tự động và 0 ý cần rà soát. Các trích dẫn bổ sung đều khớp nguyên văn. Cột cuối CSV lưu riêng kết quả bổ sung. Ba truy vấn 10, 41, 69 vẫn không có diễn giải đạt kiểm tra.
- Trên 28 ca được chạy lặp trong quá trình sửa, số lượt có lời AI từ 14 lên 25. Trung vị từ 28,396 giây xuống 12,303 giây. Đây là nhóm chọn để sửa lỗi, so lần đầu và lần cuối của từng ca. Không dùng nhóm này để suy ra tốc độ của toàn kho. Không có mốc AI trước sửa đủ 95 lượt vì đã sửa ngay khi phát hiện lỗi. Ba ca đo đầu tiên trước khi đổi cách gửi đoạn đơn lần lượt là 49,437 / 26,247 / 27,664 giây.
- Thử tìm toàn diện với câu 19 trên cùng 108 ứng viên. Khi CPU đang chạy diễn giải, không rerank mất 3,821 giây. Bật rerank mất 81,208 giây, trong đó 77,792 giây dành cho 40 ứng viên, tương ứng 39 đoạn khác nhau. Khi chạy lại không đồng thời diễn giải, tìm không rerank mất 4,575 giây, bật rerank mất 51,780 giây, riêng bước xếp lại mất 47,954 giây. Mỗi cấu hình chỉ đo một lượt ở mỗi điều kiện. Rerank vẫn là điểm chậm khi CPU có tải.
- Đối chiếu tự động kiểm tra nguyên văn và một số ràng buộc nội dung. Kết quả trên không phải điểm chính xác ngữ nghĩa từ người chấm độc lập.

## 4. Tổng hợp từ ba tệp Word

[TP.HCM 2024](tai-lieu/TP-HCM-2024.docx) · [TP.HCM 2025](tai-lieu/TP-HCM-2025.docx) · [TP.HCM 2026](tai-lieu/TP-HCM-2026.docx)

Ba tệp Word có bảng chỉnh sửa được và 10 liên kết nguồn. Đã kết xuất bằng Microsoft Word và xem lại cả ba trang. Tải đồng thời ba tệp qua mục Tệp máy tính trên Edge. Câu yêu cầu ngắn dùng để xuất báo cáo là “Tổng hợp báo cáo kết quả thi lớp 10 TP.HCM trong 3 năm 2024, 2025 và 2026.”.

| Chỉ tiêu (điểm) | 2024 | 2025 | 2026 | 2026 trừ 2024 |
|---|---:|---:|---:|---:|
| Tổng điểm thi ba môn cao nhất | 28,75 | 28,75 | 28,75 | 0,0 |
| Điểm chuẩn nguyện vọng 1 cao nhất | 24,25 | 24,50 | 24,75 | 0,5 |
| Điểm chuẩn THPT Nguyễn Thượng Hiền | 24,25 | 23,50 | 24,75 | 0,5 |
| Điểm chuẩn THPT Nguyễn Thị Minh Khai | 23,25 | 23,75 | 24,50 | 1,25 |
| Điểm chuẩn THPT Trần Phú | 23,25 | 22,75 | 24,25 | 1,0 |

Đối chiếu điểm chuẩn lớp thường công lập, nguyện vọng 1 theo [Công an nhân dân năm 2024](https://cand.vn/giao-duc/diem-chuan-vao-lop-10-o-tp-ho-chi-minh-cao-nhat-la-24-25-diem-i736323/), [bảng điểm chuẩn của Sở năm 2025](https://file3.qdnd.vn/data/documents/0/2025/06/26/upload_2269/diemchuan_2025.pdf) và [Thông tấn xã Việt Nam năm 2026](https://baotintuc.vn/tp-ho-chi-minh-cong-bo-diem-chuan-lop-10-cao-nhat-2475-diem-post1039087.html). Tổng điểm thi cao nhất và điểm chuẩn tuyển sinh là hai đại lượng khác nhau. Phạm vi địa bàn thay đổi ở [kỳ thi năm 2026](https://tuoitre.vn/giaoduc/tp-hcm-da-cong-bo-diem-thi-tuyen-sinh-10-108929683.htm), vì vậy không suy ra xu hướng cho cùng một tập thí sinh hoặc cùng toàn bộ trường.

| Tình huống thử trên giao diện | Trước sửa | Sau sửa |
|---|---|---|
| Hỏi nhiều chỉ tiêu, nêu chênh lệch | Nhận nhầm lớp 10 là chỉ tiêu, 0 phép tính | 5 hàng, 15 giá trị, 5 phép tính |
| Yêu cầu tổng hợp ngắn | Phần trả lời nhanh chỉ nêu tên từng tài liệu | Đối chiếu đủ ba năm theo từng hàng |
| Riêng Nguyễn Thượng Hiền | Nêu ba điểm, chưa tính chênh lệch | Tính tăng 0,5 điểm so với 2024 |
| Năm cao nhất của Trần Phú | 2026, đạt 24,25 điểm | Giữ đúng |
| Trường không có trong bảng | Chưa đủ căn cứ | Giữ đúng |
| Hỏi thêm năm 2027 | Chưa đo | Báo thiếu dữ liệu, không tính thay |
| Định dạng của nguồn dẫn | Ghi nhầm PDF | 15/15 nguồn ghi DOCX, Bảng 1 |
| Tổng quan AI | Có lượt suy ra 5 trường từ 5 chỉ tiêu | Lượt cuối tách đúng tổng điểm và điểm chuẩn, không suy số trường |

Đã so từng giá trị trong XML gốc của Word với bảng kết quả, kiểm tra 15 dẫn nguồn và tính lại cả 5 phép trừ. Chế độ nhanh ghi nhận 0,1 giây, chế độ AI ghi nhận 46,9 giây khi CPU có tải. Đây là thời gian tác vụ do app báo. Phép tính thực hiện bằng mã, Qwen viết phần diễn giải. Bản xuất cuối không có cảnh báo thay thế lời AI.

## 5. Thay đổi và kiểm tra kỹ thuật

- Giữ ràng buộc cụm từ và ranh giới từ, xử lý dấu ngoặc cong trong chỉ mục. Tái sử dụng quy tắc tách câu khi đầu vào không dấu. Ưu tiên các cặp từ liền nhau và đoạn khớp dài khi tìm câu hỏi tự nhiên. Tách yêu cầu thao tác khỏi nội dung điều khoản.
- Gắn một câu với một đoạn khi diễn giải cụm, thử lại có giới hạn nếu mô hình bị từ chối. Không dùng ý đạt của đoạn khác để chấp nhận câu thiếu điều kiện. Giữ nguyên kiểm soát truy cập và bộ lọc hiệu lực.
- Ghép chuỗi số liệu theo nhãn hàng, đối tượng, năm và đơn vị. Không lấy số thứ tự của tiêu đề làm chỉ tiêu. Truyền số liệu đã tính cho mô hình, kiểm tra số phát sinh và giữ đúng định dạng tệp. Không cài sẵn tên trường, số hiệu, điểm hay từ điển theo bộ thử.
- Bản cuối qua Ruff, mypy, kiểm tra kiến trúc, cặp migration, đường dẫn và hợp đồng OpenAPI. Lệnh pytest mặc định có 1.049 ca đạt, 100 ca bỏ qua theo cấu hình. Khi bật PostgreSQL thử nghiệm, lần chạy toàn bộ trong quá trình sửa có 1.146 ca đạt, 2 ca bỏ qua vì thiếu tệp báo cáo và PDF kiểm thử. Sau các sửa cuối đã chạy lại 108 ca liên quan trên PostgreSQL, tất cả đạt. Các lượt chạy có ca trùng nhau, không cộng dồn. Còn một cảnh báo thư viện về tên cũ của BlockingPortal.
- Đã khởi động lại app thử trên cổng 8000 với kho evidence_audit_700. Kiểm tra lại màn hình mặc định sau khởi động thấy tùy chọn bao gồm văn bản hết hiệu lực đang tắt.
