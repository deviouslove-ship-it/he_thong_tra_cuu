-- Additive Vietnam legal hierarchy rules completing the VBQPPL + core administrative/Party
-- document taxonomy (Constitution, Presidential Orders, Decree-Laws, Joint Resolutions,
-- Supreme People's Court / Procuracy / State Audit, Telegrams, Conclusions, Regulations,
-- Statutes, and Charters).

INSERT INTO legal_authority_rules (
  rule_code, doc_type, issuing_body_pattern, authority_rank,
  authority_tier_label, is_ambiguous_without_issuer, match_priority, note
) VALUES
  (
    'constitution_national_assembly', 'constitution', NULL, 1,
    'Hiến pháp (Quốc hội)', FALSE, 10,
    'Luật cơ bản có hiệu lực pháp lý cao nhất do Quốc hội ban hành'
  ),
  (
    'decree_law_president', 'decree_law', NULL, 20,
    'Sắc lệnh (Chủ tịch nước)', FALSE, 100,
    'Sắc lệnh ban hành trong các giai đoạn lịch sử trước Hiến pháp hiện hành'
  ),
  (
    'joint_resolution_central', 'joint_resolution', NULL, 22,
    'Nghị quyết liên tịch (UBTVQH / Chính phủ / MTTQ)', FALSE, 100,
    'Nghị quyết liên tịch giữa UBTVQH hoặc Chính phủ với Đoàn Chủ tịch UBTƯ MTTQ Việt Nam'
  ),
  (
    'order_president', 'order', NULL, 25,
    'Lệnh (Chủ tịch nước)', FALSE, 100,
    'Lệnh của Chủ tịch nước'
  ),
  (
    'resolution_supreme_court_council', 'resolution',
    '(hoi dong tham phan|tandtc|toa an nhan dan toi cao)', 38,
    'Nghị quyết (Hội đồng Thẩm phán TAND tối cao)', FALSE, 25,
    'Nghị quyết của Hội đồng Thẩm phán Tòa án nhân dân tối cao'
  ),
  (
    'circular_judicial_audit', 'circular',
    '(chanh an|tandtc|toa an nhan dan toi cao|vien truong|vksndtc|vien kiem sat nhan dan toi cao|tong kiem toan|kiem toan nha nuoc)', 39,
    'Thông tư (Chánh án TANDTC / Viện trưởng VKSNDTC / Tổng Kiểm toán nhà nước)', FALSE, 50,
    'Thông tư của Chánh án TANDTC, Viện trưởng VKSNDTC hoặc Tổng Kiểm toán nhà nước'
  ),
  (
    'decision_state_audit', 'decision',
    '(tong kiem toan|kiem toan nha nuoc)', 40,
    'Quyết định (Tổng Kiểm toán nhà nước)', FALSE, 25,
    'Quyết định của Tổng Kiểm toán nhà nước'
  ),
  (
    'telegram_prime_minister', 'telegram', 'thu tuong', 36,
    'Công điện (Thủ tướng Chính phủ)', FALSE, 20,
    'Công điện chỉ đạo điều hành của Thủ tướng Chính phủ'
  ),
  (
    'telegram_fallback_ambiguous', 'telegram', NULL, 55,
    'Công điện (cần xác định cơ quan ban hành)', TRUE, 900,
    'Không tự suy đoán thứ bậc khi thiếu cơ quan ban hành công điện'
  ),
  (
    'conclusion_fallback_ambiguous', 'conclusion', NULL, 100,
    'Kết luận (cần xác định cơ quan ban hành)', TRUE, 900,
    'Kết luận cần đối chiếu cơ quan/cấp ban hành'
  ),
  (
    'regulation_fallback_ambiguous', 'regulation', NULL, 100,
    'Quy định (cần xác định cơ quan ban hành)', TRUE, 900,
    'Quy định cần đối chiếu cơ quan/cấp ban hành'
  ),
  (
    'statute_fallback_ambiguous', 'statute', NULL, 100,
    'Quy chế (cần xác định cơ quan ban hành)', TRUE, 900,
    'Quy chế cần đối chiếu cơ quan/cấp ban hành'
  ),
  (
    'charter_fallback_ambiguous', 'charter', NULL, 100,
    'Điều lệ (cần xác định cơ quan ban hành)', TRUE, 900,
    'Điều lệ cần đối chiếu cơ quan/tổ chức ban hành'
  )
ON CONFLICT (rule_code) DO NOTHING;
