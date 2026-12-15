# Phương án nâng cấp truy vấn và kiểm chứng căn cứ

**Hệ thống tra cứu · 14/12/2026 · Tài liệu thiết kế và nghiệm thu**

Tài liệu này ghi nhận đợt ngày 14/12/2026. Xem [nghiệm thu giao diện ngày 15/12/2026](KIEM_THU_GIAO_DIEN_CHROME_20261215.md) để đối chiếu bản web sau đó.

## Mục tiêu

Mỗi câu trả lời phải xác định được điều người dùng hỏi, phạm vi tài liệu có thể sử dụng và phần nội dung chứng minh từng kết luận. Tách điểm tìm kiếm khỏi kết luận một đoạn có trả lời được câu hỏi hay không. Áp dụng cho kho hệ thống, tệp tạm và nguồn kết hợp. Giữ PostgreSQL, định dạng trích dẫn, phân quyền, cơ chế xác nhận hiệu lực và chế độ AI cục bộ hiện hành.

Tài liệu này quy định mục tiêu thiết kế và tiêu chí nghiệm thu. Xem [kết quả kiểm thử ngày 14/12/2026](KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md) để biết phạm vi đã thực hiện, kết quả theo từng câu và các phần còn thiếu. Bộ 15 câu hồi quy trên Chrome, ma trận sinh theo mẫu và tập 300 câu độc lập là ba bộ khác nhau.

## Ba thay đổi chính

### 1. Hiểu câu hỏi

Chuẩn hóa kế hoạch truy vấn (QueryPlan) một lần từ câu gốc có dấu. Giữ nguyên câu gốc và vị trí từ để hiển thị. Chỉ chuẩn hóa nội bộ khi so khớp. Dùng cùng quy ước giữa Hỏi đáp, Tìm kiếm, Tổng hợp và cả khi AI tắt.

| Nhóm thông tin | Cách sử dụng |
|---|---|
| Loại văn bản, số hiệu, điều, khoản, điểm | Phân biệt đối tượng cần tra cứu với văn bản chỉ được nhắc đến. Giữ đầy đủ số hiệu, không nhận phần đuôi làm một mã mới. |
| Thời gian | Phân biệt năm trong số hiệu, ngày ban hành, hiệu lực tại ngày và kỳ dữ liệu. Khoảng liên tục bao gồm các kỳ ở giữa. Hai mốc rời không tự sinh năm trung gian. |
| Chủ thể, địa phương | Sinh biến thể và chữ viết tắt từ metadata được phép. Không suy đoán khi chữ viết tắt trùng nhiều chủ thể. |
| Phép toán, chỉ tiêu, đơn vị | Phân biệt tra giá trị, đếm, chênh lệch, biến động tương đối, cực trị và xu hướng. Tách từ để hỏi khỏi nhãn chỉ tiêu. |
| Giới hạn bắt buộc | Không tự nới phạm vi người dùng đã chọn. Nhận diện mâu thuẫn và báo rõ phần chưa đủ. |

Ví dụ, “từ năm 2024 đến năm 2026” cần ba năm. “Năm 2024 và năm 2026” chỉ yêu cầu hai. “Chênh nhau bao nhiêu điểm phần trăm” yêu cầu hiệu hai tỷ lệ. Tên địa phương, tên chỉ tiêu, số hiệu cụ thể và đáp án chỉ xuất hiện trong dữ liệu kiểm thử.

### 2. Tìm và lựa chọn nguồn

1. Lọc bằng SQL trong phạm vi được phép. Giữ ngày ban hành riêng với kỳ trong báo cáo. Chỉ lấy văn bản và nút có nguồn hợp lệ.
2. Phân nhóm ứng viên theo đối tượng và kỳ. Kết hợp tìm chính xác, metadata, từ khóa và kênh ngữ nghĩa sẵn có. Một văn bản không cần nhắc tất cả chủ thể trong câu hỏi.
3. Kiểm tra các đoạn, dòng bảng và tiêu đề liên quan trong từng nhóm theo lô. Không dùng hai trích đoạn đầu hoặc năm và tên cơ quan làm bằng chứng duy nhất của một chỉ tiêu.
4. Tự chọn khi có căn cứ phù hợp. Giữ ứng viên chưa có đủ bằng chứng để người dùng đối chiếu. Nguồn sai năm không được tự chọn dù không còn ứng viên. Nếu không có câu hỏi thì giữ luồng lọc thuần.
5. Lặp lại kiểm tra khi người dùng chọn tay. Kiểm tra độ phủ chủ thể và kỳ trước khi tính. Chỉ báo phần đã chứng minh nếu thiếu đối tượng hoặc thiếu kỳ.

### 3. Xác nhận căn cứ trước khi trả lời

Kiểm tra trên từng đoạn trước khi gom thành vai trò của văn bản. Xếp hạng điểm tương đồng chỉ phục vụ tìm kiếm. Muốn kết luận trực tiếp, đoạn phải thuộc đúng văn bản đích, đúng chủ thể, nội dung và khía cạnh cần hỏi. Khi hỏi số ngày nghỉ, đoạn chỉ quy định tiền lương làm thêm không đủ để kết luận. Với câu mới nhất, xác định phù hợp chủ đề trước khi xếp theo ngày ban hành.

Giữ phân biệt trả lời trực tiếp, một phần, chỉ liên quan, thiếu căn cứ và mâu thuẫn. Không dùng nguồn chỉ liên quan làm kết luận trong câu trả lời, diễn giải AI hay tệp xuất. Nêu phần thiếu thay vì đếm thông báo từ chối như một ý sai. Tình trạng hiệu lực pháp lý đã xác minh chỉ đến từ xác nhận của người có thẩm quyền.

## Kiểm chứng số liệu và vận hành

- Mỗi dữ kiện phải có chỉ tiêu, đối tượng, kỳ, đơn vị, phạm vi, giá trị, mức xấp xỉ và vị trí nguồn. Chỉ tính trên cùng đại lượng, đúng kỳ và cấp tổng hợp. Không trừ cứng số gần đúng, cộng trùng toàn quốc với địa phương, lẫn số đăng ký với số thực dự thi hay lấy quy mô thay tốc độ tăng trưởng.
- Tách câu trả lời được xác minh khỏi diễn giải. Phép tính do backend thực hiện, liên kết từng toán hạng tới dữ kiện gốc. AI chỉ được sử dụng theo chính sách hiện hành. Khi mô hình không khả dụng hoặc vượt ngưỡng mật, giữ kết quả xác định được phép.
- Giữ RLS, quyền danh mục, độ mật, kiểm toán và kiểm tra nguồn tại thời điểm đọc. Trích dẫn nguyên văn từ document_nodes.text_original. Không mở rộng quyền hay thay đổi dữ liệu đã phê duyệt.
- Ưu tiên truy vấn theo lô, giới hạn công việc, xử lý hủy và chờ có thời hạn. Tránh đọc lại toàn bộ PDF. Không dùng chung bộ nhớ đệm giữa các phạm vi quyền. Kiểm tra tải dài, thao tác Dừng, bộ nhớ và phục hồi riêng. Tốc độ CPU thuần không tự động là lỗi.

## Thứ tự thực hiện

| Thứ tự | Công việc | Điều kiện kiểm tra |
|---|---|---|
| 1 | Lưu 15 ca hồi quy và các ca đối chứng | Có câu tiếng Việt có dấu, kết quả mong đợi và lý do |
| 2 | Ràng buộc số hiệu và căn cứ trực tiếp | Không thay văn bản đích, không trả lời sai khía cạnh |
| 3 | Dùng chung kế hoạch truy vấn | Phân biệt đúng loại, kỳ dữ liệu, ngày và phép toán |
| 4 | Bổ sung nguồn và kiểm tra độ phủ | Không bỏ sót một địa phương vì một nguồn khác xếp cao |
| 5 | Kiểm chứng phép tính và đầu ra | Từ chối đúng khi sai nguồn, có kết quả khi đủ dữ kiện |
| 6 | Đồng bộ API, giao diện và diễn giải | Không tự chọn sai kỳ, không đưa bằng chứng yếu vào kết luận |
| 7 | Kiểm tra vận hành và hiệu năng | Không treo, không làm mất dữ liệu, kiểm tra hủy và tải |
| 8 | Đóng gói và kiểm thử lại | Kiểm tra phiên bản đang chạy, Chrome, API, SQL và PDF |

## Nghiệm thu độc lập

| Nhóm | Số câu mục tiêu |
|---|---:|
| Số hiệu, loại và điều khoản | 40 |
| Câu hỏi pháp lý tự nhiên | 50 |
| Hiệu lực, năm và văn bản mới nhất | 30 |
| Báo cáo và số liệu đơn lẻ | 40 |
| So sánh nhiều địa phương | 30 |
| Xu hướng, cực trị và tổng hợp | 30 |
| Câu dài, nhiều ý và viết tắt | 30 |
| Thiếu dữ liệu hoặc sai nguồn, sai kỳ | 30 |
| Diễn đạt đồng nghĩa | 20 |
| **Tổng** | **300** |

Chốt trước đáp án chuẩn, ID nguồn, đoạn hoặc trang, đơn vị, phép tính và các trường hợp phải từ chối. Tách tập kiểm tra độc lập khỏi tập phát triển. Chạy biến thể có dấu và dữ liệu ngoài mẫu. Báo cáo riêng kiểm thử hàm, kiểm thử PostgreSQL, trình duyệt và mô hình. Không quy đổi số bài kiểm thử tự động thành số câu đã nghiệm thu trên kho thật.

Mục tiêu trên tập đã đối chứng là ít nhất 95% câu hiểu đúng và 95% câu chọn đúng, đủ nguồn. Trích dẫn, định danh văn bản đích, trang PDF có định vị và phép tính đủ dữ liệu phải đúng 100%. Không kết luận thiếu bằng chứng. Đo cả tỷ lệ trả lời đúng trên câu có đáp án và tỷ lệ từ chối đúng trên câu thiếu dữ liệu. Không chấp nhận việc từ chối mọi câu để đạt chỉ số an toàn.

## Phát hành và khôi phục

Đóng gói sau khi kiểm tra kiểu, mã, kiến trúc, migration, OpenAPI, kiểm thử backend và frontend. Giữ lại gói trước đó. Lưu kết quả tạm trước khi chuyển phiên. Xác nhận PID mới, trạng thái máy chủ và tên gói JS thực tế. Khi có lỗi, khôi phục riêng bản phát hành trước đó và không ghi đè kho văn bản. Tài liệu này mô tả kế hoạch, kết quả phải được báo cáo riêng theo bằng chứng thực tế.
