# Nghiệm thu giao diện Hệ thống tra cứu trên Chrome

Ngày 15/12/2026. Máy thử nghiệm chạy tại `http://127.0.0.1:8000/`. Xem [kiểm tra giao diện ngày 28/12](kiem-thu-2026-12-28/kiem-tra-lai/Bao-cao.md). Cả 8 tài khoản đăng nhập được. Mỗi lần chuyển tài khoản đều đăng xuất. Bảng dưới đây chỉ đánh giá các thao tác đã thực hiện.

## Kết quả hiện hành ngày 15/12/2026

Tên hiển thị trên thanh bên và tab Chrome là **Hệ thống tra cứu**. Đã giữ nguyên tên kỹ thuật của thư mục cài đặt, khóa tùy chọn trình duyệt và hợp đồng API.

### Vị trí khung nhập

Đo khoảng cách giữa đáy khung nhập và đáy cột Hỏi đáp ngay sau khi đăng nhập chuyenvien. Trước sửa, quy tắc `margin-block: auto` chia đều khoảng trống trên và dưới khi chưa có lịch sử. Sau sửa, `frontend/src/theme/workspace.css` dòng 93 chỉ đẩy từ phía trên. Khoảng cách 1 px là đường viền.

| Chrome | Trước | Sau |
|---|---:|---:|
| 1920 × 855 | 188 px | 1 px |
| 1366 × 768 | 162 px | 1 px |
| 1024 × 600 | Chưa đo | 1 px |
| 390 × 844 | 165 px | 1 px |
| 360 × 640 | Chưa đo | 1 px |

Tại 1366 × 768 đã gửi “Văn bản nào quy định về giáo dục?”, nhận 28 căn cứ và bấm Câu hỏi mới. Khoảng cách vẫn là 1 px khi đang gửi, sau khi có kết quả và sau khi mở câu hỏi mới.

### Bố cục khác đã sửa và thử lại

- Tại 360 × 640, bộ chọn danh mục Hỏi đáp từng tràn 168 px. Sau sửa chiều rộng hiển thị và nội dung cùng bằng 301 px. Khi mở hết bộ chọn có thể cuộn dọc, nhấn Xong vẫn thấy đáy ô soạn. Nút tải tệp báo cáo từng tràn 22 px, nay rộng 285 trong hàng 287 px.
- Trang Danh mục bị kéo rộng 255 px do tên và mã dài. Sau sửa không thấy tràn ở 360 px. Mở Tùy chọn danh mục Tài liệu thử chưa duyệt thấy hai thao tác Sửa và Xóa nằm trong vùng nhìn. Đã đóng menu, giữ nguyên danh mục.
- Sau khi lưu phân quyền, thông báo từng ở tọa độ dọc 27 px phía sau thanh đầu trang. Sau sửa ở 61 px trên máy tính và 62 px trên màn hình hẹp. Quy tắc bố cục ở `frontend/src/styles.css` dòng 809, 1110, 5564 và 6421.
- Phiếu HT01 có ngày nhập 15/12/2026, trường nhận diện ngày tự động trong hàng đợi lại trống. Đã tách nhãn ngày trong hồ sơ và ngày nhận diện tự động ở `AdminDocumentDetail.tsx` và `DraftReviewPanel.tsx`. Chrome xác nhận nhãn nhận diện tự động. Không sửa ngày lưu hoặc bộ nhận diện.

### Thao tác thực và trạng thái sau khi tải lại

| Phần thử | Bằng chứng | Trạng thái cuối |
|---|---|---|
| Nạp và gửi duyệt | Tiện ích Chrome không chọn được tệp cục bộ. Dùng trình duyệt tích hợp nạp TXT tự tạo, mã băm bắt đầu bằng `745ff01c4546`. Danh sách tăng từ 261 lên 262, 1 trang, 3 đoạn. Curator mở lại trên Chrome và gửi duyệt. | Phiếu `151226/HT01` chuyển sang Chờ thẩm định. |
| Duyệt | Reviewer xem bản PDF chuyển từ TXT. Sau khi ghi nhận kiểm tra, số tác vụ mở từ 1 về 0. Nút duyệt chỉ mở sau khi chọn danh mục thử và nhập ghi chú. Hệ thống báo đã phê duyệt 3 điều/khoản. | Admin lọc đúng số hiệu, thấy Đã phê duyệt và ngày 15/12/2026. |
| Xóa mềm | Chỉ chọn một phiếu HT01. Nút xác nhận bị khóa khi thiếu lý do. Sau khi điền và xác nhận, đã tải lại, lọc thùng rác theo số hiệu. | Phiếu ở thùng rác, có nút Khôi phục văn bản. Giữ tệp gốc, lịch sử và nhật ký. Không xóa vĩnh viễn. |
| Phân quyền | Admin bỏ quyền tra cứu danh mục thử PUBLIC_PDF_TEST của ocr_tester rồi cấp lại. Đã thử lưu ở cả màn hình rộng và hẹp, tải lại thấy 33 → 32 → 33. | Đăng nhập ocr_tester thấy Tất cả danh mục (33). |
| AI cục bộ | Phân công AI, Tổng hợp & Báo cáo, Nâng cao. Lưu số lần gửi tối đa 2 → 1 → 2, tải lại sau mỗi lần. | Trở về 2. Các ô token, thời gian chờ và số yêu cầu đồng thời vẫn trống. Giữ nguyên mô hình. |

Tài khoản audit_vien thấy sự kiện cập nhật giới hạn AI và tài khoản. Bản cuối `index-BTfSiZSf.js`, `index-BJRV-w2p.css` khớp HTML tại cổng 8000. Nhật ký `qa-local/web-4984-19218.md` ghi nhận TypeScript, ESLint, 203/203 Vitest và Vite đạt. Có cảnh báo React act trong kiểm thử chọn tệp. Nhật ký `qa-local/checks-2802-15475.md` có 0 lệnh lỗi, pytest backend đạt 988, bỏ qua 99, 2 cảnh báo. Không có lỗi hoặc cảnh báo console thu được trên tab Chrome cuối lượt. Đã đăng xuất và trả kích thước Chrome.

### Kiểm tra trình khởi động Windows

Đã chạy `scripts/smoke-test-launcher.ps1` với môi trường Python của dự án. Các ca giả lập PostgreSQL sẵn sàng, đang phục hồi, mất kết nối tạm thời, chưa mở cổng và hết thời gian chờ đều đạt. Đã thử mô phỏng từ chối quyền và hủy thao tác. Hai lần khởi động máy chủ thử trên cổng riêng, kiểm tra trạng thái và dừng bình thường đều đạt. Đây là kiểm tra riêng, không khởi động lại máy chủ của người dùng.

## Bằng chứng các lượt kiểm tra trước

| Tài khoản | Kết quả | Thao tác và quan sát |
| --- | --- | --- |
| chuyenvien | PASS | Hỏi “Văn bản nào quy định về cải cách hành chính?” trả 18 căn cứ, 8 văn bản liên quan. Mở “Xem tại đây · Trang 7”, thanh công cụ PDF hiển thị 7/10. Đóng xem trước, mở tìm kiếm, chuyển đủ 3 chế độ so sánh và 3 phạm vi mâu thuẫn. |
| chuyenvien | PASS | Chuyển Tệp máy tính, Kết hợp, Kho hệ thống. Chọn Trích xuất nhanh và lọc riêng danh mục Báo cáo khi câu hỏi trống. Danh sách có 27 văn bản. Đã chạy báo cáo một nguồn và hai nguồn. Thấy nút Dừng và trạng thái ước lượng thời gian. |
| nhanvien_thuong | PASS | Tìm “đào tạo” trả 316 văn bản liên quan trong 847 văn bản được phép. Tìm “giáo dục” trả 258 trong 847. |
| nhanvien_mat | PASS | Có nhóm lọc Độ mật. Cùng hai truy vấn trả lần lượt 316 và 258 văn bản trong 849 văn bản được phép. |
| ocr_tester | PARTIAL | Sau khi đổi phiên, ô tìm kiếm trống. Tự nhập “đào tạo” trả 316 trong 847. Admin thấy ô “Truy cập tất cả danh mục” không chọn nhưng danh sách cấp riêng là 33/33. Chưa đối chứng kết quả tra cứu khi quyền bị thu hẹp. Đợt bổ sung đã kiểm tra lưu và khôi phục quyền. |
| admin | PASS | Hiển thị 8/8 tài khoản. Lọc ocr_tester còn 1/8. Bỏ chọn Báo cáo, xem “Tra cứu · Bỏ Báo cáo (BAO_CAO)”, hủy và mở lại vẫn thấy ô đã chọn. Mở quản lý văn bản, danh mục, 36 quy tắc thứ bậc, 3 mô hình, phân công AI và embedding. |
| curator | PASS | Hàng đợi 50/261. Mở hồ sơ đầu, thấy bản gốc 13 trang cạnh nội dung cần kiểm tra và nút trích xuất lại, gửi duyệt. Đóng đối chiếu, biểu mẫu nạp tệp hiện lại. |
| reviewer | PASS | Mở và đóng đối chiếu PDF 13 trang. Có ghi chú và nút duyệt bị vô hiệu khi chưa đủ điều kiện. Mở hiệu lực (500 quan hệ), thẩm định mâu thuẫn (87), từ điển (435). |
| audit_vien | PASS | Vào Nhật ký kiểm toán, chọn sự kiện thứ hai và đối chiếu tiền tố mã băm với khung chi tiết. Lượt cuối có nhãn Chỉ xem, giao diện báo chuỗi hợp lệ, hiển thị 1–100/6.102. |

Các con số phản ánh giao diện tại thời điểm thử. Không dùng chúng thay cho kiểm toán SQL hoặc xác minh độc lập chuỗi băm.

### Đối chiếu báo cáo

Chọn hai báo cáo kết quả kỳ thi tốt nghiệp THPT Vĩnh Long, hỏi “So sánh tỷ lệ tốt nghiệp THPT tại Vĩnh Long năm 2025 và năm 2026.” Mở hai trích dẫn trong khối Trả lời nhanh. Đoạn nguồn mục 2 trang 1 năm 2025 có “gần 99,6%”, năm 2026 có “98,89%”. Kết quả giữ nguyên dấu hiệu xấp xỉ và không tính chênh lệch tuyệt đối. Đã đối chiếu trên khung trích dẫn, chưa đọc lại hai tệp PDF này bằng công cụ độc lập.

### Lỗi đã sửa và kiểm tra lại

- Lúc đầu 4 bài kiểm thử quản trị lỗi vì phần chi tiết đọc danh sách sự kiện chưa có. Sửa trong `frontend/src/pages/AdminPortal.tsx`. Bộ kiểm thử cuối đạt 201/201.
- Khi đăng xuất từ trang tìm kiếm, tham số truy vấn còn trong URL khiến phiên sau tự tìm lại. Đã dọn tham số khi kết thúc phiên trong `frontend/src/App.tsx` và bổ sung kiểm thử trong `frontend/src/App.search.test.tsx`. Chrome xác nhận có tham số q trước đăng xuất, sau đăng xuất không có, tài khoản kế tiếp mở ô tìm kiếm trống.
- Sửa tiêu đề bảng báo cáo bị đánh số hai lần, bố trí lại hàng đợi khi mở PDF, kiểm tra lại vùng thẩm định tại 1366 × 768. Ở 390 × 844, hỏi đáp chuyển thành hai thẻ và chiều rộng tài liệu bằng chiều rộng hiển thị. Cũng đã kiểm tra ở 1920 × 855, thử thu gọn thanh bên và chuyển cả hai chủ đề.

Trên Chrome, tài khoản chuyên viên không còn câu hỏi mẫu, cụm từ tra cứu nhanh hoặc nút hỏi tiếp sau khi Tổng quan AI hoàn tất. Hỏi về cải cách hành chính trả 18 căn cứ. Tìm “giáo dục” trả 258 văn bản trong 849 văn bản được phép. Đã kiểm tra màn hình báo cáo, khôi phục công tắc AI về trạng thái ban đầu và đăng xuất. Tài khoản quản trị thấy nhãn mật khẩu riêng cho tạo mới và chỉnh sửa. Đã đăng xuất mà không lưu thay đổi tài khoản.

## Rà soát thao tác theo vai trò sau khi rút gọn giao diện

Đợt này kiểm tra trực tiếp trên Chrome ở cổng 8000. Bảng tổng hợp các thao tác trước và sau sửa. Số liệu là giá trị hiển thị tại thời điểm thử. Mỗi lần đăng nhập và tra cứu có thể làm tăng số sự kiện kiểm toán.

| Tài khoản | Thao tác và kết quả quan sát được |
|---|---|
| chuyenvien | Hỏi “Văn bản nào quy định về cải cách hành chính?” nhận 18 căn cứ. Mở tìm kiếm đầy đủ thấy 102 văn bản, trang 1/11. So sánh hai báo cáo THPT Vĩnh Long 2025 và 2026, đổi bộ lọc và kiểu hiển thị. Đổi ba phạm vi rà soát, mở chi tiết từ 10 lượt gần đây. Chuyển ba chế độ nguồn, chọn Trích xuất nhanh và chỉ lọc danh mục Báo cáo, nhận 27 văn bản. |
| admin | Lọc ocr_tester, chọn Sửa, bỏ chọn Tra cứu Báo cáo. Bản xem trước ghi “Tra cứu · Bỏ Báo cáo (BAO_CAO)”. Hủy rồi mở lại thấy vẫn được chọn. Mở Danh mục, Quản lý văn bản, 36 quy tắc thứ bậc, 3 mô hình, phân công và embedding. |
| curator | Mở và đóng đối chiếu hồ sơ Kỳ họp thứ 10, Quốc hội khóa XV. Khung bản gốc hiển thị 13 trang và trình xem nhúng. Mở Quản lý văn bản. |
| reviewer | Mở đối chiếu cùng hồ sơ, chọn xem trang 6. Mở danh sách hiệu lực 500 quan hệ, thẩm định 87 phát hiện và từ điển 435 khái niệm. |
| audit_vien | Chọn sự kiện thứ hai, nút chuyển sang trạng thái được chọn. Chuyển từ 1–100 sang 101–200 trên 6.125 sự kiện. |
| nhanvien_thuong | Tìm “giáo dục” trả 258 văn bản trên phạm vi 847. Mở nhóm 93 điều khoản khớp một phần hoặc theo nghĩa, nút đổi sang Thu gọn. |
| nhanvien_mat | Cùng từ khóa trả 258 văn bản trên phạm vi 849. Giao diện có bộ lọc Độ mật. |
| ocr_tester | Cùng từ khóa trả 258 văn bản trên phạm vi 847. Chỉ ghi nhận số hiển thị, chưa đối chiếu quyền từng danh mục dưới SQL trong đợt này. |

### Sửa lỗi và kiểm tra hồi quy

Các đường dẫn dưới đây tính từ `frontend/src`. Số đo tính theo pixel CSS. Kiểm tra tràn ngang bằng cách so sánh chiều rộng nội dung với vùng hiển thị của chính điều khiển.

| Vị trí | Trước sửa | Sau sửa |
|---|---|---|
| App.tsx 218, 756 và styles.css 576 | Ở 390 px, bấm Thu gọn chỉ đổi nhãn, menu vẫn rộng 256 px. | Nút Đóng menu và Escape đóng được, trả tiêu điểm về nút mở. Chọn mục chuyển trang và đóng menu. Thu gọn và mở rộng trên máy tính hoạt động riêng. |
| pages/EvidenceChat.tsx 625, 1428 | Câu hỏi mới chỉ chọn chữ, vẫn chọn câu cũ và hiện 18 căn cứ. | Xóa nội dung đã gửi, bỏ chọn và đưa con trỏ về ô nhập. Có thể chọn lại trong lịch sử. Thử tiếp khi đã gõ “Báo cáo về giáo dục”, bản nháp vẫn còn. |
| styles.css 1032 | Khung chọn danh mục rộng 441 trong biểu mẫu 319. | Khung còn 317 trong biểu mẫu 319 tại 390 px. Kiểm tra cả 360 px. |
| styles.css 2436 | Nút kết quả phụ làm vùng kết quả tràn 26 ở 390 px. | Nhãn xuống dòng, vùng hiển thị và nội dung cùng rộng 347. Khi mở rộng ở 360 px vẫn không tràn. |
| styles.css 4960 | Hàng lịch sử dành 42 cho mô tả, ngày giờ tràn 23. | Mô tả rộng 274, không tràn. Mở được chi tiết lượt quét. |
| styles.css 3640, 3646 và bộ lọc trong compare-toolbar | Mức tác động làm thanh công cụ tràn 22 tại 390 px. Sau lần sửa đầu, ở 360 px còn tràn 24 do nhóm nút và nhãn sao chép. | Tách nhãn và ô chọn, cho nhóm nút và nhãn dài xuống dòng. |

Biểu tượng loại văn bản trong trình chọn có tâm dọc 683,70 và nhãn Báo cáo có tâm 683,71. So với toàn bộ nút hai dòng sẽ cho sai số giả khoảng 12. Giữ căn giữa theo nhãn.

### Kiểm tra lại trước đợt ghi dữ liệu

- Đã đăng nhập lại cả 8 tài khoản trên bản của lượt thử này. Với chuyenvien, thanh công cụ So sánh tại 360 × 800 có chiều rộng hiển thị và nội dung cùng bằng 315. Đã chọn bộ lọc thay đổi cốt lõi, bấm Gộp dòng và kiểm tra tiếp ở 390 × 844. Không còn tràn ngang ở hai kích thước. Đã mở lại chi tiết lượt quét và biểu mẫu quyền của admin. Nhật ký của audit_vien chuyển sang trang 2 và về trang 1 trên 6.150 sự kiện. Curator và reviewer mở rồi đóng đối chiếu tài liệu 13 trang ở 1366 × 768.
- Ba tài khoản nhanvien_mat, nhanvien_thuong, ocr_tester lặp lại truy vấn “giáo dục”, mở và thu gọn nhóm 93 điều khoản ở 390 px. Phạm vi vẫn lần lượt là 849, 847, 847. Khi kết thúc, không có lỗi hoặc cảnh báo trong nhật ký console thu được của tab thử nghiệm. Đã đăng xuất và khôi phục kích thước Chrome.
- Các thao tác ghi dữ liệu được kiểm tra trong đợt bổ sung ở đầu biên bản.

## Giới hạn

- Trình xem PDF nhúng dùng bản gốc do máy chủ cấp, đúng trang khi có thông tin trang. Đánh dấu từ trong đoạn văn theo dữ liệu có sẵn. Không vẽ đè vùng tô vàng trên PDF khi không có tọa độ gốc.
- Thanh tỷ lệ chỉ áp dụng cho ô bảng chứa phần trăm rõ ràng trong khoảng 0–100. Giữ nguyên số liệu và đơn vị. Các bước OCR và lịch sử sử dụng thông tin máy chủ thực trả về.
- Chưa thử khôi phục phiếu đã xóa mềm, chạy lại OCR, thay đổi hiệu lực, sao chép Markdown vào clipboard, hủy giữa chừng, tải tệp cá nhân trong báo cáo hoặc chạy AI dài. Kiểm tra chuyển chế độ so sánh và mâu thuẫn không bao gồm chạy toàn bộ nghiệp vụ. Chưa đo tải nhiều người dùng hoặc kiểm tra mọi độ phân giải.
- Có phát sinh phiên đăng nhập, truy vấn, lượt báo cáo thử và sự kiện kiểm toán thông qua chức năng bình thường. Đã đăng xuất, trả kích thước Chrome và chủ đề về trạng thái ban đầu.
