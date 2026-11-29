# Evidence RAG — Visual Design System

## 1. Typography & Vietnamese Diacritics Integrity
- **Primary UI & Reading Font (`--font-body`, `--font-reading`)**: `"Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif`
  - Chosen specifically to guarantee 100% precomposed Vietnamese glyph coverage (`ấ, ầ, ẩ, ẫ, ậ, ố, ồ, ổ, ỗ, ộ, ớ, ờ, ở, ỡ, ợ, ứ, ừ, ử, ữ, ự, đ`) on Windows regardless of the OS ANSI/OEM codepage, preventing CJK fallback glyph splitting.
- **Monospace (`--font-mono`)**: `"Cascadia Mono", "Consolas", monospace` for SHA-256 hashes, document codes, usernames, and trace IDs.

## 2. Selectable Color Themes (`src/theme/tokens.css`, `src/theme/themeStore.ts`)
Users switch themes directly from the Topbar account menu (or quick theme toggle before login); preference is persisted in `localStorage` (`evidence_rag_theme`) and applied to `html[data-theme]` before React mounts:
- **Theme 1 — Xanh Công Vụ (`data-theme="civic"`, default)**:
  - Sidebar `#0f2744` (`active` `#1e40af`), Action `#1d4ed8` (hover `#1e40af`), Canvas `#f4f6f9`, Surface `#ffffff`, Muted `#eef2f7`, Text `#0f172a` / `#475569`, Border `#dde4ee`.
- **Theme 2 — Xanh Ngọc & Giấy Ngà (`data-theme="archival"`)**:
  - Sidebar `#12352c` (`active` `#0f766e`), Action `#0f766e` (hover `#115e59`), Canvas `#f6f5f0`, Surface `#ffffff`, Muted `#eeece3`, Text `#1a2421` / `#4a5954`, Border `#e1ded2`.
- **Classification Colors (consistent red text across both themes for secret levels)**:
  - `THUONG (0)`: `#475569` on `#f1f5f9` (border `#cbd5e1`)
  - `MAT (1)`: `#b91c1c` (red) on `#fef2f2` (border `#fca5a5`)
  - `TOI_MAT (2)`: `#991b1b` (dark red) on `#fee2e2` (border `#f87171`)
  - `TUYET_MAT (3)`: `#7f1d1d` (deep red bold) on `#fecaca` (border `#dc2626`)
- **Semantic Status**: Verified `#047857` / `#ecfdf5`, Warning `#92400e` / `#fffbeb`, Danger `#b91c1c` / `#fef2f2`. All pairs are automatically tested for WCAG `>= 4.5:1` in `src/theme/contrast.test.ts`.

## 3. Desktop Multi-Viewport Layout Architecture
- **Collapsible Left Sidebar (`248px` / `68px`, persisted in `localStorage`)**: Unifies **Tra cứu & Phân tích** and RBAC-scoped **Quản trị & Kiểm duyệt** navigation into one clean vertical hierarchy; slides in as an overlay drawer on `< 980px`.
- **Minimal Sticky Topbar (`58px`)**: Displays system name + active page breadcrumb, clearance `ClassificationBadge`, desktop `Ghim nổi` toggle (Tauri), and an Account Dropdown Menu (role summary, 2-theme switcher, *Đổi mật khẩu cá nhân*, *Đăng xuất*).
- **Search Workspace**: Sticky `272px` left filter rail (collapsible) + right search bar with segmented mode control and results list.
- **Admin Users Workspace**: 2-column layout with full-width quick-filterable users table on the left and a sticky `390px` create/edit panel on the right.
- **Floating Chat Agent Dock / Desktop Orb**: Preserves `#/orb` standalone Tauri Orb and workspace sync.
