**Language / Ngôn ngữ:** [Tiếng Việt](README.md) · English

English counterpart of `frontend/e2e/README.md`. The Vietnamese file is the original.

# Browser E2E — Search page (FICTIONAL (HƯ CẤU) fixture)

The script `search.e2e.mjs` opens `frontend/dist` with headless Chrome over CDP and uses a **same-origin** API fixture (fake data, labeled FICTIONAL (HƯ CẤU)). Playwright or Puppeteer is not required. It does not call an external network.

## Run

```powershell
cd frontend
# build before running (the script serves dist)
npm.cmd run build
npm.cmd run e2e:search
```

- Requirement: set `CHROME_PATH` to the installed Chrome executable (do not hardcode it in the code), Node >= 22 (global `fetch`/`WebSocket`).
- The script opens ports 127.0.0.1:8731 (static) and 127.0.0.1:9333 (CDP) by itself, and closes them when it finishes.
- Exit code 0 = pass; 1 = there is a failure. The JSON output includes `steps` and `failures`.
- This is a **UI/wiring** test with a FICTIONAL (HƯ CẤU) fixture. It is **not** the real backend plus approved administrative documents (văn bản). Do not use this result to claim search quality.
- Sync note (2026-12-02): `frontend/e2e/search.e2e.mjs` targets earlier topbar/CSS selectors (`.topbar-controls button`, `.user-pill`) and mock endpoints, and does not run in automated CI (no CI workflow directory is present in the repo).
