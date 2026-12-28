**Language / Ngôn ngữ:** [Tiếng Việt](ai-model-recommendations.md) · English

English counterpart of `docs/ai-model-recommendations.md`. The Vietnamese file is the original.

# Recommended AI models, by configuration item

Updated 2026-12-14 (version `1.8.5` — local/LAN-only AI standardization per ADR-011). The hardware and model tables below remain a reference snapshot; local speed is an estimate and has not been measured on every target machine (how to measure it is in section 4). For 1–2 × Dell PowerEdge R760 + RTX 5880 Ada (48 GB) production sizing, see [`deploy/r760-production/README.md`](../deploy/r760-production/README.md).

> **Current state of the source code (2026-12-14):**
> - **All active Model Registry stages (`ACTIVE_STAGES` in `backend/app/model_registry/stages.py`):** `answer`, `summarize` (AI Overview & AI interpretation verified in code; `ai_label_budget=0` by default to avoid extra labeling latency), `report` (multi-document Report Synthesis supporting up to **120 s timeout** per migration `0031`, defaulting to **4,096 output tokens** and configurable up to **8,192** with `force_max_tokens=True` overriding small Q&A profile limits; shares `summarize`'s route when unassigned while preserving `report`'s own stage policy and `stage='report'` usage telemetry), `expand` (**automatic LLM expansion off by default** via `EVIDENCE_AI_EXPAND_ON_SEARCH=false`, relying on approved `concept_terms` unless opted in), `relation` (effectivity proposals and conflict screening), `label` (content group labeling), `embedding` (via `storage/embeddings.py` with `EVIDENCE_EMBED_TEXT_CHARS=2000`, HNSW `m=16, ef_construction=128`, and `storage/embedding_jobs.py`), `rerank` (optional via LLM or `scripts/local_reranker_server.py` — supporting both PyTorch/Transformers and PyTorch-free Ollama mode `--ollama-url`/`--ollama-model` for `qwen3-reranker:0.6b` GGUF; off by default with `EVIDENCE_RERANK_DEFAULT=false`, `EVIDENCE_CHAT_RERANK_ENABLED=false`), and `ocr` (on-demand single-page reading via loopback-only `ollama_local` vision, worker off by default with `EVIDENCE_OCR_AI_ENABLED=false`).
> - **AI runtime tuning (2026-12-04):** shared `httpx.AsyncClient` connection pooling, `think=False` default on `ollama_local` (plus `chat_template_kwargs` pass-through on OpenAI-compatible adapters), and default `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`.
> - **Local / LAN-only (`LOCAL`):** external cloud APIs, `public` profiles, and `secret_store.py` have been completely removed. If an allowlisted LAN model server (`EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`) requires Bearer authentication, configure `EVIDENCE_LOCAL_AI_TOKEN` in the backend process environment.
> - **Vector dimensions (`0012_comprehensive_search.sql`):** `node_embeddings` supports per-model HNSW indexes across dimensions in `embedding_indices` (tested reference configuration uses `qwen3-embedding:0.6b`, 1,024 dimensions via Ollama; higher-capacity GPUs can adopt `Qwen3-Embedding-4B` via the Admin **Embedding** rebuild workflow).
> - **720-document live verification (2026-12-09):** empirically verified `qwen3.5:4b` (GGUF `Q4_K_M`, replacing `qwen3:1.7b`) + `qwen3-reranker:0.6b` (GGUF `Q8_0` via `local_reranker_server.py --ollama-url`) + `qwen3-embedding:0.6b` on local Ollama across Q&A, AI Synthesis (`summarize` ~48 s), AI Conflict Scan (~13.7 s), and cross-encoder reranking (~3.4 s for top 10 candidates); very large CPU-only Compare Summarize pairs (>500 clauses) may hit `EVIDENCE_AI_TIMEOUT_SECONDS=120` and fall back cleanly to `deterministic_fallback`. The active model remains selected by the Model Registry configuration (`max_tokens >= 2048` recommended for `summarize` profiles to prevent JSON truncation).

## 1. Which configuration items the app has

| # | Configuration item (where it is set) | Uses a model? | Status |
|---|---|---|---|
| 1 | Admin Portal → “Mô hình AI” (`ollama_local`, `vllm_local`, `llama_cpp_local`, local/LAN `openai_compatible`), all active stages | Yes | Usable (`LOCAL` only) |
| 2 | Intake OCR of a scanned page (`EVIDENCE_OCR_EXECUTABLE`, `EVIDENCE_OCR_LANGUAGES`) | Yes (Tesseract) | Usable; installed separately |
| 3 | Question analysis, search, evidence check, effectivity, deterministic comparison & conflict screening | No | Handled by app code (rules + PostgreSQL) |
| 4 | On-demand PDF page OCR via stage `ocr` | Yes | Wired with loopback `ollama_local` vision; worker off by default (`EVIDENCE_OCR_AI_ENABLED=false`) |
| 5 | LLM `analyze` / `verify` stages | Legacy design | **Not wired** (no Gold per ADR-010); all 9 stages (`answer`, `summarize`, `report`, `expand`, `relation`, `label`, `ocr`, `embedding`, `rerank`) are wired under item 1 |

The `answer` stage receives at most 8 evidence items (trimmed to 1,200 characters each) and returns JSON `{"evidence_ids":[...]}` choosing at most 3 items. The model does not write citations or prose answers.

## 2. Configure Local / LAN models for text & evidence selection (`answer`, `summarize`, …)

This runs through Ollama (`ollama_local`), vLLM (`vllm_local`), or llama.cpp (`llama_cpp_local`). The endpoint has the form `http://127.0.0.1:<cổng>/v1` (`<cổng>` is the port).

| Machine tier | Minimum configuration | Suggested model | Download size* | Notes |
|---|---|---|---|---|
| A. An office machine, no discrete GPU | A CPU with 8 cores or more, 16 GB of RAM (32 GB recommended), an SSD | `gemma4:e2b` or `gemma4:e4b` | 4.6 to 7.5 GB (e2b); 6.6 to 9.5 GB (e4b) | For a trial only. Reading 4,000 tokens on a CPU can exceed 15 seconds (section 4) |
| B. A GPU with 8 to 12 GB of VRAM | An NVIDIA GPU of 8 GB or more, 16 GB of RAM | `gemma4:e4b` or `gemma4:12b` | 6.6 to 9.5 GB; 7.7 to 8.0 GB | The smallest configuration that should be used by someone trying the system |
| C. A GPU with 24 GB of VRAM | A 24 GB GPU (RTX 4090/3090 or equivalent), 32 GB of RAM | `gemma4:26b` (MoE, 3.8B active parameters) or `qwen3.6:27b` | 16 to 19 GB; 18 to 19 GB | A balance of quality and speed |
| D. A GPU of 32 GB or more, or 2 GPUs | 32 GB of VRAM, or 2×24 GB, and 64 GB of RAM | `gemma4:31b`, `qwen3.6:35b` (23 GB) | 19 to 20 GB; 23 GB | Use vLLM if many people ask at the same time |

\* The size of the model file in the Ollama library. Memory use while running is about 2 to 4 GB larger than the file, because of context memory. One GPU has to hold the model file plus this extra amount; otherwise Ollama moves part of the model to the CPU and it becomes markedly slower. Disk set aside for models: the sum of the files of the models that will be kept, plus 10 GB spare.

Reasons for the choice:

- **Gemma 4** (Google, Apache 2.0, according to [this comparison](https://codersera.com/blog/gemma-3-vs-qwen-3-in-depth-comparison-of-two-leading-open-source-llms/)): the [Ollama](https://ollama.com/library/gemma4) page lists an MMMLU score (multilingual) of 88.4% for 31B, 86.3% for 26B-A4B, 76.6% for E4B, and 67.4% for E2B. This is a general multilingual score, **not a score for Vietnamese alone**.
- **Qwen 3.6** ([Ollama](https://ollama.com/library/qwen3.6)): the 27B and 35B builds, with a 256K context. Many sources place the Qwen line among the leaders for Vietnamese support (for example [SiliconFlow](https://www.siliconflow.com/articles/en/best-open-source-LLM-for-Vietnamese)), but that source is a comparison written by a service provider, not an independent evaluation.
- Specialized Vietnamese models (Vistral, PhoGPT, SeaLLM, Sailor2) are not the default recommendation, because the standing of the 2026 builds cannot be verified and they do not have JSON support or long-context support of the same kind.

**Make the final choice by measuring on a real set of questions** (20 questions in Vietnamese, each with an evidence (căn cứ) answer chosen by the person who holds the business knowledge): compare the rate of choosing the correct evidence and the time taken. Do not choose from a general score table alone.

Suggested parameters in the Admin Portal: `temperature` from 0 to 0.2; `max_tokens` `512` for short `answer` evidence selection and at least `2,048` for profiles serving `summarize` (to avoid JSON truncation); for `report`, the runtime defaults to `4,096` output tokens (`force_max_tokens=True`) and allows raising `max_output_tokens` up to `8,192` and `timeout_seconds` up to `120` s under **2. Phân công AI → Nâng cao**. Turn on “Yêu cầu đầu ra JSON (chỉ bật nếu dịch vụ hỗ trợ)” (Require JSON output — enable only if the service supports it) on GPU hosts; on CPU-only small models, turning `json_mode` off avoids slow grammar-constrained decoding during long report synthesis. Set reasoning level `none` if the server accepts it. Ollama and vLLM can turn thinking mode off; if it cannot be turned off, raise `max_tokens` to 1,024–2,048 so the thinking portion does not cut the JSON short. The app strips a `<think>` block when the model emits one on its own.

## 3. OCR of a scanned page

| Tool | Status | Machine configuration | Notes |
|---|---|---|---|
| **Tesseract 5 with `vie` + `eng`** | Wired in code | CPU, 4 GB RAM, no GPU needed | Trial 1.3–1.7 s/A4 page (200 dpi) on Ryzen 9 6900HX. Document numbers and seals still need reviewer verification |
| **Ollama vision via stage `ocr`** | Wired in source; off by default | Depends on local RAM/GPU | Single-page loopback `ollama_local` vision; `qwen3.5:4b` was exercised on fictional scanned PDFs only |
| PaddleOCR (Vietnamese model) | Not wired in code | — | Not the current OCR backend |

Intake OCR continues using Tesseract. On-demand OCR AI reads one page on request without altering approved text or embeddings automatically.

## 4. How to measure whether a Local model is fast enough

One evidence-selection (căn cứ) turn is about 4,000 input tokens and under 100 output tokens.

- Time ≈ 4,000 ÷ prompt-read speed (tokens/second) + 100 ÷ generation speed (tokens/second).
- The recommended interactive target is under 15 seconds (code default/max for `EVIDENCE_AI_TIMEOUT_SECONDS` is 120 seconds; portable configs often set `15` or `30`). That interactive budget requires a prompt-read speed of about 400 tokens/second or higher.
- Measure with `ollama run <mô hình> --verbose`. Paste a prompt of about 12,000 Vietnamese characters and read `prompt eval rate` and `eval rate`.
- When a model host is unreachable (`AdapterError.unreachable`), the app applies a 60-second cooldown (`UNREACHABLE_COOLDOWN_SECONDS`); a plain read timeout (`ai_timeout`) falls back cleanly to deterministic search/diff output without hanging or triggering the 60-second cooldown.

## 5. Embedding, rerank (Local-only)

| Stage | Suggested Local option | Local machine configuration | Notes |
|---|---|---|---|
| `embedding` (**wired in code**) | `qwen3-embedding:0.6b` (1,024 dims); `BAAI/bge-m3`; `Vietnamese_Embedding_v2` | CPU works; 4 GB RAM; GPU speeds up indexing | Migration `0012` supports flexible per-model HNSW indexes in `embedding_indices` |
| `rerank` (**wired in code**, off by default) | `qwen3-reranker:0.6b` (via `scripts/local_reranker_server.py --ollama-url`); `BAAI/bge-reranker-v2-m3`; [ViRanker](https://arxiv.org/abs/2509.09131) | 8-core CPU, 4 GB RAM; GPU for >50 candidates | Strictly local/LAN only; `--ollama-url` mode requires no PyTorch |
| `analyze` / `verify` by LLM | Not used | — | Handled deterministically; no Gold set (ADR-010) |

## 6. Suggested starting set (Local / LAN)

| Situation | Suggested text / evidence-selection model (`LOCAL`) |
|---|---|
| Quick trial on the machine at hand | `gemma4:e4b` or `qwen3.5:4b` (measure latency first) |
| LAN trial with 5 to 20 people | `gemma4:26b` on a 24 GB GPU |
| Operational deployment within agency infrastructure | `gemma4:31b` or `qwen3.6:35b` on vLLM |

Pair each profile with one local fallback in the same data zone (`internal` or `restricted`) and run **Kiểm tra & Lưu** after configuration.

### CPU reranking on 28 December 2026

Search and chat reranking are independent and both default to off. The registry route for Qwen3-Reranker via Ollama scores each query and passage using yes/no probabilities. The default window is 40 candidates in groups of 10. The model sees up to 280 source characters near the densest cluster of matches, or the beginning when no offsets exist. Citation text and PDF offsets remain intact. The separate cross-encoder service uses its own input. Compare timings with the same model, number of passages and CPU load.
