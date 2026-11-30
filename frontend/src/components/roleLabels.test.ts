import { describe, expect, it } from "vitest";

import { formatAuditAction, formatAuditDetails } from "./roleLabels";

describe("formatAuditAction", () => {
  it("maps authority-rule edits to explicit Vietnamese labels (L43)", () => {
    expect(formatAuditAction("authority_rule.created")).toBe(
      "Thêm quy tắc thứ bậc văn bản",
    );
    expect(formatAuditAction("authority_rule.updated")).toBe(
      "Sửa quy tắc thứ bậc văn bản",
    );
    expect(formatAuditAction("unknown.action")).toBe("Thao tác hệ thống");
  });

  it("shows a field-level diff in Vietnamese and hides raw ids (N04, L43)", () => {
    const summary = formatAuditDetails({
      rule_code: "code_national_assembly",
      authority_tier_label: "Bộ luật (Quốc hội)",
      is_active: true,
      changes: [{ field: "note", from: "ghi chú gốc", to: "ghi chú mới" }],
      document_id: "98ac950e-1111-4111-8111-111111111111",
    }, {
      resolved: {
        "98ac950e-1111-4111-8111-111111111111": "46/2026/TT-BYT · Văn bản thử",
      },
      action: "authority_rule.updated",
    });
    expect(summary).toContain("Mã quy tắc: code_national_assembly");
    expect(summary).toContain("Tên quy tắc: Bộ luật (Quốc hội)");
    expect(summary).toContain("Thay đổi: Ghi chú: ghi chú gốc → ghi chú mới");
    expect(summary).toContain("Văn bản: 46/2026/TT-BYT · Văn bản thử");
    expect(summary).not.toContain("98ac950e");
    expect(summary).not.toContain("is_active");
    expect(summary).not.toContain("document_id");
    expect(summary).not.toContain("{");
  });

  it("reads nested totals in Vietnamese instead of raw JSON", () => {
    const summary = formatAuditDetails({
      totals: { clauses: 34, documents: 16 },
    });
    expect(summary).toBe("Tổng số: Số điều khoản: 34 · Số văn bản: 16");
    expect(summary).not.toContain("totals");
  });
});
