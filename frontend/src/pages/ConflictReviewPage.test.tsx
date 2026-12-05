import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type {
  AdminConflictFindingsResponse,
  AuthorityRuleListResponse,
  AuthorityRuleView,
  ConflictFindingView,
  ConflictScanDetailResponse,
  DocumentVersionsResponse,
} from "../types";
import { AdminPortal } from "./AdminPortal";
import { ConflictReviewPage } from "./ConflictReviewPage";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const TEST_FINDING_UNDETERMINED: ConflictFindingView = {
  id: "finding-1",
  run_id: "run-1",
  document_a_id: "doc-a",
  document_b_id: "doc-b",
  node_a_id: "node-a",
  node_b_id: "node-b",
  document_a_number: "10/2024/NĐ-CP",
  document_a_title: "Nghị định về xử phạt hành chính",
  document_b_number: "20/2024/TT-BTC",
  document_b_title: "Thông tư hướng dẫn hồ sơ",
  node_a_label: "Điều 5",
  node_a_path: "000005",
  node_a_text: "Thời hạn giải quyết hồ sơ là 10 ngày làm việc.",
  node_a_page_start: 3,
  node_b_label: "Điều 7",
  node_b_path: "000007",
  node_b_text: "Thời hạn giải quyết hồ sơ là 20 ngày làm việc.",
  node_b_page_start: 4,
  finding_type: "contradiction",
  severity: "high",
  detection_method: "rule",
  similarity_score: 0.89,
  shared_labels: ["thoi_han"],
  signals_json: { deadline_conflict: true },
  precedence_result: "undetermined_requires_review",
  precedence_basis_json: {
    status_a: "active",
    status_b: "unknown",
    as_of_date: "2026-01-15",
    tier_a: {
      rule_code: "decree_gov",
      doc_type: "decree",
      authority_rank: 30,
      authority_tier_label: "Nghị định (Chính phủ)",
    },
    tier_b: {
      rule_code: "circular_btc",
      doc_type: "circular",
      authority_rank: 40,
      authority_tier_label: "Thông tư (Bộ Tài chính)",
    },
    basis: "Cần đối chiếu phạm vi chuyên ngành giữa hai văn bản.",
    caveats: [
      "Kiểm tra nguyên tắc văn bản chuyên ngành (lex specialis): nếu văn bản ban hành trước là quy định chuyên ngành cụ thể, văn bản sau không tự động thay thế nếu không có điều khoản bãi bỏ/sửa đổi.",
    ],
  },
  explanation: "Khác biệt thời hạn giải quyết hồ sơ: 10 ngày làm việc so với 20 ngày làm việc.",
  ai_confidence: null,
  ai_verified: null,
  review_status: "pending",
  reviewed_by: null,
  reviewed_at: null,
  review_note: null,
  linked_amendment_id: null,
  created_at: "2026-01-15T08:00:00Z",
  reference_notice: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng",
};

const TEST_FINDING_EXCEPTION: ConflictFindingView = {
  ...TEST_FINDING_UNDETERMINED,
  id: "finding-2",
  node_a_id: "node-a-2",
  node_b_id: "node-b-2",
  node_a_label: "Điều 8",
  node_b_label: "Điều 9",
  node_a_text: "Tổ chức phải nộp báo cáo định kỳ hàng quý.",
  node_b_text: "Trừ trường hợp doanh nghiệp siêu nhỏ được miễn báo cáo quý.",
  finding_type: "exception_refinement",
  severity: "medium",
  precedence_result: "higher_authority_a",
  precedence_basis_json: {
    status_a: "active",
    status_b: "active",
    as_of_date: "2026-01-15",
    basis: "Nghị định (Chính phủ, bậc 30) cao hơn Thông tư (Bộ Tài chính, bậc 40).",
    caveats: [],
  },
  explanation: "Vế B bổ sung ngoại lệ 'trừ trường hợp'.",
};

function makeScanDetail(
  overrides: Partial<ConflictScanDetailResponse> = {},
): ConflictScanDetailResponse {
  return {
    id: "run-1",
    run_id: "run-1",
    requested_by: "user-1",
    request_id: "req-12345678",
    status: "completed",
    scope_json: { document_ids: ["doc-a", "doc-b"], resolved_document_ids: ["doc-a", "doc-b"] },
    scope_document_count: 2,
    as_of_date: "2026-01-15",
    use_ai: false,
    model_profile_id: null,
    limits_json: { max_documents: 20 },
    progress_total: 4,
    progress_done: 4,
    summary_json: {
      total_documents: 2,
      total_normative_nodes: 8,
      candidate_pairs_evaluated: 4,
      total_findings: 2,
      by_severity: { high: 1, medium: 1, low: 0 },
      by_type: {
        contradiction: 1,
        overlap: 0,
        exception_refinement: 1,
        superseded_already: 0,
      },
      ai_used: false,
      ai_pairs_screened: 0,
      ai_verified: 0,
      ai_filtered: 0,
      ai_fallbacks: 0,
      dropped_documents_by_acl: 0,
      disclaimer: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng.",
    },
    error_code: null,
    error_message: null,
    created_at: "2026-01-15T08:00:00Z",
    started_at: "2026-01-15T08:00:01Z",
    completed_at: "2026-01-15T08:00:03Z",
    expires_at: "2026-01-22T08:00:00Z",
    reference_notice: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng",
    deduplicated: false,
    findings: [TEST_FINDING_UNDETERMINED, TEST_FINDING_EXCEPTION],
    total_findings: 2,
    hidden_due_to_acl: 0,
    disclaimer: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng.",
    ...overrides,
  };
}

function makeVersionsDoc(docId: string, docNumber: string, title: string): DocumentVersionsResponse {
  return {
    document: {
      id: docId,
      title,
      document_number: docNumber,
      doc_type: "decree",
      issuing_body: "Chính phủ",
    },
    versions: [
      {
        id: `${docId}-v1`,
        version_number: 1,
        publication_date: "2024-01-10",
        effective_from: "2024-02-01",
        is_current: true,
        based_on_version_id: null,
        reviewed_at: "2024-01-15T00:00:00Z",
      },
    ],
    related_amendment_documents: [],
  };
}

describe("ConflictReviewPage & Phase 2 UI", () => {
  it("creates a scan from 2 picked docs, polls every 2s until completed, and renders caveats + ACL notice + filters", async () => {
    let pollCount = 0;
    const postedPayloads: Array<Record<string, unknown>> = [];

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "cat-1", code: "THUE", name: "Thuế" },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/search/comprehensive")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              result_set_id: "rs-1",
              query: "2024",
              as_of_date: "2026-01-15",
              page: 1,
              page_size: 8,
              view: "documents",
              total_items: 2,
              has_more: false,
              items: [],
              documents: [
                {
                  rank: 1,
                  document_id: "doc-a",
                  document_version_id: "doc-a-v1",
                  document_number: "10/2024/NĐ-CP",
                  title: "Nghị định A",
                  doc_type: "decree",
                  best_tier: "direct",
                  tier_counts: {},
                  listing: false,
                  matched_clause_count: 1,
                  has_more_clauses: false,
                  clauses: [],
                  groups: [],
                },
                {
                  rank: 2,
                  document_id: "doc-b",
                  document_version_id: "doc-b-v1",
                  document_number: "20/2024/TT-BTC",
                  title: "Thông tư B",
                  doc_type: "circular",
                  best_tier: "direct",
                  tier_counts: {},
                  listing: false,
                  matched_clause_count: 1,
                  has_more_clauses: false,
                  clauses: [],
                  groups: [],
                },
              ],
              hidden_items: 0,
              scope: { documents_in_scope: 2, categories: [], as_of_date: "2026-01-15", statement: "" },
              channels: {},
              totals: { clauses: 0, documents: 2, only_semantic: 0, only_relation: 0, only_concept: 0 },
              ranking: { reranked: false, reranked_count: 0, total: 2 },
              concepts: [],
              sections: [],
              display: "all",
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        postedPayloads.push(JSON.parse(String(init.body)) as Record<string, unknown>);
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: "run-1",
              status: "queued",
              scope_document_count: 2,
              created_at: "2026-01-15T08:00:00Z",
              deduplicated: false,
            }),
            { status: 202 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-1")) {
        pollCount += 1;
        if (pollCount === 1) {
          return Promise.resolve(
            new Response(
              JSON.stringify(
                makeScanDetail({
                  status: "running",
                  progress_done: 1,
                  progress_total: 4,
                  findings: [],
                  total_findings: 0,
                  summary_json: null,
                }),
              ),
              { status: 200 },
            ),
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify(makeScanDetail({ status: "completed", hidden_due_to_acl: 1 })),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-user" />);

    await waitFor(() =>
      expect(fetcher.mock.calls.some(([u]) => String(u).endsWith("/api/v1/categories"))).toBe(true),
    );

    fireEvent.change(screen.getByLabelText("Tìm văn bản để thêm vào phạm vi"), {
      target: { value: "2024" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Tìm văn bản" }));

    const pickA = await screen.findByRole("button", { name: /10\/2024\/NĐ-CP/ });
    const pickB = screen.getByRole("button", { name: /20\/2024\/TT-BTC/ });
    fireEvent.click(pickA);
    fireEvent.click(pickB);

    // Enable fake timers only before starting the scan + polling loop.
    vi.useFakeTimers();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(postedPayloads).toHaveLength(1);
    expect(String(postedPayloads[0].request_id).length).toBeGreaterThanOrEqual(8);
    expect(postedPayloads[0].document_ids).toEqual(["doc-a", "doc-b"]);
    expect(postedPayloads[0].use_ai).toBe(false);
    expect(pollCount).toBe(1);
    expect(screen.getByText(/Đang xử lý lượt quét/)).toBeInTheDocument();

    // Advance 2000ms -> triggers second poll which returns completed.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    expect(pollCount).toBe(2);
    expect(screen.getByText(/Có 1 phát hiện đã bị ẩn/)).toBeInTheDocument();
    expect(
      screen.getByText(/Chưa xác định tự động — cần chuyên viên thẩm định/),
    ).toBeInTheDocument();
    expect(screen.getByText(/nguyên tắc văn bản chuyên ngành/)).toBeInTheDocument();
    expect(screen.queryByText(/lex specialis/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Gợi ý tự động — cần chuyên viên thẩm định/)).not.toBeInTheDocument();

    // Further timer advancement must NOT poll again once completed.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000);
    });
    expect(pollCount).toBe(2);

    // Filter findings by type
    const filterGroup = screen.getByRole("group", { name: "Lọc theo loại phát hiện" });
    fireEvent.click(within(filterGroup).getByRole("button", { name: "Ngoại lệ / chi tiết hóa" }));
    expect(
      screen.queryByText(/Khác biệt thời hạn giải quyết hồ sơ/),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/Vế B bổ sung ngoại lệ/)).toBeInTheDocument();
  });

  it("marks topic scans as direct-only and clears the topic when leaving topic mode", async () => {
    const postedPayloads: Array<Record<string, unknown>> = [];
    const topicSearchPayloads: Array<Record<string, unknown>> = [];
    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      const reply = (value: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(value), { status }));
      if (url.endsWith("/api/v1/categories")) {
        return reply([{ id: "cat-1", code: "THUE", name: "Thuế" }]);
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return reply({ total: 0, items: [] });
      }
      if (url.endsWith("/api/v1/search/comprehensive")) {
        if (init?.method === "POST") {
          topicSearchPayloads.push(JSON.parse(String(init.body)) as Record<string, unknown>);
        }
        return reply({
          result_set_id: "rs-topic",
          query: "trục xuất",
          as_of_date: "2026-01-15",
          page: 1,
          page_size: 8,
          view: "documents",
          total_items: 2,
          has_more: false,
          items: [],
          documents: [
            {
              rank: 1, document_id: "doc-a", document_version_id: "doc-a-v1",
              document_number: "10/2024/NĐ-CP", title: "Nghị định A", doc_type: "decree",
              best_tier: "direct", tier_counts: {}, listing: false,
              matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
            },
            {
              rank: 2, document_id: "doc-b", document_version_id: "doc-b-v1",
              document_number: "20/2024/TT-BTC", title: "Thông tư B", doc_type: "circular",
              best_tier: "related", tier_counts: {}, listing: false,
              matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
            },
          ],
          hidden_items: 0,
          scope: { documents_in_scope: 2, categories: [], as_of_date: "2026-01-15", statement: "" },
          channels: {},
          totals: { clauses: 0, documents: 2, only_semantic: 0, only_relation: 0, only_concept: 0 },
          ranking: { reranked: false, reranked_count: 0, total: 2 },
          concepts: [],
          sections: [],
          display: "all",
        });
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        postedPayloads.push(JSON.parse(String(init.body)) as Record<string, unknown>);
        return reply({
          run_id: "run-topic", status: "queued", scope_document_count: 2,
          created_at: "2026-01-15T08:00:00Z", deduplicated: false,
        }, 202);
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-topic")) {
        return reply(makeScanDetail({ status: "completed", findings: [], total_findings: 0 }));
      }
      return reply({});
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-user" />);
    await waitFor(() =>
      expect(fetcher.mock.calls.some(([u]) => String(u).endsWith("/api/v1/categories"))).toBe(true),
    );

    fireEvent.click(screen.getByLabelText("Tìm nhanh theo chủ đề"));
    fireEvent.change(screen.getByLabelText("Chủ đề / nội dung cần rà soát"), {
      target: { value: "trục xuất" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Tìm văn bản liên quan" }));
    await screen.findByText(/Đã chọn 2\/20 văn bản liên quan/);

    vi.useFakeTimers();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(postedPayloads).toHaveLength(1);
    expect(postedPayloads[0].topic_query).toBe("trục xuất");
    // LỖI 10: the topic search asks only for the "direct" tier first, so a document is
    // picked because it contains the topic's words, not merely because it is related by
    // meaning (that pulled telecom/notary/logistics circulars into a wage sweep).
    expect(topicSearchPayloads).toHaveLength(1);
    expect(topicSearchPayloads[0].tier).toEqual(["direct"]);

    // L27: leaving topic mode clears the field so an old topic cannot leak.
    fireEvent.click(screen.getByLabelText("Chọn trực tiếp 2–20 văn bản"));
    fireEvent.click(screen.getByLabelText("Tìm nhanh theo chủ đề"));
    expect(screen.getByLabelText("Chủ đề / nội dung cần rà soát")).toHaveValue("");
  });

  it("only picks documents whose clauses match the topic, ignoring related-tier noise", async () => {
    const topicSearchPayloads: Array<Record<string, unknown>> = [];
    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      const reply = (value: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(value), { status }));
      if (url.endsWith("/api/v1/categories")) {
        return reply([{ id: "cat-1", code: "THOI_SU", name: "Thời sự" }]);
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return reply({ total: 0, items: [] });
      }
      if (url.endsWith("/api/v1/search/comprehensive") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { tier?: string[] };
        topicSearchPayloads.push(body as Record<string, unknown>);
        // Only "direct"-tier clauses carry the topic words.  The related tier returns
        // off-topic circulars, which the page must not put into the scanned scope.
        const documents =
          body.tier?.includes("direct") && body.tier.length === 1
            ? [
                {
                  rank: 1, document_id: "doc-wage", document_version_id: "v1",
                  document_number: "399/2026/NĐ-CP",
                  title: "Mức lương tối thiểu", doc_type: "decree",
                  best_tier: "direct", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
                {
                  rank: 2, document_id: "doc-wage-old", document_version_id: "v2",
                  document_number: "74/2024/NĐ-CP",
                  title: "Quy định mức lương tối thiểu", doc_type: "decree",
                  best_tier: "direct", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
              ]
            : [
                {
                  rank: 1, document_id: "doc-wage", document_version_id: "v1",
                  document_number: "399/2026/NĐ-CP",
                  title: "Mức lương tối thiểu", doc_type: "decree",
                  best_tier: "direct", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
                {
                  rank: 2, document_id: "doc-wage-old", document_version_id: "v2",
                  document_number: "74/2024/NĐ-CP",
                  title: "Quy định mức lương tối thiểu", doc_type: "decree",
                  best_tier: "direct", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
                {
                  rank: 3, document_id: "doc-telecom", document_version_id: "v3",
                  document_number: "64/2026/TT-BKHCN", title: "Quy định về viễn thông",
                  doc_type: "circular", best_tier: "related", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
                {
                  rank: 4, document_id: "doc-notary", document_version_id: "v4",
                  document_number: "17/2026/TT-BTP", title: "Quy định về công chứng",
                  doc_type: "circular", best_tier: "related", tier_counts: {}, listing: false,
                  matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
                },
              ];
        return reply({
          result_set_id: "rs-wage",
          query: "lương tối thiểu",
          as_of_date: "2026-01-15",
          page: 1,
          page_size: 12,
          view: "documents",
          total_items: documents.length,
          has_more: false,
          items: [],
          documents,
          hidden_items: 0,
          scope: { documents_in_scope: 4, categories: [], as_of_date: "2026-01-15", statement: "" },
          channels: {},
          totals: { clauses: 0, documents: documents.length, only_semantic: 0, only_relation: 0,
                    only_concept: 0 },
          ranking: { reranked: false, reranked_count: 0, total: documents.length },
          concepts: [],
          sections: [],
          display: "all",
        });
      }
      return reply({});
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-user" />);
    await waitFor(() =>
      expect(fetcher.mock.calls.some(([u]) => String(u).endsWith("/api/v1/categories"))).toBe(true),
    );

    fireEvent.click(screen.getByLabelText("Tìm nhanh theo chủ đề"));
    fireEvent.change(screen.getByLabelText("Chủ đề / nội dung cần rà soát"), {
      target: { value: "lương tối thiểu" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Tìm văn bản liên quan" }));
    await screen.findByText(/Đã chọn 2\/20 văn bản liên quan/);

    // Only the two wage documents are in scope; the related-tier circulars are not.
    expect(screen.getByText(/399\/2026\/NĐ-CP/)).toBeInTheDocument();
    expect(screen.getByText(/74\/2024\/NĐ-CP/)).toBeInTheDocument();
    expect(screen.queryByText(/64\/2026\/TT-BKHCN/)).not.toBeInTheDocument();
    expect(screen.queryByText(/17\/2026\/TT-BTP/)).not.toBeInTheDocument();
    // The direct-only query already found enough documents, so no widening was needed.
    expect(topicSearchPayloads).toHaveLength(1);
    expect(topicSearchPayloads[0].tier).toEqual(["direct"]);
  });

  it("explains why a scan compared zero clause pairs instead of showing a bare no-findings line", async () => {
    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      const reply = (value: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(value), { status }));
      if (url.endsWith("/api/v1/categories")) {
        return reply([{ id: "cat-gtvt", code: "GTVT", name: "Giao thông vận tải" }]);
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return reply({ total: 0, items: [] });
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        return reply(
          {
            run_id: "run-zero",
            status: "completed",
            scope_document_count: 5,
            created_at: "2026-01-15T08:00:00Z",
            deduplicated: false,
          },
          202,
        );
      }
      if (url.includes("/api/v1/conflicts/scans/run-zero")) {
        return reply(makeScanDetail({
          id: "run-zero",
          run_id: "run-zero",
          status: "completed",
          scope_document_count: 5,
          findings: [],
          total_findings: 0,
          summary_json: {
            ...makeScanDetail().summary_json!,
            total_documents: 5,
            total_normative_nodes: 0,
            candidate_pairs_evaluated: 0,
            total_findings: 0,
            empty_comparison_reason:
              "Toàn bộ văn bản trong phạm vi chưa có hiệu lực, đã hết hiệu lực hoặc bị thay thế " +
              "tại ngày rà soát, nên không có điều khoản nào được đem đối chiếu. " +
              'Bật "Bao gồm hết hiệu lực" nếu muốn rà soát cả các văn bản này.',
          },
        }));
      }
      return reply({});
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-user" />);
    await waitFor(() =>
      expect(fetcher.mock.calls.some(([u]) => String(u).endsWith("/api/v1/categories"))).toBe(true),
    );

    // Scan one category that yields no comparable clause pair.
    fireEvent.click(screen.getByLabelText("Quét theo 1 danh mục"));
    const categorySelect = await screen.findByLabelText("Danh mục rà soát");
    fireEvent.change(categorySelect, { target: { value: "cat-gtvt" } });
    fireEvent.click(screen.getByRole("button", { name: /Bắt đầu rà soát mâu thuẫn/ }));

    expect(await screen.findByText(/chưa có hiệu lực, đã hết hiệu lực hoặc bị thay thế/))
      .toBeInTheDocument();
    // The bare "no findings" line must not be what the reader sees for a 0-pair run.
    expect(screen.queryByText(/Chưa ghi nhận phát hiện mâu thuẫn hoặc chồng chéo nào/))
      .not.toBeInTheDocument();
  });

  it("cancels an active scan and stops polling", async () => {
    let pollCount = 0;
    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "cat-1", code: "THUE", name: "Thuế" },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: "run-cancel",
              status: "queued",
              scope_document_count: 3,
              created_at: "2026-01-15T08:00:00Z",
              deduplicated: false,
            }),
            { status: 202 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-cancel") && (!init?.method || init.method === "GET")) {
        pollCount += 1;
        return Promise.resolve(
          new Response(
            JSON.stringify(
              makeScanDetail({
                id: "run-cancel",
                run_id: "run-cancel",
                status: "running",
                findings: [],
                total_findings: 0,
                summary_json: null,
              }),
            ),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-cancel/cancel") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ...makeScanDetail({
                id: "run-cancel",
                run_id: "run-cancel",
                status: "cancelled",
                error_code: "CONFLICT_SCAN_CANCELLED",
                findings: [],
                total_findings: 0,
                summary_json: null,
              }),
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-user" />);

    fireEvent.click(screen.getByLabelText("Quét theo 1 danh mục"));
    await waitFor(() => expect(screen.getByRole("option", { name: /Thuế/ })).toBeInTheDocument());

    vi.useFakeTimers();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(pollCount).toBe(1);
    const cancelBtn = screen.getByRole("button", { name: "Hủy lượt quét" });

    await act(async () => {
      fireEvent.click(cancelBtn);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByRole("status")).toHaveTextContent("Đã hủy");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000);
    });
    expect(pollCount).toBe(1);
  });

  it("jumps from ConflictFindingCard to DocumentComparePage in cross_document mode and resets on logout", async () => {
    const fetcher = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/api/v1/system/mode")) {
        return Promise.resolve(new Response(JSON.stringify({ effective_mode: "LOCAL" }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              access_token: "tok-app",
              token_type: "bearer",
              expires_at: "2026-12-01T00:00:00Z",
              user: {
                id: "u1",
                username: "chuyenvien",
                display_name: "Chuyên viên",
                roles: ["USER"],
                permissions: ["rag.query"],
                must_change_password: false,
              },
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/auth/logout")) {
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }
      if (url.includes("/api/v1/conflicts/scans?")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ total: 1, items: [makeScanDetail()] }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-1")) {
        return Promise.resolve(new Response(JSON.stringify(makeScanDetail()), { status: 200 }));
      }
      if (url.endsWith("/api/v1/documents/doc-a/versions")) {
        return Promise.resolve(
          new Response(JSON.stringify(makeVersionsDoc("doc-a", "10/2024/NĐ-CP", "Nghị định A")), {
            status: 200,
          }),
        );
      }
      if (url.endsWith("/api/v1/documents/doc-b/versions")) {
        return Promise.resolve(
          new Response(JSON.stringify(makeVersionsDoc("doc-b", "20/2024/TT-BTC", "Thông tư B")), {
            status: 200,
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
    fireEvent.change(screen.getByLabelText("Tên đăng nhập"), { target: { value: "chuyenvien" } });
    fireEvent.change(screen.getByLabelText("Mật khẩu"), { target: { value: "Password!2026" } });
    fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));

    const conflictsTab = await screen.findByRole("button", { name: "Rà soát mâu thuẫn" });
    fireEvent.click(conflictsTab);

    const viewBtn = await screen.findByRole("button", { name: "Xem kết quả" });
    fireEvent.click(viewBtn);

    const compareJumpButtons = await screen.findAllByRole("button", {
      name: "So sánh chi tiết 2 văn bản này",
    });
    fireEvent.click(compareJumpButtons[0]);

    // DocumentComparePage opens in cross_document mode with both sides prefilled
    await waitFor(() => {
      const crossRadio = screen.getByLabelText("So sánh 2 văn bản cùng chủ đề") as HTMLInputElement;
      expect(crossRadio.checked).toBe(true);
    });
    expect(await screen.findByText(/10\/2024\/NĐ-CP/)).toBeInTheDocument();
    expect(await screen.findByText(/20\/2024\/TT-BTC/)).toBeInTheDocument();

    // Logout hides the tra-cứu menu and returns to the login entry point.
    fireEvent.click(screen.getByRole("button", { name: "Chuyên viên" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Đăng xuất" }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Đăng nhập" })).toBeInTheDocument(),
    );
    expect(
      screen.queryByRole("navigation", { name: "Khu vực tra cứu" }),
    ).not.toBeInTheDocument();
  });

  it("triages findings and creates draft amendments in AdminPortal ConflictTriagePanel", async () => {
    const reviewPayloads: Array<Record<string, unknown>> = [];
    const triagePayload: AdminConflictFindingsResponse = {
      total: 1,
      items: [TEST_FINDING_UNDETERMINED],
      disclaimer: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng.",
      reference_notice: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng",
    };

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/admin/conflicts/findings/finding-1/review") && init?.method === "POST") {
        reviewPayloads.push(JSON.parse(String(init.body)) as Record<string, unknown>);
        return Promise.resolve(
          new Response(
            JSON.stringify({
              finding_id: "finding-1",
              review_status: "linked_amendment",
              reviewed_by: "rev-1",
              reviewed_at: "2026-01-16T09:00:00Z",
              review_note: "Xác nhận xung đột thời hạn",
              linked_amendment_id: "amend-draft-1",
              amendment_review_status: "draft",
              reference_notice: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng",
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/admin/conflicts/findings")) {
        return Promise.resolve(new Response(JSON.stringify(triagePayload), { status: 200 }));
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(
      <AdminPortal
        accessToken="rev-token"
        currentUser={{
          id: "rev-1",
          username: "reviewer",
          display_name: "Người thẩm định",
          roles: ["REVIEWER"],
          permissions: [],
          must_change_password: false,
        }}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Thẩm định mâu thuẫn" }));

    expect(await screen.findByText(/Hàng đợi thẩm định phát hiện mâu thuẫn/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Ghi chú thẩm định"), {
      target: { value: "Xác nhận xung đột thời hạn" },
    });
    fireEvent.click(screen.getByLabelText("Tạo đề xuất sửa đổi (bản nháp)"));
    expect(screen.queryByText(/luôn được lưu ở trạng thái bản nháp/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Gợi ý tự động — cần chuyên viên thẩm định/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Xác nhận" }));

    await waitFor(() => expect(reviewPayloads).toHaveLength(1));
    expect(reviewPayloads[0]).toMatchObject({
      decision: "confirm",
      review_note: "Xác nhận xung đột thời hạn",
      create_amendment_draft: true,
      amendment_action: "modify",
      source_side: "a",
    });
    expect(
      await screen.findByText(/Đã tạo đề xuất sửa đổi ở trạng thái bản nháp để duyệt tại mục Hiệu lực/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/\(draft\)/)).not.toBeInTheDocument();
  });

  it("explains missing review category scope when reviewer has review_category_count === 0 (F4)", async () => {
    const emptyNoScope: AdminConflictFindingsResponse = {
      total: 0,
      review_category_count: 0,
      items: [],
      disclaimer: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng.",
      reference_notice: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng",
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/v1/admin/conflicts/findings")) {
          return Promise.resolve(new Response(JSON.stringify(emptyNoScope), { status: 200 }));
        }
        return Promise.resolve(new Response("[]", { status: 200 }));
      }),
    );

    render(
      <AdminPortal
        accessToken="rev-token"
        currentUser={{
          id: "rev-1",
          username: "reviewer",
          display_name: "Người thẩm định",
          roles: ["REVIEWER"],
          permissions: [],
          must_change_password: false,
        }}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Thẩm định mâu thuẫn" }));
    expect(
      await screen.findByText(/Tài khoản hiện chưa được cấp quyền thẩm định cho danh mục nào/),
    ).toBeInTheDocument();
  });

  it("lists, creates, and updates authority rules in AdminPortal AuthorityRulesPanel", async () => {
    const createdPayloads: Array<Record<string, unknown>> = [];
    const updatedPayloads: Array<Record<string, unknown>> = [];

    const initialRules: AuthorityRuleView[] = [
      {
        id: "rule-1",
        rule_code: "decree_gov",
        doc_type: "decree",
        issuing_body_pattern: "chinh phu",
        authority_rank: 30,
        authority_tier_label: "Nghị định (Chính phủ)",
        is_ambiguous_without_issuer: false,
        match_priority: 10,
        note: "Quy tắc chuẩn",
        is_active: true,
        updated_by: null,
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: "rule-2",
        rule_code: "decision_old",
        doc_type: "decision",
        issuing_body_pattern: null,
        authority_rank: 90,
        authority_tier_label: "Quyết định cũ",
        is_ambiguous_without_issuer: true,
        match_priority: 200,
        note: null,
        is_active: false,
        updated_by: null,
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/admin/authority-rules/rule-1") && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        updatedPayloads.push(body);
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ...initialRules[0],
              authority_rank: Number(body.authority_rank ?? 30),
              authority_tier_label: String(body.authority_tier_label ?? "Nghị định (Chính phủ)"),
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/admin/authority-rules") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        createdPayloads.push(body);
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "rule-3",
              ...body,
              updated_by: "admin-1",
              updated_at: "2026-01-16T00:00:00Z",
            }),
            { status: 201 },
          ),
        );
      }
      if (url.includes("/api/v1/admin/authority-rules")) {
        const resp: AuthorityRuleListResponse = { total: initialRules.length, items: initialRules };
        return Promise.resolve(new Response(JSON.stringify(resp), { status: 200 }));
      }
      if (url.endsWith("/api/v1/admin/model-registry")) {
        return Promise.resolve(new Response(JSON.stringify({ profiles: [], routes: [] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/admin/audit-events")) {
        return Promise.resolve(
          new Response(JSON.stringify({ chain: { valid: true, checked: 0 }, events: [] }), { status: 200 }),
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(
      <AdminPortal
        accessToken="admin-token"
        currentUser={{
          id: "admin-1",
          username: "sysadmin",
          display_name: "Quản trị",
          roles: ["SYS_ADMIN"],
          permissions: [],
          must_change_password: false,
        }}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Thứ bậc văn bản" }));

    expect(await screen.findByText("Nghị định (Chính phủ)")).toBeInTheDocument();
    expect(screen.getByText("Đã tắt")).toBeInTheDocument();
    expect(screen.queryByText("decree_gov")).not.toBeInTheDocument();
    expect(screen.queryByText("decision_old")).not.toBeInTheDocument();
    expect(screen.queryByText(/Mẫu cơ quan:/)).not.toBeInTheDocument();

    const createForm = screen.getByRole("region", { name: "Thêm quy tắc thứ bậc văn bản" });
    fireEvent.change(within(createForm).getByLabelText("Mã quy tắc"), {
      target: { value: "decision_board" },
    });
    fireEvent.change(within(createForm).getByLabelText("Nhãn bậc hiệu lực hiển thị"), {
      target: { value: "Quyết định Hội đồng" },
    });
    fireEvent.change(within(createForm).getByLabelText("Bậc hiệu lực (1–1000)"), {
      target: { value: "55" },
    });
    fireEvent.click(within(createForm).getByRole("button", { name: "Thêm quy tắc" }));

    await waitFor(() => expect(createdPayloads).toHaveLength(1));
    expect(createdPayloads[0]).toMatchObject({
      rule_code: "decision_board",
      authority_rank: 55,
      authority_tier_label: "Quyết định Hội đồng",
    });

    const editButtons = screen.getAllByRole("button", { name: "Sửa" });
    fireEvent.click(editButtons[0]);

    const editForm = screen.getByRole("form", { name: "Chỉnh sửa quy tắc Nghị định (Chính phủ)" });
    fireEvent.change(within(editForm).getByLabelText("Sửa bậc hiệu lực (1–1000)"), {
      target: { value: "28" },
    });
    fireEvent.click(within(editForm).getByRole("button", { name: "Lưu thay đổi" }));

    await waitFor(() => expect(updatedPayloads).toHaveLength(1));
    expect(updatedPayloads[0]).toMatchObject({ authority_rank: 28 });
  });

  it("escapes XSS payloads safely without rendering HTML or <img> tags", async () => {
    const xss = "<img src=x onerror=alert(1)>";
    const xssFinding: ConflictFindingView = {
      ...TEST_FINDING_UNDETERMINED,
      node_a_text: `Nội dung A ${xss}`,
      node_b_text: `Nội dung B ${xss}`,
      explanation: `Giải thích ${xss}`,
    };
    const detail = makeScanDetail({ findings: [xssFinding], total_findings: 1 });

    const fetcher = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(new Response("[]", { status: 200 }));
      }
      if (url.includes("/api/v1/conflicts/scans?")) {
        return Promise.resolve(new Response(JSON.stringify({ total: 1, items: [detail] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-1")) {
        return Promise.resolve(new Response(JSON.stringify(detail), { status: 200 }));
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    const { container } = render(<ConflictReviewPage accessToken="tok-xss" />);

    fireEvent.click(await screen.findByRole("button", { name: "Xem kết quả" }));
    expect(await screen.findByText(new RegExp(`Nội dung A ${xss.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`))).toBeInTheDocument();
    expect(container.querySelectorAll("img")).toHaveLength(0);
  });

  it("aborts in-flight requests and clears polling timers on unmount without console errors", async () => {
    const capturedSignals: AbortSignal[] = [];
    let pollCalls = 0;
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (init?.signal) capturedSignals.push(init.signal);
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "cat-1", code: "THUE", name: "Thuế" },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: "run-unmount",
              status: "queued",
              scope_document_count: 2,
              created_at: "2026-01-15T08:00:00Z",
              deduplicated: false,
            }),
            { status: 202 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-unmount")) {
        pollCalls += 1;
        return Promise.resolve(
          new Response(
            JSON.stringify(
              makeScanDetail({
                id: "run-unmount",
                run_id: "run-unmount",
                status: "running",
                findings: [],
                total_findings: 0,
                summary_json: null,
              }),
            ),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    const { unmount } = render(<ConflictReviewPage accessToken="tok-unmount" />);
    fireEvent.click(screen.getByLabelText("Quét theo 1 danh mục"));
    await waitFor(() => expect(screen.getByRole("option", { name: /Thuế/ })).toBeInTheDocument());

    vi.useFakeTimers();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(pollCalls).toBe(1);
    unmount();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000);
    });
    expect(pollCalls).toBe(1);
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it("keeps refreshRecentScans alive after polling transitions to completed so Lượt quét gần đây updates to Hoàn tất", async () => {
    let pollCalls = 0;
    let listCalls = 0;
    let resolveSecondList!: (response: Response) => void;
    const listSignals: AbortSignal[] = [];

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      const signal = init?.signal;
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "cat-1", code: "THUE", name: "Thuế" },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        listCalls += 1;
        if (signal) listSignals.push(signal);
        if (listCalls === 1) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                total: 1,
                items: [
                  makeScanDetail({
                    id: "run-refresh",
                    run_id: "run-refresh",
                    status: "running",
                    progress_done: 1,
                  }),
                ],
              }),
              { status: 200 },
            ),
          );
        }
        return new Promise<Response>((resolve, reject) => {
          const rejectIfAborted = () =>
            reject(new DOMException("Aborted", "AbortError"));
          if (signal?.aborted) {
            rejectIfAborted();
            return;
          }
          signal?.addEventListener("abort", rejectIfAborted, { once: true });
          resolveSecondList = (resp) => {
            if (signal?.aborted) {
              rejectIfAborted();
              return;
            }
            resolve(resp);
          };
        });
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              run_id: "run-refresh",
              status: "queued",
              scope_document_count: 2,
              created_at: "2026-01-15T08:00:00Z",
              deduplicated: false,
            }),
            { status: 202 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-refresh")) {
        pollCalls += 1;
        return Promise.resolve(
          new Response(
            JSON.stringify(
              makeScanDetail({
                id: "run-refresh",
                run_id: "run-refresh",
                status: pollCalls === 1 ? "running" : "completed",
                progress_done: pollCalls === 1 ? 1 : 4,
              }),
            ),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-refresh" />);
    fireEvent.click(screen.getByLabelText("Quét theo 1 danh mục"));
    await waitFor(() => expect(screen.getByRole("option", { name: /Thuế/ })).toBeInTheDocument());

    const recentRegion = await screen.findByRole("region", { name: "Lượt quét gần đây" });
    expect(within(recentRegion).getByText("Đang xử lý")).toBeInTheDocument();

    vi.useFakeTimers();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
      await Promise.resolve();
      await Promise.resolve();
    });

    // Advance 2000ms -> poll returns completed -> triggers refreshRecentScans & polling useEffect cleanup
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    // Now resolve the in-flight listConflictScans call after React committed the completed state & ran cleanup
    await act(async () => {
      resolveSecondList(
        new Response(
          JSON.stringify({
            total: 1,
            items: [
              makeScanDetail({
                id: "run-refresh",
                run_id: "run-refresh",
                status: "completed",
                progress_done: 4,
              }),
            ],
          }),
          { status: 200 },
        ),
      );
      await Promise.resolve();
      await Promise.resolve();
    });

    const latestRefreshSignal = listSignals[listSignals.length - 1];
    expect(latestRefreshSignal?.aborted).toBe(false);
    expect(within(recentRegion).getByText("Hoàn tất")).toBeInTheDocument();
  });

  it("resets submitting state cleanly when handleSelectScan interrupts an in-flight handleStartScan", async () => {
    let resolveCreate!: (response: Response) => void;
    const pendingCreate = new Promise<Response>((resolve) => {
      resolveCreate = resolve;
    });

    const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              { id: "cat-1", code: "THUE", name: "Thuế" },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total: 1,
              items: [makeScanDetail({ id: "run-existing", run_id: "run-existing", status: "completed" })],
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/conflicts/scans") && init?.method === "POST") {
        const signal = init.signal;
        return new Promise<Response>((resolve, reject) => {
          signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
          void pendingCreate.then(resolve, reject);
        });
      }
      if (url.endsWith("/api/v1/conflicts/scans/run-existing")) {
        return Promise.resolve(
          new Response(
            JSON.stringify(makeScanDetail({ id: "run-existing", run_id: "run-existing", status: "completed" })),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetcher);

    render(<ConflictReviewPage accessToken="tok-interrupt" />);
    fireEvent.click(screen.getByLabelText("Quét theo 1 danh mục"));
    await waitFor(() => expect(screen.getByRole("option", { name: /Thuế/ })).toBeInTheDocument());
    await screen.findByRole("button", { name: "Xem kết quả" });

    // Start scan (remains in flight)
    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" }));
    const busyButton = await screen.findByRole("button", { name: "Đang khởi tạo lượt quét…" });
    expect(busyButton).toBeDisabled();

    // Interrupt by clicking "Xem kết quả"
    fireEvent.click(screen.getByRole("button", { name: "Xem kết quả" }));

    const startButton = await screen.findByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" });
    expect(startButton).not.toBeDisabled();

    // Resolve the orphaned create promise just to confirm no late state error occurs
    resolveCreate(
      new Response(
        JSON.stringify({
          run_id: "run-late",
          status: "queued",
          scope_document_count: 2,
          created_at: "2026-01-15T08:00:00Z",
          deduplicated: false,
        }),
        { status: 202 },
      ),
    );
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" })).not.toBeDisabled(),
    );
  });

  it("strips legacy UUIDs, rule_code, rank, and 'chưa rõ vs chưa rõ' from saved findings", async () => {
    const legacyFinding: ConflictFindingView = {
      ...TEST_FINDING_UNDETERMINED,
      precedence_basis_json: {
        basis:
          "Hai văn bản ngang bậc từ hai cơ quan khác nhau — cần chuyên viên/cơ quan có thẩm quyền đối chiếu phạm vi quản lý (6f6d545d-8718-4995-98eb-1ecf8e885e79 (06/VBHN-BCA): Nghị định (Chính phủ) [rule_code=decree_government, rank=30]; 6ad5bc43-a7f6-470a-8a33-d51422e0ba2e (02/VBHN-BCA): Nghị định (Chính phủ) [rule_code=decree_government, rank=30]; cơ quan: chưa rõ vs chưa rõ).",
        tier_a: {
          rule_code: "decree_government",
          doc_type: "decree",
          authority_rank: 30,
          authority_tier_label: "Nghị định (Chính phủ)",
        },
        tier_b: {
          rule_code: "decree_government",
          doc_type: "decree",
          authority_rank: 30,
          authority_tier_label: "Nghị định (Chính phủ)",
        },
        status_a: "unknown",
        status_b: "unknown",
        caveats: ["Trạng thái hiệu lực tại ngày đối chiếu chưa được xác minh (unknown) — kết quả thứ bậc chỉ mang tính tham khảo cấu trúc."],
      },
    };
    const detail = makeScanDetail({ findings: [legacyFinding], total_findings: 1 });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.endsWith("/api/v1/categories")) return Promise.resolve(new Response("[]", { status: 200 }));
        if (url.includes("/api/v1/conflicts/scans?")) {
          return Promise.resolve(new Response(JSON.stringify({ total: 1, items: [detail] }), { status: 200 }));
        }
        if (url.endsWith("/api/v1/conflicts/scans/run-1")) {
          return Promise.resolve(new Response(JSON.stringify(detail), { status: 200 }));
        }
        return Promise.resolve(new Response("{}", { status: 200 }));
      }),
    );

    render(<ConflictReviewPage accessToken="tok-clean" />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem kết quả" }));

    expect(
      await screen.findByText(/Hai văn bản cùng bậc nhưng chưa đủ thông tin cơ quan ban hành/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/6f6d545d|rule_code=|rank=|chưa rõ vs chưa rõ|\(unknown\)|bậc 30/)).not.toBeInTheDocument();
  });

  it("renders AI summary box and color-coded conflict highlights on finding cards", async () => {
    const aiFinding: ConflictFindingView = {
      ...TEST_FINDING_UNDETERMINED,
      detection_method: "rule_plus_ai",
      ai_confidence: 0.91,
      ai_verified: true,
      signals_json: {
        signals: ["deadline_divergence"],
        deadlines_a: [{ value_num: 10, unit: "ngay", raw_text: "10 ngày làm việc" }],
        deadlines_b: [{ value_num: 20, unit: "ngay", raw_text: "20 ngày làm việc" }],
        ai_screen: {
          summary_vi: "Vế A quy định thời hạn 10 ngày làm việc, trong khi Vế B quy định 20 ngày làm việc.",
          verified: true,
          confidence: 0.91,
          quote_a: "10 ngày làm việc",
          quote_b: "20 ngày làm việc",
        },
      },
    };
    const detail = makeScanDetail({ findings: [aiFinding], total_findings: 1 });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.endsWith("/api/v1/categories")) return Promise.resolve(new Response("[]", { status: 200 }));
        if (url.includes("/api/v1/conflicts/scans?")) {
          return Promise.resolve(new Response(JSON.stringify({ total: 1, items: [detail] }), { status: 200 }));
        }
        if (url.endsWith("/api/v1/conflicts/scans/run-1")) {
          return Promise.resolve(new Response(JSON.stringify(detail), { status: 200 }));
        }
        return Promise.resolve(new Response("{}", { status: 200 }));
      }),
    );

    render(<ConflictReviewPage accessToken="tok-ai" />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem kết quả" }));

    expect(await screen.findByText("Phân tích từ AI")).toBeInTheDocument();
    expect(
      screen.getByText(/Vế A quy định thời hạn 10 ngày làm việc, trong khi Vế B quy định 20 ngày làm việc/),
    ).toBeInTheDocument();
    const marks = document.querySelectorAll("mark.conflict-hl");
    expect(marks.length).toBeGreaterThanOrEqual(2);
  });

  it("shows pre-scan category count warning over 20 and hides redundant doc_type filter", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.endsWith("/api/v1/categories")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([{ id: "cat-nd", code: "ND", name: "Nghị định" }]),
              { status: 200 },
            ),
          );
        }
        if (url.includes("/api/v1/documents/browse")) {
          return Promise.resolve(
            new Response(JSON.stringify({ total: 25, items: [] }), { status: 200 }),
          );
        }
        if (url.includes("/api/v1/conflicts/scans?")) {
          return Promise.resolve(new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 }));
        }
        return Promise.resolve(new Response("{}", { status: 200 }));
      }),
    );

    render(<ConflictReviewPage accessToken="tok-cat" />);
    fireEvent.click(await screen.findByLabelText("Quét theo 1 danh mục"));

    expect(await screen.findByText(/25 văn bản/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chọn trực tiếp từ danh mục này" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bắt đầu rà soát mâu thuẫn" })).toBeDisabled();
    expect(screen.queryByText("Lọc loại văn bản (tùy chọn)")).not.toBeInTheDocument();
  });

  it("shows scanned category/documents in history & detail, limits visible rows to 5, and supports deleting/cleaning runs", async () => {
    const deletedUrls: string[] = [];
    const cleanupBodies: Array<Record<string, unknown>> = [];
    const runs = Array.from({ length: 7 }, (_, idx) =>
      makeScanDetail({
        id: `run-${idx + 1}`,
        run_id: `run-${idx + 1}`,
        status: idx === 1 ? "cancelled" : "completed",
        scope_json: {
          category_ids: ["cat-nd"],
          topic_query: idx === 0 ? "trục xuất người nước ngoài" : null,
          resolved_document_ids: ["doc-a", "doc-b"],
        },
        scope_category_names: ["Nghị định"],
        scope_document_labels: ["02/VBHN-BCA", "05/VBHN-BCA"],
        scope_document_count: 2,
      }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        if (url.endsWith("/api/v1/categories")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([{ id: "cat-nd", code: "ND", name: "Nghị định" }]),
              { status: 200 },
            ),
          );
        }
        if (url.includes("/api/v1/conflicts/scans?") && (!init?.method || init.method === "GET")) {
          return Promise.resolve(
            new Response(JSON.stringify({ total: runs.length, items: runs }), { status: 200 }),
          );
        }
        if (url.endsWith("/api/v1/conflicts/scans/run-1") && (!init?.method || init.method === "GET")) {
          return Promise.resolve(new Response(JSON.stringify(runs[0]), { status: 200 }));
        }
        if (url.endsWith("/api/v1/conflicts/scans/run-1") && init?.method === "DELETE") {
          deletedUrls.push(url);
          return Promise.resolve(
            new Response(JSON.stringify({ deleted: true, run_id: "run-1" }), { status: 200 }),
          );
        }
        if (url.endsWith("/api/v1/conflicts/scans/cleanup") && init?.method === "POST") {
          cleanupBodies.push(JSON.parse(String(init.body)) as Record<string, unknown>);
          return Promise.resolve(
            new Response(
              JSON.stringify({ deleted_count: 1, skipped_linked_count: 0 }),
              { status: 200 },
            ),
          );
        }
        return Promise.resolve(new Response("{}", { status: 200 }));
      }),
    );

    render(<ConflictReviewPage accessToken="tok-hist" />);

    const historySection = await screen.findByRole("region", { name: "Lượt quét gần đây" });
    // Default caps to 5 rows and shows expand toggle for all 7.
    expect(within(historySection).getAllByRole("button", { name: "Xem kết quả" })).toHaveLength(5);
    expect(
      within(historySection).getByRole("button", { name: "Xem tất cả 7 lượt quét gần đây" }),
    ).toBeInTheDocument();
    expect(within(historySection).getAllByText(/Danh mục: Nghị định/).length).toBeGreaterThanOrEqual(1);

    // Open run-1 and verify scope banner inside Chi tiết lượt quét
    fireEvent.click(within(historySection).getAllByRole("button", { name: "Xem kết quả" })[0]);
    const detailSection = await screen.findByRole("region", { name: "Kết quả rà soát mâu thuẫn" });
    const scopeBanner = within(detailSection).getByLabelText("Phạm vi đã quét");
    expect(scopeBanner).toHaveTextContent("Danh mục: Nghị định");
    expect(scopeBanner).toHaveTextContent("trục xuất người nước ngoài");
    expect(scopeBanner).toHaveTextContent("02/VBHN-BCA, 05/VBHN-BCA");

    // Delete run-1 directly from history
    const deleteBtn = within(historySection).getAllByRole("button", { name: /^Xóa lượt quét/ })[0];
    fireEvent.click(deleteBtn);
    await waitFor(() => expect(deletedUrls).toHaveLength(1));
    expect(screen.queryByRole("region", { name: "Kết quả rà soát mâu thuẫn" })).not.toBeInTheDocument();

    // Cleanup cancelled/failed/expired runs
    fireEvent.click(
      within(historySection).getByRole("button", { name: /Dọn lượt lỗi\/hủy\/hết hạn/ }),
    );
    await waitFor(() => expect(cleanupBodies).toEqual([{ include_completed: false }]));
  });

  it("drops off-topic passing-mention circulars when focused wage decrees exist (Bug 5)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        const reply = (value: unknown) =>
          Promise.resolve(new Response(JSON.stringify(value), { status: 200 }));
        if (url.endsWith("/api/v1/categories")) return reply([]);
        if (url.includes("/api/v1/conflicts/scans")) return reply({ total: 0, items: [] });
        if (url.endsWith("/api/v1/search/comprehensive") && init?.method === "POST") {
          return reply({
            result_set_id: "rs-focus",
            query: "lương tối thiểu",
            as_of_date: "2026-01-15",
            page: 1,
            page_size: 12,
            view: "documents",
            total_items: 4,
            has_more: false,
            items: [],
            documents: [
              {
                rank: 1, document_id: "d1", document_version_id: "v1",
                document_number: "399/2026/NĐ-CP",
                title: "Quy định mức lương tối thiểu đối với người lao động", doc_type: "decree",
                best_tier: "direct", tier_counts: {}, listing: false,
                matched_clause_count: 3, has_more_clauses: false, clauses: [], groups: [],
              },
              {
                rank: 2, document_id: "d2", document_version_id: "v2",
                document_number: "74/2024/NĐ-CP",
                title: "Quy định mức lương tối thiểu", doc_type: "decree",
                best_tier: "direct", tier_counts: {}, listing: false,
                matched_clause_count: 2, has_more_clauses: false, clauses: [], groups: [],
              },
              {
                rank: 3, document_id: "d3", document_version_id: "v3",
                document_number: "10/2026/TT-BYT",
                title: "Quy định quản lý thiết bị y tế", doc_type: "circular",
                best_tier: "direct", tier_counts: {}, listing: false,
                matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
              },
              {
                rank: 4, document_id: "d4", document_version_id: "v4",
                document_number: "12/2026/TT-BNV",
                title: "Quy định tiêu chuẩn chức danh công chức", doc_type: "circular",
                best_tier: "direct", tier_counts: {}, listing: false,
                matched_clause_count: 1, has_more_clauses: false, clauses: [], groups: [],
              },
            ],
            hidden_items: 0,
            scope: { documents_in_scope: 4, categories: [], as_of_date: "2026-01-15", statement: "" },
            channels: {},
            totals: { clauses: 7, documents: 4, only_semantic: 0, only_relation: 0, only_concept: 0 },
            ranking: { reranked: false, reranked_count: 0, total: 4 },
            concepts: [],
            sections: [],
            display: "all",
          });
        }
        return reply({});
      }),
    );

    render(<ConflictReviewPage accessToken="tok-focus" />);
    fireEvent.click(screen.getByLabelText("Tìm nhanh theo chủ đề"));
    fireEvent.change(screen.getByLabelText("Chủ đề / nội dung cần rà soát"), {
      target: { value: "lương tối thiểu" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Tìm văn bản liên quan" }));
    await screen.findByText(/Đã chọn 2\/20 văn bản liên quan/);
    expect(screen.getByText(/399\/2026\/NĐ-CP/)).toBeInTheDocument();
    expect(screen.getByText(/74\/2024\/NĐ-CP/)).toBeInTheDocument();
    expect(screen.queryByText(/10\/2026\/TT-BYT/)).not.toBeInTheDocument();
    expect(screen.queryByText(/12\/2026\/TT-BNV/)).not.toBeInTheDocument();
  });
});
