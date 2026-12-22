# Hệ thống tra cứu (Vietnamese Document Lookup, Synthesis & Analysis)

**Language / Ngôn ngữ:** [Tiếng Việt](README.md) · English  
**Displayed version** `1.8.5 (14/12/2026)` · `© 2026 Tuấn Anh. Licensed under Apache-2.0.`

Grounded lookup, synthesis, regulation comparison, conflict review, and consistency verification for Vietnamese administrative and legal documents. One FastAPI backend, one PostgreSQL database, and a SHA-256-immutable document store serve the browser-based **User Portal** (Q&A, document search, document comparison, conflict and overlap review, report synthesis) and **Admin Portal** (the Windows Tauri desktop shell has been completely removed). All AI runs strictly in **local / allowlisted private-LAN (`LOCAL`) mode**, and LAN deployments enforce **mandatory HTTPS (TLS 1.2+)**.

This is the English counterpart of `README.md`. The Vietnamese file is the original.

### Q&A and document lookup · 22 December 2026

- Type a question and select **Tra cứu** or press **Ctrl + Enter**. Open **Bộ lọc** to change categories, document type, effective date or inclusion of expired documents. Submitting the question collapses the panel and keeps your choices.
- To locate a specific clause, enter the document number and provision, for example `31/2024/QH15 khoản 3 Điều 138`. Check the lookup date and verification status on the evidence card before applying a rule.
- [Q&A guide](docs/en/USER_ADMIN_AND_AI_GUIDE.md) · [Retrieval and effectivity checks](docs/search-v1-runbook.en.md)

### Web interface & packaging updated on 16 December 2026

The browser tab and sidebar show **Hệ thống tra cứu**. The footer identifies release `1.8.5 (14/12/2026)`. Check `MANIFEST.json` for any separately distributed Portable archive.

- Each workspace title renders **once** in the topbar (`<h1>`), removing duplicate heading banners from the page body. The desktop sidebar fits the application title and every role menu label on one line without truncation, and desktop layouts have been audited across `1024×768`, `1280×720`, `1366×768`, and `1920×1080` so no text or primary action button is clipped or hidden.
- In **Hỏi đáp**, start at the bottom of the question pane. **Câu hỏi mới** clears a submitted question while retaining the session history and any unsent draft. Narrow screens use separate question and result tabs.
- Navigation follows the signed-in roles. Reviewers see **Hiệu lực văn bản**. An auditor without the system administrator role opens **Nhật ký kiểm toán** directly.
- Added the **All-in-One Clean Portable** packager (`scripts/build-clean-portable.ps1` + `scripts/bootstrap_clean_portable.py`) and zero-dependency ASP.NET 4.x **IIS HTTPS 443 (SNI) & internal DNS** automation (`deploy/lan-portable/tools/setup_iis_dns.ps1` + `EvidenceReverseProxy.cs`), defaulting to `https://tonghop.p11.bca` with HTTP `80` → HTTPS `443` `301` redirect while coexisting safely with other IIS/Python services on the same Windows Server.
- [User and administration guide](docs/en/USER_ADMIN_AND_AI_GUIDE.md) · [UI plan and updates (Vietnamese)](docs/KE_HOACH_NANG_CAP_GIAO_DIEN.md) · [Chrome test report, 15 December](docs/KIEM_THU_GIAO_DIEN_CHROME_20261215.md)

## Run locally

On Windows, use `Mo-ung-dung-test.bat`, `Dung-ung-dung-test.bat` and `Khoi-dong-lai-ung-dung-test.bat` to start, stop and restart the test app. Keep `scripts/local-postgres.ps1` with the launcher. The local launcher checks whether PostgreSQL accepts connections before querying the database. While PostgreSQL is recovering, allow it to finish. If startup times out, inspect the log path reported by the launcher.

For the built web app in `frontend/dist`, run `.\ung-dung-test.ps1 -Action start` in PowerShell from the repository root and open the [test app](http://127.0.0.1:8000/). Use `-Action status` to check the service, `-Action stop` to stop it, or `-Action restart` to load backend changes. A web-only update requires a page reload.

### Development with a separate web server

Tools, runtimes and development data live under `E:\Programs\EvidenceRAG` (pass it with `-ProgramsRoot` or `EVIDENCE_PROGRAMS_ROOT`).

```powershell
$env:EVIDENCE_BOOTSTRAP_PASSWORD = "<bootstrap password, needed on the first run only>"
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs
```

The script starts PostgreSQL on `127.0.0.1:55432`, the backend on `127.0.0.1:8000` (`/health`), and the web app on `127.0.0.1:1420`.

If the application role is **not a superuser**, run once with a database admin account to create the two extensions before installing:

```powershell
$env:DATABASE_URL = "postgresql://postgres:<password>@127.0.0.1:55432/evidence"
python scripts/bootstrap_extensions.py
```

Migration reports `DB_EXTENSIONS_REQUIRED` with this instruction when `pgcrypto`/`vector` are missing; after the extensions exist, the application role normally runs migrations without superuser rights.

### Backend Python dependencies (install from the lock files)

Dependencies are declared in `backend/pyproject.toml`. Install the locked set as a whole into `EvidenceRAG\backend-venv`, including required `pypdf`:

```powershell
uv sync --project backend --extra dev --extra ocr
# or the hashed set pinned for Python 3.11:
uv pip sync backend/requirements-dev.lock
```

`backend/uv.lock` pins the whole dependency tree (including the `dev` and `ocr` extras). `backend/requirements-dev.lock` is the `uv pip compile --extra dev --generate-hashes --python-version 3.11` output. Both include **`pypdf`** (it pulls in no further packages) together with `pypdfium2`. `pypdf` is required: on PDF intake the backend reads text from form-widget appearances (the document number and issue date filled into blank header slots). Without `pypdf` those fields stay empty.

The offline and LAN packages (`scripts/package-portable.ps1`, `scripts/build-lan-portable.ps1`, `scripts/build-clean-portable.ps1`) do not install from PyPI. They copy `EvidenceRAG\backend-venv\Lib\site-packages` (or `backend\.venv\Lib\site-packages`) — that venv must already be installed from the lock files above — then check `import pypdf` before packaging. A package missing `pypdf` stops.

On the first run against an empty database, `scripts/seed_local_runtime.py` creates a trial category and four accounts that use the password `EVIDENCE_BOOTSTRAP_PASSWORD`; a password change is forced at first login:

| Account | Role | Used for |
|---|---|---|
| `admin` | `SYS_ADMIN`, `AUDITOR` | Categories, accounts, AI configuration, audit log |
| `curator` | `CURATOR` | Upload PDFs, create and submit drafts |
| `reviewer` | `REVIEWER` | Review, approve or reject drafts |
| `chuyenvien` | `USER` | Q&A and document search |

Sample business workflow: new accounts default to `all_categories = false` (at first bootstrap only `chuyenvien` is granted the initial seeded category); `curator` uploads files and submits drafts; `reviewer` (must be a different person) reviews and approves — a submitter cannot approve their own draft. In **Tài khoản & Phân quyền** (Accounts & Permissions), `admin` grants `curator` and `reviewer` either **Truy cập tất cả danh mục** (`all_categories`) or specific **Danh mục được tra cứu** (lookup categories), and grants `reviewer` **Danh mục được xác nhận hiệu lực (người duyệt)** (effectivity-confirmation categories).

When using a handed-over LAN Portable package that ships `Acount_Demo.md` at the archive root, change those demo passwords right after receipt or reset them in Admin Portal → **Tài khoản & Phân quyền** before real use. Clean packages built from `deploy/portable/` generate random initial passwords in `secrets\first-login.txt` instead.

### Ready-to-run package to copy to another machine (no installation)

The development machine builds a clean package that runs on any 64-bit Windows machine (even without Python, PostgreSQL or Node):

```powershell
.\scripts\package-portable.ps1 -ProgramsRoot E:\Programs -PackageDirectory <target folder> -Zip
```

Copy the folder (or zip) to the target machine and run `start.cmd`. On first run the package creates an empty database, a random database password and random initial passwords for the four accounts (printed on screen, saved in `secrets\first-login.txt`, change forced at first login). Access addresses (IP, host name) are detected at run time; ports and bind addresses are in `config\evidence.env`. This package enforces mandatory HTTPS (`https://<machine IP>:8000/`, TLS 1.2+) and provisions its own local CA in `secrets\tls\`. Operator guide: `README.txt` inside the package (source: `deploy/portable/`). The package contains no data or passwords from the development machine.

For the offline package with local models see [`deploy/lan-portable/README.en.txt`](deploy/lan-portable/README.en.txt) and [`deploy/windows/README.en.md`](deploy/windows/README.en.md).

#### All-in-One Clean Portable with Ollama, OCR & IIS HTTPS 443 (recommended for offline Windows Server)

To build a full self-contained clean package (Python 3.11, PostgreSQL 18.6 + pgvector, Ollama + 3 local models, Tesseract `vie+eng+osd`, built `frontend/dist`, `EvidenceReverseProxy.dll`, and 1-click Vietnamese `.bat` launchers), run:

```powershell
.\scripts\build-clean-portable.ps1 -OutputDirectory <target folder> -Zip
```

- **Clean first-boot bootstrap**: `scripts/bootstrap_clean_portable.py` applies all 31 migrations (`0001`–`0031`), seeds 31 standard Vietnamese categories, creates 4 starter accounts (`admin`, `curator`, `reviewer`, `chuyenvien` with forced password change on first login), registers and probes 3 ready local Ollama profiles (`ollama-qwen35-4b`, `ollama-qwen35-4b-ocr`, `ollama-qwen3-embed-06b`), configures 8 stage routes (including `report` at 120 s / 8,192 output tokens), and activates a 1,024-dim HNSW `embedding_indices` entry.
- **24/7 operation & safe coexistence**: run `Khoi_Dong_He_Thong.bat` or register Windows Scheduled Task `EvidenceRAG_Server` via `Cai_Dat_Chay_Tu_Dong.bat`. Default isolated ports (`PostgreSQL 55433`, `Ollama 21434`, `Backend HTTPS 8800`) avoid collisions with existing services on ports `8000` / `5432` / `11434`.
- **Automated IIS HTTPS 443 (SNI) & internal DNS**: run `Tu_Dong_Cau_Hinh_IIS_DNS.bat` as Administrator to provision a local IIS Root CA (`secrets\tls\evidence-iis-ca.crt`) and SAN server certificate, bind IIS Site `EvidenceRAG_System` / AppPool `EvidenceRAG_Pool` on **HTTPS 443 (SNI)** defaulting to `https://tonghop.p11.bca` (with HTTP `80` → HTTPS `443` `301` redirect), and preserve existing DNS zones and IIS sites. On LAN workstations, install `secrets\tls\evidence-iis-ca.crt` once (or run `tools\Trust-LAN-CA.bat` / push via GPO) to eliminate browser certificate warnings. See [`deploy/lan-portable/USER_GUIDE.en.md`](deploy/lan-portable/USER_GUIDE.en.md).

### Let others test over the LAN from the development machine (mandatory HTTPS web)

Users only need a **browser**: nothing to install on client machines.

```powershell
# First time, open PowerShell "Run as administrator" to open the firewall port (local network only):
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs -Lan -OpenFirewall
# Later runs, normal shell:
.\scripts\start-local-stack.ps1 -ProgramsRoot E:\Programs -Lan
```

The script provisions/rotates a local LAN CA and ECDSA P-256 server certificate matching the host's LAN IPs, enforces mandatory HTTPS (`EVIDENCE_REQUIRE_HTTPS=true`), and prints addresses like `https://<server IP>:8000/` plus the local CA path. The backend serves the built web app (`frontend/dist`) on the same origin; PostgreSQL stays on `127.0.0.1` only. Build the web app first if `frontend/dist` is missing. Paths come from the script location and `-ProgramsRoot`/`EVIDENCE_PROGRAMS_ROOT`; none is hard-coded.

The seed does not approve any document and creates no model profile. Re-running it does not reset passwords, permissions or approval state.

## Features

- **Grounded Q&A**: a two-pane screen, with the current session's question/answer history (RAM) on the left and parallel evidence cards on the right. **AI Overview** runs automatically in the left pane by default after each question (with semantic bolding of key document numbers, dates/deadlines, and figures, a verified-claim counter badge, clickable `[number · Article]` citation pills jumping directly to the right pane; controlled by the **Tự động tổng quan AI** toggle and automatically disabled whenever classified documents exceed the AI threshold), while the right pane provides **Tất cả / Nguồn AI viện dẫn** filtering. The composer includes a collapsible chip-based category picker and a direct **Loại văn bản** filter. Evidence cards paginate to fit the pane height and recalculate on resize; deterministic 5-intent Tier 1 summaries cover document lists, latest issuances, regulation overviews, amendment diffs, and figures/deadlines; "Open original" opens a PDF at the cited page or downloads the uploaded Word/TXT file; SSE supports stop/retry, and session memory stays in RAM only.
- **Read one PDF page in Q&A**: a USER can request the text of a specific page from the selected document. The system prefers extracted/reviewed text; when it is missing or the user explicitly requests a reread from the scan, only that page is sent to an assigned local Ollama vision profile. AI output is labelled as not manually verified and can be copied or checked against the original page; it does not edit the source, create vectors or become a verified citation. OCR AI is disabled by default and must be explicitly enabled by the operator.
- **Document search** (one page, built on comprehensive search G2): **Tìm theo nghĩa (toàn diện)** (uses approved `concept_terms` by default without LLM latency, plus per-query opt-in AI concept expansion), **Tìm đủ các từ** (all words), **Tìm chính xác cụm từ** (exact phrase); automatically extracts query intent (`QueryIntent`: document types, year, and *"mới nhất"* latest-first sorting), strips conversational prefixes (*"Hãy cho tôi xem…"*, *"Vui lòng tóm tắt…"*), filler words (*"ban hành"*, *"năm"* before 4-digit years, trailing interrogative *"không"*), filters `"Nơi nhận:"` distribution footers from ranking, matches short document numbers (`Luật 59/2014`, `Thông tư 56/2024`), parses `<doc_type> <date>` (`Nghị định 15/10/2024`, `Quyết định 22-11-2024`) as publication-date hints, boosts issuing-body + year metadata matches with bounded SQL budgets, and smart-trims >20-word queries to the top 20 significant terms; collapsible category picker, filters for document type, security classification (within clearance), effectivity date, time range, and opt-in **Bao gồm văn bản đã hết hiệu lực** (`include_expired`, off by default — excludes `repealed`/`replaced` documents and `repealed` clauses, only warns about hidden expired matches when an expired document actually matches the query, and keeps `suspended` clearly badged); grouped by document with deterministic pagination resilient to concurrent approvals; result cards include **So sánh** (Compare) and **Đề xuất báo hết hiệu lực** (Propose expiry report) shortcuts.
- **Document & version comparison**: 3 modes — two approved versions of the same document (including retired historical versions), bidirectional base vs. amending/supplementing document via `node_amendments` (`GET /api/v1/nodes/{node_id}/diff`), and two same-topic documents; provides deterministic diff and normative signals (quantities, deadlines, penalties, obligations/prohibitions), side-by-side or inline views, per-page original file access (`GET /api/v1/compare/nodes/{node_id}/original`), Markdown report export, and optional evidence-checked AI summary (`POST /api/v1/compare/summarize`).
- **Conflict and authority review** supports direct selection of 2–20 documents, topic search and scanning an authorized category. Narrow the selection if the category exceeds 20 documents. Reviewers assess potential conflicts, overlaps, exceptions and existing amendments before changing legal status.
- **Report Synthesis** supports **Kết hợp** (combined), **Kho hệ thống** (system corpus) and **Tệp máy tính** (local files). Browse by category, document type or publication dates without a question. The UI requests up to 100 candidates. A run uses 1–20 sources. Choose fast extraction or local AI and check the scope, units and citations. See the [user guide](docs/en/USER_ADMIN_AND_AI_GUIDE.md#report-synthesis-tổng-hợp--báo-cáo).
- **Admin Portal**: [Document management](docs/en/USER_ADMIN_AND_AI_GUIDE.md#document-management) supports search/filter, detail, version history, OCR edits, suspension and soft delete by permission. The portal also has source intake and review (31 centralized Vietnamese document types covering statutory, administrative, and Party records, category synchronization via `scripts/sync_vietnam_categories.py`, **Tải thêm bản nháp** pagination with `X-Total-Count`, plus two-step bulk **Xác nhận xử lý tất cả tác vụ mở** with empty-OCR-page warnings), **Categories** (streamlined 5-group color-coded layout with 38 synchronized Lucide icons across the app, responsive cards, hover or keyboard actions, `⋯` on touch or narrow screens, and default-off *Hide empty* / *Prioritize non-empty* switches), RBAC/ABAC accounts, **Effectivity** (`Hiệu lực văn bản`, shown to `REVIEWER` in the sidebar to mark/revoke open-ended whole-document expiry, search documents directly, and review user-submitted expiry reports), **Conflict triage** (`Thẩm định mâu thuẫn` tab shown in Admin Portal to `REVIEWER`; backend review endpoints also accept `CURATOR`/`REVIEWER` via `require_document_reviewer`, confirming/dismissing findings and optionally creating `draft` amendment proposals requiring separate approval in **Hiệu lực văn bản**), **Concept dictionary** (`Từ điển khái niệm`, `REVIEWER` proposes & approves legal abbreviations/synonyms with separation of duties), **Authority rules** (`Thứ bậc văn bản`, SYS_ADMIN manages `legal_authority_rules`), **AI models & Audit** (`Mô hình AI & Kiểm toán`, local/LAN profiles, per-stage assignment, connection checks, embeddings, auto-refreshing hash-chained audit log).
- **Document intake, dual-mode parsing & PDF safety**: PDF, Word (`.docx`, `.doc`) and TXT, parsed via dual-mode `tree_parser.py` (legal `Điều/Khoản/Điểm` mode plus conservative outline mode `Phần/I./1./1.1.` with soft splits for reports, plans, letters, and notices). Word/TXT are rendered into a text-layer PDF (same content, same result each time) so one citation path serves all formats; the original file is kept with its own hash (`document_versions.source_format`, `source_file_sha256`). Uploaded PDFs undergo a read-only structural scan that blocks active/executable constructs (`/JavaScript`, `/JS`, `/Launch`, `/RichMedia`, `/SubmitForm`, `/ImportData`, `/XFA`, dangerous `/OpenAction`/`/AA` targets) without rewriting original bytes (preserving `SHA-256`, digital signatures, and embedded `Tr=3` OCR layers); all PDF responses carry a script-blocking `Content-Security-Policy`. Scanned PDFs need OCR (Tesseract). Bulk import by folder tree: `scripts/import_official_corpus.py` (see [`test-data/README.en.md`](test-data/README.en.md); compatible with the `0019+` schema; the obsolete `--no-remote` flag has been removed).
- **AI (Local / LAN only)**: runs exclusively in `LOCAL` mode (Ollama, vLLM, llama.cpp, or OpenAI-compatible `/v1` services on loopback or LAN hosts allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`, with optional `EVIDENCE_LOCAL_AI_TOKEN` Bearer auth in server env), routed per stage (`answer`, `summarize`, `report`, `expand`, `relation`, `label`, `embedding`, `rerank`, `ocr`; `report` supports up to **8,192 output tokens** and **120 s timeout** per migration `0031`, falling back to `summarize`'s route when unassigned while preserving `report`'s own stage policy limits and `stage='report'` usage telemetry). Cloud AI APIs and API key stores have been removed. Stage `ocr` uses a local Ollama vision profile only (loopback) and its worker is disabled by default. The source has been verified with `qwen3.5:4b` (GGUF `Q4_K_M`), `qwen3-reranker:0.6b` (via `scripts/local_reranker_server.py --ollama-url`), and `qwen3-embedding:0.6b` (1,024 dimensions); active models remain configured in the Registry. In Q&A, the model picks at most 3 evidence items from verified evidence; in optional "Diễn giải AI" (`summarize`), each statement is verified in code against attached evidence; the model never writes verbatim quotes or citations. If the model fails or is slow, a chat turn still returns original evidence. Recommended models and hardware sizing: [`docs/ai-model-recommendations.en.md`](docs/ai-model-recommendations.en.md).
- **Expired-document separation & Article/Clause/Point effectivity relations**: across the entire app (Q&A, Search, AI interpretation, Document comparison/browsing/related recommendations, Conflict review, and Report Synthesis), wholly expired (`repealed` / `replaced`) documents and individually `repealed` clauses inside partially-expired documents are excluded by default while **Tạm ngưng hiệu lực** (`suspended`) documents stay visible with a clear badge ranked after active documents; users can opt in via **Bao gồm văn bản đã hết hiệu lực** (`include_expired`) or submit expiry reports for `REVIEWER`/`SYS_ADMIN` review (backed by partial indexes in migration `0028`). Supports proposed replacements, amendments, additions and repeals. An authorized reviewer confirms each relation and its item-level effective date. A replacement may carry an earlier effective date; as-of lookup applies that date. Unverified-effectivity warnings apply strictly to the **11 statutory document types** (`constitution`, `code`, `law`, `ordinance`, `decree_law`, `order`, `joint_resolution`, `decree`, `circular`, `joint_circular`, `decision`); `resolution`, `directive`, `consolidated`, and administrative/Party types omit unverified warnings while still warning if explicitly marked `REPEALED`/`REPLACED`/`SUSPENDED`.
- **Mandatory LAN HTTPS & 100% Web (`ADR-012`)**: all LAN deployments enforce HTTPS (TLS 1.2+) with HSTS and reject plaintext HTTP (`426 HTTPS_REQUIRED`), using either the auto-managed local LAN CA (`tools\Trust-LAN-CA.bat`) or an institutional PEM certificate pair; the Windows Tauri desktop shell (`src-tauri/`) has been completely removed.
- **Classification levels & access control**: 4 document classification ranks (`0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`) with clearance expiry, *No Read Up* filtering on every search/Q&A/comparison/conflict/effectivity channel, PostgreSQL `ROW LEVEL SECURITY`, `AES-256-GCM` encryption of stored source files, and a `EVIDENCE_MAX_AI_CLASSIFICATION_RANK` ceiling.

## Testing

- `Kiem-tra-hoi-dap.bat` runs local backend tests and static checks. Check the skipped tests before drawing conclusions about PostgreSQL.
- `Kiem-tra-va-dong-goi-web.bat` runs TypeScript, ESLint and Vitest, builds in staging and publishes assets before switching `index.html`. Retain `previous-index.html` and its assets for rollback. QA logs and staging output in `qa-local/` stay on the test machine.
- Use the following workflow with a dedicated test database.

```powershell
$pw = (Get-Content 'E:\Programs\EvidenceRAG\secrets\postgres-dev.password' -Raw).Trim()
$env:EVIDENCE_TEST_DATABASE_URL = "postgresql://evidence_dev_admin:$pw@127.0.0.1:55432/postgres"
.\scripts\verify.ps1 -ProgramsRoot E:\Programs
```

`verify.ps1` runs 13 checks covering dependencies, Ruff, mypy, pytest, source paths, architecture invariants, migration pairs, OpenAPI, two fixture suites and three frontend steps. PostgreSQL tests use temporary schemas and must run in CI. Use `scripts/benchmark_search.py` and `scripts/load_test_baseline.py` for load testing. The two HTTP smoke scripts are `scripts/smoke_app_runtime.py` and `scripts/smoke_compare_and_conflicts.py`.

## Documents

Original files are Vietnamese unless stated; English counterparts are listed.

| Document | Content | English |
|---|---|---|
| `AGENTS.md` | Minimal operational & invariant rules for developers and agents | – |
| [Query and evidence plan](docs/PHUONG_AN_NANG_CAP_TRUY_VAN_VA_CAN_CU.md) | Design and acceptance criteria | Vietnamese |
| [UI plan](docs/KE_HOACH_NANG_CAP_GIAO_DIEN.md) | Role-specific flows and acceptance criteria |
| [QA results for 2026-12-14](docs/KET_QUA_TRUY_VAN_VA_CAN_CU_20261214.md) | 15 cases, source checks, tested build and limitations | Vietnamese |
| `docs/TAI_LIEU_MO_TA_HE_THONG.md` | System description and document lifecycle | [`docs/en/SYSTEM_DESCRIPTION.md`](docs/en/SYSTEM_DESCRIPTION.md) |
| `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` | User and administrator guide, including Document management | [`docs/en/USER_ADMIN_AND_AI_GUIDE.md`](docs/en/USER_ADMIN_AND_AI_GUIDE.md) |
| `docs/search-v1-runbook.md` | Search and chat retrieval operations | [`search-v1-runbook.en.md`](docs/search-v1-runbook.en.md) |
| `docs/ai-model-recommendations.md` | Recommended local / LAN AI models | [`ai-model-recommendations.en.md`](docs/ai-model-recommendations.en.md) |
| `docs/openapi.json` | Canonical backend OpenAPI schema (`scripts/export_openapi.py --check`) | – |
| `deploy/lan-portable/README.txt` | Windows LAN Portable operator guide | [`README.en.txt`](deploy/lan-portable/README.en.txt) |
| `deploy/portable/README.txt` | Portable package operator guide | [`README.en.txt`](deploy/portable/README.en.txt) |
| `deploy/windows/README.md` | Windows deployment notes | [`README.en.md`](deploy/windows/README.en.md) |
| `deploy/r760-production/README.md` | Multi-worker Dell PowerEdge R760 production deployment templates (Vietnamese) | – |
| `configs/` | AI, deployment, policy templates | – |

## Layout

```text
backend/          FastAPI: authentication, RBAC/RLS, LAN TLS, source review, search, pipeline, migrations
frontend/         React + TypeScript: User Portal and Admin Portal (100% web)
evaluation/       Public corpus, search evaluation harness (FICTIONAL cases)
configs/          Configuration templates
deploy/           Windows notes, portable and LAN portable package sources
tools/            Egress check, hash, footprint
scripts/          verify, seed, stack start, benchmark, smoke
docs/             System description, user/admin guides, runbooks, AI recommendations, OpenAPI; docs/en for translations
```

## Safety principles

1. The agent only advises and is read-only; it has no tool that writes or approves business data.
2. ACL filtering happens in SQL for the user before candidates are taken; citations and PDFs are re-checked for permission and hash when opened.
3. Citations come from the approved `text_original`; the LLM writes neither citations nor clause IDs.
4. Local/LAN-only AI (`AI_OPERATING_MODE=LOCAL`, loopback or `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` `/v1`, `internal`/`restricted` privacy zones only); external cloud AI APIs are removed and document data never leaves the trusted network.
5. Separation of duties: `CURATOR` prepares/submits drafts; only a different `REVIEWER` can approve (`SELF_APPROVAL_DENIED`).
6. Session memory is never evidence; by default it lives in RAM only.
7. No Gold question set is used to score the AI (ADR-010): the AI only assists, the domain staff decide.

## License
© 2026 Tuấn Anh. Licensed under the Apache License, Version 2.0. See `LICENSE` and `NOTICE`.
