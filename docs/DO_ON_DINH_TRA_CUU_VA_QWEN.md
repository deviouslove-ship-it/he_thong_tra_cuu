# Tốc độ tra cứu trong lúc đọc bảng và kiểm tra Qwen

Ngày 27/12/2026, dự án gốc `he_thong_tra_cuu` trên Windows 11, CPU Ryzen 9 6900HX. Đây là lần kiểm tra tiếp theo của [báo cáo trước](TOI_UU_DO_TRE_OCR_BANG.md).

**Chưa đạt giới hạn 5% ở tất cả các vòng.** Trong hai đợt xác nhận cuối, 6/8 vòng đạt cả hai tiêu chí, 6/8 vòng đạt tìm kiếm và 7/8 vòng đạt hỏi đáp trực tiếp. Số đo khi Qwen tạo tổng quan được báo riêng bên dưới.

## Kết quả chính trên Chrome

Tổng hợp [đợt 05](../evaluation/reports/scan_stability_20261227/stability-05.jsonl) và [đợt 06](../evaluation/reports/scan_stability_20261227/stability-06.jsonl) cùng mã nguồn và vị trí thư viện, đảo thứ tự thử. Mỗi chế độ có 200 cặp thao tác hợp lệ, trong đó 100 cặp truy vấn đúng PDF scan có bảng. P95 dưới đây tính trực tiếp trên toàn bộ mẫu thuộc từng nhóm. Đơn vị là mili giây.

| Nhóm | Thao tác | Tesseract | Có bảng | Thay đổi |
|---|---|---:|---:|---:|
| Toàn bộ | Tìm kiếm | 197,6 | 164,0 | −17,00% |
| Toàn bộ | Hỏi đáp trực tiếp | 114,5 | 131,0 | **+14,41%** |
| Riêng PDF scan có bảng | Tìm kiếm | 181,2 | 164,0 | −9,49% |
| Riêng PDF scan có bảng | Hỏi đáp trực tiếp | 98,1 | 97,8 | −0,31% |

Trung vị toàn bộ lượt tìm kiếm 65,0 → 64,5 ms và hỏi đáp 81,5 → 81,3 ms. Cả hai trung vị tương đương giữa hai chế độ. Chênh lệch nằm ở các lượt chậm. Tất cả 127 lần trích xuất trong hai đợt đều trả HTTP 200, đủ 425 sự kiện tìm kiếm tính cả 25 lượt ngoài cửa sổ đo. Không dùng dữ liệu tổng quan AI để tính các hàng trên.

## Đợt 05 trên giao diện

Tải của ổ dùng chung thay đổi trong khi đo. Một AI khác cũng dùng ổ đó. Không thay đổi hoặc dừng tác vụ kia. Chỉ đặt bản sao bộ thư viện và mô hình OCR bổ sung trên SSD nội bộ bằng biến môi trường của hai dịch vụ thử. Vẫn dùng chung kho tài liệu, PostgreSQL, bản ứng dụng và Tesseract trên ổ ban đầu. So sánh SHA-256 khớp toàn bộ 18.348 tệp trong danh sách, tổng dung lượng cả danh sách khoảng 840 MiB. Không áp dụng thiết lập này cho bản vận hành.

| Vòng | Tìm Tesseract | Tìm có bảng | Thay đổi | Hỏi Tesseract | Hỏi có bảng | Thay đổi |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 114,0 | 131,2 | **+15,09%** | 98,3 | 98,0 | −0,31% |
| 2 | 97,8 | 97,5 | −0,31% | 97,9 | 97,5 | −0,41% |
| 3 | 97,8 | 97,6 | −0,20% | 98,2 | 98,4 | +0,20% |
| 4 | 230,7 | 114,4 | −50,41% | 98,7 | 97,8 | −0,91% |
| **P95 gộp** | **197,6** | **97,8** | **−50,51%** | **98,3** | **98,3** | **0,00%** |

[P95 theo mili giây của 100 cặp mỗi chế độ](../evaluation/reports/scan_stability_20261227/stability-05.jsonl). Trung vị tìm kiếm 64,6 → 64,5 ms và hỏi đáp 81,3 → 81,1 ms. Riêng 50 cặp mỗi bên hỏi trên bảng PDF ảnh đã duyệt, p95 tìm kiếm 197,6 → 131,2 ms và hỏi đáp 82,4 → 81,6 ms. Phần trăm giảm lớn của tìm kiếm toàn đợt chịu ảnh hưởng của những lượt Tesseract chậm ở vòng 4. Không suy ra ứng dụng nhanh gấp đôi. Ở vòng 1 có chênh lệch 17,2 ms. Hai lượt quyết định p95 tìm kiếm mất lần lượt 85,4 và 107,5 ms ở bước gửi yêu cầu và nhận phản hồi trong Chrome, nên độ lệch đã xuất hiện trước lúc vẽ kết quả.

- Cả 63 lần trích xuất trả HTTP 200. Tesseract có 52 lần, trung vị 4,568 giây và p95 4,924 giây. Chế độ bảng có 11 lần, trung vị 21,552 giây và p95 55,750 giây. Thời gian trích xuất tài liệu vẫn cao hơn rõ rệt. Mục tiêu 5% áp dụng cho tra cứu khi đang trích xuất.
- Có 4 cặp dở, 1 bên Tesseract và 3 bên bảng. Nhật ký PostgreSQL có đủ 204 lượt tìm kiếm và 63 lần trích xuất. Bảy lần chờ ghi nền vượt 50 ms, không có báo lỗi ghi hay đầy hàng đợi. Tại mốc kết thúc đợt, kiểm tra toàn bộ chuỗi 2.227 sự kiện hợp lệ. Không có lượt gọi mô hình OCR AI.
- [Đợt 04](../evaluation/reports/scan_stability_20261227/stability-04-incomplete.jsonl) dùng bộ OCR trên ổ dùng chung. Dừng ở lần trích xuất bảng đầu tiên, sau 104,580 giây trả 409. Thử lại không thao tác tra cứu vẫn nhận 409 sau khoảng 108 giây. Trong một lần quan sát, tiến trình OCR mới dùng khoảng 5 giây CPU sau 43 giây chờ thực, ổ dùng chung có lúc xếp hàng 7 yêu cầu. Không tắt kiểm tra sai khác, không ghi đè bản nháp. Chưa tách được mức ảnh hưởng riêng của ổ đĩa, thời điểm đo và tải từ công việc khác.

## Đợt 06 đảo thứ tự

Mở chế độ bảng trước ở vòng đầu và giữ quy tắc đổi thứ tự theo vòng. Mỗi bên vẫn có 25 cặp hợp lệ mỗi vòng. [Mẫu Chrome đợt 06](../evaluation/reports/scan_stability_20261227/stability-06.jsonl) giữ cả các lượt dở. Đơn vị là mili giây.

| Vòng | Tìm Tesseract | Tìm có bảng | Thay đổi | Hỏi Tesseract | Hỏi có bảng | Thay đổi |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 114,1 | 97,2 | −14,81% | 98,4 | 82,4 | −16,26% |
| 2 | 130,5 | 97,3 | −25,44% | 114,9 | 98,1 | −14,62% |
| 3 | 214,0 | 97,3 | −54,53% | 147,5 | 131,4 | −10,92% |
| 4 | 147,2 | 214,2 | **+45,52%** | 130,4 | 148,6 | **+13,96%** |
| **P95 gộp** | **180,7** | **180,4** | **−0,17%** | **114,9** | **132,4** | **+15,23%** |

Riêng câu hỏi về PDF bảng, p95 tìm kiếm 164,9 → 180,4 ms (+9,40%) và hỏi đáp 113,9 → 114,2 ms (+0,26%). Cả 64 lần trích xuất trả HTTP 200. Tesseract có 51 lần, trung vị 4,625 giây và p95 7,152 giây. Chế độ bảng có 13 lần, trung vị 20,491 giây và p95 24,273 giây. Có 21 lượt dở. Đủ 221 sự kiện tìm kiếm và 64 lần trích xuất trong nhật ký, chuỗi 2.566 sự kiện hợp lệ, không có lỗi xả hàng đợi hay bỏ sự kiện do đầy và không gọi OCR AI.

Trong vòng 1, ca số 15 (đánh số từ 0) phía Tesseract vẽ xong muộn 1,1 ms so với lúc trích xuất kết thúc. Giữ bản ghi này nhưng loại khỏi thống kê, chạy bù đúng ca đó cuối đợt bằng cùng thao tác khi OCR đang chạy. Dòng bù có `supplemental=true`. Trước khi bù, 24 cặp cho p95 tìm kiếm 114,1 ms và hỏi đáp 98,2 ms. Đã sửa bộ đo để đối chiếu thời điểm cuối cùng sau khi nhận phản hồi trích xuất và tự thử lại ngay khi có ranh giới như vậy.

## Qwen 3.5 4B và câu hỏi mở

Trong [lần thử cuối](../evaluation/reports/scan_stability_20261227/qwen-03.jsonl), Chrome gửi 4 câu mở × 2 chế độ. Cả 8 lần trích xuất kèm theo trả HTTP 200. Sáu lần thực sự gọi Qwen, **không lần nào quá giờ**. Bốn lần có tổng quan được hiển thị kèm nguồn, hai lần mô hình bị từ chối khi kiểm chứng. Hai lần còn lại không tìm thấy căn cứ nên không gọi mô hình. Không tính thông báo dự phòng là một câu trả lời thành công.

| Câu hỏi | Tesseract | Có bảng | Kết quả |
|---|---:|---:|---|
| Chức năng của cơ quan trong tài liệu | 36,15 giây | 44,69 giây | +23,61%. Hiển thị 5 và 7 trích dẫn. Ở chế độ bảng còn 3 ý cần đối chiếu. |
| Nhiệm vụ và quyền hạn | 32,05 giây | 35,27 giây | +10,04%. Cả hai có 7 trích dẫn. Còn 3 và 4 ý cần đối chiếu. |
| Hỏi ngắn về số liệu kỳ này của Tỉnh C | Không gọi | Không gọi | Không tìm thấy căn cứ trong phạm vi hai tài liệu. |
| Hỏi về cùng ô, kèm tên bảng | 8,72 giây đến thông báo | 7,39 giây đến thông báo | Tìm đúng tài liệu, Qwen có phản hồi, dịch vụ trả trạng thái `rejected` trong nhật ký mô hình. Giao diện hiển thị căn cứ thay cho diễn giải. |

Với hai câu hỏi có tổng quan, căn cứ ban đầu hiện sau 397,6–462,8 ms. Đo từ lúc bấm khi OCR đang chạy. Ở Tesseract, OCR đã xong trước khi tổng quan xuất hiện. Ở chế độ bảng, OCR vẫn đang chạy. Cỡ mẫu nhỏ, nội dung và độ dài đầu ra thay đổi. Chưa chứng minh được mức tăng tối đa 5% cho tổng quan AI. Thời gian đến thông báo bị từ chối không được dùng làm thời gian trả lời.

Câu hỏi nêu số hiệu tài liệu bảng trả được nguyên trích đoạn có dòng chứa `0012 | 12,5%`. Câu mở thiếu số hiệu vẫn có thể không ra kết quả. Một lần kiểm tra giao diện với câu hỏi có tên bảng cho thấy bộ lọc cũ bỏ cả hàng vì có nhiều dấu phân cột. Sau chỉnh sửa, Qwen đã nhận được nội dung hàng. Một số câu diễn giải có số đúng nhưng chứa nhiều từ ngoài phần trích, không đạt kiểm tra hỗ trợ. Không hạ ngưỡng để ép hiện kết quả.

### Vì sao tách các lượt thăm dò

- Trước chỉnh sửa có 3 sự kiện `timeout` ở khoảng 120 giây. Khi mới chuyển sang API gốc, một lượt trả nội dung không phân tích được. Sau khi ràng buộc JSON, [4 lượt thăm dò](../evaluation/reports/scan_stability_20261227/qwen-pilot.jsonl) hiện được tổng quan kèm nguồn trong 37,48–46,76 giây.
- [Đợt Qwen 01](../evaluation/reports/scan_stability_20261227/qwen-01.jsonl) có 2 lần trích xuất bị từ chối với 409. Bộ đo lúc đó chưa tách trạng thái không tìm thấy căn cứ, nên thiếu kết quả cho hai lần hỏi ngắn về bảng.
- [Đợt Qwen 02](../evaluation/reports/scan_stability_20261227/qwen-02-invalid.jsonl) có một lần 409 và công cụ đọc trạng thái khi nút kích hoạt vừa xuất hiện, trước lúc tự động sinh câu trả lời. Loại cả đợt khỏi so sánh tốc độ. Đã sửa công cụ để chờ kết quả được vẽ hoặc hiển thị thiếu căn cứ. Đợt đo cuối chạy riêng với bộ kiểm thử tự động đã kết thúc.

## Cách kiểm tra

- Đo trên Windows bằng Chrome thật chạy ẩn qua Playwright. Hai dịch vụ HTTPS cục bộ cùng mã nguồn, cùng PostgreSQL thử và cùng thiết lập bảo mật. Một dịch vụ dùng Tesseract, dịch vụ còn lại bật PaddleOCR và SLANet Plus. Không chặn hay giả lập phản hồi. Không sửa phiên bản đã duyệt trong kho đang sử dụng.
- Người biên tập mở hai bản nháp tương ứng của cùng PDF, chọn **Trích xuất lại PDF gốc**. Chuyên viên đăng nhập ở phiên riêng, gõ nội dung và bấm **Tìm kiếm** hoặc **Tra cứu**. Đo từ sự kiện bấm thật trong Chrome đến khi kết quả khớp hiển thị qua hai khung hình. Kiểm tra số hiệu, nội dung trích nguyên văn và nút mở căn cứ. Trong từng lần OCR kiểm tra cả phản hồi thành công lẫn dấu hiệu có hoặc không có bảng trên bản nháp.
- Mỗi chế độ có 4 vòng × 25 cặp, đảo thứ tự theo vòng. Mỗi cặp gồm một lượt tìm kiếm toàn diện và một lượt hỏi đáp trực tiếp. Mười trường hợp luân phiên gồm năm câu trên văn bản và năm câu trên PDF ảnh có bảng đã duyệt. Mỗi ca có 10 lần ở mỗi chế độ. Không ấn định kết quả của ứng dụng từ những dữ liệu này. Câu hỏi và đáp án dùng để đối chiếu chỉ nằm ở [bộ dữ liệu thử](../evaluation/fixtures/scan_ocr.json).
- Chỉ tính cặp có cả hai thao tác nằm trọn trong khoảng trích xuất. Giữ cả cặp dở trong dữ liệu gốc và lặp lại cùng câu ở lần trích xuất kế tiếp. Không loại các mẫu chậm đủ điều kiện. Lần đo đầu dừng sau 15 cặp vì trình duyệt khôi phục từ khóa cũ từ URL. [Mẫu bị dừng](../evaluation/reports/scan_stability_20261227/stability-01-incomplete.jsonl) không tính vào hai đợt hoàn chỉnh. Đã mở lại màn hình tìm kiếm không mang theo từ khóa cũ trước khi lặp.
- P95 là số thứ `ceil(0,95 × n)` sau khi sắp xếp tăng dần. Trong 25 lượt, đây là số lớn thứ hai. Tỷ lệ thay đổi bằng `100 × (p95_bảng / p95_Tesseract − 1)`. Chỉ đạt ổn định khi từng vòng và toàn đợt đều không vượt +5% ở cả hai thao tác. Phép đo có cả độ trễ hiển thị theo khung hình và tải khác trên máy. Không lấy trung bình các tỷ lệ.
- Giữ tùy chọn **Tự động tổng quan AI** bật như giao diện mặc định. Câu chỉ rõ điều khoản có câu trả lời trực tiếp, không chờ mô hình. Câu hỏi mở có thể sinh tổng quan Qwen và được đo thành nhóm riêng. OCR AI mặc định tắt độc lập với cả hai cơ chế này.

## Các thay đổi đã kiểm tra

- Khi tạo tổng quan với Ollama trên chính máy, dùng API gốc để điều khiển chế độ suy luận và đầu ra JSON. Giữ lựa chọn giao thức đã đặt rõ, cấu hình suy luận và lược đồ riêng. Không tự đổi giao thức cho máy chủ mạng LAN hoặc nhà cung cấp khác. Không tăng thời hạn chờ hay bỏ kiểm tra căn cứ.
- Dùng cột tìm kiếm không dấu do PostgreSQL sinh sẵn và tránh tính lặp lại véc-tơ có cả tiêu đề cho cùng một ứng viên. Không thay đổi điều kiện phân quyền, công thức xếp hạng hoặc văn bản gốc.
- Khi tìm kiếm toàn diện chỉ trả tài liệu không mật, giới hạn thời gian đợi xác nhận ở 50 ms **sau khi** nhật ký đã vào hàng đợi. Ghi nền tiếp tục nếu hết thời gian. Trước đây có thể đợi đến 500 ms. Nhật ký có thể xuất hiện sau khi người dùng đã thấy kết quả. Hàng đợi này nằm trong bộ nhớ, nên nếu tiến trình bị dừng đột ngột thì sự kiện chưa ghi có thể mất. Lệnh ghi trực tiếp giữ nguyên thời hạn cũ. Truy cập có phân loại vẫn phải đợi xác nhận ghi thành công và trả lỗi 503 nếu kiểm toán thất bại. Không thay đổi cấu hình ghi đĩa của PostgreSQL.
- Ở đợt sau, lưu tạm phép bỏ dấu của từng ký tự Unicode, không lưu từ, câu hỏi hay tài liệu. Đã đối chiếu với mã trước sửa trên 1.114.112 giá trị mã Unicode, kết quả giống nhau. Đo riêng trên chuỗi 1.032 ký tự từ bộ thử, trung vị của 5 nhóm × 50 lần là 1,729 ms trước và 0,731 ms sau. Đây là thời gian chuẩn hóa riêng lẻ.

## Tiến trình tối ưu và số đo trung gian

Các đợt độc lập có tải hệ thống khác nhau, không cộng mẫu giữa các phiên bản. Hai đợt đầu dùng giới hạn CPU cũ cho tiến trình đọc bảng. Mỗi dòng là p95 của 100 cặp mỗi chế độ, đơn vị ms.

| Đợt | Tìm Tesseract → bảng | Thay đổi | Hỏi đáp Tesseract → bảng | Thay đổi | Số vòng đạt cả hai |
|---|---:|---:|---:|---:|---:|
| [02](../evaluation/reports/scan_stability_20261227/stability-02.jsonl) · tối ưu truy vấn và thời gian chờ ghi nhật ký | 314,0 → 213,7 | −31,94% | 163,4 → 163,8 | +0,24% | 3/4 |
| [03](../evaluation/reports/scan_stability_20261227/stability-03.jsonl) · thêm chuẩn hóa Unicode | 381,9 → 263,7 | −30,95% | 162,5 → 182,1 | +12,06% | 1/4 |

Đợt 02, vòng thứ hai vượt cả hai ngưỡng (+9,14% tìm kiếm, +9,77% hỏi đáp). Đợt 03, tìm kiếm vượt ở vòng 4 (+9,40%). Hỏi đáp vượt ở các vòng 1, 3, 4 (+33,81%, +10,23%, +38,57%). Các số đo không đủ tách riêng ảnh hưởng của từng thay đổi mã và tải nền.

Hai đợt này có lần lượt 219 và 222 lượt tìm kiếm kể cả lượt dở, cùng 52 và 46 lần trích xuất. PostgreSQL ghi nhận đủ các sự kiện này. Kiểm tra chuỗi kiểm toán lần lượt hợp lệ đến 1.477 và 1.771 sự kiện. Có 16 và 47 lần chờ vượt ngân sách ngắn ở hai máy chủ thử trong từng phiên, không ghi nhận lỗi xả hàng đợi hay hàng đợi đầy.

Bản cuối còn có các thay đổi sau.

- Hạn chế dựng lại những lượt chat cũ không thay đổi. Vẫn giữ lịch sử, mở lại nguồn theo lượt đang chọn và dừng tổng quan tự động cũ như trước. Đã chọn lại câu thứ hai sau ba lượt, bấm vào căn cứ và mở đúng bản có bảng. Trên khung 390 × 844, dùng bàn phím để chọn lại câu, ứng dụng chuyển sang tài liệu đúng, không tràn ngang.
- Trên Windows, chuyển tiến trình OCR tăng cường từ mức chỉ chạy khi nhàn rỗi sang mức thấp hơn bình thường. Giữ giới hạn luồng và EcoQoS. Trên máy có ít nhất 8 CPU logic được phép, chọn hai CPU cách nhau trong tập cho phép để tránh luôn ép cả hai vào một cặp liền nhau. Không khẳng định hai CPU logic này luôn thuộc hai nhân vật lý khác nhau. Không nâng thời hạn trích xuất hoặc bỏ cơ chế kiểm tra khác biệt trên bản nháp.
- Tách dấu phân cách bảng khỏi phần bị kiểm tra nhiễu OCR. Chỉ giữ nguyên khối bảng có hàng tiêu đề, đường phân cột, hàng dữ liệu và số cột nhất quán. Kiểm tra nhiễu nội dung từng hàng. Giữ nguyên chuỗi nguồn, số 0 đầu, ô trống và dấu thập phân. Hướng dẫn mô hình trích ô theo nhãn hàng và cột, giữ nguyên kiểm tra nguyên văn, số liệu và mức hỗ trợ của căn cứ. Không thay đổi Excel hay thêm từ điển nhận dạng theo mẫu.

## Kiểm thử lại

Dùng kho PostgreSQL thử và tài khoản độc lập như [hướng dẫn chuẩn bị](TOI_UU_DO_TRE_OCR_BANG.md). Đặt `UI_INCLUDE_TABLE=1`. Để dùng bộ OCR ở một ổ khác, đặt `EVIDENCE_SCAN_OCR_ROOT` trong môi trường tiến trình trước khi khởi động, trỏ tới thư mục tuyệt đối chứa `packages`, `models`, `models.json` và `files.sha256` đã đối chiếu. Chỉ dùng bộ thư viện đáng tin cậy, vì thư mục này chứa mã thực thi. Bỏ biến để dùng lại vị trí mặc định. Dữ liệu, PostgreSQL và Excel không cần di chuyển.

Từ thư mục gốc, chạy lần lượt các lệnh dưới đây. Để chạy theo thứ tự đợt 06, đặt `UI_REVERSE_ORDER=1` trước khi chạy. Dùng giá trị `UI_OUTPUT` khác cho mỗi lần đo trên trình duyệt. Máy thử cần đăng nhập được bằng hai vai trò, có Qwen sẵn sàng và giữ nguyên chế độ tổng quan tự động.

```powershell
node evaluation/scripts/check_scan_browser.cjs
node evaluation/scripts/check_scan_browser.cjs --report evaluation/reports/scan_stability_20261227/stability-05.jsonl --strict
node evaluation/scripts/check_scan_browser.cjs --overview
```

Lệnh `--strict` báo lỗi nếu hai nhánh không khớp thứ tự ca, không đủ mẫu hoặc vượt ngưỡng ở từng vòng hay toàn đợt. Dữ liệu đợt 05 trả mã 1 do tìm kiếm ở vòng 1. Đợt 06 trả mã 1 do vòng 4 và p95 hỏi đáp toàn đợt. Lệnh `--overview` kiểm tra riêng các câu hỏi mở trong tệp dữ liệu. Thiếu căn cứ, câu trả lời hệ thống, lỗi quét, thiếu trích dẫn hoặc không đúng tài liệu đều không tính là một lượt AI thành công. Không lấy thời gian chờ lỗi làm thời gian của câu trả lời thành công.

## Kiểm tra kỹ thuật

- Bộ backend dùng PostgreSQL thử đạt 1.121 bài, bỏ qua hai bài thiếu bộ mẫu cục bộ, có cảnh báo tương thích Starlette/AnyIO. Sau điều chỉnh cách chọn CPU và hướng dẫn trả lời từ bảng, chạy lại 76 bài liên quan đều đạt. Ruff, mypy, kiến trúc, migration, đường dẫn, OpenAPI, cú pháp Node và PowerShell đều đạt.
- Frontend qua 203 bài, 33 tệp, kiểm tra mã và build thành công. Vite cảnh báo gói JavaScript lớn và một số kiểm thử AdminPortal cảnh báo về `act(...)`. Không thay đổi các màn hình này.
- Mã nguồn và bản build giao diện ở dự án gốc. Chưa tạo lại bộ cài, chưa đổi cấu hình hệ thống đang vận hành. Chế độ OCR tăng cường vẫn tùy chọn. Không gọi OCR AI trong các phiên kiểm tra.
