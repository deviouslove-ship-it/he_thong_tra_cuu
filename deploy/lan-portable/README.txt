EVIDENCE RAG - BẢN CHẠY DI ĐỘNG CHO MẠNG LAN (WINDOWS, OFFLINE)
================================================================

Ngôn ngữ / Language: Tiếng Việt (bản gốc) · English: README.en.txt cùng thư mục.
Hướng dẫn sử dụng đầy đủ: HUONG_DAN_SU_DUNG.vi.md (tiếng Việt) và USER_GUIDE.en.md (English), cùng thư mục.

Tài liệu vận hành bộ khởi chạy LAN Portable v1.8.5 (đối chiếu source 16/12/2026).
Hỗ trợ cả gói All-in-One Clean Portable (scripts\build-clean-portable.ps1, dữ liệu sạch + IIS HTTPS 443 SNI)
và gói có dữ liệu mẫu (seed\). Luôn đối chiếu MANIFEST.json của gói thực nhận.

Mọi thứ nằm trong thư mục này: giao diện web, máy chủ FastAPI, PostgreSQL + pgvector (cơ sở dữ
liệu, chỉ mục, vector), kho tài liệu gốc, Tesseract OCR tiếng Việt, Ollama và các model AI cục bộ.
Không cần Internet, không cần cài Python, Node.js, PostgreSQL, Ollama hay Tesseract.
Máy trạm chỉ cần trình duyệt.

YÊU CẦU MÁY CHẠY
  - Windows 10 / Windows Server 2016 trở lên, 64-bit; PowerShell 5.1 (có sẵn trong Windows).
  - Đủ chỗ cho toàn bộ gói, database sau khôi phục và sao lưu; xem dung lượng trong MANIFEST.json.
  - RAM phải được kiểm thử theo model và tải thực tế; mốc 8 GB cũ chưa được xác nhận cho qwen3.5:4b.
  - Giải nén TOÀN BỘ gói vào một thư mục có đường dẫn ngắn, ví dụ D:\EvidenceRAG
    (tránh thư mục sâu; đường dẫn dưới 120 ký tự). Không chạy trực tiếp trong tệp nén. Với ZIP, dùng 7-Zip hoặc trình giải nén của Windows.
  - Không cần quyền Administrator để chạy. Chỉ cần khi mở cổng tường lửa (mục 4).

1. KHỞI ĐỘNG
  Bấm đúp  Start-Server.bat  (không cần gõ lệnh nào khác). Chương trình lần lượt:
    [1] kiểm tra runtime, model, chứng chỉ HTTPS (tự tạo/xoay vòng Local LAN CA hoặc nạp PEM riêng), cơ sở dữ liệu, cổng mạng, cấu hình;
    [2] khởi động PostgreSQL + pgvector riêng của gói (dữ liệu trong data\postgres);
    [3] khởi động Ollama của gói (chỉ nghe 127.0.0.1, model ở models\ollama);
    [4] khởi động máy chủ web/API qua HTTPS bắt buộc (TLS 1.2+, không hỗ trợ HTTP);
    [5] kiểm tra sẵn sàng qua HTTPS (web, API, model embedding và model sinh văn bản chạy offline);
    [6] in địa chỉ truy cập qua IP LAN, ví dụ  https://192.168.1.15:8800/
  Lần chạy ĐẦU TIÊN:
    - Gói Clean Portable (không có seed\): tự khởi tạo DB sạch qua scripts\bootstrap_clean_portable.py
      (31 migration, 31 danh mục chuẩn Việt Nam, 4 tài khoản lưu mật khẩu đầu ở secrets\first-login.txt,
      3 hồ sơ Ollama cục bộ sẵn sàng và chỉ mục HNSW 1024 chiều).
    - Gói có seed\: mất thêm 1-3 phút để khôi phục DB từ seed\ và đối chiếu từng bảng; dữ liệu, vector
      và chỉ mục được giữ nguyên.
  Các lần sau khởi động trong vài chục giây. Hỗ trợ chạy nền 24/7 qua tác vụ EvidenceRAG_Server
  (Cai_Dat_Chay_Tu_Dong.bat) và IIS HTTPS 443 SNI (Tu_Dong_Cau_Hinh_IIS_DNS.bat -> https://tonghop.p11.bca).
  Chạy lại Start-Server.bat khi máy chủ đang chạy thì không tạo tiến trình thứ hai.
  Nếu có lỗi, cửa sổ ghi rõ thành phần nào thiếu hoặc lỗi; chi tiết ở  logs\launcher.log.

2. NGƯỜI DÙNG TRONG LAN
  Gửi địa chỉ https://tonghop.p11.bca (nếu cấu hình IIS HTTPS 443) hoặc https://<IP máy chủ>:8800/ cho người dùng.
  Lần đầu máy trạm truy cập nếu dùng CA nội bộ tự tạo: cài tệp secrets\tls\evidence-iis-ca.crt (qua IIS 443)
  hoặc secrets\tls\evidence-local-ca.crt (cổng 8800), hoặc chạy tools\Trust-LAN-CA.bat với quyền Administrator
  trên máy trạm / triển khai qua GPO để trình duyệt tin cậy hoàn toàn không hiện cảnh báo chứng chỉ.
  Tài khoản, vai trò, quyền theo danh mục (ACL) và nhật ký kiểm toán được giữ trong cơ sở dữ liệu của gói.
  Tài khoản demo: xem file Acount_Demo.md ở thư mục gốc nếu gói thử nghiệm có kèm; không sao chép mật khẩu vào tài liệu công khai.
  Đổi mật khẩu sau khi nhận (xem HUONG_DAN_SU_DUNG.vi.md, mục 0).
  Phiên đăng nhập cũ không được mang theo, mọi người đăng nhập lại.

3. DỪNG
  Bấm đúp  Stop-Server.bat. Chỉ dừng đúng các tiến trình chạy từ thư mục này (web, Ollama,
  PostgreSQL bằng pg_ctl stop -m fast); không ảnh hưởng PostgreSQL/Ollama/Python khác trên máy.
  Nên dừng bằng Stop-Server.bat trước khi tắt máy hoặc sao chép thư mục.

4. MỞ CỔNG CHO CÁC MÁY KHÁC (WINDOWS FIREWALL)
  Gói không tự đổi Windows Firewall. Nếu máy khác không mở được địa chỉ:
    - Bấm đúp  tools\Allow-LAN-Firewall.bat  và đồng ý hộp thoại quyền Administrator (một lần).
      Quy tắc tạo ra chỉ cho phép cổng web (mặc định 8800), từ mạng con nội bộ, trên mạng
      Private/Domain. Gỡ bằng:  tools\Allow-LAN-Firewall.bat remove
    - Hoặc khi Windows hỏi "cho phép python.exe truy cập mạng", chọn mạng Private.
  PostgreSQL (55433) và Ollama (21434) chỉ nghe 127.0.0.1, không cần và không nên mở ra mạng.
  Kết nối bắt buộc HTTPS (TLS 1.2+), không hỗ trợ HTTP không mã hóa. Để thay bằng chứng chỉ CA cơ quan,
  khai báo đồng thời EVIDENCE_TLS_CERTFILE và EVIDENCE_TLS_KEYFILE trong config\evidence.env.

5. SAO LƯU VÀ KHÔI PHỤC
  Backup-Data.bat [thư mục đích]
    Sao lưu cơ sở dữ liệu (kể cả vector, ACL, audit) bằng ảnh chụp nhất quán và toàn bộ kho tài liệu
    gốc, kèm mã SHA-256 từng tệp. Có thể chạy khi máy chủ đang hoạt động. Mặc định ghi vào
    backups\backup-<ngày-giờ>\. Nên chép thư mục sao lưu sang ổ khác.
  Restore-Data.bat [thư mục sao lưu]
    Kiểm tra toàn vẹn bản sao lưu, hiển thị nội dung, yêu cầu gõ  KHOI PHUC  để xác nhận,
    tự sao lưu dữ liệu hiện tại vào backups\pre-restore-*, dựng cơ sở dữ liệu mới, đối chiếu
    từng bảng rồi mới thay. Dữ liệu cũ được giữ ở data\postgres.before-restore-* (xóa tay khi
    chắc chắn). Kho tài liệu chỉ được bổ sung, không xóa tệp nào.
  Không bao giờ xóa thư mục data\ hay sao chép đè lên data\postgres khi máy chủ đang chạy.

6. CHUYỂN SANG MÁY KHÁC
  Cách an toàn nhất (không phụ thuộc phiên bản/CPU của máy):
    a) Trên máy cũ: Backup-Data.bat, rồi chép thư mục sao lưu.
    b) Trên máy mới: giải nén gói phát hành, chạy Start-Server.bat, rồi Restore-Data.bat <thư mục sao lưu>.
  Cách nhanh: chạy Stop-Server.bat, chép NGUYÊN thư mục sang máy mới (đổi ổ đĩa, thư mục, tên máy
  đều được: mọi đường dẫn là tương đối, địa chỉ IP dò lại mỗi lần chạy). Nếu PostgreSQL báo
  không tương thích thì dùng cách an toàn ở trên; Start-Server.bat không tự xóa hay ghi đè dữ liệu.
  Gói All-in-One Clean Portable kèm IIS HTTPS 443 SNI đã được kiểm chứng thực tế trên máy chủ Windows Server
  offline riêng biệt; khi chuyển máy mới cần chạy lại Tu_Dong_Cau_Hinh_IIS_DNS.bat (nếu dùng IIS).

7. CẤU HÌNH  (config\evidence.env)
  Địa chỉ nghe, cổng web, cổng PostgreSQL/Ollama, chế độ AI, giới hạn. Sửa xong chạy Stop-Server.bat
  rồi Start-Server.bat. Đổi cổng nếu bị chương trình khác chiếm (thông báo lỗi nêu rõ chương trình).
  Hồ sơ model, phân công AI và embedding chỉnh trong Admin Portal > Mô hình AI & Kiểm toán. Địa chỉ model cục bộ
  trong Registry được bộ khởi động đồng bộ với cổng Ollama đi kèm (cổng 21434), không phụ thuộc
  Ollama đã cài sẵn trên máy (nếu có).
  Model Local đi kèm: xem MANIFEST.json (qwen3.5:4b cho Diễn giải AI, mở rộng tìm kiếm, xếp hạng,
  gán nhãn, quan hệ và đọc trang OCR AI cục bộ; qwen3-embedding:0.6b cho tìm theo nghĩa).

8. KIỂM TRA GÓI
  tools\Verify-Package.bat   so SHA-256 mọi tệp runtime, model, ứng dụng, tài liệu gốc với
                             checksums.sha256 của bản phát hành (mất vài phút).
  tools\Status.bat           xem tiến trình, cổng, số tài liệu/vector.
  MANIFEST.json              liệt kê runtime, phiên bản, model, dung lượng, thành phần.

9. SỰ CỐ THƯỜNG GẶP
  - "Cổng ... đang được chương trình khác dùng": đổi cổng trong config\evidence.env.
  - "Thiếu thành phần": gói bị chép thiếu hoặc diệt virus xóa tệp. Giải nén lại gói; chạy
    tools\Verify-Package.bat để biết tệp nào hỏng.
  - Gói tải qua Internet/email bị Windows đánh dấu "blocked": Start-Server.bat tự gỡ dấu này.
  - Model AI chậm: model chạy trên CPU; lượt đầu sau khi khởi động cần nạp model vào RAM.
  - Log: logs\launcher.log (khởi động/dừng), logs\backend.err.log, logs\postgres.log, logs\ollama.err.log.

10. BẢO MẬT
  - Chỉ máy chủ web HTTPS lắng nghe LAN; PostgreSQL và Ollama chỉ nghe 127.0.0.1.
  - Bắt buộc HTTPS (TLS 1.2+) kèm HSTS; khóa riêng TLS và mật khẩu cơ sở dữ liệu lưu trong secrets\
    (không chia sẻ thư mục secrets\; chỉ phát hành tệp CA công khai secrets\tls\evidence-iis-ca.crt
    hoặc secrets\tls\evidence-local-ca.crt cho máy trạm).
  - Gói không chứa API key, token hay phiên đăng nhập.
