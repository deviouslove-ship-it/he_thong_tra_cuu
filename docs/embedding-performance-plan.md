# Phương án tối ưu thời gian embedding

## Hiện trạng đo được

- Corpus tham chiếu: **4.796 nút** đã duyệt, khoảng **8,4 phút** cho một lượt
  rebuild trên CPU (≈ **670 nút/phút**, ~0,09 s/nút) với `qwen3-embedding:0.6b`
  qua Ollama và batch mặc định 16.
- Nút chưa đổi model: hệ thống đã có chế độ **catch-up** (chỉ embed nút còn thiếu)
  và **tái sử dụng vector** khi model/chiều không đổi; ETA trong preflight đã tính
  theo latency đo thật (`estimate_embedding_seconds = to_embed × latency`).

## Các phương án, xếp theo mức hiệu quả/chi phí

| # | Phương án | Lợi ích ước tính | Chi phí / rủi ro |
|---|---|---|---|
| 1 | **Chỉ chạy catch-up thay vì rebuild** khi model không đổi | Thời gian tỉ lệ với số nút mới (thường vài chục nút: vài giây) | Không có; đã hỗ trợ trong UI Embedding |
| 2 | **Tăng batch size** 16 → 32/64 (form nhập “Số nút mỗi lô”) | Giảm overhead HTTP ~10–25%; không giảm compute CPU | Cần đo lại latency thực tế; batch quá lớn tăng RAM |
| 3 | **Song song hoá lượt gọi** khi endpoint là LAN/GPU (vLLM/llama.cpp nhiều slot) | 2–4× nếu server có concurrency | CPU-only/Ollama một slot: không tăng, có thể chậm hơn |
| 4 | **Giảm số chiều** 1024 → 512/256 nếu model hỗ trợ Matryoshka (`params.dimensions`) | ~1,5–2× tốc độ và giảm dung lượng index | Mất recall; phải đo lại bộ đánh giá tìm kiếm trước khi chốt |
| 5 | **Chạy model trên GPU** hoặc runtime tăng tốc (CUDA/OpenVINO/llama.cpp GPU) | 5–10× | Cần GPU/driver; thay đổi hạ tầng |
| 6 | **Chạy nền ngoài giờ** + theo dõi `rate_per_minute` | Không ảnh hưởng người dùng | Không giảm tổng thời gian |
| 7 | **Tự động catch-up sau khi duyệt văn bản** | Vector luôn mới, không phải rebuild lớn | Cần thêm hàng đợi/worker; đã có `EmbeddingWorker` để tái sử dụng |

## Đề xuất thứ tự thực hiện

1. **Ngay**: dùng nút “Kiểm tra và bổ sung vector còn thiếu” (catch-up) thay vì
   “Tạo chỉ mục mới từ đầu”; đặt batch 32 và đo lại `rate_per_minute`.
2. **Ngắn hạn**: nếu có endpoint LAN/GPU, thêm cấu hình concurrency cho worker
   (2–4 request song song) và benchmark; với Ollama CPU giữ tuần tự.
3. **Trung hạn**: thử `dimensions=512` trên cùng corpus, so recall@10 và thời gian;
   chỉ chấp nhận nếu recall giảm ≤ 2%.
4. **Dài hạn**: chuyển embedding sang GPU hoặc dịch vụ embedding riêng trong LAN;
   giữ worker hiện tại làm hàng đợi và cơ chế chuyển index an toàn.

## Cách đo

```powershell
# Trong Admin Portal → Embedding: chạy preflight, ghi lại to_embed và estimated_seconds;
# sau khi job chạy, ghi rate_per_minute thực tế và so sánh.
# Với corpus lớn, chạy catch-up sau khi duyệt một lô văn bản thay vì rebuild toàn bộ.
```

Không nên tăng song song trên máy CPU-only vì model thường chỉ có một slot; đo
`rate_per_minute` trước/sau mỗi thay đổi để tránh tối ưu cảm tính.
