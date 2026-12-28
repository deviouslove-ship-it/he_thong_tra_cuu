import { MetricCell } from "../components/MetricCell";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ClipboardCopy,
  Clock,
  FileSpreadsheet,
  FileText,
  FolderSearch,
  Lightbulb,
  Loader2,
  Sparkles,
  Square,
  Trash2,
  Upload,
  X,
  Zap,
} from "lucide-react";

import { OpenOriginalButton } from "../components/OpenOriginalButton";
import { ApiRequestError, listAuthorizedCategories } from "../api/client";
import {
  cancelReportRun,
  clearReportTempFiles,
  createReportRun,
  deleteReportRun,
  deleteReportTempFile,
  discoverReportSources,
  estimateReportRun,
  getReportRun,
  listReportRuns,
  listReportTempFiles,
  uploadReportTempFiles,
  type DiscoveredReportDoc,
  type ReportCitation,
  type ReportEstimate,
  type ReportRunView,
  type TempReportFile,
} from "../api/reports";
import { DOC_TYPE_GROUPS } from "../components/categoryGroups";
import { FormattedClaimText } from "../components/FormattedClaimText";
import { GroupedCategoryPicker } from "../components/GroupedCategoryPicker";
import type { AuthorizedCategory } from "../types";

const MAX_SOURCES = 20;
const ACCEPTED_TEMP_FILES = ".pdf,.docx,.doc,.txt,.xlsx,.csv";
const DEFAULT_VISIBLE_ITEMS = 8;

type SourceMode = "system" | "combined" | "personal";

interface ReportSynthesisPageProps {
  accessToken?: string;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatClock(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function formatEtaRange(minSec: number | null | undefined, maxSec: number | null | undefined): string | null {
  if (minSec == null || maxSec == null || minSec <= 0 || maxSec <= 0) {
    return null;
  }
  const lo = Math.max(1, Math.round(minSec));
  const hi = Math.max(lo, Math.round(maxSec));
  if (hi < 60) {
    return lo === hi ? `${lo} giây` : `${lo}–${hi} giây`;
  }
  const loMin = Math.max(1, Math.floor(lo / 60));
  const hiMin = Math.max(loMin, Math.ceil(hi / 60));
  return loMin === hiMin ? `${loMin} phút` : `${loMin}–${hiMin} phút`;
}

export function ReportSynthesisPage({ accessToken }: ReportSynthesisPageProps) {
  const [sourceMode, setSourceMode] = useState<SourceMode>("combined");
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [categoriesLoaded, setCategoriesLoaded] = useState(false);
  const [selectedCategoryIds, setSelectedCategoryIds] = useState<string[]>([]);
  const [docType, setDocType] = useState("");
  const [asOfDate, setAsOfDate] = useState("");
  const [publicationFrom, setPublicationFrom] = useState("");
  const [publicationTo, setPublicationTo] = useState("");
  const [includeExpired, setIncludeExpired] = useState(false);

  const [prompt, setPrompt] = useState("");
  const [useAi, setUseAi] = useState(true);
  const [includeProposals, setIncludeProposals] = useState(true);
  const [runEstimate, setRunEstimate] = useState<ReportEstimate | null>(null);
  const [tickNow, setTickNow] = useState<number>(() => Date.now());
  const lastPollAtRef = useRef<number>(Date.now());

  const [discoveredDocs, setDiscoveredDocs] = useState<DiscoveredReportDoc[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [discoverInfo, setDiscoverInfo] = useState<string>();
  const [discoverBusy, setDiscoverBusy] = useState(false);

  const [tempFiles, setTempFiles] = useState<TempReportFile[]>([]);
  const [selectedTempIds, setSelectedTempIds] = useState<string[]>([]);
  const [uploadBusy, setUploadBusy] = useState(false);

  const [runs, setRuns] = useState<ReportRunView[]>([]);
  const [activeRun, setActiveRun] = useState<ReportRunView | null>(null);
  const [startingRun, setStartingRun] = useState(false);
  const [error, setError] = useState<string>();
  const [copied, setCopied] = useState(false);
  const [activeCitation, setActiveCitation] = useState<ReportCitation | null>(null);
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({});

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const loadInitialState = useCallback(async (token: string, signal: AbortSignal) => {
    try {
      const [cats, temps, runList] = await Promise.all([
        listAuthorizedCategories(token, { signal }).catch(() => [] as AuthorizedCategory[]),
        listReportTempFiles(token, { signal }).catch(() => ({ items: [], max_files: MAX_SOURCES })),
        listReportRuns(token, { signal }).catch(() => ({ items: [] })),
      ]);
      if (signal.aborted) return;
      setCategories(cats);
      setCategoriesLoaded(true);
      setTempFiles(temps.items);
      setSelectedTempIds(temps.items.map((f) => f.file_id));
      setRuns(runList.items);
      if (runList.items.length > 0 && !activeRun) {
        const latest = await getReportRun(token, runList.items[0].run_id, { signal }).catch(
          () => null,
        );
        if (!signal.aborted && latest) {
          setActiveRun(latest);
        }
      }
    } catch {
      // Handled per-request above.
    }
  }, [activeRun]);

  useEffect(() => {
    if (!accessToken) {
      setCategories([]);
      setCategoriesLoaded(false);
      setTempFiles([]);
      setSelectedTempIds([]);
      setRuns([]);
      setActiveRun(null);
      return undefined;
    }
    const controller = new AbortController();
    void loadInitialState(accessToken, controller.signal);
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  const citationPanel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (activeCitation) citationPanel.current?.focus();
  }, [activeCitation]);

  // Poll active run while queued or running.
  useEffect(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (
      !accessToken ||
      !activeRun ||
      (activeRun.status !== "queued" && activeRun.status !== "running")
    ) {
      return undefined;
    }
    let cancelled = false;
    let failures = 0;
    const poll = async () => {
      try {
        const updated = await getReportRun(accessToken, activeRun.run_id);
        if (cancelled) return;
        lastPollAtRef.current = Date.now();
        if (failures >= 3) setError((msg) => msg?.startsWith("Chưa lấy được tiến độ") ? undefined : msg);
        setActiveRun(updated);
        setRuns((prev) =>
          prev.map((item) => (item.run_id === updated.run_id ? { ...item, ...updated } : item)),
        );
      } catch (caught) {
        if (cancelled) return;
        if (caught instanceof ApiRequestError && [401, 403, 404].includes(caught.status)) {
          setActiveRun(null);
          setError(caught.message);
          return;
        }
        failures += 1;
        if (failures === 3) setError("Chưa lấy được tiến độ. Đang thử kết nối lại…");
        pollTimerRef.current = window.setTimeout(() => void poll(), Math.min(15000, 1500 * failures));
      }
    };
    pollTimerRef.current = window.setTimeout(() => void poll(), 1200);
    return () => {
      cancelled = true;
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };
  }, [accessToken, activeRun]);

  const effectiveDocIds = useMemo(
    () => (sourceMode === "personal" ? [] : selectedDocIds),
    [sourceMode, selectedDocIds],
  );
  const effectiveTempIds = useMemo(
    () => (sourceMode === "system" ? [] : selectedTempIds),
    [sourceMode, selectedTempIds],
  );
  const totalSelectedSources = effectiveDocIds.length + effectiveTempIds.length;
  const hasUnreadableFile = tempFiles.some(
    (file) => effectiveTempIds.includes(file.file_id) && file.section_count === 0,
  );
  const isOverLimit = totalSelectedSources > MAX_SOURCES;
  const isRunning = activeRun?.status === "queued" || activeRun?.status === "running";

  // Live 1-second timer while a synthesis run is active so elapsed time & ETA tick smoothly.
  useEffect(() => {
    if (!isRunning) return undefined;
    setTickNow(Date.now());
    const id = window.setInterval(() => setTickNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [isRunning]);

  // Fetch pre-run ETA estimate whenever source count or AI mode changes.
  useEffect(() => {
    if (!accessToken || totalSelectedSources <= 0 || isOverLimit) {
      setRunEstimate(null);
      return undefined;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void estimateReportRun(
        accessToken,
        { sources: totalSelectedSources, use_ai: useAi },
        { signal: controller.signal },
      )
        .then((est) => {
          if (!controller.signal.aborted && typeof est?.eta_basis === "string") {
            setRunEstimate(est);
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) setRunEstimate(null);
        });
    }, 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [accessToken, totalSelectedSources, isOverLimit, useAi]);

  const hasDiscoverFilter =
    selectedCategoryIds.length > 0 ||
    Boolean(docType) ||
    Boolean(publicationFrom) ||
    Boolean(publicationTo);

  const handleDiscover = async () => {
    if (!accessToken) return;
    const q = prompt.trim();
    if (q.length < 2 && !hasDiscoverFilter) {
      setError("Hãy nhập yêu cầu tổng hợp hoặc chọn Danh mục / Loại văn bản / Ngày ban hành để tìm nguồn.");
      return;
    }
    setError(undefined);
    setDiscoverBusy(true);
    try {
      const response = await discoverReportSources(accessToken, {
        q,
        category_ids: selectedCategoryIds.length ? selectedCategoryIds : undefined,
        doc_types: docType ? [docType] : undefined,
        as_of_date: asOfDate || undefined,
        publication_date_from: publicationFrom || undefined,
        publication_date_to: publicationTo || undefined,
        include_expired: includeExpired,
        limit: 100,
      });
      setDiscoveredDocs(response.items);
      const room = Math.max(0, MAX_SOURCES - effectiveTempIds.length);
      // An issuer/year match from metadata alone needs manual selection.
      const eligible = response.items.filter((d) =>
        !q || (d.indicator_matched ?? d.matched_clauses > 0),
      );
      setSelectedDocIds(eligible.length <= room && response.items.length === response.total_found
        ? eligible.map((d) => d.document_id) : []);
      setDiscoverInfo(
        response.notice ?? (response.items.length > 0 && !eligible.length
          ? "Chưa đủ căn cứ để tự chọn nguồn. Hãy kiểm tra chỉ tiêu trong từng tài liệu."
          : response.items.length > 0
          ? `Tìm thấy ${response.total_found} văn bản.`
          : "Không tìm thấy văn bản khớp."),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể tìm nguồn từ kho hệ thống.");
    } finally {
      setDiscoverBusy(false);
    }
  };

  const handleUploadFiles = async (fileList: FileList | null) => {
    if (!accessToken || !fileList || fileList.length === 0) return;
    setError(undefined);
    setUploadBusy(true);
    try {
      const res = await uploadReportTempFiles(accessToken, Array.from(fileList));
      setTempFiles(res.items);
      const newIds = res.uploaded.map((item) => item.file_id);
      setSelectedTempIds((prev) => Array.from(new Set([...prev, ...newIds])));
      if (sourceMode === "system") {
        setSourceMode("combined");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể đọc tệp cá nhân tạm.");
    } finally {
      setUploadBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleRemoveTempFile = async (fileId: string) => {
    if (!accessToken) return;
    setError(undefined);
    try {
      await deleteReportTempFile(accessToken, fileId);
      setTempFiles((prev) => prev.filter((item) => item.file_id !== fileId));
      setSelectedTempIds((prev) => prev.filter((id) => id !== fileId));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể xóa tệp tạm.");
    }
  };

  const handleClearTempFiles = async () => {
    if (!accessToken) return;
    setError(undefined);
    try {
      await clearReportTempFiles(accessToken);
      setTempFiles([]);
      setSelectedTempIds([]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể xóa danh sách tệp tạm.");
    }
  };

  const handleStartReport = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!accessToken) return;
    const q = prompt.trim();
    if (q.length < 3) {
      setError("Vui lòng nhập yêu cầu tổng hợp báo cáo chi tiết hơn.");
      return;
    }
    if (hasUnreadableFile) {
      setError("Hãy bỏ chọn tệp không có nội dung đọc được.");
      return;
    }
    if (totalSelectedSources === 0) {
      setError(
        sourceMode === "personal"
          ? "Vui lòng tải và chọn ít nhất 1 tệp cá nhân để tổng hợp."
          : "Vui lòng chọn ít nhất 1 tài liệu từ Kho hệ thống hoặc tải tệp cá nhân.",
      );
      return;
    }
    if (isOverLimit) {
      setError(`Mỗi lượt tổng hợp tối đa ${MAX_SOURCES} tài liệu. Vui lòng bỏ chọn bớt.`);
      return;
    }
    setError(undefined);
    setActiveCitation(null);
    setExpandedSections({});
    setStartingRun(true);
    try {
      const created = await createReportRun(accessToken, {
        prompt: q,
        document_ids: effectiveDocIds,
        temp_file_ids: effectiveTempIds,
        include_proposals: useAi ? includeProposals : false,
        use_ai: useAi,
        as_of_date: asOfDate || undefined,
        include_expired: includeExpired || undefined,
      });
      lastPollAtRef.current = Date.now();
      setActiveRun(created);
      setRuns((prev) => [created, ...prev.filter((r) => r.run_id !== created.run_id)]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể bắt đầu tổng hợp báo cáo.");
    } finally {
      setStartingRun(false);
    }
  };

  const handleCancelRun = async () => {
    if (!accessToken || !activeRun) return;
    try {
      const updated = await cancelReportRun(accessToken, activeRun.run_id);
      setActiveRun(updated);
      setRuns((prev) =>
        prev.map((item) => (item.run_id === updated.run_id ? { ...item, ...updated } : item)),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể dừng lượt tổng hợp.");
    }
  };

  const handleSelectRun = async (runId: string) => {
    if (!accessToken) return;
    setActiveCitation(null);
    setExpandedSections({});
    try {
      const detail = await getReportRun(accessToken, runId);
      setActiveRun(detail);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể tải báo cáo.");
    }
  };

  const handleDeleteRun = async (runId: string) => {
    if (!accessToken) return;
    try {
      await deleteReportRun(accessToken, runId);
      setRuns((prev) => prev.filter((item) => item.run_id !== runId));
      if (activeRun?.run_id === runId) {
        setActiveRun(null);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể xóa lượt báo cáo.");
    }
  };

  const handleCopyReport = async () => {
    const text = activeRun?.result?.markdown_export;
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      setError("Trình duyệt không cho phép sao chép tự động; hãy bôi đen và Ctrl+C.");
    }
  };

  const toggleDocId = (id: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const toggleTempId = (id: string) => {
    setSelectedTempIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const visibleHistoryRuns = useMemo(() => {
    const deduped: ReportRunView[] = [];
    const seen = new Set<string>();
    for (const item of runs) {
      const key = `${item.prompt.trim().toLowerCase()}|${item.source_count}`;
      if (item.run_id === activeRun?.run_id || !seen.has(key)) {
        seen.add(key);
        deduped.push(item);
      }
      if (deduped.length >= 6) break;
    }
    return deduped;
  }, [runs, activeRun?.run_id]);

  const report = activeRun?.result ?? null;
  const liveDeltaSeconds = isRunning
    ? Math.max(0, (tickNow - lastPollAtRef.current) / 1000)
    : 0;
  const liveElapsedSeconds =
    activeRun != null
      ? activeRun.elapsed_seconds != null
        ? activeRun.elapsed_seconds + liveDeltaSeconds
        : activeRun.started_at
          ? Math.max(0, (tickNow - Date.parse(activeRun.started_at)) / 1000)
          : liveDeltaSeconds
      : 0;
  const liveStepElapsedSeconds =
    isRunning && activeRun?.step_started_at
      ? Math.max(0, (tickNow - Date.parse(activeRun.step_started_at)) / 1000)
      : liveDeltaSeconds;
  const liveStepFraction =
    isRunning && activeRun?.estimated_step_seconds && activeRun.estimated_step_seconds > 0
      ? Math.min(0.95, liveStepElapsedSeconds / activeRun.estimated_step_seconds)
      : 0;
  const progressPct =
    activeRun && activeRun.progress_total > 0
      ? Math.min(
          activeRun.status === "completed" ? 100 : 99,
          Math.round(
            ((activeRun.progress_done + (isRunning ? liveStepFraction : 0)) /
              activeRun.progress_total) *
              100,
          ),
        )
      : 0;
  const liveEtaMin =
    activeRun?.eta_min_seconds != null
      ? Math.max(1, Math.round(activeRun.eta_min_seconds - liveDeltaSeconds))
      : null;
  const liveEtaMax =
    activeRun?.eta_max_seconds != null
      ? Math.max(liveEtaMin ?? 1, Math.round(activeRun.eta_max_seconds - liveDeltaSeconds))
      : null;
  const liveOverrun = Boolean(
    activeRun?.overrun ||
      (activeRun?.estimated_step_seconds &&
        activeRun.estimated_step_seconds > 0 &&
        liveStepElapsedSeconds > activeRun.estimated_step_seconds * 1.15),
  );
  const liveEtaText = formatEtaRange(liveEtaMin, liveEtaMax);
  const preRunEtaText = runEstimate
    ? formatEtaRange(runEstimate.eta_min_seconds, runEstimate.eta_max_seconds)
    : null;

  return (
    <div className="report-page">
      <div className="report-layout">
        <aside aria-label="Thiết lập nguồn và yêu cầu tổng hợp" className="report-left-pane">
          <form id="report-request" className="report-form" onSubmit={(event) => void handleStartReport(event)}>
            <div className="report-card">
              <div className="report-card-head">
                <h2>Nguồn dữ liệu</h2>
                <span
                  className={`report-counter-pill${isOverLimit ? " is-over" : ""}`}
                  role="status"
                >
                  {totalSelectedSources} / {MAX_SOURCES}
                </span>
              </div>
              <div className="search-segmented report-mode-switch" role="radiogroup" aria-label="Chế độ nguồn tổng hợp">
                {(
                  [
                    ["combined", "Kết hợp"],
                    ["system", "Kho hệ thống"],
                    ["personal", "Tệp máy tính"],
                  ] as const
                ).map(([value, label]) => (
                  <label
                    className={`search-kind-option${sourceMode === value ? " active" : ""}`}
                    key={value}
                  >
                    <input
                      checked={sourceMode === value}
                      name="report-source-mode"
                      onChange={() => setSourceMode(value)}
                      type="radio"
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="report-card">
              <h2>Yêu cầu tổng hợp</h2>
              <label className="field-label">
                Nội dung cần tổng hợp
                <textarea
                  maxLength={1500}
                  onChange={(event) => setPrompt(event.target.value)}
                  placeholder="Nhập yêu cầu…"
                  rows={3}
                  value={prompt}
                />
              </label>
              <div className="report-field-block">
                <span className="report-sub-label">Chế độ xử lý</span>
                <div
                  className="search-segmented report-mode-switch report-mode-switch-2"
                  role="radiogroup"
                  aria-label="Chế độ xử lý báo cáo"
                >
                  <label className={`search-kind-option${useAi ? " active" : ""}`}>
                    <input
                      checked={useAi}
                      name="report-ai-mode"
                      onChange={() => setUseAi(true)}
                      type="radio"
                    />
                    <Sparkles aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.8} />
                    <span>AI cục bộ</span>
                  </label>
                  <label className={`search-kind-option${!useAi ? " active" : ""}`}>
                    <input
                      checked={!useAi}
                      name="report-ai-mode"
                      onChange={() => setUseAi(false)}
                      type="radio"
                    />
                    <Zap aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.8} />
                    <span>Trích xuất nhanh</span>
                  </label>
                </div>
              </div>
              {useAi && (
                <label className="checkbox-inline">
                  <input
                    checked={includeProposals}
                    onChange={(event) => setIncludeProposals(event.target.checked)}
                    type="checkbox"
                  />
                  <span>Đề xuất phương án (AI tham khảo)</span>
                </label>
              )}
            </div>

            {sourceMode !== "personal" && (
              <div className="report-card">
                <div className="report-card-head">
                  <h2>Kho hệ thống</h2>
                  <button
                    className="secondary-button"
                    disabled={discoverBusy || !accessToken || (prompt.trim().length < 2 && !hasDiscoverFilter)}
                    onClick={() => void handleDiscover()}
                    type="button"
                  >
                    <FolderSearch aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                    {discoverBusy ? "Đang tìm…" : "Tìm nguồn phù hợp"}
                  </button>
                </div>

                {categories.length > 0 && (
                  <div className="report-field-block">
                    <span className="report-sub-label">Danh mục</span>
                    <GroupedCategoryPicker
                      categories={categories}
                      collapseLabel="Thu gọn"
                      collapsible
                      compact
                      defaultCollapsed={categories.length > 10 && selectedCategoryIds.length === 0}
                      maxHeight={210}
                      onChange={setSelectedCategoryIds}
                      selectedIds={selectedCategoryIds}
                      showDocCounts
                    />
                  </div>
                )}
                {categoriesLoaded && categories.length === 0 && (
                  <p className="evidence-meta zero-category-hint" role="status">
                    Chưa được gán danh mục kho.
                  </p>
                )}

                <div className="report-filter-grid">
                  <label className="field-label">
                    Loại văn bản
                    <select
                      onChange={(event) => setDocType(event.target.value)}
                      value={docType}
                    >
                      <option value="">Tất cả loại văn bản</option>
                      {DOC_TYPE_GROUPS.map((group) => (
                        <optgroup key={group.key} label={group.label}>
                          {group.options.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                  </label>
                  <label className="field-label">
                    Hiệu lực tại ngày
                    <input
                      onChange={(event) => setAsOfDate(event.target.value)}
                      type="date"
                      value={asOfDate}
                    />
                  </label>
                  <label className="field-label">
                    Ban hành từ ngày
                    <input
                      onChange={(event) => setPublicationFrom(event.target.value)}
                      type="date"
                      value={publicationFrom}
                    />
                  </label>
                  <label className="field-label">
                    Ban hành đến ngày
                    <input
                      onChange={(event) => setPublicationTo(event.target.value)}
                      type="date"
                      value={publicationTo}
                    />
                  </label>
                </div>

                <label className="checkbox-inline">
                  <input
                    checked={includeExpired}
                    onChange={(event) => setIncludeExpired(event.target.checked)}
                    type="checkbox"
                  />
                  <span>Bao gồm văn bản đã hết hiệu lực</span>
                </label>

                {discoverInfo && <p className="evidence-meta">{discoverInfo}</p>}

                {discoveredDocs.length > 0 && (
                  <div className="report-source-list" role="list" aria-label="Văn bản kho tìm được">
                    <div className="report-source-list-actions">
                      <button
                        className="cat-picker-link-btn"
                        onClick={() =>
                          setSelectedDocIds(
                            discoveredDocs
                              .slice(0, Math.max(0, MAX_SOURCES - effectiveTempIds.length))
                              .map((d) => d.document_id),
                          )
                        }
                        type="button"
                      >
                        {discoveredDocs.length > MAX_SOURCES - effectiveTempIds.length
                          ? "Chọn " + (MAX_SOURCES - effectiveTempIds.length) + " văn bản đầu"
                          : "Chọn tất cả (" + discoveredDocs.length + ")"}
                      </button>
                      <button
                        className="cat-picker-link-btn"
                        onClick={() => setSelectedDocIds([])}
                        type="button"
                      >
                        Bỏ chọn
                      </button>
                    </div>
                    {discoveredDocs.map((doc) => {
                      const checked = selectedDocIds.includes(doc.document_id);
                      return (
                        <label
                          className={`report-source-item${checked ? " is-selected" : ""}`}
                          key={doc.document_id}
                        >
                          <input
                            checked={checked}
                            onChange={() => toggleDocId(doc.document_id)}
                            type="checkbox"
                          />
                          <div className="report-source-meta">
                            {doc.document_number ? (
                              <>
                                <strong>{doc.doc_type_label} {doc.document_number}</strong>
                                <span>{doc.title}</span>
                              </>
                            ) : <strong>{doc.title}</strong>}
                            <small>
                              {[
                                !doc.document_number ? doc.doc_type_label : null,
                                doc.issuing_body,
                                doc.publication_date,
                                doc.matched_clauses > 0 ? `${doc.matched_clauses} mục khớp` : null,
                              ]
                                .filter(Boolean)
                                .join(" · ")}
                            </small>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {sourceMode !== "system" && (
              <div className="report-card">
                <div className="report-card-head">
                  <h2>Tệp máy tính</h2>
                  {tempFiles.length > 0 ? (
                    <button
                      className="cat-picker-link-btn"
                      onClick={() => void handleClearTempFiles()}
                      type="button"
                    >
                      Xóa tất cả ({tempFiles.length})
                    </button>
                  ) : (
                    <span className="report-origin-badge is-temp">Lưu tạm phiên</span>
                  )}
                </div>
                <div className="report-upload-row">
                  <input
                    accept={ACCEPTED_TEMP_FILES}
                    aria-label="Chọn tệp cá nhân để tổng hợp"
                    className="sr-only"
                    multiple
                    onChange={(event) => void handleUploadFiles(event.target.files)}
                    ref={fileInputRef}
                    type="file"
                  />
                  <button
                    className="secondary-button"
                    disabled={uploadBusy || !accessToken || tempFiles.length >= MAX_SOURCES}
                    onClick={() => fileInputRef.current?.click()}
                    type="button"
                  >
                    <Upload aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                    {uploadBusy ? "Đang đọc tệp…" : "Chọn tệp (PDF, Word, Excel, CSV, TXT)"}
                  </button>
                </div>

                {tempFiles.length > 0 && (
                  <div className="report-source-list" role="list" aria-label="Tệp cá nhân tạm">
                    {tempFiles.map((file) => {
                      const checked = selectedTempIds.includes(file.file_id);
                      return (
                        <div
                          className={`report-source-item report-temp-item${checked ? " is-selected" : ""}`}
                          key={file.file_id}
                          role="listitem"
                        >
                          <label className="report-temp-check">
                            <input
                              checked={checked}
                              onChange={() => toggleTempId(file.file_id)}
                              type="checkbox"
                            />
                            <div className="report-source-meta">
                              <strong>
                                <span className="report-format-tag">
                                  {file.file_format.toUpperCase()}
                                </span>{" "}
                                {file.filename}
                              </strong>
                              <small>
                                {formatFileSize(file.size_bytes)} · {file.section_count} mục
                                {file.table_count > 0 ? ` · ${file.table_count} bảng số liệu` : ""}
                              </small>
                              {file.warnings.map((warn) => (
                                <small className="report-item-warning" key={warn}>
                                  <AlertTriangle aria-hidden="true" className="ui-icon" size={12} strokeWidth={1.85} />{" "}
                                  {warn}
                                </small>
                              ))}
                            </div>
                          </label>
                          <button
                            aria-label={`Xóa tệp tạm ${file.filename}`}
                            className="icon-ghost-btn"
                            onClick={() => void handleRemoveTempFile(file.file_id)}
                            title="Xóa tệp tạm này"
                            type="button"
                          >
                            <Trash2 aria-hidden="true" size={14} strokeWidth={1.75} />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {error && (
              <p className="status-pill status-danger" role="alert">
                {error}
              </p>
            )}

          </form>
          <div className="report-submit-bar">
            {preRunEtaText && totalSelectedSources > 0 && !isOverLimit && (
              <div className="report-estimate-line" role="status">
                <Clock aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.8} />
                <span>
                  Dự kiến khoảng <strong>{preRunEtaText}</strong>
                  {runEstimate?.use_ai && runEstimate.ai_available
                    ? " (AI)"
                    : " (trích xuất nhanh)"}
                </span>
                {runEstimate?.suggest_fast_mode && useAi && (
                  <button
                    className="link-button"
                    onClick={() => setUseAi(false)}
                    type="button"
                  >
                    Chuyển trích xuất nhanh
                  </button>
                )}
              </div>
            )}
            <button
              className="primary-button report-submit-btn"
              form="report-request"
              disabled={
                startingRun ||
                isRunning ||
                !accessToken ||
                prompt.trim().length < 3 ||
                hasUnreadableFile ||
                totalSelectedSources === 0 ||
                isOverLimit
              }
              type="submit"
            >
              <Sparkles aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              {startingRun
                ? "Đang khởi tạo…"
                : `Bắt đầu tổng hợp (${totalSelectedSources} tài liệu)`}
            </button>
          </div>
        </aside>

        <section aria-label="Kết quả báo cáo tổng hợp" className="report-right-pane">
          {visibleHistoryRuns.length > 0 && (
            <div className="report-history-bar" aria-label="Các lượt tổng hợp trong phiên">
              <div className="report-history-chips">
                {visibleHistoryRuns.map((item) => {
                  const isCurrent = activeRun?.run_id === item.run_id;
                  return (
                    <div
                      className={`report-history-chip${isCurrent ? " active" : ""}`}
                      key={item.run_id}
                    >
                      <button
                        className="report-history-select"
                        onClick={() => void handleSelectRun(item.run_id)}
                        title={item.prompt}
                        type="button"
                      >
                        {item.prompt.length > 36 ? `${item.prompt.slice(0, 35)}…` : item.prompt}
                        {" "}({item.source_count})
                      </button>
                      <button
                        aria-label={`Xóa lượt báo cáo ${item.prompt}`}
                        className="report-history-del"
                        onClick={() => void handleDeleteRun(item.run_id)}
                        type="button"
                      >
                        <X aria-hidden="true" className="ui-icon" size={12} strokeWidth={2} />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {!activeRun && (
            <div className="report-empty-state">
              <FileSpreadsheet aria-hidden="true" size={36} strokeWidth={1.5} />
              <h2>Kết quả tổng hợp</h2>
              <div className="source-overview">
                <div><strong>{effectiveDocIds.length}</strong>Văn bản trong kho</div>
                <div><strong>{effectiveTempIds.length}</strong>Tệp tạm đã chọn</div>
              </div>
            </div>
          )}

          {activeRun && (activeRun.status === "queued" || activeRun.status === "running") && (
            <div className="report-progress-card" role="status">
              <div className="report-progress-head">
                <div className="report-progress-title">
                  <Loader2 aria-hidden="true" className="ui-icon spin" size={18} />
                  <strong>{activeRun.current_step}</strong>
                </div>
                <button
                  className="secondary-button"
                  onClick={() => void handleCancelRun()}
                  type="button"
                >
                  <Square aria-hidden="true" className="ui-icon" size={13} strokeWidth={2} />
                  Dừng
                </button>
              </div>
              <div className="report-progress-meta">
                <span>
                  Đã chạy <strong>{formatClock(liveElapsedSeconds)}</strong>
                </span>
                <span>·</span>
                <span>
                  {liveOverrun
                    ? "Đang xử lý lâu hơn dự kiến…"
                    : liveEtaText
                      ? `Còn khoảng ${liveEtaText}`
                      : "Đang ước lượng thời gian…"}
                </span>
                <span className="report-progress-pct">{progressPct}%</span>
              </div>
              <div className="report-progress-track">
                <div className="report-progress-fill" style={{ width: `${progressPct}%` }} />
              </div>
            </div>
          )}

          {activeRun && activeRun.status === "cancelled" && (
            <div className="status-pill status-warning" role="status">
              {activeRun.current_step || "Lượt tổng hợp đã được dừng."}
            </div>
          )}

          {activeRun && activeRun.status === "failed" && (
            <div className="status-pill status-danger" role="alert">
              {activeRun.error_message || "Không thể hoàn tất tổng hợp báo cáo."}
            </div>
          )}

          {report && (
            <article className="report-document">
              <header className="report-doc-header">
                <div className="report-doc-title-wrap">
                  <h1>{report.title}</h1>
                  <p className="evidence-meta">{report.scope_summary}</p>
                  <div className="report-doc-badges">
                    {report.verification_summary.total === 0 ? (
                      <span className="status-pill status-info">
                        Chưa có kết luận để kiểm chứng
                      </span>
                    ) : <span
                      className={`status-pill ${
                        report.verification_summary.needs_review === 0 && report.ai_used
                          ? "status-success"
                          : "status-info"
                      }`}
                      title="Kiểm tra tự động xem số liệu/ý trích dẫn có xuất hiện trong ngữ cảnh tài liệu nguồn hay không"
                    >
                      <CheckCircle2 aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.85} />
                      Khớp nội dung nguồn {report.verification_summary.checked}/
                      {report.verification_summary.total} ý
                    </span>}
                    {report.verification_summary.needs_review > 0 && (
                      <span className="status-pill status-warning">
                        <AlertTriangle aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.85} />
                        {report.verification_summary.needs_review} ý cần kiểm tra lại
                      </span>
                    )}
                    <span className="report-origin-badge">
                      {report.ai_stats
                        ? report.ai_stats.map_total === 0 && report.ai_stats.reduce_succeeded
                          ? "AI tổng hợp từ số liệu trích xuất trực tiếp"
                          : report.ai_stats.map_succeeded === report.ai_stats.map_total &&
                          report.ai_stats.reduce_succeeded
                          ? "Tổng hợp bằng AI cục bộ"
                          : report.ai_stats.map_succeeded > 0 || report.ai_stats.reduce_succeeded
                            ? `AI một phần (${report.ai_stats.map_succeeded}/${report.ai_stats.map_total}) + trích xuất xác định`
                            : "Trích xuất xác định"
                        : report.ai_used
                          ? "Tổng hợp bằng AI cục bộ"
                          : "Trích xuất xác định"}
                    </span>
                  </div>
                </div>
                <button
                  className="primary-button"
                  onClick={() => void handleCopyReport()}
                  type="button"
                >
                  {copied ? (
                    <>
                      <Check aria-hidden="true" className="ui-icon" size={15} strokeWidth={2} />
                      Đã sao chép
                    </>
                  ) : (
                    <>
                      <ClipboardCopy aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                      Sao chép báo cáo
                    </>
                  )}
                </button>
              </header>

              {report.model_notice && (
                <p className="status-pill status-warning" role="status">
                  {report.model_notice}
                </p>
              )}

              {report.direct_answer && report.direct_answer.headline && (
                <section className="report-section report-direct-answer" aria-label="Trả lời nhanh">
                  <div className="report-direct-answer-head">
                    <h3>Trả lời nhanh</h3>
                    {report.direct_answer.mode === "computed" && (
                      <span className="status-pill status-info">Tính tự động từ nguồn</span>
                    )}
                  </div>
                  <p className="report-direct-headline">
                    <FormattedClaimText text={report.direct_answer.headline} />
                  </p>
                  {report.direct_answer.calculations.length > 0 && (
                    <div className="report-calc-list">
                      {report.direct_answer.calculations.map((calc, cIdx) => (
                        <div className="report-calc-row" key={`${calc.operation}-${cIdx}`}>
                          <code>{calc.formula}</code>
                        </div>
                      ))}
                    </div>
                  )}
                  {report.direct_answer.bullets.length > 0 && (
                    <ul className="report-direct-bullets">
                      {report.direct_answer.bullets.map((line, bIdx) => (
                        <li key={bIdx}>
                          <FormattedClaimText text={line} />
                        </li>
                      ))}
                    </ul>
                  )}
                  {report.direct_answer.citations.length > 0 && (
                    <div className="report-item-cites">
                      {report.direct_answer.citations.map((cite, cIdx) => (
                        <button
                          className="report-cite-chip"
                          key={`${cite.source_id}-${cIdx}`}
                          onClick={() => setActiveCitation(cite)}
                          type="button"
                        >
                          {cite.source_label}
                          {cite.location ? ` · ${cite.location}` : ""}
                        </button>
                      ))}
                    </div>
                  )}
                </section>
              )}

              <section className="report-section">
                <h3>I. Khái quát chung</h3>
                <div className="report-overview-text">
                  {report.overview.split("\n").filter(Boolean).map((para, pIdx) => (
                    <p key={pIdx}>
                      <FormattedClaimText text={para.replace(/^-\s+/, "")} />
                    </p>
                  ))}
                </div>
              </section>

              {report.metrics_table &&
                report.metrics_table.columns.length > 0 &&
                report.metrics_table.rows.length > 0 && (
                  <section className="report-section">
                    <h3>II. {report.metrics_table.title.replace(/^\d+[.)]\s+/, "")}</h3>
                    <div className="report-table-wrap">
                      <table className="report-metrics-table">
                        <thead>
                          <tr>
                            {report.metrics_table.columns.map((col, idx) => (
                              <th key={`${col}-${idx}`}>{col}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {report.metrics_table.rows.map((row, rIdx) => (
                            <tr key={rIdx}>
                              {row.map((cell, cIdx) => (
                                <MetricCell key={cIdx} text={cell} />
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                )}

              {report.sections.map((sec) => {
                const isExpanded = Boolean(expandedSections[sec.key]);
                const hasMore = sec.items.length > DEFAULT_VISIBLE_ITEMS;
                const shownItems =
                  hasMore && !isExpanded ? sec.items.slice(0, DEFAULT_VISIBLE_ITEMS) : sec.items;
                return (
                  <section className="report-section" key={sec.key}>
                    <div className="report-section-head">
                      <h3>
                        {sec.title}
                        {sec.items.length > 0 && (
                          <span className="report-section-count"> ({sec.items.length})</span>
                        )}
                      </h3>
                      {hasMore && (
                        <button
                          className="cat-picker-link-btn"
                          onClick={() =>
                            setExpandedSections((prev) => ({
                              ...prev,
                              [sec.key]: !prev[sec.key],
                            }))
                          }
                          type="button"
                        >
                          {isExpanded
                            ? "Thu gọn"
                            : `Xem thêm ${sec.items.length - DEFAULT_VISIBLE_ITEMS} mục`}
                        </button>
                      )}
                    </div>
                    <ul className="report-items-list">
                      {shownItems.map((item, idx) => (
                        <li className="report-point-item" key={`${sec.key}-${idx}`}>
                          <div className="report-point-body">
                            {item.unit && item.unit !== item.citations[0]?.source_label && (
                              <span className="report-unit-tag">{item.unit}</span>
                            )}
                            <FormattedClaimText label={item.label ?? undefined} text={item.text} />
                          </div>
                          <div className="report-point-footer">
                            {item.citations.map((cite, cIdx) => (
                              <button
                                className="report-cite-pill"
                                key={`${cite.source_id}-${cIdx}`}
                                onClick={() => setActiveCitation(cite)}
                                type="button"
                              >
                                <FileText aria-hidden="true" size={12} strokeWidth={1.75} />
                                {cite.source_label} · {cite.location}
                              </button>
                            ))}
                            {item.verification === "needs_review" && item.check_note && (
                              <span className="report-check-warn">{item.check_note}</span>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </section>
                );
              })}

              {activeCitation && (
                <aside ref={citationPanel} tabIndex={-1} className="report-citation-drawer" aria-label="Đối chiếu đoạn trích nguồn">
                  <div className="report-card-head">
                    <strong>
                      Đối chiếu nguồn: {activeCitation.source_label} ({activeCitation.location})
                    </strong>
                    <button
                      className="cat-picker-link-btn"
                      onClick={() => setActiveCitation(null)}
                      type="button"
                    >
                      Đóng
                    </button>
                  </div>
                  <p className="report-citation-quote">“{activeCitation.quote_snippet}”</p>
                  {activeCitation.origin === "system" && activeCitation.viewer_url && (
                    <OpenOriginalButton
                      accessToken={accessToken}
                      url={activeCitation.viewer_url.replace(/\/pdf(?=\?|$)/, "/original")}
                      sourceFormat={activeCitation.source_format || "pdf"}
                      page={activeCitation.page}
                      label={!activeCitation.source_format || activeCitation.source_format === "pdf" ? "Mở PDF gốc" : "Tải tệp gốc"}
                    />
                  )}
                </aside>
              )}

              {report.proposals.length > 0 && (
                <section
                  aria-label="Đề xuất phương án giải quyết tham khảo"
                  className="report-proposals-box"
                >
                  <div className="report-proposals-head">
                    <Lightbulb aria-hidden="true" size={18} strokeWidth={1.8} />
                    <h3>Đề xuất phương án giải quyết (AI tham khảo)</h3>
                  </div>
                  <p className="report-proposals-disclaimer" role="note">
                    {report.proposals_notice}
                  </p>
                  <ol className="report-proposals-list">
                    {report.proposals.map((prop, idx) => (
                      <li className="report-proposal-item" key={idx}>
                        <div className="report-proposal-title-row">
                          <strong>{prop.title}</strong>
                          <span className="report-proposal-tag">Ưu tiên: {prop.priority}</span>
                          <span className="report-proposal-tag">{prop.horizon}</span>
                        </div>
                        {prop.target_difficulty && (
                          <p className="report-proposal-target">
                            Nhắm tới khó khăn: {prop.target_difficulty}
                          </p>
                        )}
                        <p className="report-proposal-action">{prop.action}</p>
                      </li>
                    ))}
                  </ol>
                </section>
              )}

              <section className="report-section">
                <h3>Tài liệu nguồn đã sử dụng ({report.sources.length})</h3>
                <div className="report-sources-grid">
                  {report.sources.map((src) => (
                    <div className="report-used-source-card" key={src.source_id}>
                      <div className="report-used-source-top">
                        <span
                          className={`report-origin-badge${
                            src.origin === "personal_temp" ? " is-temp" : " is-system"
                          }`}
                        >
                          {src.origin === "personal_temp" ? "Tệp cá nhân tạm" : "Kho hệ thống"}
                        </span>
                        <small>
                          {src.chunks_used} mục/bảng đã đọc
                          {src.relevance === "background" ? " · Tham khảo thêm" : ""}
                        </small>
                      </div>
                      <strong>{src.label}</strong>
                      {src.title !== src.label && <p className="evidence-meta">{src.title}</p>}
                    </div>
                  ))}
                </div>
              </section>
            </article>
          )}
        </section>
      </div>
    </div>
  );
}
