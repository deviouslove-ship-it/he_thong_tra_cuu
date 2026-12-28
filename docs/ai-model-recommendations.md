# Đề xuất mô hình AI theo từng mục cấu hình

Cập nhật 14/12/2026 (phiên bản `1.8.5` — chỉ dùng mô hình AI cục bộ / LAN theo ADR-011). Bảng gợi ý và phép đo ban đầu bên dưới là tài liệu tham khảo thời điểm 06/11/2026, không phải cấu hình vận hành bắt buộc; tốc độ chạy Local là ước tính trên phần cứng tham chiếu và cần đo trực tiếp trên máy đích (mục 4). Cấu hình máy chủ sản xuất 1–2 × Dell PowerEdge R760 + GPU RTX 5880 Ada (48 GB) xem tại [`deploy/r760-production/README.md`](../deploy/r760-production/README.md).

> **Trạng thái mã nguồn hiện hành (14/12/2026):**
> - **Các giai đoạn trong Model Registry đã nối mã đầy đủ (`ACTIVE_STAGES` trong `backend/app/model_registry/stages.py`):** `answer`, `summarize` (Tổng quan AI & Diễn giải AI có kiểm chứng bằng mã; `ai_label_budget=0` mặc định để tránh trễ gán nhãn), `report` (Tổng hợp & Báo cáo nhiều tài liệu, hỗ trợ đặt timeout tới **120 giây** theo migration `0031`, mặc định **4.096 token** và tới **8.192 token đầu ra** với `force_max_tokens=True` vượt trần nhỏ của hồ sơ Q&A; khi chưa gán riêng sẽ dùng chung route của `summarize` nhưng vẫn áp dụng chính sách giới hạn riêng của `report` và ghi log `stage='report'`), `expand` (mở rộng khái niệm — **tắt tự động mặc định** `EVIDENCE_AI_EXPAND_ON_SEARCH=false`, chỉ chạy khi người dùng chọn hoặc qua từ điển `concept_terms` đã duyệt), `relation` (đề xuất quan hệ hiệu lực và sàng lọc mâu thuẫn), `label` (đề xuất nhãn nội dung), `embedding` (tạo vector qua `storage/embeddings.py` với `EVIDENCE_EMBED_TEXT_CHARS=2000`, HNSW `m=16, ef_construction=128` và `storage/embedding_jobs.py`), `rerank` (xếp hạng lại tùy chọn qua LLM hoặc `scripts/local_reranker_server.py` — hỗ trợ cả PyTorch lẫn chế độ gọi Ollama không cần PyTorch `--ollama-url`/`--ollama-model` cho `qwen3-reranker:0.6b` GGUF, mặc định tắt `EVIDENCE_RERANK_DEFAULT=false`, `EVIDENCE_CHAT_RERANK_ENABLED=false`) và `ocr` (đọc ảnh trang bằng hồ sơ Ollama vision loopback-only, worker mặc định tắt `EVIDENCE_OCR_AI_ENABLED=false`).
> - **Tối ưu runtime AI (04/12/2026):** dùng chung `httpx.AsyncClient` connection pool, mặc định `think=False` trên adapter `ollama_local` (và truyền `chat_template_kwargs` trên adapter tương thích OpenAI để tắt suy nghĩ không cần thiết), nâng giới hạn đồng thời mặc định `EVIDENCE_AI_DEFAULT_MAX_CONCURRENCY=8`.
> - **Chỉ chạy AI cục bộ / LAN (`LOCAL`):** đã loại bỏ hoàn toàn chế độ API ngoài, nhà cung cấp đám mây và `secret_store.py`. Nếu máy chủ AI trong LAN (đã khai báo trong `EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS`) yêu cầu Bearer token, đặt biến `EVIDENCE_LOCAL_AI_TOKEN` ở môi trường backend.
> - **Chiều vector (`0012_comprehensive_search.sql`):** bảng `node_embeddings` hỗ trợ chỉ mục HNSW riêng theo từng model và số chiều trong `embedding_indices` (cấu hình tham chiếu đã thử `qwen3-embedding:0.6b` 1.024 chiều qua Ollama; có thể nâng lên `Qwen3-Embedding-4B` trên GPU có VRAM rộng hơn bằng quy trình rebuild chỉ mục trong tab **Embedding**).
> - **Kiểm thử thực nghiệm trên kho 720 văn bản (09/12/2026):** đã kiểm chứng trực tiếp tổ hợp `qwen3.5:4b` (GGUF `Q4_K_M`, thay `qwen3:1.7b`) + `qwen3-reranker:0.6b` (GGUF `Q8_0` qua `local_reranker_server.py --ollama-url`) + `qwen3-embedding:0.6b` qua Ollama cục bộ: hỏi đáp căn cứ, Diễn giải AI (`summarize` ~48 s), rà soát mâu thuẫn AI (~13,7 s) và rerank cross-encoder (~3,4 s cho top 10 ứng viên) đều hoạt động ổn định; riêng tóm tắt AI cho cặp so sánh rất lớn (>500 điều khoản) trên CPU thuần có thể chạm ngưỡng `EVIDENCE_AI_TIMEOUT_SECONDS=120` và tự động rơi về chế độ diff xác định an toàn (`deterministic_fallback`). Model Registry luôn chọn model theo cấu hình thực tế (khuyến nghị `max_tokens >= 2048` cho hồ sơ `summarize` để tránh cụt JSON).

## 1. App có những mục cấu hình nào

| # | Mục cấu hình (nơi đặt) | Dùng mô hình? | Trạng thái |
|---|---|---|---|
| 1 | Admin Portal → Mô hình AI (`ollama_local`, `vllm_local`, `llama_cpp_local`, `openai_compatible` nội bộ/LAN), mọi giai đoạn | Có | Dùng được (`LOCAL` only) |
| 2 | OCR trang scan lúc nhập tài liệu (`EVIDENCE_OCR_EXECUTABLE`, `EVIDENCE_OCR_LANGUAGES`) | Có (Tesseract) | Dùng được, cần cài ngoài |
| 3 | Phân tích câu hỏi, tìm kiếm, kiểm tra căn cứ, hiệu lực, so sánh & rà soát mâu thuẫn xác định | Không | Do mã của app xử lý (quy tắc + PostgreSQL) |
| 4 | Đọc ảnh trang PDF theo yêu cầu qua stage `ocr` | Có | Đã nối mã với `ollama_local` vision (loopback); worker mặc định tắt (`EVIDENCE_OCR_AI_ENABLED=false`) |
| 5 | Giai đoạn `analyze` / `verify` bằng LLM | Thiết kế cũ | **Không nối mã** (ADR-010 không dùng Gold); cả 9 giai đoạn `answer`, `summarize`, `report`, `expand`, `relation`, `label`, `ocr`, `embedding`, `rerank` đã nối mã ở mục 1 |

Giai đoạn `answer` làm một việc: nhận tối đa 8 căn cứ (mỗi căn cứ cắt 1.200 ký tự, khoảng 3.000 đến
4.000 token) và trả JSON `{"evidence_ids":[...]}` chọn tối đa 3 căn cứ. Mô hình không viết câu trả lời, không
viết trích dẫn. Vì vậy không cần mô hình lớn; cần hiểu tiếng Việt của văn bản hành chính, nghiệp vụ, tuân thủ
định dạng JSON và phản hồi trong ngân sách 15 giây khuyến nghị (mặc định & trần trong code `EVIDENCE_AI_TIMEOUT_SECONDS` là 120 giây; OCR tối đa 300 giây).

## 2. Cấu hình Local / LAN cho sinh văn bản và chọn căn cứ (`answer`, `summarize`, …)

Chạy qua Ollama (`ollama_local`), vLLM (`vllm_local`) hoặc llama.cpp (`llama_cpp_local`). Endpoint dạng
`http://127.0.0.1:<cổng>/v1`.

| Bậc máy | Cấu hình tối thiểu | Mô hình đề xuất | Dung lượng tải về* | Ghi chú |
|---|---|---|---|---|
| A. Máy văn phòng, không GPU rời | CPU 8 nhân trở lên, RAM 16 GB (khuyến nghị 32 GB), SSD | `gemma4:e2b` hoặc `gemma4:e4b` | 4,6 đến 7,5 GB (e2b); 6,6 đến 9,5 GB (e4b) | Chỉ để thử. Đọc 4.000 token trên CPU có thể vượt 15 giây (mục 4) |
| B. GPU 8 đến 12 GB VRAM | GPU NVIDIA 8 GB trở lên, RAM 16 GB | `gemma4:e4b` hoặc `gemma4:12b` | 6,6 đến 9,5 GB; 7,7 đến 8,0 GB | Cấu hình nhỏ nhất nên dùng cho người thử |
| C. GPU 24 GB VRAM | GPU 24 GB (RTX 4090/3090 hoặc tương đương), RAM 32 GB | `gemma4:26b` (MoE, 3,8B tham số hoạt động) hoặc `qwen3.6:27b` | 16 đến 19 GB; 18 đến 19 GB | Cân bằng chất lượng và tốc độ |
| D. GPU 32 GB trở lên hoặc 2 GPU | 32 GB VRAM hoặc 2×24 GB, RAM 64 GB | `gemma4:31b`, `qwen3.6:35b` (23 GB) | 19 đến 20 GB; 23 GB | Dùng vLLM nếu nhiều người hỏi đồng thời |

\* Kích thước tệp mô hình trên thư viện Ollama. Dung lượng bộ nhớ khi chạy lớn hơn tệp khoảng 2 đến 4 GB do
bộ nhớ ngữ cảnh. Một GPU phải chứa được tệp mô hình cộng phần này, nếu không Ollama chuyển một phần sang CPU và
chậm đi rõ rệt. Ổ đĩa dành cho mô hình: bằng tổng tệp các mô hình định giữ, cộng 10 GB dư.

Lý do chọn:

- **Gemma 4** (Google, Apache 2.0 theo [bài so sánh](https://codersera.com/blog/gemma-3-vs-qwen-3-in-depth-comparison-of-two-leading-open-source-llms/)): trang
  [Ollama](https://ollama.com/library/gemma4) ghi điểm MMMLU (đa ngôn ngữ) 88,4% cho 31B, 86,3% cho 26B-A4B,
  76,6% cho E4B, 67,4% cho E2B. Đây là điểm đa ngôn ngữ chung, **không phải điểm tiếng Việt riêng**.
- **Qwen 3.6** ([Ollama](https://ollama.com/library/qwen3.6)): bản 27B và 35B, ngữ cảnh 256K. Dòng Qwen được
  nhiều nguồn xếp trong nhóm đầu về hỗ trợ tiếng Việt (ví dụ [SiliconFlow](https://www.siliconflow.com/articles/en/best-open-source-LLM-for-Vietnamese)), nhưng nguồn
  này là bài so sánh của một nhà cung cấp dịch vụ, không phải đánh giá độc lập.
- Các mô hình tiếng Việt chuyên biệt (Vistral, PhoGPT, SeaLLM, Sailor2) không được đề xuất mặc định vì không
  kiểm chứng được tình trạng bản 2026 và không có hỗ trợ JSON/ngữ cảnh dài tương đương.

**Chọn cuối cùng bằng phép đo trên bộ câu hỏi thật** (20 câu tiếng Việt, mỗi câu có đáp án căn cứ do người nắm
nghiệp vụ chọn): so tỷ lệ chọn đúng căn cứ và thời gian. Không chọn chỉ bằng bảng điểm chung.

Tham số đề xuất trong Admin Portal: `temperature` 0 đến 0,2; `max_tokens` `512` cho giai đoạn chọn căn cứ `answer`, tối thiểu `2.048` cho hồ sơ dùng chung `summarize` (để tránh cụt JSON); với giai đoạn `report`, hệ thống mặc định dùng `4.096` token đầu ra (`force_max_tokens=True`) và có thể mở **2. Phân công AI → Nâng cao** để đặt `max_output_tokens` tới `8.192` và `timeout_seconds` tới `120` giây. Bật "Yêu cầu đầu ra JSON (chỉ bật nếu dịch vụ hỗ trợ)" khi chạy trên GPU; trên máy chỉ dùng CPU với model nhỏ có thể tắt `json_mode` nếu bị chậm khi sinh báo cáo dài. Mức suy luận `none` nếu máy chủ nhận tham số này. Ollama và vLLM cho phép tắt chế độ suy nghĩ; nếu không tắt được, tăng `max_tokens` lên 1.024–2.048 để phần suy nghĩ không làm cụt JSON. App có bóc tách khối `<think>` khi mô hình tự sinh.

## 3. OCR trang scan

| Công cụ | Trạng thái | Cấu hình máy | Ghi chú |
|---|---|---|---|
| **Tesseract 5 với `vie` + `eng`** | Đã nối mã | CPU, RAM 4 GB, không cần GPU | Đo thử 1,3 đến 1,7 giây/trang A4 (200 dpi) trên Ryzen 9 6900HX. Đọc con dấu và số hiệu kém; số hiệu phải lấy từ tên tệp |
| **Ollama vision qua stage `ocr`** | Đã nối mã trong source; mặc định tắt | Tùy model, RAM/GPU và máy chủ Local; chưa chốt mức tối thiểu | Đọc trang được yêu cầu; local-only, không gửi ảnh sang API; kết quả là đề xuất chưa xác minh. `qwen3.5:4b` chỉ được thử trên dữ liệu ảnh hư cấu, chưa đủ kết luận độ chính xác tổng quát |
| PaddleOCR (mô hình tiếng Việt) | Chưa nối mã | Chưa chốt | Không phải backend OCR hiện tại |

Tesseract tiếp tục dùng trong luồng nạp/trích xuất tài liệu. OCR AI là luồng đọc ảnh theo yêu cầu của một trang trong chat hoặc tạo đề xuất quản trị; nó không thay thế Tesseract, không chạy ngầm trên toàn kho và không tự cập nhật chữ đã duyệt. Tốc độ, chất lượng, RAM/GPU của các máy đích cần đo riêng; không dùng số liệu OCR Tesseract làm ước lượng cho Qwen.

## 4. Cách đo mô hình Local có đủ nhanh không

Một lượt chọn căn cứ gồm khoảng 4.000 token đầu vào và dưới 100 token đầu ra.

- Thời gian ≈ 4.000 ÷ tốc độ đọc prompt (token/giây) + 100 ÷ tốc độ sinh (token/giây).
- Mục tiêu khuyến nghị cho luồng tương tác là dưới 15 giây (mặc định code `EVIDENCE_AI_TIMEOUT_SECONDS=120`; các gói triển khai có thể đặt `15` hoặc `30`). Cần tốc độ đọc prompt từ khoảng 400 token/giây trở lên để đạt dưới 15 giây.
- Đo bằng `ollama run <mô hình> --verbose`, dán một prompt khoảng 12.000 ký tự tiếng Việt, đọc dòng
  `prompt eval rate` và `eval rate`.
- CPU thường đọc prompt ở mức vài chục đến vài trăm token/giây, nên bậc A có nguy cơ vượt giới hạn. Khi model **không thể kết nối** (`unreachable`), app tạm bỏ qua hồ sơ đó trong 60 giây (`UNREACHABLE_COOLDOWN_SECONDS`); nếu chỉ quá thời gian đọc (`ai_timeout`), lượt đó vẫn trả căn cứ theo xếp hạng tìm kiếm mà không treo và không khóa 60 giây.

## 5. Tham khảo embedding, rerank (Local-only)

| Giai đoạn | Đề xuất Local | Cấu hình máy Local | Ghi chú |
|---|---|---|---|
| `embedding` (tìm theo ngữ nghĩa, **đã nối mã**) | `qwen3-embedding:0.6b` (1.024 chiều); `BAAI/bge-m3`; `Vietnamese_Embedding_v2` | CPU được; RAM 4 GB; GPU tăng tốc tạo chỉ mục | Migration `0012` hỗ trợ chỉ mục HNSW theo từng model và số chiều (`embedding_indices`) |
| `rerank` (xếp lại ứng viên, **đã nối mã**, mặc định tắt) | `qwen3-reranker:0.6b` (qua `scripts/local_reranker_server.py --ollama-url`); `BAAI/bge-reranker-v2-m3`; [ViRanker](https://arxiv.org/abs/2509.09131) | CPU 8 nhân, RAM 4 GB; GPU nếu xếp lại hơn 50 ứng viên mỗi câu | Bắt buộc chạy cục bộ/LAN nội bộ; chế độ `--ollama-url` không cần PyTorch |
| `analyze` / `verify` bằng LLM | Không dùng | — | Ứng dụng xử lý xác định và không triển khai Gold (ADR-010) |

## 6. Bộ cấu hình khởi đầu đề xuất (Local / LAN)

| Tình huống | Gợi ý mô hình sinh văn bản / căn cứ (`LOCAL`) |
|---|---|
| Thử nhanh trên máy hiện tại | `gemma4:e4b` hoặc `qwen3.5:4b` (đo thời gian trước) |
| Chạy thử LAN với 5 đến 20 người | `gemma4:26b` trên GPU 24 GB |
| Vận hành thật, dữ liệu tại cơ quan | `gemma4:31b` hoặc `qwen3.6:35b` trên vLLM |

Mọi hồ sơ nên đặt một hồ sơ dự phòng cục bộ cùng vùng dữ liệu (`internal` hoặc `restricted`) và bấm **Kiểm tra & Lưu** sau khi nhập.

### Xếp hạng lại trên CPU ngày 28/12/2026

Tìm kiếm và Hỏi đáp có cấu hình xếp hạng lại độc lập, mặc định đều tắt. Với Qwen3-Reranker qua Ollama trong danh mục mô hình, ứng dụng chấm từng cặp câu hỏi và đoạn theo xác suất yes/no. Mặc định xét 40 ứng viên theo nhóm 10. Đầu vào lấy tối đa 280 ký tự quanh nơi tập trung nhiều vị trí khớp nhất. Nếu thiếu vị trí khớp, ứng dụng lấy phần đầu đoạn. Văn bản trích dẫn và tọa độ PDF vẫn giữ nguyên. Dịch vụ cross-encoder riêng có đầu vào riêng. Khi so sánh thời gian, giữ nguyên mô hình, số đoạn và tải CPU.
