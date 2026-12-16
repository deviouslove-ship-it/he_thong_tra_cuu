# Kế hoạch nâng cấp giao diện Hệ thống tra cứu

Ngày lập 15/12/2026. Mẫu đối chiếu là bộ sáu màn hình đã được duyệt. Phạm vi là web trong `frontend`, gồm cả các trang ngoài sáu mẫu. Bản nâng cấp chỉ sửa giao diện. Đợt kiểm tra ghi dữ liệu bổ sung dùng hồ sơ thử và hoàn nguyên quyền, giới hạn AI sau khi xác minh.

## Thứ tự triển khai

1. Thống nhất màu, kiểu chữ, biểu tượng, thanh bên, tiêu đề, thông tin tài khoản, trường nhập, nút, bảng và trạng thái. Giữ lựa chọn giao diện, điều hướng bàn phím, thanh bên thu gọn và màn hình hẹp.
2. Hỏi đáp và báo cáo. Đặt nguồn cạnh nội dung, giữ truy cập bản gốc, cho thấy nguồn đang chọn, số liệu, căn cứ và tiến độ theo dữ liệu thật. Kiểm tra tìm kiếm, so sánh và rà soát mâu thuẫn cùng hệ thống giao diện.
3. Quản trị. Đặt danh sách cạnh hồ sơ, thể hiện thay đổi quyền trước khi lưu. Giữ các quyền chi tiết, danh mục, cấu hình AI, nhật ký, từ điển và thứ bậc theo quyền hiện hữu.
4. Biên tập và thẩm định. Phân biệt bản nháp, trạng thái OCR, nội dung gốc, hàng đợi và thao tác duyệt. Giữ điều kiện nghiệp vụ và chỉ hiển thị bằng chứng mà API cung cấp. Kiểm toán viên xem nhật ký theo quyền.
5. Kiểm thử và đóng gói. Chạy TypeScript, ESLint, Vitest, Vite và kiểm tra dự án. Đóng gói vào thư mục tạm, giữ tài nguyên cũ, đổi index cuối cùng. Nếu cần hoàn tác, phục hồi index từ bản sao của lượt đóng gói tương ứng.

## Nghiệm thu trên Chrome

| Tài khoản thử | Điểm cần kiểm tra |
| --- | --- |
| chuyenvien | Hỏi tiếng Việt có dấu, nguồn, tìm kiếm, so sánh, mâu thuẫn và báo cáo |
| nhanvien_mat | Tra cứu, xem nguồn và bộ lọc trong phạm vi tài khoản |
| nhanvien_thuong | Tra cứu và trạng thái bộ lọc của người dùng thường |
| ocr_tester | So sánh phạm vi cấp riêng trước và sau khi lưu thử, khôi phục danh sách gốc |
| admin | Chọn tài khoản, xem trước, hủy hoặc lưu quyền thử, khôi phục giới hạn AI và xem nhật ký |
| curator | Quản lý văn bản, bản nháp, OCR và xem nguồn |
| reviewer | Hàng đợi, chi tiết nguồn và hiệu lực |
| audit_vien | Nhật ký chỉ đọc và tra cứu |

Mỗi phiên đăng nhập tách biệt bằng đăng xuất. Không ghi mật khẩu, nội dung mật hoặc token vào tài liệu. Khi được phép kiểm tra thao tác ghi, chỉ phê duyệt và xóa mềm hồ sơ tự tạo. Đối chiếu cấu hình trước và sau khi hoàn nguyên. Ghi rõ phạm vi đã kiểm tra, kết quả, giới hạn và các khác biệt so với mẫu. Không đưa tên, số liệu, trích dẫn hoặc trạng thái minh họa vào giao diện thật.

## Trạng thái ngày 15/12/2026

Đã triển khai và đóng gói web trên máy thử nghiệm. Khung soạn nằm ở đáy cả trước và sau câu hỏi đầu tiên. Đã kiểm tra vòng đời phê duyệt và xóa mềm bằng một phiếu giả lập. Xem [biên bản nghiệm thu Chrome](KIEM_THU_GIAO_DIEN_CHROME_20261215.md) để biết các thao tác đã kiểm chứng, giới hạn dữ liệu thử và cách khôi phục.

## Cập nhật ngày 16/12/2026

- **Khử trùng lặp tiêu đề trang**: đưa tiêu đề trên thanh đầu trang (`topbar-page-crumb`) thành thẻ `<h1>` duy nhất cho mọi trang; xóa các hàng tiêu đề lặp lại trong thân trang (Hỏi đáp, Tìm kiếm, Tổng hợp & Báo cáo, So sánh, Rà soát mâu thuẫn, Cổng quản trị) và gỡ bỏ thành phần dư `WorkspaceHeading.tsx`, giữ thanh hành động gọn cho nút **Câu hỏi mới** khi có kết quả đang chọn và bổ sung kiểm thử tự động trong `App.test.tsx`.
- **Rà soát hiển thị PC đa độ phân giải (`1024×768`, `1280×720`, `1366×768`, `1920×1080`)**: mở rộng thanh bên máy tính (`clamp(244px, 17.5vw, 266px)`) để 100% mục điều hướng và tiêu đề **Hệ thống tra cứu** nằm gọn 1 dòng không bị dấu `...`; sửa thanh gửi dính nền đặc (`z-index: 12`) và xếp 1 cột ở `<= 1.120 px` cho **Tổng hợp & Báo cáo**; đưa cột bộ lọc **Tìm kiếm văn bản** xuống dưới ở `<= 1.180 px` để ô tìm và nút **Tìm kiếm** luôn nằm trong vùng nhìn đầu tiên; sửa nhãn nhóm/bộ đếm danh mục (`Đã chọn 0/4`), độ rộng bộ lọc chọn văn bản và căn đáy nút trong lưới biểu mẫu quản trị. Đã nghiệm thu bằng ESLint (`0` cảnh báo), Vite build, Vitest và kiểm tra trực tiếp trên trình duyệt ở cả 4 kích thước màn hình.
