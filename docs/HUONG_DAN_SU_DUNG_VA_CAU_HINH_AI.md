# Hướng dẫn sử dụng và cấu hình AI — Hệ thống tra cứu

**Ngôn ngữ / Language:** Tiếng Việt · [English](en/USER_ADMIN_AND_AI_GUIDE.md)

Cập nhật phần hỏi đáp ngày 28/12/2026, đối chiếu đóng gói ngày 16/12/2026 (phiên bản `1.8.5` — chỉ dùng AI cục bộ/LAN). Tên nút dưới đây thuộc source hiện tại; gói đang chạy có thể là bản khác. Xem [mô tả hệ thống](TAI_LIEU_MO_TA_HE_THONG.md) để hiểu kiến trúc và giới hạn. Chỉ thực hiện các thao tác quản trị, thay model, phục hồi hoặc thay cấu hình khi có quyền và sau khi hiểu ảnh hưởng tới hệ thống.

## Mục lục

1. [Đăng nhập và tra cứu](#1-đăng-nhập-và-tra-cứu)
2. [Nhập, OCR và duyệt nguồn](#2-nhập-ocr-và-duyệt-nguồn) · [Quản lý văn bản](#quản-lý-văn-bản)
3. [Danh mục, tài khoản, phân cấp độ mật và kiểm toán](#3-danh-mục-tài-khoản-phân-cấp-độ-mật-và-kiểm-toán)
4. [Cấu hình mô hình AI nội bộ / LAN](#4-cấu-hình-mô-hình-ai-nội-bộ--lan)
5. [Phân công AI và embedding](#5-phân-công-ai-và-embedding)
6. [Model local cho Portable offline](#6-model-local-cho-portable-offline)
7. [Khởi động, dừng, sao lưu và phục hồi](#7-khởi-động-dừng-sao-lưu-và-phục-hồi)
8. [Xử lý lỗi](#8-xử-lý-lỗi)

## 1. Đăng nhập và tra cứu

**Điều hướng.** Tab trình duyệt và thanh bên hiển thị **Hệ thống tra cứu**. Mỗi trang hiển thị **duy nhất 1 tiêu đề** trên thanh đầu trang (`<h1>`). Các mục hiện theo vai trò của tài khoản và giữ trọn 1 dòng trên màn hình máy tính (`1024×768` đến `1920×1080`). Ở khung máy tính hẹp (`<= 1.180 px` với Tìm kiếm và `<= 1.120 px` với Tổng hợp & Báo cáo), cột phụ tự xếp xuống dưới để không khuất ô nhập hay nút hành động. Trên màn hình di động/hẹp, mở menu điều hướng rồi chọn trang; có thể đóng bằng **Đóng menu** hoặc phím Esc mà vẫn giữ nguyên trạng thái thu gọn thanh bên trên máy tính.

**Soạn câu hỏi · cập nhật 22/12/2026**

- Nhập ở cuối khung **Hỏi đáp**. Ô nhập tự tăng chiều cao khi gõ nhiều dòng. Bấm **Tra cứu** hoặc nhấn **Ctrl + Enter** (**⌘ + Enter** trên macOS). Khi đang chạy, nút chuyển thành **Dừng**.
- Mở **Bộ lọc** để đặt **Loại văn bản**, **Hiệu lực tại ngày** hoặc **Bao gồm văn bản đã hết hiệu lực**. Muốn giới hạn danh mục, chọn **Chọn danh mục**, đánh dấu ít nhất một mục rồi bấm **Xong**. Số cạnh **Bộ lọc** đếm các tiêu chí đã thay đổi. Kiểm tra ngày theo định dạng ngày/tháng/năm dưới ô nhập.
- Bấm lại **Bộ lọc** hoặc nhấn **Esc** để thu gọn. Nếu đang chọn danh mục, lần nhấn **Esc** đầu đóng bộ chọn. Khi gửi câu hỏi, bảng tự thu lại và giữ các lựa chọn. Có thể bật hoặc tắt **Tự động tổng quan AI** ngay trên thanh này.
- Khi khung hẹp, nút gửi chỉ hiện biểu tượng và tùy chọn tổng quan rút gọn thành **AI**. Mở **Bộ lọc** để xem đầy đủ phạm vi. Trên màn hình nhỏ, chuyển giữa hai thẻ **Hỏi đáp** và **Kết quả**. **Câu hỏi mới** bỏ chọn kết quả và xóa phần chữ đã gửi, giữ bản nháp khác và bộ lọc.

1. Mở địa chỉ do người vận hành cung cấp trên trình duyệt, chọn **Đăng nhập**, nhập tài khoản và mật khẩu được cấp. Nếu được yêu cầu, dùng **Đổi mật khẩu** trước khi tiếp tục. Không dùng chung tài khoản.
2. Tại **Hỏi đáp có căn cứ**, nhập câu hỏi cùng số hiệu, khoản và điều nếu biết. Ví dụ, nhập `31/2024/QH15 khoản 3 Điều 138 quy định gì?` để xem đúng khoản. Kiểm tra ngày hiệu lực và cảnh báo trên thẻ. Một đoạn trả lời đúng nội dung vẫn có thể cần xác minh hiệu lực. Mặc định hệ thống loại các văn bản đã **Hết hiệu lực** (`repealed`) hoặc **Bị thay thế** (`replaced`) và ẩn điều khoản đã bãi bỏ trong văn bản hết hiệu lực một phần, đồng thời vẫn giữ văn bản **Tạm ngưng hiệu lực** (gắn nhãn rõ và xếp sau văn bản còn hiệu lực); nếu cần tra cứu cả văn bản đã hết hiệu lực, tích ô **Bao gồm văn bản đã hết hiệu lực**. Màn hình gồm hai khung: khung trái **Hỏi đáp** lưu lịch sử câu hỏi và tự động chạy **Tổng quan AI** song song theo mặc định sau mỗi lượt tra cứu (tô đậm số hiệu, thời hạn, số liệu trọng tâm; hiển thị huy hiệu `Đã đối chiếu X/Y ý`, thẻ dẫn chứng `[số hiệu · Điều]` nhảy trực tiếp sang nguồn tương ứng; có nút **Dừng** khi đang chạy và công tắc **Tự động tổng quan AI** để tắt/bật tùy ý — hệ thống luôn tự động tắt AI nếu tài liệu vượt ngưỡng độ mật AI); khung phải **Kết quả và căn cứ** hiển thị văn bản, Điều/Khoản/Điểm, trích đoạn, hiệu lực kèm bộ lọc **Tất cả / Nguồn AI viện dẫn**. Trên thẻ văn bản, người dùng thường có thể bấm **Đề xuất báo hết hiệu lực** để gửi về hàng đợi thẩm định của `REVIEWER`/`SYS_ADMIN` — thao tác này không tự đổi trạng thái hiệu lực. “Chưa tìm thấy” nghĩa là không tìm thấy căn cứ phù hợp trong phạm vi và kho hiện tại, không chứng minh quy định không tồn tại. Bấm một câu hỏi cũ để xem lại kết quả (không tra cứu lại); kéo thanh giữa để đổi độ rộng (được nhớ cho lần sau); cửa sổ hẹp gộp thành hai tab “Hỏi đáp” và “Kết quả”. Lịch sử chỉ nằm trong phiên làm việc (RAM) và bị xóa khi đăng xuất.
3. Chọn **Xem tất cả kết quả tìm kiếm** để chuyển câu hỏi sang **Tìm kiếm văn bản** hoặc nhập trực tiếp nội dung, số hiệu hay ngày. Chọn **Tìm theo nghĩa (toàn diện)**, **Tìm đủ các từ** hoặc **Tìm chính xác cụm từ**. Ở chế độ theo nghĩa, có thể bật **Mở rộng thêm khái niệm bằng AI (chậm hơn)**. Trong **Bộ lọc tra cứu**, chọn **Danh mục**, **Loại văn bản**, **Độ mật**, **Ban hành từ ngày**, **Ban hành đến ngày**, **Hiệu lực tại ngày**, **Phạm vi thời gian** và **Bao gồm văn bản đã hết hiệu lực** nếu cần. Bấm **Tìm kiếm**. Khi có kết quả, dùng **Trạng thái hiệu lực** và **Trạng thái xác minh** để lọc tiếp. Mỗi lần đổi hai bộ lọc này, danh sách trở về trang đầu. Lượt tìm mới đặt lại cả hai.
4. Với **Tổng quan AI** (tự chạy song song mặc định ở Hỏi đáp hoặc bấm **Diễn giải AI** khi tắt chế độ tự động / ở trang Tìm kiếm), hệ thống tự điều chỉnh văn phong cho văn bản quy phạm, văn bản hành chính/báo cáo hoặc hỗn hợp; cảnh báo *"hiệu lực chưa được xác minh"* chỉ hiển thị cho 11 loại văn bản quy phạm (Hiến pháp, Bộ luật, Luật, Pháp lệnh, Sắc lệnh, Lệnh, Nghị quyết liên tịch, Nghị định, Thông tư, Thông tư liên tịch, Quyết định). Đọc phần thiếu căn cứ, cảnh báo và các thẻ nguồn đối chiếu; dùng **Diễn giải tiếp** nếu có. Các ý được kiểm tự động vẫn cần đối chiếu lại với văn bản gốc trước khi sử dụng.
5. Chọn **Mở văn bản gốc** trên thẻ căn cứ. PDF mở riêng tại trang nguồn; Word/TXT tải đúng tệp gốc. Nếu bị từ chối, không có nghĩa tệp bị xóa: phiên, quyền, trạng thái nguồn hoặc kiểm tra toàn vẹn có thể không đạt.

**Đọc căn cứ.** “Trích đoạn liên quan” chỉ giúp tìm thêm thông tin. Với trích đoạn trực tiếp, kiểm tra chủ thể và phạm vi áp dụng ngay trong câu hoặc điều khoản chứa số liệu. Hiệu lực và mức độ liên quan là hai thông tin riêng. Nếu chưa có xác minh, hãy xem tình trạng hiệu lực trước khi sử dụng.

### Khi có nhiều đoạn cùng số điều, khoản

- Ở màn hình hẹp, bấm **Bộ lọc** cạnh các cách tìm để mở tùy chọn. Mặc định ứng dụng loại văn bản hết hiệu lực. Thu gọn bộ lọc vẫn giữ lựa chọn hiện tại.
- Để tra nguyên cụm có dấu gạch chéo, chọn **Tìm chính xác cụm từ**. Với câu hỏi đầy đủ, dùng **Tìm theo nghĩa**. Kiểm tra nhãn điều, khoản và câu trích trước khi sử dụng.
- Khi nhiều mẫu dùng cùng số khoản, ghi số hiệu, khoản, điều và thêm **trang** kèm số trang PDF. Nếu một trang vẫn có nhiều mục, mở bản gốc để phân biệt biểu mẫu. Mục trong phụ lục không thay cho điều khoản ở phần chính.
- **Diễn giải AI** đối chiếu từng ý với đoạn được dẫn. Nếu ứng dụng ẩn một ý vì thiếu căn cứ, hãy đọc bản gốc. Kiểm tra nội dung tự động không xác nhận hiệu lực văn bản.

### So sánh văn bản

1. Mở tab **So sánh văn bản** trên thanh điều hướng, hoặc bấm nút **So sánh** trên thẻ kết quả ở **Tìm kiếm văn bản**, hoặc bấm **So sánh chi tiết 2 văn bản này** trên một thẻ phát hiện mâu thuẫn.
2. Chọn **So sánh phiên bản**, **So sánh gốc – sửa đổi/bổ sung** hoặc **So sánh 2 văn bản cùng chủ đề**. Trong trình chọn, lọc theo danh mục, loại văn bản hoặc từ khóa. Bật **Bao gồm văn bản đã hết hiệu lực** nếu cần tìm cả trong gợi ý của Vế B. Dùng **Tải thêm** để xem tiếp. Chọn hai phiên bản hoặc hai văn bản phù hợp, đặt **Hiệu lực tại ngày** nếu cần rồi bấm **So sánh**.
3. Dùng bộ lọc **Chỉ xem điểm thay đổi**, **Mức tác động**, chuyển đổi hiển thị **Song song (2 cột)** / **Gộp dòng (Inline)**, bấm **Mở gốc vế A** / **Mở gốc vế B** để mở đúng trang tệp nguồn, hoặc **Sao chép báo cáo đối chiếu (Markdown)**.
4. Khi cần tổng hợp ngắn, bấm **Tóm tắt bằng AI**. Các ý AI sinh ra đều được kiểm tra tiếng Việt đủ dấu và đối chiếu lại với căn cứ; ý nào không đủ đối chiếu được gắn nhãn **Cần thẩm định**, và mọi kết quả đều là gợi ý tham khảo.

### Rà soát mâu thuẫn

1. Mở tab **Rà soát mâu thuẫn** trên thanh điều hướng.
2. Chọn một trong 3 chế độ phạm vi:
   - **Chọn trực tiếp 2–20 văn bản:** duyệt trực tiếp kho văn bản được phép (không cần nhớ số hiệu), lọc theo từ khóa/loại văn bản/danh mục, hoặc bấm **Gợi ý văn bản liên quan** sau khi chọn văn bản đầu tiên.
   - **Tìm nhanh theo chủ đề:** nhập chủ đề cần rà soát để hệ thống gợi ý sẵn nhóm văn bản liên quan và tự động tập trung đối chiếu các điều khoản cùng chủ đề (`topic_query`).
   - **Quét theo 1 danh mục:** hiển thị ngay tổng số văn bản trong danh mục trước khi quét; nếu vượt quá 20 văn bản, bấm **Chọn trực tiếp từ danh mục này** để thu hẹp đúng nhóm cần rà soát.
3. Có thể thu hẹp bằng **Chủ đề trọng tâm**, **Nhóm nội dung** (11 nhóm), **Hiệu lực tại ngày**, hoặc bật ô duy nhất **Bao gồm văn bản đã hết hiệu lực** (đồng bộ cho cả trình duyệt chọn văn bản, gợi ý liên quan và lượt quét mâu thuẫn; bộ lọc *Loại văn bản* tự động ẩn khi không cần thiết hoặc trùng tên danh mục).
4. Tùy chọn **Bổ sung phân tích AI** mặc định tắt để trả kết quả xác định tức thời; khi bật, lượt quét chạy nền theo hàng đợi bằng mô hình AI cục bộ / LAN đã cấu hình và cập nhật tiến độ sau từng cặp có gọi AI. Hệ thống tự lọc các đoạn khuôn mẫu thể thức. Đề xuất sửa đổi ở dạng nháp vẫn phải qua thẩm định.
5. Bấm **Bắt đầu rà soát mâu thuẫn**. Có thể bấm **Hủy lượt quét** khi đang chờ/đang xử lý. Khung **Lượt quét gần đây** hiển thị gọn 5 lượt mới nhất (có cuộn, nút **Thu gọn / Xem tất cả**), ghi rõ *Danh mục / Chủ đề / Văn bản* đã quét, kèm nút **Xóa** từng lượt đã kết thúc và **Dọn lượt lỗi/hủy/hết hạn** hoặc **Xóa lịch sử đã xong** (tự bảo vệ lượt đã gắn đề xuất sửa đổi).
6. Dùng bộ lọc loại phát hiện (**Tất cả**, **Trái ngược tiềm ẩn**, **Chồng chéo**, **Ngoại lệ / chi tiết hóa**, **Đã có quan hệ sửa đổi**). Mỗi thẻ hiển thị khối **Phân tích từ AI** (khi có), đánh dấu màu trực tiếp các đoạn xung đột trên Vế A / Vế B kèm chú giải màu, nút mở tệp gốc, khối **Đánh giá thứ bậc hiệu lực tham khảo** và nút tắt **So sánh chi tiết 2 văn bản này**.

### Tổng hợp & Báo cáo

1. Mở **Tổng hợp & Báo cáo**. Chọn **Kho hệ thống**, **Tệp máy tính** hoặc **Kết hợp**. Một lượt dùng từ 1 đến 20 nguồn, tính cả tệp tạm.
2. Trong **Kho hệ thống**, bấm **Tìm nguồn phù hợp**. Có hai cách tìm.

   - Để trống câu hỏi và chọn ít nhất một danh mục, loại văn bản, **Ban hành từ ngày** hoặc **Ban hành đến ngày**. Chỉ đặt **Hiệu lực tại ngày** hay bật **Bao gồm văn bản đã hết hiệu lực** chưa đủ để tìm khi ô yêu cầu trống.
   - Nhập từ 2 ký tự để tìm bằng câu hỏi. Nêu chỉ tiêu, địa phương và kỳ số liệu. Nếu tên viết tắt trùng nhiều đơn vị, hãy dùng tên đầy đủ. Ngày ban hành có thể khác kỳ báo cáo.

3. Kiểm tra các ô đã tích. Giao diện yêu cầu tối đa 100 kết quả tìm nguồn. Nếu số tài liệu vượt chỗ còn lại hoặc chưa đủ căn cứ để tự chọn, hãy thu hẹp bộ lọc hoặc chọn tay. Ví dụ, khi lọc được 27 báo cáo, chỉ chọn những báo cáo cần cho phép tính.
4. Với **Tệp máy tính** hoặc **Kết hợp**, có thể thêm PDF, DOCX, DOC, TXT, XLSX hoặc CSV. Giới hạn là 25 MiB mỗi tệp và 64 MiB cho cả yêu cầu tải lên, kể cả phần đóng gói. Tệp tạm nằm trong RAM theo tài khoản, thời hạn mặc định 60 phút. Đăng xuất sẽ xóa tệp tạm và lịch sử báo cáo của tài khoản trên tiến trình phục vụ. Lưu kết quả cần giữ trước khi đăng xuất.
5. Nhập yêu cầu từ 3 đến 1.500 ký tự để chạy báo cáo. Chọn **Trích xuất nhanh** để xử lý không dùng AI hoặc **AI cục bộ** để có thêm tùy chọn **Đề xuất phương án (AI tham khảo)**. Kiểm tra số nguồn và thời gian dự kiến, bấm **Bắt đầu tổng hợp**. Có thể bấm **Dừng** trong khi chạy. Thời gian thực tế phụ thuộc máy và nguồn.
6. Đọc **Trả lời nhanh**, đối chiếu công thức, phạm vi, kỳ và đơn vị. Thiếu một kỳ hoặc gặp số xấp xỉ có thể khiến hệ thống chưa kết luận được mức chênh lệch. **Khớp nội dung nguồn** là kết quả kiểm tra tự động. Bấm trích dẫn để xem đoạn nguồn. Với nguồn hệ thống có liên kết, chọn **Mở PDF gốc** hoặc **Tải tệp gốc**. Với tệp tạm, đối chiếu bản trên máy. Dùng **Sao chép báo cáo** để lấy Markdown.

### Đọc riêng một trang PDF trong Hỏi đáp

Sau khi tra cứu và chọn một lượt có văn bản nguồn, nhập “Cho tôi nội dung text trang 17 của văn bản này”, hoặc nêu rõ tên/số hiệu văn bản. Nếu có nhiều văn bản, chọn đúng tài liệu được hỏi. “Trang 17” là trang thứ 17 trong PDF; nếu hỏi “trang in 17”, giao diện yêu cầu xác nhận số trang PDF tương ứng.

Hệ thống trả nguyên chữ đã trích xuất/duyệt của đúng trang khi có, không cần gọi model. Khi thiếu chữ hoặc khi yêu cầu “Đọc lại từ ảnh trang 17 của văn bản này”, chỉ ảnh trang được chọn được gửi tới OCR AI cục bộ. Khung kết quả ghi rõ **AI đọc từ ảnh — chưa đối chiếu thủ công**, giữ cảnh báo và phần không đọc rõ. Dùng **Sao chép nội dung trang**, **Mở trang gốc** để đối chiếu hoặc **Hủy đọc trang** khi đang chờ; **Dừng**, xóa dữ liệu tạm và đăng xuất cũng hủy tác vụ đang theo dõi. Kết quả AI có TTL một giờ, không sửa bản nguồn, không tự tạo vector và không trở thành trích dẫn đã xác minh. Thao tác chỉnh kho phải đi qua đề xuất quản trị và quy trình duyệt riêng.

## 2. Nhập, OCR và duyệt nguồn

Các mục hiện theo quyền CURATOR/REVIEWER được cấp.

1. Vào Admin Portal → **Tài liệu & Duyệt nguồn**. Trong **Nhập văn bản nguồn** chọn tệp PDF, DOC, DOCX hoặc TXT; nhập tiêu đề, loại văn bản (31 loại chuẩn Việt Nam phủ cả nhóm quy phạm và hành chính/Đảng như Hiến pháp, Lệnh, Nghị quyết liên tịch, Công điện, Kết luận, Quy định, Quy chế, Chương trình, Đề án, Kế hoạch, Báo cáo, Tờ trình, Thông báo, Hướng dẫn, Biên bản — tự gợi ý từ tên tệp), số hiệu và đường dẫn chính thức HTTPS nếu có. Với nhiều tệp, kiểm từng thông tin trước khi tạo các nháp; hệ thống xử lý lần lượt, cho phép dừng và thử lại các tệp chưa thành công. Nếu kết quả không rõ sau mất kết nối, kiểm hàng đợi trước khi gửi lại.
2. Chọn **Tạo bản nháp**, rồi **Mở PDF & rà soát** để xem nội dung và tác vụ. Sửa/kiểm metadata, bản gốc, trang và cảnh báo. Nếu cần, bấm **Trích xuất lại PDF gốc** khi có quyền và OCR đã được cấu hình; không tự coi chữ OCR là đúng.
3. Với PDF scan, reviewer mở từng trang trong màn hình rà soát, so chữ OCR và các cảnh báo với ảnh trang rồi xác nhận. Không xác nhận trang không đọc được hoặc sai; cấu hình OCR và trích xuất lại, hoặc từ chối nháp theo tình huống. Chữ OCR đã duyệt vẫn cần đối chiếu ảnh khi dùng.
4. Biên tập viên chọn **Gửi duyệt**. Reviewer khác mở danh sách bản nháp đang chờ (hiển thị bộ đếm số bản đang xem trên tổng số, dùng nút **Tải thêm bản nháp** nếu có trên 50 bản chờ duyệt), mở chi tiết nháp, xử lý từng tác vụ hoặc bấm **Xác nhận xử lý tất cả tác vụ mở** (xác nhận 2 bước, có cảnh báo nếu còn trang OCR rỗng), chọn danh mục áp dụng và nhập ghi chú thẩm định (dòng ngày hiệu lực được ẩn với văn bản hành chính không yêu cầu kiểm tra hiệu lực). Bấm **Phê duyệt & Phát hành** khi đủ điều kiện, hoặc **Từ chối**. Trùng byte bị chặn; cảnh báo nội dung trùng cần được xem xét.
5. Vào **Hiệu lực văn bản** để rà soát đề xuất hiệu lực, quan hệ, nhãn và hàng đợi **Đề xuất báo hết hiệu lực từ người dùng** khi có quyền (`REVIEWER` trong danh mục được giao). Tại đây có ô tìm/lọc văn bản nhanh để chọn trực tiếp văn bản cần đánh dấu **Hết hiệu lực** (`repealed`), **Bị thay thế** (`replaced`) hoặc **Tạm ngưng hiệu lực** (`suspended`, hỗ trợ để trống ngày kết thúc — hiệu lực mở vô thời hạn) hoặc duyệt/từ chối báo cáo hết hiệu lực của người dùng. Một đề xuất chưa được xác minh không phải kết luận về hiệu lực pháp lý.
6. Vào **Thẩm định mâu thuẫn** (trên giao diện Quản trị chỉ hiển thị cho vai trò **Thẩm định nguồn** (`REVIEWER`); backend hiện dùng `require_document_reviewer` cho phép `CURATOR` hoặc `REVIEWER`) để thẩm định các phát hiện do hệ thống gợi ý: lọc theo trạng thái (*Chờ rà soát*, *Đã xác nhận*, *Đã bỏ qua*, *Đã tạo đề xuất sửa đổi (nháp)*), nhập **Ghi chú thẩm định**, rồi bấm **Xác nhận** hoặc **Bỏ qua**. Khi xác nhận, có thể đánh dấu **Tạo đề xuất sửa đổi (bản nháp)** (chọn loại tác động, vế nguồn tác động, ngày hiệu lực tùy chọn); bản ghi sinh ra luôn ở trạng thái **draft** và phải qua `REVIEWER` phê duyệt tại tab **Hiệu lực** trước khi làm thay đổi trạng thái văn bản.
7. Vào **Từ điển khái niệm** (`REVIEWER`) để đề xuất cặp chữ viết tắt / từ đồng nghĩa pháp lý và duyệt/từ chối các mục đang **Chờ duyệt** (có thể nạp danh sách mẫu ban đầu bằng `scripts/seed_legal_abbreviations.py`); người đề xuất không thể tự duyệt mục do mình tạo.
8. Với **SYS_ADMIN**, vào **Thứ bậc văn bản** để xem 36 quy tắc chuẩn Việt Nam (hiển thị kèm icon & thanh màu theo nhóm loại văn bản, có ô lọc nhanh theo tên/loại/cơ quan), thêm mới hoặc **Sửa** quy tắc thứ bậc hiệu lực theo loại văn bản (chia 5 nhóm `<optgroup>`) và mẫu regex cơ quan ban hành (`authority_rank` nhỏ hơn có thẩm quyền cao hơn), áp dụng cho cả VBQPPL lẫn văn bản nội bộ cơ quan.

### Quản lý văn bản

1. Mở **Admin Portal → Quản lý văn bản**. Tìm theo số hiệu hoặc trích yếu, hoặc lọc theo loại,
   cơ quan ban hành, ngày, trạng thái xử lý, hiệu lực và trạng thái tra cứu. Bấm **Áp dụng bộ lọc**.
2. Chọn **Chi tiết** để xem metadata, danh mục và các phiên bản. Nếu có quyền đọc, mở tệp
   gốc, chuyển trang OCR, xem Điều/Khoản/Điểm và số mục đã có embedding trong chỉ mục
   đang dùng. Mở **Lịch sử xử lý** để xem thao tác gần đây.
3. CURATOR có quyền dùng **Sửa thông tin** (rồi **Lưu thông tin**), **Sửa chữ OCR** của trang scan (rồi **Lưu sửa OCR**), **Đọc lại trang này bằng OCR AI** (chỉ đọc từng trang PDF bằng model Ollama vision cục bộ, hiện khác biệt để đối chiếu trước khi bấm **Áp dụng đề xuất vào bản nháp**, luôn giữ nguyên bản đã duyệt và vẫn cần REVIEWER khác xác nhận trước khi phát hành) hoặc **Xử lý lại từ tệp gốc** (rồi **Xác nhận xử lý lại**). Xử lý lại chạy bộ trích xuất/OCR đã cấu hình và đưa kết quả về nháp. Khi đã duyệt
   hoặc từ chối, thao tác tạo phiên bản nháp mới. Có thể **Thêm phiên bản từ tệp mới** để đính một PDF, Word hoặc TXT mới vào cùng văn bản, rồi chọn **Tạo phiên bản nháp**. Xác minh thông tin của tệp trước khi
   gửi duyệt.
4. Trong hồ sơ văn bản chọn **Gửi duyệt**, hoặc chọn nhiều bản nháp trong danh sách rồi **Gửi duyệt các bản đã chọn** (xác nhận bằng **Xác nhận gửi duyệt**). Kiểm tra kết quả từng bản. REVIEWER khác mở phiên bản đang chờ, chọn **Mở PDF và thẩm định**, xem tệp nguồn, xử lý tác vụ và xác nhận lại từng
   trang OCR có chỉnh sửa. Ghi lý do rồi chọn **Phê duyệt phiên bản** hoặc **Từ chối phiên bản**. Các danh mục đã gán được
   giữ lại. Reviewer cần quyền duyệt trên tất cả danh mục đã gán. Nếu có thông báo phiên
   bản thay đổi, tải lại chi tiết rồi tiếp tục. Bản đã duyệt trước đó tiếp tục được tra cứu
   trong khi bản sửa chờ duyệt, nếu văn bản đang hoạt động và người dùng có quyền.
5. SYS_ADMIN chọn một hoặc nhiều văn bản để **Tạm ngừng**, **Mở lại tra cứu**,
   **Xóa mềm** hoặc **Khôi phục văn bản**. Kiểm danh sách đã chọn, nhập lý do và xác
   nhận. Dùng bộ lọc **Đã xóa** để khôi phục văn bản xóa mềm. Văn bản từng bị tạm ngừng
   cần **Mở lại tra cứu** riêng. Bản đang chờ duyệt vẫn phải qua thẩm định trước khi phát hành.
6. Trong màn hình **Chi tiết văn bản**, `REVIEWER` (có quyền duyệt trên danh mục) và `SYS_ADMIN` có thể đánh dấu trực tiếp **Đánh dấu hết hiệu lực toàn bộ** (chọn *Hết hiệu lực* / *Bị thay thế*, ngày áp dụng và căn cứ) để văn bản tự động tách khỏi tìm kiếm/hỏi đáp/so sánh/mâu thuẫn mặc định, hoặc bấm **Thu hồi trạng thái hết hiệu lực** khi cần khôi phục hiệu lực.

Nếu bản sửa làm thay đổi căn cứ của quan hệ cấp Điều/Khoản/Điểm, rà soát lại ở mục
**Hiệu lực**. Khi hệ thống chưa ghép được đích theo đường dẫn pháp lý, quan hệ cần được
xác định đúng nút đích qua API rà soát trước khi phê duyệt. Giao diện hiện chưa có bộ chọn
nút đích. Quyền xem nội dung được cấp riêng cho từng phạm vi, kể cả với tài khoản quản trị.

**Đề xuất hiệu lực cấp Điều/Khoản.** Hệ thống chỉ *đề xuất*; người có quyền xác nhận hiệu lực quyết định.
- Mục có ghi "kể từ ngày D" riêng (ví dụ "Thay thế khoản 2 Điều 4 … kể từ ngày 01/01/2027") dùng đúng ngày D đó; không có thì mới dùng ngày hiệu lực của cả văn bản. Mục ghi nhiều ngày khác nhau để trống ngày, người duyệt phải nhập.
- "Điều 5 và Điều 6 thay thế Điều 3 và Điều 4" được tách thành một đề xuất cho mỗi Điều đích (nguồn giữ nguyên là nhóm "Điều 5 và Điều 6").
- "Thay thế một phần / một số điều của văn bản X" mà không nêu Điều cụ thể tạo đề xuất *thay thế* có đích để trống: không thể duyệt cho đến khi chọn nút đích (hệ thống trả lỗi `RELATION_TARGET_REQUIRED`).
- "Sửa đổi khoản 2 Điều 4 của văn bản X" hoặc "Bãi bỏ Điều 3 của văn bản X" được gắn đúng nút đích. Sau khi duyệt, Điều bị bãi bỏ (`repealed`) không xuất hiện trong kết quả mặc định (chỉ hiện lại khi người dùng tích **Bao gồm văn bản đã hết hiệu lực**); khoản được sửa hiện **đã sửa đổi**; văn bản **Tạm ngưng hiệu lực** vẫn hiện mặc định kèm nhãn cảnh báo rõ và xếp sau văn bản còn hiệu lực.

**Đối chiếu ngày.** Trong hàng đợi duyệt, **Nhận diện tự động** là kết quả đọc từ nội dung. Trong chi tiết văn bản, **Hồ sơ** là ngày đã lưu. Khi máy chưa nhận diện được hoặc hai ngày khác nhau, đối chiếu bản gốc trước khi duyệt. Xử lý các tác vụ mở, chọn danh mục áp dụng và ghi chú thẩm định. Sau khi duyệt, tìm theo số hiệu trong **Quản lý văn bản** để kiểm tra trạng thái.

**Xóa mềm.** Chọn đúng hồ sơ, kiểm tra số mục đã chọn, bấm **Xóa mềm**, nhập lý do rồi xác nhận. Lọc **Trạng thái tra cứu** theo **Đã đưa vào thùng rác** để tìm lại. Tài khoản đủ quyền có thể chọn **Khôi phục văn bản**. Tệp gốc và lịch sử vẫn được giữ.

## 3. Danh mục, tài khoản, phân cấp độ mật và kiểm toán

**Trước khi lưu.** Kiểm tra tên tài khoản và danh sách thay đổi phía trên **Lưu tài khoản**. Chọn **Hủy chỉnh sửa** để bỏ thay đổi hoặc lưu rồi mở lại tài khoản để đối chiếu. Khi tắt **Truy cập tất cả danh mục**, danh sách cấp riêng vẫn có thể bao gồm toàn bộ danh mục hiện có. Kiểm toán viên không kiêm `SYS_ADMIN` mở trực tiếp **Nhật ký kiểm toán** trên thanh bên.

- **Danh mục**: Quản trị hệ thống tạo/sửa/xóa mềm danh mục (mã, tên). Danh sách danh mục được phân theo **5 nhóm màu & bộ 38 icon Lucide đồng bộ toàn app** (*Văn bản Quy phạm Pháp luật*, *Điều hành & Văn bản hợp nhất*, *Văn bản Hành chính & Giao dịch*, *Quy chế, Kế hoạch & Văn bản Đảng / Nội bộ*, *Khác, Thử nghiệm & Tùy biến*); nút **Sửa** và **Xóa** hiện khi di chuột hoặc dùng Tab. Trên thiết bị cảm ứng hoặc màn hình hẹp, mở menu `⋯` của từng thẻ. Tên dài tự xuống dòng trên màn hình hẹp. Danh sách có ô tìm nhanh không dấu, nút **Thu gọn tất cả / Mở rộng tất cả** và 2 công tắc mặc định tắt (**Ẩn danh mục trống**, **Ưu tiên danh mục có văn bản**). Có thể đồng bộ đủ 31 danh mục chuẩn Việt Nam bằng `scripts/sync_vietnam_categories.py`. Xóa mềm danh mục ảnh hưởng quyền xác nhận hiệu lực và các ngoại lệ liên quan.
- **Tài khoản & Phân quyền**: tạo hoặc sửa tài khoản, vai trò (**Người tra cứu**, **Biên tập nguồn**, **Thẩm định nguồn**, **Quản trị hệ thống**, **Kiểm toán**), trạng thái và **Mức độ mật được phép truy cập** (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`, kèm ngày hết hạn nếu có). Vai trò quản trị không tự cấp quyền đọc nội dung văn bản. Tài khoản mới/đặt lại có thể phải đổi mật khẩu; khi hạ bậc mật của tài khoản, phiên đăng nhập và bộ nhớ kết quả cũ bị thu hồi ngay.
- **Phạm vi tra cứu & quyền theo danh mục**: trên form **Tài khoản & Phân quyền**, các ô **Danh mục được tra cứu** và **Danh mục được xác nhận hiệu lực (người duyệt)** dùng bộ chọn phân **5 nhóm màu + icon** có lọc nhanh tiếng Việt không dấu, chọn/bỏ chọn cả nhóm 1 chạm và thanh cuộn gọn — tài khoản thường mặc định không bật **Truy cập tất cả danh mục** (`all_categories = false`) và chỉ tra cứu danh mục được gán (kết hợp `mức độ mật tài liệu <= mức độ mật tài khoản`). Khi quản trị viên bật **Truy cập tất cả danh mục** (`all_categories = true`), view `authorized_categories` tự động mở rộng quyền đọc trên mọi danh mục đạt ngưỡng độ mật (trừ văn bản bật cờ **Giới hạn ngoại lệ** `explicit_acl_only` chỉ cho phép tài khoản có trong danh sách ngoại lệ `document_acl`). Ô **Danh mục được xác nhận hiệu lực (người duyệt)** chỉ hiển thị khi tài khoản mang vai trò **Thẩm định nguồn** (`REVIEWER`) (tự động chọn sẵn các danh mục đang hoạt động khi gán vai trò mới); người tạo nháp không thể tự phê duyệt bản do chính mình gửi duyệt.
- **Mô hình AI & Kiểm toán** → **Nhật ký Kiểm toán**: người có quyền (`AUDITOR` hoặc `SYS_ADMIN`) xem hoạt động quản trị, tra cứu/mở bản gốc tài liệu mật, từ chối xuất bản gốc hoặc đổi độ mật và kiểm tra chuỗi băm SHA-256; nhật ký tự làm mới khi mở tab hoặc bấm **Làm mới nhật ký**. Không đưa mật khẩu hay token vào ghi chú hoặc trao đổi thông thường.

## 4. Cấu hình mô hình AI nội bộ / LAN

Hệ thống chỉ vận hành ở chế độ `LOCAL` (cục bộ hoặc mạng nội bộ LAN tin cậy); tính năng AI API ngoài và biểu mẫu nhập API key đã được loại bỏ.

Điều kiện: dịch vụ model đã chạy và model có sẵn; backend phải truy cập được địa chỉ đó. Với máy chủ LAN, endpoint phải có đường dẫn `/v1` và nằm trong danh sách được phép `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. Nếu máy chủ AI nội bộ yêu cầu Bearer token, đặt biến môi trường `EVIDENCE_LOCAL_AI_TOKEN` ở máy chủ backend. Endpoint `localhost`/`127.0.0.1` được hiểu từ **máy chủ backend**, không phải máy trạm.

1. Đăng nhập SYS_ADMIN, mở **Mô hình AI & Kiểm toán** → **1. Mô hình AI** → **Thêm mô hình AI** (biểu mẫu **Cấu hình mô hình AI nội bộ**).
2. Nhập **Tên hồ sơ**; chọn **Runtime** (**Ollama** / `ollama_local`, **vLLM** / `vllm_local`, **llama.cpp** / `llama_cpp_local` hoặc **Khác (cục bộ /v1)** / `openai_compatible`); nhập **Địa chỉ máy chủ** theo endpoint thực tế và **Model ID** đúng tên dịch vụ cung cấp. Giá trị tự điền là gợi ý, cần đối chiếu cổng và đường dẫn `/v1`.
3. Mở **Nâng cao** nếu cần chọn vai trò/khả năng, phiên bản, giới hạn hoặc số chiều; model embedding và OCR có vai trò riêng. Không tùy ý thay tham số nếu chưa biết ảnh hưởng.
4. Bấm **Kiểm tra kết nối** để thử mà chưa lưu, rồi **Kiểm tra & Lưu**. Đọc kết quả từng bước; lựa chọn **Vẫn lưu (chưa dùng được)** chỉ giữ cấu hình khi kiểm tra thất bại, không làm model sẵn sàng. Sau khi sửa dịch vụ, dùng **Kiểm tra** trên thẻ hồ sơ.
5. Vào **2. Phân công AI**, chọn model cho chức năng muốn dùng và bấm **Kiểm tra & Áp dụng**. Có thể xem **Nâng cao** để cấu hình hồ sơ dự phòng cục bộ và giới hạn gọi trong chính sách giai đoạn. Kiểm tra kết quả trước khi dùng thật.

LAN Portable đi kèm Ollama sử dụng cổng riêng và launcher có thể đồng bộ endpoint hồ sơ local với cổng gói. Nếu dự định dùng máy model LAN khác, kiểm tra chính sách `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` và hành vi launcher của phiên bản đó trước.

## 5. Phân công AI và embedding

Để chỉnh giới hạn mà vẫn giữ mô hình, vào **2. Phân công AI**, tìm đúng tác vụ rồi mở **Nâng cao**. Ghi lại bốn trường, chỉnh giới hạn cần thiết và chọn **Lưu giới hạn**. Các ô tùy chọn để trống dùng mặc định máy chủ. Tải lại trang, mở đúng tác vụ và kiểm tra giá trị đã lưu. Nếu chỉ thử tạm thời, khôi phục các giá trị ban đầu.

| Việc cần đổi | Thao tác | Ảnh hưởng vector |
|---|---|---|
| Model cho **Diễn giải AI** / **Tổng hợp & Báo cáo** / **OCR AI** | Trong **2. Phân công AI**, chọn dòng Diễn giải AI (`summarize`), Tổng hợp & Báo cáo (`report` — hỗ trợ timeout tới **120 giây** theo `0031`, mặc định **4.096 token** và cho phép nâng tới **8.192 token** trong mục **Nâng cao**, luôn vượt trần `max_tokens` nhỏ của hồ sơ Q&A; nếu chưa gán model riêng mà `summarize` đã sẵn sàng, giao diện hiện huy hiệu **Dùng chung Diễn giải AI** và vẫn áp dụng giới hạn riêng của `report`) hoặc `ocr` (chỉ nhận hồ sơ `ollama_local` hỗ trợ vision trên loopback, tối đa 300 giây), kiểm tra và áp dụng | Không tự tạo lại vector/index. |
| Model tìm theo nghĩa | Tạo hồ sơ vai trò embedding; mở **Embedding (tìm theo nghĩa)** | Preflight và xác nhận tác vụ tạo/bổ sung vector, kiểm chỉ mục mới rồi chuyển; giữ chỉ mục cũ trong thời gian xây dựng và sau khi chuyển. |

Để đổi embedding: tại **Chọn / đổi model embedding**, chọn hồ sơ, quy mô lô và chỉ chọn **Tạo chỉ mục mới từ đầu** khi thực sự cần; bấm **Kiểm tra kết nối**. Xem số chiều, số nút cần tạo, ước tính và các kiểm tra. Nếu đạt, xác nhận tạo tác vụ. Theo dõi tiến độ, lỗi và dùng tạm dừng/tiếp tục/thử lại/hủy theo trạng thái. Worker phải bật; nếu thất bại, chỉ mục đang phục vụ được giữ. Các nút duyệt mới có thể cần **Kiểm tra và bổ sung vector còn thiếu**. Không xóa thủ công chỉ mục cũ để “sửa” lỗi.

**Bật OCR AI có chủ đích.** Worker mặc định tắt. Sau khi kiểm tra hồ sơ Ollama vision và phân công chức năng `ocr`, người vận hành đặt `EVIDENCE_OCR_AI_ENABLED=true` trong cấu hình máy chủ rồi khởi động lại. Với Portable, bỏ dấu `#` ở dòng tương ứng trong `config/evidence.env`. Khi tắt, chữ trang đã duyệt và Tesseract vẫn dùng được; yêu cầu đọc ảnh mới trả lỗi `OCR_AI_DISABLED`, không bị treo trong hàng đợi. Đổi cấu hình/model hoặc phiên bản prompt khiến đề xuất cũ không còn hợp lệ để áp dụng; tạo yêu cầu mới. Không cần tạo lại embedding khi chỉ đổi model sinh chữ/OCR.

## 6. Model local cho Portable offline

Trước khi chuyển, kiểm `MANIFEST.json` của **gói thực tế**: gói LAN theo source đặt Ollama tại `runtime/ollama` và kho model tại `models/ollama`; launcher đặt `OLLAMA_MODELS` trỏ đến kho này và kiểm model có trong manifest phát hành. Không phải mọi gói Portable đều bao gồm Ollama hay cùng cấu trúc.

1. Trên một máy có Internet và được phép, chuẩn bị đúng model, phiên bản và runtime tương thích trong kho Ollama; kiểm tên model và giấy phép. Chuyển bằng thiết bị lưu trữ được phép. Model Ollama gồm manifest và các blob nội dung; chỉ chép một tệp GGUF hoặc một thư mục tên model không đủ để Ollama nhận diện.
2. Trên máy offline, sao lưu gói/kho model, dừng bằng **Stop-Server.bat**. Chuyển đủ manifest và blob tương ứng vào kho `models/ollama` của gói, giữ cấu trúc thư mục và không ghi đè blob/manifest đang dùng nếu chưa kiểm tra. Không chép database, secrets hoặc dữ liệu máy nguồn kèm model.
3. Khởi động lại, xác nhận dịch vụ của gói nhận diện đúng Model ID, sau đó thêm hồ sơ theo mục 4 và **Kiểm tra kết nối**. Nếu model là embedding, tiếp tục preflight và xác nhận tác vụ riêng ở mục 5; model diễn giải chỉ cần phân công chức năng.

**Giới hạn:** source launcher xác minh các model được liệt kê trong manifest phát hành; model được thêm thủ công không tự trở thành một thành phần được manifest/checksum phát hành chứng thực. Quy trình chép thêm model sau phát hành chưa có bằng chứng kiểm thử riêng trong tài liệu dự án. Nếu yêu cầu xác minh toàn vẹn phát hành hoặc model không được nhận, dùng quy trình phát hành do người vận hành quản lý và kiểm chứng lại gói; không tự sửa checksum để che lỗi. Việc thêm model không đòi hỏi tạo lại vector trừ khi chọn model đó cho embedding.

## 7. Khởi động, dừng, IIS HTTPS, sao lưu và phục hồi

Áp dụng cho gói **All-in-One Clean Portable** (`scripts/build-clean-portable.ps1`) và các gói LAN dùng bộ launcher `deploy/lan-portable/`; bản `deploy/portable/` tối giản dùng `start.cmd`/`stop.cmd` và có cách khởi tạo riêng. Không nhầm source launcher với một gói đã đóng đủ runtime.

1. Giải nén đầy đủ gói LAN vào thư mục ngắn không dấu trên Windows 64-bit, kiểm `MANIFEST.json` và tài liệu kèm gói. Bấm **Khoi_Dong_He_Thong.bat** (hoặc **Start-Server.bat**) và chờ kiểm tra sẵn sàng; bộ khởi động tự tạo/xác thực chứng chỉ HTTPS bắt buộc và in địa chỉ `https://<IP máy chủ>:8800/`. Với gói **Clean Portable** (không có thư mục `seed\`), lần chạy đầu tự khởi tạo DB sạch qua `bootstrap_clean_portable.py` (31 migration, 31 danh mục chuẩn Việt Nam, 4 tài khoản khởi tạo buộc đổi mật khẩu ở lần đầu, 3 hồ sơ Ollama cục bộ và chỉ mục HNSW `1024` chiều). Không đóng cưỡng bức hoặc chép đè dữ liệu khi DB đang chạy.
2. **Chạy nền 24/7 & IIS HTTPS cổng 443 (tùy chọn cho Windows Server):** chạy `Cai_Dat_Chay_Tu_Dong.bat` (hoặc `Chay_Nen_He_Thong.bat`) để đăng ký tác vụ chạy nền `EvidenceRAG_Server`. Để truy cập bằng tên miền nội bộ qua **HTTPS chuẩn cổng 443 (SNI)** mặc định `https://tonghop.p11.bca` (tự chuyển hướng `301` từ HTTP cổng 80 sang HTTPS và chạy song song không xung đột với các IIS site khác), chạy `Tu_Dong_Cau_Hinh_IIS_DNS.bat` (Run as Administrator). Script tự tạo IIS Root CA (`secrets\tls\evidence-iis-ca.crt`), chứng chỉ SAN theo tên miền + IP, gắn IIS Site `EvidenceRAG_System` / AppPool `EvidenceRAG_Pool` và ghi log tại `logs\iis-setup.log`.
3. **Tin cậy chứng chỉ HTTPS trên máy trạm LAN:** mở địa chỉ `https://tonghop.p11.bca` (nếu dùng IIS) hoặc `https://<IP máy chủ>:8800/` (nếu truy cập trực tiếp) và đăng nhập. Để trình duyệt trên máy trạm không hiện cảnh báo "Không bảo mật", cài một lần chứng chỉ CA công khai vào **Trusted Root Certification Authorities**: dùng `secrets\tls\evidence-iis-ca.crt` khi vào qua IIS HTTPS `443`, hoặc `secrets\tls\evidence-local-ca.crt` khi vào trực tiếp cổng `8800` (hoặc chạy `tools\Trust-LAN-CA.bat` với quyền Administrator / đẩy 1 lần qua Group Policy GPO cho toàn bộ máy trạm — script tự cài cả 2 CA nếu có). Nếu truy cập trực tiếp cổng `8800` bị chặn tường lửa, chạy `tools\Allow-LAN-Firewall.bat` (Run as Administrator). DB (`55433`) và Ollama (`21434`) chỉ nghe loopback; web LAN **bắt buộc HTTPS (TLS 1.2+)** và từ chối HTTP không mã hóa (`426 HTTPS_REQUIRED`).
4. Khi cần dừng, chạy **Dung_He_Thong.bat** (hoặc **Stop-Server.bat**) và chờ hoàn tất. `tools\Status.bat` (hoặc `Kiem_Tra_Trang_Thai.bat`) xem trạng thái; `tools\Verify-Package.bat` đối chiếu checksum của bản phát hành.
5. Chạy **Backup-Data.bat** (hoặc **Sao_Luu_Du_Lieu.bat**) để tạo bản sao nhất quán DB và kho tệp, hoặc chỉ định thư mục đích theo README gói. Kiểm kết quả, bảo vệ và lưu bản sao ở vị trí khác. Bản sao chứa dữ liệu và phân quyền, cần kiểm soát quyền truy cập.
6. Để khôi phục, dùng **Restore-Data.bat** (hoặc **Khoi_Phuc_Du_Lieu.bat**) với thư mục backup theo README gói. Đọc nội dung và kiểm toàn vẹn; thao tác yêu cầu nhập `KHOI PHUC`, tự tạo bản sao trước phục hồi và giữ dữ liệu cũ theo mô tả launcher. Xác nhận chỉ khi đã chọn đúng bản sao và hiểu sẽ thay dữ liệu đang dùng. Kiểm lại tài khoản, quyền, tài liệu và tìm kiếm sau phục hồi.

## 8. Xử lý lỗi

| Hiện tượng | Cách kiểm tra |
|---|---|
| Không đăng nhập | Kiểm tài khoản, trạng thái khóa, mật khẩu và yêu cầu đổi mật khẩu; liên hệ quản trị viên. |
| Không thấy căn cứ | Kiểm quyền danh mục, nguồn đã duyệt, bộ lọc, cách tìm và ngày hiệu lực; không tự cấp quyền chỉ để có kết quả. |
| Bản gốc không mở | Kiểm phiên và ACL, tình trạng phiên bản, nguồn và hash; đối chiếu log server với người vận hành. |
| PDF bị từ chối `PDF_ACTIVE_CONTENT_FORBIDDEN` | Tệp PDF chứa thành phần thực thi/chủ động (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData` hoặc `/OpenAction`/`/AA` nguy hiểm). Hãy xuất lại bản PDF tĩnh an toàn (không sửa thủ công vào kho đã lưu) rồi nạp lại. |
| Trình duyệt báo cảnh báo chứng chỉ hoặc lỗi `HTTPS_REQUIRED` | Dùng đúng giao thức `https://` (hệ thống không hỗ trợ HTTP trong LAN; với IIS cổng `80` sẽ tự chuyển hướng `301` sang `https://`). Trên máy trạm, cài `secrets\tls\evidence-iis-ca.crt` (khi truy cập qua IIS HTTPS `443` `https://tonghop.p11.bca`) hoặc `secrets\tls\evidence-local-ca.crt` (khi truy cập trực tiếp cổng `8800`), hoặc chạy `tools\Trust-LAN-CA.bat` / đẩy qua GPO (không chia sẻ khóa riêng trong `secrets\`). Nếu dùng chứng chỉ cơ quan, kiểm `EVIDENCE_TLS_CERTFILE` và `EVIDENCE_TLS_KEYFILE` trong `config\evidence.env`; xem `logs\iis-setup.log` nếu lỗi cấu hình IIS. |
| Scan không có chữ / không duyệt được | Kiểm Tesseract và dữ liệu ngôn ngữ của gói, tác vụ và xác nhận OCR từng trang. |
| AI kết nối lỗi / `MODEL_NOT_FOUND` | Kiểm dịch vụ, địa chỉ nhìn từ backend, Model ID, adapter, cổng, `EVIDENCE_LOCAL_AI_TOKEN` và danh sách model; chạy lại **Kiểm tra kết nối**. |
| `AI_LOCAL_ENDPOINT_DENIED` / `AI_ENDPOINT_INVALID` | Đảm bảo endpoint kết thúc bằng `/v1`, dùng loopback hoặc IP LAN đã khai báo trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` (hệ thống không cho phép AI Internet ngoài). |
| Không tìm theo nghĩa | Xem tab **Embedding**: model, chỉ mục đang hoạt động, worker, vector thiếu và lỗi preflight. Tìm từ khóa có thể vẫn hoạt động. |
| Lỗi `AUDIT_UNAVAILABLE` (HTTP 503) | Hệ thống từ chối trả dữ liệu `>= Mật` (fail-closed) khi không thể ghi bền nhật ký kiểm toán xuống DB; kiểm tra kết nối PostgreSQL và log `AuditBatchWriter`. |
| Kết quả chậm / timeout / quá tải | Thu hẹp truy vấn và bộ lọc, thử lại (frontend tự thử lại có giới hạn theo `Retry-After`); kiểm tài nguyên máy chủ, DB và model. Lần đầu model local có thể phải nạp vào RAM. |
| Tổng hợp & Báo cáo rơi về tổng hợp xác định / AI quá thời gian | Khi AI quá thời gian 2 lượt liên tiếp, cầu chì tự ngắt để vẫn trả báo cáo đầy đủ căn cứ thay vì treo. Kiểm tra mục **2. Phân công AI → Tổng hợp & Báo cáo → Nâng cao** (cho phép nâng timeout tới `120 s` và `max_output_tokens` tới `8.192`); trên máy chỉ dùng CPU với model nhỏ, cân nhắc tắt tùy chọn ép `json_mode` trên hồ sơ model nếu chế độ sinh JSON bị chậm. |
| Không vào được LAN | Kiểm `tools/Status.bat`, IP/cổng in lúc chạy, mạng Private/Domain và firewall. Không mở cổng PostgreSQL/Ollama ra LAN. |
| Gói báo thiếu tệp hoặc cổng bận | Xem `logs/launcher.log`, chạy Verify-Package; kiểm cấu hình cổng trong `config/evidence.env` và tài liệu gói. Chỉ thay cấu hình khi được phép, sau đó dừng/khởi động lại. |
