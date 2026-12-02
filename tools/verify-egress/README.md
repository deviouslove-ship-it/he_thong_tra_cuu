# verify-egress

Script `tools/verify-egress/verify_egress.py` đã có trong repo (`--allow-host`, `--timeout`) để kiểm tra probe egress fail-closed trước khi triển khai; cần chạy trực tiếp trên máy Windows đích sau khi áp dụng firewall allowlist:

- Thử cả DNS (`socket.getaddrinfo` port 443) và HTTP `HEAD` tới danh sách host cho phép.
- Chỉ loopback/LAN được duyệt mới được phép; không tự nới firewall hoặc chuyển route.
- Script xuất JSON dạng `{"dns": [...], "http": [...], "ok": ...}` (không tự ghi `timestamp`, `profile` hay `policy_revision` trong JSON; khi nghiệm thu thực tế cần lưu kèm thời điểm chạy, profile cấu hình và log cấu hình firewall/cách ly mạng).

Gate Local Mode chỉ đạt khi có log probe thật trên máy đích, không chỉ unit test.
