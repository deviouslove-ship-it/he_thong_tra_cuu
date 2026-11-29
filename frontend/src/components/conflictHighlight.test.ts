import { describe, expect, it } from "vitest";

import { buildConflictHighlights, extractAiScreenSummary } from "./conflictHighlight";

describe("conflictHighlight", () => {
  it("highlights AI quote, deadlines, polarity, and authorities without overlaps", () => {
    const textA =
      "Bộ Công an nghiêm cấm ủy quyền xử lý hồ sơ trong thời hạn 10 ngày làm việc.";
    const signalsJson = {
      signals: ["deadline_divergence", "deontic_polarity_conflict", "authority_divergence"],
      deadlines_a: [{ value_num: 10, unit: "ngay", raw_text: "10 ngày làm việc" }],
      authorities_a: ["Bộ Công an"],
      ai_screen: {
        summary_vi: "Vế A nghiêm cấm ủy quyền và ấn định 10 ngày làm việc.",
        verified: true,
        confidence: 0.92,
        quote_a: "nghiêm cấm ủy quyền",
      },
    };

    const aiSummary = extractAiScreenSummary(signalsJson);
    expect(aiSummary).toEqual({
      summary: "Vế A nghiêm cấm ủy quyền và ấn định 10 ngày làm việc.",
      verified: true,
      confidence: 0.92,
    });

    const result = buildConflictHighlights(textA, signalsJson, "a", null, "contradiction");
    expect(result.kindsUsed).toContain("ai");
    expect(result.kindsUsed).toContain("numeric");
    expect(result.kindsUsed).toContain("authority");
    expect(result.segments.map((s) => s.text).join("")).toBe(textA);
    const aiSeg = result.segments.find((s) => s.kind === "ai");
    expect(aiSeg?.text).toBe("nghiêm cấm ủy quyền");
    const numSeg = result.segments.find((s) => s.kind === "numeric");
    expect(numSeg?.text).toBe("10 ngày làm việc");
    const authSeg = result.segments.find((s) => s.kind === "authority");
    expect(authSeg?.text).toBe("Bộ Công an");
  });

  it("matches legacy unaccented authority strings against accented clause text", () => {
    const text = "Ủy ban nhân dân cấp tỉnh quyết định phê duyệt phương án.";
    const result = buildConflictHighlights(
      text,
      {
        signals: ["authority_divergence"],
        authorities_b: ["uy ban nhan dan cap tinh"],
      },
      "b",
      null,
      "contradiction",
    );
    expect(result.kindsUsed).toEqual(["authority"]);
    expect(result.segments.find((s) => s.kind === "authority")?.text).toBe(
      "Ủy ban nhân dân cấp tỉnh",
    );
  });

  it("highlights shared phrases as fallback for overlap findings", () => {
    const textA = "Doanh nghiệp phải lưu giữ hồ sơ kiểm định an toàn thiết bị nâng trong 05 năm.";
    const textB = "Đơn vị có trách nhiệm lưu giữ hồ sơ kiểm định an toàn thiết bị nâng tại trụ sở.";
    const result = buildConflictHighlights(
      textA,
      { signals: ["scope_overlap_without_link"] },
      "a",
      textB,
      "overlap",
    );
    expect(result.kindsUsed).toContain("overlap");
    expect(result.segments.some((s) => s.kind === "overlap" && s.text.includes("hồ sơ kiểm định"))).toBe(
      true,
    );
  });
});
