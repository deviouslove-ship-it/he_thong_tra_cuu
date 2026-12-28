# Tìm kiếm, hỏi đáp và xếp hạng lại trên CPU

**28/12/2026 · Dữ liệu công khai dùng để thử nghiệm · Chế độ LOCAL**

[100 câu và kết quả trước, sau](100-cau.csv) · [Nội dung diễn giải](Dien-giai-AI.csv) · [Chi tiết xếp hạng lại](Rerank-CPU.csv) · [Báo cáo đợt trước](../kiem-tra-lai/Bao-cao.md)

**Đã tìm thấy đủ năm đoạn bị bỏ sót.** Tìm kiếm và hỏi đáp đều đạt 100/100 theo tiêu chí có đoạn tham chiếu hoặc trả rỗng đúng. Có 95 câu có nguồn, 5 câu đối chứng. Không có cơ sở kết luận mọi diễn giải đều chính xác về nghiệp vụ chỉ từ điểm khớp này.

## Kết quả theo đoạn tham chiếu

| Tiêu chí | Trước | Sau |
|---|---:|---:|
| Tìm có số hiệu mẫu hoặc trả rỗng đúng, trên 100 câu | 100 | 100 |
| Tìm có đoạn mẫu trên trang đầu hoặc trả rỗng đúng, trên 100 câu | 97 | 100 |
| Hỏi đáp dẫn số hiệu mẫu hoặc trả rỗng đúng, trên 100 câu | 100 | 100 |
| Hỏi đáp có đoạn mẫu trong chứng cứ hoặc trả rỗng đúng, trên 100 câu | 98 | 100 |
| Đoạn mẫu đứng đầu danh sách chứng cứ, trên 95 câu có nguồn | 76 | 77 |

| Câu | Chức năng | Nguồn đối chiếu | Vị trí trước | Vị trí sau |
|---:|---|---|---:|---:|
| 15 | Tìm kiếm | 32/2023/TT-BCA · Khoản 2 Điều 14, tr. 10 | không thấy | 3 |
| 16 | Tìm kiếm | 53/2010/QH12 · Khoản 2 Điều 94, tr. 45 | không thấy | 6 |
| 72 | Tìm kiếm | 32/2007/PL-UBTVQH11 · Khoản 5 Điều 9, tr. 3 | không thấy | 2 |
| 72 | Hỏi đáp | 32/2007/PL-UBTVQH11 · Khoản 5 Điều 9, tr. 3 | không thấy | 1 |
| 74 | Hỏi đáp | 109/2009/NĐ-CP · Khoản 2 Điều 5, tr. 2 | không thấy | 2 |

Vị trí tìm kiếm đếm lần lượt các trích đoạn theo thứ tự các văn bản trên trang đầu. Trang hiển thị tối đa 10 văn bản và 3 đoạn cho mỗi văn bản. Vị trí hỏi đáp đếm theo danh sách chứng cứ trả về. “Không thấy” chỉ có nghĩa là đoạn mẫu vắng trong phạm vi đang chấm. Trước sửa, ứng dụng đã tìm đúng số hiệu ở cả năm ca.

- Câu 15 có nhiều đoạn trong cùng một điều chiếm các vị trí đầu. Câu 16 có hơn 100 kết quả trong cùng văn bản. Với các đoạn khớp chính xác đồng điểm, ứng dụng giữ đoạn đầu và ưu tiên thêm ngữ cảnh khác nhau trong cùng văn bản. Thứ tự giữa các văn bản và giới hạn hiển thị được giữ nguyên.
- Câu 72 có nhiều văn bản cùng nêu cụm từ trong ngoặc kép. Phần tóm tắt nêu thêm số hiệu các văn bản khớp trực tiếp, tối đa bốn số hiệu ngoài nguồn dẫn chính. Danh sách chứng cứ có đoạn mẫu riêng.
- Câu 74 có hai khoản trong cùng điều mô tả hai loại xe. Khi cùng khớp trực tiếp một chủ đề cụ thể, hai khoản có thể xuất hiện cùng nhau trước khi lấy thêm điều khác.
- Câu 52 vẫn yêu cầu người dùng phân biệt các mục phụ lục trùng nhãn. Chỉ số khớp đoạn đo khả năng truy xuất. Câu hỏi mở có thể có nhiều đáp án phù hợp và cần xem ngữ cảnh nguồn.

## Độ trễ đo tại máy, đơn vị giây

| Phép đo | Trước | Sau | Thay đổi |
|---|---:|---:|---:|
| Tìm kiếm, trung vị | 0,084 | 0,075 | giảm 10,2% |
| Tìm kiếm, P95 | 0,454 | 0,395 | giảm 13,0% |
| Tìm kiếm, trung bình | 0,128 | 0,116 | giảm 9,3% |
| Hỏi đáp, trung vị | 0,788 | 0,767 | giảm 2,7% |
| Hỏi đáp, P95 | 2,055 | 2,119 | tăng 3,1% |
| Hỏi đáp, trung bình | 0,841 | 0,799 | giảm 5,0% |
| Diễn giải riêng, trung vị | 8,306 | 8,419 | tăng 1,4% |
| Diễn giải riêng, P95 | 51,927 | 49,133 | giảm 5,4% |
| Diễn giải riêng, trung bình | 16,709 | 16,623 | giảm 0,5% |

Tìm kiếm và hỏi đáp được đo trên hai tiến trình cùng máy, cùng bản sao dữ liệu, gọi tuần tự và đổi bên chạy trước sau mỗi câu. Thời gian gồm phản hồi API. Hỏi đáp tính cả mở phiên ẩn danh và nhận xong luồng sự kiện. Không cộng thời gian chờ giới hạn tần suất vào độ trễ từng yêu cầu. P95 là giá trị tại phân vị 95 theo thứ tự tăng dần. Trong 100 cặp, tìm kiếm nhanh hơn ở 60 câu và hỏi đáp nhanh hơn ở 58 câu.

Ứng dụng chỉ nạp phiên bản của các văn bản cần hiển thị sau khi kiểm tra quyền, dùng lại kết quả chuẩn hóa câu hỏi và đề mục trong cùng lần chấm điểm, giảm số phép tra lặp khi tìm các cặp từ. Các kiểm tra nguồn, quyền đọc và hiệu lực vẫn được thực hiện.

P95 hỏi đáp tăng 64 ms, dù trung vị giảm 21 ms. Câu 72 mất thêm 47 ms ở lượt tìm theo cụm. Các số liệu là một cặp đo cho mỗi đầu vào, chưa cho biết khả năng chịu tải đồng thời.

## Rerank CPU

| Câu | Đã chấm / tổng | Trước (s) | Sau (s) | Thay đổi | Vị trí mẫu |
|---:|---:|---:|---:|---:|---:|
| 19 | 40/108 | 14,084 | 13,371 | giảm 5,1% | 1 → 1 |
| 22 | 40/94 | 17,742 | 16,965 | giảm 4,4% | 1 → 1 |
| 16 | 32/32 | 16,593 | 15,131 | giảm 8,8% | 1 → 1 |
| 74 | 40/114 | 22,400 | 16,761 | giảm 25,2% | — → — |

Ở câu 74, cả hai lần tìm tự động với nguyên câu và bật rerank đều trả đúng văn bản nhưng chưa đưa đoạn mẫu vào ba đoạn đầu. Lượt tra theo cụm của bộ đề có đoạn mẫu ở vị trí 3. Hỏi đáp sau sửa dẫn đoạn này ở vị trí 2.

Rerank mặc định tắt. Tổng thời gian riêng bước rerank của bốn câu từ 70,819 giây xuống 62,228 giây, giảm 12,1%. Mỗi câu dùng nguyên câu hỏi ở chế độ tự động và bật riêng rerank, nên tập kết quả có thể khác lượt tìm theo cụm ở trên. Đã làm nóng mô hình, đảo thứ tự chạy, kiểm tra cùng dãy mã nút và băm toàn văn ứng viên trước khi so. Thời gian lấy từ \`ranking.duration_ms\`. Chỉ thay đổi lượng ngữ cảnh gửi vào mô hình theo khoảng cách giữa các chỗ khớp. Phần trích dẫn vẫn dùng văn bản gốc. Đây là bốn cặp đo, chưa đủ để khẳng định mức tăng tốc cho mọi truy vấn.

## Diễn giải và nguồn

Đã xem cách [Google Việt Nam trình bày tổng quan AI](https://www.google.com.vn/search?q=v%C3%AC+sao+l%C3%A1+c%C3%A2y+c%C3%B3+m%C3%A0u+xanh&hl=vi&gl=vn) với một câu hỏi phổ thông về màu lá cây. Chỉ tham khảo bố cục. Toàn bộ tài liệu và truy vấn của bộ đề được xử lý cục bộ.

- Ứng dụng làm nổi bật ý trả lời đầu đã qua đối chiếu và có trích dẫn. Nếu không có câu mở đầu đạt kiểm tra nhưng có ý chi tiết đạt, ứng dụng đưa ý đó lên đầu, giữ nguyên liên kết với trích dẫn và tránh lặp lại bên dưới.
- Khi các ý cùng thuộc một đề mục, ứng dụng có thể hiển thị tiêu đề gốc một lần. Ví dụ, hai khoản ở câu 74 cùng thuộc phần tín hiệu của xe quân sự làm nhiệm vụ khẩn cấp. Tiêu đề này giúp người đọc hiểu phạm vi trước khi xem chi tiết.
- Với câu 86, lượt ban đầu ghép nội dung của hai lĩnh vực vào một kết luận. Bản sửa kiểm tra mức hỗ trợ theo từng văn bản. Khi ngoại lệ dẫn chiếu đến điều, khoản khác, ứng dụng kiểm tra cả dẫn chiếu nằm sau ngoại lệ trong cùng câu nguồn. Không lấy điều kiện chung ở câu trước thay cho phạm vi ngoại lệ.


Đã chạy đủ bộ, sau đó chạy lại 17 câu khi điều chỉnh phần tổng quan, gồm toàn bộ 11 câu từ khóa. Một số câu trong nhóm này được thử nhiều lần khi kiểm tra ngoại lệ, đoạn liệt kê, chủ đề và chủ thể chịu trách nhiệm. Bảng dùng kết quả cuối từng câu. Các truy vấn tra cụm có hướng dẫn sinh ngắn riêng. Lượt đủ bộ trước thay đổi phần tổng quan trả diễn giải cho 95/95 câu có nguồn, trung vị 8,419 giây, P95 53,098 giây. Cột thời gian lượt đủ bộ được giữ riêng trong CSV.

AI hiển thị kết quả ở 95/95 câu trước và 95/95 câu sau. Mỗi đợt có 123 ý qua kiểm tra tự động. Không có ý hiển thị ở mức cần rà soát trong hai lượt đo theo cụm. Có 12 lượt còn nút đọc tiếp. Đây là kết quả của lần diễn giải đầu, chưa bao gồm việc đọc tiếp toàn bộ văn bản. Năm câu đối chứng không có nguồn nên không gọi mô hình sinh. Diễn giải được đo riêng, so với kết quả đã lưu của đợt trước. Hai đợt có tải CPU khác nhau, trong đợt này có lúc kiểm thử backend chạy đồng thời với Qwen. Thay đổi thời gian sinh văn bản chỉ có giá trị tham khảo.

### Kiểm tra nội dung sau khi đọc câu trả lời

- Câu 72 từng hiển thị cả hai lời dẫn vào danh sách khi chưa có phần liệt kê. Lượt cuối còn hai ý và giữ tiêu đề “Điều 9. Những hành vi bị nghiêm cấm” cho khoản 5. Câu 15 vẫn giữ được những ý có nghĩa độc lập trước phần liệt kê.
- Câu 91 và 95 từng lẫn nội dung báo cháy và kiểm tra đường sắt. Với chủ đề tách thành nhiều cụm, ứng dụng ưu tiên văn bản có cụm dài khi có nguồn khớp. Tìm kiếm vẫn giữ các văn bản còn lại. Câu 95 sau sửa tập trung vào báo cáo, bảo dưỡng và kiểm kê.
- Câu 87 có một lần Qwen tự đổi chủ thể dù phần còn lại có nhiều từ giống căn cứ. Ứng dụng đối chiếu thêm chủ thể ngắn đứng trước cụm chỉ nghĩa vụ với nội dung và tiêu đề đã cung cấp cho mô hình. Cách này vẫn có thể bỏ sót khi chủ thể dài, viết tắt hoặc câu có nhiều vế.
- Câu 94 có lần bị từ chối cả hai lần sinh. Sau khi rút gọn hướng dẫn cho truy vấn theo chủ đề, lượt kiểm tra cuối hiển thị một ý sau hai lần sinh, mất 80,095 giây.
- Đã kiểm tra 1.107 lượt trích dẫn, gồm 324 từ tìm kiếm, 626 từ hỏi đáp và 157 từ diễn giải. Có 716 đoạn khác nhau. Tất cả khớp nguyên văn trong phiên bản mà tài khoản được phép đọc và đã qua kiểm tra nguồn. Đối chiếu nguyên văn không xác nhận toàn bộ cách AI hiểu hoặc diễn đạt quy định.

### Thử thêm diễn giải từ phiên hỏi đáp

Ba câu dưới đây dùng trực tiếp tập kết quả của phiên hỏi đáp. Các lượt này tính riêng vì cách đặt câu hỏi và phạm vi căn cứ có thể khác tra theo cụm. Nội dung minh họa phản ánh kho thử, không dùng làm kết luận pháp lý hiện hành.

**Câu 16** · Ủy ban nhân dân cấp xã nơi quản chế phải bàn giao hồ sơ cho ai?

> Ủy ban nhân dân cấp xã nơi quản chế phải bàn giao hồ sơ cho cơ quan thi hành án hình sự Công an cấp huyện.

53/2010/QH12 · Khoản 2 Điều 94, 53/2010/QH12 · Khoản 3 Điều 89 · 5 ý đạt, 0 ý cần rà soát · 44,843 giây

**Câu 72** · công trình quan trọng liên quan đến an ninh

> **Điều 9. Những hành vi bị nghiêm cấm** Các hành vi khác xâm phạm đến an ninh, an toàn của công trình và hành lang công trình quan trọng liên quan đến an ninh quốc gia.

32/2007/PL-UBTVQH11 · Khoản 5 Điều 9 · 2 ý đạt, 0 ý cần rà soát · 14,35 giây

**Câu 74** · Van ban nao quy dinh ve co den quay hoac den chop phat sang mau?

> **Xe cứu thương cấp cứu** Xe cứu thương thực hiện nhiệm vụ cấp cứu dùng đèn quay/chớp màu đỏ gắn trên nóc xe cùng còi phát tín hiệu ưu tiên.

109/2009/NĐ-CP · Điều 8 · 2 ý đạt, 1 ý cần rà soát · 29,625 giây

Lượt bổ sung của câu 74 tìm đúng số hiệu, nhưng câu mở đầu nêu một loại xe và người dùng phải đọc trích dẫn để thấy số hiệu. Ý tổng hợp nhiều loại xe chỉ được nguồn hỗ trợ một phần và có cảnh báo cần rà soát. Khi tra theo cụm trong bộ 100 câu, có ba ý riêng cùng dẫn đến đúng văn bản. Với câu 87, phần tiêu chuẩn kiểm soát viên ở một tài liệu khác chỉ liên quan gián tiếp đến điều kiện kinh doanh. Cần đối chiếu phạm vi từng nguồn khi câu hỏi rộng.

## Kiểm tra mặc định và giới hạn

- Các phản hồi tìm kiếm sau sửa và lượt tìm phục vụ diễn giải đều có bộ lọc loại trừ văn bản hết hiệu lực. Thử thêm 8 yêu cầu không truyền tùy chọn hiệu lực hoặc rerank. Dùng bốn cụm gốc và bốn biến thể viết hoa, thêm khoảng trắng. Cả 8 giữ mặc định tắt và tìm đúng đoạn.
- Giao diện tổng quan được xem riêng với dữ liệu Qwen thực ở các độ rộng 520, 800 và 1.366 px. Không phát hiện tràn ngang ở đoạn dẫn, danh sách hoặc nút nguồn. Kiểm thử thành phần xác nhận ý cần rà soát không được tô như ý đã kiểm tra và không dùng chung tiêu đề giữa các văn bản khác nhau.
- Bài đo tìm kiếm và hỏi đáp sử dụng API của ứng dụng. Thời gian mở trình duyệt và vẽ giao diện không nằm trong các phép đo đó.

## Cách tái kiểm tra

- Dùng bản sao dữ liệu thử với 720 văn bản được phép đọc, 19.727 nút đủ điều kiện. Giữ nguyên 33 câu tự nhiên, 22 theo điều khoản, 18 trích cụm, 11 không dấu, 11 từ khóa và 5 đối chứng âm. Tệp 100 câu có SHA-256 \`96c2d4aa44b8dab6755d690b161ef895af48b792434a907f3288729c3068f17d\`, trùng với đợt trước. Cột câu hỏi dùng cho hỏi đáp, cột cụm tìm kiếm dùng cho tìm kiếm và diễn giải.
- Intel Core 5 210H, 8 nhân, 12 luồng. Dùng Qwen 3.5 4B cho diễn giải, Qwen3-Embedding 0.6B cho kênh ngữ nghĩa và Qwen3-Reranker 0.6B cho phép đo riêng. Hỏi đáp thông thường lập câu trả lời từ chứng cứ. Không buộc chạy mô hình sinh hoặc xếp hạng lại cho từng truy vấn tìm kiếm.
- Lượt thử gọi API bằng tài khoản nghiệp vụ. Không sửa kho gốc, không bật văn bản hết hiệu lực và không bổ sung từ điển, quy tắc theo số câu hay số hiệu tài liệu vào mã ứng dụng.

## Kiểm thử phần mềm

- Bản cuối qua Ruff, mypy, kiểm tra kiến trúc, migration, đường dẫn và hợp đồng OpenAPI. Bộ backend mặc định đạt 1.061 bài, bỏ qua 100 bài. Chạy thêm nhóm PostgreSQL gồm tìm kiếm, kế hoạch truy vấn, luồng nghiệp vụ và diễn giải đạt 83/83. Hai bộ có bài trùng, không cộng tổng.
- Lượt PostgreSQL đầy đủ trước các điều chỉnh cuối về diễn giải đạt 1.155 bài. Hai bài thiếu bộ mẫu PDF và báo cáo. Có cảnh báo thư viện Starlette về tên cũ của BlockingPortal.
- Giao diện đạt 205/205 bài trong 33 tệp. Kiểm tra mã và đóng gói thành công. Một số bài quản trị có cảnh báo React liên quan đến act trong kiểm thử.
