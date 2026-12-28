# Kiểm tra lại 100 câu, xếp hạng trên CPU và giao diện

**28/12/2026 · Dữ liệu thử công khai · Ứng dụng phiên bản hiển thị 1.8.5**

Hai câu hỏi 19 và 22 đã đưa đúng căn cứ lên đầu. Câu 52 cần chọn thêm trang vì cùng một số khoản xuất hiện ở sáu mục phụ lục. Ba câu diễn giải 10, 41 và 69 đều có nội dung được đối chiếu với nguồn. Khi giữ nguyên tập ứng viên, bước xếp hạng lại trên CPU nhanh hơn 22,25% ở câu 19 và 31,42% ở câu 22. Tìm kiếm và hỏi đáp thông thường chậm hơn trong lần đo này.

[Đối chiếu từng câu](100-cau-hoi.csv) · [Nội dung và thời gian AI](Doi-chieu-AI.csv) · [Kiểm tra giao diện](Giao-dien.csv) · [Mốc trước sửa](../100-cau-hoi/Bao-cao-kiem-thu.md)

## Phạm vi và cách đọc số liệu

Dùng bản sao kho thử với 720 văn bản mà tài khoản tra cứu được phép đọc. Bộ câu hỏi và mẫu nguồn trùng với lần trước. Mã SHA-256 của tệp câu hỏi là `96c2d4aa44b8dab6755d690b161ef895af48b792434a907f3288729c3068f17d`. Có 33 câu tự nhiên, 22 câu theo điều khoản, 18 trích cụm, 11 không dấu, 11 từ khóa và 5 đối chứng âm.

- Hỏi đáp dùng nguyên câu qua phiên ẩn danh và nhận sự kiện trả lời, trích dẫn. Tìm kiếm và diễn giải dùng cụm tra cứu tương ứng đã lưu. Hai cột đầu vào nằm trong tệp 100 câu. Các lượt gọi nghiệp vụ tự động qua API và kiểm tra trình duyệt được ghi riêng.
- Chạy Qwen 3.5 4B cục bộ, Qwen3-Embedding 0.6B cho tìm theo nghĩa và Qwen3-Reranker 0.6B cho phép đo riêng. Rerank tắt mặc định. Các lượt tìm theo cụm không buộc gọi embedding hoặc rerank. Mặc định loại văn bản hết hiệu lực được giữ nguyên. Cả 100 phản hồi tìm kiếm và 100 lượt tìm phục vụ diễn giải đều có `include_expired=false`.
- Đúng văn bản được tính theo số hiệu, đúng đoạn theo mã nút nguồn. Với 5 đối chứng âm, đạt nghĩa là không trả nguồn. Một số câu mở có nhiều đoạn phù hợp. Độ trùng mẫu và tỷ lệ hiển thị không đo được đầy đủ độ đúng về nội dung hay pháp lý.

## Kết quả truy xuất

| Chỉ số | Trước | Sau |
|---|---:|---:|
| Tìm đúng số hiệu hoặc trả rỗng đúng | 100/100 | 100/100 |
| Tìm thấy đoạn mẫu trên trang đầu hoặc trả rỗng đúng | 97/100 | 97/100 |
| Hỏi đáp dẫn đúng số hiệu hoặc trả rỗng đúng | 100/100 | 100/100 |
| Hỏi đáp dẫn đúng đoạn mẫu hoặc trả rỗng đúng | 98/100 | 98/100 |
| Căn cứ đầu tiên trùng đoạn mẫu | 73/95 | 76/95 |
| Trả lời trực tiếp | 92/95 | 94/95 |
| Chỉ trả căn cứ liên quan | 3/95 | 1/95 |
| Không có kết quả trên đối chứng âm | 5/5 | 5/5 |

**Những chỗ còn lệch mẫu.** Tìm kiếm chưa đưa đúng đoạn mẫu lên trang đầu ở câu 15, 16, 72. Hỏi đáp chưa dẫn đúng mã đoạn mẫu ở câu 72, 74. Các trường hợp này vẫn có đúng số hiệu. Không cộng chúng vào số lần trùng đoạn. Trong 95 câu có nguồn, 19 câu chưa đặt đúng đoạn mẫu ở vị trí đầu tiên.

**Kiểm tra nguyên văn.** Đối chiếu 324 trích dẫn tìm kiếm, 626 trích dẫn hỏi đáp và 154 trích dẫn diễn giải trên 719 nút khác nhau. Cả 1.104 lượt trùng nguyên văn với nguồn đã duyệt, trong phạm vi được phép, có xác minh xuất xứ. Đây là kiểm tra với văn bản lưu trong kho, không đánh giá lại chất lượng bản scan.

## Sáu câu cần xử lý và hai phát hiện bổ sung

| Câu | Trước | Kết quả sau sửa |
|---|---|---|
| Hỏi đáp 19 | Đoạn mẫu xếp thứ ba, chỉ có kết quả liên quan | Khoản 2 Điều 4 của 27/2001/QH10 đứng đầu. Phản hồi nêu lấy phòng ngừa là chính. |
| Hỏi đáp 22 | Đoạn mẫu xếp thứ ba, phía trên có bảng và đoạn dài | Điểm c khoản 2 Điều 20 của 81/2006/QH11 đứng đầu. Phản hồi dẫn đúng đoạn nói về người mất khả năng lao động. |
| Hỏi đáp 52 | Hiển thị một số mục trùng nhãn, chưa nói rõ vì sao | Với 37/2025/TT-BCA, chỉ thấy 6 mục ở phụ lục tại trang 13, 14, 15, 17, 19. App yêu cầu bổ sung thông tin. Thêm trang 14 trả đúng mục trực chỉ huy. Trang 13 có hai mục nên tiếp tục yêu cầu phân biệt. Trang 98 không có kết quả. Không suy ra điều khoản ở phần chính từ mẫu phụ lục. |
| Diễn giải 10 | Bị chặn, 13,773 giây | 10,653 giây, 1 ý. Giữ điều kiện và cụm “khoản 26 và khoản 27 Điều 79” trong nội dung đấu giá quyền sử dụng đất. |
| Diễn giải 41 | Sao chép nguyên văn hoặc suy diễn hiệu lực, 46,706 giây | 23,811 giây, 3 ý tách theo nguồn. Giữ số hiệu, lĩnh vực và hành động được nêu, không tự xác nhận hiệu lực hiện tại. |
| Diễn giải 69 | Nhầm mô tả xử lý hành chính với khẳng định chế tài, 12,439 giây | 3,347 giây, 1 ý về xử lý trên môi trường điện tử. Không tự thêm mức phạt. |
| Hỏi đáp 44 | Lẫn số khoản của phần trích văn bản sửa đổi | Nhận biết khối trích dẫn qua các khoản cùng cấp. Khoản 4 Điều 1 của 77/2019/TT-BCA đứng đầu. Nếu dấu trích dẫn không khép kín, giữ các khả năng để đối chiếu. |
| Diễn giải 94 | Phản hồi đầu không có ý đạt, trước đây phải mở tiếp | Sau khi tách tên loại văn bản khỏi chủ đề, lượt kiểm tra lại có 1 ý, 2 lần gọi, 70,736 giây. Phần tóm tắt rút gọn danh sách cơ quan. Cần mở nguồn khi xác định chính xác phạm vi đối tượng. |

Các thay đổi dựa vào cấu trúc câu, vị trí từ trong nguồn, nhãn loại văn bản đang có, cấp điều khoản và số trang. Không sử dụng số thứ tự bài thử, số hiệu cụ thể hoặc từ điển riêng cho kho này trong mã ứng dụng.

## Diễn giải và độ trễ

Lượt chạy đủ bộ cho **94/95** phản hồi đầu có diễn giải, còn câu 94 bị chặn. Sau sửa, chạy lại các câu 10, 25, 41, 59, 69, 94 chịu ảnh hưởng hoặc cần xác nhận. Kết quả ghép theo lần cuối của từng câu là **95/95**, gồm 123 ý đạt kiểm tra tự động qua 104 lần gọi. Không gọi mô hình trên 5 đối chứng âm. Lần trước có 91/95 phản hồi đầu và 125 ý đạt. Số ý giảm dù số câu có diễn giải tăng. Có 13 câu còn nhóm nguồn chưa mở hết. Chỉ tính phản hồi đầu, gồm lần tự thử lại của app.

| Thời gian tính bằng giây | Trung vị trước | Trung vị sau | P95 trước | P95 sau |
|---|---:|---:|---:|---:|
| Tìm kiếm, 100 lượt | 0,102 | 0,134 | 0,386 | 0,627 |
| Hỏi đáp, 100 lượt | 0,726 | 0,794 | 2,330 | 3,460 |
| Diễn giải, 95 lượt đủ bộ | 9,337 | 8,289 | 56,160 | 51,927 |
| Diễn giải, tính các lần kiểm tra lại | 9,337 | 8,306 | 56,160 | 51,927 |

Một phần các lượt truy xuất, chạy mô hình và kiểm thử phần mềm diễn ra đồng thời trên CPU. Các số trên phản ánh lần chạy thực tế. Chưa thể kết luận tốc độ chung được cải thiện. P95 lấy mẫu thứ 95 trên 100, hoặc thứ 91 trên 95 sau khi sắp tăng dần.

## Tách riêng tác động của rerank

Thử hai cách tạo đầu vào trên cùng máy, cùng mô hình, 40 ứng viên mỗi câu, mỗi nhóm 10. Kiểm tra mã nút và hàm băm nội dung của 80 ứng viên theo đúng thứ tự cho kết quả giống nhau ở hai lượt. Bản trước lấy tối đa 600 ký tự đầu đoạn. Bản sau lấy tối đa 280 ký tự quanh cụm vị trí khớp dày nhất. Nếu không có vị trí, dùng đầu đoạn. Chỉ rút ngắn đầu vào mô hình, giữ nguyên phần người dùng có thể mở để kiểm tra.

| Câu | Trước, giây | Sau, giây | Giảm | Hạng đoạn mẫu sau rerank ở hai lượt |
|---|---:|---:|---:|---|
| 19 | 16,728 | 13,005 | 22,25% | 1 → 1 |
| 22 | 29,436 | 20,188 | 31,42% | 1 → 1 |

Khi dán câu hỏi đầy đủ ở chế độ tự động, câu 19 trước đây có 108 ứng viên nhưng không có văn bản được hiển thị. Sau sửa, hiển thị 6 văn bản. Lần đo riêng trên bản cũ mất 47,954 giây cho rerank, lần mới mất 19,727 giây. Hai lượt này khác cách chọn 40 ứng viên nên không dùng để tính tỷ lệ tăng tốc trong bảng. Không bật rerank mặc định vì độ trễ vẫn lớn. Phép đo đối chứng chỉ gồm hai câu, mỗi cấu hình một lần.

## Giao diện, tài liệu và chất lượng mã

- Kiểm tra Edge trên Windows với 9 kích thước CSS từ 800 × 600 đến 2560 × 1440. Gồm 13 trạng thái của tra cứu, hỏi đáp, PDF, so sánh, mâu thuẫn, báo cáo, quản trị và 3 lượt riêng với bộ lọc hẹp. Trong 120 lượt sau sửa, bộ đo không phát hiện chữ tràn khung hoặc nút chồng nhau trong vùng nhìn thấy. Kiểm tra mở và đóng bộ lọc bằng Enter, vòng chỉ báo tiêu điểm 3 px và chế độ giảm chuyển động. Các phép đo tự động không bao quát mọi dữ liệu, trình duyệt hoặc mức thu phóng.
- Đã cho phép ngắt dòng phạm vi và tên danh mục, đưa bộ lọc hẹp lên trước kết quả, tách nút gửi báo cáo khỏi vùng cuộn và căn lại PDF khi đổi chiều rộng. Trình đọc PDF có thể trở về trang trích dẫn sau khi đổi kích thước. Kiểm tra báo cáo với ba tệp Word cũ trong chế độ trích xuất nhanh.
- Ảnh kiểm tra gồm [PDF 1024](PDF-1024.png), [PDF 1366](PDF-1366.png), [tìm kiếm 1920](Tim-kiem-1920.png), [bộ lọc 1024](Bo-loc-1024.png), [báo cáo 1366](Bao-cao-1366.png).
- Loại hàm trung gian chỉ còn được gọi từ bài thử và CSS không còn phần tử sử dụng. Cập nhật hướng dẫn Việt–Anh, bỏ ba kế hoạch đã được thay thế và giữ biên bản lịch sử. Xóa gói web cũ, bộ nhớ đệm và tệp tạm đã xác định. Sửa 722 liên kết phụ thuộc giao diện trỏ sai thư mục, không đổi phiên bản thư viện.
- Bảy kiểm tra bắt buộc đều đạt. Lượt backend với PostgreSQL riêng có 1.151 bài đạt, 2 bỏ qua. Sau điều chỉnh diễn giải cuối, chạy lại bộ mặc định có 1.053 bài đạt, 100 bỏ qua và nhóm PostgreSQL liên quan có 75 bài đạt. Các lượt có bài trùng, không cộng tổng. Còn cảnh báo API cũ của Starlette. Giao diện có 203 bài đạt trong 33 tệp, TypeScript, ESLint và đóng gói đều đạt. Vite cảnh báo kích thước gói JavaScript.
- Bản web đang phục vụ trên cổng 8000 trả HTTP 200. Đã dừng các máy chủ thử, bỏ ba cơ sở dữ liệu tạm, khóa thử và tệp sao lưu. Không thay đổi dữ liệu đầu vào hoặc trạng thái hiệu lực trên kho ứng dụng.
