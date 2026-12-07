# User, Administration and AI Guide — Hệ thống tra cứu, tổng hợp và phân tích

**Language / Ngôn ngữ:** [Tiếng Việt](../HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md) · English

English counterpart of `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` (the Vietnamese original). Checked against the interface and source on 2026-12-07 (version `1.6.0` — local/LAN-only AI). Button names below follow the Vietnamese interface in the current source, given in English with the Vietnamese label in quotes where it helps; a running package may be a different build. See the [system description](SYSTEM_DESCRIPTION.md) for architecture and limits. Perform administration, model changes, restore or configuration changes only with the right permission and after understanding their effect on the system.

## Contents

1. [Log in and look up](#1-log-in-and-look-up)
2. [Ingest, OCR and review sources](#2-ingest-ocr-and-review-sources) · [Document management](#document-management)
3. [Categories, accounts and audit](#3-categories-accounts-and-audit)
4. [Configure Local / LAN AI](#4-configure-local--lan-ai)
5. [AI assignment and embedding](#5-ai-assignment-and-embedding)
6. [Local models for offline Portable](#6-local-models-for-offline-portable)
7. [Start, stop, back up and restore](#7-start-stop-back-up-and-restore)
8. [Troubleshooting](#8-troubleshooting)

## 1. Log in and look up

1. Open the address from the operator in a browser, choose **Đăng nhập** (Log in), enter the account and password you were given. If asked, use **Đổi mật khẩu** (Change password) first. Do not share accounts.
2. In **Hỏi đáp có căn cứ** (Grounded Q&A), enter a clear question with the document number and Article if known, and send it. You can stop or retry a running turn. Read the answer and each document card, the Article/Clause label, the excerpt and the effectivity. "Not found" means no suitable evidence in the current scope and store; it does not prove the rule does not exist. The screen has two panes: the left **Hỏi đáp** (Q&A) pane keeps the session's questions and short answers (with citation numbers [1], [2]…, and the input box and category scope at the bottom); the right **Kết quả và căn cứ** (Results and evidence) pane shows the documents, Article/Clause/Point, excerpts and effectivity of the selected question. Click an earlier question to see its results again (no new lookup); click a number [n] to scroll to that evidence. Drag the middle bar to resize the panes (the width is remembered). A narrow window merges them into two tabs, "Hỏi đáp" and "Kết quả". The history lives only in the working session and is erased at logout. The **Diễn giải AI** button applies to the whole evidence set of the selected question.
3. Choose **Xem tất cả kết quả tìm kiếm** (See all search results) to move the question to the search page. In **Tìm kiếm văn bản** (Document search), enter the text, choose **Tìm theo nghĩa (toàn diện)** (by meaning, comprehensive), **Tìm đủ các từ** (all words) or **Tìm chính xác cụm từ** (exact phrase), then press **Tìm kiếm** (Search). In **Tìm theo nghĩa (toàn diện)** mode, search uses approved `concept_terms` by default for fast zero-GPU responses; check **Gợi ý thêm khái niệm mở rộng bằng AI** only when you want opt-in AI synonym expansion. Open **Bộ lọc** (sticky left filter rail) to choose category, security classification, document type, effectivity date and time range; after results appear you can filter further by status. Browse each group and page.
4. In Q&A or in search results, choose **Diễn giải AI** (AI interpretation) if you want an interpretation from suitable evidence (the prompt profile adapts automatically for normative, administrative, or mixed documents; unverified-effectivity warnings appear only for the 8 statutory types: Law, Code, Ordinance, Decree-Law, Decree, Circular, Joint Circular, and Decision). Read the parts lacking evidence, the warnings and **Căn cứ hỗ trợ** (Supporting evidence); use **Diễn giải tiếp** (Continue interpreting) if offered. Statements checked automatically still need verification before use.
5. Choose **Mở văn bản gốc** (Open original) on an evidence card. A PDF opens separately at the source page; Word/TXT downloads the original file. A refusal does not mean the file was deleted: the session, permission, source state or integrity check may have failed.

### Document comparison

1. Open the **So sánh văn bản** (Document comparison) tab in the navigation bar, click **So sánh** (Compare) on a search result card, or click **So sánh chi tiết 2 văn bản này** (Compare these 2 documents in detail) from a conflict finding card.
2. Choose one of three modes: **So sánh phiên bản** (Compare versions of the same document), **So sánh gốc – sửa đổi/bổ sung** (Base vs. amending/supplementing document), or **So sánh 2 văn bản cùng chủ đề** (Two documents on the same topic). Pick documents directly from the live browsable catalog (with instant keyword/type filtering, pagination, and **Gợi ý văn bản liên quan** suggestions for Side B), optionally set **Hiệu lực tại ngày** (Effective as of date), and click **So sánh** (Compare).
3. Filter with **Chỉ xem điểm thay đổi** (Show changes only) and **Mức tác động** (Impact level), switch between **Song song (2 cột)** (Side-by-side) and **Gộp dòng (Inline)**, open either side's original file at its page via **Mở gốc vế A** / **Mở gốc vế B**, or copy the Markdown report with **Sao chép báo cáo đối chiếu (Markdown)**.
4. Optionally click **Tóm tắt bằng AI** (AI summary). Every AI point is validated for proper Vietnamese diacritics and verified against the underlying clauses; unverified points are marked **Cần thẩm định** (Needs review), and all outputs remain reference suggestions only.

### Conflict review

1. Open the **Rà soát mâu thuẫn** (Conflict review) tab in the navigation bar.
2. Choose one of three scan scope modes:
   - **Chọn trực tiếp 2–20 văn bản** (Direct 2–20 documents): browse authorized documents directly without memorizing document numbers, filter by keyword/type/category, or use **Gợi ý văn bản liên quan** after picking the first document.
   - **Tìm nhanh theo chủ đề** (Quick topic search): enter a legal topic to auto-populate related documents and restrict clause comparison to that topic (`topic_query`).
   - **Quét theo 1 danh mục** (Scan 1 category): previews the live document count before scanning; when over 20 documents, click **Chọn trực tiếp từ danh mục này** to narrow the selection.
3. Optionally narrow by **Chủ đề trọng tâm** (Focus topic), the 11 content taxonomy groups, **Hiệu lực tại ngày** (As-of date), or **Bao gồm văn bản đã hết hiệu lực / bị thay thế** (redundant document-type filters hide automatically when matching the selected category or in manual mode).
4. **Bổ sung phân tích AI** (Add AI analysis) is off by default so deterministic results return promptly; when enabled, the scan runs in the background queue using configured local/LAN AI models and checkpoints progress after every AI-screened pair.
5. Click **Bắt đầu rà soát mâu thuẫn** (Start conflict scan). Use **Hủy lượt quét** while queued/running. **Lượt quét gần đây** (Recent scans) stays compact (5 latest runs in a scrollable box with collapse/expand), displays each run's *Category / Topic / Documents* scope, and provides safe **Xóa** (Delete) and bulk **Dọn lượt lỗi/hủy/hết hạn** / **Xóa lịch sử đã xong** controls (preserving runs linked to amendment drafts).
6. Filter findings by type (**Tất cả**, **Trái ngược tiềm ẩn**, **Chồng chéo**, **Ngoại lệ / chi tiết hóa**, **Đã có quan hệ sửa đổi**). Each card shows the **Phân tích từ AI** callout (when available), color-coded conflict highlights directly inside Side A / Side B with a legend, original file links, effectivity badges, **Đánh giá thứ bậc hiệu lực tham khảo**, and **So sánh chi tiết 2 văn bản này**.

### Read one PDF page from Q&A

After a lookup, select a turn containing the source document and enter “Cho tôi nội dung text trang 17 của văn bản này”, or identify the document by title/number. Select the intended document if several match. “Trang 17” means PDF page 17; a request for printed page 17 requires confirmation of the corresponding PDF page.

The system returns the approved extracted text of that page when available, without calling a model. If text is missing, or the request explicitly says “Đọc lại từ ảnh trang 17 của văn bản này”, only the selected page image is sent to local OCR AI. The results pane labels it **AI read from image — not manually verified** and preserves warnings/unreadable regions. Use **Sao chép nội dung trang** (Copy page text), **Mở trang gốc** (Open original page), or **Hủy đọc trang** (Cancel page read) while waiting. **Dừng** (Stop), clearing temporary data and logout also cancel the tracked task. AI results expire after one hour; they do not change sources, create vectors or become verified citations. Corpus corrections require the separate admin proposal and review workflow.

## 2. Ingest, OCR and review sources

These sections appear according to the CURATOR/REVIEWER permissions granted.

1. Go to the Admin Portal → **Tài liệu & Duyệt nguồn** (Documents & source review). In **Nhập văn bản nguồn** (Import source document) choose a PDF, DOC, DOCX or TXT file; enter the title, document type (19 centralized types covering statutory and administrative documents such as Report, Plan, Proposal, Notice, Guideline, Minutes — auto-suggested from filename), number and an official HTTPS link if any. For many files, check each item before creating drafts; the system processes them one at a time, lets you stop and retry the unsuccessful ones. If the result is unclear after a lost connection, check the queue before sending again.
2. Choose **Tạo bản nháp** (Create draft), then **Mở PDF & rà soát** (Open PDF & review) to see the content and tasks. Edit/check metadata, the original, pages and warnings. If needed, press **Trích xuất lại PDF gốc** (Re-extract original PDF) when you have permission and OCR is configured; never assume OCR text is correct.
3. For scanned PDFs, the reviewer opens each page in the review screen, compares OCR text and warnings with the page image, then confirms. Do not confirm a page that is unreadable or wrong; configure OCR and re-extract, or reject the draft as appropriate. Even approved OCR text must be compared with the image when used.
4. The editor chooses **Gửi duyệt** (Submit for review). A different reviewer opens the pending draft, resolves open tasks individually or via **Xác nhận tất cả tác vụ mở** (two-step bulk confirmation with an empty-OCR-page warning), chooses the applicable categories and enters review notes (effective-date hints are hidden for non-statutory documents). Press **Phê duyệt & Phát hành** (Approve & Publish) when conditions are met, or **Từ chối** (Reject). Byte-identical files are blocked; content-duplicate warnings need to be considered.
5. Go to **Hiệu lực** (**Hiệu lực văn bản** in the sidebar — Effectivity) to review effectivity proposals, relations and labels where permitted. An unverified proposal is not a conclusion about legal effectivity.
6. Go to **Thẩm định mâu thuẫn** (Conflict triage — displayed in the Admin UI only to **Thẩm định nguồn** (`REVIEWER`) accounts; backend `require_document_reviewer` endpoints also accept `CURATOR`) to triage automated findings: filter by review status, enter **Ghi chú thẩm định** (Review note), and choose **Xác nhận** (Confirm) or **Bỏ qua** (Dismiss). When confirming, you may check **Tạo đề xuất sửa đổi (bản nháp)** (Create amendment proposal draft) and select the amendment action, source side, and optional effective date; the created record always remains in **draft** status and must go through `REVIEWER` approval in the **Hiệu lực** tab before changing legal effectivity.
7. Open **Từ điển khái niệm** (Concept dictionary, `REVIEWER`) to propose legal abbreviation/synonym pairs and approve/reject pending items (initial starter terms can be seeded via `scripts/seed_legal_abbreviations.py`); proposers cannot approve their own entries.
8. As **SYS_ADMIN**, open **Thứ bậc văn bản** (Authority hierarchy rules) to inspect active and inactive rules, create new rules, or **Sửa** (Edit) existing rules by document type and issuing-body regex pattern (lower `authority_rank` means higher authority) for both statutory and internal organizational documents.

### Document management

1. Open **Admin Portal → Quản lý văn bản** (Document management). Search by number or title, or filter by type, issuing body, date, processing status, effectivity and lookup status. Press **Áp dụng bộ lọc** (Apply filters).
2. Choose **Chi tiết** (Details) to see metadata, categories and versions. With read permission, open the original file, move between OCR pages, view Article/Clause/Point and the number of items already embedded in the serving index. Open **Lịch sử xử lý** (Processing history) for recent actions.
3. A CURATOR may use **Sửa thông tin** (Edit information, then **Lưu thông tin**), **Sửa chữ OCR** (Edit OCR text of a scanned page, then **Lưu sửa OCR**), **Đọc lại trang này bằng OCR AI** (run single-page local vision OCR via Ollama, compare the diff against the original PDF and edit before clicking **Áp dụng đề xuất vào bản nháp**; approved versions remain unchanged and another REVIEWER must confirm before publication) or **Xử lý lại từ tệp gốc** (Reprocess from the source file, then **Xác nhận xử lý lại**). Reprocessing runs the configured extractor/OCR and returns the result to draft. After approval or rejection, the action creates a new draft version. Use **Thêm phiên bản từ tệp mới** (Add version from a new file) to attach a new PDF, Word or TXT to the same document, then choose **Tạo phiên bản nháp** (Create draft version). Verify the file's information before submitting for review.
4. In the document record choose **Gửi duyệt** (Submit), or select several drafts in the list and choose **Gửi duyệt các bản đã chọn** (Submit the selected), confirming with **Xác nhận gửi duyệt**. Check each result. A different REVIEWER opens the pending version, chooses **Mở PDF và thẩm định** (Open PDF and review), views the source file, resolves tasks and re-confirms each edited OCR page. Enter a reason, then choose **Phê duyệt phiên bản** (Approve version) or **Từ chối phiên bản** (Reject version). Assigned categories are kept. The reviewer needs approval permission on all assigned categories. If a "version changed" message appears, reload the detail and continue. The previously approved version stays searchable while the correction awaits approval, if the document is active and the user has permission.
5. SYS_ADMIN selects one or more documents to **Tạm ngừng** (Suspend), **Mở lại tra cứu** (Resume lookup), **Xóa mềm** (Soft delete) or **Khôi phục văn bản** (Restore document). Check the selected list, enter a reason and confirm. Use the **Đã xóa** (Deleted) filter to restore soft-deleted documents. A document that was suspended needs **Mở lại tra cứu** separately. A draft awaiting approval must still pass review before publication.

If a correction changes the grounds of an Article/Clause/Point-level relation, review it again in **Hiệu lực**. When the system cannot match the target by legal path, the relation must have the correct target node set through the review API before approval. The interface currently has no target-node picker. Permission to view content is granted per scope, including for administrator accounts.

**Article/Clause-level effectivity proposals.** The system only *proposes*; a person with effectivity-confirmation rights decides.
- An item with its own "from date D" (for example "Replace clause 2 of Article 4 … from 01/01/2027") uses that date D; only when it has none is the effective date of the whole document used. An item that states several different dates leaves the date empty and the reviewer must enter it.
- "Articles 5 and 6 replace Articles 3 and 4" is split into one proposal per target Article (the source stays the group "Articles 5 and 6").
- "Replaces part of / some articles of document X" without naming an Article creates a *replace* proposal with an empty target: it cannot be approved until a target node is chosen (the system answers `RELATION_TARGET_REQUIRED`).
- "Amend clause 2 of Article 4 of document X" or "Repeal Article 3 of document X" is attached to the exact target node. After approval the repealed Article shows as **no longer in force**, so it disappears from default search results; the amended clause shows as **amended**.

## 3. Categories, accounts, security clearance and audit

- **Danh mục** (Categories): System Administrator (`SYS_ADMIN`) creates/edits/soft-deletes categories (code, name). Soft-deleting a category updates dependent review/exception scopes.
- **Tài khoản & Phân quyền** (Accounts & Permissions): create or edit accounts, Vietnamese-localized roles (**Người tra cứu**, **Biên tập nguồn**, **Thẩm định nguồn**, **Quản trị hệ thống**, **Kiểm toán**), status, and **Mức độ mật được phép truy cập** (clearance level `0 = Thường`, `1 = Mật`, `2 = Tối mật`, `3 = Tuyệt mật`, with optional expiration date). An administrator role does not grant permission to read document content. New/reset accounts may be required to change their password; downgrading an account's clearance immediately revokes active sessions and cached search result sets.
- **Lookup scope & category permissions**: in **Tài khoản & Phân quyền**, the **Danh mục được tra cứu** fieldset enforces category-level ABAC: new/standard accounts default to `all_categories = false` (lookup limited to assigned `category_acl` entries, combined with `document clearance_rank <= user clearance_rank`). When an administrator enables **Truy cập tất cả danh mục** (`all_categories = true`), the `authorized_categories` view expands lookup access across all categories permitted by clearance rank (unless a document enables `explicit_acl_only`, which restricts access to explicit `document_acl` grants). The **Danh mục được xác nhận hiệu lực (người duyệt)** selector is shown only when the account has the **Thẩm định nguồn** (`REVIEWER`) role (auto-populating active categories when newly assigned); nobody can approve a submission they sent for review themselves.
- **Mô hình AI & Kiểm toán** (AI Models & Audit) → **Nhật ký Kiểm toán** (Audit log): authorised users (`AUDITOR` or `SYS_ADMIN`) view administration events, secret-document search/open/export-denied/clearance events, and verify the SHA-256 audit hash chain; the log refreshes automatically on tab switch or via **Làm mới nhật ký**. Do not put passwords or auth tokens in notes or ordinary communication.

## 4. Configure Local / LAN AI

The system runs strictly in `LOCAL` mode (loopback or trusted private LAN); external AI APIs and API-key forms have been removed.

Prerequisite: the model service is running and the model is available; the backend must be able to reach that address. For a LAN model server, the endpoint must end with `/v1` and be listed in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`. If a LAN server requires Bearer authentication, configure `EVIDENCE_LOCAL_AI_TOKEN` in the backend environment. An endpoint of `localhost`/`127.0.0.1` is interpreted from the **backend server**, not from the client machine.

1. Log in as SYS_ADMIN, open **Mô hình AI & Kiểm toán** (AI Models & Audit) → **1. Mô hình AI** → **Thêm mô hình AI** (form: **Cấu hình mô hình AI nội bộ**).
2. Enter the **Tên hồ sơ** (Profile name); choose the **Runtime** (**Ollama** / `ollama_local`, **vLLM** / `vllm_local`, **llama.cpp** / `llama_cpp_local`, or **Khác (cục bộ /v1)** / `openai_compatible` local/LAN); enter the **Địa chỉ máy chủ** (Server address) according to the real endpoint and the exact **Model ID** the service provides. Auto-filled values are suggestions; check the port and `/v1` path.
3. Open **Nâng cao** (Advanced) if you need to choose role/capability, version, limits or dimension; embedding and OCR models have their own roles. Do not change parameters arbitrarily without knowing the effect.
4. Press **Kiểm tra kết nối** (Test connection) to try without saving, then **Kiểm tra & Lưu** (Test & Save). Read the result of each step; the option **Vẫn lưu (chưa dùng được)** (Save anyway, not usable) only keeps the configuration when the test fails and does not make the model ready. After fixing the service, use **Kiểm tra** on the profile card.
5. Go to **2. Phân công AI** (AI assignment), choose the model for the function you want and press **Kiểm tra & Áp dụng** (Test & Apply). Under **Nâng cao** you can configure a local fallback profile and per-stage call limits. Check the result before real use.

The LAN Portable that ships with Ollama uses its own port, and the launcher may synchronise the local profile endpoint with the package port. If you plan to use a different LAN model machine, check `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` and the launcher behaviour of that version first.

## 5. AI assignment and embedding

| What to change | Action | Effect on vectors |
|---|---|---|
| Model for **Diễn giải AI** / **OCR AI** | In **2. Phân công AI**, choose the AI interpretation or `ocr` row (`ollama_local` vision profile on loopback only, up to 300s timeout), test and apply | Does not recreate vectors/index. |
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

This applies to packages with the BAT files in `deploy/lan-portable/`; the `deploy/portable/` build uses `start.cmd`/`stop.cmd` and has its own initialisation. Do not confuse launcher source with a package that already contains the full runtime.

1. Extract the LAN package fully into a folder on 64-bit Windows, check the manifest and the documents shipped with the package. Click **Start-Server.bat** and wait for the readiness checks; the launcher provisions/validates mandatory HTTPS certificates and prints the address `https://<server IP>:<port>/`. The first run may take longer because of initialisation. Do not force-close or overwrite data while the database is running.
2. From a client on the same network, open the printed `https://` address and log in. When using the built-in local LAN CA, install `secrets\tls\evidence-local-ca.crt` once on client machines (or run `tools\Trust-LAN-CA.bat` as Administrator / deploy via GPO) so browsers trust HTTPS cleanly. If you cannot connect, check IP/port, the network and Windows Firewall (`tools/Allow-LAN-Firewall.bat` requires Administrator rights). The database and Ollama listen on loopback only; LAN web traffic **enforces mandatory HTTPS (TLS 1.2+)** and rejects plaintext HTTP (`426 HTTPS_REQUIRED`).
3. To stop, run **Stop-Server.bat** and wait for completion. `tools/Status.bat` shows status; `tools/Verify-Package.bat` compares the release checksums.
4. Run **Backup-Data.bat** to create a consistent copy of the database and file store, or specify a target folder per the package README. Check the result, protect it and keep the copy in another location. A backup contains data and permissions and needs access control.
5. To restore, use **Restore-Data.bat** with the backup folder per the package README. Read the contents and integrity check; the action requires typing `KHOI PHUC`, makes a pre-restore copy and keeps the old data as the launcher describes. Confirm only after choosing the right backup and understanding that it replaces the data in use. After restoring, re-check accounts, permissions, documents and search.

## 8. Troubleshooting

| Symptom | What to check |
|---|---|
| Cannot log in | Check the account, lock state, password and any forced password change; contact the administrator. |
| No evidence found | Check category permission, approved sources, filters, search mode and effectivity date; do not grant permission just to get a result. |
| Original does not open | Check the session and ACL, version state, source and hash; compare the server log with the operator. |
| PDF rejected with `PDF_ACTIVE_CONTENT_FORBIDDEN` | The PDF contains active/executable constructs (`/JavaScript`, `/JS`, `/Launch`, `/XFA`, `/RichMedia`, `/SubmitForm`, `/ImportData`, or dangerous `/OpenAction`/`/AA`). Export a clean static PDF (never edit stored originals) and upload again. |
| Browser certificate warning or `HTTPS_REQUIRED` | Use `https://` (plaintext HTTP is disabled on LAN). For the built-in local CA, install `secrets\tls\evidence-local-ca.crt` (or run `tools\Trust-LAN-CA.bat`) on clients; for institutional certs, check `EVIDENCE_TLS_CERTFILE` and `EVIDENCE_TLS_KEYFILE` in `config\evidence.env`. |
| Scan has no text / cannot be approved | Check Tesseract and the package's language data, tasks and per-page OCR confirmation. |
| AI connection error / `MODEL_NOT_FOUND` | Check the service, the address as seen from the backend, Model ID, adapter, port, `EVIDENCE_LOCAL_AI_TOKEN`, and the model list; run **Kiểm tra kết nối** again. |
| `AI_LOCAL_ENDPOINT_DENIED` / `AI_ENDPOINT_INVALID` | Ensure the URL ends with `/v1` and targets loopback or a private-LAN endpoint allowlisted in `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS` (external Internet AI is disabled). |
| Semantic search not working | See the **Embedding** tab: model, active index, worker, missing vectors and preflight errors. Keyword search may still work. |
| `AUDIT_UNAVAILABLE` (HTTP 503) | Fail-closed protection blocked returning `>= MAT` data because durable audit commit failed; check PostgreSQL connectivity and `AuditBatchWriter` logs. |
| Slow / timeout / overload | Narrow the query and filters, retry (the frontend applies bounded `Retry-After` retries); check server, database and model resources. The first local model call may have to load the model into RAM. |
| Cannot reach the LAN | Check `tools/Status.bat`, the IP/port printed at start, Private/Domain network and firewall. Never open the PostgreSQL/Ollama ports to the LAN. |
| Package reports missing files or busy port | See `logs/launcher.log`, run Verify-Package; check the port settings in `config/evidence.env` and the package documents. Change configuration only when permitted, then stop/start. |
