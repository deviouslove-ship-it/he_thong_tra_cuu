**Language / Ngôn ngữ:** [Tiếng Việt](00_README.md) · English

English counterpart of `00_README.md`. The Vietnamese file is the original.

# Handoff dossier — Vietnamese Evidence RAG Agent

The original dossier was prepared on 2026-10-21 · Dossier 1.1 · SRS v1.3. The handoff documents have been integrated into `docs/` (the single copy; there is no longer a copy at the repository root). Current implementation status is recorded in `docs/implementation-status.md`. How to run the system, and the repository structure, are in `README.md`.

## Reading order and the current version

1. `docs/HOSO_BAN_GIAO.md` — the main dossier, parts A–G. B.7 settles the approach for the 8 feedback items. C.12 and D.5 S14 describe the USER desktop.
2. `docs/SRS_v1.3.md` — the current technical specification. §25 synchronizes the contract for the 8 feedback items, for API/Local LLM, and for the desktop. §26 is the Search v1 contract (owner update of 2026-11-05 in §26.8).
3. `docs/architecture-decisions/ADR-000.md` — decisions, technical defaults, and acceptance boundaries. ADR-001…012 record the implementation decisions made after that (see `ADR-011` for v1.6.0 local/LAN-only AI standardization and `ADR-012` for mandatory LAN HTTPS, read-only PDF active-content blocking, and complete removal of the Tauri desktop shell).
4. `docs/PROMPT_KHOI_DONG.md` — the shared prompt and the assignment of all 56 WPs.
5. `docs/KE_HOACH_TRIEN_KHAI_TIM_KIEM_V1_Evidence_RAG.md` — the Search v1 plan locked by the owner.
6. `docs/TAI_LIEU_MO_TA_HE_THONG.md` and `docs/HUONG_DAN_SU_DUNG_VA_CAU_HINH_AI.md` — the system description and the Admin operating guide, including Document management (Quản lý văn bản).

`docs/history/SRS_v1.2.1.md` is kept byte-for-byte as the historical copy. Older decisions in that file are not current requirements. Do not use it to re-select mode, OS, Gold, or approval authority.

Priority: new direction from the owner → B.4/B.7/B.8 → the main dossier → SRS v1.3. ADRs record decisions. They do not create a competing source of specification.

## Product intent checked against history

- Per `ADR-012` (2026-11-29), the system is **100% browser-based** over **mandatory LAN HTTPS (TLS 1.2+)**; the Windows Tauri desktop shell (`src-tauri/`) and floating Orb have been completely removed.
- A separate Admin Portal covers documents, categories (danh mục), ingestion, accounts/permissions, AI Configuration, monitoring/audit, and evaluation. The USER sees only the use-functions allowed by their permissions.
- User Portal and Admin Portal share authentication, the backend, PostgreSQL, the document store, and RAG. There is no chatbot or database of its own on each USER machine.
- As of v1.6.0 (2026-11-28, ADR-011), the LLM runs strictly in `LOCAL` mode (loopback or allowlisted private-LAN `/v1` endpoints via Registry; external AI APIs and DPAPI key storage are removed). Do not hardcode the provider, model, endpoint, token, or path. Optional Bearer authentication for LAN model servers uses `EVIDENCE_LOCAL_AI_TOKEN` on the backend.
- Provides 2 user-selectable themes (**Xanh Công Vụ** and **Xanh Ngọc & Giấy Ngà**); text is readable across the whole app, and classified levels use red text verified for WCAG AA/AAA contrast.
- History is used only to understand the requirements. Do not carry test accounts, secrets, machine paths, or old test results into the new set.

## PATH, LLM, and the tool installation directory

- Do not hardcode PATH, an executable path, a model path, or an LLM provider, endpoint, or key in source or scripts.
- The owner has decided that every project tool and runtime is installed under `E:\Programs`. The root is read from the deployment profile `installation.programs_root` or `EVIDENCE_PROGRAMS_ROOT`. It is not a path constant in the app.
- The manifest determines the app, runtime, database, tool, model store, and cache under the root. Do not use a global PATH, Program Files, or AppData fallback, and do not switch drives when the root is missing. Install only the components required for the machine's role. A USER machine does not get its own database installed.
- PDFs, business data, logs, and backups use their own configuration. Do not move that data on your own. Details: dossier B.8, SRS §25.9, and ADR-000.13.

## The parts/ directory

Three extracts are generated from the main dossier. They differ only in the outer title and the separator at the end of the part. When updating, edit `docs/HOSO_BAN_GIAO.md` and then regenerate all three. Do not edit them independently.

| File | Contents | For |
|---|---|---|
| `P1_Mo_ta_tinh_nang_A-C.md` | Decisions, the 8 approaches, features, USER desktop | Every stream |
| `P2_Thiet_ke_UX_UI_D.md` | Design system, S1–S14, portal/desktop, responsive, accessibility | Frontend/desktop |
| `P3_API_va_Plan_trien_khai_E-G.md` | API/SSE/permission matrix, 56 WP/gate, prompt | Backend/retrieval/evaluation |

Every deployment path comes from configuration, the environment, or a platform API. Do not copy a host, port, or path from the old machine.

## Work for the owner / the person who holds the business domain

F.11 states the complete list: approve the important business-domain principles of the ERD; document permissions and LAN policy; domain; retention of conversations and backups; quality thresholds after the baseline; provide the target Windows machine and configure local/LAN models. The absence of a model does not block finishing the independent parts, though AI-assisted steps fall back deterministically. If there is no retention policy, do not store conversations long term.
