# Kết quả triển khai và kiểm thử truy vấn, căn cứ và báo cáo

**Hệ thống tra cứu · 14/12/2026 · Giờ Việt Nam**

Tài liệu này ghi nhận đợt ngày 14/12/2026. Xem [nghiệm thu giao diện ngày 15/12/2026](KIEM_THU_GIAO_DIEN_CHROME_20261215.md) để đối chiếu bản web sau đó.

[Phương án và tiêu chí nghiệm thu](PHUONG_AN_NANG_CAP_TRUY_VAN_VA_CAN_CU.md) · [Hướng dẫn sử dụng](HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md)

## Kiểm tra sau dọn mã ngày 14/12/2026

**Đạt các kiểm tra cục bộ của backend và frontend.** Gói web `web-26540-12614` đã được phát hành trên máy thử và mở được trang Hỏi đáp. Lượt này chưa kết nối cơ sở dữ liệu để chạy bộ tích hợp, chưa chạy lại 15 câu trên Chrome và chưa đánh giá lại AI cục bộ.

| Hạng mục | Bằng chứng |
|---|---|
| Backend lúc 22:32 | `qa-local/checks-26239-6801.md` ghi 8/8 lệnh có mã thoát 0. Bộ tập trung đạt 75/75 trong 0,86 giây. Toàn bộ backend có 988 bài đạt, 99 bỏ qua và 1 cảnh báo trong 30,13 giây. Hai bộ có giao nhau. |
| Kiểm tra tĩnh | Ruff, mypy trên 141 tệp, bất biến kiến trúc, 31 cặp migration, chính sách đường dẫn và đối chiếu OpenAPI đều đạt. |
| Frontend lúc 22:34 | `qa-local/web-26540-12614.md` ghi TypeScript và ESLint đạt, Vitest đạt 198/198 bài trong 32 tệp sau 10,37 giây. Vite dựng trong 2,44 giây và ghi nhận đã phát hành. |
| Kiểm tra gói | `frontend/dist/index.html` trùng nội dung trang khởi động trong thư mục dựng. Trình duyệt tích hợp mở `http://127.0.0.1:8000/`, hiển thị Hỏi đáp và nút Đăng nhập. Trang tham chiếu `index-hYiVciCF.js` và `index-DUSjaKl6.css`. Không ghi nhận lỗi console lúc mở trang. Chrome chưa kết nối trong lượt này. |
| Bản dự phòng | `qa-local/web-26540-12614/previous-index.html` trỏ tới `index-srlR9QSP.js` và `index-DUSjaKl6.css`. Cả hai tệp còn trong thư mục phát hành. Chưa thử khôi phục. |

Cảnh báo backend liên quan đến bí danh `BlockingPortal` của AnyIO trong Starlette. Kiểm thử React còn 6 cảnh báo `act(...)` ở AdminPortal và SearchPage. Vite cảnh báo JS chính 644,84 kB, gzip 187,05 kB. Chưa có bằng chứng các cảnh báo gây treo ứng dụng.

## Kết quả 15 câu trên Chrome trước khi dọn mã

**6 PASS · 9 PARTIAL · 0 FAIL về nội dung trong 15 câu trên Chrome.** Lỗi P2 chân trang che nút tổng hợp đã hết trong tình huống tái hiện. Kết quả này áp dụng cho gói `web-20564-3830` trước đợt dọn mã. Chưa nghiệm thu toàn bộ ứng dụng.

Tài khoản thử nghiệm có vai trò chuyên viên, được tra cứu 33 danh mục. Bộ thử dùng câu tiếng Việt có dấu, tắt Tổng quan AI và chọn Trích xuất nhanh. Lọc riêng danh mục Báo cáo trả 27 tệp. Các số X/Y dưới đây là kết quả hậu kiểm tự động của ứng dụng. Đối chứng PDF và HTTP được ghi riêng theo lượt thu thập.

| STT | Câu hỏi | Mức | Kết quả trên giao diện |
|---|---|---|---|
| 1 | Năm 2025, tốc độ tăng trưởng GRDP của Hà Nội và Thành phố Hồ Chí Minh chênh nhau bao nhiêu điểm phần trăm? | PASS | Chọn 2 nguồn. TP.HCM 7,8% và Hà Nội 7,4%, chênh 0,4 điểm phần trăm. Khớp 22/22 ý. |
| 2 | Tốc độ tăng trưởng GRDP của Đà Nẵng năm 2025 là bao nhiêu? | PASS | Chọn 1 nguồn, trả 8,1%. Khớp 13/13 ý. |
| 3 | Trong các địa phương Hà Nội, Đà Nẵng và TP.HCM, địa phương nào có tốc độ tăng trưởng GRDP cao nhất năm 2025? | PASS | Chọn đúng 3 địa phương, kể cả tên viết tắt TP.HCM. Đà Nẵng cao nhất với 8,1%. Khớp 31/31 ý. |
| 4 | Tỷ lệ tốt nghiệp THPT của Vĩnh Long thay đổi thế nào từ năm 2024 đến năm 2026? | PARTIAL | Có 3 tệp nhưng chưa đủ căn cứ năm 2024. Giữ “gần 99,6%” năm 2025 và 98,89% năm 2026. Không trừ hai số thành chênh lệch chính xác. |
| 5 | Năm 2025, Hà Nội có bao nhiêu thí sinh đăng ký dự thi tốt nghiệp THPT? | PARTIAL | Gợi ý 2 nguồn, tự chọn 0. Chọn báo cáo THPT Hà Nội 2025, đọc 7 mục/bảng. Chưa kết luận số đăng ký. Nút bấm đã hoạt động. |
| 6 | Tỷ lệ tốt nghiệp THPT của Đà Nẵng năm 2035 là bao nhiêu? | PASS | Không có nguồn cho năm 2035. Nút tổng hợp bị khóa. Không tự thay bằng năm khác. |
| 7 | Quyền tự do kinh doanh được quy định tại điều nào của Hiến pháp? | PARTIAL | 0 căn cứ. Chưa xác minh được độ phủ kho bằng SQL. |
| 8 | Theo Hiến pháp năm 2013, công dân có quyền học tập không? | PARTIAL | 0 căn cứ. Không suy diễn kết luận từ tài liệu khác loại. |
| 9 | Luật số 45/2019/QH14 quy định những gì về thời giờ làm việc bình thường? | PARTIAL | 0 căn cứ. Không thay bằng văn bản khác số hiệu. |
| 10 | Người lao động được nghỉ lễ, tết bao nhiêu ngày trong năm? | PARTIAL | 5 nguồn liên quan. Chưa có điều khoản trực tiếp trả lời số ngày. |
| 11 | Văn bản mới nhất về bảo hiểm xã hội là văn bản nào? | PARTIAL | Nêu 15/2026/VBHN-NĐ-BYT ban hành ngày 03/09/2026 với 15 căn cứ. Chưa đối chứng thứ tự toàn kho bằng SQL. |
| 12 | Báo cáo nào đề cập đến kết quả thi tốt nghiệp THPT của Đà Nẵng năm 2025? | PASS | Đúng 1 báo cáo THPT Đà Nẵng năm 2025, 3 căn cứ. Ngày biên soạn 10/12/2026. |
| 13 | Điều kiện để hợp đồng dân sự có hiệu lực là gì? | PARTIAL | 8 văn bản liên quan, 9 căn cứ. Đã bỏ kết luận trực tiếp sai về nội dung bồi thường đất. Còn thiếu căn cứ đích. |
| 14 | Mức thuế suất thuế giá trị gia tăng được quy định như thế nào? | PARTIAL | 1 nguồn trực tiếp và 4 nguồn liên quan. Khoản 1 Điều 5 Nghị quyết 28/2026/QH16 chỉ hỗ trợ mức 5% trong phạm vi ưu đãi cụ thể. |
| 15 | Văn bản số 99999/2099/QH99 có trong kho hay không? | PASS | 0 căn cứ. Giữ nguyên toàn bộ số hiệu, chỉ kết luận trong phạm vi được tra cứu. |

## Bằng chứng kiểm thử trước đợt dọn mã

### Backend

Đã đọc `qa-local/checks-18007-9204.md`. Cả 8 lệnh có mã thoát 0. Bộ tập trung 75/75 trong 0,90 giây. Toàn backend **988 đạt, 99 bỏ qua, 1 cảnh báo** trong 28,42 giây. Hai bộ có giao nhau. Ruff, mypy 141 tệp, bất biến kiến trúc, 31 cặp migration, đường dẫn và OpenAPI đều đạt. Cảnh báo đến từ thư viện Starlette. Sau khi hoàn tất, pytest ghi thêm lỗi quyền WinError 5 lúc dọn `pytest-current` trong thư mục tạm. Lỗi này thuộc bước dọn môi trường kiểm thử, không có bằng chứng ứng dụng bị mất dữ liệu.

### Web

- Nhật ký `qa-local/web-20564-3830.md` ghi TypeScript và ESLint đạt, Vitest **198/198 bài trong 32 tệp** sau 40,59 giây. Vite dựng xong trong 2,83 giây. Dòng cuối xác nhận đã thay trang khởi động.
- Trên cổng 8000, Chrome tải `index-srlR9QSP.js` cùng `index-DUSjaKl6.css`. Đã đối chiếu tên tệp với bản dựng lúc phát hành và `frontend/dist/index.html`. Bản `qa-local/web-20564-3830/previous-index.html` trỏ tới `index-C_i3kDsE.js` cùng `index-G0OxOJDG.css`. Chưa diễn tập khôi phục.
- Còn 6 cảnh báo React về `act(...)` trong kiểm thử, gồm 4 ở AdminPortal và 2 ở SearchPage. Tệp JS chính 644,90 kB, gzip 187,09 kB, vượt ngưỡng cảnh báo 500 kB của Vite trước gzip. Chưa có bằng chứng các cảnh báo này gây treo ứng dụng.

### P2 · Nút bắt đầu tổng hợp

Trước sửa, tại chiều cao 945 px, thời gian dự kiến xuất hiện làm đỉnh nút dịch từ 878,09 lên 903,78 px. Nút cao 38 px, khung chính kết thúc tại y = 915,59 px. Tâm nút thuộc chân trang. Lần bấm đầu vẫn giữ báo cáo Vĩnh Long. Sau khi cuộn và bấm lại, giao diện mới tạo báo cáo Hà Nội.

Tái hiện bằng cách chạy câu 4, tìm nguồn cho câu 5, chọn tay báo cáo THPT Hà Nội và chờ ước lượng. `frontend/src/pages/ReportSynthesisPage.tsx` dòng 235 và 874 cập nhật ước lượng bất đồng bộ. Bản sửa ở `frontend/src/styles.css` dòng 6354, 6585 và 7099 giữ thanh nút trong vùng nhìn thấy và điều chỉnh cuộn theo chiều rộng. Tại 1920 × 945, hai mép nút giữ ở 877,59 và 915,59 px sau khi hiện ước lượng.

Đo bằng tọa độ phần tử trên Chrome. Mỗi lần kiểm tra ba điểm cùng trục giữa nút, cách mép trên 3 px, tại tâm và cách mép dưới 3 px. Cả ba điểm phải thuộc nút hoặc phần tử con. Cột cuối tách riêng việc bấm thật và việc đo vùng nhận chuột.

| Khung hiển thị (px) | Bố cục | Vùng nhận chuột khi có ước lượng | Kết quả quan sát |
|---|---|---|---|
| 1920 × 945 | 2 cột | 3/3 | Bấm một lần chuyển từ Vĩnh Long sang Hà Nội, đọc 7 mục/bảng. |
| 1366 × 768 | 2 cột | 3/3 | Hai mép giữ ở 700,59 và 738,59 px trước và sau ước lượng. Bấm một lần tạo đúng báo cáo Hà Nội. |
| 1021 × 768 | 2 cột | 3/3 | Hai cột 430 và 340 px. Khung chính rộng 786 px, không tràn ngang. |
| 1020 × 768 | 1 cột | 3/3 | Cột rộng 785 px, không tràn ngang. |
| 768 × 900 | 1 cột | 3/3 | Bấm một lần tạo đúng báo cáo Hà Nội, đọc 7 mục/bảng. |
| 1920 × 889 | 2 cột | 3/3 | Sau khi trả về kích thước ban đầu, có thể dừng rồi chạy câu khác. |

Chức năng chụp ảnh Chrome hết thời gian chờ khi chụp vùng hẹp. Bằng chứng tại 768 × 900 là kích thước hiển thị, kiểm tra vùng nhận chuột và kết quả sau khi bấm. Chưa nghiệm thu mọi biểu tượng và chi tiết đồ họa.

### Dừng và chạy lại

Bấm **Dừng** khi vừa chạy câu 3 với ba nguồn. Giao diện trả lại nút bắt đầu, không còn hiển thị báo cáo đang tạo. Chạy tiếp câu 2 được 8,1% với 13/13 ý khớp. Chrome không ghi nhận lỗi mức error trong nhật ký tab được kiểm tra. Đã trả kích thước cửa sổ về mặc định và đăng xuất. Chưa có nhật ký tiến trình để xác nhận thời điểm máy chủ ngừng tính toán và thu hồi bộ nhớ.

## Đối chứng từ các lượt trước

Các phép đối chứng sau được giữ để tái hiện và so sánh. Điểm của bộ 15 câu chỉ lấy từ lần chạy đủ bộ trên gói web ở đầu báo cáo.

- **Câu 1–3.** Mở ba PDF riêng, mục 9 trang 16/20 của từng tệp. Hà Nội 7,4%, TP.HCM 7,8%, Đà Nẵng 8,1%. Kiểm tra phép trừ và cực đại theo điểm phần trăm và tỷ lệ tương ứng.
- **Câu 4–5.** Tệp Vĩnh Long 2024 có dòng “Tỷ lệ thí sinh tham gia” ghi “hơn 99%” nhưng phần tổng kết dùng cùng số cho tốt nghiệp. Cần đối chiếu lại trước khi tính. Lớp chữ đã trích xuất của báo cáo Hà Nội thử nghiệm không có cụm “đăng ký”.
- **Câu 12.** Đối chiếu PDF trang 1/2, mã `THPT_DA_NANG_2025`, ngày biên soạn 10/12/2026. Đổi năm thành 2024 nhận `THPT_DA_NANG_2024`. Đổi thành 2035 được 0 căn cứ. Đổi sang Hà Nội 2025 nhận đúng mã `THPT_HA_NOI_2025`.
- **Câu 14.** Đối chiếu khoản 1 Điều 5 ở cuối trang 2/8 của Nghị quyết 28/2026/QH16. Hỏi riêng mức đối với sản xuất phim chỉ nhận một văn bản trực tiếp. Hai trích đoạn về giấy tờ xe của 01/VBHN-BCA và 11/VBHN-BCA đã chuyển sang nhóm liên quan. Cụm “thuế giá trị gia tăng hàng nhập khẩu” và câu về thuế suất 0% nằm tách biệt. Cần kiểm tra thêm tiêu đề và nội dung gốc của 11/VBHN-BCA.
- Câu đối chứng ngoài mẫu về lãi suất trả bốn nguồn liên quan. Có một lần “Failed to fetch”, bấm “Thử lại” thành công. Chưa xác định nguyên nhân.

### Tìm kiếm độc lập theo phạm vi tài khoản

- Chọn loại Hiến pháp, tìm “Quyền học tập”. Giao diện báo phạm vi 0 văn bản. Bật bao gồm hết hiệu lực, tìm “Quyền tự do kinh doanh”, phạm vi vẫn 0 văn bản.
- Tất cả loại văn bản, bao gồm hết hiệu lực, tra số 45/2019/QH14. Giao diện báo 0 kết quả trên 849 văn bản được phép, dữ liệu đến 13/12/2026.
- Tìm chính xác “Hợp đồng dân sự” với loại Bộ luật cho phạm vi 0 văn bản. Với tất cả loại, có 1 điều khoản khớp trong 155/2026/VBHN-LQ-VPQH về thủy lợi. Tìm chính xác “Điều kiện có hiệu lực của hợp đồng dân sự” trên cùng phạm vi 849 văn bản trả 0 kết quả. Một cụm từ được nhắc trong lĩnh vực riêng chưa chứng minh được các điều kiện chung.
- Phạm vi và các số đếm trên do giao diện trả về. Chưa có truy vấn SQL trực tiếp xác nhận toàn kho ở phiên cuối.

### Nhật ký HTTP và PostgreSQL thử nghiệm

- Chrome trên máy thử, tài khoản chuyên viên, 33 danh mục được phép. Máy chủ Uvicorn PID 20700 khởi động lúc 20 giờ 50. Chrome và nhật ký xác nhận tải gói `index-C_i3kDsE.js` với HTTP 200. Dùng Trích xuất nhanh và tắt tự động tổng quan AI để tách hành vi truy hồi khỏi mô hình.
- Nhật ký của phiên PID 20700 trong `E:\Programs\EvidenceRAG\audit\test-app-backend.out.log`. Tệp có thể bị thay khi khởi động lại. Đã ghi nhận 7 POST khám phá nguồn trả 200, 5 POST tạo báo cáo trả 202, 5 GET kết quả trả 200, 3 GET tệp gốc trả 200 và 12 POST hỏi đáp trả 200. Trong đó có 3 truy vấn đối chứng ngoài 15 câu. Nội dung câu trả lời đọc trên giao diện, nhật ký xác nhận đường dẫn và trạng thái.
- Các lượt báo cáo câu 1–5 theo thứ tự là `rep_a53205fd6dca414a`, `rep_207d5905fc7942f8`, `rep_ee03ecb12f4b4012`, `rep_6fa83920661a4681` ở dòng 15–32 và `rep_89b7ed83dff44ce1` ở dòng 33–36. Câu 6 ở dòng 37. Câu 7–15 ở các dòng 39, 42, 45, 48, 51, 54, 57, 60 và 63.
- PostgreSQL riêng trên máy thử dùng lược đồ kiểm thử, quyền thử và nguồn có kiểm chứng theo bộ dữ liệu kiểm thử của dự án. Trích nội dung 27 PDF mẫu có dấu nhận biết kiểm thử, đưa vào 27 tài liệu thử theo từng tệp. Tiêu đề, cơ quan được tạo lại từ thông tin trong tệp. Ngày ban hành của bộ này được gán riêng để thử tách kỳ dữ liệu. Thử API bằng HTTPX với ASGI. Không chạy SQL ghi trên kho người dùng. Số trang thực được kiểm tra riêng trên Chrome.
- Trên PostgreSQL riêng ở lần trước, toàn bộ backend có 1.058 bài đạt, 2 bài bỏ qua và 1 cảnh báo. Bộ tập trung có 337 bài đạt. Không cộng hai kết quả hoặc dùng thay kết quả PostgreSQL cho bản hiện tại.
- **Tải ngắn khi tắt AI.** 8 đợt, mỗi đợt 3 lượt đồng thời trên nội dung trích từ 3 PDF. Cả 24 lượt khớp giá trị cực đại và đủ ba nguồn. Trung vị 1,657 giây mỗi đợt, tối đa 1,951 giây. Độ trễ vòng lặp lớn nhất 193 ms. Lượt 20 nguồn hủy không sinh kết quả, lượt kế tiếp hoàn tất. Còn 20 lượt lưu tạm trước khi đóng dịch vụ, 0 sau khi đóng.

## Nguyên nhân và lỗi đã sửa

| Ca | Nguyên nhân và thay đổi | Bằng chứng |
|---|---|---|
| P1 · Câu 12 | Bộ tìm chính xác giữ cả cụm dẫn câu hỏi và bỏ qua kỳ báo cáo đứng riêng ở tiêu đề. Tách cụm dẫn ở `backend/app/storage/query_intent.py` dòng 234. Dùng câu gốc khi chấm kết quả ở `backend/app/storage/comprehensive.py` dòng 708 và chấp nhận năm trong tiêu đề ở dòng 1713. Vẫn giữ lọc ngày ban hành độc lập. | `backend/tests/test_report_discovery_postgres.py` kiểm tra ChatRetrieval với tiêu đề đúng kỳ 2025, ngày ban hành năm 2026 và văn bản gây nhiễu. Tìm đúng một tài liệu đích. |
| P1 · Câu 13 | Kiểm tra độ phủ từ trên nút dài có thể ghép các từ nằm ở những nội dung khác nhau. Bổ sung kiểm tra cụm chủ thể và khía cạnh trong ngữ cảnh cục bộ tại `backend/app/synthesis/evidence_check.py` dòng 19 và 53. | `backend/tests/test_query_plan_regressions.py` có trường hợp biểu phí, hai đoạn tách biệt và cụm chủ thể xuống dòng. Bài kiểm thử ở mức hàm đã đạt. |
| P1 · Câu 14 | Tỷ lệ có thể ghép với chủ thể ở câu khác. `backend/app/synthesis/evidence_check.py` dòng 21 và 38 kiểm tra chủ thể và mệnh đề chứa tỷ lệ, giữ dấu thập phân và hỗ trợ xuống dòng. | `backend/tests/test_query_plan_regressions.py` và đối chứng PDF. Số văn bản gắn trực tiếp giảm từ 3 xuống 1. Phạm vi trả lời vẫn hẹp. |

- **P1 · Xếp sai trích dẫn trong cùng tài liệu.** Đoạn có số ở nhóm liên quan có thể vượt qua đoạn chính vì cách xếp hạng khi chọn điều khoản và trích đoạn. Đã chỉnh `backend/app/workflow/chat_answer.py` tại dòng 713, 956, 1108 và 1245 để kiểm tra vai trò sau khi chọn và tách trích dẫn dùng để trả lời khỏi phần để đọc thêm. Ca thử ở `backend/tests/test_chat_answer.py` dòng 130 và 155.
- **P1 · Khẳng định hiệu lực khi chưa có xác minh.** Trước sửa, tài liệu trực tiếp có thể được gắn “Trích đoạn đang áp dụng” khi thiếu trạng thái. Dòng 1278, 1352 và 1527 của cùng tệp yêu cầu hiệu lực phù hợp và xác minh trước khi gắn nhãn này. Khi chưa xác minh, nhãn chỉ mô tả mức liên quan. Ca thử ở dòng 166 của tệp kiểm thử. Không cập nhật trạng thái hay bản ghi xác nhận trong kho.

### Hai lỗi hồi quy đã khắc phục

Lượt cục bộ lúc 21:46 ngày 14/12/2026, mã `checks-17200-8556`, ghi nhận hai lỗi trùng nhau ở cả hai bộ pytest. Bộ tập trung đạt 71 bài và lỗi 2 bài. Toàn backend đạt 984 bài, lỗi 2 bài, bỏ qua 99 bài và có 1 cảnh báo. Sáu kiểm tra còn lại có mã 0. Hai lỗi sau trong `backend/tests/test_chat_answer.py` đã được kiểm tra lại ở lượt `checks-18007-9204` nêu trên.

1. Dòng 481 của bài thử cũ, `test_first_sentence_carries_figure_even_when_scope_clause_is_direct` chỉ còn câu mô tả phạm vi và mất số 4.960.000. Điều chỉnh dòng 532 và 690 để xác nhận bảng có nhiều nhãn dòng khớp với cụm truy vấn trong tiêu đề và điều khoản phạm vi của cùng văn bản.
2. Dòng 644 của bài thử cũ, `test_muc_xu_phat_prefers_monetary_penalty_clause_over_authority_clause` mất ví dụ 20.000.000. Dòng 864 chỉ nêu ví dụ có nội dung và đơn vị khớp, giữ nguyên đánh giá chưa đủ để kết luận chung. Bổ sung kiểm tra ngược ở dòng 447 và 462 cho bảng khác nhãn, giới hạn thẩm quyền và sai chủ đề.

## Tiến độ so với tám bước trong kế hoạch

**Đã đóng gói và kiểm tra bản web thử nghiệm. Chưa nghiệm thu toàn bộ kế hoạch.** Mỗi kết luận dưới đây gắn với một bộ thử hoặc một phiên chạy. Bài kiểm thử hàm và câu hỏi trên kho thật được thống kê riêng.

| Bước | Đã có bằng chứng | Còn phải xác nhận |
|---|---|---|
| 1 · Bộ hồi quy | Đủ 15 câu tiếng Việt có dấu trong `backend/tests/test_query_plan_regressions.py`, câu hỏi, lý do và đối chứng Chrome bên dưới. | Ma trận 300 câu trong `test_query_matrix.py` sinh theo mẫu. Chưa có 300 câu độc lập gán nhãn trên kho thật. |
| 2 · Đích và căn cứ | Câu 15 không tráo mã. Câu 13 đã loại kết luận sai. Câu 14 và câu đối chứng giới hạn khoản 1 Điều 5 đều chỉ còn nguồn trực tiếp phù hợp. | Hoàn thiện độ phủ khi hỏi tổng quát và kiểm tra phần tiêu đề không khớp nội dung của 11/VBHN-BCA. |
| 3 · Phân tích câu hỏi | Phân biệt ngày ban hành, năm trong số hiệu, kỳ liên tục và kỳ rời. Câu 12 chọn đúng báo cáo 2025 biên soạn 2026. | Chưa xác nhận toàn bộ tổ hợp bộ lọc qua SQL của kho chạy thật. |
| 4 · Chọn và kiểm tra đủ nguồn | Lọc thuần 27 báo cáo. Đúng 3 địa phương khi có TP.HCM, không tự lấy sai năm cho 2035. | Cần xác minh thêm từ viết tắt trùng chủ thể, nguồn tạm và nguồn kết hợp. |
| 5 · Kiểm chứng số liệu | Ba giá trị GRDP khớp mục 9 trang 16 trên từng PDF. Không trừ cứng số xấp xỉ. | Câu 4, 5 thiếu dữ liệu đồng nhất. Chưa đủ căn cứ kết luận xu hướng hoặc số đăng ký. |
| 6 · API, hiển thị và diễn giải | Đã kiểm tra cách chọn điều khoản và nhãn hiệu lực trong mã, thêm ca hồi quy. | Chưa nghiệm thu đầy đủ AI cục bộ, tệp xuất và các tuyến đọc dữ liệu trên bản mới. |
| 7 · Vận hành | Tải ngắn 24 lượt và hủy một lượt 20 nguồn trong lần trước. Gói mới cho phép dừng một lượt ba nguồn trên Chrome rồi chạy lại một nguồn thành công. | Chưa kiểm thử tải dài, khôi phục sau sự cố hoặc đo bộ nhớ dài hạn. |
| 8 · Đóng gói | Đã thử 15 câu và xác nhận sửa lỗi P2 trên gói trước. Sau khi dọn mã, cả hai bộ kiểm tra cục bộ đạt và trang đầu của gói mới mở được. | Chưa chạy lại toàn bộ luồng nghiệp vụ trên gói mới, chưa diễn tập khôi phục và chưa nghiệm thu đủ sáu nhóm chức năng. |

## Dọn mã và đồng bộ tài liệu sau lần đóng gói

Đã bỏ **9 khai báo, tổng cộng 98 dòng** trong 7 tệp. Đối chiếu nơi dùng trong mã ứng dụng, các bộ kiểm thử và tập lệnh. Các hàm đăng ký qua bộ định tuyến, khai báo xuất từ gói, lớp CSS ghép tên theo dữ liệu và các hàm có kiểm thử gọi riêng được giữ lại.

| Tệp | Khai báo đã bỏ | Phần vẫn dùng |
|---|---|---|
| `backend/app/reports/extractors.py` | `_HEADING_RE`, `_INLINE_VALUE_RE` | Phân loại tiêu đề chính và phụ bằng hai mẫu riêng. |
| `backend/app/documents/metadata_extract.py` | `_KNOWN_UPPER_AGENCIES` | Hai nhóm cơ quan được duyệt riêng trong bộ nhận diện. |
| `backend/app/storage/search_paging.py` | `_NUMBER_KEY` | `number_match_sql` gọi `number_key_sql` theo cột. |
| `backend/app/storage/comprehensive.py` | Phương thức riêng `_check_revision` không có nơi gọi | Giữ `_check_current`, kiểm tra phiên bản và phạm vi khi phân trang. |
| `frontend/src/components/categoryIcons.ts` | `CategoryGroupTone`, `CATEGORY_GROUP_TONES` | Giữ ánh xạ biểu tượng và quy tắc màu CSS. |
| `frontend/src/components/documentDisplay.ts` | `DOC_TYPE_OPTIONS` | Giữ nhãn, mã và danh sách loại được phép. |
| `frontend/src/api/client.ts` | `listAdminDrafts` | `AdminPortal.tsx` dùng `listAdminDraftsPage`. Giữ nguyên API phía máy chủ. |

- Đồng bộ mô tả `POST /api/v1/reports/discover` trong mã và OpenAPI. Mặc định 20 ứng viên, tối đa 100. Mỗi lượt báo cáo vẫn chỉ dùng 1–20 nguồn. Không sửa giới hạn hay truy vấn đang chạy.
- Xóa **17 tệp** gồm 4 cặp JS và bản đồ mã cũ, 5 tệp dựng trung gian, 3 tệp bộ nhớ đệm pytest và 1 nhật ký Markdown lỗi đã tổng hợp ở trên. Giữ bản web hiện tại, trang dự phòng, tài nguyên của cả hai và hai nhật ký đạt. Đưa thư mục `qa-local/` vào danh sách loại trừ của Git.
- Cập nhật 12 tệp Markdown gồm README, hướng dẫn người dùng, hướng dẫn LAN Portable, mô tả hệ thống, tài liệu vận hành tìm kiếm bằng hai ngôn ngữ, phương án và báo cáo này. Đã kiểm tra 119 liên kết Markdown nội bộ, trong đó có 62 liên kết tới tiêu đề. Không phát hiện đích thiếu trong tập kiểm tra.
- Đã đối chiếu các đoạn mã sau khi xóa. Nhật ký kiểm thử và bản dựng sau dọn mã được tổng hợp ở đầu báo cáo. Ngày phiên bản trong hai README được đồng bộ với chân trang ở `frontend/src/App.tsx` và bài kiểm tra trong `frontend/src/App.test.tsx`.
