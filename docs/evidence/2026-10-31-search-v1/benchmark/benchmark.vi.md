# Benchmark tổng hợp Search v1 (HƯ CẤU)

**Ngôn ngữ / Language:** Tiếng Việt · [English](benchmark.md)

- Bộ dữ liệu: 1000 văn bản x 100 node = 100000 node
- Số node đã xác minh: 100000
- Thời gian nạp dữ liệu mẫu: 18.76 s
- Cụm từ p50/p95: 243.62 / 324.31 ms
- Từ khóa p50/p95: 255.57 / 268.95 ms
- Truy vấn rỗng p50/p95: 62.61 / 62.61 ms
- Lệnh gọi API mặc định (đếm xấp xỉ, giới hạn 500): độ trễ 338.66 ms, văn bản 1000, approximate_hidden 0
- Target p95 (tạm, chưa chốt): 300 ms — chỉ có hiệu lực trên máy Windows đích.
- Kết luận theo mục tiêu tổng hợp: p95 cụm từ = 324.31 ms (vượt mục tiêu tạm 300 ms).
- `enable_seqscan` giữ mặc định; không ép tắt seqscan.

## Thiết lập planner

| Thiết lập | Giá trị |
|---|---|
| default_statistics_target | 100  |
| effective_cache_size | 524288 8kB |
| enable_bitmapscan | on  |
| enable_indexscan | on  |
| enable_seqscan | on  |
| jit | on  |
| maintenance_work_mem | 65536 kB |
| max_parallel_workers_per_gather | 2  |
| random_page_cost | 4  |
| seq_page_cost | 1  |
| work_mem | 4096 kB |

## Kế hoạch truy vấn cụm từ (EXPLAIN ANALYZE)

- Thực thi: 66.81 ms; lập kế hoạch: 5.425 ms
- `document_nodes_search_word_gin` trong kế hoạch: True

| Độ sâu | Node | Quan hệ | Index | Thời gian thực (ms) | Số dòng thực | Vòng lặp |
|---|---|---|---|---|---|---|
| 0 | Limit | None | None | 66.57 | 50.0 | 1 |
| 1 | Sort | None | None | 66.564 | 50.0 | 1 |
| 2 | Nested Loop | None | None | 65.81 | 1000.0 | 1 |
| 3 | Nested Loop | None | None | 32.608 | 1000.0 | 1 |
| 4 | Nested Loop | None | None | 30.777 | 1000.0 | 1 |
| 5 | Nested Loop | None | None | 26.66 | 1000.0 | 1 |
| 6 | Nested Loop | None | None | 23.171 | 1000.0 | 1 |
| 7 | Hash Join | None | None | 20.869 | 1000.0 | 1 |
| 8 | Unique | None | None | 0.774 | 1000.0 | 1 |
| 9 | Sort | None | None | 0.539 | 1000.0 | 1 |
| 10 | Seq Scan | document_versions | None | 0.307 | 1000.0 | 1 |
| 8 | Hash | None | None | 19.492 | 1000.0 | 1 |
| 9 | Bitmap Heap Scan | document_nodes | None | 18.915 | 1000.0 | 1 |
| 10 | Bitmap Index Scan | None | document_nodes_search_word_gin | 0.269 | 1000.0 | 1 |
| 7 | Index Scan | documents | documents_pkey | 0.002 | 1.0 | 1000 |
| 6 | Index Scan | source_spans | source_spans_pkey | 0.003 | 1.0 | 1000 |
| 5 | Index Scan | source_pages | source_pages_pkey | 0.004 | 1.0 | 1000 |
| 4 | Index Scan | source_provenance | source_provenance_document_version_id_key | 0.001 | 1.0 | 1000 |
| 3 | Limit | None | None | 0.002 | 0.0 | 1000 |
| 4 | Sort | None | None | 0.002 | 0.0 | 1000 |
| 5 | Nested Loop | None | None | 0.001 | 0.0 | 1000 |
| 6 | Index Scan | node_effective_intervals | node_effective_intervals_lookup | 0.001 | 0.0 | 1000 |
| 6 | Index Scan | effectivity_snapshot_revisions | effectivity_snapshot_revisions_pkey | 0.0 | 0 | 0 |

Dữ liệu sinh tổng hợp, không phải văn bản pháp luật; không dùng số này để tuyên bố chất lượng search.
