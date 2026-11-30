import { DOC_TYPE_LABELS } from "./documentDisplay";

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

/** Display labels for stored audit metadata keys. Not legal-document rules. */
export const AUDIT_FIELD_LABELS: Record<string, string> = {
  rule_code: "Mã quy tắc",
  authority_tier_label: "Tên quy tắc",
  authority_rank: "Bậc thẩm quyền",
  issuing_body_pattern: "Mẫu cơ quan ban hành",
  is_ambiguous_without_issuer: "Chưa rõ khi thiếu cơ quan",
  match_priority: "Thứ tự khớp",
  note: "Ghi chú",
  is_active: "Đang sử dụng",
  doc_type: "Loại văn bản",
  code: "Mã",
  name: "Tên",
  reason: "Lý do",
  document_id: "Văn bản",
  base_version_id: "Bản gốc",
  version_id: "Phiên bản",
  version_number: "Số bản",
  document_version_id: "Phiên bản",
  category_id: "Danh mục",
  category_ids: "Danh mục",
  review_category_ids: "Danh mục thẩm định",
  changes: "Thay đổi",
  effectivity: "Hiệu lực",
  totals: "Tổng số",
  only_semantic: "Chỉ theo nghĩa",
  only_relation: "Chỉ theo quan hệ",
  only_concept: "Chỉ theo khái niệm",
  channels: "Kênh tìm kiếm",
  semantic: "Theo nghĩa",
  exact: "Chính xác",
  concept: "Khái niệm",
  relation: "Quan hệ",
  reranked: "Đã xếp lại",
  document_count: "Số văn bản",
  approved_nodes: "Số nút đã duyệt",
  page_number: "Trang",
  pages: "Trang",
  revision: "Lần sửa",
  title: "Trích yếu",
  document_number: "Số hiệu",
  issuing_body: "Cơ quan ban hành",
  publication_date: "Ngày ban hành",
  effective_from: "Ngày bắt đầu có hiệu lực",
  official_url: "Địa chỉ nguồn",
  from_level: "Độ mật cũ",
  to_level: "Độ mật mới",
  from_rank: "Mức mật cũ",
  to_rank: "Mức mật mới",
  from_state: "Trạng thái cũ",
  to_state: "Trạng thái mới",
  state: "Trạng thái",
  explicit_acl_only: "Chỉ định đích danh",
  classification_level: "Độ mật",
  classification_rank: "Mức mật",
  username: "Tên đăng nhập",
  display_name: "Tên hiển thị",
  roles: "Vai trò",
  disabled: "Đang khóa",
  query_length: "Độ dài câu tìm",
  mode: "Chế độ",
  documents: "Số văn bản",
  clauses: "Số điều khoản",
  duration_ms: "Thời gian xử lý (ms)",
  filters: "Bộ lọc",
  capped: "Đã chạm giới hạn",
  max_classification_rank: "Mức mật cao nhất",
  decision: "Quyết định",
  review_status: "Trạng thái thẩm định",
  previous_status: "Trạng thái trước",
  deleted_count: "Số mục đã xóa",
  use_ai: "Dùng AI",
  as_of_date: "Ngày tra cứu",
  result: "Kết quả",
  valid_for_from: "Hiệu lực từ",
  valid_for_to: "Hiệu lực đến",
  source: "Nguồn",
  pages_restored: "Số trang đã khôi phục",
  nodes_anchored: "Số nút đã gắn",
  nodes_unresolved: "Số nút chưa gắn",
  possible_duplicates: "Số bản có thể trùng",
  total_findings: "Số phát hiện",
  candidate_pairs_evaluated: "Số cặp đã đối chiếu",
  ai_pairs_screened: "Số cặp đã rà bằng AI",
  error: "Lỗi",
  profile_id: "Hồ sơ mô hình",
  stage: "Chức năng",
  batch_size: "Cỡ lô",
  rebuild: "Tạo lại",
  linked_amendment_id: "Đề xuất sửa đổi",
  action: "Hành động",
  source_side: "Bên nguồn",
  corrected: "Đã chỉnh",
  proposal_id: "Mã đề xuất",
  batch_id: "Mã lô",
  attestation_id: "Mã xác nhận",
  include_completed: "Gồm lượt đã xong",
  skipped_linked_count: "Số mục giữ lại vì đã liên kết",
};

const AUDIT_VALUE_LABELS: Record<string, string> = {
  phrase: "Cụm từ",
  keywords: "Đủ các từ",
  auto: "Tự động",
  semantic: "Theo nghĩa",
  draft: "Nháp",
  pending_review: "Chờ thẩm định",
  approved: "Đã phê duyệt",
  rejected: "Đã từ chối",
  confirm: "Xác nhận",
  dismiss: "Bác bỏ",
  active: "Đang dùng",
  suspended: "Tạm ngừng",
  deleted: "Đã xóa",
  true: "Có",
  false: "Không",
};

const AUDIT_SUMMARY_SKIP = new Set([
  "query_sha256",
  "previous_hash",
  "event_hash",
  "source_review_revision",
  "document_ids",
  "ocr_flags",
]);

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const CODE_RE = /^[A-Z0-9]+(?:_[A-Z0-9]+)+$/;

export interface AuditDetailOptions {
  resolved?: Record<string, string>;
  categoryName?: (id: string) => string | undefined;
  action?: string;
}

function lookupResolved(
  value: string,
  options: AuditDetailOptions,
): string | undefined {
  const resolved = options.resolved;
  const named = resolved?.[value] ?? resolved?.[value.toLowerCase()];
  if (named) return named;
  const category = options.categoryName?.(value);
  if (category && category !== value) return category;
  return undefined;
}

function renderScalar(value: unknown, options: AuditDetailOptions): string | null {
  if (value === null || value === undefined || value === "") return "(trống)";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") return String(value);
  if (typeof value !== "string") return null;
  const named = lookupResolved(value, options);
  if (named) return named;
  if (UUID_RE.test(value)) return null;
  return AUDIT_VALUE_LABELS[value] ?? value;
}

function renderValue(key: string, value: unknown, options: AuditDetailOptions): string | null {
  if (key === "doc_type" && typeof value === "string") {
    return DOC_TYPE_LABELS[value] ?? AUDIT_VALUE_LABELS[value] ?? value;
  }
  if (key === "error" && typeof value === "string" && CODE_RE.test(value)) return null;
  if (key === "roles" && Array.isArray(value)) {
    const roles = value.filter((item): item is string => typeof item === "string");
    return roles.length ? formatRoleList(roles) : null;
  }
  if (key === "changes") return formatAuditChanges(value, options);
  if (Array.isArray(value)) {
    const parts = value
      .map((item) => renderScalar(item, options))
      .filter((item): item is string => Boolean(item) && item !== "(trống)");
    if (parts.length === 0) return null;
    if (parts.length > 4) {
      return `${parts.slice(0, 4).join(", ")} và ${parts.length - 4} mục khác`;
    }
    return parts.join(", ");
  }
  if (value && typeof value === "object") {
    const inner = formatAuditDetails(value as Record<string, unknown>, options);
    return inner || null;
  }
  return renderScalar(value, options);
}

function formatAuditChanges(value: unknown, options: AuditDetailOptions): string | null {
  const rows: Array<{ field: string; from: unknown; to: unknown }> = [];
  if (Array.isArray(value)) {
    for (const item of value) {
      if (!item || typeof item !== "object" || !("field" in item)) continue;
      const record = item as { field?: unknown; from?: unknown; to?: unknown };
      if (typeof record.field === "string") {
        rows.push({ field: record.field, from: record.from, to: record.to });
      }
    }
  } else if (value && typeof value === "object") {
    for (const [field, change] of Object.entries(value as Record<string, unknown>)) {
      if (!change || typeof change !== "object") continue;
      const record = change as { from?: unknown; to?: unknown };
      if ("from" in record || "to" in record) {
        rows.push({ field, from: record.from, to: record.to });
      }
    }
  }
  const parts = rows.flatMap((row) => {
    const label = AUDIT_FIELD_LABELS[row.field];
    if (!label) return [];
    const from = renderScalar(row.from, options) ?? "(trống)";
    const to = renderScalar(row.to, options) ?? "(trống)";
    return [`${label}: ${from} → ${to}`];
  });
  return parts.length ? parts.join("; ") : null;
}

/** Readable Vietnamese summary of one audit metadata object. Raw JSON stays separate. */
export function formatAuditDetails(
  metadata: Record<string, unknown> | null | undefined,
  options: AuditDetailOptions = {},
): string {
  if (!metadata) return "";
  const actionLabel = options.action ? formatAuditAction(options.action) : "";
  const parts: string[] = [];
  for (const [key, value] of Object.entries(metadata)) {
    if (AUDIT_SUMMARY_SKIP.has(key)) continue;
    if (value === null || value === undefined || value === "") continue;
    if (key === "action" && (value === options.action || formatAuditAction(String(value)) === actionLabel)) {
      continue;
    }
    const label = AUDIT_FIELD_LABELS[key];
    if (!label) continue;
    const rendered = key === "changes"
      ? formatAuditChanges(value, options)
      : renderValue(key, value, options);
    if (!rendered || rendered === actionLabel) continue;
    const line = key === "changes" ? `${label}: ${rendered}` : `${label}: ${rendered}`;
    if (!parts.includes(line)) parts.push(line);
  }
  return parts.join(" · ");
}
