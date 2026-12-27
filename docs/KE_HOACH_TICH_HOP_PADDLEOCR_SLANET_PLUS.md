# Kế hoạch tích hợp PaddleOCR bản nhẹ và SLANet Plus

**Dự án** · `he_thong_tra_cuu` gốc, backend Python, ứng dụng web nội bộ trên Windows<br>
**Mốc đối chiếu** · `590a98ffce777a704979ba247673bd660abe8d06`<br>
**Trạng thái** · Tài liệu đề xuất. Chưa lập trình, cài thư viện, tải mô hình hay thay đổi cấu hình.

## 1. Mục tiêu và phạm vi

Nâng chất lượng nhận dạng chữ tiếng Việt và bảng trong các trang PDF scan **đang được ứng dụng xử lý OCR**. Một giá trị chỉ được coi là đọc đúng khi giữ được cả nội dung, hàng, cột, tiêu đề và đơn vị tương ứng. Người dùng tiếp tục thực hiện các thao tác hiện có trong [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md).

**Phương án chọn** · Tesseract đọc tiếng Việt. PaddleOCR bản nhẹ định vị vùng chữ và bảng. SLANet Plus dự đoán cấu trúc bảng. Bộ xử lý hiện tại vẫn dùng được độc lập khi tắt phần bổ sung. Không phụ thuộc vào dự án Rust.

| Giai đoạn | Kết quả cần bàn giao | Điều kiện chuyển tiếp |
|---|---|---|
| 1. Đo bản gốc | Bộ mẫu, đáp án đối chiếu và số đo ban đầu | Tái hiện được lỗi mất cột, lệch ô và sai dấu |
| 2. Đọc chữ scan | Bộ đọc theo vùng chạy thử ngoài luồng vận hành | Chữ khó đọc tốt hơn, trang rõ không giảm chất lượng |
| 3. Nhận dạng bảng | Lưới ô theo trang, có vị trí và thứ tự đọc | Đạt các ca bảng chuẩn, kể cả ô trống |
| 4. Tích hợp | Kết quả đi qua bản nháp, duyệt và báo cáo từ kho | Giữ nguồn trích, không dịch cột, không đổi nghiệp vụ |
| 5. Kiểm thử và tối ưu | Báo cáo chất lượng, độ trễ, tài nguyên và an toàn | Đạt các tiêu chí tại mục 5 |
| 6. Đóng gói và khôi phục | Gói Windows offline thử được trên máy đích | Chuyển về Tesseract cũ thành công, giữ nguyên dữ liệu |

### Những hành vi phải giữ nguyên

| Phạm vi | Ràng buộc khi triển khai |
|---|---|
| Nhập tài liệu | Giữ loại tệp, giới hạn, kiểm tra tệp, chống trùng và quy trình xem trước → tạo bản nháp → rà soát từng trang → gửi duyệt → người khác duyệt hoặc từ chối. Không thêm bước hay nút bấm |
| Phân loại trang PDF | Chỉ xử lý khi đường gọi đã cho phép OCR, Tesseract đã được cấu hình và trang được đánh dấu `needs_ocr`. Giữ nguyên trang có chữ dùng được và cách xử lý lớp chữ đáng ngờ. Không tự quét lại cả tệp hỗn hợp |
| Sửa và trích xuất lại | Giữ quyền, điều kiện phiên bản, kiểm tra xung đột và lịch sử sửa. Không tự quét kho cũ, không ghi đè chữ do người duyệt sửa hoặc xác nhận |
| Tra cứu và báo cáo | Không chạy OCR mới trong tìm kiếm, hỏi đáp, mở căn cứ hoặc lập báo cáo. Báo cáo từ kho chỉ đọc văn bản đã được phép sử dụng. Không đổi cách chọn nguồn, tính toán, xếp hạng, embedding và diễn giải |
| Tệp máy tính trong Tổng hợp & Báo cáo | Giữ luồng tạm trong RAM, thời hạn và cách ly theo người dùng. PDF tạm vẫn chỉ đọc lớp chữ và cảnh báo nếu thiếu. Không tự nhập tệp tạm vào kho |
| Định dạng khác | Không nâng cấp Excel hoặc CSV, không đổi bộ chuyển Word/TXT, không thêm nhập ảnh rời, xuất Excel hay tự nối bảng nhiều trang. Giữ điều kiện OCR của nhập hàng loạt và đọc nhanh thông tin trang đầu |
| OCR AI qua Qwen | **Mặc định tắt** theo [cấu hình máy chủ](../backend/app/config.py) và [mẫu LAN](../deploy/lan-portable/config/evidence.env). Giữ chức năng đọc lại từng trang theo yêu cầu khi quản trị viên đã chủ động bật. Không gọi Qwen để dự phòng khi OCR thông thường lỗi |
| Giao diện và dữ liệu | Không đổi màn hình, vai trò, API công khai, OpenAPI, schema cơ sở dữ liệu hoặc phiên bản tài liệu. Giữ nguyên quy định về độ mật, kiểm toán, kiểm duyệt và trích dẫn |

PaddleOCR và SLANet Plus ở đây phục vụ bước nhận dạng tài liệu nội bộ. Việc cài hoặc bật chúng không được thay đổi `EVIDENCE_OCR_AI_ENABLED`, khởi động worker OCR AI, sửa hồ sơ Ollama hoặc chuyển ảnh sang dịch vụ ngoài máy.

## 2. Bằng chứng từ bản gốc

| Ca đã khảo sát | Hiện tượng | Điều phải kiểm tra sau nâng cấp |
|---|---|---|
| [PDF 348/2026/NĐ-CP](../evaluation/corpus_public_real/manifest.json), trang PDF 10 | Bảng 2 cột, 5 dòng dữ liệu. OCR nguyên trang bỏ cả 5 mã dù điểm tin cậy trung bình là 90,4/100. Tách ô **thủ công** và đọc bằng tiếng Việt khôi phục 5/5 nhãn. Cột mô tả vẫn còn lỗi dấu | Tự tìm vùng và các ô, ghép đúng từng mã với tên mẫu. Không dùng tọa độ cố định hoặc coi điểm trung bình cao là đủ |
| Cùng PDF, trang 13 | Tiêu đề của bảng 6 cột bị lẫn thứ tự. Bên dưới có chú thích và đoạn văn | Giữ tiêu đề nhiều dòng, ô trống, thứ tự 6 cột và toàn bộ phần chữ ngoài bảng |
| Dòng mẫu có ô đầu trống qua [bộ phục hồi bảng](../backend/app/reports/extractors.py) | Hàng gồm ô trống, 48, 63 bị đọc thành 48, 63, ô trống. Một bảng hai cột dùng đúng một dấu phân cách mỗi hàng cũng bị coi là đoạn văn | Kiểm tra từ ảnh tới kết quả báo cáo. Không để sai lệch phát sinh trở lại khi chuyển lưới ô thành văn bản |
| Trang đầu của 9 PDF scan công khai trên Ryzen 9 6900HX, Tesseract `vie+eng` | Lượt đo ghép cặp có trung vị 1,21 giây/trang ở 200 DPI và 1,70 giây/trang ở 300 DPI. Đều khớp 9/9 số hiệu sau chuẩn hóa | Đây là mẫu nhỏ, chưa đo toàn văn và chưa tính cả quy trình nhập. Giữ cách chọn DPI hiện có khi so sánh các bộ OCR |

Các quan sát trên thuộc bản gốc. Chưa có số đo hiệu năng hoặc độ chính xác của PaddleOCR và SLANet Plus trong ứng dụng. Bộ PDF công khai chỉ phục vụ kiểm thử kỹ thuật, không tự trở thành nguồn nghiệp vụ.

## 3. Thiết kế tích hợp dự kiến

### Đường đi của một trang

1. [Tiến trình PDF cô lập](../backend/app/documents/isolated.py) nhận tệp đã qua kiểm tra. [Bộ đọc trang](../backend/app/documents/native_pdf.py) vẫn quyết định trang nào cần OCR. Giữ PDF nguyên bản, chữ ký, mã băm, số trang và thứ tự trang.
2. Trên trang đủ điều kiện, dùng ảnh tạm đã dựng. Giữ thông tin xoay, tỷ lệ và phép biến đổi để quy tất cả vùng chữ và ô về cùng hệ tọa độ. Với trang nghiêng, mờ hoặc có dấu đỏ, so sánh với ảnh chưa lọc để phát hiện mất chữ và chữ số.
3. Phân tích bố cục trên ảnh thu nhỏ. Trang chỉ có chữ rõ đi theo Tesseract. Trang nhiều cột hoặc có vùng khó đọc dùng bộ tìm chữ của PaddleOCR để chia vùng theo thứ tự. Chỉ đọc lại phần cần thiết.
4. Với bảng, dùng đường kẻ và giao điểm nếu đủ rõ. Dùng SLANet Plus cho vùng có đường kẻ đứt, bảng không kẻ hoặc tiêu đề phức tạp. Tách việc tìm bảng, xác định ô và đọc chữ. Không buộc kết quả phát hiện bảng phải phụ thuộc vào cờ đường kẻ cũ.
5. Ghép chữ vào lưới theo vị trí, giữ thứ tự và ô rỗng. Ghép lại nội dung trang một lần, tránh lặp chữ bên trong bảng. Nếu cấu trúc không đáng tin cậy, dùng kết quả đọc cũ và cảnh báo hiện có. Không đoán ô bị thiếu.
6. Trả về hợp đồng hiện tại của [bộ OCR](../backend/app/documents/ocr.py). Trang OCR có chữ vẫn là `local_ocr` và `needs_review`. Không có chữ hoặc gặp lỗi thì giữ cách báo lỗi cũ. Không tự phê duyệt trang.

### Thành phần và cách lựa chọn

| Thành phần | Vai trò dự kiến | Điều cần xác minh |
|---|---|---|
| Tesseract hiện có | Đọc tiếng Việt và dự phòng toàn trang | So sánh `vie` với `vie+eng` trên từng nhóm mẫu. Không đổi mặc định dựa vào một bảng |
| [PP-DocLayout-S](https://www.paddleocr.ai/latest/en/version3.x/module_usage/layout_detection.html) | Tìm vùng văn bản, bảng và tiêu đề | Có nhận ra bảng thiếu đường kẻ và phân biệt được trang văn bản hai cột hay không |
| [PP-OCRv6 Small Detection](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det/tree/main) | Định vị dòng chữ, nhất là vùng đọc sai thứ tự | Kiểm tra bỏ sót chữ nhỏ, chữ sát viền và số âm. Giữ tọa độ tới lúc ghép ô |
| [SLANet Plus](https://www.paddleocr.ai/latest/en/version3.x/module_usage/table_structure_recognition.html) | Đề xuất hàng, cột và quan hệ ô gộp trong vùng bảng | Đối chiếu cấu trúc với hộp chữ, đường kẻ và vị trí ô thực. Không dùng HTML mô hình trả về làm nội dung nguồn hay hiển thị trực tiếp |
| Bộ nhận dạng chữ PaddleOCR nhẹ | Ứng viên thử cho vùng Tesseract đọc kém | Chỉ đóng gói nếu kiểm chứng tốt hơn trên tiếng Việt, nhất là [dấu thanh từng được báo lỗi](https://github.com/PaddlePaddle/PaddleOCR/issues/18254). Có thể chỉ dùng bộ tìm chữ với Tesseract |

Ưu tiên CPU trên Windows x64. Tách phụ thuộc OCR khỏi môi trường Python phục vụ API. Chỉ khởi tạo thành phần cần thiết bên trong phạm vi tác vụ PDF, dùng lại mô hình giữa các trang cùng tác vụ, gom vùng đọc theo lô khi phù hợp. Không khởi tạo mô hình cho mỗi ô, không mở dịch vụ mạng mới.

Dự trù ban đầu khoảng **330 MB tải xuống và 0,9–1,1 GB sau cài đặt**, gồm thư viện phụ thuộc và các mô hình nhẹ. Đo lại trên bản đóng gói cuối cùng, ghi riêng kích thước nén, dung lượng cài, dung lượng tạm và RAM cực đại. Không đưa VietOCR, bộ PP-StructureV3 đầy đủ, CUDA hay mô hình công thức vào gói dự kiến.

## 4. Công việc từng giai đoạn

### Giai đoạn 1 · Chốt đường cơ sở và bộ mẫu

**Mục đích** · Biết lỗi xuất hiện ở bước nhận dạng, phân đoạn, duyệt hay tổng hợp trước khi tích hợp mô hình.

1. Chuẩn bị môi trường kiểm thử riêng, bộ công cụ Python hiện có và PostgreSQL/pgvector dùng cho thử nghiệm. Tách kho tài liệu, tài khoản, nhật ký và vùng tạm khỏi hệ thống đang dùng. Ghi lại phiên bản Tesseract, bộ ngôn ngữ, cấu hình CPU/RAM và giới hạn thời gian.
2. Dùng [12 PDF công khai](../evaluation/corpus_public_real/README.md) làm điểm xuất phát. Mục tiêu ban đầu là tối thiểu 60 trang, gồm 20 trang scan chữ, 20 trang bảng có kẻ, 10 trang bảng khó và 10 trang có chữ gốc hoặc hỗn hợp. Bổ sung mẫu được phép nếu thiếu. Tách tập tinh chỉnh và nghiệm thu theo tệp. Trang 10 và 13 đã khảo sát chỉ dùng cho hồi quy.
3. Lập bản đối chiếu theo từng trang và từng ô. Đánh dấu dòng chữ, phạm vi ô gộp, ô thực sự trống, dấu âm, phần trăm, mã có số 0 đầu, đơn vị và kỳ báo cáo. Kiểm tra chéo các trường quan trọng. Không dùng kết quả OCR làm đáp án chuẩn.
4. Chạy lại bản gốc, đo từng khâu và toàn bộ lần nhập. Ghi thời gian tìm kiếm, hỏi đáp khi máy rảnh và khi có lô PDF đang nhập. Tách lần nạp mô hình đầu tiên khỏi các lượt tiếp theo.
5. Ghi kết quả hiện hành của xem trước, tạo nháp, rà soát, sửa, duyệt, mở căn cứ, báo cáo từ kho và tệp tạm. Xác định rõ các lỗi đã có trước nâng cấp.

**Bàn giao và điểm dừng** · Danh mục mẫu có mã băm, bản đối chiếu, kết quả gốc và điều kiện đo. Nếu thiếu mẫu cho một nhóm, chưa kết luận chất lượng ở nhóm đó. Chưa thay đổi hệ thống chạy thật.

### Giai đoạn 2 · Tích hợp thử PaddleOCR cho văn bản

**Phụ thuộc** · Đã có số đo và dữ liệu đối chiếu ở giai đoạn 1.

1. Thử thành phần nhận dạng trong môi trường riêng. So sánh lần lượt Tesseract gốc, PaddleOCR tìm vùng kết hợp Tesseract đọc chữ và phương án đọc lại vùng khó bằng mô hình PaddleOCR. Dùng cùng ảnh đầu vào để đo phần cải thiện của từng bước.
2. Giữ thứ tự đọc giữa tiêu đề, hai cột, đoạn văn và chú thích. Với trang nghiêng hoặc xoay, đối chiếu kết quả sau khi quy tọa độ về trang gốc. Kiểm tra dấu đỏ đè chữ, số hiệu trong đầu trang và chữ nhỏ cuối trang.
3. Giữ các cảnh báo hiện có về ký tự bất thường, dấu mục, độ phủ và độ tin cậy. Không so trực tiếp điểm thô giữa hai engine. Khi hai bộ đọc bất đồng về số hoặc ngày, giữ cảnh báo cho người duyệt, không tự sửa dựa vào từ điển.
4. Thử thiếu mô hình, mô hình không tương thích, tiến trình ngừng và hết thời gian. Phần bổ sung phải có thể tắt độc lập với OCR AI. Không tự cài gói hay tải trọng số khi người dùng mở hồ sơ.

**Bàn giao** · Báo cáo sai ký tự và sai trường quan trọng theo nhóm trang, thời gian từng khâu, bộ phụ thuộc thử và lựa chọn bộ đọc. Nếu không cải thiện nhận dạng tiếng Việt, giữ Tesseract đọc chữ và chỉ dùng PaddleOCR ở khâu định vị có lợi.

### Giai đoạn 3 · Dựng và kiểm tra bảng bằng SLANet Plus

**Phụ thuộc** · Đã xác định được vùng chữ và cách trả tọa độ nhất quán.

1. Tạo lưới ô tạm theo trang và bảng. Với mỗi ô, giữ chỉ số hàng/cột, phạm vi gộp, vùng ảnh, chữ đọc được và dấu hiệu bất thường trong bộ nhớ tác vụ. Không thêm bảng dữ liệu lâu dài.
2. Đối chiếu cấu trúc do SLANet Plus đề xuất với vị trí chữ và đường kẻ. Nếu một vùng chữ vắt qua hai ô, ô bị chồng hoặc thiếu cột, thử lại vùng nhỏ đúng một lần khi còn đủ thời gian. Không lặp lại toàn tài liệu.
3. Giữ ô trống đầu, giữa, cuối và dòng có nhiều ô trống. Phân biệt rỗng, số 0 và dấu gạch ngang. Không lặp giá trị ô gộp xuống các hàng bên dưới. Không tự cộng lại, thay đơn vị, điền số thiếu hay gán nhãn hàng dựa trên dòng trước.
4. Với bảng không kẻ và tiêu đề nhiều tầng, chỉ coi quan hệ hàng/cột là tin cậy khi xác định được vị trí tương ứng. Còn mơ hồ thì giữ chữ và cảnh báo để rà soát, không đưa cấu trúc phỏng đoán vào phép tổng hợp.
5. Kiểm tra bảng sát lề, bảng chiếm một phần trang, hai bảng cùng trang và bảng tiếp sang trang khác. Không trộn hai bảng, không ghép tự động qua trang, không bỏ đoạn văn đã nằm ngoài vùng nhận dạng.

**Bàn giao** · Bảng đối chiếu từng ô, danh sách sai vị trí, bảng bị bỏ sót và trang chữ bị nhận nhầm. Phải tự phục hồi 5/5 mã cùng đúng hàng ở trang 10 và đủ 6 cột ở trang 13. Nếu một loại bảng chưa đạt, giữ cơ chế cũ cho loại đó.

### Giai đoạn 4 · Nối vào bản nháp, kiểm duyệt và báo cáo từ kho

**Phụ thuộc** · Hai thành phần nhận dạng đã qua kiểm thử riêng. Phần bổ sung vẫn tắt trên hệ thống đang dùng.

| Điểm tích hợp cần rà soát khi thực hiện | Yêu cầu |
|---|---|
| [ocr.py](../backend/app/documents/ocr.py) | Giữ `OcrEngine`, `OcrResult` và cách lấy cấu hình hiện tại. Bộ tách TSV đang lấy chữ và độ tin cậy. Giữ thêm tọa độ trong lần xử lý nội bộ để ghép ô |
| [native_pdf.py](../backend/app/documents/native_pdf.py), [pdf_worker.py](../backend/app/documents/pdf_worker.py), [isolated.py](../backend/app/documents/isolated.py) | Chỉ thay phần đọc ảnh khi đủ điều kiện. Bảo toàn `ExtractedPage`, mã lỗi, kiểm tra mã băm, giới hạn kết quả và thời gian chờ. Kiểm tra bộ lọc dòng rác không loại nhầm dòng nhiều ô rỗng |
| [preview.py](../backend/app/documents/preview.py), [draft.py](../backend/app/documents/draft.py), [tree_parser.py](../backend/app/documents/tree_parser.py) | Cùng chính sách OCR cho xem trước và tạo nháp. Không lưu lần xem trước. Không coi số thứ tự dòng là điều khoản. Bảo toàn liên kết trang, đoạn nguồn và chữ người dùng sẽ duyệt |
| [reextract.py](../backend/app/documents/reextract.py), [management_write.py](../backend/app/documents/management_write.py) | Giữ kiểm tra trạng thái, số trang, mã băm và xung đột khi trích xuất lại. Không dùng kết quả mô hình để vượt qua quy tắc sửa phiên bản |
| [extractors.py](../backend/app/reports/extractors.py), [engine.py](../backend/app/reports/engine.py), [facts.py](../backend/app/reports/facts.py) | Kiểm tra khả năng đọc lại cấu trúc từ chữ đã duyệt bằng `recover_node_table_segments`. Không truy cập ảnh lúc lập báo cáo. Chỉ xử lý lỗi biểu diễn bảng PDF từ kho, không đổi cách đọc tệp tạm, quy tắc tính hay giới hạn chung |

**Quy tắc chuyển từ lưới sang văn bản.** Chọn một cách biểu diễn hàng và ô có thể khôi phục đúng từ văn bản mà người duyệt nhìn thấy. Thử cả bảng hai cột, ký tự phân cách xuất hiện trong ô, xuống dòng trong ô và ô rỗng ở biên. Không loại toàn bộ dấu phân cách ở hai đầu nếu làm mất ô. Không dùng một bản dữ liệu phụ đã cũ sau khi người duyệt sửa chữ. Không đưa dấu định dạng do mô hình tạo ra vào trích dẫn như chữ gốc.

**Ca bắt buộc** · Dùng bảng mẫu sau để kiểm tra sau từng bước nhận dạng, ghép trang, phân đoạn, sửa, duyệt, đọc lại và tổng hợp.

| Đơn vị | Kỳ trước | Kỳ này |
|---|---:|---:|
| Tỉnh A | | 125 |
| | 48 | 63 |
| Tỉnh B | 0 | |
| Tỉnh C | 0012 | 12,5% |

Giá trị 125 phải ở cột thứ ba. Dòng không có tên đơn vị phải giữ trống cột đầu, không tự gán 48 cho tên đơn vị hoặc tự gán dòng cho Tỉnh A. Nếu thiếu nhãn cần thiết cho một phép tổng hợp, giữ cách bỏ qua dữ liệu không đủ căn cứ. Không chuyển mã 0012 thành 12, không đổi 12,5% thành 125%.

**Bàn giao** · Biên bản đi hết luồng từ PDF đến báo cáo, kèm đối chiếu trước và sau khi người duyệt sửa một ô. Nếu không giữ được quan hệ giữa giá trị và nguồn qua hợp đồng hiện tại, chưa bật nhánh bảng đó. Không tự mở rộng sang thay schema hoặc thay giao diện.

### Giai đoạn 5 · Kiểm thử nghiệp vụ, tải và an toàn

**Phụ thuộc** · Có thể chọn đường OCR hiện tại hoặc đường bổ sung trên cùng môi trường thử mà không thay đổi hồ sơ AI.

1. **So sánh ba cấu hình** trên cùng máy và cùng tập tệp. A dùng bản gốc. B thêm phát hiện chữ và bố cục. C thêm SLANet Plus. Giữ cùng DPI, bộ ngôn ngữ, mức đồng thời và dữ liệu. Đo ít nhất 3 lượt mỗi cấu hình, ghi riêng lần khởi động nguội. Không chạy song song hai đường xử lý trên kho thực.
2. **Đo khi có tải.** Chạy cùng bộ truy vấn khi chỉ tra cứu và khi nhập cùng lô scan. Đo độ trễ tìm kiếm và hỏi đáp riêng, số tác vụ quá giờ, CPU và bộ nhớ cực đại. Giới hạn số luồng và tác vụ dựa trên máy thực. Giữ thời gian chờ do đường gọi quy định, mặc định xử lý PDF là 120 giây. Không tăng giới hạn để che trường hợp xử lý chậm.
3. **Thử lỗi.** Thiếu trọng số, sai mã băm gói, ảnh quá lớn, PDF có nội dung bị cấm, tác vụ treo, lỗi tiến trình, đầu ra sai cấu trúc và hủy giữa chừng. Nếu chỉ lỗi thành phần bổ sung, dùng lại kết quả Tesseract đã có hoặc chạy cách cũ trong ngân sách còn lại. Không trả bảng dở dang như dữ liệu đầy đủ. Nếu hết thời gian hoặc lỗi kiểm tra tệp nguồn thì dừng theo cơ chế cũ. Dọn vùng tạm và tiến trình con.
4. **Thử theo vai trò.** Xác nhận người nhập, người duyệt và người tra cứu nhìn thấy đúng dữ liệu. Thử từ chối, trả lại, sửa đồng thời, nguồn đã ngừng, nguồn xóa mềm và người không đủ quyền. Giữ `require_user`, `set_user_security_context`, RLS, phản hồi 404, `no_store` và `record_security_audit()` theo [quy tắc dự án](../AGENTS.md). Lỗi ghi kiểm toán bắt buộc vẫn trả `503 AUDIT_UNAVAILABLE`.
5. **Kiểm tra căn cứ.** Chỉ cho phép trích dẫn khi nguồn có `source_provenance.verified_at` và đạt `node_source_text_valid(n.id)`. Giữ `quote_exact` nguyên văn từ `document_nodes.text_original`. Không tự xác minh hiệu lực. Không ghi chữ tài liệu, ảnh hoặc nội dung ô vào nhật ký đo hiệu năng.
6. **Thử đối chứng.** Khi OCR AI tắt, xác nhận không có tác vụ Vision, kể cả khi PaddleOCR lỗi. Khi bật có chủ đích trên môi trường thử riêng, chức năng OCR AI cũ vẫn yêu cầu đúng quyền và đúng trang. Kiểm tra lại tệp tạm, Word/TXT, Excel, CSV và các luồng ngoài phạm vi.

**Bàn giao** · Báo cáo theo từng nhóm mẫu và từng cấu hình tại mục 5. Mọi lỗi thay đổi quyền, trạng thái duyệt, nguồn trích hoặc gán sai số liệu đều chặn phát hành cho đến khi khắc phục và thử lại. Nếu tra cứu chậm, giảm mức song song hoặc thu hẹp nhóm trang dùng mô hình phụ.

### Giai đoạn 6 · Đóng gói, thí điểm và quay lại bản cũ

1. Khóa phiên bản thư viện, trọng số, mã băm, giấy phép và danh mục thành phần. Tích hợp vào [gói sạch Windows](../scripts/build-clean-portable.ps1) và kiểm tra các kịch bản [LAN](../scripts/build-lan-portable.ps1), [portable](../scripts/package-portable.ps1) đang dùng. Dùng cấu hình và đường dẫn tương đối, giữ riêng phụ thuộc API. Không kèm dữ liệu thử hoặc bí mật máy phát triển.
2. Thử trên Windows sạch không kết nối Internet. Đổi vị trí thư mục, khởi động, dừng và khởi động lại. Thử cả trường hợp có và không có bộ mô hình bổ sung. Đo dung lượng thật và xác minh không phát sinh kết nối ra ngoài.
3. Trên kho thử riêng, chỉ bật bộ OCR mới cho lần nhập thử sau khi đạt mục 5. So sánh số trang, nội dung đã duyệt, tác vụ, lịch sử sửa và kết quả mở căn cứ. Không tự triển khai lên máy chủ vận hành.
4. Chuẩn bị bản triển khai và cấu hình trước thay đổi. Khi cần khôi phục, dừng nhận tác vụ thử mới, để tác vụ hiện tại kết thúc hoặc hủy đúng quy trình. Tắt bộ xử lý bổ sung, trở về Tesseract. Nếu bản đóng gói lỗi, phục hồi gói cũ. Không sửa cấu hình OCR AI.
5. Kiểm tra lại một PDF có lớp chữ, một PDF scan có bảng và một truy vấn có trích dẫn. Đối chiếu mã băm, phiên bản và trạng thái duyệt trước/sau. Không xóa bản nháp, không quét lại kho và không ghi đè thay đổi của người dùng.

**Bàn giao** · Biên bản thử trên máy đích, số đo thực tế, hướng dẫn vận hành và kết quả diễn tập quay lại bản cũ. Chỉ đề nghị phát hành khi cả hai chế độ đều chạy được và người vận hành đã kiểm tra cách khôi phục.

## 5. Tiêu chí nghiệm thu

Các điều kiện giữ nguyên nghiệp vụ và dữ liệu là bắt buộc. **Các con số về chất lượng và tốc độ là mục tiêu đề xuất**, cần chốt ở giai đoạn 1 trước khi mở tập nghiệm thu độc lập. Ghi tử số, mẫu số và các bài bỏ qua cho từng nhóm. Nếu thiếu mẫu, ghi rõ chưa đủ dữ liệu.

| Hạng mục | Cách tính và mục tiêu |
|---|---|
| Chữ scan rõ | Tỷ lệ lỗi ký tự không quá 2% và không cao hơn bản gốc. So văn bản chuẩn hóa Unicode NFC, giữ dấu tiếng Việt, chữ số và dấu câu. Tính cả ký tự thêm, thiếu, thay sai |
| Chữ khó | So riêng lỗi dấu, số hiệu, ngày, tiền, tỷ lệ và đơn vị theo trường khớp hoàn toàn. Mục tiêu giảm lỗi ký tự tương đối ít nhất 10% khi bản gốc có lỗi. Không chấp nhận giảm chất lượng trường số quan trọng |
| Bảng có kẻ | Ít nhất 98% ô có nội dung đúng giá trị và vị trí. Đòi hỏi đúng hàng, cột và tiêu đề. Ô của bảng bị bỏ sót tính là lỗi. Đo riêng ô rỗng để không làm tăng điểm giả |
| Bảng phức tạp | Mục tiêu ít nhất 95% ô đúng nội dung và vị trí. Báo riêng từng nhóm không kẻ, gộp ô và nhiều tầng. Kiểm tra thêm số bảng phát hiện thừa, thiếu và chữ ngoài bảng bị lặp |
| Ca hồi quy bắt buộc | Đạt toàn bộ ca trang 10, 13 và bảng ví dụ ở giai đoạn 4. Không dịch cột, mất mã, biến rỗng thành 0 hoặc làm sai nguồn trích. Một lỗi nghiêm trọng vẫn chặn phát hành dù điểm trung bình đạt |
| Tra cứu khi đang nhập | Đo ít nhất 100 yêu cầu mỗi kịch bản với cùng bộ câu hỏi. Độ trễ p95 của tìm kiếm và hỏi đáp đo riêng, mỗi chỉ số tăng không quá 5% so với bản gốc ở cùng tải. p95 là thời gian mà 95% yêu cầu hoàn thành trong ngưỡng đó |
| Tốc độ OCR và tài nguyên | Ghi trung vị, p95 theo trang, tổng thời gian toàn lô, số tác vụ lỗi, RAM và CPU cao nhất. Không tăng tỷ lệ quá giờ. Chốt ngân sách thời gian cho nhóm bảng sau khi đo bản gốc |
| Hành vi và an toàn | 100% PDF gốc giữ nguyên mã băm. Không thay trạng thái duyệt, phạm vi quyền, hợp đồng API hoặc bằng chứng đã duyệt. Không gửi tài liệu ra ngoài máy. Không có lượt OCR AI khi cờ tắt |
| Khôi phục | Tắt bộ bổ sung và chạy lại được quy trình cũ, không cần thay schema, phục hồi cơ sở dữ liệu hoặc nhập lại tài liệu |

## 6. Kiểm tra phải lặp lại và mốc hiện tại

Lặp lại đủ bảy kiểm tra trong [AGENTS.md](../AGENTS.md) sau các thay đổi ở giai đoạn triển khai. Dùng cơ sở dữ liệu thử riêng và thực hiện các ca PostgreSQL bất đồng bộ theo quy ước dự án. Đối chiếu thêm giao diện đang có bằng cùng tài khoản và cùng tài liệu.

| Nhóm kiểm tra | Điểm kiểm thử có sẵn |
|---|---|
| Đọc PDF, lỗi và cách ly | [Đọc trang](../backend/tests/test_native_pdf.py), [an toàn PDF](../backend/tests/test_pdf_security.py), [tiến trình PDF](../backend/tests/test_pdf_worker_boundaries.py) |
| Rà soát, sửa, phê duyệt | [Duyệt OCR](../backend/tests/test_ocr_review.py), [bản nháp](../backend/tests/test_document_draft.py), [quản lý phiên bản](../backend/tests/test_document_management.py) |
| Bảo toàn căn cứ | [Phân đoạn](../backend/tests/test_tree_parser.py), [đoạn nguồn](../backend/tests/test_source_spans.py), [trích dẫn](../backend/tests/test_citation_api.py), [độ mật](../backend/tests/test_security_classification.py) |
| Báo cáo và bảng | [Tệp tạm](../backend/tests/test_report_extractors.py), [khôi phục bảng](../backend/tests/test_report_root_cause_fixes.py), [dịch vụ báo cáo](../backend/tests/test_report_service_and_api.py) |
| OCR AI độc lập | [API](../backend/tests/test_ocr_ai_api.py), [tác vụ](../backend/tests/test_ocr_ai_jobs.py), [đề xuất và kiểm duyệt](../backend/tests/test_ocr_ai_proposals_pg.py) |

**Mốc kiểm tra trên mã nguồn chưa thay đổi.** Ruff và mypy đạt, kiểm tra kiến trúc, 31 cặp migration, đường dẫn và OpenAPI đạt. Pytest có 991 bài đạt, 100 bài bỏ qua và 1 cảnh báo từ thư viện kiểm thử. Trong số bài bỏ qua, 98 bài cần PostgreSQL thử riêng và 2 bài thiếu dữ liệu mẫu. Đây là kết quả của ứng dụng gốc. Nghiệm thu PaddleOCR và SLANet Plus sẽ thực hiện sau khi có bản tích hợp.

**Điểm dừng của tài liệu** · Chưa triển khai giai đoạn nào. Mọi thay đổi kỹ thuật và hoạt động thí điểm nêu trên đều là công việc dự kiến.
