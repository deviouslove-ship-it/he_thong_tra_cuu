export const ROLE_LABELS: Record<string, string> = {
  USER: "Người tra cứu",
  CURATOR: "Biên tập nguồn",
  REVIEWER: "Thẩm định nguồn",
  SYS_ADMIN: "Quản trị hệ thống",
  AUDITOR: "Kiểm toán",
};

export function formatRoleLabel(role: string): string {
  return ROLE_LABELS[role] ?? "Vai trò hệ thống";
}

export function formatRoleList(roles: readonly string[]): string {
  if (roles.length === 0) return "Chưa gán vai trò";
  return roles.map((role) => formatRoleLabel(role)).join(", ");
}

export const AUDIT_ACTION_LABELS: Record<string, string> = {
  "auth.login": "Đăng nhập",
  "auth.login_failed": "Đăng nhập thất bại",
  "auth.logout": "Đăng xuất",
  "auth.password_changed": "Đổi mật khẩu",
  "admin.create_category": "Tạo danh mục",
  "admin.update_category": "Cập nhật danh mục",
  "admin.delete_category": "Xóa danh mục",
  "admin.upsert_user": "Tạo / cập nhật tài khoản",
  "admin.create_user": "Tạo tài khoản",
  "admin.update_user": "Cập nhật tài khoản",
  "admin.disable_user": "Khóa / vô hiệu hóa tài khoản",
  "admin.upsert_model_profile": "Lưu hồ sơ mô hình AI",
  "admin.upsert_stage_route": "Phân công mô hình AI",
  "admin.upsert_stage_policy": "Cập nhật giới hạn xử lý AI",
  "admin.test_model_draft": "Kiểm tra cấu hình mô hình AI",
  "admin.test_model": "Kiểm tra mô hình AI",
  "admin.probe_model": "Thăm dò kết nối mô hình AI",
  "admin.embedding_preflight": "Kiểm tra trước khi tạo vector",
  "admin.embedding_job_create": "Tạo tác vụ chỉ mục vector",
  "security.clearance_updated": "Cập nhật cấp độ mật",
  "security.classification_updated": "Cập nhật độ mật văn bản",
  "security.acl_updated": "Cập nhật phân quyền đích danh",
  "document.create_draft": "Nhập văn bản nháp",
  "document.add_version": "Bổ sung phiên bản mới",
  "document.submit_review": "Gửi thẩm định văn bản",
  "document.resolve_review_task": "Xử lý tác vụ thẩm định",
  "document.confirm_page_text": "Xác nhận nội dung trang",
  "document.approve_version": "Phê duyệt phiên bản",
  "document.reject_version": "Từ chối phiên bản",
  "document.reextract_source": "Trích xuất lại tệp gốc",
  "document.reprocess": "Xử lý lại văn bản",
  "document.edit": "Cập nhật thông tin văn bản",
  "document.suspend": "Tạm ngừng tra cứu văn bản",
  "document.resume": "Mở lại tra cứu văn bản",
  "document.delete": "Xóa mềm văn bản",
  "document.restore": "Khôi phục văn bản",
  "document.declassified": "Giải mật văn bản",
  "document.pdf_viewed": "Xem tệp PDF gốc",
  "document.original_viewed": "Xem tệp nguồn gốc",
  "document.compare": "So sánh hai văn bản",
  "document.compare.summarize": "Tóm tắt so sánh văn bản",
  "document.ocr_ai.request": "Yêu cầu AI hỗ trợ đọc trang scan",
  "document.ocr_ai.cancel": "Hủy yêu cầu OCR AI",
  "document.ocr_ai.reject": "Từ chối đề xuất OCR AI",
  "document.ocr_ai.apply": "Áp dụng đề xuất OCR AI",
  "citation.pdf_viewed": "Xem trích dẫn PDF",
  "citation.original_viewed": "Xem tệp gốc từ trích dẫn",
  "citation.access_denied": "Từ chối truy cập trích dẫn",
  "search.query": "Tìm kiếm văn bản",
  "search.comprehensive": "Tìm kiếm toàn diện",
  "search.normalization_backfill": "Chuẩn hóa lại dữ liệu tìm kiếm",
  "effectivity.review_relation": "Thẩm định quan hệ hiệu lực",
  "effectivity.propose_relation": "Đề xuất quan hệ hiệu lực",
  "effectivity.attest": "Xác nhận hiệu lực văn bản",
  "effectivity.revoke_attestation": "Hủy xác nhận hiệu lực",
  "effectivity.ai_proposals": "AI gợi ý quan hệ hiệu lực",
  "effectivity.publish_snapshot": "Công bố ảnh chụp hiệu lực",
  "effectivity.extract_all": "Trích xuất toàn bộ hiệu lực",
  "concept.propose": "Đề xuất nhóm khái niệm",
  "concept.review": "Thẩm định nhóm khái niệm",
  "content_group.create": "Tạo nhóm nội dung",
  "content_group.add_rule": "Thêm quy tắc phân nhóm nội dung",
  "label.review": "Thẩm định nhãn nội dung",
  "conflict_scan.create": "Tạo phiên rà soát mâu thuẫn",
  "conflict_scan.cancel": "Hủy phiên rà soát mâu thuẫn",
  "conflict_scan.complete": "Hoàn tất rà soát mâu thuẫn",
  "conflict_finding.review": "Thẩm định phát hiện mâu thuẫn",
  "conflict_finding.create_amendment_draft": "Tạo bản nháp đề xuất sửa đổi",
  "conflict_authority_rule.create": "Tạo quy tắc thứ bậc văn bản",
  "conflict_authority_rule.update": "Cập nhật quy tắc thứ bậc văn bản",
  // L43: authority-rule edits used to render as a generic system action.
  "authority_rule.created": "Thêm quy tắc thứ bậc văn bản",
  "authority_rule.updated": "Sửa quy tắc thứ bậc văn bản",
  "admin.lock_user": "Khóa tài khoản",
  "admin.unlock_user": "Mở khóa tài khoản",
  "admin.restore_category": "Khôi phục danh mục",
  "embedding.job_failed": "Tác vụ tạo vector thất bại",
  "embedding.index_activated": "Kích hoạt chỉ mục vector",
};

export const AUDIT_TARGET_LABELS: Record<string, string> = {
  user: "Tài khoản",
  category: "Danh mục",
  document: "Văn bản",
  document_version: "Phiên bản văn bản",
  document_node: "Điều/Khoản/Điểm",
  auth_session: "Phiên đăng nhập",
  model_profile: "Hồ sơ mô hình AI",
  stage_route: "Phân công mô hình AI",
  stage_policy: "Giới hạn xử lý AI",
  embedding_job: "Tác vụ tạo vector",
  embedding_index: "Chỉ mục vector",
  conflict_review_run: "Phiên rà soát mâu thuẫn",
  conflict_finding: "Phát hiện mâu thuẫn",
  legal_authority_rule: "Quy tắc thứ bậc văn bản",
  node_amendment: "Đề xuất sửa đổi",
  review_task: "Tác vụ thẩm định",
  concept_term: "Thuật ngữ khái niệm",
  content_taxonomy: "Nhóm phân loại nội dung",
  node_label: "Nhãn nội dung",
  effectivity_snapshot: "Ảnh chụp hiệu lực",
};

const AUDIT_TIME_FORMAT = new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "short",
  timeStyle: "medium",
});

export function formatAuditAction(action: string): string {
  return AUDIT_ACTION_LABELS[action] ?? "Thao tác hệ thống";
}

export function formatAuditTarget(targetType: string): string {
  return AUDIT_TARGET_LABELS[targetType] ?? "Hệ thống";
}

export function formatAuditTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.valueOf())) return iso;
  return AUDIT_TIME_FORMAT.format(parsed);
}
