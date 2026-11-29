# Kế hoạch triển khai: Cải tiến Giao diện, 2 Chủ đề Màu sắc & Đồng nhất Bố cục Toàn ứng dụng

> **Trạng thái:** Đã triển khai và kiểm thử hoàn chỉnh (29/11/2026).  
> **Ngày lập:** 2026-11-28  
> **Phạm vi:** Chỉ tầng giao diện `frontend/` (không thay đổi API backend, không thay đổi CSDL/migration, giữ nguyên toàn bộ luồng RBAC/RLS/bảo mật 4 cấp).

---

## 1. Mục tiêu & Yêu cầu đã chốt

1. **Hỗ trợ 2 bộ màu (Theme) để người dùng tự chuyển đổi trực tiếp trong ứng dụng:**
   - **Kiểu 1 — Xanh Công Vụ (`civic`, mặc định):** Trang trọng, tương phản cao, quen thuộc với cơ quan nhà nước.
   - **Kiểu 2 — Xanh Ngọc & Giấy Ngà (`archival`):** Tông giấy hồ sơ dịu mắt, giảm ánh sáng xanh cho cán bộ đọc và đối chiếu văn bản dài.
   - Cơ chế lưu lựa chọn theo trình duyệt (`localStorage` key `evidence_rag_theme`), áp dụng qua thuộc tính `data-theme="civic" | "archival"` trên `<html>` ngay trước khi React mount (không bị chớp màu khi tải lại trang) và cho phép đổi 1 chạm trong **Menu tài khoản góc trên phải** (và ngoài màn hình đăng nhập).
2. **Quy chuẩn màu chữ ĐỎ cho độ mật (`Mật`, `Tối mật`, `Tuyệt mật`):**
   - Toàn bộ chữ/nhãn hiển thị **Mật**, **Tối mật**, **Tuyệt mật** trên toàn ứng dụng đều dùng **màu đỏ** (nhất quán trên cả 2 theme), vẫn phân biệt rõ 3 mức độ bằng sắc đỏ + độ đậm viền/nền + biểu tượng (`Lock`, `ShieldAlert`, `ShieldBan`) và đạt chuẩn tương phản WCAG AA/AAA (`>= 4.5:1`).
   - Áp dụng đồng nhất trên `ClassificationBadge`, `ClassificationBanner`, badge `Hạn mức` trên Topbar, thẻ văn bản (`DocumentCard`), kết quả hỏi đáp (`AiAnswerView`), đối chiếu (`CompareDiffView`), mâu thuẫn (`ConflictFindingCard`), bộ lọc độ mật (`SearchPage`), quản lý tài liệu (`AdminDocumentManager`, `AdminDocumentDetail`, `DraftReviewPanel`) và bảng tài khoản (`AdminPortal`).
3. **Bố cục mới trực quan, dễ sử dụng, đồng nhất toàn app:**
   - Chuyển từ Topbar chật (11–13 nút trên 1 hàng) sang **Sidebar trái thu gọn được (`248px` / `68px`)** + **Topbar tối giản (`56px`)**.
   - Gộp điều hướng **Tra cứu & Phân tích** và **Quản trị & Kiểm duyệt** vào 1 Sidebar thống nhất (lọc tự động theo vai trò thực tế), loại bỏ việc phải chuyển 2 tầng cổng/tab ngang tràn dòng.
   - Gom *Thông tin tài khoản + Đổi giao diện (2 màu) + Đổi mật khẩu cá nhân + Đăng xuất* vào **Menu tài khoản thả xuống** ở góc trên phải.
   - Đồng nhất 100% hệ thống thiết kế (card, button, input, table, segmented control, badge, drawer/modal, empty state, focus ring) cho tất cả màn hình người dùng, kiểm duyệt và quản trị.

---

## 2. Hệ thống Design Tokens (Màu sắc & Độ tương phản)

### 2.1. Hai bộ màu cho người dùng chuyển đổi (`frontend/src/theme/tokens.css`)

| Vai trò Token | Kiểu 1: Xanh Công Vụ (`civic` — mặc định) | Kiểu 2: Xanh Ngọc & Giấy Ngà (`archival`) |
|---|---|---|
| `--color-background` (nền trang) | `#f4f6f9` | `#f6f5f0` |
| `--color-surface` (bề mặt thẻ) | `#ffffff` | `#ffffff` |
| `--color-surface-muted` (khối phụ/bảng) | `#eef2f7` | `#eeece3` |
| `--color-border` / `--color-border-strong` | `#dde4ee` / `#c6d1e0` | `#e1ded2` / `#cbc6b6` |
| `--color-text-primary` (chữ chính) | `#0f172a` | `#1a2421` |
| `--color-text-secondary` (chữ phụ) | `#475569` | `#4a5954` |
| `--color-brand-navy` (nền Sidebar) | `#0f2744` | `#12352c` |
| `--color-sidebar-text` / `--color-sidebar-muted` | `#cbd5e1` / `#8ca6c2` | `#d1e3dc` / `#89afa2` |
| `--color-sidebar-active-bg` | `#1e40af` | `#0f766e` |
| `--color-action` / `--color-action-hover` | `#1d4ed8` / `#1e40af` | `#0f766e` / `#115e59` |
| `--color-evidence-bg` / `--color-evidence-text` | `#eff6ff` / `#1e40af` | `#f0fdfa` / `#115e59` |
| `--color-topbar-bg` | `#ffffff` | `#fcfbf8` |

### 2.2. Mã màu Độ mật cố định (Chữ ĐỎ cho `Mật`, `Tối mật`, `Tuyệt mật`)

| Mức độ mật | Màu chữ | Màu nền | Màu viền | Tương phản (WCAG) | Biểu tượng |
|---|---|---|---|---|---|
| **Thường** (`THUONG`, 0) | `#475569` | `#f1f5f9` | `1px solid #cbd5e1` | ≥ 6.4:1 (AA+) | `FileText` |
| **Mật** (`MAT`, 1) | **`#b91c1c` (Đỏ)** | `#fef2f2` | `1px solid #fca5a5` | ≥ 5.9:1 (AA+) | `Lock` |
| **Tối mật** (`TOI_MAT`, 2) | **`#991b1b` (Đỏ đậm)** | `#fee2e2` | `1.5px solid #f87171` | ≥ 7.4:1 (AAA) | `ShieldAlert` |
| **Tuyệt mật** (`TUYET_MAT`, 3) | **`#7f1d1d` (Đỏ thẫm, bold 700)** | `#fecaca` | `1.5px solid #dc2626` | ≥ 7.9:1 (AAA) | `ShieldBan` |

*Ghi chú:* Trên nền sáng (`#ffffff` / `#f4f6f9` / `#f6f5f0`), chữ đỏ `#b91c1c` / `#991b1b` / `#7f1d1d` cũng áp dụng cho nhãn lọc độ mật, banner cảnh báo `ClassificationBanner` và dòng chữ trạng thái độ mật trong bảng/form.

---

## 3. Kế hoạch triển khai chi tiết theo 6 Phase (Tasks U1–U10)

### Phase 1: Nền tảng Theme Switcher & Chuẩn hóa Màu Độ Mật Đỏ

- [x] **Task U1: Nâng cấp `frontend/src/theme/tokens.css` & module quản lý theme `frontend/src/theme/themeStore.ts`**
  - Tách biến CSS theo `:root, [data-theme="civic"]` và `[data-theme="archival"]`, giữ đủ toàn bộ biến hiện có (`--color-brand-navy`, `--color-action`, `--color-text-primary`, `--color-evidence-*`, `--color-success*`, `--color-warning*`, `--color-danger*`, `--color-highlight-fill`…) để không vỡ bất kỳ thành phần hiện hữu nào.
  - Bổ sung bộ biến mới cho Sidebar (`--color-sidebar-*`), Topbar (`--color-topbar-bg`), nâng độ rõ phân lớp (`--shadow-sm`, `--shadow-md`, `--radius-*`) và bộ biến riêng cho 4 cấp độ mật (`--cls-thuong-*`, `--cls-mat-*`, `--cls-toi-mat-*`, `--cls-tuyet-mat-*` với chữ đỏ cho 3 mức mật).
  - Tạo `frontend/src/theme/themeStore.ts`:
    - Kiểu `AppTheme = "civic" | "archival"`.
    - Hàm `readStoredTheme()`, `applyTheme(theme)`, hook `useAppTheme()` lưu vào `localStorage` và cập nhật `document.documentElement.dataset.theme`.
  - Gọi khởi tạo theme sớm trong `frontend/src/main.tsx` (trước `createRoot().render(...)`) để không nháy màu khi tải trang.

- [x] **Task U2: Cập nhật `ClassificationBadge.tsx`, `ClassificationBanner` và CSS độ mật chữ đỏ**
  - Cập nhật CSS `.classification-badge[data-classification="MAT" | "TOI_MAT" | "TUYET_MAT"]` và `.classification-banner[data-classification=...]` trong `frontend/src/styles.css` sử dụng đúng bảng chữ đỏ ở Mục 2.2.
  - Thêm lớp tiện ích `.classification-label-secret` áp dụng cho chữ `Mật`, `Tối mật`, `Tuyệt mật` ở các chip lọc độ mật (`SearchPage.tsx`), form tạo/sửa văn bản (`DraftReviewPanel.tsx`, `AdminDocumentDetail.tsx`) và form phân quyền (`AdminPortal.tsx`).
  - Cập nhật `frontend/src/theme/contrast.test.ts`: kiểm tra WCAG `>= 4.5:1` cho **cả 2 theme** (`civic` và `archival`), kiểm tra độ tương phản Sidebar (`--color-sidebar-text` / `--color-sidebar-active-text` trên nền Sidebar) và kiểm tra đủ cả **4 cấp độ mật** (bao gồm 3 mức chữ đỏ).

---

### Phase 2: Khung điều hướng mới — Sidebar trái + Topbar tối giản (`App.tsx`)

- [x] **Task U3: Thiết kế lại Layout Shell trong `frontend/src/App.tsx`**
  - Thay bố cục Topbar quá tải bằng cấu trúc 2 cột `.app-shell-v2`:
    1. **Sidebar trái (`248px`, thu gọn còn `68px`, lưu vào `localStorage`):**
       - Đầu Sidebar: Logo `§` + tên ngắn **Hệ thống tra cứu** (phụ đề đầy đủ hiển thị dạng tooltip và giữ accessible).
       - Nhóm **Tra cứu & Phân tích** (hiển thị khi `canQuery`): *Hỏi đáp có căn cứ*, *Tìm kiếm văn bản*, *So sánh văn bản*, *Rà soát mâu thuẫn*.
       - Nhóm **Quản trị & Kiểm duyệt** (chỉ hiện các mục đúng vai trò `canCurate` / `canReview` / `isSysAdmin` / `isAuditor`): *Quản lý văn bản*, *Tài liệu & Duyệt nguồn*, *Hiệu lực*, *Rà soát mâu thuẫn (thẩm định)*, *Thứ bậc văn bản*, *Danh mục*, *Tài khoản & Phân quyền*, *Mô hình AI & Kiểm toán*.
       - Đáy Sidebar: nút **Thu gọn / Mở rộng thanh bên** (`PanelLeftClose` / `PanelLeftOpen`).
       - Trên màn hình hẹp (`< 980px`): Sidebar tự thu gọn icon hoặc bật ngăn kéo (mobile drawer) qua nút menu ở Topbar.
    2. **Topbar tối giản (`56px`, sticky trên cột nội dung chính):**
       - Trái: Tiêu đề trang hiện tại + mô tả ngắn 1 dòng (giữ `role="banner"` và thông tin định danh hệ thống tương thích kiểm thử).
       - Phải:
         - Nút **Ghim nổi** (chỉ khi `isTauriDesktop()`).
         - Huy hiệu **Hạn mức độ mật** (`ClassificationBadge`, chữ đỏ nếu tài khoản có hạn mức `>= Mật`).
         - **Menu tài khoản thả xuống** (khi đã đăng nhập): hiển thị Avatar viết tắt + tên hiển thị; bấm mở gồm: thông tin vai trò, bộ chuyển đổi **Giao diện màu (Xanh Công Vụ / Xanh Ngọc & Giấy Ngà)**, nút **Đổi mật khẩu cá nhân**, nút **Đăng xuất**.
         - Khi chưa đăng nhập: nút chuyển nhanh giao diện (icon palette) + nút **Đăng nhập**.
    3. **Chân trang 2 dòng (`role="contentinfo"`):** giữ nguyên nội dung bản quyền & phiên bản hiện hành, căn gọn cuối cột chính.
  - Đẩy `activeTab` / `onTabChange` vào `AdminPortal` từ `App.tsx` (vẫn hỗ trợ dùng độc lập trong unit test `AdminPortal.test.tsx` khi không truyền prop).

---

### Phase 3: Nâng cấp Bố cục Các Trang Tra cứu & Phân tích

- [x] **Task U4: Tối ưu `frontend/src/pages/EvidenceChat.tsx` (Hỏi đáp có căn cứ)**
  - Bỏ tiêu đề lớn lặp lại ở đầu trang (đã có trên Topbar) để tăng không gian đọc thêm ~48px.
  - Chuẩn hóa bố cục 2 khung cân đối (`42% / 58%`, giữ nguyên thanh kéo `chat-split` hiện có):
    - Khung trái: header gọn (`Cuộc trao đổi hiện tại` + nút `Phiên mới`), bong bóng câu hỏi rõ tách biệt, composer ghim đáy với hàng chip hiển thị ngắn gọn phạm vi danh mục & ngày hiệu lực đang bật.
    - Khung phải: Khối **Tổng hợp kết quả** (nền `--color-evidence-bg`, viền `--color-evidence-border`, hiển thị `ClassificationBanner` / `ClassificationBadge` chữ đỏ khi chạm tài liệu mật + nút *Sao chép kèm nguồn*) phía trên; danh sách thẻ căn cứ `[1], [2]...` đồng nhất chiều cao/khoảng cách, badge hiệu lực + độ mật cùng 1 hàng, nút hành động gọn (`Xem bản gốc PDF`, `So sánh`).

- [x] **Task U5: Nâng cấp `frontend/src/pages/SearchPage.tsx` (Tìm kiếm văn bản)**
  - Chuyển bộ lọc từ dạng ẩn mặc định sang **Cột lọc cố định bên trái (`260px`)** trên desktop (vẫn giữ nút `Bộ lọc` để thu gọn/mở rộng và tự xếp dọc trên màn hình hẹp `< 980px`).
  - Hiển thị đủ bộ lọc theo thứ tự trực quan: **Độ mật** (với nhãn chữ đỏ cho `Mật`, `Tối mật`, `Tuyệt mật`), **Danh mục**, **Loại văn bản**, **Hiệu lực tại ngày**, **Phạm vi thời gian**.
  - Đổi cụm radio chế độ tìm kiếm thành **Segmented Control** 1 chạm, đi kèm bộ đếm kết quả ngay cùng hàng.
  - Đồng nhất thẻ kết quả `DocumentCard.tsx` theo cùng thiết kế với thẻ căn cứ ở màn hình Hỏi đáp.

- [x] **Task U6: Đồng nhất `DocumentComparePage.tsx`, `ConflictReviewPage.tsx` & các component hiển thị**
  - `DocumentComparePage.tsx`: gom thanh chọn Văn bản A ↔ Văn bản B + nút *So sánh* lên 1 thẻ header cân đối; đồng bộ nền diff thêm/xóa (xanh/đỏ dịu), nhãn độ mật chữ đỏ (`CompareDiffView.tsx`).
  - `ConflictReviewPage.tsx` & `ConflictFindingCard.tsx`: đồng nhất thẻ bộ lọc phạm vi quét, thẻ cảnh báo xung đột viền trái màu trạng thái, badge độ mật chữ đỏ và bảng tóm tắt thứ bậc rõ ràng.

---

### Phase 4: Nâng cấp Cổng Quản trị & Đồng nhất Toàn bộ Panel con

- [x] **Task U7: Tinh gọn `frontend/src/pages/AdminPortal.tsx` (đặc biệt Tài khoản & Phân quyền)**
  - Khi điều khiển từ Sidebar `App.tsx`, ẩn thanh `admin-subnav` ngang thừa (khi render standalone trong test thì vẫn hiển thị đầy đủ để không phá vỡ test).
  - Thiết kế lại tab **Tài khoản & Phân quyền**:
    - Cột trái: **Bảng danh sách tài khoản** toàn chiều rộng có **ô tìm nhanh** (lọc client theo tên/username/vai trò/độ mật), cột rõ ràng (*Họ tên & Tài khoản*, *Vai trò*, *Hạn mức mật* chữ đỏ nếu `>= Mật`, *Trạng thái*, *Thao tác*).
    - Cột phải (`340px` sticky): **Khung Tạo / Chỉnh sửa tài khoản** luôn gọn gàng bên cạnh danh sách (không phải cuộn dài xuống dưới).
    - **Loại bỏ khối "Đổi mật khẩu cá nhân" trùng lặp** trên trang này (đã chuyển vào Menu tài khoản ở Topbar, dùng chung cho mọi vai trò).

- [x] **Task U8: Đồng nhất giao diện các panel quản trị & phụ trợ còn lại**
  - Áp dụng chung bộ class chuẩn (`.ui-card`, `.ui-table`, `.ui-toolbar`, `.ui-segmented`, `.ui-drawer`, `.ui-empty`) cho:
    - `AdminDocumentManager.tsx`, `AdminDocumentDetail.tsx`, `DraftReviewPanel.tsx`
    - `EffectivityReviewPanel.tsx`, `ConflictTriagePanel.tsx`, `AuthorityRulesPanel.tsx`, `LabelReviewPanel.tsx`
    - `EmbeddingManager.tsx`, `ModelProfilesPanel.tsx`, `AssignmentsPanel.tsx`, `ProfileEditor.tsx`
    - `LoginPanel.tsx` (đồng bộ với 2 theme mới), `ChatAgentDock.tsx`, `DesktopOrb.tsx`, `PdfViewer.tsx` (giữ nguyên hiển thị PDF gốc, đồng bộ thanh công cụ với theme).

---

### Phase 5: Kiểm thử, Accessibility & Đồng bộ Tài liệu

- [x] **Task U9: Cập nhật & bổ sung bộ kiểm thử Frontend (`Vitest` + `ESLint` + `Vite build`)**
  - Cập nhật `frontend/src/theme/contrast.test.ts`: kiểm tra tự động WCAG AA (`>= 4.5:1`) cho **cả 2 theme** (`civic`, `archival`), Sidebar và **4 cấp độ mật** (xác nhận chữ đỏ cho `MAT`, `TOI_MAT`, `TUYET_MAT`).
  - Bổ sung `frontend/src/theme/themeStore.test.ts`: kiểm tra mặc định `civic`, chuyển sang `archival`, lưu và đọc lại từ `localStorage`.
  - Cập nhật `frontend/src/App.test.tsx`, `frontend/src/pages/AdminPortal.test.tsx`, `frontend/src/pages/SearchPage.test.tsx`, `frontend/src/components/ClassificationBadge.test.tsx`:
    - Kiểm chứng chuyển trang qua Sidebar, thu gọn Sidebar, mở Menu tài khoản, chuyển đổi giữa 2 kiểu màu ngay trong ứng dụng.
    - Kiểm chứng giữ nguyên phân quyền ẩn/hiện mục quản trị theo vai trò (`USER` không thấy nhóm Quản trị; `CURATOR` không thấy tab thẩm định mâu thuẫn).
    - Kiểm chứng bảng tài khoản lọc nhanh hoạt động đúng và không còn form đổi mật khẩu trùng lặp.
  - Chạy toàn bộ cổng kiểm tra trong `frontend/`:
    - `npm run lint` (`eslint src --max-warnings=0`)
    - `npm test` (`vitest run`)
    - `npm run build` (`tsc --noEmit && vite build`)

- [x] **Task U10: Cập nhật tài liệu thiết kế & trạng thái triển khai sau khi hoàn tất**
  - Cập nhật `.stitch/DESIGN.md`, `docs/implementation-status.md`, `docs/implementation-status.en.md` ghi nhận 2 bộ màu tùy chọn, quy chuẩn chữ đỏ cho độ mật và bố cục Sidebar + Topbar mới.
  - Kết quả kiểm định sau cùng (29/11/2026): `npm run lint` (`0` lỗi/cảnh báo), `npm test` (**26 file / 136 passed** gồm `contrast.test.ts` 7/7 cho cả 2 theme & 4 cấp độ mật và `themeStore.test.ts` 2/2), `npm run build` (`tsc --noEmit && vite build` thành công), `validate_no_literal_runtime_paths.py` đạt sạch.

---

## 4. Nguyên tắc an toàn khi triển khai (Không phá vỡ chức năng hiện có)

1. **Không đổi hợp đồng API / Backend:** Không sửa endpoint, schema hay logic bảo mật 4 cấp / RLS.
2. **Bảo toàn 100% logic phân quyền RBAC/Clearance trên UI:** Mọi điều kiện ẩn/hiện theo `canQuery`, `canCurate`, `canReview`, `isSysAdmin`, `isAuditor` và `userClearanceRank` giữ nguyên tuyệt đối.
3. **Tương thích Tauri Desktop & Orb (`#/orb`):** Giữ nguyên chế độ cửa sổ Orb (`DesktopOrb.tsx`), nút *Ghim nổi* và luồng đồng bộ `listenOrbWorkspaceSync`.
4. **Offline 100%:** Chỉ dùng font hệ thống hỗ trợ đầy đủ dấu tiếng Việt (`Segoe UI`, `system-ui`, `Arial`) và bộ icon `lucide-react` đã đóng gói cục bộ — tuyệt đối không nạp tài nguyên từ internet/CDN.
