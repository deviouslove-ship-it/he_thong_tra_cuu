# OCR cho PDF scan trong hệ thống tra cứu gốc

**Cập nhật 27/12/2026** · Xem [kết quả bấm tìm và hỏi trên Chrome khi trích xuất PDF scan](TOI_UU_DO_TRE_OCR_BANG.md). Phép đo cũ trực tiếp qua ASGI ở dưới chỉ dùng để đối chiếu kỹ thuật. Đợt Chrome cuối đạt mục tiêu p95 cho tìm kiếm và câu trả lời trực tiếp trên kho thử. Phần tổng quan Qwen có lỗi quá giờ và chưa đạt điều kiện nghiệm thu.

Tài liệu vận hành và kết quả thử theo [kế hoạch sáu giai đoạn](KE_HOACH_TICH_HOP_PADDLEOCR_SLANET_PLUS.md). Mốc so sánh là bản gốc `590a98f` trên Windows x64.

**Trạng thái thí điểm** · Mặc định chạy `legacy`. Bộ bổ sung chỉ phục vụ nhập và rà soát PDF. OCR AI qua Qwen tiếp tục mặc định tắt. Không tự bật mô hình khi mở hồ sơ, tra cứu, hỏi đáp hoặc lập báo cáo. Chưa đủ căn cứ để bật đại trà.

## 1. Phạm vi và bộ mẫu

- Máy thử dùng Windows 11 Pro, Ryzen 9 6900HX, 16 luồng logic, khoảng 29,7 GiB RAM khả dụng cho hệ điều hành, Python 3.11.15, PostgreSQL 18.6 với pgvector, Tesseract 5.5.0 và dữ liệu `vie+eng`, `osd`. Cơ sở dữ liệu và kho bản gốc thử được tách riêng.
- Ba PDF công khai 351, 355 và 385 có tổng cộng 70 trang có chữ gốc. Lần đo nền giữ 70/70 trang ở chế độ đọc chữ gốc. Tệp hỗn hợp kiểm tra lại một trang của 351 và trang 10, 13 của 348. Tệp được đối chiếu SHA-256 theo [danh mục công khai](../evaluation/corpus_public_real/manifest.json).
- Bộ ảnh có đáp án tạo trước khi chạy OCR gồm 20 trang tiếng Việt, 20 bảng có kẻ, 10 bảng không kẻ. Mỗi ảnh được đánh mã băm trong kết quả đo. Ba lượt lặp lại kiểm tra tính ổn định trên cùng ảnh. Cỡ mẫu độc lập vẫn là 50. Đây là dữ liệu kiểm thử kỹ thuật, chưa có bộ scan thực độc lập đủ lớn để nghiệm thu dấu đỏ, trang nghiêng, bảng gộp ô hay tiêu đề nhiều tầng.
- Các bài kiểm thử không dùng thông tin đăng nhập sản xuất. Không ghi nội dung tài liệu hoặc giá trị ô vào báo cáo hiệu năng.

## 2. Nhận dạng văn bản

| Chế độ của `EVIDENCE_SCAN_OCR_MODE` | Xử lý trong tiến trình PDF |
|---|---|
| `legacy` hoặc giá trị không hợp lệ | Giữ đường Tesseract đang dùng |
| `text` | PP-DocLayout-S định vị bảng. PP-OCRv6 Small Detection tìm vùng chữ trên trang có cảnh báo. Tesseract đọc lại vùng khi phù hợp |
| `tables` | Bao gồm chế độ chữ và bổ sung SLANet Plus để kiểm tra lưới, ghép chữ vào ô |

Chỉ đường gọi đã cho phép OCR, có cấu hình Tesseract và trang đạt điều kiện `needs_ocr` mới đi qua bộ đọc. Mô hình nạp theo nhu cầu trong tiến trình con, dùng lại giữa các trang cùng tệp. API không cần cài Paddle. Không thay cài đặt Excel, Word, CSV, tệp tải tạm hay hồ sơ Ollama.

Thử đọc trực tiếp sáu dòng bằng PP-OCRv6 Small Recognition cho thấy nhiều dấu tiếng Việt bị mất. Gói thí điểm chỉ chứa ba mô hình định vị và cấu trúc. Chữ trong ô ưu tiên `vie` khi có trong cấu hình, văn bản ngoài bảng vẫn dùng cấu hình cũ. Chỉ lấy kết quả đọc lại khối chữ khi số từ, độ dài, độ tin cậy và cảnh báo đáp ứng kiểm tra. Giữ bản đọc cũ khi số hoặc ngày bất đồng. Trang đã phải xoay tiếp tục dùng kết quả Tesseract.

## 3. Bảng và giới hạn an toàn

- OpenCV tìm các đường kẻ ngang, dọc. PP-DocLayout-S đề xuất vùng khác, tối đa ba bảng trên trang. SLANet Plus xác nhận số hàng và cột. Bảng không kẻ cần thêm đối chiếu các hộp chữ với biên ô. Không lưu hoặc hiển thị HTML mô hình.
- Giữ tối đa 300 ô mỗi bảng và 30 cột. Ảnh ô được ghép thành một lô trong bộ nhớ, ánh xạ từ TSV về ô gốc. Thử lại có giới hạn với ô có mực nhưng chưa đọc được. Khi đọc ở hai tỷ lệ cho kết quả số khác nhau, giữ kết quả tỷ lệ gốc và đánh dấu `OCR_NUMERIC_DISAGREEMENT`. Không tự sửa theo từ điển, cộng lại hay tự điền ô trống.
- Chỉ xuất lưới hình chữ nhật rõ ràng. Cấu trúc gộp, xung đột đường kẻ, vùng chồng nhau, ghi chú bên cạnh bảng hoặc độ tin cậy yếu sẽ quay về chữ Tesseract kèm yêu cầu đối chiếu. Không ghép qua trang, không suy diễn phạm vi ô gộp. Chưa có cơ chế dựng lại tự động bảng gộp phức tạp.
- Khi thiếu mô-đun, sai trọng số hoặc hỏng suy luận, ưu tiên kết quả Tesseract đã có. Nếu tiến trình nâng cao treo hoặc thoát bất thường, chỉ thử lại chế độ cũ một lần trong thời gian còn lại. Ngân sách tổng vẫn do bên gọi quy định, mặc định 120 giây. Tệp vượt giới hạn hoặc sai mã băm không được phép bỏ qua kiểm tra.
- Worker dùng CPU, giới hạn luồng suy luận, mức ưu tiên dưới bình thường trên Windows. Trọng số được kiểm tra SHA-256 trước khi dùng. Trình nạp yêu cầu mô hình có sẵn và chặn các sự kiện mạng Python của worker. Đây chưa phải kiểm chứng chặn mạng cấp hệ điều hành cho mọi DLL.

## 4. Từ bản nháp đến báo cáo

Bảng hiển thị dưới dạng hàng có dấu `|`, kèm dòng phân cách sau tiêu đề để phân biệt hai bảng liền nhau. Ký tự phân cách trong ô được thoát. Văn bản nhiều dòng trong một ô được ghép bằng khoảng trắng. Mọi trang OCR giữ `local_ocr` và `needs_review`. Người kiểm duyệt cần đối chiếu mã, chữ số, dấu âm, phần trăm, đơn vị và ô trống với bản gốc trước khi xác nhận.

Báo cáo đọc lại văn bản đã duyệt, giữ ô trống ở hai đầu, không tự gán hàng thiếu tên cho hàng trước và loại mã số có số 0 đầu khỏi phép tính trên bảng PDF từ kho. Việc kiểm tra quyền, hiệu lực, phiên bản, trích dẫn nguyên văn và ghi kiểm toán vẫn dùng cơ chế hiện có. Không tạo bảng cơ sở dữ liệu hay thay hợp đồng API.

## 5. Đo và kiểm tra lại

### Kết quả ngày 27/12/2026

| Hạng mục | Kết quả quan sát |
|---|---|
| Chữ rõ | Cả ba chế độ đều sai 59 trên 4.831 ký tự, tương đương 1,22% sau chuẩn hóa NFC và khoảng trắng. Chưa thấy cải thiện chữ rõ |
| Chín trang đầu PDF scan công khai | Giữ nguyên kết quả chữ của Tesseract ở 9/9 trang, khớp 9/9 số hiệu sau khi bỏ khoảng trắng. Không nhận nhầm trang nào thành lưới bảng |
| Bảng có kẻ | Đúng cả giá trị và vị trí 355/360 ô có chữ hoặc số, đạt 98,61%. Giữ 40/40 ô trống |
| Bảng không kẻ | Đúng 177/180 ô có chữ hoặc số, đạt 98,33%. Giữ 20/20 ô trống |
| Hồi quy PDF 348 | Trang 10 ghép đúng hàng 5/5 mã biểu mẫu. Trang 13 giữ đủ 6 cột và 3 hàng dữ liệu. Một số dấu tiếng Việt, chú thích và dấu chấm còn sai |
| Mẫu nghiệp vụ | Ảnh bảng 3 cột trong PDF thử đi qua nhận diện, tạo nháp, sửa 125 thành 126 rồi trả về 125 qua API, gửi duyệt và đọc lại từ nút đã duyệt. Ghi nhận đúng 2 lần sửa. Duyệt hàng loạt bị chặn khi chưa xác nhận trang. Giữ nguyên mã băm, ô trống, 0, 0012 và 12,5% |
| Toàn bộ backend với PostgreSQL | Trước tích hợp đạt 1.089 bài. Sau tích hợp đạt 1.104 bài, cùng 2 bài bỏ qua do thiếu bộ báo cáo thực cục bộ. Sau lần tinh chỉnh cuối, 53 bài trọng điểm với PostgreSQL đạt, 1.006 bài không cần PostgreSQL đạt. Có cảnh báo thư viện Starlette về AnyIO |
| Kiểm tra tĩnh | Ruff, mypy, kiến trúc, 31 cặp migration, kiểm tra đường dẫn, đối chiếu OpenAPI và cú pháp ba script PowerShell đều đạt |

Chỉ chế độ `tables` xuất lưới có khung cho phép đo theo vị trí. Điểm này không phản ánh mức độ nhận ra từng từ của Tesseract khi chưa ghép ô. Có 8 ô sai trên 540 ô có nội dung, bao gồm nhầm chữ số. Vì thế số liệu trên phải được xem lại dù tỷ lệ khớp trung bình cao. Chưa có số đo đủ tin cậy cho bảng nhiều tầng hoặc ô gộp.

PDF hỗn hợp có ba trang chạy bằng mô-đun đã chuẩn bị mất 30,59 giây khi tạo nháp, quay về Tesseract mất 8,36 giây. Trong thư mục Windows đã đóng gói, cùng phép thử mất 43,80 và 9,16 giây. Thời gian gồm khởi tạo tiến trình và nạp mô hình. Các lần chạy có tải nền khác nhau, không dùng để suy ra một hệ số tốc độ cố định.

### Thời gian đọc ảnh

Giá trị mỗi ô là trung vị và p95 tính bằng giây cho một ảnh, cùng 50 ảnh chạy 3 lượt. Dùng lại mô hình trong cùng tiến trình, không tính thời gian ghi kho hoặc chờ duyệt.

| Chế độ | Chữ | Bảng kẻ | Không kẻ | Ảnh đầu tiên | Tổng 150 lần đọc |
|---|---:|---:|---:|---:|---:|
| Tesseract | 0,59 / 0,67 | 1,37 / 1,70 | 0,95 / 1,05 | 0,63 | 145,8 |
| Bố cục và chữ | 1,13 / 1,24 | 1,91 / 2,17 | 1,44 / 1,60 | 17,01 | 238,6 |
| Bố cục, chữ và bảng | 1,22 / 1,31 | 2,99 / 3,43 | 4,03 / 4,38 | 16,50 | 387,4 |

Đã xử lý đủ 450 lần đọc ảnh. Có 8/20 bảng kẻ và 2/10 bảng không kẻ báo bất đồng về số giữa các lần đọc ở hai tỷ lệ. Đỉnh bộ nhớ thường trú ghi nhận trong tiến trình đo cấu hình bảng khoảng 557 MiB, chưa tính tiến trình Tesseract con. Chưa đo riêng đỉnh CPU toàn hệ thống, dung lượng tạm tối đa và tỷ lệ quá giờ với PDF dài. Kết quả chế độ chữ thuộc lượt đối chứng trước khi hạ ngưỡng tìm vùng bảng. Các lượt đo có tác vụ khác cùng chạy.

### Độ trễ khi tra cứu

Đo qua HTTPX với ASGI và PostgreSQL thử. Mỗi chế độ có 5 lượt làm nóng rồi 100 yêu cầu tìm kiếm và 100 lượt hỏi đáp, kiểm tra cả kết quả truy xuất và liên kết căn cứ. Dùng cùng hồ sơ người đọc thử, một câu hỏi có căn cứ cố định, bộ nhớ phiên tạm và một tiến trình xử lý luân phiên hai ảnh bảng. Chỉ tăng giới hạn số phiên và số yêu cầu trên môi trường đo. Đây là kiểm tra độ trễ của đường truy xuất có kiểm soát quyền, chưa bao gồm sinh câu trả lời bằng mô hình lớn hay toàn bộ thời gian ghi một lô PDF.

| Điều kiện đo | p95 tìm kiếm, ms | p95 hỏi đáp, ms |
|---|---:|---:|
| Không chạy lô OCR | 290,09 | 40,04 |
| Tesseract | 98,37 | 41,71 |
| Chế độ chữ | 41,27 | 44,03 |
| Chế độ bảng | 39,70 | 45,33 |

Đây là lượt sau khi đóng gói và đo ảnh xong, tiến trình nâng cao có mức ưu tiên thấp. So với Tesseract, p95 hỏi đáp ở chế độ bảng tăng **8,7%**, vượt mục tiêu 5%. Lượt đầu tăng 13,5%. Trong lúc đóng gói có lần p95 tìm kiếm lên 295,87 ms. Độ trễ tìm kiếm biến động mạnh ngay cả khi không chạy OCR. Chưa thể kết luận OCR giúp tìm kiếm nhanh hơn hoặc đạt tiêu chí tải. Cần đo lại trên máy đích với nhiều truy vấn và bộ tài liệu thực, giới hạn số tác vụ nhập đồng thời trước khi cân nhắc đổi mặc định.

### Cách chạy lại

Chạy trong môi trường phát triển của dự án. Đặt biến môi trường cho vị trí Tesseract và tessdata hiện có. Công cụ `python` trong các lệnh dưới đây là Python 3.11 của môi trường backend. Dùng đường dẫn thư mục kết quả riêng đã tạo và phông tiếng Việt qua biến môi trường.

```powershell
$env:EVIDENCE_OCR_AI_ENABLED = 'false'
$env:SCAN_TEST_FONT = Join-Path $env:WINDIR 'Fonts/times.ttf'
$env:EVIDENCE_SCAN_OCR_ROOT = (Resolve-Path -LiteralPath $env:SCAN_MODULE_DIR).Path
foreach ($mode in 'legacy','text','tables') {
    $out = Join-Path $env:SCAN_RESULT_DIR ($mode + '.json')
    python evaluation/scripts/benchmark_scan_ocr.py --font $env:SCAN_TEST_FONT --output $out --mode $mode --repeats 3
}
python evaluation/scripts/check_scan_pdf.py
```

Bài kiểm tra luồng duyệt cần `EVIDENCE_TEST_DATABASE_URL` trỏ tới PostgreSQL thử có pgvector, quyền tạo và xóa schema thử, cùng `DEV_ALLOW_IN_MEMORY_STORE=true`. **Chỉ dùng cơ sở dữ liệu thử riêng**. Tệp ảnh và người dùng giả lập được tạo cho lần chạy.

```powershell
python -m pytest evaluation/scripts/check_scan_review.py --asyncio-mode=auto -q
```

## 6. Đóng gói, bật thử và khôi phục

Gói bổ sung đã thử chứa 102 thư viện, PaddleOCR 3.8.0, PaddlePaddle 3.3.1 CPU, PaddleX 3.8.0 và ba mô hình. Kiểm tra đủ 18.348 tệp trong danh mục SHA-256. Dung lượng tệp thực là 880.730.322 byte sau giải nén và 292.632.171 byte ở ZIP. SHA-256 của bản ZIP đã thử là `4d10a08d89259dbf691884e4a45b2219a7d3a44613f769b965a043549cb69615`. Gói Windows sạch gồm cả hệ thống và mô hình đã có đạt 7.091,6 MiB theo manifest. Đã đối chiếu 11 tệp backend thay đổi với thư mục đóng gói. Gói giữ phiên bản ứng dụng hiện tại 1.8.5 và phiên bản Git nền, các chỉnh sửa thí điểm chưa tạo commit.

Đã chạy trực tiếp tiến trình PDF bằng Python, Tesseract và các mô hình trong thư mục đóng gói, tách khỏi thư mục mã nguồn trên cùng máy Windows. Chưa chạy toàn bộ dịch vụ LAN, đăng ký IIS, cấu hình DNS hay tường lửa. Chưa thử độc lập trên Windows Server sạch. Script LAN và portable đã kiểm tra cú pháp, chỉ dựng trọn gói sạch.

1. Dùng máy dựng Windows x64 với Python 3.11 và `uv`. Chọn một thư mục đích mới ngoài kho mã nguồn qua `SCAN_MODULE_DIR`. [Trình chuẩn bị](../scripts/prepare_scan_ocr.py) cài gói vào thư mục riêng theo [khóa phiên bản và SHA-256](../backend/app/documents/scan_ocr/requirements-win-cpu.lock), tải đúng phiên bản [ba mô hình](../backend/app/documents/scan_ocr/models.json). Chỉ bước chuẩn bị cần Internet nếu chưa có bộ nhớ đệm. Có thể thêm `--model-cache` và thư mục chứa ba thư mục mô hình đã tải.
2. Dùng `--verify` kiểm tra lại trước khi đóng gói. Thư mục có `components.json`, giấy phép và metadata của từng thư viện, cùng `files.sha256`. Đối chiếu mã băm ZIP từ nguồn tin cậy trước khi giải nén. Chỉ cấp quyền ghi thư mục mô-đun cho người quản trị vì thư mục này chứa mã thực thi.
3. Cả [bản sạch](../scripts/build-clean-portable.ps1), [LAN](../scripts/build-lan-portable.ps1) và [portable](../scripts/package-portable.ps1) nhận thêm tham số tùy chọn `-ScanOcrRoot`. Không truyền tham số này nếu giữ gói cũ. Bản LAN có cơ chế sao chép dữ liệu riêng, chỉ dùng khi có chủ đích. Không đưa dữ liệu thật vào bản sạch.

```powershell
python scripts/prepare_scan_ocr.py $env:SCAN_MODULE_DIR
python scripts/prepare_scan_ocr.py $env:SCAN_MODULE_DIR --verify
./scripts/build-clean-portable.ps1 -ProgramsRoot $env:EVIDENCE_PROGRAMS_ROOT -OutputRoot $env:SCAN_OUTPUT_DIR -ScanOcrRoot $env:SCAN_MODULE_DIR
```

4. Với backend đã cập nhật, thư mục mặc định là `scan-ocr` nằm cạnh thư mục `app` của backend, tức `app/backend/scan-ocr` trong gói. Nếu dùng ZIP riêng, giải nén vào `app/backend` để có đúng một cấp `scan-ocr`. Không ghi đè thư mục đang chạy. Khi phát triển có thể dùng `EVIDENCE_SCAN_OCR_ROOT` là đường dẫn tuyệt đối do quản trị viên cấu hình. Thư mục mẫu chứa trực tiếp `packages` và `models`.
5. Trên **bản thử riêng**, sửa `config/evidence.env` thành `EVIDENCE_SCAN_OCR_MODE=tables` hoặc `text`. Giữ `EVIDENCE_OCR_AI_ENABLED=false`. Khởi động lại bằng quy trình cũ, thử một tệp có lớp chữ và một tệp scan. Không chạy lại kho. Lỗi thiếu mô-đun phải giữ được đường Tesseract nếu Tesseract vẫn hoạt động.
6. Khi quay lại, dừng nhận tác vụ mới, chờ tác vụ cũ kết thúc, trả `EVIDENCE_SCAN_OCR_MODE=legacy` và khởi động lại. Kiểm tra mã băm, chữ gốc, trạng thái duyệt và căn cứ. Không cần đổi schema, phục hồi dữ liệu hoặc ghi đè sửa đổi của người dùng. Tắt mô-đun chỉ tác động đến lần trích xuất tiếp theo.

Trước phát hành cần thử trên máy Windows đích sạch và ngắt mạng, thử dừng và mở lại, đo lại theo tải nhập thật, kiểm tra các trường quan trọng với mẫu độc lập và có người vận hành xác nhận. Không dùng số đo từ ảnh tổng hợp để kết luận mọi PDF đạt ngưỡng.
