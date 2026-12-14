import { ApiRequestError } from "./client";

function resolveApiBase(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(
    /\/$/,
    "",
  );
  return configured || "";
}

const API_BASE = resolveApiBase();

export type ReportRunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface TempReportFile {
  file_id: string;
  filename: string;
  file_format: "pdf" | "docx" | "doc" | "txt" | "xlsx" | "csv";
  size_bytes: number;
  section_count: number;
  table_count: number;
  char_count: number;
  warnings: string[];
  uploaded_at: string;
  expires_at: string;
}

export interface DiscoveredReportDoc {
  document_id: string;
  document_number: string | null;
  title: string;
  doc_type: string | null;
  doc_type_label: string;
  issuing_body: string | null;
  publication_date: string | null;
  classification_level: string;
  classification_rank: number;
  matched_clauses: number;
  indicator_matched?: boolean;
  snippet: string;
}

export interface DiscoverSourcesResponse {
  notice?: string;
  query: string;
  understood?: Record<string, unknown> | null;
  total_found: number;
  items: DiscoveredReportDoc[];
}

export interface ReportCitation {
  source_id: string;
  origin: "system" | "personal_temp";
  source_label: string;
  location: string;
  quote_snippet: string;
  viewer_url: string | null;
  page?: number | null;
  source_format?: string | null;
}

export interface ReportSectionItem {
  label: string | null;
  unit: string | null;
  text: string;
  citations: ReportCitation[];
  verification: "checked" | "needs_review";
  check_note: string | null;
}

export interface ReportSection {
  key: string;
  title: string;
  items: ReportSectionItem[];
}

export interface ReportMetricsTable {
  title: string;
  columns: string[];
  rows: string[][];
}

export interface ReportProposal {
  target_difficulty: string | null;
  title: string;
  action: string;
  horizon: string;
  priority: string;
}

export interface ReportSourcePreviewChunk {
  location: string;
  heading: string;
  snippet: string;
  is_table: boolean;
  viewer_url: string | null;
}

export interface ReportSourceView {
  source_id: string;
  origin: "system" | "personal_temp";
  label: string;
  title: string;
  doc_type_label: string;
  issuing_body: string | null;
  publication_date: string | null;
  document_id: string | null;
  relevance?: "primary" | "background";
  chunks_used: number;
  warnings: string[];
  preview_chunks: ReportSourcePreviewChunk[];
}

export interface ReportDerivedCalculation {
  operation: string;
  summary_text: string;
  formula: string;
  result_value: number | null;
  result_display: string;
  unit: string;
  derived_from: string[];
  citations: ReportCitation[];
  is_auto_calculated: boolean;
}

export interface ReportDirectAnswer {
  headline: string;
  bullets: string[];
  calculations: ReportDerivedCalculation[];
  citations: ReportCitation[];
  mode: "computed" | "extracted" | "qualitative";
}

export interface ReportResult {
  title: string;
  scope_summary: string;
  direct_answer?: ReportDirectAnswer | null;
  overview: string;
  metrics_table: ReportMetricsTable | null;
  sections: ReportSection[];
  proposals: ReportProposal[];
  proposals_notice: string;
  sources: ReportSourceView[];
  verification_summary: {
    checked: number;
    needs_review: number;
    total: number;
  };
  ai_used: boolean;
  ai_disabled_by_classification: boolean;
  ai_stats?: {
    map_succeeded: number;
    map_total: number;
    reduce_succeeded: boolean;
    circuit_broken: boolean;
  };
  model_notice: string | null;
  markdown_export: string;
}

export interface ReportRunView {
  run_id: string;
  prompt: string;
  include_proposals: boolean;
  use_ai?: boolean;
  source_count: number;
  system_source_count: number;
  temp_source_count: number;
  status: ReportRunStatus;
  progress_done: number;
  progress_total: number;
  current_step: string;
  phase?: string;
  phase_label?: string;
  started_at?: string | null;
  step_started_at?: string | null;
  elapsed_seconds?: number;
  eta_min_seconds?: number | null;
  eta_max_seconds?: number | null;
  eta_basis?: "history" | "live" | "deterministic" | "default";
  overrun?: boolean;
  estimated_step_seconds?: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  expires_at: string;
  result?: ReportResult | null;
}

export interface ReportEstimate {
  source_count: number;
  use_ai: boolean;
  ai_available: boolean;
  eta_min_seconds: number | null;
  eta_max_seconds: number | null;
  eta_basis: "history" | "live" | "deterministic" | "default";
  per_call_seconds: number | null;
  planned_ai_calls: number;
  suggest_fast_mode: boolean;
}

async function reportFetch<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (init.signal?.aborted) abort();
  init.signal?.addEventListener("abort", abort, { once: true });
  const timeout = window.setTimeout(abort, init.body instanceof FormData ? 180_000 : 45_000);
  let response: Response;
  let text: string;
  try {
    response = await fetch(API_BASE + path, {
      ...init, headers, signal: controller.signal,
    });
    text = await response.text();
  } catch (caught) {
    if (controller.signal.aborted && !init.signal?.aborted) {
      throw new ApiRequestError("Quá thời gian chờ phản hồi. Hãy kiểm tra lại trạng thái.", 408, "TIMEOUT");
    }
    throw caught;
  } finally {
    window.clearTimeout(timeout);
    init.signal?.removeEventListener("abort", abort);
  }
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      if (response.ok) {
        throw new ApiRequestError("Phản hồi báo cáo không hợp lệ.", 502, "INVALID_RESPONSE");
      }
    }
  }
  if (response.ok && (!text || !parsed || typeof parsed !== "object" || Array.isArray(parsed))) {
    throw new ApiRequestError("Thiếu dữ liệu báo cáo.", 502, "INVALID_RESPONSE");
  }
  if (!response.ok) {
    const message =
      typeof parsed.message === "string" && parsed.message
        ? parsed.message
        : `Yêu cầu thất bại (HTTP ${response.status}).`;
    const code = typeof parsed.code === "string" ? parsed.code : `HTTP_${response.status}`;
    throw new ApiRequestError(message, response.status, code);
  }
  return parsed as T;
}

export async function listReportTempFiles(
  token: string,
  options?: { signal?: AbortSignal },
): Promise<{ items: TempReportFile[]; max_files: number }> {
  return reportFetch("/api/v1/reports/temp-files", token, {
    method: "GET",
    signal: options?.signal,
  });
}

export async function uploadReportTempFiles(
  token: string,
  files: File[],
): Promise<{ uploaded: TempReportFile[]; items: TempReportFile[]; max_files: number }> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }
  return reportFetch("/api/v1/reports/temp-files", token, {
    method: "POST",
    body: formData,
  });
}

export async function deleteReportTempFile(
  token: string,
  fileId: string,
): Promise<{ deleted: boolean; file_id: string }> {
  return reportFetch(`/api/v1/reports/temp-files/${encodeURIComponent(fileId)}`, token, {
    method: "DELETE",
  });
}

export async function clearReportTempFiles(
  token: string,
): Promise<{ deleted_count: number }> {
  return reportFetch("/api/v1/reports/temp-files", token, {
    method: "DELETE",
  });
}

export async function discoverReportSources(
  token: string,
  payload: {
    q: string;
    category_ids?: string[];
    doc_types?: string[];
    as_of_date?: string;
    publication_date_from?: string;
    publication_date_to?: string;
    include_expired?: boolean;
    limit?: number;
  },
): Promise<DiscoverSourcesResponse> {
  return reportFetch("/api/v1/reports/discover", token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function estimateReportRun(
  token: string,
  params: { sources: number; use_ai: boolean },
  options?: { signal?: AbortSignal },
): Promise<ReportEstimate> {
  const qs = new URLSearchParams({
    sources: String(Math.max(1, params.sources)),
    use_ai: params.use_ai ? "true" : "false",
  });
  return reportFetch(`/api/v1/reports/estimate?${qs.toString()}`, token, {
    method: "GET",
    signal: options?.signal,
  });
}

export async function createReportRun(
  token: string,
  payload: {
    prompt: string;
    document_ids: string[];
    temp_file_ids: string[];
    include_proposals: boolean;
    use_ai?: boolean;
    as_of_date?: string;
    include_expired?: boolean;
  },
): Promise<ReportRunView> {
  return reportFetch("/api/v1/reports/runs", token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function listReportRuns(
  token: string,
  options?: { signal?: AbortSignal },
): Promise<{ items: ReportRunView[] }> {
  return reportFetch("/api/v1/reports/runs", token, {
    method: "GET",
    signal: options?.signal,
  });
}

export async function getReportRun(
  token: string,
  runId: string,
  options?: { signal?: AbortSignal },
): Promise<ReportRunView> {
  return reportFetch(`/api/v1/reports/runs/${encodeURIComponent(runId)}`, token, {
    method: "GET",
    signal: options?.signal,
  });
}

export async function cancelReportRun(
  token: string,
  runId: string,
): Promise<ReportRunView> {
  return reportFetch(`/api/v1/reports/runs/${encodeURIComponent(runId)}/cancel`, token, {
    method: "POST",
  });
}

export async function deleteReportRun(
  token: string,
  runId: string,
): Promise<{ deleted: boolean; run_id: string }> {
  return reportFetch(`/api/v1/reports/runs/${encodeURIComponent(runId)}`, token, {
    method: "DELETE",
  });
}
