# Cấu hình triển khai sản xuất: 1 hoặc 2 Server Dell PowerEdge R760 (Windows Server 2025)

Bộ file mẫu phục vụ vận hành tới **10.000 phiên người dùng** (mục tiêu thiết kế S2 ≈ 150 tìm kiếm/giây, chịu đột biến S3 ≈ 333 tìm kiếm/giây) trên phần cứng đã thẩm định:

- **Máy chủ:** 1 hoặc 2 × Dell PowerEdge R760 (2× Xeon Gold 5420+ = 56 nhân / 112 luồng, 256 GB DDR5, 4× 1,92 TB SATA SSD, 2× 10 GbE, Dual 32 Gb FC HBA, Windows Server 2025 Standard).
- **GPU:** 1× NVIDIA RTX 5880 Ada (48 GB GDDR6 ECC) mỗi máy chủ.
- **Lưu trữ SAN:** Dell ME5012 (12× 7,68 TB SSD SAS, Dual Active Controller) + Switch FC Connectrix DS-6610B-L (32 Gb FC).

## 1. Kiến trúc triển khai

```mermaid
flowchart TB
  U[10.000 trình duyệt LAN - HTTPS bắt buộc] --> LB[Caddy Reverse Proxy / Load Balancer - TLS 1.2+]
  LB -->|HTTPS nội bộ ADR-012| S1[Server R760 #1: 10-12 API Services + 1 Worker Service]
  LB -->|HTTPS nội bộ - nếu chạy 2 server| S2[Server R760 #2: 10-12 API Services]
  S1 --> VS[(Valkey / Memurai RAM-only - tắt RDB & AOF)]
  S2 --> VS
  S1 --> PG[(PostgreSQL 18.6 Windows Service - 256 GB RAM tuning)]
  S2 --> PG
  S1 --> AI1[RTX 5880 #1: llama-server 9B + Embed + Reranker]
  S2 --> AI2[RTX 5880 #2: llama-server 9B + Embed + Reranker]
  PG --> SAN[(Dell ME5012 SAN - PDF gốc mã hóa & Backup)]
```

## 2. Phân bổ tài nguyên đề xuất (mỗi Server R760)

| Thành phần | Quy mô | Tham số môi trường trọng yếu |
|---|---|---|
| **API Services** | 10–12 dịch vụ độc lập (WinSW/NSSM), cổng `8001`–`8012` | `EVIDENCE_EMBEDDING_WORKER=false`, `EVIDENCE_CONFLICT_SCAN_WORKER=false`, `EVIDENCE_OCR_AI_ENABLED=false`, `EVIDENCE_DB_POOL_MIN=2`, `EVIDENCE_DB_POOL_MAX=12`, `EVIDENCE_SEARCH_SLOTS=8`, `EVIDENCE_SEARCH_QUEUE_WAIT_SECONDS=3.0`, `EVIDENCE_AUTH_SLOTS=8`, `EVIDENCE_AI_EXPAND_ON_SEARCH=false`, `EVIDENCE_STATE_STORE_URL=redis://...` |
| **Background Worker Service** | **Chỉ 1 dịch vụ duy nhất** trên toàn cụm (Server #1) | `EVIDENCE_EMBEDDING_WORKER=true`, `EVIDENCE_CONFLICT_SCAN_WORKER=true`, `EVIDENCE_OCR_AI_ENABLED=true`, `EVIDENCE_BG_DB_POOL_MAX=6` |
| **PostgreSQL 18.6** | Dịch vụ Windows (data trên SSD cục bộ; bản gốc & backup trên SAN) | Áp dụng `postgresql.r760.conf.example` (`shared_buffers=48GB`, `effective_cache_size=160GB`, `work_mem=32MB`, `max_connections=250`, `jit=off`) |
| **Valkey / Memurai (Q4)** | 1 dịch vụ RAM-only (`save ""`, `appendonly no`) | Áp dụng `valkey-ram-only.conf.example` (cần cài `redis>=5` vào venv khi bật `EVIDENCE_STATE_STORE_URL` chia sẻ rate limit toàn cụm; Caddy dùng `lb_policy cookie` để giữ `ResultSetStore`/phiên chat đúng worker) |
| **GPU RTX 5880 Ada (48 GB)** | 3 cổng tách biệt (xem `ai-engines-r760.ps1.example`) | Cổng `11435`: `Qwen3.5-9B` (`llama-server` CUDA native, ~18–22 GB VRAM); Cổng `11436`: Embedding (~1–4 GB); Cổng `11437`: Cross-Encoder Reranker (~2 GB) |

## 3. Lưu ý vận hành bắt buộc

1. **Chống mòn SSD SATA 1 DWPD:** Theo dõi SMART/iDRAC cho cụm SSD nội bộ chứa WAL của PostgreSQL; định kỳ chạy `VACUUM ANALYZE` và kiểm tra kích thước `pg_wal`.
2. **Bảo toàn Q1 & Q5:** Không bật cache bỏ qua DB cho `resolve_token` (đạt 0 giây thu hồi cho 100% tài khoản); giữ nguyên `AuditBatchWriter` (mỗi server chỉ 1 writer gom lô cho tất cả worker hoặc tối đa 1 writer/worker — tranh khóa gần như bằng 0).
3. **Bật Cross-Encoder Reranker:** Trên RTX 5880 đặt `EVIDENCE_RERANK_BACKEND=cross_encoder`, `EVIDENCE_CROSS_ENCODER_URL=http://127.0.0.1:11437`, `EVIDENCE_CROSS_ENCODER_TIMEOUT_SECONDS=5.0`, `EVIDENCE_CHAT_RERANK_ENABLED=true`.
4. **Sau khi nâng cấp `vietnamese-tone-v4` và migration `0026`:** Chạy backfill chuẩn hóa theo lô (`scripts/backfill_search_normalization.py`), nạp từ điển viết tắt pháp lý (`scripts/seed_legal_abbreviations.py`), và gọi `SELECT app_refresh_corpus_stats();` để kích hoạt bảng IDF cache.
5. **Checklist Load Test trước nghiệm thu trên server thật:**
   - Chạy `scripts/load_test_baseline.py --documents 1000 --nodes-per-document 100 --concurrency 64` → xác nhận `0` lỗi 429/5xx, `chain_valid: true`.
   - Chạy soak test 4 giờ ở mức tải S2 (150 tìm kiếm/s) + burst S3 (333 tìm kiếm/s trong 60 s) → xác nhận RAM ổn định, không rò socket `TIME_WAIT`, `verify_audit_chain()` sạch 100%.
