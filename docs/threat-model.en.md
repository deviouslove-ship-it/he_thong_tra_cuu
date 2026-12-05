**Language / Ngôn ngữ:** [Tiếng Việt](threat-model.md) · English

English counterpart of `docs/threat-model.md`. The Vietnamese file is the original.

# Threat model (P0 baseline)

## Authentication, Mandatory HTTPS Transport, Headers, and CORS

- Bearer Token authentication is required for every user session and every administrator session; `resolve_token` checks PostgreSQL directly in a single query (never cached away from DB → 0-second revocation, with `last_activity_at` updates throttled to 30 seconds).
- All LAN deployments enforce **mandatory HTTPS (TLS 1.2+)** (`EVIDENCE_REQUIRE_HTTPS=true`, with no plaintext HTTP fallback): launchers auto-provision/rotate a server certificate signed by a local LAN CA (`secrets\tls\evidence-local-ca.crt`) or validate a custom PEM pair; the backend rejects non-HTTPS requests with `426 HTTPS_REQUIRED` and sets `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
- The developer identity headers (`X-Principal-Id` and `X-Roles`) may be loaded into the CORS configuration only when the POC flag `DEV_ALLOW_IN_MEMORY_STORE=true` is on. In a standard or production environment, these two headers are removed entirely from the CORS allowlist, so that identity spoofing from the client is prevented absolutely. Default `tauri://` origins have been removed alongside the Tauri desktop shell (ADR-012).

## Documents and permissions

- 4-level security classification (`0 = THUONG`, `1 = MAT`, `2 = TOI_MAT`, `3 = TUYET_MAT`) and ACL must be enforced directly in SQL + PostgreSQL Row-Level Security (`ENABLE/FORCE ROW LEVEL SECURITY`, `app_current_user_id()`, `app_document_readable()`) before lexical search, vector search, rerank, cache, and citation (preventing leaks via Oracle probes, deduplication, document-number lookup, or amendment links).
- New accounts default to `all_categories = false` (lookup scoped to granted `category_acl` entries, except seeded `chuyenvien` at bootstrap); administrators may enable `all_categories = true` so the `authorized_categories` view expands access by clearance rank; per-document exceptions use `explicit_acl_only` + `document_acl`. Downgrading `clearance_rank` immediately revokes active sessions and `ResultSetStore` entries.
- `ALL_AUTHORIZED` is resolved again by the server against the current permissions and security clearance. The client does not send a permission wildcard.
- `SYS_ADMIN` does not implicitly have `rag.query`, or permission to read content or conversations; the **Thẩm định mâu thuẫn** Admin tab is shown only to `REVIEWER` (note: backend triage API routes use `require_document_reviewer` which also accepts `CURATOR`, and any created amendment remains a `draft` requiring `REVIEWER` approval under **Hiệu lực**).
- Newly stored PDF/original files use `AES-256-GCM` Envelope Encryption (`enc_version = 0` backwards-compatible); in-RAM PDF byte caching (`_PublicPdfCache`) is strictly restricted to `classification_rank = 0` (`THUONG`) documents and never caches `>= MAT` files. Sessions touching `>= MAT` documents are forced `ephemeral` (not persisted to DB) and sensitive evidence/prompts are redacted from logs.
- Hash-chained audit logging uses `AuditBatchWriter` (transactional group-commit preserving the SHA-256 chain); queries/access touching `classification_rank >= 1` documents enforce **fail-closed** durable auditing (`503 AUDIT_UNAVAILABLE` on commit failure).

## External sources and PDF active-content control

- An import URL goes only through a verified domain allowlist. DNS and redirects must be checked again, and private or local networks are blocked.
- An upload is checked for magic bytes, real MIME type, PDF structure, quota, **active/executable PDF constructs** (`/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, dangerous `/OpenAction`/`/AA` targets — including `#XX` hex-escape decoding and bounded `/ObjStm` `FlateDecode` inspection), and SHA-256 before an immutable version is created (without altering original bytes so SHA-256, digital signatures, and `Tr=3` OCR layers stay intact).
- Every `application/pdf` response carries `Content-Security-Policy: default-src 'none'; script-src 'none'; object-src 'self'; frame-ancestors 'self'` and `X-Content-Type-Options: nosniff`.

## LLM, runtime, and local/LAN endpoint policy

- The system operates strictly in `LOCAL` mode (`AI_OPERATING_MODE=LOCAL`; `Settings.validate_runtime()` rejects any other value, and privacy zones are limited to `internal` and `restricted`). External cloud AI APIs and remote egress are completely eliminated (`AI_LOCAL_ENDPOINT_DENIED`).
- Only loopback addresses (`localhost` / `127.0.0.1` / `::1`) or private-LAN URLs explicitly allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` on `/v1` are accepted. `localhost` connections resolve directly to `127.0.0.1` to prevent DNS rebinding.
- No AI API keys are stored in the database, encrypted key files, or entered in the UI. When a local/LAN model server requires Bearer authentication, the backend reads a single optional environment variable `EVIDENCE_LOCAL_AI_TOKEN` (`EndpointPolicy.local_ai_token`, `repr=False`), which never enters prompts, logs, audit records, or API responses.
- Model-connection error logs are redacted: they record only the error code or exception class name and never expose the endpoint or authentication headers.
- AI selection of evidence (căn cứ) is protected by its own timeout (70% of the query timeout). On congestion, delay, or a network error, the system degrades gracefully and never crashes or blocks the query flow.
- PDF content is placed in the data region, not in the instructions.

## Memory and deletion

- Incognito and session/result `StateStore` data live in RAM only with a configured TTL, never written to a durable database, log, or disk cache (multi-worker deployments using `EVIDENCE_STATE_STORE_URL` require RAM-only Valkey/Redis with `save ""` and `appendonly no`).
- When the user logs out or navigates away, the frontend sends a session-cancel signal and clears RAM immediately.
- Deleting one memory item invalidates the older turns, so that context integrity is preserved.
- When the TTL expires or the session is deleted, the SSE stream sends an explicit error event (`turn_error: SESSION_EXPIRED`) instead of disconnecting silently.
- Restore must replay the deletion ledger before the service is opened.

## Not yet closed

- There is not yet an integrated attack test on the target Windows machine, an operative firewall rule, a secret scanner, a production CSP, or evidence of a clean restore.
