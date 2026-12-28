# Kiểm thử diễn giải trên CPU và bốn lỗi trong báo cáo ngày 28/12/2026

Đã tái hiện và kiểm tra lại các ca ở mục 7.3 của báo cáo người dùng gửi. Các kết quả dưới đây là số đo trên tài liệu thử công khai. Một số tệp chứa số liệu mô phỏng. Việc đối chiếu với kho không xác nhận hiệu lực pháp lý hay tính chính thức của số liệu.

## 1. Thời gian chờ diễn giải trên tập rộng

Chạy Edge bằng Playwright, đăng nhập vai trò chuyên viên, tìm chính xác cụm từ rồi bấm **Diễn giải AI**. Đo từ lúc bấm đến khi trình duyệt nhận phản hồi HTTP của yêu cầu diễn giải, chưa cộng thời gian vẽ lại màn hình. Hai bản chạy trên cùng máy Intel Core 5 210H, 8 nhân, 12 luồng, Ollama chạy CPU, Qwen 3.5 4B, ngữ cảnh 4.096 token. Hai lần đo đầu ở mỗi phiên bản được so theo từng truy vấn. Tải nền và trạng thái mô hình trong bộ nhớ có thể khác nhau.

| Truy vấn | Văn bản / đoạn tìm được | Lượt đầu trước sửa | Lượt đầu sau sửa | Giảm | Chạy lại sau sửa |
|---|---:|---:|---:|---:|---:|
| cấp hộ chiếu phổ thông | 39 / 44 | 65,083 giây | 20,986 giây | 67,8% | 9,301 giây |
| cải cách hành chính | 35 / 106 | 55,706 giây | 32,412 giây | 41,8% | 20,539 giây |

Đo lại bản trước sửa trong đợt này. Cùng bản sao kho có 723 tài liệu, 725 phiên bản và 42.326 nút. Nội dung và liên kết nguồn khớp kho ban đầu. Phạm vi được phép sau lọc là 720 tài liệu. Tổng số kết quả và thứ tự 10 văn bản trang đầu giống nhau cho từng truy vấn. Chưa kiểm thứ tự các trang còn lại.

| Đối chiếu trong app | Trước | Sau |
|---|---|---|
| Hộ chiếu, lượt đầu | 2/3 ý khớp, 1 cần xem lại. Đã đọc 1/5 văn bản được chọn | 3/3 ý khớp, 0 cần xem lại. Đã đọc 3/3 văn bản được chọn |
| Cải cách hành chính, lượt đầu | 2/4 ý khớp, 2 lạc đề. Đã đọc 1/28 văn bản được chọn | 2/2 ý khớp. Đã đọc 2/27 văn bản được chọn. Hai câu chép lại nguồn bị loại |
| Cải cách hành chính, bấm **Diễn giải tiếp** | Chưa đo thêm lượt này trên bản cũ | Thêm 14,028 giây. Lũy kế 3/3 ý khớp, đã đọc 5/58 đoạn thuộc 3/27 văn bản. Còn 24 văn bản |

**Độ phủ thay đổi.** Bản trước dùng bốn lượt gọi trong 222,279 giây để xử lý 9 đoạn từ 5 văn bản cho câu hỏi hộ chiếu. Khi đọc đến văn bản thứ ba, hai câu về hiệu lực sau 45 và 15 ngày còn lẫn vào câu trả lời. Bản mới giữ các kết quả tìm kiếm, tách 7 đoạn khớp gián tiếp khỏi phần diễn giải, ưu tiên nội dung trực tiếp và dùng 3 đoạn từ 3 văn bản sau chọn lọc, gộp trùng. Điều kiện “nếu còn thời hạn” được giữ lại. Thời gian tiết kiệm bao gồm thay đổi lượng nội dung gửi cho mô hình. Không suy rộng thành tốc độ sinh token hoặc thời gian đọc hết toàn bộ 39 hay 35 văn bản.

**Kiểm tra căn cứ.** Đã kiểm tra từng đoạn trong danh sách bằng chứng trả về của 10 lượt đo với văn bản gốc trong kho, điều kiện nguồn đã duyệt và hàm kiểm tra liên kết nguồn. Không có sai khác nguyên văn. Đây là kiểm tra bằng chứng, chưa đủ để khẳng định mọi suy luận đều đúng. Một câu do bản trung gian ghép nội dung hai phía của phần trong ngoặc kép đã được phát lại với cùng đoạn nguồn. Bộ kiểm tra mới gắn cờ cần đối chiếu. Ứng dụng vẫn cảnh báo khi hiệu lực chưa xác minh hoặc nguồn là OCR.

**Cách sửa.** Dùng cụm từ và ngữ cảnh ngay trong tập kết quả để ưu tiên đoạn trực tiếp, rút gọn đầu vào và đầu ra theo mã căn cứ, kiểm tra lại từng ý, trả lượt đầu khi có nội dung và giữ nút đọc tiếp. Kiểm tra điều kiện cuối dòng và ranh giới trích dẫn. Không gắn câu trả lời, số hiệu, mã tệp hoặc từ điển chủ đề vào logic xử lý.

**Kiểm tra mô hình bổ sung.** Chế độ tìm chính xác chỉ dùng kênh chính xác. Với tìm ngữ nghĩa bật xếp hạng lại cho cùng truy vấn hộ chiếu, Qwen3 Embedding 0.6B trả 200 ứng viên. Qwen3 Reranker 0.6B xếp lại 40 trong 198 kết quả, tương ứng 15 đoạn khác nhau. Khâu xếp lại mất 16,930 giây trên tổng 19,501 giây. Lượt này có tải nền từ kiểm thử khác và không dùng để kết luận mức tăng tốc riêng của reranker.

[Số liệu 10 lượt](so-sanh.csv) · [Hộ chiếu trước](before1.txt) · [Hộ chiếu sau](final.txt) · [Cải cách trước](other-before.txt) · [Cải cách sau](other-final.txt) · [Lượt đọc tiếp](other-final-more.txt)

## 2. Các lỗi tái hiện từ báo cáo người dùng

Kho 720 tài liệu không có báo cáo GRDP. Sau khi đo phần 1, tôi bổ sung riêng trang 1 của ba PDF Hà Nội quý I, II, III năm 2025 vào bản sao PostgreSQL để thử tìm và tổng hợp từ kho. Đây là dữ liệu thử theo trang, chưa thử toàn bộ quy trình nạp và duyệt các PDF này vào kho. Luồng tệp máy tính sử dụng các PDF đầy đủ. Dữ liệu máy chủ đang dùng không bị thay đổi.

### Tìm chính xác có dấu gạch chéo

Trước đây, bộ tách từ loại dấu phân cách trong khi PostgreSQL lưu một số cụm như I/2025 thành một từ. Ngoài ra, nhận diện số hiệu có thể lấy cả văn bản thay cho đoạn chứa cụm. Bản sửa giữ dấu trong điều kiện tìm, đối chiếu lại ranh giới trên nội dung và tô sáng cả ký hiệu cuối. Chế độ chính xác với các cụm này không tự hạ xuống tìm đủ từ.

| Ca thử | Trước | Sau |
|---|---|---|
| GRDP quý I/2025 của Hà Nội ước tăng 7,41% | API cũ trả 1 tài liệu theo từ khóa. Màn hình tìm chính xác trả 0 | Hai đường đều trả đúng quý I trang 1. API báo `exact_phrase`, vùng [738, 779) khớp nguyên cụm đến hết % |
| Thay quý I bằng quý III, giữ số 7,41% | 0 | 0 |
| cấp/hộ chiếu | API gắn nhầm 46 văn bản là khớp cụm dù thiếu dấu / trong đoạn | 0 |
| Luật số 59/2024/QH15 | 0 | 5 tài liệu chứa cụm được dẫn |
| Câu đối chứng ngày hiệu lực viết bằng chữ | Đúng trang 2 | Vẫn đúng trang 2 |

Đã thử thêm ngày tháng, tỷ lệ, số hiệu, dấu phẩy thập phân, ngày gạch ngang và trường hợp số khác trên PostgreSQL hoặc kiểm thử bộ phân tích. [Kết quả API](truy-van.csv) · [Màn hình tìm](latest-app.png)

### Quét mâu thuẫn thẩm quyền

Chạy bộ phát hiện theo quy tắc trực tiếp trên hai PDF Hà Nội quý I và II năm 2025. Mỗi tệp tạo 37 nút, còn 68 nút sau lọc. So sánh cùng bộ lọc, không dùng AI để phán quyết mâu thuẫn.

| Phạm vi | Trước | Sau |
|---|---|---|
| Chủ đề tăng trưởng GRDP | 5 cặp giao nhau và 5 cảnh báo thẩm quyền giả | Giữ 5 cặp giao nhau, 0 cảnh báo thẩm quyền |
| Không lọc chủ đề | 9 cặp giao nhau và 4 cảnh báo thẩm quyền giả | Giữ 9 cặp giao nhau, 0 cảnh báo thẩm quyền |

Chỉ so cơ quan đứng ở vai trò chủ thể và có hành động được giao tương ứng, giữ các thành phần về phạm vi và kỳ. Không suy từ tên trong nguồn tham khảo hoặc từ một từ chung. Ca đối chứng hai cơ quan khác nhau cùng được giao cấp phép hoặc phê duyệt vẫn được phát hiện. Quy tắc ưu tiên độ chính xác, có thể bỏ sót hai nhiệm vụ tương đương được diễn đạt khác nhau. Chưa đánh giá bộ sàng lọc mâu thuẫn bằng AI.

### Bảng PDF có lớp chữ

Bộ đọc trong tiến trình xử lý tệp báo cáo dùng tọa độ chữ và khung ô PDF trước khi thử tách văn bản phẳng. Các dòng xuống hàng trong cùng ô được ghép lại, ô trống giữ vị trí. Đơn vị lấy trong ô giá trị. Không sửa lớp chữ gốc của kho.

| Bảng đầu | Trước | Sau |
|---|---|---|
| Hà Nội quý I/2025, trang 2 | 4/6 hàng, một số đơn vị và phần trong ngoặc sang ghi chú | 6/6 hàng, 3 cột. Giữ 1,05 tỷ USD, 7,3 triệu lượt, gần 80.000 học sinh và dòng mô tả bằng chữ |
| Hà Nội quý II/2025, trang 2 | Lấy số 6 trong nhãn “6 tháng” làm giá trị | 6/6 hàng, 3 cột. Đúng 355.000 tỷ đồng và 2,15 tỷ USD |
| TP.HCM quý I/2025 | 1/5 hàng, giá trị đầu bị cắt thành “cao” | 5/5 hàng, giữ cả nhận xét và mức ước khoảng 7,5% |

Đã xuất bảng đầu của 16 PDF. Với 8 cặp PDF và DOCX TP.HCM, 44/44 hàng, 132/132 ô dữ liệu và các tiêu đề giống nhau sau chuẩn hóa khoảng trắng. Tám PDF Hà Nội có 50 hàng trong bảng đầu. Chỉ kiểm thủ công các lỗi đã nêu, không có bản Word đối chứng từng ô cho Hà Nội. Chưa chứng nhận những bảng có ô gộp phức tạp, nối qua nhiều trang hay không kẻ khung. Đầu vào scan bị nghiêng, thiếu hoặc sai chữ nằm ngoài phạm vi lần này.

[Bảng kết quả từng hàng và đơn vị](doi-chieu-bang.csv)

### So sánh hai quý cùng năm

Câu ngắn và câu dài trong báo cáo trước đây đều báo thiếu căn cứ. Bản sửa nhận diện cặp quý cùng năm, nhóm theo chỉ tiêu, chủ thể và đơn vị, kiểm tra bảng cho phép tính độc lập với giới hạn đầu vào của AI. Với nguồn dạng văn xuôi, yêu cầu chỉ tiêu và kỳ thể hiện trong căn cứ.

* Hai PDF tải lên và hai bản ghi trang 1 trong kho thử đều cho **8,13% − 7,41% = 0,72 điểm phần trăm**. Cả hai câu hỏi đều có hai căn cứ. Tệp tải lên dẫn bảng 1 trang 2, bản ghi trong kho dẫn nội dung trang 1.
* Trích nhanh trên tệp tải lên mất 0,1 giây. Khi có Qwen, bản trung gian chạy 166 giây nhưng thiếu căn cứ. Sau khi gửi phép tính đã đối chiếu để AI diễn giải, hai lượt mất 8,7 và 5,2 giây. Đây là thời lượng của máy chủ sau khi tải và phân tích tệp, có khác biệt tải nền. Mốc 166 giây thuộc bản trung gian.
* Chỉ cung cấp quý I thì hệ thống báo thiếu căn cứ. Các ca thay đơn vị, chỉ tiêu hoặc chủ thể không tạo phép so sánh quý. Đối chứng quý I/2025 và quý I/2026 vẫn ra 0,46 điểm phần trăm và tăng ước tính 43.000 tỷ đồng.

[Câu hỏi, công thức và từng căn cứ](doi-chieu-phep-tinh.csv) · [Báo cáo AI trên PDF](end-ai.png) · [Báo cáo từ kho thử](sys-long.png)

## 3. Kiểm tra cuối

* **Mặc định hết hiệu lực vẫn tắt** trên cả bản sao và app sau khi khởi động lại. Tìm theo số hiệu 45/2013/QH13 và 11/2015/TT-BCA đều không trả văn bản. Trạng thái chưa xác minh được hiển thị riêng. [Bộ lọc khi mở app](installed-default.png)
* Đạt Ruff, mypy, kiến trúc, cặp migration, quy tắc đường dẫn, hợp đồng OpenAPI và kiểm tra khoảng trắng Git. Pytest toàn backend có **1.046 đạt, 100 bỏ qua**, một cảnh báo tương thích Starlette/AnyIO. Nhóm liên quan có PostgreSQL riêng **94 đạt**. Hai nhóm có phần trùng nhau, không cộng dồn.
* Đã dừng máy chủ phụ, xóa hai cơ sở dữ liệu tạm, bản sao lưu tạm và khóa đăng nhập thử. App tại cổng 8000 đã khởi động lại và trả HTTP 200. Không nạp bộ báo cáo GRDP vào kho đang dùng.
