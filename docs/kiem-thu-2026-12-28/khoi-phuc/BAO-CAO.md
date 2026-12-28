# Kiểm thử khôi phục nguồn, trích dẫn và tốc độ CPU

Ngày 28/12/2026 · [Ứng dụng thử](http://127.0.0.1:8000/) · [Báo cáo kỳ trước](../sau-sua/BAO-CAO.md)

**Đủ 723/723 PDF, có 90 tệp gốc tìm lại được và 442 bản TXT phục dựng.** Cả 2.601 đoạn qua nhiều trang đã đối chiếu được với nguồn. Mặc định vẫn loại văn bản hết hiệu lực. Các tài liệu là dữ liệu công khai phục vụ kiểm thử, gồm cả dữ liệu tổng hợp. Kết quả sau đây đánh giá phần mềm trên kho thử.

## 1. Khôi phục tệp trên ổ D

| Kiểm tra trên kho thử | Trước | Sau |
|---|---:|---:|
| Tài liệu có PDF đúng SHA-256 | 191/723 | 723/723 |
| Thiếu PDF | 532 | 0 |
| Đoạn qua nhiều trang qua được hàm kiểm tra nguyên văn | 1.163/2.601 | 2.601/2.601 |
| Đoạn đúng hai trang hợp lệ sau sửa | | 2.267/2.267 |
| Tất cả các đoạn hợp lệ sau sửa | | 42.326/42.326 |

- Đã duyệt 707.459 tệp, băm 11.698 ứng viên, trong đó có 2.564 mục trong ZIP. Phạm vi có 101 ZIP. Có 1.443 lỗi truy cập, đường dẫn hoặc đọc dữ liệu, một số RAR không xem hết được. Chưa thể loại trừ khả năng còn bản khác ở vị trí chưa đọc được.
- Trong 532 tài liệu, tìm được **64 DOC, 10 DOCX và 16 PDF gốc** từ kho bản sao `probe-portable-clone`. Đã kiểm tra lại từng mã băm khi đưa vào kho. Tính cả tài liệu trước đó đã có PDF, có 167 tệp Word riêng biệt khớp mã băm nguồn.
- **442 TXT** thuộc nhóm dữ liệu tổng hợp. Đã ghép lại văn bản từ nội dung trang, chuyển đổi bằng bộ chuyển đổi của ứng dụng và chỉ nhận khi PDF sinh ra trùng SHA-256 đã ghi. Đủ 442/442. Không có mã băm TXT ban đầu để xác nhận mã hóa, xuống dòng và từng byte. Đã tách các TXT này vào thư mục riêng, không gán dấu xác minh tệp gốc.
- Tất cả 725 phiên bản đã đối chiếu lại với 723 PDF riêng biệt. [Danh mục từng tệp](file:///D:/RAG/evidence-dev/EvidenceRAG/data/khoi-phuc-1228/Danh-muc-532.csv) chứa đường dẫn tương đối, kết quả và mã băm. Tệp được sao chép ra bên cạnh danh mục để có thể mở theo tên, tách khỏi kho bất biến của ứng dụng.
- [Tài liệu thiếu tệp gốc](txt-view.png) có nút xem PDF chuyển đổi. Tải thử tệp Word từ kết quả hỏi về hộ chiếu trả đúng mã băm nguồn. [PDF dung lượng 64.935.613 byte](large-view.png) mở được với mức đọc 64 MiB của máy chủ thử. Giới hạn tải tệp mới vẫn là 32 MiB.

## 2. Đoạn nối trang

[Tiện ích sửa liên kết](../../../scripts/repair_missing_page_spans.py) mặc định chỉ thống kê. Đã chạy trên bản sao trước, sau đó áp dụng cho kho dữ liệu thử. Công cụ yêu cầu nguồn công khai đã duyệt, có chứng cứ nguồn và PDF khớp mã băm. Chỉ nối phần khớp nguyên văn có vị trí xác định theo thứ tự trang.

Đã bổ sung **1.590 liên kết đoạn nguồn** cho 1.438 đoạn thuộc 146 phiên bản. Không đổi văn bản, mã đoạn, liên kết đầu tiên hay trạng thái hiệu lực. Dấu kiểm tra trên 42.326 bộ mã đoạn, nội dung và liên kết đầu tiên giống nhau trước và sau. Có nhật ký theo phiên bản. Chạy lại còn 0 ứng viên.

Thử tìm “02 ảnh mới chụp” trả 8 điều khoản thuộc 4 văn bản. Với Điểm a khoản 1 Điều 2 của 08/2009/TTLT_BCA-BNG, 12 ký tự đầu ở trang 1, tiếp theo là một dấu xuống dòng và 1.511 ký tự ở trang 2. Giao diện [ghi đúng trang 1–2](range.png), mở rộng đủ 1.524 ký tự và [mở PDF ở trang 2 trên 7](page2.png), nơi có cụm cần tìm. [Màn hình rộng 390 px](mobile2.png) không tràn ngang, nhận tiêu điểm và mở được bằng Enter khi bật giảm chuyển động.

## 3. Đo tốc độ xếp hạng

Máy dùng Intel Core 5 210H, 8 nhân, 12 luồng. Ollama báo cả ba mô hình dùng 0 byte VRAM. Dùng Qwen **qwen3.5:4b**, **qwen3-embedding:0.6b**, **qwen3-reranker:0.6b** tại máy. Đo cùng cụm “cấp hộ chiếu phổ thông” trong phạm vi 720 tài liệu được phép, với rerank bật riêng cho bài đo.

| Lần đo | Riêng rerank | Toàn bộ tìm kiếm |
|---|---:|---:|
| Giao diện kỳ trước | 34,33 giây | 35,11 giây |
| Giao diện lần này | 15,63 giây | 18,22 giây |
| Dịch vụ trước tối ưu, 1 lượt | 28,65 giây | 33,71 giây |
| Dịch vụ sau tối ưu trước sửa liên kết, trung vị 3 lượt | 7,71 giây | 8,63 giây |
| Dịch vụ sau sửa liên kết, trung vị 3 lượt | 5,01 giây | 6,13 giây |
| Dịch vụ bản cuối, trung vị 3 lượt | 5,46 giây | 5,93 giây |

Lượt giao diện giảm **54,5%** ở riêng rerank. Thời gian chịu ảnh hưởng của tải CPU và trạng thái nạp mô hình. [Số đo từng lượt](rerank.csv) tách các giai đoạn. Không dùng trung vị lượt lặp để cam kết thời gian cho mọi truy vấn.

Trước và sau đều có 200 ứng viên embedding, độ tương đồng cao nhất 0,7635, 59 văn bản, 198 điều khoản, gồm 165 trực tiếp, 3 liên quan và 30 một phần. Giao diện mặc định hiện 46 văn bản. Đã xếp lại đủ 40 đoạn, chỉ chấm 15 nội dung khác nhau có cùng tiêu chuẩn so khớp toàn văn và nhãn. Việc dùng chung điểm chỉ diễn ra trong một yêu cầu sau khi lọc quyền. Truy vấn có số hoặc cấu trúc riêng được giữ tách biệt. Không dùng danh sách tên văn bản hay từ điển riêng của bộ thử.

Vị trí đầu vẫn thuộc 08/2009/TTLT_BCA-BNG. Các lượt sau sửa liên kết trùng tập 10/10 và 40/40 mã đoạn đầu so với mốc trước tối ưu. Đây là so sánh tập kết quả, chưa đo độ chính xác bằng nhãn độc lập. Nếu mọi đoạn đều khác nhau thì lợi ích từ gộp đoạn trùng sẽ thấp hơn.

## 4. Thử lại luồng công việc trên Edge

Đăng nhập bằng tài khoản thử cùng vai trò trên bản sao PostgreSQL của kho thử. Không đổi mật khẩu trong kho chính. Lượt tìm kiếm và hỏi đáp dùng dữ liệu sau khi sửa liên kết. Máy chủ thử được khởi động lại sau khi cập nhật mã.

| Luồng | Kỳ trước | Lần này |
|---|---|---|
| Tìm chính xác “cấp hộ chiếu phổ thông” | 4 văn bản, 9 điều khoản trong phạm vi 189 văn bản | 39 văn bản, 44 điều khoản trong phạm vi 720 văn bản. Hai phạm vi khác nhau nên không suy ra mức tăng độ chính xác |
| [Hỏi về cải cách hành chính](hc.txt) | 17 căn cứ, 6 văn bản nêu trực tiếp. Có cảnh báo bị loại nguồn | 17 căn cứ, 8 văn bản nêu trực tiếp. Không còn cảnh báo thiếu tệp trong lượt này |
| [Hỏi về cấp hộ chiếu ở nước ngoài](tt-confirmed.txt), lọc Thông tư liên tịch | 4 căn cứ, 5/5 ý khớp. Thiếu Điểm a khoản 1 Điều 2 trong nguồn trích | 4 căn cứ, 4/4 ý khớp. Đã dẫn được cả Điểm a và Điểm b khoản 1 Điều 2. Tác vụ AI khoảng 54 giây |
| [Diễn giải cụm tìm kiếm](explain-fixed.txt) | 1/1 ý, 1/3 văn bản trong phạm vi cũ | 4/6 ý khớp, 2 ý cần kiểm tra. Đã xử lý 3/5 văn bản và 4/9 điều khoản, còn 2 văn bản. Hai ý liên quan đến thời điểm hiệu lực không trực tiếp trả lời nội dung tìm |
| [So sánh 43 và 42/VBHN-BCA](same.txt) | 247 mục, 62 thay đổi tác động lớn | 256 mục gồm 103 chỉ ở B, 119 chỉ ở A, 32 sửa nội dung, 2 đổi vị trí. 66 mục tác động lớn. Nút xem thêm tăng từ 40 lên 80 |
| So sánh hai luật 31 và 43/2024/QH15 | Cảnh báo toàn văn quá lớn, 11 mục khi chọn Điều 252 và Điều 1 | Vẫn có giới hạn toàn văn, phạm vi hai điều trả 11 mục |
| [TXT Luật 43/2024/QH15](txt.txt) | Lấy được cơ quan, ngày ban hành | 4/4 ý, có Quốc hội và 29/06/2024 |
| [Kết hợp tệp TXT và nguồn trong kho](mixed.txt) | 9/9 ý | 9/9 ý. Đã chờ kết quả tìm nguồn xuất hiện rồi chọn 43/VBHN-BCA |
| Hai PDF Hà Nội, [trích nhanh](quick2.txt) và [AI](ai2.txt) | 32/32 ý, 0,2 giây và 11,7 giây | 32/32 ý, 0,5 giây và 16,9 giây. Số liệu giữ nguyên. Thời gian tăng trong lần chạy này |
| [Tổng hợp nhiều lĩnh vực](wide2.txt) | 34/34 ý | 34/34 ý, 0,4 giây |
| [Hai bảng scan](scantable.txt) | Có cảnh báo OCR | 6/6 ý, 4/4 số và 2/2 phép tính đúng. Cảnh báo kiểm tra ảnh gốc vẫn hiển thị |

Đối chiếu từng ô trên bảng trang 2 của hai PDF và trang 1 của bản scan cho cùng kết quả. Tăng trưởng GRDP từ 7,41% lên 7,87% tương ứng **+0,46 điểm phần trăm**. Thu ngân sách ước 172.000 và 215.000 tỷ đồng tương ứng **+43.000 tỷ đồng ước tính**. [Thời gian báo cáo](bao-cao.csv) lấy từ máy chủ, không tính tải tệp và nhận dạng ảnh. Các giá trị 0,0 giây là kết quả đã làm tròn.

**Những lỗi gặp khi thử lại.** Bản trung gian không ghép được nhãn viết đầy đủ ở kỳ đầu với chữ viết tắt ở kỳ sau. Đã sửa cách đối chiếu theo chữ cái đầu của cụm từ duy nhất trong câu hỏi, kiểm tra lại đơn vị và kỳ. Hai lần diễn giải tìm kiếm chưa nhận được câu trả lời hợp lệ khi gửi chung ba văn bản. Sau khi chia lượt theo độ dài và giữ nguyên các đoạn của cùng tài liệu, tác vụ trả kết quả sau khoảng 80 giây. Không tự coi các ý bị cảnh báo là đã xác minh.

**Phạm vi OCR.** Với 5 PDF scan đã dùng kỳ trước, số hiệu đúng 5/5, ngày đọc trực tiếp tăng từ 2/5 lên 3/5. Hai ngày không rõ được để trống và cảnh báo. Không lấy ngày từ danh mục tệp hay bảng đáp án. Theo yêu cầu mới, không tiếp tục sửa đầu vào nghiêng, mờ, thiếu hoặc sai chữ. Các trang này dành cho khâu kiểm duyệt.

## 5. Hiệu lực và kiểm tra kỹ thuật

[Mặc định trên cổng 8000](installed-default.png) vẫn tắt tùy chọn bao gồm văn bản hết hiệu lực. [Bảy lượt kiểm tra](hieu-luc.csv) cho kết quả như kỳ trước. Với 45/2013/QH13 và 11/2015/TT-BCA, mặc định trả 0 văn bản, khi chọn lịch sử trả 1 văn bản mỗi truy vấn. Với mốc thử 31/07 và 01/08/2024, 45/2013/QH13 chuyển từ 1 sang 0. Chuỗi không tồn tại trả 0. Không thay đổi trạng thái xác minh hiệu lực.

- 7 kiểm tra bắt buộc đạt, gồm Ruff, mypy, pytest, kiến trúc, migration, đường dẫn và hợp đồng OpenAPI. Pytest mặc định có 1.035 ca đạt, 100 ca bỏ qua.
- Lượt đầy đủ có PostgreSQL trước lần điều chỉnh cuối về diễn giải có 1.132 ca đạt và 2 ca bỏ qua do thiếu tệp mẫu. Sau điều chỉnh, 83 ca liên quan đạt với cấu hình PostgreSQL. Có cảnh báo thư viện Starlette về AnyIO.
- Giao diện đã build, kiểm tra ESLint và 203/203 kiểm thử trên 33 tệp đạt. Dùng bản sao mã giao diện và bộ phụ thuộc có sẵn cùng phiên bản vì liên kết tới TypeScript trong thư mục làm việc bị thiếu. Có cảnh báo dung lượng gói JavaScript.
- Các tỷ lệ khớp ý là kiểm tra tự động với nguồn trong kho thử. Chúng không xác nhận tính đúng đắn pháp lý của nội dung, cũng không thay thế việc duyệt tài liệu đầu vào.

