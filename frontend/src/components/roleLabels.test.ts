import { describe, expect, it } from "vitest";

import { formatAuditAction } from "./roleLabels";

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
});
