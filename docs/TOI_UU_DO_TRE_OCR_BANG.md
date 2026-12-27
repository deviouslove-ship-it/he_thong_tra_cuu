# Đo độ trễ khi xử lý PDF scan có bảng

Xem [kết quả kiểm tra tiếp theo với Qwen và hai đợt đảo thứ tự](DO_ON_DINH_TRA_CUU_VA_QWEN.md). Các số liệu dưới đây thuộc lần đo trước khi tối ưu tổng quan và lịch sử hỏi đáp.

Ngày 27/12/2026, dự án gốc `he_thong_tra_cuu`, mốc mã nguồn `590a98f`. Tiêu chí của [kế hoạch](KE_HOACH_TICH_HOP_PADDLEOCR_SLANET_PLUS.md) là p95 từng chức năng tăng tối đa 5% so với Tesseract khi cùng xử lý tài liệu. P95 dùng mẫu thứ `ceil(0,95 × n)` trong danh sách tăng dần. So sánh trực tiếp hai p95, không lấy trung bình các phần trăm.

## Kết quả trên giao diện

**Đợt cuối đạt ngưỡng 5% trên kho thử cho hai thao tác đo được.** Khi bật đọc bảng, p95 tìm kiếm giảm 0,08% và p95 trả lời trực tiếp kèm căn cứ giảm 15,67% so với Tesseract ở cùng đợt. Chưa xác nhận cho tổng quan Qwen, kho lớn hay tải sản xuất. Đợt 1 trên kho chỉ có một tài liệu từng vượt mục tiêu tìm kiếm. Không suy ra mức cải thiện ổn định cho mọi lần chạy.

| Chế độ và lần đo | Cặp đủ điều kiện | Trung vị tìm kiếm | p95 tìm kiếm | Trung vị hỏi đáp | p95 hỏi đáp |
|---|---:|---:|---:|---:|---:|
| Tesseract, đợt 1 | 100 | 96,9 ms | 197,4 ms | 197,9 ms | 246,2 ms |
| Bảng, đợt 1 | 100 | 97,0 ms | 230,7 ms | 198,6 ms | 248,0 ms |
| Tesseract, đợt 2 | 100 | 81,2 ms | 197,6 ms | 197,0 ms | 214,7 ms |
| Bảng, đợt 2 | 100 | 97,2 ms | 380,8 ms | 197,2 ms | 231,1 ms |
| Tesseract, đợt 4 | 100 | 80,9 ms | 365,1 ms | 118,4 ms | 215,1 ms |
| Bảng, đợt 4 | 100 | 81,0 ms | 364,8 ms | 115,0 ms | 181,4 ms |

Riêng các truy vấn nhắm tới bảng scan đã duyệt trong đợt 4 có 49 cặp ở Tesseract và 50 cặp ở chế độ bảng. P95 tìm kiếm từ 364,8 lên 380,9 ms (+4,41%), hỏi đáp từ 138,9 xuống 131,2 ms (−5,54%). Đây là phân nhóm mô tả, chưa có 100 cặp riêng cho bảng đã duyệt. Cặp chậm nhất xét theo từng chức năng trong toàn đợt 4 là 381,9 ms và 231,3 ms với Tesseract, 447,9 ms và 220,5 ms với chế độ bảng.

Ở đợt 1, tìm kiếm tăng **16,87%**, hỏi đáp tăng **0,73%**. Cả hai đường xử lý có thể chậm hơn hẳn trong một lượt riêng lẻ. Tìm kiếm chậm nhất là 380,8 ms ở chế độ bảng, hỏi đáp chậm nhất là 817,1 ms. Vòng ba có một lần xử lý bảng mất 51,663 giây. Máy chạy đồng thời công việc của dự án OCR khác. Không loại các lượt này ra khỏi báo cáo. Đợt 2 thêm hạn mức CPU cho tiến trình PDF và các tiến trình con. Cùng cách đo và cùng máy, nhưng tải bên ngoài không kiểm soát được nên không thể quy mọi khác biệt giữa hai đợt cho một thay đổi mã.

Đợt 2 tăng **92,71%** và **7,64%**. Đối chiếu lịch sử tài nguyên Chrome với 100 lượt tìm kiếm chế độ bảng cho thấy p95 HTTP 348,5 ms. Ở lượt tìm kiếm chậm nhất, 429 trong 464,1 ms nằm trong yêu cầu HTTP. Lấy mẫu hoạt động PostgreSQL ở một phần đợt 2 cho thấy hai lần chờ `WalWrite` khi `COMMIT` trùng với tìm kiếm chậm, ít nhất 251 ms ở Tesseract và 264 ms ở chế độ bảng. Phép đo không xác định được nguyên nhân của tất cả các lượt chậm. Không sửa chế độ ghi dữ liệu, kiểm toán hoặc quyền truy cập.

Đợt 3 không đủ mẫu. Lần trích xuất lại thứ hai ở chế độ bảng bị từ chối sau 103,713 giây với mã 409 vì nội dung không còn khớp. Đã dừng bài đo, giữ bản gốc và không dùng các cặp của đợt 3 để tính p95. Không đổi ngưỡng chờ hoặc bỏ bước đối chiếu.

Đợt 4 dùng lại mã tối ưu của đợt 1, thêm bảng scan đã duyệt và các câu hỏi về bảng. Đã bỏ 21 cặp không trọn khoảng xử lý ở Tesseract và 4 cặp ở chế độ bảng. Số lượt mỗi câu có thể khác nhau vì lý do này. Không dùng đợt 4 làm bằng chứng nhanh hơn đợt 1. Số liệu biến thiên theo thời điểm, đặc biệt ở tìm kiếm.

| Vòng đợt 4 (25 cặp mỗi bên) | Tìm Tesseract | Tìm có bảng | Hỏi Tesseract | Hỏi có bảng |
|---|---:|---:|---:|---:|
| 1 | 147,2 | 147,1 | 214,6 | 180,8 |
| 2 | 381,9 | 382,4 | 214,8 | 180,9 |
| 3 | 364,8 | 364,8 | 131,4 | 132,2 |
| 4 | 264,3 | 97,4 | 216,8 | 202,6 |

Bảng trên ghi p95 theo mili giây. Các phép đo công bố theo từng chức năng của toàn đợt sử dụng toàn bộ 100 cặp.

Xem mẫu gốc [đợt 1](../evaluation/reports/scan_ui_20261227/attempt-01.jsonl), [đợt 2](../evaluation/reports/scan_ui_20261227/attempt-02.jsonl), [đợt 3 dừng sớm](../evaluation/reports/scan_ui_20261227/attempt-03.jsonl) và [đợt 4](../evaluation/reports/scan_ui_20261227/attempt-04.jsonl). Không cộng chung các đợt vì khác cách lập lịch hoặc tập câu hỏi.

### Thời gian xử lý PDF

Hai trang trích của Nghị định 348 trong đợt 1 có trung vị 8,356 giây ở Tesseract (33 lần) và 27,131 giây ở chế độ bảng (11 lần). Đợt 2 tương ứng 8,183 giây (35 lần) và 31,947 giây (8 lần). Đợt 4 tương ứng 5,254 giây (49 lần) và 22,108 giây (12 lần). Các số liệu này đo từ khi Chrome gửi yêu cầu trích xuất lại đến lúc nhận phản hồi, tách biệt với p95 của người tra cứu.

Kiểm tra riêng một PDF ghép sáu trang từ cùng hai trang công khai lặp ba lần bằng `checked_draft` trong [kịch bản kiểm tra máy chủ](../evaluation/scripts/check_scan_latency.py). Bản giữ lại mất 51,273 giây. Cả sáu trang có `slanet+tesseract`, cờ chờ duyệt, không lỗi, mã băm khớp. Đã đối chiếu đủ năm mẫu ở bảng hai cột và ba hàng của bảng sáu cột có ô trống. Đây là kiểm tra kỹ thuật, không phải sáu mẫu độc lập.

### Câu hỏi mở và kiểm tra sau duyệt

Sau đợt 1, dùng câu “Bộ Công Thương có chức năng gì?” trong lúc trích xuất ở hai chế độ. Trình duyệt hiện trả lời ban đầu và căn cứ sau 608,8 ms với Tesseract và 887,9 ms với chế độ bảng. Cả hai lần phần tổng quan Qwen trả trạng thái `model_unavailable` do quá giờ sau khoảng 122 giây. Có một lượt thăm dò khác cũng hết thời gian. Đây là các ca lỗi, không có p95 tổng quan AI thành công. Cỡ mẫu câu hỏi mở quá nhỏ để so sánh tốc độ. Không tăng giới hạn chờ, tắt tổng quan hay thay mô hình để cải thiện số đo.

Kiểm thử chức năng sau khi quay về bản đợt 1 dùng một PDF ảnh một trang tạo bằng dữ liệu giả định có đáp án. Người biên tập nhập bằng màn hình tạo nháp. Người thẩm định xem PDF và chữ đã trích, ghi rõ mã thử chỉ được gán khi nhập, xử lý ba tác vụ, chọn danh mục Quyết định và duyệt trong kho thử. Đủ 15 ô tính cả tiêu đề, đúng ba ô trống, số 0, mã 0012 và 12,5%. Trước khi duyệt, tìm “Tỉnh C” chưa ra tài liệu này. Sau khi duyệt, tìm thấy và mở được trang 1. Hỏi về kỳ này của Tỉnh C cho thấy nguyên trích đoạn của cả bảng, có đúng dòng chứa 12,5%, chưa phải câu trả lời chỉ gồm giá trị riêng lẻ. Khi thử một cách diễn đạt khác về kỳ trước, ứng dụng chỉ đưa căn cứ liên quan. Ca đó không thuộc tập đo trả lời trực tiếp.

## Tổ chức phép đo

- Dùng Chrome chạy tự động bằng Playwright, cửa sổ 1480 × 940, chế độ không hiện cửa sổ. Trình duyệt truy cập hai máy chủ HTTPS cục bộ chạy cùng mã nguồn, cùng bản web và PostgreSQL thử, khác cấu hình `legacy` và `tables`. Mỗi lượt dùng đúng máy chủ cho cả người nhập và người đọc. Không thay API, phản hồi, bộ giới hạn truy cập hay đồng hồ của ứng dụng.
- Máy thử Windows 11, Ryzen 9 6900HX, 16 luồng logic. Dùng Tesseract `vie+eng`, PaddleOCR bản nhẹ, SLANet Plus, Ollama trên CPU. Mô hình `qwen3.5:4b` và `qwen3-embedding:0.6b` được kiểm tra kết nối bằng giao diện quản trị. Giữ nguyên lựa chọn mặc định của trang tìm kiếm và hỏi đáp. OCR AI vẫn tắt. Không dùng dữ liệu vận hành.
- Qua giao diện, tài khoản biên tập tải PDF 351/2026/NĐ-CP lên, tạo nháp và gửi duyệt. Tài khoản thẩm định mở PDF, đối chiếu, xử lý tác vụ, gán danh mục Nghị định và duyệt vào kho thử. 18 trang, 190 điều/khoản có thể tra cứu. Không cấp xác minh hiệu lực thủ công. Đây là kho nhỏ, không đại diện cho kho nghiệp vụ nhiều văn bản.
- Dùng trang scan 10 và 13 của PDF 348/2026/NĐ-CP trong [bộ mẫu công khai](../evaluation/corpus_public_real/manifest.json). Hai bản trích trang giữ nguyên hình và khác tiêu đề trong siêu dữ liệu PDF để phân biệt bản nháp thử. Tạo mỗi nháp từ màn hình **Tài liệu & Duyệt nguồn**. Đối chiếu phần chữ trang 1 trên màn hình. Bản bảng giữ được các dòng Mẫu số 01 đến 05 và hai cột. Vẫn có lỗi dấu cần người duyệt kiểm tra.
- Để có thể đo lặp lại trên cùng ảnh, người biên tập mở nháp và bấm **Trích xuất lại PDF gốc**. Thao tác này chạy lại bộ đọc PDF, so sánh và ghi kết quả qua máy chủ. Đây là khoảng xử lý được đo tải. Thời gian chọn tệp, điền biểu mẫu và duyệt thủ công không nằm trong p95. Trong lúc đó, người đọc tra cứu tài liệu đã duyệt. Hai bản 348 còn chờ duyệt không được dùng làm căn cứ.
- Đo từ sự kiện bấm chuột thật của Chrome đến khung hình sau khi kết quả tương ứng đã hiện. Tìm kiếm cần đúng cụm từ và đúng số văn bản. Hỏi đáp cần đúng câu vừa gửi, điều hoặc dòng dữ liệu, trích đoạn, nút căn cứ và thẻ văn bản trong vùng nhìn thấy. Chỉ nhận câu trả lời trực tiếp. Các câu hỏi chỉ rõ số hiệu hoặc điều do ứng dụng trả lời trực tiếp, không kích hoạt phần diễn giải riêng của Qwen dù ô **Tự động tổng quan AI** vẫn bật.
- Làm nóng một lượt qua danh sách câu hỏi cho mỗi cấu hình, sau đó chạy bốn vòng theo thứ tự AB, BA, AB, BA. A dùng Tesseract, B dùng chế độ bảng. Mỗi vòng mỗi chế độ lấy 25 cặp tìm và hỏi. Trong ba đợt đầu dùng năm cặp từ khóa và câu hỏi luân phiên. Đợt 4 dùng mười cặp, xen kẽ văn bản 351 và bảng đã duyệt. Bắt đầu mỗi cặp cách nhau ít nhất 2,25 giây trong cùng lượt trích xuất. Bỏ cặp đi qua ranh giới yêu cầu trích xuất, giữ mọi cặp hợp lệ kể cả lượt chậm. Khoảng trích xuất tính từ yêu cầu do giao diện gửi tới phản hồi của máy chủ, gồm cả xử lý lưu trữ. Thời gian trình duyệt ghi nhận là xấp xỉ theo khung hình, không bao gồm độ trễ mạng LAN, thao tác gõ hoặc thời gian đọc.

## Phạm vi tối ưu

Chỉ tiến trình đọc PDF ở chế độ `tables` trên Windows dùng mức ưu tiên Idle, yêu cầu EcoQoS và thu hẹp tập CPU trong phạm vi được hệ điều hành cấp. Với ít nhất 8 CPU logic được phép, dùng hai CPU logic. Với 4–7, dùng một. Dưới 4, giữ nguyên tập CPU. Đặt giới hạn luồng xử lý trước lần gọi Tesseract đầu tiên trong tiến trình này. Nếu máy không hỗ trợ các gợi ý lập lịch, tiến trình vẫn đọc tài liệu với giới hạn luồng. Trong đợt 2, giới hạn CPU bổ sung bằng [Windows Job Object](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_cpu_rate_control_information) không cải thiện p95 tìm kiếm. Đã gỡ giới hạn này. Đợt 3 dùng [chế độ nền của luồng xử lý](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadpriority) để giảm cạnh tranh đọc ghi khi nạp mô hình và xử lý trang. Đã gỡ cả thử nghiệm này sau lỗi xung đột khi trích xuất lại. Mã cuối giữ các giới hạn của đợt 1. Không thay cấu hình API, PostgreSQL, Chrome hoặc Qwen.

Giữ nguyên mặc định `legacy`, giới hạn thời gian đọc, phương án quay về Tesseract khi bộ bổ sung gặp sự cố, hàng đợi rà soát, phạm vi truy cập, giao diện và luồng Excel. Không tự bật `EVIDENCE_OCR_AI_ENABLED`. Chế độ ưu tiên thấp có thể khiến việc nhập mất lâu hơn khi máy bận. Cần kiểm tra cả thời gian trích xuất trước khi triển khai trên máy khác.

## Kiểm tra bổ trợ

Với cách lập lịch của đợt 1, [đo trực tiếp trên ASGI](../evaluation/scripts/check_scan_latency.py) với PostgreSQL thử, ba vòng đảo thứ tự, sáu trang scan, không gọi mô hình sinh. P95 tìm kiếm từ 39,2064 lên 39,6869 ms (+1,23%). P95 hỏi đáp từ 42,8764 lên 44,7289 ms (+4,32%). Số đo này chỉ giúp khoanh vùng chi phí xử lý ở máy chủ.

Ghi nhận trên mã cuối 1.110 kiểm thử backend đạt và hai bài thiếu bộ mẫu cục bộ bị bỏ qua. Một cảnh báo thư viện Starlette/AnyIO. Ruff, mypy, kiểm tra kiến trúc, migration, đường dẫn runtime, OpenAPI, cú pháp Node và PowerShell đều đạt.

## Độc lập với tài liệu mẫu

Ứng dụng không đọc bộ đáp án khi xử lý tài liệu. Phần bổ sung dùng vị trí dòng, biên ô và kết quả của mô hình để xác định cấu trúc. Không thêm danh sách từ để ép kết quả, mã văn bản hoặc nhánh riêng cho một thể loại. Các dữ kiện và đáp án của phép thử nằm ngoài ứng dụng, trong [dữ liệu mẫu](../evaluation/fixtures/scan_ocr.json). Có thể trỏ `SCAN_TEST_CASES` sang tệp JSON khác. Chỉ các công cụ đánh giá đọc tệp này. Sau khi tách dữ liệu, đã kiểm tra lại mười cặp trên giao diện và so sánh ảnh bảng tạo lại với ảnh đã dùng để đo.

Đã thử thay tệp dữ liệu để nhập báo cáo tồn kho bốn cột, 16 ô, khác bảng ba cột ban đầu. Kiểm tra khớp tuyệt đối không đạt. Đối chiếu trên giao diện cho thấy 15/16 ô đúng. Tiêu đề “Tháng 1” bị đọc thành “Tháng l”. Ứng dụng gắn cờ `OCR_NUMERIC_DISAGREEMENT`, xếp rủi ro cao và giữ bản nháp chờ rà soát. Không thêm quy tắc thay thế ký tự hoặc tự duyệt lỗi.

## Đo lại bằng trình duyệt

1. Dùng hai dịch vụ cục bộ riêng cho thử nghiệm với các cấu hình nêu trên. Chuẩn bị kho, nhập và duyệt văn bản 351, tạo hai bản nháp trích trang như mô tả. Dùng tài khoản thử đã đổi mật khẩu lần đầu. Không trỏ đến kho đang vận hành vì trích xuất lại sẽ ghi nhật ký và cập nhật bản nháp.
2. Chuẩn bị Node.js có thể nạp `playwright` và Chrome. Đặt biến môi trường `CHROME_PATH` nếu cần dùng Chrome cài trên máy. Đặt `UI_LEGACY_URL`, `UI_TABLES_URL` tới hai dịch vụ HTTPS loopback. Đặt `UI_LEGACY_DRAFT`, `UI_TABLES_DRAFT` thành hai cụm từ phân biệt duy nhất trong tiêu đề nháp tương ứng.
3. Để chạy cả câu hỏi trên bảng như đợt 4, đặt `UI_INCLUDE_TABLE=1`. Tạo PDF ảnh bằng hàm `fixture_pdf()` trong `evaluation/scripts/check_scan_review.py` với biến `SCAN_TEST_FONT` trỏ đến phông Times New Roman. Nhập và duyệt PDF thử qua giao diện, số hiệu `007/2026/QĐ-TN`, loại và danh mục Quyết định. Nếu chỉ đo năm câu hỏi trên 351 thì bỏ biến `UI_INCLUDE_TABLE` và không nhập PDF mẫu bổ sung.
4. Cấp mật khẩu tài khoản thử `curator`, `chuyenvien` qua `UI_CURATOR_PASSWORD`, `UI_READER_PASSWORD`. Đặt `UI_OUTPUT` trỏ đến thư mục mới trong khu vực thử nghiệm riêng vì ảnh có thể chứa nội dung tài liệu. Chạy từ gốc dự án bằng `node evaluation/scripts/check_scan_browser.cjs`.
5. Kiểm tra lại mẫu đã ghi bằng `node evaluation/scripts/check_scan_browser.cjs --report <tệp-samples.jsonl>`. Công cụ trả mã lỗi nếu thiếu lượt, câu trả lời không trực tiếp hoặc một trong hai p95 vượt ngưỡng. Không trộn kết quả tổng quan AI vào chuỗi này.
