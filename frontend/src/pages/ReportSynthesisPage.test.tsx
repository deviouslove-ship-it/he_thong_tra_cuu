import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ReportSynthesisPage } from "./ReportSynthesisPage";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("supports personal-only temp upload, system discovery, report rendering, citation preview and copy", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });

  const tempFile = {
    file_id: "tmp_abc",
    filename: "SoLieu_TinhD_2026.xlsx",
    file_format: "xlsx",
    size_bytes: 12040,
    section_count: 2,
    table_count: 2,
    char_count: 850,
    warnings: [],
    uploaded_at: "2026-12-09T12:00:00Z",
    expires_at: "2026-12-09T13:00:00Z",
  };

  const completedRun = {
    run_id: "rep_123",
    prompt: "Tổng hợp khó khăn ANTT tỉnh A, D năm 2026",
    include_proposals: true,
    source_count: 2,
    system_source_count: 1,
    temp_source_count: 1,
    status: "completed",
    progress_done: 3,
    progress_total: 3,
    current_step: "Đã hoàn tất báo cáo tổng hợp.",
    error_code: null,
    error_message: null,
    created_at: "2026-12-09T12:01:00Z",
    completed_at: "2026-12-09T12:01:10Z",
    expires_at: "2026-12-09T13:01:00Z",
    result: {
      title: "Báo cáo tổng hợp khó khăn ANTT năm 2026",
      scope_summary: "Tổng hợp từ 2 tài liệu (1 văn bản từ Kho hệ thống + 1 tệp cá nhân tạm).",
      overview: "Hai tỉnh A và D đều gặp khó khăn về lực lượng tuần tra cấp xã trong năm 2026.",
      metrics_table: {
        title: "Bảng tổng hợp số liệu ANTT 2026",
        columns: ["Đơn vị", "Số vụ vi phạm"],
        rows: [
          ["Tỉnh A", "124"],
          ["Tỉnh D", "89"],
        ],
      },
      sections: [
        {
          key: "difficulties",
          title: "Khó khăn, tồn tại & Hạn chế",
          items: [
            {
              label: "Thiếu biên chế",
              unit: "Tỉnh A",
              text: "Tỉnh A xảy ra 124 vụ nhưng thiếu lực lượng tuần tra.",
              citations: [
                {
                  source_id: "sys_doc-a",
                  origin: "system",
                  source_label: "Báo cáo 12/BC-CAT",
                  location: "Mục II · Tr.3",
                  quote_snippet: "Toàn tỉnh xảy ra 124 vụ, biên chế cấp xã còn thiếu.",
                  viewer_url: null,
                },
              ],
              verification: "checked",
              check_note: null,
            },
          ],
        },
      ],
      proposals: [
        {
          target_difficulty: "Thiếu biên chế tuần tra",
          title: "Tăng cường điều động theo địa bàn trọng điểm",
          action: "Bố trí lực lượng tăng cường cho các xã có số vụ cao.",
          horizon: "ngắn hạn",
          priority: "cao",
        },
      ],
      proposals_notice:
        "Phương án đề xuất chỉ mang tính tham khảo do AI xây dựng, không thay thế chỉ đạo, kết luận hoặc quy định chính thức.",
      sources: [
        {
          source_id: "sys_doc-a",
          origin: "system",
          label: "Báo cáo 12/BC-CAT",
          title: "Báo cáo tình hình ANTT tỉnh A năm 2026",
          doc_type_label: "Báo cáo",
          issuing_body: "Công an tỉnh A",
          publication_date: "2026-06-15",
          document_id: "doc-a",
          chunks_used: 3,
          warnings: [],
          preview_chunks: [],
        },
        {
          source_id: "tmp_abc",
          origin: "personal_temp",
          label: "SoLieu_TinhD_2026.xlsx",
          title: "SoLieu_TinhD_2026.xlsx",
          doc_type_label: "Tệp tạm (XLSX)",
          issuing_body: null,
          publication_date: null,
          document_id: null,
          chunks_used: 2,
          warnings: [],
          preview_chunks: [],
        },
      ],
      verification_summary: { checked: 1, needs_review: 0, total: 1 },
      ai_used: true,
      ai_disabled_by_classification: false,
      model_notice: null,
      markdown_export: "# Báo cáo tổng hợp khó khăn ANTT năm 2026\n\nNội dung đầy đủ.",
    },
  };

  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    if (url.endsWith("/api/v1/categories")) {
      return Promise.resolve(
        new Response(JSON.stringify([{ id: "cat-bc", code: "BAO_CAO", name: "Báo cáo", document_count: 8 }]), {
          status: 200,
        }),
      );
    }
    if (url.endsWith("/api/v1/reports/temp-files") && init?.method === "GET") {
      return Promise.resolve(new Response(JSON.stringify({ items: [], max_files: 20 }), { status: 200 }));
    }
    if (url.endsWith("/api/v1/reports/temp-files") && init?.method === "POST") {
      return Promise.resolve(
        new Response(JSON.stringify({ uploaded: [tempFile], items: [tempFile], max_files: 20 }), {
          status: 201,
        }),
      );
    }
    if (url.endsWith("/api/v1/reports/runs") && init?.method === "GET") {
      return Promise.resolve(new Response(JSON.stringify({ items: [] }), { status: 200 }));
    }
    if (url.endsWith("/api/v1/reports/discover") && init?.method === "POST") {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            query: "Tổng hợp khó khăn ANTT tỉnh A, D năm 2026",
            total_found: 1,
            items: [
              {
                document_id: "doc-a",
                document_number: "12/BC-CAT",
                title: "Báo cáo tình hình ANTT tỉnh A năm 2026",
                doc_type: "report",
                doc_type_label: "Báo cáo",
                issuing_body: "Công an tỉnh A",
                publication_date: "2026-06-15",
                classification_level: "THUONG",
                classification_rank: 0,
                matched_clauses: 4,
                snippet: "Khó khăn về biên chế cấp xã",
              },
            ],
          }),
          { status: 200 },
        ),
      );
    }
    if (url.endsWith("/api/v1/reports/runs") && init?.method === "POST") {
      return Promise.resolve(
        new Response(JSON.stringify({ ...completedRun, status: "running", result: undefined }), {
          status: 202,
        }),
      );
    }
    if (url.endsWith("/api/v1/reports/runs/rep_123") && init?.method === "GET") {
      return Promise.resolve(new Response(JSON.stringify(completedRun), { status: 200 }));
    }
    return Promise.resolve(new Response("{}", { status: 200 }));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<ReportSynthesisPage accessToken="tok" />);

  // Enter report prompt
  fireEvent.change(screen.getByLabelText("Nội dung cần tổng hợp"), {
    target: { value: "Tổng hợp khó khăn ANTT tỉnh A, D năm 2026" },
  });

  // Discover from system corpus
  fireEvent.click(screen.getByRole("button", { name: /Tìm nguồn phù hợp/ }));
  expect(await screen.findByText(/Báo cáo 12\/BC-CAT/)).toBeInTheDocument();

  // Upload a temporary Excel file
  const input = screen.getByLabelText("Chọn tệp cá nhân để tổng hợp");
  const file = new File(["dummy"], "SoLieu_TinhD_2026.xlsx", {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  fireEvent.change(input, { target: { files: [file] } });
  expect(await screen.findByText(/SoLieu_TinhD_2026\.xlsx/)).toBeInTheDocument();
  expect(screen.getByText(/2 \/ 20/)).toBeInTheDocument();

  // Start synthesis and wait for polled completion
  fireEvent.click(screen.getByRole("button", { name: /Bắt đầu tổng hợp \(2 tài liệu\)/ }));
  expect(
    await screen.findByRole("heading", { name: "Báo cáo tổng hợp khó khăn ANTT năm 2026" }, { timeout: 4000 }),
  ).toBeInTheDocument();

  // Verify table, proposals reference disclaimer, citation preview and copy button
  expect(screen.getByText(/Bảng tổng hợp số liệu ANTT 2026/)).toBeInTheDocument();
  expect(screen.getByText("Tỉnh D")).toBeInTheDocument();
  expect(screen.getByText(/chỉ mang tính tham khảo do AI xây dựng/)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /Báo cáo 12\/BC-CAT · Mục II · Tr\.3/ }));
  expect(screen.getByText(/Toàn tỉnh xảy ra 124 vụ/)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /Sao chép báo cáo/ }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(completedRun.result.markdown_export));
});

it("displays partial AI status badge when ai_stats shows mixed AI and fallback", async () => {
  const partialRun = {
    run_id: "rep_partial",
    prompt: "Tổng hợp 4 báo cáo quý",
    include_proposals: false,
    source_count: 4,
    system_source_count: 0,
    temp_source_count: 4,
    status: "completed",
    progress_done: 5,
    progress_total: 5,
    current_step: "Đã hoàn tất báo cáo tổng hợp.",
    error_code: null,
    error_message: null,
    created_at: "2026-12-10T01:00:00Z",
    completed_at: "2026-12-10T01:02:00Z",
    expires_at: "2026-12-10T02:00:00Z",
    result: {
      title: "Báo cáo tổng hợp: Tổng hợp 4 báo cáo quý",
      scope_summary: "Tổng hợp từ 4 tài liệu (4 tệp cá nhân tạm).",
      overview: "Tổng hợp tình hình kinh tế và an ninh trật tự.",
      metrics_table: null,
      sections: [],
      proposals: [],
      proposals_notice: "",
      sources: [],
      verification_summary: { checked: 4, needs_review: 0, total: 4 },
      ai_used: true,
      ai_disabled_by_classification: false,
      ai_stats: {
        map_succeeded: 1,
        map_total: 4,
        reduce_succeeded: false,
        circuit_broken: true,
      },
      model_notice: "Mô hình AI cục bộ phản hồi quá chậm (timeout liên tiếp).",
      markdown_export: "# Báo cáo",
    },
  };

  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/api/v1/categories")) {
        return Promise.resolve(new Response("[]", { status: 200 }));
      }
      if (url.endsWith("/api/v1/reports/temp-files")) {
        return Promise.resolve(new Response(JSON.stringify({ items: [], max_files: 20 }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/reports/runs") && init?.method === "GET") {
        return Promise.resolve(new Response(JSON.stringify({ items: [partialRun] }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/reports/runs/rep_partial")) {
        return Promise.resolve(new Response(JSON.stringify(partialRun), { status: 200 }));
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    }),
  );

  render(<ReportSynthesisPage accessToken="tok" />);
  expect(await screen.findByText(/AI một phần \(1\/4\) \+ trích xuất xác định/)).toBeInTheDocument();
  expect(screen.getByText(/timeout liên tiếp/)).toBeInTheDocument();
});
