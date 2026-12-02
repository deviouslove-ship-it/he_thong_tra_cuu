# Browser E2E — Search page (HƯ CẤU fixture)

Script `search.e2e.mjs` mở `frontend/dist` bằng Chrome headless qua CDP và dùng một
fixture API **cùng origin** (dữ liệu giả, nhãn HƯ CẤU). Không cần Playwright/Puppeteer,
không gọi mạng ngoài.

## Chạy

```powershell
cd frontend
# build trước (script phục vụ dist)
npm.cmd run build
npm.cmd run e2e:search
```

- Yêu cầu: đặt biến môi trường `CHROME_PATH` trỏ tới Chrome đã cài (không hardcode trong mã), Node >= 22 (global `fetch`/`WebSocket`).
- Script tự mở cổng 127.0.0.1:8731 (static) và 127.0.0.1:9333 (CDP), đóng khi xong.
- Exit code 0 = pass; 1 = có failure; output JSON gồm `steps` và `failures`.
- Đây là test **UI/wiring** với fixture HƯ CẤU, **không** phải backend thật + văn bản approved; không dùng kết quả này để tuyên bố chất lượng tìm kiếm.
- Lưu ý đồng bộ (02/12/2026): `frontend/e2e/search.e2e.mjs` được viết cho layout topbar/selector cũ (`.topbar-controls button`, `.user-pill`, `/api/v1/search` cũ) và chưa chạy tự động vì repo không có thư mục CI workflow.
