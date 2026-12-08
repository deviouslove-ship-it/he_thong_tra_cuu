# Dữ liệu thử

## `van-ban/` *(không đính kèm sẵn trong repo; nạp từ nguồn tài liệu thử)*

Văn bản chính thức dùng để thử ứng dụng, sao chép từ thư mục nguồn do owner cung cấp. Mỗi thư mục con là một danh mục; tệp nằm đúng thư mục gốc của nó.

> **Lưu ý từ v1.6.0 (`0019_local_only_cleanup.sql`):** Cột `categories.remote_processing_allowed` và chế độ xử lý từ xa đã bị loại bỏ hoàn toàn. `scripts/import_official_corpus.py` đã bỏ tham số `remote_processing_allowed` khỏi lời gọi `create_category()` để tạo danh mục mới bình thường trên schema `0019+` (cờ `--no-remote` chỉ giữ lại như no-op để tương thích ngược dòng lệnh).

| Thư mục | Danh mục (mã) | Tệp |
|---|---|---|
| `Luat` | Luật (`LUAT`) | 2 |
| `Nghi_dinh` | Nghị định (`NGHI_DINH`) | 18 |
| `Quyet_dinh` | Quyết định (`QUYET_DINH`) | 70 |
| `Thong_tu` | Thông tư (`THONG_TU`) | 196 |
| `Thong_tu_lien_tich` | Thông tư liên tịch (`THONG_TU_LIEN_TICH`) | 5 |
| `Chi_thi` | Chỉ thị (`CHI_THI`) | 2 |
| `Cac_loai_van_ban_khac` | Các loại văn bản khác (`CAC_LOAI_VAN_BAN_KHAC`) | 2 |

Chỉ sao chép tệp **có chữ đọc được**: 53 PDF có lớp chữ, 210 `.doc`, 30 `.docx`, và 2 tệp `.txt` là bản
ghi thông tin (số ký hiệu, trích yếu, ngày ban hành, link) đi kèm văn bản cùng số hiệu. Không sao chép:
324 PDF scan (cần OCR), 1 PDF có lớp chữ rất ít, 30 tệp nén, 7 ảnh, 2 bảng tính, 54 bản ghi `.txt` không
có nội dung văn bản, 2 tệp `.doc` thực chất là HTML, 1 `.docx` không có chữ, 1 `.docx` trùng nội dung.
Lý do từng tệp ở `van-ban/_selection.json`. Tên tệp dạng `[mã]_tiêu_đề.đuôi`; số hiệu lấy từ `[mã]`
(`01_2012_TT-BCA` → `01/2012/TT-BCA`, `Ð` → `Đ`).

## Nạp vào ứng dụng

```powershell
$env:DATABASE_URL = '<chuỗi kết nối PostgreSQL>'
$env:EVIDENCE_DOCUMENT_STORE_ROOT = '<đường dẫn tuyệt đối kho tài liệu>'

python scripts/import_official_corpus.py                      # chạy thử: chỉ đọc và chuyển đổi, không ghi
python scripts/import_official_corpus.py --apply              # tạo danh mục, cấp quyền, nạp bản nháp
python scripts/import_official_corpus.py --apply --approve    # (chỉ dữ liệu thử) gửi duyệt và duyệt
```

`--apply` chỉ tạo bản nháp do tài khoản `curator` gửi; không tự duyệt. `--approve` duyệt bằng tài khoản
`reviewer` theo đúng quy tắc duyệt hiện hành và ghi vào nhật ký rằng đây là dữ liệu thử. Chạy lại không
nạp trùng (so mã băm PDF). Danh mục đã bị quản trị viên xóa không bị tạo lại.

> **Mở rộng 31 loại văn bản chuẩn Việt Nam:** Từ đợt nâng cấp `0029`, `scripts/import_official_corpus.py` hỗ trợ đủ **31 thư mục chuẩn** (từ `Hien_phap/`, `Bo_luat/`, `Luat/`… tới `Van_ban_hop_nhat/`, `Cong_dien/`, `Cong_van/`, `Thong_bao/`, `Ket_luan/`, `Ke_hoach/`…). Nếu kho đã nạp trước đó có văn bản nằm dồn trong `CAC_LOAI_VAN_BAN_KHAC`, chạy `python scripts/sync_vietnam_categories.py` (xem trước) rồi `--apply` để tạo đủ danh mục chuẩn, kế thừa quyền ACL và tách văn bản về đúng danh mục.
