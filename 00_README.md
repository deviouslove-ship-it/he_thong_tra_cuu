# Bộ hồ sơ bàn giao — Vietnamese Evidence RAG Agent

Hồ sơ gốc lập 21/10/2026 · Hồ sơ 1.1 · SRS v1.3. Các tài liệu bàn giao đã được tích hợp
vào `docs/` (bản duy nhất, không còn bản sao ở thư mục gốc). Trạng thái triển khai hiện
hành ghi tại `docs/implementation-status.md`; cách chạy và cấu trúc repo ở `README.md`.

## Thứ tự đọc và bản hiện hành

1. `docs/HOSO_BAN_GIAO.md` — hồ sơ chính A–G; B.7 chốt phương án cho 8 góp ý; C.12 và
   D.5 S14 mô tả desktop USER.
2. `docs/SRS_v1.3.md` — kỹ thuật hiện hành; §25 đồng bộ hợp đồng cho 8 góp ý, LLM
   API/Local và desktop; §26 là hợp đồng Search v1 (cập nhật owner 05/11 ở §26.8).
3. `docs/architecture-decisions/ADR-000.md` — quyết định, mặc định kỹ thuật và ranh giới
   nghiệm thu; ADR-001…012 ghi các quyết định triển khai sau đó (xem `ADR-011` cho chuẩn hóa v1.6.0 chỉ dùng AI cục bộ/LAN và `ADR-012` cho bắt buộc HTTPS mạng LAN, chặn nội dung chủ động PDF và gỡ bỏ hoàn toàn bản desktop Tauri).
4. `docs/PROMPT_KHOI_DONG.md` — prompt chung và phân công đủ 56 WP.
5. `docs/KE_HOACH_TRIEN_KHAI_TIM_KIEM_V1_Evidence_RAG.md` — kế hoạch Search v1 owner chốt.
6. `docs/TAI_LIEU_MO_TA_HE_THONG.md` và `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` —
   mô tả hệ thống và hướng dẫn vận hành Admin, gồm Quản lý văn bản.

`docs/history/SRS_v1.2.1.md` giữ nguyên byte làm bản lịch sử. Các quyết định cũ trong
file đó không phải yêu cầu hiện hành; không dùng nó để chọn lại mode/OS/Gold hoặc quyền
duyệt.

Ưu tiên: chỉ đạo mới của owner → B.4/B.7/B.8 → hồ sơ chính → SRS v1.3. ADR ghi lại quyết
định, không tạo nguồn đặc tả cạnh tranh.

## Ý định sản phẩm đã đối chiếu lịch sử

- Từ `ADR-012` (29/11/2026), hệ thống vận hành **100% qua trình duyệt Web** trên mạng LAN với **HTTPS bắt buộc (TLS 1.2+)**; vỏ desktop Windows Tauri (`src-tauri/`) và cửa sổ Orb nổi đã được gỡ bỏ hoàn toàn để thống nhất triển khai và bảo mật đường truyền.
- Admin Portal riêng cho tài liệu, danh mục, ingestion, tài khoản/quyền, AI Configuration,
  monitoring/audit và evaluation; USER chỉ thấy chức năng sử dụng trong quyền.
- User Portal và Admin Portal dùng chung authentication, backend, PostgreSQL, kho tài liệu và RAG;
  không chatbot hoặc DB riêng trên từng máy USER.
- Từ phiên bản `1.6.0` (28/11/2026, ADR-011), hệ thống **chỉ cấu hình AI cục bộ / mạng nội bộ LAN (`LOCAL`)** qua Model Registry (`ollama_local`, `vllm_local`, `llama_cpp_local`, `openai_compatible` trên `/v1`), loại bỏ hoàn toàn AI API ngoài và kho khóa API; không hardcode provider/model/endpoint/path. Nếu máy chủ LAN yêu cầu token, cấu hình qua biến `EVIDENCE_LOCAL_AI_TOKEN` ở backend.
- Hỗ trợ 2 chủ đề màu sắc tùy chọn (**Xanh Công Vụ** và **Xanh Ngọc & Giấy Ngà**); chữ đọc được trên toàn app, nhãn độ mật dùng chữ màu đỏ đạt chuẩn tương phản WCAG AA/AAA.
- Lịch sử chỉ dùng hiểu yêu cầu; không chuyển tài khoản test, secret, đường dẫn máy hoặc
  kết quả test cũ sang bộ mới.

## PATH, LLM và thư mục cài công cụ

- Không hardcode PATH/executable/model path hoặc LLM/provider/endpoint/key trong
  source/script.
- Owner chốt toàn bộ công cụ/tool/runtime dự án cài dưới `E:\Programs`; root đọc từ
  deployment profile `installation.programs_root` hoặc `EVIDENCE_PROGRAMS_ROOT`, không là
  hằng đường dẫn trong app.
- Manifest xác định app/runtime/database/tool/model store/cache dưới root; không dùng
  fallback PATH global/Program Files/AppData hoặc tự đổi ổ khi thiếu root. Chỉ cài thành
  phần cần theo role máy; máy USER không cài DB riêng.
- PDF/dữ liệu nghiệp vụ/log/backup dùng cấu hình riêng; không tự di chuyển dữ liệu. Chi
  tiết: hồ sơ B.8, SRS §25.9 và ADR-000.13.

## Thư mục parts/

Ba bản trích được sinh từ hồ sơ chính; chỉ khác tiêu đề bao ngoài và dấu phân cách cuối
phần. Khi cập nhật, sửa `docs/HOSO_BAN_GIAO.md` rồi sinh lại cả ba, không sửa độc lập.

| File | Nội dung | Dành cho |
|---|---|---|
| `P1_Mo_ta_tinh_nang_A-C.md` | Quyết định, 8 phương án, tính năng, desktop USER | Mọi luồng |
| `P2_Thiet_ke_UX_UI_D.md` | Design system, S1–S14, portal/desktop, responsive, trợ năng | Frontend/desktop |
| `P3_API_va_Plan_trien_khai_E-G.md` | API/SSE/permission matrix, 56 WP/gate, prompt | Backend/retrieval/evaluation |

Mọi đường dẫn triển khai lấy từ cấu hình/môi trường/platform API; không sao chép
host/port/path máy cũ.

## Việc cần owner/người nắm nghiệp vụ

F.11 nêu đủ: duyệt nguyên tắc nghiệp vụ quan trọng của ERD; duyệt đối chiếu nghiệp vụ; quyền tài
liệu và cấu hình LAN; domain; retention hội thoại/backup; ngưỡng chất lượng sau baseline; cung
cấp máy Windows đích và cấu hình model local/LAN. Chưa có model local không cản
hoàn thiện các phần độc lập, nhưng các luồng dùng AI vẫn giảm về trích xuất/so sánh xác định. Chưa có chính sách retention
thì không lưu hội thoại dài hạn.
