# Hệ thống tra cứu — Windows Web LAN Portable: Complete User Guide

**Language / Ngôn ngữ:** English · Tiếng Việt: `HUONG_DAN_SU_DUNG.vi.md` (same folder)

This guide accompanies the **Windows Web LAN Portable** package (source version `1.8.5`, checked against current source 2026-12-16) and describes startup, IIS HTTPS `443` setup, login, USER and ADMIN usage, document management, OCR, Local/LAN AI model configuration, backup/restore, and troubleshooting. Button names follow the Vietnamese interface of the current build, with English glosses where helpful. Perform administration, model changes, restore, or configuration changes only with permission and after understanding their impact. The system supports lookup only: AI output always requires expert verification and never replaces approved source documents.

> This guide applies to both the **All-in-One Clean Portable** build (`scripts/build-clean-portable.ps1` — clean first-boot DB with 31 categories and 4 starter accounts, plus IIS HTTPS `443` SNI) and pre-seeded (`seed\`) LAN packages. Always check `MANIFEST.json` in the delivered archive for the exact packaging mode, bundled models, and sizes.

## Contents

0. [This Portable package (read first)](#0-this-portable-package-read-first)
1. [Log in and look up](#1-log-in-and-look-up)
2. [Ingest, OCR and review sources](#2-ingest-ocr-and-review-sources) · [Document management](#document-management)
3. [Categories, accounts and audit](#3-categories-accounts-and-audit)
4. [Configure Local / LAN AI](#4-configure-local--lan-ai)
5. [AI assignment and embedding](#5-ai-assignment-and-embedding)
6. [Local models for offline Portable](#6-local-models-for-offline-portable)
7. [Start, stop, back up and restore](#7-start-stop-back-up-and-restore)
8. [Troubleshooting](#8-troubleshooting)
## 0. This Portable package (read first)

**What is inside.** The web interface, the FastAPI server, PostgreSQL + pgvector (database, indexes, vectors), the original document store (file names are the SHA-256 of their content), Tesseract OCR (`vie`, `eng`, `osd`), Ollama and two local AI models (`qwen3.5:4b` for interpretation/expansion/labelling/relations and single-page OCR AI, `qwen3-embedding:0.6b`, 1024 dimensions, for semantic search). It runs fully offline; no need to install Python, PostgreSQL, Ollama, Tesseract or Node.js. Client machines only need a browser.

**Server requirements.** Windows 10 / Windows Server 2016 or later, x64, PowerShell 5.1. Reserve space for the full package, restored database and backups; check the actual sizes in `MANIFEST.json`. RAM and latency must be measured with the model and intended workload; the previous 8 GB baseline has not been confirmed for `qwen3.5:4b`. Administrator rights are not needed to run.

**Quick start.**
1. Extract the WHOLE ZIP archive (with Windows Explorer or 7-Zip) into a short ASCII folder on any drive (do not run inside the archive).
2. Double-click **Khoi_Dong_He_Thong.bat** (or **Start-Server.bat**). The window checks the components, provisions/validates mandatory HTTPS certificates, starts PostgreSQL (`55433`), Ollama (`21434`, supporting both `manifests` and `manifests-v2`), and the HTTPS web server (`8800`), then prints `https://<LAN IP>:8800/`.
   - **Clean Portable package (no `seed\` folder):** the first run invokes `scripts\bootstrap_clean_portable.py` to apply all 31 migrations, seed 31 standard Vietnamese categories, create 4 starter accounts (`admin`, `curator`, `reviewer`, `chuyenvien` — initial password written to `secrets\first-login.txt`, forced change on first login), register/probe 3 local Ollama profiles (`ollama-qwen35-4b`, `ollama-qwen35-4b-ocr`, `ollama-qwen3-embed-06b`), set 8 stage routes, and activate a 1,024-dim HNSW index (recording completion in `data\.clean-bootstrapped`).
   - **Pre-seeded (`seed\`) package:** the first run takes 1–3 extra minutes to restore the database from `seed\` and compare every table; documents, OCR, vectors, and indexes are kept intact.
3. **Optional IIS HTTPS 443 setup (Windows Server):** run **Tu_Dong_Cau_Hinh_IIS_DNS.bat** as Administrator to register Scheduled Task `EvidenceRAG_Server`, create the local IIS Root CA (`secrets\tls\evidence-iis-ca.crt`) and SAN server certificate, bind IIS Site `EvidenceRAG_System` on **HTTPS 443 (SNI)** defaulting to `https://tonghop.p11.bca` (with HTTP `80` → HTTPS `443` `301` redirect), and preserve existing DNS zones and IIS sites.
4. Send `https://tonghop.p11.bca` (IIS) or `https://<LAN IP>:8800/` (direct) to LAN users. To remove browser certificate warnings on client machines, install `secrets\tls\evidence-iis-ca.crt` (IIS) or `secrets\tls\evidence-local-ca.crt` (direct `:8800`) once into **Trusted Root Certification Authorities**, or run `tools\Trust-LAN-CA.bat` as Administrator / deploy via GPO. The package **never opens a firewall port by itself** (use `tools\Allow-LAN-Firewall.bat` for direct `:8800`).
5. Stop with **Dung_He_Thong.bat** (or **Stop-Server.bat**); it stops only the processes started from this folder and does not affect other PostgreSQL/Ollama/Python/IIS services on the machine.

**Folders.** `app\` (web and backend), `runtime\` (Python, PostgreSQL, Ollama, Tesseract), `models\ollama\` (AI models), `iis_site\` (ASP.NET 4.x Reverse Proxy `EvidenceReverseProxy.dll` + `web.config`, when packaged with IIS), `data\documents\` (original documents), `data\postgres\` (database, created on first run), `seed\` (present only in pre-seeded packages), `config\evidence.env` (settings, 7.6), `secrets\` (randomly generated DB password, TLS private keys, and `first-login.txt`; never share), `logs\`, `backups\`, `tools\`.

**Accounts in the package and per-category permissions (ABAC).**
- **Clean Portable (`bootstrap_clean_portable.py`):** initializes 4 accounts — `admin` (`SYS_ADMIN`, `AUDITOR`), `curator` (`CURATOR`, `USER`), `reviewer` (`REVIEWER`, `USER`), and `chuyenvien` (`USER`) — with 31 standard Vietnamese categories; the initial password is saved in `secrets\first-login.txt` and must be changed on first login.
- **Pre-seeded (`seed\`) package:** contains 5 demo accounts (credentials in `Acount_Demo.md` if supplied with a test archive; change immediately before real use):

| Account | Role | Category permissions |
|---|---|---|
| `chuyenvien` | USER (Q&A, search) | Look-up on all 9 categories |
| `curator` | CURATOR + USER (ingest, edit drafts, OCR, submit for review; Q&A, search) | Look-up on all 9 categories |
| `reviewer` | REVIEWER + USER (approve, confirm effectivity; Q&A, search) | Look-up on all 9 categories and effectivity confirmation (`can_review`) on all 9 categories |
| `admin` | SYS_ADMIN + AUDITOR | System administration and audit; has no USER role and no category grant, so it does not by itself read document content |
| `ocr_tester` | USER (OCR test account) | Look-up on all 9 categories |

The nine categories: Law, Decree, Circular, Joint circular, Decision, Directive, Other document types, Unreviewed test material (PUBLIC_PDF_TEST) and OCR test (THU_NGHIEM_OCR). The last two hold test data that is not verified for business use. A reviewer cannot approve a draft they prepared themselves. The two-role accounts (`curator`, `reviewer`) can open both the user pages (Q&A, search, open original) and the Admin Portal; what a user can see is always decided by the granted categories (ABAC), and an administrative role does not grant read access by itself. Permissions can be changed in Admin Portal → Accounts & Permissions. Old login sessions are not carried into the package.

**Data in the package.** 105 documents, 7,447 passages with vectors (qwen3-embedding:0.6b, 1024 dimensions), 1,566 source pages, 191 original document files. No Gold question set is used to score the AI (ADR-010); the AI only assists and the domain staff decide. Do not use this package to claim accuracy or deployment readiness.

**OCR in the package.** The bundled Tesseract in `runtime\tesseract` is used automatically by the backend (languages `vie+eng`); nothing to install or configure. Per-page and per-PDF timeouts are set with `EVIDENCE_OCR_PAGE_TIMEOUT_SECONDS` and `EVIDENCE_PDF_TIMEOUT_SECONDS` in `config\evidence.env`. The OCR page-review procedure is in section 2.

**AI mode.** Runs in `LOCAL` mode only: all AI processing runs locally via the bundled Ollama (or an allowlisted LAN model server); no data leaves the local network.
## 1. Log in and look up

**Finding your workspace.** The tab and sidebar say **Hệ thống tra cứu**. Each role adds its own menu items. On narrow screens, open the navigation menu and choose a page. Close it with **Đóng menu** or Escape. The desktop sidebar keeps its own setting.

**Starting a question.** Type at the bottom of **Hỏi đáp**. Use **Chọn danh mục** to narrow the scope, then **Xong** to close the picker. On narrow screens switch between **Hỏi đáp** and **Kết quả**. After a query, **Câu hỏi mới** deselects the result and clears the submitted text. It preserves a different unsent draft and the current filters. Select a past question to reopen its result.

1. Open the address from the operator in a browser, choose **Đăng nhập** (Log in), enter the account and password you were given. If asked, use **Đổi mật khẩu** (Change password) first. Do not share accounts.
2. In **Hỏi đáp có căn cứ** (Grounded Q&A), enter a clear question with the document number and Article if known, and send it. By default, wholly expired (`repealed`/`replaced`) documents and repealed clauses are excluded while **Tạm ngưng hiệu lực** (`suspended`) documents stay visible and clearly badged; check **Bao gồm văn bản đã hết hiệu lực** in the scope bar when needed. Users can also submit **Đề xuất báo hết hiệu lực** on any document card for `REVIEWER`/`SYS_ADMIN` triage. You can stop or retry a running turn. Read the answer and each document card, the Article/Clause label, the excerpt and the effectivity. "Not found" means no suitable evidence in the current scope and store; it does not prove the rule does not exist.
3. Choose **Xem tất cả kết quả tìm kiếm** to transfer the question to **Tìm kiếm văn bản**, or enter text, a document number or a date. Choose **Tìm theo nghĩa (toàn diện)** (by meaning), **Tìm đủ các từ** (all words) or **Tìm chính xác cụm từ** (exact phrase). Meaning-based search offers **Mở rộng thêm khái niệm bằng AI (chậm hơn)** for optional AI expansion. Use **Bộ lọc tra cứu** to select categories, document type, classification, publication date bounds, effective date, time range and whether to include expired documents. Click **Tìm kiếm**. Once results appear, use **Trạng thái hiệu lực** (effectivity) and **Trạng thái xác minh** (verification). Changing either returns to the first page. A new search clears both.
4. In **Hỏi đáp có căn cứ** (Grounded Q&A), **AI Overview** runs automatically in parallel in the left pane by default (controlled by **Tự động tổng quan AI** and automatically disabled above the AI classification ceiling); in search results or when auto-run is off, choose **Diễn giải AI** (AI interpretation) to synthesize from suitable evidence. Read the parts lacking evidence, warnings and linked sources; use **Diễn giải tiếp** (Continue interpreting) if offered. Statements checked automatically still need verification against the original document before use.
5. Choose **Mở văn bản gốc** (Open original) on an evidence card. A PDF opens separately at the source page; Word/TXT downloads the original file. A refusal does not mean the file was deleted: the session, permission, source state or integrity check may have failed.
**Reading citations.** “Trích đoạn liên quan” provides context. For direct evidence, check the subject and scope in the sentence or provision containing the figure. Relevance and verified legal status are separate. Check effectivity before relying on an unverified provision.

### Report Synthesis (Tổng hợp & Báo cáo)

1. Open **Tổng hợp & Báo cáo**. Choose **Kho hệ thống** (system corpus), **Tệp máy tính** (local files) or **Kết hợp** (combined). A run uses 1–20 sources, including temporary uploads.
2. In **Kho hệ thống**, use **Tìm nguồn phù hợp** to find sources in either of two ways.

   - Leave the request blank and select at least one category, document type or publication date bound (**Ban hành từ ngày** or **Ban hành đến ngày**). An effective date or the option to include expired documents alone is insufficient for a blank request.
   - Enter at least two characters to search by question. Specify the indicator, entities and reporting period. Expand ambiguous abbreviations. A publication date can differ from the reporting period.

3. Review the checked items. The UI requests up to 100 candidates. Narrow the filters or select manually if there are too many candidates for the remaining slots or insufficient evidence to select automatically. For example, if 27 reports are found, select only those needed for the calculation.
4. In local or combined mode, add PDF, DOCX, DOC, TXT, XLSX or CSV files. The limit is 25 MiB per file and 64 MiB per upload request including multipart overhead. Temporary data is held in RAM per account with a default 60-minute lifetime. Logout clears that account’s temporary uploads and report history on the serving process. Save any required results before signing out.
5. Enter a request of 3–1,500 characters to run the report. Select **Trích xuất nhanh** for extraction without AI or **AI cục bộ** for local AI with optional **Đề xuất phương án (AI tham khảo)**. Check the source count and estimated duration, then select **Bắt đầu tổng hợp**. Use **Dừng** to stop a running job. Duration depends on hardware and input.
6. Read **Trả lời nhanh** and check the formula, scope, period and units. Missing periods or approximate figures can prevent an exact difference. **Khớp nội dung nguồn** reports an automated check. Select a citation to inspect its excerpt. System sources with a viewer link offer **Mở PDF gốc** or **Tải tệp gốc**. Compare temporary uploads with your local originals. Use **Sao chép báo cáo** to copy Markdown.

### Read one PDF page from Q&A

After a lookup, select a turn containing the source document and enter “Cho tôi nội dung text trang 17 của văn bản này”, or identify the document by title/number. Select the intended document if several match. “Trang 17” means PDF page 17; a request for printed page 17 requires confirmation of the corresponding PDF page.

The system returns the approved extracted text of that page when available, without calling a model. If text is missing, or the request explicitly says “Đọc lại từ ảnh trang 17 của văn bản này”, only the selected page image is sent to local OCR AI. The results pane labels it **AI read from image — not manually verified** and preserves warnings/unreadable regions. Use **Sao chép nội dung trang** (Copy page text), **Mở trang gốc** (Open original page), or **Hủy đọc trang** (Cancel page read) while waiting. **Dừng** (Stop), clearing temporary data and logout also cancel the tracked task. AI results expire after one hour; they do not change sources, create vectors or become verified citations. Corpus corrections require the separate admin proposal and review workflow.

### Document comparison (upgraded source)

1. Open the **So sánh văn bản** (Document comparison) tab, click **So sánh** (Compare) on a search result card, or click **So sánh chi tiết 2 văn bản này** from a conflict finding card.
2. Choose **So sánh phiên bản** (versions), **So sánh gốc – sửa đổi/bổ sung** (base and amendment) or **So sánh 2 văn bản cùng chủ đề** (same topic). Filter the picker by category, document type or keyword. **Bao gồm văn bản đã hết hiệu lực** includes expired documents in the picker and related suggestions for side B. Use **Tải thêm** for more items. Choose the versions or documents, optionally set **Hiệu lực tại ngày**, then click **So sánh**.
3. Filter by changed items or impact level, switch between **Song song (2 cột)** and **Gộp dòng (Inline)**, open original files via **Mở gốc vế A** / **Mở gốc vế B**, or copy Markdown. **Tóm tắt bằng AI** is optional and flags unverified claims as **Cần thẩm định**.

### Conflict review (upgraded source)

1. Open **Rà soát mâu thuẫn** (Conflict review), choose **Chọn trực tiếp 2–20 văn bản**, **Tìm nhanh theo chủ đề** (topic quick-search), or **Quét theo 1 danh mục**, and apply optional filters (document type, content group, as-of date, include expired/replaced).
2. Filter findings if needed (*Chờ rà soát*, *Đã xác nhận*, *Đã bỏ qua*, *Đã tạo đề xuất sửa đổi (nháp)*); **Bổ sung phân tích AI** is off by default and when enabled runs in the background queue using local AI only. The detector filters standard document boilerplate automatically. A draft amendment proposal still requires review.
3. Monitor or cancel running scans, filter findings, inspect verbatim quotes and original links, and review the advisory **Đánh giá thứ bậc hiệu lực tham khảo** block (human verification is always required).

## 2. Ingest, OCR and review sources

These sections appear according to the `CURATOR`/`REVIEWER` permissions granted (**Thẩm định mâu thuẫn** in Admin Portal is shown only to `REVIEWER`).

1. Go to the Admin Portal → **Tài liệu & Duyệt nguồn** (Documents & source review). In **Nhập văn bản nguồn** (Import source document) choose a PDF, DOC, DOCX or TXT file; enter the title, document type, number and an official HTTPS link if any. For many files, check each item before creating drafts; the system processes them one at a time, lets you stop and retry the unsuccessful ones. If the result is unclear after a lost connection, check the queue before sending again.
2. Choose **Tạo bản nháp** (Create draft), then **Mở PDF & rà soát** (Open PDF & review) to see the content and tasks. Edit/check metadata, the original, pages and warnings. If needed, press **Trích xuất lại PDF gốc** (Re-extract original PDF) when you have permission and OCR is configured; never assume OCR text is correct.
3. For scanned PDFs, the reviewer opens each page in the review screen, compares OCR text and warnings with the page image, then confirms. Do not confirm a page that is unreadable or wrong; configure OCR and re-extract, or reject the draft as appropriate. Even approved OCR text must be compared with the image when used.
4. The editor chooses **Gửi duyệt** (Submit for review). A different reviewer opens the pending draft queue (with **Tải thêm bản nháp** pagination beyond 50 drafts), resolves open tasks individually or via **Xác nhận xử lý tất cả tác vụ mở**, chooses the applicable categories (grouped into 5 color/icon groups with quick search) and enters review notes. Press **Phê duyệt & Phát hành** (Approve & Publish) when conditions are met, or **Từ chối** (Reject). Byte-identical files are blocked; content-duplicate warnings need to be considered.
5. Go to **Hiệu lực văn bản** (Effectivity) to review effectivity proposals, relations, labels, and the **User expiry reports** queue where permitted (`REVIEWER` on granted categories); authorized staff can directly mark/revoke open-ended whole-document expiry here or from **Chi tiết văn bản**. An unverified proposal is not a conclusion about legal effectivity.
6. Go to **Thẩm định mâu thuẫn** (Conflict triage — shown in Admin UI only to `REVIEWER`; backend `require_document_reviewer` also permits `CURATOR`) to **Xác nhận** or **Bỏ qua** findings and optionally check **Tạo đề xuất sửa đổi (bản nháp)**; generated records stay in **draft** status until approved by `REVIEWER` in **Hiệu lực**.
7. As **SYS_ADMIN**, open **Thứ bậc văn bản** (Authority hierarchy rules) to inspect the 36 seeded Vietnamese rules (with synchronized doc-type icons & quick filter), add new rules, or **Sửa** existing rules by document type and issuing-body regex pattern (lower `authority_rank` means higher authority).

### Document management

1. Open **Admin Portal → Quản lý văn bản** (Document management). Search by number or title, or filter by type, issuing body, date, processing status, effectivity and lookup status. Press **Áp dụng bộ lọc** (Apply filters).
2. Choose **Chi tiết** (Details) to see metadata, categories and versions. With read permission, open the original file, move between OCR pages, view Article/Clause/Point and the number of items already embedded in the serving index. Open **Lịch sử xử lý** (Processing history) for recent actions.
3. A CURATOR may use **Sửa thông tin** (Edit information, then **Lưu thông tin**), **Sửa chữ OCR** (Edit OCR text of a scanned page, then **Lưu sửa OCR**), **Đọc lại trang này bằng OCR AI** (run single-page local vision OCR via Ollama `qwen3.5:4b`, review the diff before clicking **Áp dụng đề xuất vào bản nháp**; approved versions remain untouched and require independent REVIEWER confirmation) or **Xử lý lại từ tệp gốc** (Reprocess from the source file, then **Xác nhận xử lý lại**). Reprocessing runs the configured extractor/OCR and returns the result to draft. After approval or rejection, the action creates a new draft version. Use **Thêm phiên bản từ tệp mới** (Add version from a new file) to attach a new PDF, Word or TXT to the same document, then choose **Tạo phiên bản nháp** (Create draft version). Verify the file's information before submitting for review.
4. In the document record choose **Gửi duyệt** (Submit), or select several drafts in the list and choose **Gửi duyệt các bản đã chọn** (Submit the selected), confirming with **Xác nhận gửi duyệt**. Check each result. A different REVIEWER opens the pending version, chooses **Mở PDF và thẩm định** (Open PDF and review), views the source file, resolves tasks and re-confirms each edited OCR page. Enter a reason, then choose **Phê duyệt phiên bản** (Approve version) or **Từ chối phiên bản** (Reject version). Assigned categories are kept. The reviewer needs approval permission on all assigned categories. If a "version changed" message appears, reload the detail and continue. The previously approved version stays searchable while the correction awaits approval, if the document is active and the user has permission.
5. SYS_ADMIN selects one or more documents to **Tạm ngừng** (Suspend), **Mở lại tra cứu** (Resume lookup), **Xóa mềm** (Soft delete) or **Khôi phục văn bản** (Restore document). Check the selected list, enter a reason and confirm. Use the **Đã xóa** (Deleted) filter to restore soft-deleted documents. A document that was suspended needs **Mở lại tra cứu** separately. A draft awaiting approval must still pass review before publication.

If a correction changes the grounds of an Article/Clause/Point-level relation, review it again in **Hiệu lực**. When the system cannot match the target by legal path, the relation must have the correct target node set through the review API before approval. The interface currently has no target-node picker. Permission to view content is granted per scope, including for administrator accounts.

**Article/Clause-level effectivity proposals (this build).** The system only *proposes*; a person with effectivity-confirmation rights decides.
- An item with its own "from date D" (for example "Replace clause 2 of Article 4 … from 01/01/2027") uses that date D; only when it has none is the effective date of the whole document used. An item that states several different dates leaves the date empty and the reviewer must enter it.
- "Articles 5 and 6 replace Articles 3 and 4" is split into one proposal per target Article (the source stays the group "Articles 5 and 6").
- "Replaces part of / some articles of document X" without naming an Article creates a *replace* proposal with an empty target: it cannot be approved until a target node is chosen (the system answers `RELATION_TARGET_REQUIRED`).
- "Amend clause 2 of Article 4 of document X" or "Repeal Article 3 of document X" is attached to the exact target node. After approval the repealed Article shows as **no longer in force**, so it disappears from default search results; the amended clause shows as **amended**.

**Checking dates.** In the review queue, **Nhận diện tự động** identifies dates extracted from the text. **Hồ sơ** in the document detail panel identifies saved dates. If extraction is inconclusive or the dates differ, check the original before approving. Resolve each open task, select an applicable category and record the review note. After approval, look up the document number in **Quản lý văn bản** and check the status.

**Soft deletion.** Select the intended record, check the selected count, choose **Xóa mềm**, enter a reason and confirm. Filter **Trạng thái tra cứu** by **Đã đưa vào thùng rác** to find it again. **Khôi phục văn bản** is available to authorized accounts. Soft deletion preserves the file and history.

## 3. Categories, accounts and audit

**Before saving.** Check the username and the list of changes above **Lưu tài khoản**. Choose **Hủy chỉnh sửa** to discard or save and reopen the account to check the result. Individually assigned categories can cover the entire current list even with **Truy cập tất cả danh mục** off. An auditor without `SYS_ADMIN` opens **Nhật ký kiểm toán** directly in the sidebar.

- **Danh mục** (Categories): SYS_ADMIN creates/edits/soft-deletes categories (code, name). Categories are displayed in **5 color-coded groups with 38 synchronized Lucide icons**, hover/focus icon-only Edit/Delete buttons (use `⋯` on touch or narrow screens), and default-off *Hide empty* / *Prioritize non-empty* switches. Packages seeded with the legacy 9 categories can sync all 31 standard Vietnamese categories with `scripts/sync_vietnam_categories.py`. Soft-deleting a category affects the corresponding access.
- **Tài khoản & Phân quyền** (Accounts & Permissions): create or edit accounts, roles, status and permitted categories (see "Category permissions" just below); check the real need before granting. An administrator role does not grant the right to read all documents. New/reset accounts may have to change their password.
- **Category permissions**: in **Tài khoản & Phân quyền**, the **Danh mục được tra cứu** box enforces category ABAC (new accounts default to `all_categories = false`; administrators may turn on **Truy cập tất cả danh mục** `all_categories = true` for clearance-ranked lookup across active categories) and **Danh mục được xác nhận hiệu lực (người duyệt)** (categories in which a reviewer confirms effectivity; shown only when the account has the **Thẩm định nguồn** / `REVIEWER` role), then press **Lưu tài khoản**. An account with no category sees no document. On initialisation `chuyenvien` already holds look-up rights on the test categories; `curator` and `reviewer` see an empty list until the admin grants categories. Roles (RBAC) decide what a user may do, categories (ABAC) decide which documents are visible; nobody can approve a submission they sent for review themselves. This Portable package already grants all 9 categories to `chuyenvien`, `curator` and `reviewer` (and `reviewer` also holds effectivity confirmation), see section 0.
- **Mô hình AI & Kiểm toán** (AI Models & Audit) → **Nhật ký Kiểm toán** (Audit log): authorised users see administration activity and verify the audit chain. Do not put passwords or auth tokens in notes or ordinary communication.

## 4. Configure Local / LAN AI

The system runs strictly in `LOCAL` mode (loopback or allowlisted private LAN); external AI APIs and API key stores have been removed.

Prerequisite: the model service is running and the model is available; the backend must be able to reach that address. For a LAN model server, the endpoint must be allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` with path `/v1`. An endpoint of `localhost`/`127.0.0.1` is interpreted from the **backend server**, not from the client machine.

1. Log in as SYS_ADMIN, open **Mô hình AI & Kiểm toán** (AI Models & Audit) → **1. Mô hình AI** → **Thêm mô hình AI** (**Cấu hình mô hình AI nội bộ**).
2. Enter the **Tên hồ sơ** (Profile name); choose the **Runtime** Ollama, vLLM or llama.cpp; enter the **Địa chỉ máy chủ** (Server address) according to the real endpoint and the exact **Model ID** the service provides (`/v1`).
3. Open **Nâng cao** (Advanced) if you need to choose role/capability, version, limits or dimension; an embedding model has its own role. Do not change parameters arbitrarily without knowing the effect.
4. Press **Kiểm tra kết nối** (Test connection) to try without saving, then **Kiểm tra & Lưu** (Test & Save). Read the result of each step; the option **Vẫn lưu (chưa dùng được)** (Save anyway, not usable) only keeps the configuration when the test fails and does not make the model ready. After fixing the service, use **Kiểm tra** on the profile card.
5. Go to **2. Phân công AI** (AI assignment), choose the local model for the function you want and press **Kiểm tra & Áp dụng** (Test & Apply). Under **Nâng cao** you can configure local fallback or call limits.

The LAN Portable that ships with Ollama uses its own port, and the launcher may synchronise the local profile endpoint with the package port. If a LAN model server requires Bearer authentication, set `EVIDENCE_LOCAL_AI_TOKEN` in `config\evidence.env`.

## 5. AI assignment and embedding

To change limits without switching models, open **2. Phân công AI**, find the task and expand **Nâng cao**. Record the four fields, edit the required limit and choose **Lưu giới hạn**. Blank optional fields use server defaults. Reload and reopen the same task to verify the saved values. Restore the original values after a temporary test.

| What to change | Action | Effect on vectors |
|---|---|---|
| Model for **Diễn giải AI** / **Tổng hợp & Báo cáo** / **OCR AI** | In **2. Phân công AI**, choose `summarize` (AI interpretation), `report` (Report Synthesis — supports up to 120 s timeout and 8,192 output tokens under **Nâng cao**; when unassigned it shows **Dùng chung Diễn giải AI** while still applying `report`'s own limits), or `ocr` (`ollama_local` vision profile only), test and apply | Does not recreate vectors/index. |
| Model for semantic search | Create a profile with the embedding role; open **Embedding (tìm theo nghĩa)** | Preflight and confirm a job that creates/fills vectors, verify the new index, then switch; the old index is kept during the build and after the switch. |

To change embedding: under **Chọn / đổi model embedding** (Choose / change embedding model), choose a profile, batch size, and choose **Tạo chỉ mục mới từ đầu** (Create new index from scratch) only if really needed; press **Kiểm tra kết nối** (Test connection). Review the dimension, the number of nodes to create, the estimate and the checks. If they pass, confirm creating the job. Follow progress and errors and use pause/resume/retry/cancel according to the state. The worker must be on; if it fails, the serving index is kept. Newly approved nodes may need **Kiểm tra và bổ sung vector còn thiếu** (Check and fill missing vectors). Do not delete the old index by hand to "fix" an error.

**Enable OCR AI explicitly.** The worker is disabled by default. After testing the Ollama vision profile and assigning `ocr`, the operator sets `EVIDENCE_OCR_AI_ENABLED=true` in the server configuration and restarts. In Portable, uncomment that line in `config/evidence.env`. Approved page text and Tesseract remain available while disabled; new image reads return `OCR_AI_DISABLED` instead of silently waiting in a queue. Configuration/model or prompt changes invalidate old proposals for application; create a new request. Changing generation/OCR models does not require rebuilding embeddings.

## 6. Local models for offline Portable

Before moving anything, check the `MANIFEST.json` of the **actual package**: the LAN package per source places Ollama at `runtime/ollama` and the model store at `models/ollama`; the launcher sets `OLLAMA_MODELS` to this store and checks that models in the release manifest exist. Not every Portable package includes Ollama or the same structure.

1. On a machine with Internet and permission, prepare the right model, version and compatible runtime in the Ollama store; check the model name and licence. Transfer by an approved storage device. An Ollama model consists of a manifest and content blobs; copying a single GGUF file or a folder named after the model is not enough for Ollama to recognise it.
2. On the offline machine, back up the package/model store and stop with **Stop-Server.bat**. Move the full manifest and matching blobs into the package's `models/ollama` store, keep the folder structure and do not overwrite blobs/manifests in use without checking. Do not copy the database, secrets or source-machine data along with the model.
3. Start again, confirm the package's service recognises the right Model ID, then add a profile per section 4 and **Kiểm tra kết nối**. If the model is an embedding model, continue with the separate preflight and job confirmation in section 5; an interpretation model only needs function assignment.

**Limit:** the launcher source verifies the models listed in the release manifest; a model added by hand does not become a component certified by the release manifest/checksum. The procedure for copying extra models after release has no separate test evidence in the project documents. If you require release-integrity verification or the model is not recognised, use the release process managed by the operator and re-verify the package; do not edit a checksum to hide an error. Adding a model does not require recreating vectors unless you select it for embedding.

## 7. Start, stop, back up and restore

**7.1 Start.** Double-click **Start-Server.bat** and wait until the window prints the mandatory HTTPS access address (every LAN IP of the server is listed, for example `https://192.168.1.15:8800/`). Running it again while the server runs does not create a second process. The package removes the Windows "blocked" mark itself if it was downloaded over the Internet/email. On an error the window names the failing component; details are in `logs\launcher.log`. The package uses only components in its own folder and ignores any Python/PostgreSQL/Ollama/Tesseract/proxy environment variables of the machine.

**7.2 Stop.** Double-click **Stop-Server.bat** and wait for completion (PostgreSQL stops with `pg_ctl stop -m fast`). Stop with Stop-Server.bat before shutting down the machine or copying the folder. Never delete `data\` or copy over `data\postgres` while it runs.

**7.3 Status and package check.** `tools\Status.bat` shows processes, ports and document/vector counts. `tools\Verify-Package.bat` compares the SHA-256 of runtime, model, application and original document files with `checksums.sha256` (takes a few minutes). `MANIFEST.json` lists versions and components.

**7.4 Let other machines connect (IIS HTTPS 443, firewall & CA trust).**
- **Via IIS HTTPS 443 (SNI, recommended on Windows Server):** run `Tu_Dong_Cau_Hinh_IIS_DNS.bat` as Administrator to bind the internal domain defaulting to `https://tonghop.p11.bca` (HTTP `80` redirects `301` to HTTPS `443`, proxying to `https://127.0.0.1:8800` via `EvidenceReverseProxy.dll` with no ARR/URL Rewrite dependency while keeping existing IIS sites intact). See `logs\iis-setup.log` for details.
- **Direct access on port 8800:** the package does not change Windows Firewall by itself. Run `tools\Allow-LAN-Firewall.bat` as Administrator (once) to open the HTTPS web port (default `8800`) for the local subnet on Private/Domain networks; remove it with `tools\Allow-LAN-Firewall.bat remove`.
- PostgreSQL (`55433`) and Ollama (`21434`) listen on `127.0.0.1` only and are not opened to the LAN. **HTTPS (TLS 1.2+) with HSTS is mandatory**; plaintext HTTP is disabled. To trust HTTPS cleanly on client workstations, install the public CA `secrets\tls\evidence-iis-ca.crt` (IIS `443`) or `secrets\tls\evidence-local-ca.crt` (direct `:8800`), or run `tools\Trust-LAN-CA.bat` / deploy via GPO (it installs both CAs when present).

**7.5 Backup and restore.**
- **Backup-Data.bat** [target folder]: consistent backup of the database (including vectors, permissions, audit) and the whole original document store with the SHA-256 of every file; it can run while the server runs. By default it writes to `backups\backup-<date-time>\`. Copy the backup to another drive and protect access, since it contains data and permissions.
- **Restore-Data.bat** [backup folder]: checks integrity, shows the contents, asks you to type `KHOI PHUC`, saves the current data to `backups\pre-restore-*`, builds a new database, compares every table, and only then switches. The old data stays in `data\postgres.before-restore-*` (delete by hand when sure). The document store is only added to; no file is deleted. After restoring, re-check accounts, permissions, documents and search.

**7.6 Configuration (`config\evidence.env`).** Listen address (`EVIDENCE_LISTEN_HOST`), HTTPS/PostgreSQL/Ollama ports (`EVIDENCE_HTTPS_PORT`, `EVIDENCE_PG_PORT`, `EVIDENCE_OLLAMA_PORT`), optional custom PEM certificate pair (`EVIDENCE_TLS_CERTFILE`, `EVIDENCE_TLS_KEYFILE`), LAN model allowlist (`EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`), optional Bearer token (`EVIDENCE_LOCAL_AI_TOKEN`), upload limits and timeouts. After editing, run Stop-Server.bat then Start-Server.bat. Change a port if another program occupies it (the error names the program). The local model address in the Model Registry is synchronised by the launcher with the bundled Ollama port. The database password and TLS private keys are kept in `secrets\`.

**7.7 Move to another machine.** Safe way: on the old machine run Backup-Data.bat and copy the backup folder; on the new machine extract the package, run Start-Server.bat (or Khoi_Dong_He_Thong.bat), then Restore-Data.bat. Quick way: Stop-Server.bat then copy the WHOLE folder (changing drive, folder or machine name is fine because paths are relative and the IP is detected on each run); if PostgreSQL reports incompatibility, use the safe way. The All-in-One Clean Portable package with IIS HTTPS `443` SNI has been verified on a separate offline Windows Server; when moving to a new host, re-run `Tu_Dong_Cau_Hinh_IIS_DNS.bat` (if using IIS) and verify `tools\Status.bat`.

## 8. Troubleshooting

| Symptom | What to check |
|---|---|
| Cannot log in | Check the account, lock state, password and any forced password change; contact the administrator. |
| No evidence found | Check category permission, approved sources, filters, search mode and effectivity date; do not grant permission just to get a result. |
| Original does not open | Check the session and ACL, version state, source and hash; compare the server log with the operator. |
| PDF rejected (`PDF_ACTIVE_CONTENT_FORBIDDEN`) | The uploaded PDF contains executable/active objects (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData`, or risky `/OpenAction`/`/AA`). Export a clean static PDF before upload (server never rewrites bytes so `SHA-256` remains exact). |
| Certificate warning or `HTTPS_REQUIRED` | Use `https://` (plaintext HTTP is disabled on LAN; IIS port `80` redirects `301` to `https://`). On workstations, install `secrets\tls\evidence-iis-ca.crt` (IIS `443`) or `secrets\tls\evidence-local-ca.crt` (direct `:8800`), or run `tools\Trust-LAN-CA.bat` / GPO; or configure an institutional PEM pair in `config\evidence.env`. Check `logs\iis-setup.log` for IIS setup errors. |
| Scan has no text / cannot be approved | Check Tesseract and the package's language data, tasks and per-page OCR confirmation. |
| AI connection error / `MODEL_NOT_FOUND` | Check the service, the address as seen from the backend, Model ID, adapter, port, `EVIDENCE_LOCAL_AI_TOKEN`, and the model list; run **Kiểm tra kết nối** again. |
| `AI_LOCAL_ENDPOINT_DENIED` / `AI_ENDPOINT_INVALID` | Ensure the URL ends with `/v1` and targets loopback or a private-LAN endpoint allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. |
| Semantic search not working | See the **Embedding** tab: model, active index, worker, missing vectors and preflight errors. Keyword search may still work. |
| Slow / timeout / overload | Narrow the query and filters, retry; check server, database and model resources. The first local model call may have to load the model into RAM. |
| Cannot reach the LAN | Check `tools/Status.bat`, the IP/port printed at start, Private/Domain network and firewall. Never open the PostgreSQL/Ollama ports to the LAN. |
| Package reports missing files or busy port | See `logs/launcher.log`, run Verify-Package; check the port settings in `config/evidence.env` and the package documents. Change configuration only when permitted, then stop/start. |

