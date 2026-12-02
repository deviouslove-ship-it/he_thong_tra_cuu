**Language / Ngôn ngữ:** [Tiếng Việt](ADR-012-mandatory-lan-https-pdf-safety-and-web-only.md) · English

English counterpart of `docs/architecture-decisions/ADR-012-mandatory-lan-https-pdf-safety-and-web-only.md`. The Vietnamese file is the original.

# ADR-012 — Mandatory LAN HTTPS, read-only PDF active-content blocking (SHA-256 preserved), and removal of the Tauri desktop shell

- Date: 2026-11-29
- Status: Implemented
- Partially supersedes: the Windows Tauri 2 desktop shell / floating Orb provisions in ADR-000, ADR-004, ADR-011, and the handoff file (C.12 / D.5 S14 — later removed from repo; see [ADR-000](ADR-000.en.md)); completely replaces unencrypted HTTP operation in LAN Portable packages.

## 1. Context

Following 4-level security classification, PostgreSQL Row-Level Security, and `AES-256-GCM` source envelope encryption, three operational gaps needed closure before real LAN deployment:

1. LAN traffic still ran over plaintext HTTP, exposing login passwords, Bearer tokens, and `>= MAT` document payloads in transit.
2. Ingested PDFs needed protection against executable/active constructs (JavaScript, Launch, XFA) and strict `Content-Security-Policy` headers on PDF responses, **without rewriting original bytes** so immutable `SHA-256` evidence contracts, digital signatures, and embedded `Tr=3` OCR layers stay intact.
3. The Windows Tauri 2 desktop wrapper (`src-tauri/`) held no standalone business logic, had not been re-verified against recent features, and added Rust/WebView2 maintenance plus per-workstation installer rollout overhead.

## 2. Decision

1. **Mandatory HTTPS (TLS 1.2+) for all LAN deployments — no plaintext HTTP option**:
   - Added `backend/app/tls.py` (zero extra dependencies, calling OpenSSL `libcrypto` already bundled with Python) to provision and rotate a two-tier local LAN CA (`secrets\tls\evidence-local-ca.crt` + `server.crt`/`server.key`, ECDSA P-256) with full `SAN` coverage (`localhost`, hostname, `127.0.0.1`, `::1`, and all current LAN IPs). When the host's LAN IP changes or expiry is within 30 days, `server.crt` rotates under the same local CA so clients do not need to reinstall the CA.
   - Operators may supply an institutional PEM certificate pair via `EVIDENCE_TLS_CERTFILE` + `EVIDENCE_TLS_KEYFILE`; missing or invalid files fail startup rather than falling back to HTTP.
   - Added `EVIDENCE_REQUIRE_HTTPS` to `Settings` (locked in `$ReservedKeys` of LAN launchers) and a pure-ASGI FastAPI middleware (`_TransportSecurityMiddleware`, safe for SSE streams) returning `426 HTTPS_REQUIRED` for non-HTTPS requests while setting `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
   - Added `deploy/lan-portable/tools/Trust-LAN-CA.bat` so administrators can install the local CA into Windows Trusted Root Certification Authorities (or deploy via GPO).

2. **Read-only PDF active-content blocking (original bytes untouched) and PDF response CSP**:
   - Added `inspect_pdf_active_content()` in `backend/app/documents/provenance.py`, invoked inside `validate_pdf_bytes()` during intake/preview/draft creation.
   - Scans non-stream PDF structure plus bounded decompressed `/ObjStm` (`FlateDecode`) object streams and decodes PDF name hex escapes (`#XX`) to reject `/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, and dangerous `/OpenAction`/`/AA` targets (`/URI`, `/GoToR`, `/GoToE`, `/Named`, `/Sound`, `/Movie`, `/Rendition`) with `PDF_ACTIVE_CONTENT_FORBIDDEN` (`HTTP 422`), while permitting benign `/OpenAction /GoTo` page navigation.
   - Never mutates uploaded PDF bytes, never strips metadata, and never strips invisible `Tr=3` OCR layers, preserving `SHA-256` integrity and digital signatures.
   - Attaches `Content-Security-Policy: default-src 'none'; script-src 'none'; object-src 'self'; frame-ancestors 'self'` to every `application/pdf` response.

3. **Complete removal of the Windows desktop shell (`src-tauri/`) — 100% Web LAN**:
   - Deleted `src-tauri/`, `frontend/src/desktop/bridge.ts`, `DesktopOrb.tsx`, `ChatAgentDock.tsx`, `#/orb` / `isTauriDesktop()` / `alwaysOnTop` frontend branches, default `tauri://` CORS origins in `backend/app/config.py`, and `-LaunchDesktop` in `scripts/start-local-stack.ps1`.
   - All users and administrators access the system through a standard browser at `https://<LAN IP>:<port>/`.

## 3. Consequences

- Eliminates credential, Bearer token, and classified document exposure over LAN links.
- Blocks active/executable PDFs at intake without breaking `SHA-256` provenance, digital signatures, or OCR text layers.
- Eliminates Rust/Cargo/Tauri/WebView2 maintenance and centralizes upgrades on the LAN server.
