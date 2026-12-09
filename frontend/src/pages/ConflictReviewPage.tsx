import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronUp, Eye, Scale, Search, Trash2, X, XCircle } from "lucide-react";

import {
  ApiRequestError,
  browseDocuments,
  cancelConflictScan,
  cleanupConflictScans,
  createConflictScan,
  deleteConflictScan,
  getConflictScan,
  listAuthorizedCategories,
  listConflictScans,
  runComprehensiveSearch,
} from "../api/client";
import { DOC_TYPE_GROUPS, groupCategories } from "../components/categoryGroups";
import { getDocTypeIcon, getGroupIcon } from "../components/categoryIcons";
import { ConflictFindingCard } from "../components/ConflictFindingCard";
import { DocumentBrowser, type SelectedBrowserDoc } from "../components/DocumentBrowser";
import { DOC_TYPE_LABELS, formatVnDate } from "../components/documentDisplay";
import type {
  AuthorizedCategory,
  ConflictFindingType,
  ConflictScanDetailResponse,
  ConflictScanRunView,
  CreateConflictScanRequest,
} from "../types";
import {
  CONFLICT_FINDING_TYPE_LABELS,
  CONFLICT_RUN_STATUS_LABELS,
  CONTENT_TAXONOMY_LABELS,
} from "../types";

export interface ConflictReviewPageProps {
  accessToken?: string;
  onOpenCompare?: (leftDocumentId: string, rightDocumentId: string) => void;
}

interface PickedScopeDocument {
  id: string;
  title: string;
  document_number: string | null;
  doc_type: string;
}

type ScopeMode = "documents" | "topic" | "category";
type FindingTypeFilter = "all" | ConflictFindingType;

const MAX_PICKED_DOCUMENTS = 20;
const MIN_PICKED_DOCUMENTS = 2;
const POLL_INTERVAL_MS = 2000;

const DOC_TYPE_LABEL_SET = new Set(
  Object.values(DOC_TYPE_LABELS).map((label) => label.trim().toLowerCase()),
);

const FINDING_FILTER_OPTIONS: Array<{ value: FindingTypeFilter; label: string }> = [
  { value: "all", label: "Tất cả" },
  { value: "contradiction", label: CONFLICT_FINDING_TYPE_LABELS.contradiction },
  { value: "overlap", label: CONFLICT_FINDING_TYPE_LABELS.overlap },
  { value: "exception_refinement", label: CONFLICT_FINDING_TYPE_LABELS.exception_refinement },
  { value: "superseded_already", label: CONFLICT_FINDING_TYPE_LABELS.superseded_already },
];

function generateRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  const suffix = Math.random().toString(16).slice(2, 10);
  return `scan-${Date.now()}-${suffix}`;
}

function errorMessage(caught: unknown, fallback: string): string {
  return caught instanceof Error ? caught.message : fallback;
}

function isAbortError(caught: unknown): boolean {
  return caught instanceof DOMException
    ? caught.name === "AbortError"
    : caught instanceof Error && caught.name === "AbortError";
}

function isActiveScanStatus(status: ConflictScanRunView["status"]): boolean {
  return status === "queued" || status === "running";
}

const DEFAULT_RECENT_VISIBLE = 5;

function formatScanTimestamp(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return null;
  const hh = String(parsed.getHours()).padStart(2, "0");
  const mm = String(parsed.getMinutes()).padStart(2, "0");
  const dd = String(parsed.getDate()).padStart(2, "0");
  const mo = String(parsed.getMonth() + 1).padStart(2, "0");
  const yyyy = parsed.getFullYear();
  return `${hh}:${mm} ${dd}/${mo}/${yyyy}`;
}

function resolveCategoryNames(
  scan: ConflictScanRunView,
  categories: AuthorizedCategory[],
): string[] {
  if (Array.isArray(scan.scope_category_names) && scan.scope_category_names.length > 0) {
    return scan.scope_category_names;
  }
  const ids = scan.scope_json?.category_ids ?? [];
  if (ids.length === 0) return [];
  const byId = new Map(categories.map((c) => [c.id, c.name]));
  return ids.map((id) => byId.get(id)).filter((name): name is string => Boolean(name));
}

function buildScanScopeHeadline(
  scan: ConflictScanRunView,
  categories: AuthorizedCategory[],
): string {
  const parts: string[] = [];
  const catNames = resolveCategoryNames(scan, categories);
  if (catNames.length > 0) {
    parts.push(`Danh mục: ${catNames.join(", ")}`);
  }
  const topic = scan.scope_json?.topic_query?.trim();
  if (topic) {
    parts.push(`Chủ đề: "${topic}"`);
  }
  const docLabels = scan.scope_document_labels ?? [];
  if (catNames.length === 0 && docLabels.length > 0) {
    const shown = docLabels.slice(0, 3).join(", ");
    const extra = Math.max(0, scan.scope_document_count - Math.min(3, docLabels.length));
    parts.push(extra > 0 ? `Văn bản: ${shown} (+${extra})` : `Văn bản: ${shown}`);
  }
  if (parts.length === 0) {
    parts.push(`Phạm vi ${scan.scope_document_count} văn bản`);
  }
  return parts.join(" · ");
}

export function ConflictReviewPage({
  accessToken,
  onOpenCompare,
}: ConflictReviewPageProps) {
  const [scopeMode, setScopeMode] = useState<ScopeMode>("documents");
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [browserCategoryPreset, setBrowserCategoryPreset] = useState("");
  const [pickedDocs, setPickedDocs] = useState<PickedScopeDocument[]>([]);

  const [topicQuery, setTopicQuery] = useState("");
  // L27: the optional focus topic of documents/category scopes is separate from the
  // topic-search box, so changing the scope does not silently drop it.
  const [focusTopic, setFocusTopic] = useState("");
  const [topicSearching, setTopicSearching] = useState(false);
  const [topicSearchError, setTopicSearchError] = useState<string>();

  const [categoryDocCount, setCategoryDocCount] = useState<number | null>(null);
  const [categoryCountLoading, setCategoryCountLoading] = useState(false);

  const [docTypes, setDocTypes] = useState<string[]>([]);
  const [taxonomyCodes, setTaxonomyCodes] = useState<string[]>([]);
  const [asOfDate, setAsOfDate] = useState("");
  const [includeExpired, setIncludeExpired] = useState(false);
  const [useAi, setUseAi] = useState(false);

  const [recentScans, setRecentScans] = useState<ConflictScanRunView[]>([]);
  const [recentExpanded, setRecentExpanded] = useState(false);
  const [recentCollapsed, setRecentCollapsed] = useState(false);
  const [deletingRunId, setDeletingRunId] = useState<string | null>(null);
  const [cleaningHistory, setCleaningHistory] = useState(false);
  const [historyNotice, setHistoryNotice] = useState<string>();
  const [activeScan, setActiveScan] = useState<ConflictScanDetailResponse>();
  const [findingFilter, setFindingFilter] = useState<FindingTypeFilter>("all");
  const [pollTick, setPollTick] = useState(0);

  const [submitting, setSubmitting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string>();

  const actionControllerRef = useRef<AbortController | null>(null);
  const pollControllerRef = useRef<AbortController | null>(null);
  const recentControllerRef = useRef<AbortController | null>(null);
  const topicAbortRef = useRef<AbortController | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const lifecycleEpochRef = useRef(0);
  const mountedRef = useRef(true);

  const abortAllInFlight = useCallback(() => {
    lifecycleEpochRef.current += 1;
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    actionControllerRef.current?.abort();
    actionControllerRef.current = null;
    pollControllerRef.current?.abort();
    pollControllerRef.current = null;
    recentControllerRef.current?.abort();
    recentControllerRef.current = null;
    topicAbortRef.current?.abort();
    topicAbortRef.current = null;
    if (mountedRef.current) {
      setSubmitting(false);
      setCancelling(false);
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortAllInFlight();
    };
  }, [abortAllInFlight]);

  const loadInitialData = useCallback(
    async (token: string, signal: AbortSignal) => {
      try {
        const [cats, scans] = await Promise.all([
          listAuthorizedCategories(token, { signal }),
          listConflictScans(token, { limit: 15, offset: 0, signal }),
        ]);
        if (signal.aborted) return;
        setCategories(cats);
        setSelectedCategoryId((prev) => prev || cats[0]?.id || "");
        setRecentScans(scans.items);
      } catch (caught) {
        if (signal.aborted || isAbortError(caught)) return;
        setError(errorMessage(caught, "Không thể tải danh mục và lịch sử rà soát."));
      }
    },
    [],
  );

  useEffect(() => {
    if (!accessToken) {
      abortAllInFlight();
      setCategories([]);
      setSelectedCategoryId("");
      setRecentScans([]);
      setActiveScan(undefined);
      setError(undefined);
      return;
    }
    const controller = new AbortController();
    void loadInitialData(accessToken, controller.signal);
    return () => {
      controller.abort();
    };
  }, [accessToken, abortAllInFlight, loadInitialData]);

  const refreshRecentScans = useCallback(async (token: string) => {
    recentControllerRef.current?.abort();
    const controller = new AbortController();
    recentControllerRef.current = controller;
    const epoch = lifecycleEpochRef.current;
    try {
      const list = await listConflictScans(token, {
        limit: 15,
        offset: 0,
        signal: controller.signal,
      });
      if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
      setRecentScans(list.items);
    } catch {
      // Keep current list on transient refresh failures or aborts.
    } finally {
      if (recentControllerRef.current === controller) {
        recentControllerRef.current = null;
      }
    }
  }, []);

  useEffect(() => {
    if (!accessToken || !activeScan || !isActiveScanStatus(activeScan.status)) {
      return undefined;
    }
    const runId = activeScan.run_id;
    const epoch = lifecycleEpochRef.current;
    const timer = window.setTimeout(() => {
      if (lifecycleEpochRef.current !== epoch) return;
      pollControllerRef.current?.abort();
      const controller = new AbortController();
      pollControllerRef.current = controller;
      void getConflictScan(accessToken, runId, { signal: controller.signal })
        .then((detail) => {
          if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
          setActiveScan(detail);
          if (isActiveScanStatus(detail.status)) {
            setPollTick((prev) => prev + 1);
          } else {
            void refreshRecentScans(accessToken);
          }
        })
        .catch((caught) => {
          if (controller.signal.aborted || isAbortError(caught) || lifecycleEpochRef.current !== epoch) {
            return;
          }
          setError(errorMessage(caught, "Không thể cập nhật tiến độ lượt quét; sẽ thử lại."));
          if (
            !(caught instanceof ApiRequestError && (caught.status === 401 || caught.status === 403 || caught.status === 404))
          ) {
            setPollTick((prev) => prev + 1);
          }
        });
    }, POLL_INTERVAL_MS);
    pollTimerRef.current = timer;

    return () => {
      window.clearTimeout(timer);
      if (pollTimerRef.current === timer) {
        pollTimerRef.current = null;
      }
      pollControllerRef.current?.abort();
      pollControllerRef.current = null;
    };
  }, [accessToken, activeScan, pollTick, refreshRecentScans]);

  const selectedCategory = categories.find((cat) => cat.id === selectedCategoryId);
  const categoryMatchesDocType = Boolean(
    selectedCategory && DOC_TYPE_LABEL_SET.has(selectedCategory.name.trim().toLowerCase()),
  );

  // Live document count preview for category mode so users see >20 warnings before submitting.
  useEffect(() => {
    if (!accessToken || scopeMode !== "category" || !selectedCategoryId) {
      setCategoryDocCount(null);
      setCategoryCountLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setCategoryCountLoading(true);
    void browseDocuments(accessToken, {
      category_id: [selectedCategoryId],
      doc_type: !categoryMatchesDocType && docTypes.length > 0 ? docTypes : undefined,
      limit: 1,
      offset: 0,
      signal: controller.signal,
    })
      .then((res) => {
        if (controller.signal.aborted) return;
        setCategoryDocCount(typeof res?.total === "number" ? res.total : null);
      })
      .catch(() => {
        if (!controller.signal.aborted) setCategoryDocCount(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setCategoryCountLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [accessToken, scopeMode, selectedCategoryId, docTypes, categoryMatchesDocType]);

  if (!accessToken) {
    return (
      <section className="conflict-page" aria-label="Rà soát mâu thuẫn">
        <header className="conflict-header">
          <h1>Rà soát mâu thuẫn văn bản</h1>
        </header>
        <p className="status-pill status-warning" role="status">
          Đăng nhập để rà soát mâu thuẫn văn bản trong phạm vi được phép.
        </p>
      </section>
    );
  }

function stripVietnameseDiacritics(input: string): string {
  return input
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .trim();
}

function focusTopicDocuments<
  T extends {
    title: string;
    display_title?: string | null;
    matched_clause_count?: number;
    clauses?: Array<{ heading?: string | null; match?: string }>;
  },
>(docs: T[], query: string): T[] {
  const foldedQuery = stripVietnameseDiacritics(query).replace(/\s+/g, " ");
  if (!foldedQuery || docs.length <= MIN_PICKED_DOCUMENTS) {
    return docs;
  }
  const focused = docs.filter((doc) => {
    const foldedTitle = stripVietnameseDiacritics(doc.display_title ?? doc.title ?? "");
    if (foldedTitle.includes(foldedQuery)) {
      return true;
    }
    const firstHeading = stripVietnameseDiacritics(doc.clauses?.[0]?.heading ?? "");
    if (firstHeading && firstHeading.includes(foldedQuery)) {
      return true;
    }
    return (doc.matched_clause_count ?? 0) >= 2;
  });
  return focused.length >= MIN_PICKED_DOCUMENTS ? focused : docs;
}

  async function handleSearchByTopic(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = topicQuery.trim();
    if (!accessToken || !trimmed) return;
    topicAbortRef.current?.abort();
    const controller = new AbortController();
    topicAbortRef.current = controller;
    setTopicSearching(true);
    setTopicSearchError(undefined);
    const searchDocuments = async (
      mode: "phrase" | "auto",
      channels: Array<"exact" | "semantic">,
      tiers: Array<"direct" | "related">,
    ) => {
      const response = await runComprehensiveSearch(accessToken, {
        q: trimmed,
        mode,
        channels,
        tier: tiers,
        display: includeExpired ? "all" : "default",
        include_expired: includeExpired,
        view: "documents",
        page_size: 12,
        clauses_per_document: 1,
      }, { signal: controller.signal });
      return response.documents ?? [];
    };
    try {
      let matched = focusTopicDocuments(
        await searchDocuments("phrase", ["exact"], ["direct"]),
        trimmed,
      );
      if (controller.signal.aborted) return;
      if (matched.length < MIN_PICKED_DOCUMENTS) {
        const directAuto = focusTopicDocuments(
          await searchDocuments("auto", ["exact", "semantic"], ["direct"]),
          trimmed,
        );
        if (controller.signal.aborted) return;
        if (directAuto.length > matched.length) {
          matched = directAuto;
        }
      }
      if (matched.length < MIN_PICKED_DOCUMENTS) {
        const widened = await searchDocuments("auto", ["exact", "semantic"], ["direct", "related"]);
        if (controller.signal.aborted) return;
        if (widened.length > matched.length) {
          matched = widened;
        }
      }
      const docs = matched.slice(0, MAX_PICKED_DOCUMENTS).map((doc) => ({
        id: doc.document_id,
        title: doc.display_title ?? doc.title,
        document_number: doc.document_number ?? null,
        doc_type: doc.doc_type,
      }));
      if (docs.length > 0) {
        setPickedDocs(docs);
      } else {
        const browsed = await browseDocuments(accessToken, {
          q: trimmed, limit: 12, offset: 0, signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        const fallbackDocs = Array.isArray(browsed?.items)
          ? browsed.items.slice(0, MAX_PICKED_DOCUMENTS).map((item) => ({
              id: item.id,
              title: item.title,
              document_number: item.document_number,
              doc_type: item.doc_type,
            }))
          : [];
        setPickedDocs(fallbackDocs);
        if (fallbackDocs.length === 0) {
          setTopicSearchError("Không tìm thấy văn bản phù hợp với chủ đề này.");
        }
      }
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught)) return;
      setTopicSearchError(errorMessage(caught, "Không tìm kiếm được văn bản theo chủ đề."));
    } finally {
      if (topicAbortRef.current === controller) setTopicSearching(false);
    }
  }

  function addPickedDocument(doc: SelectedBrowserDoc) {
    setError(undefined);
    setPickedDocs((prev) => {
      if (prev.some((item) => item.id === doc.id)) return prev;
      if (prev.length >= MAX_PICKED_DOCUMENTS) return prev;
      return [
        ...prev,
        {
          id: doc.id,
          title: doc.title,
          document_number: doc.document_number ?? null,
          doc_type: doc.doc_type,
        },
      ];
    });
  }

  function removePickedDocument(documentId: string) {
    setPickedDocs((prev) => prev.filter((item) => item.id !== documentId));
  }

  function toggleStringItem(list: string[], value: string): string[] {
    return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
  }

  const categoryOverLimit =
    scopeMode === "category" &&
    categoryDocCount !== null &&
    categoryDocCount > MAX_PICKED_DOCUMENTS;

  const canStartScan =
    !submitting &&
    (scopeMode === "category"
      ? Boolean(selectedCategoryId) && !categoryOverLimit
      : pickedDocs.length >= MIN_PICKED_DOCUMENTS && pickedDocs.length <= MAX_PICKED_DOCUMENTS);

  async function handleStartScan(event: React.FormEvent) {
    event.preventDefault();
    if (!accessToken || !canStartScan) return;
    abortAllInFlight();
    const epoch = lifecycleEpochRef.current;
    const controller = new AbortController();
    actionControllerRef.current = controller;
    setSubmitting(true);
    setError(undefined);

    const cleanedTopic = topicQuery.trim();
    const effectiveDocTypes =
      scopeMode === "category" && !categoryMatchesDocType ? docTypes : [];
    const payload: CreateConflictScanRequest = {
      request_id: generateRequestId(),
      ...(scopeMode === "category"
        ? { category_id: selectedCategoryId }
        : { document_ids: pickedDocs.map((item) => item.id) }),
      ...(effectiveDocTypes.length > 0 ? { doc_types: effectiveDocTypes } : {}),
      ...(taxonomyCodes.length > 0 ? { taxonomy_codes: taxonomyCodes } : {}),
      ...(asOfDate ? { as_of_date: asOfDate } : {}),
      ...(scopeMode === "topic"
        ? (cleanedTopic ? { topic_query: cleanedTopic } : {})
        : (focusTopic.trim() ? { topic_query: focusTopic.trim() } : {})),
      include_expired: includeExpired,
      use_ai: useAi,
    };

    try {
      const created = await createConflictScan(accessToken, payload, {
        signal: controller.signal,
      });
      if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
      const detail = await getConflictScan(accessToken, created.run_id, {
        signal: controller.signal,
      });
      if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
      setActiveScan(detail);
      setFindingFilter("all");
      if (isActiveScanStatus(detail.status)) {
        setPollTick((prev) => prev + 1);
      }
      void refreshRecentScans(accessToken);
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught) || lifecycleEpochRef.current !== epoch) {
        return;
      }
      setError(errorMessage(caught, "Không thể khởi tạo lượt quét mâu thuẫn."));
    } finally {
      if (actionControllerRef.current === controller) {
        actionControllerRef.current = null;
      }
      if (lifecycleEpochRef.current === epoch) {
        setSubmitting(false);
      }
    }
  }

  async function handleSelectScan(runId: string) {
    if (!accessToken) return;
    abortAllInFlight();
    const epoch = lifecycleEpochRef.current;
    const controller = new AbortController();
    actionControllerRef.current = controller;
    setError(undefined);
    try {
      const detail = await getConflictScan(accessToken, runId, { signal: controller.signal });
      if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
      setActiveScan(detail);
      setFindingFilter("all");
      if (isActiveScanStatus(detail.status)) {
        setPollTick((prev) => prev + 1);
      }
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught) || lifecycleEpochRef.current !== epoch) {
        return;
      }
      setError(errorMessage(caught, "Không thể tải chi tiết lượt quét."));
    } finally {
      if (actionControllerRef.current === controller) {
        actionControllerRef.current = null;
      }
    }
  }

  async function handleCancelScan() {
    if (!accessToken || !activeScan || cancelling) return;
    const runId = activeScan.run_id;
    abortAllInFlight();
    const epoch = lifecycleEpochRef.current;
    const controller = new AbortController();
    actionControllerRef.current = controller;
    setCancelling(true);
    setError(undefined);
    try {
      const updatedRun = await cancelConflictScan(accessToken, runId, {
        signal: controller.signal,
      });
      if (controller.signal.aborted || lifecycleEpochRef.current !== epoch) return;
      setActiveScan((prev) =>
        prev && prev.run_id === updatedRun.run_id
          ? { ...prev, ...updatedRun }
          : {
              ...updatedRun,
              findings: [],
              total_findings: 0,
              hidden_due_to_acl: 0,
              disclaimer: "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng.",
            },
      );
      void refreshRecentScans(accessToken);
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught) || lifecycleEpochRef.current !== epoch) {
        return;
      }
      setError(errorMessage(caught, "Không thể hủy lượt quét."));
    } finally {
      if (actionControllerRef.current === controller) {
        actionControllerRef.current = null;
      }
      if (lifecycleEpochRef.current === epoch) {
        setCancelling(false);
      }
    }
  }

  async function handleDeleteScan(scan: ConflictScanRunView) {
    if (!accessToken || deletingRunId || isActiveScanStatus(scan.status)) return;
    setDeletingRunId(scan.run_id);
    setError(undefined);
    setHistoryNotice(undefined);
    try {
      await deleteConflictScan(accessToken, scan.run_id);
      setRecentScans((prev) => prev.filter((item) => item.run_id !== scan.run_id));
      if (activeScan?.run_id === scan.run_id) {
        setActiveScan(undefined);
      }
      setHistoryNotice("Đã xóa lượt rà soát khỏi lịch sử.");
    } catch (caught) {
      setError(errorMessage(caught, "Không thể xóa lượt rà soát này."));
    } finally {
      setDeletingRunId(null);
    }
  }

  async function handleCleanupHistory(includeCompleted: boolean) {
    if (!accessToken || cleaningHistory) return;
    if (
      includeCompleted &&
      typeof window !== "undefined" &&
      typeof window.confirm === "function" &&
      !window.confirm(
        "Xóa toàn bộ các lượt rà soát đã kết thúc trong lịch sử của bạn? (Các lượt đã gắn đề xuất sửa đổi sẽ được giữ lại.)",
      )
    ) {
      return;
    }
    setCleaningHistory(true);
    setError(undefined);
    setHistoryNotice(undefined);
    try {
      const result = await cleanupConflictScans(accessToken, {
        include_completed: includeCompleted,
      });
      await refreshRecentScans(accessToken);
      if (
        activeScan &&
        !isActiveScanStatus(activeScan.status) &&
        (includeCompleted ||
          activeScan.status === "cancelled" ||
          activeScan.status === "failed" ||
          activeScan.status === "expired")
      ) {
        setActiveScan(undefined);
      }
      if (result.deleted_count === 0 && result.skipped_linked_count === 0) {
        setHistoryNotice("Không có lượt rà soát nào cần dọn dẹp.");
      } else if (result.skipped_linked_count > 0) {
        setHistoryNotice(
          `Đã xóa ${result.deleted_count} lượt quét (giữ lại ${result.skipped_linked_count} lượt có liên kết đề xuất sửa đổi).`,
        );
      } else {
        setHistoryNotice(`Đã dọn sạch ${result.deleted_count} lượt quét khỏi lịch sử.`);
      }
    } catch (caught) {
      setError(errorMessage(caught, "Không thể dọn lịch sử lượt quét."));
    } finally {
      setCleaningHistory(false);
    }
  }

  const visibleFindings = activeScan
    ? activeScan.findings.filter(
        (item) => findingFilter === "all" || item.finding_type === findingFilter,
      )
    : [];
  const inactiveScanCount = recentScans.filter(
    (s) => s.status === "cancelled" || s.status === "failed" || s.status === "expired",
  ).length;
  const deletableScanCount = recentScans.filter((s) => !isActiveScanStatus(s.status)).length;
  const displayedRecentScans = recentExpanded
    ? recentScans
    : recentScans.slice(0, DEFAULT_RECENT_VISIBLE);
  const activeCategoryNames = activeScan ? resolveCategoryNames(activeScan, categories) : [];
  const activeDocLabels = activeScan?.scope_document_labels ?? [];
  const activeTopicQuery = activeScan?.scope_json?.topic_query?.trim() || "";
  const activeDocTypes = activeScan?.scope_json?.doc_types ?? [];
  const activeTaxonomies = activeScan?.scope_json?.taxonomy_codes ?? [];

  return (
    <div className="conflict-page">
      <header className="conflict-header">
        <h1>Rà soát mâu thuẫn văn bản</h1>
      </header>

      <section className="admin-card conflict-form-card" aria-label="Khởi tạo lượt quét mâu thuẫn">
        <h2>Thiết lập phạm vi rà soát</h2>

        <fieldset className="conflict-scope-switch">
          <legend>Chế độ phạm vi</legend>
          <label className="compare-mode-option">
            <input
              checked={scopeMode === "documents"}
              name="conflict-scope-mode"
              onChange={() => { setScopeMode("documents"); setTopicQuery(""); }}
              type="radio"
            />
            <span>Chọn trực tiếp 2–20 văn bản</span>
          </label>
          <label className="compare-mode-option">
            <input
              checked={scopeMode === "topic"}
              name="conflict-scope-mode"
              onChange={() => setScopeMode("topic")}
              type="radio"
            />
            <span>Tìm nhanh theo chủ đề</span>
          </label>
          <label className="compare-mode-option">
            <input
              checked={scopeMode === "category"}
              name="conflict-scope-mode"
              onChange={() => { setScopeMode("category"); setTopicQuery(""); }}
              type="radio"
            />
            <span>Quét theo 1 danh mục</span>
          </label>
        </fieldset>

        {scopeMode === "documents" && (
          <div className="conflict-doc-picker">
            <DocumentBrowser
              accessToken={accessToken}
              categories={categories}
              docTypeLabel="Loại văn bản tìm kiếm"
              hideIncludeExpiredToggle
              includeExpired={includeExpired}
              initialCategoryId={browserCategoryPreset}
              maxSelection={MAX_PICKED_DOCUMENTS}
              mode="multi"
              onIncludeExpiredChange={setIncludeExpired}
              onSelect={addPickedDocument}
              placeholder="Số hiệu, tiêu đề hoặc từ khóa (ví dụ: 10/2024/NĐ-CP, trục xuất)"
              relatedSourceId={pickedDocs[0]?.id}
              relatedSourceLabel={pickedDocs[0]?.document_number ?? pickedDocs[0]?.title}
              searchLabel="Tìm văn bản để thêm vào phạm vi"
              selectedIds={pickedDocs.map((item) => item.id)}
            />

            <div className="conflict-picked-list" aria-label="Văn bản đã chọn">
              <p className="evidence-meta">
                Đã chọn {pickedDocs.length}/{MAX_PICKED_DOCUMENTS} văn bản (cần tối thiểu{" "}
                {MIN_PICKED_DOCUMENTS}).
              </p>
              {pickedDocs.length > 0 && (
                <div className="conflict-chip-group">
                  {pickedDocs.map((doc) => (
                    <span className="conflict-chip" key={doc.id}>
                      <span>{doc.document_number ?? doc.title}</span>
                      <button
                        aria-label={`Bỏ ${doc.document_number ?? doc.title}`}
                        className="conflict-chip-remove"
                        onClick={() => removePickedDocument(doc.id)}
                        type="button"
                      >
                        <X aria-hidden="true" className="ui-icon" size={12} strokeWidth={2} />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {scopeMode === "topic" && (
          <div className="conflict-doc-picker">
            <form
              className="compare-picker-form"
              onSubmit={(event) => void handleSearchByTopic(event)}
              role="search"
            >
              <label className="field-label">
                Chủ đề / nội dung cần rà soát
                <input
                  autoComplete="off"
                  onChange={(event) => setTopicQuery(event.target.value)}
                  placeholder="Ví dụ: trục xuất người nước ngoài, thời hạn xử phạt vi phạm hành chính"
                  type="search"
                  value={topicQuery}
                />
              </label>
              <button
                className="secondary-button"
                disabled={topicSearching || !topicQuery.trim()}
                type="submit"
              >
                <Search aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                {topicSearching ? "Đang tìm văn bản…" : "Tìm văn bản liên quan"}
              </button>
            </form>
            {topicSearchError && (
              <p className="status-pill status-danger" role="alert">
                {topicSearchError}
              </p>
            )}
            <div className="conflict-picked-list" aria-label="Văn bản tìm được theo chủ đề">
              <p className="evidence-meta">
                Đã chọn {pickedDocs.length}/{MAX_PICKED_DOCUMENTS} văn bản liên quan (bấm × để bỏ
                bớt văn bản không thuộc chủ đề cần rà soát).
              </p>
              {pickedDocs.length > 0 && (
                <div className="conflict-chip-group">
                  {pickedDocs.map((doc) => (
                    <span className="conflict-chip" key={doc.id}>
                      <span>
                        {doc.document_number
                          ? `${doc.document_number} — ${doc.title}`
                          : doc.title}
                      </span>
                      <button
                        aria-label={`Bỏ ${doc.document_number ?? doc.title}`}
                        className="conflict-chip-remove"
                        onClick={() => removePickedDocument(doc.id)}
                        type="button"
                      >
                        <X aria-hidden="true" className="ui-icon" size={12} strokeWidth={2} />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {scopeMode === "category" && (
          <div className="conflict-category-picker form-stack">
            <label className="field-label">
              Danh mục rà soát
              <select
                onChange={(event) => setSelectedCategoryId(event.target.value)}
                value={selectedCategoryId}
              >
                {categories.length === 0 && (
                  <option value="">Chưa có danh mục được cấp quyền</option>
                )}
                {groupCategories(categories).map((group) => (
                  <optgroup key={group.key} label={group.label}>
                    {group.items.map((cat) => (
                      <option key={cat.id} value={cat.id}>
                        {cat.name} ({cat.code})
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>

            {selectedCategoryId && (
              <div
                aria-live="polite"
                className="conflict-scope-count"
                data-over-limit={categoryOverLimit ? "true" : undefined}
              >
                {categoryCountLoading ? (
                  <span>Đang kiểm tra số lượng văn bản trong danh mục…</span>
                ) : categoryDocCount !== null ? (
                  categoryOverLimit ? (
                    <>
                      <span>
                        Danh mục này hiện có <strong>{categoryDocCount} văn bản</strong> (vượt quá
                        giới hạn tối đa {MAX_PICKED_DOCUMENTS} văn bản/lượt quét). Hãy chọn trực
                        tiếp nhóm văn bản cùng chủ đề để kết quả chính xác hơn.
                      </span>
                      <button
                        className="secondary-button"
                        onClick={() => {
                          setBrowserCategoryPreset(selectedCategoryId);
                          setScopeMode("documents");
                        }}
                        type="button"
                      >
                        Chọn trực tiếp từ danh mục này
                      </button>
                    </>
                  ) : (
                    <span>
                      Phạm vi hiện tại: <strong>{categoryDocCount} văn bản</strong> (tối đa{" "}
                      {MAX_PICKED_DOCUMENTS} văn bản/lượt quét).
                    </span>
                  )
                ) : null}
              </div>
            )}
          </div>
        )}

        <form className="form-stack" onSubmit={handleStartScan}>
          <div className="conflict-filter-grid">
            {scopeMode !== "topic" && (
              <label className="field-label">
                Chủ đề trọng tâm (tùy chọn)
                <input
                  autoComplete="off"
                  onChange={(event) => setFocusTopic(event.target.value)}
                  placeholder="Để trống để rà soát toàn văn, hoặc nhập chủ đề cần tập trung"
                  type="text"
                  value={focusTopic}
                />
              </label>
            )}
            <label className="field-label">
              Hiệu lực tại ngày
              <input
                onChange={(event) => setAsOfDate(event.target.value)}
                type="date"
                value={asOfDate}
              />
            </label>
            <label className="checkbox-row">
              <input
                checked={includeExpired}
                onChange={(event) => setIncludeExpired(event.target.checked)}
                type="checkbox"
              />
              <span>Bao gồm văn bản đã hết hiệu lực / bị thay thế</span>
            </label>
          </div>

          {scopeMode === "category" && !categoryMatchesDocType && (
            <fieldset className="field-set">
              <legend>Lọc loại văn bản (tùy chọn)</legend>
              <div className="cat-picker-groups" style={{ maxHeight: "240px" }}>
                {DOC_TYPE_GROUPS.map((group) => {
                  const GroupIcon = getGroupIcon(group.key);
                  return (
                    <div className="cat-picker-group" data-group={group.key} key={group.key}>
                      <div className="cat-picker-group-header cat-picker-group-header-static">
                        <span aria-hidden="true" className="cat-picker-group-icon">
                          <GroupIcon size={13} strokeWidth={1.9} />
                        </span>
                        <span className="cat-picker-group-title">{group.label}</span>
                        <span className="cat-picker-group-badge">{group.options.length}</span>
                      </div>
                      <div className="category-pills cat-picker-pills">
                        {group.options.map((opt) => {
                          const OptIcon = getDocTypeIcon(opt.value);
                          const checked = docTypes.includes(opt.value);
                          return (
                            <label
                              className={`fact-chip cat-picker-chip${checked ? " is-checked" : ""}`}
                              key={opt.value}
                            >
                              <input
                                checked={checked}
                                onChange={() => setDocTypes((prev) => toggleStringItem(prev, opt.value))}
                                type="checkbox"
                              />
                              <OptIcon
                                aria-hidden="true"
                                className="cat-picker-chip-icon"
                                size={13}
                                strokeWidth={1.85}
                              />
                              <span>{opt.label}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </fieldset>
          )}
          {scopeMode === "category" && categoryMatchesDocType && (
            <p className="evidence-meta">
              Danh mục &ldquo;{selectedCategory?.name}&rdquo; đã phân loại sẵn theo loại văn bản.
            </p>
          )}

          <fieldset className="field-set">
            <legend>Lọc nhóm nội dung (tùy chọn)</legend>
            <div className="category-pills">
              {Object.entries(CONTENT_TAXONOMY_LABELS).map(([code, label]) => (
                <label className="fact-chip" key={code}>
                  <input
                    checked={taxonomyCodes.includes(code)}
                    onChange={() => setTaxonomyCodes((prev) => toggleStringItem(prev, code))}
                    type="checkbox"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="conflict-ai-option">
            <label
              className="checkbox-row"
              title="Mặc định tắt để trả kết quả xác định tức thời; khi bật, lượt quét chạy nền sử dụng mô hình AI nội bộ."
            >
              <input
                checked={useAi}
                onChange={(event) => setUseAi(event.target.checked)}
                type="checkbox"
              />
              <span>Bổ sung phân tích AI</span>
            </label>
          </div>

          <div className="form-actions">
            <button className="primary-button" disabled={!canStartScan} type="submit">
              <Scale aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              {submitting ? "Đang khởi tạo lượt quét…" : "Bắt đầu rà soát mâu thuẫn"}
            </button>
          </div>
        </form>
      </section>

      {error && (
        <p className="status-pill status-danger" role="alert">
          {error}
        </p>
      )}

      {recentScans.length > 0 && (
        <section className="admin-card conflict-recent-card" aria-label="Lượt quét gần đây">
          <div className="conflict-recent-header">
            <div className="conflict-recent-title-group">
              <h2>Lượt quét gần đây ({recentScans.length})</h2>
              <button
                aria-expanded={!recentCollapsed}
                className="link-button"
                onClick={() => setRecentCollapsed((prev) => !prev)}
                type="button"
              >
                {recentCollapsed ? (
                  <>
                    <ChevronDown aria-hidden="true" className="ui-icon" size={14} />
                    Mở danh sách
                  </>
                ) : (
                  <>
                    <ChevronUp aria-hidden="true" className="ui-icon" size={14} />
                    Thu gọn
                  </>
                )}
              </button>
            </div>
            <div className="conflict-recent-bulk-actions">
              {inactiveScanCount > 0 && (
                <button
                  className="secondary-button"
                  disabled={cleaningHistory}
                  onClick={() => void handleCleanupHistory(false)}
                  type="button"
                >
                  Dọn lượt lỗi/hủy/hết hạn ({inactiveScanCount})
                </button>
              )}
              {deletableScanCount > 0 && (
                <button
                  className="secondary-button"
                  disabled={cleaningHistory}
                  onClick={() => void handleCleanupHistory(true)}
                  type="button"
                >
                  <Trash2 aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                  Xóa lịch sử đã xong
                </button>
              )}
            </div>
          </div>

          {historyNotice && (
            <p className="evidence-meta" aria-live="polite">
              {historyNotice}
            </p>
          )}

          {!recentCollapsed && (
            <>
              <div className="conflict-recent-list">
                {displayedRecentScans.map((scan) => {
                  const isCurrent = activeScan?.run_id === scan.run_id;
                  const canDelete = !isActiveScanStatus(scan.status);
                  const createdLabel = formatScanTimestamp(scan.created_at);
                  const findingsCount = scan.summary_json?.total_findings;
                  return (
                    <div
                      className="conflict-recent-item"
                      data-active={isCurrent ? "true" : undefined}
                      key={scan.run_id}
                    >
                      <div className="conflict-recent-meta">
                        <div className="conflict-recent-headline">
                          <span className="tag">
                            {CONFLICT_RUN_STATUS_LABELS[scan.status] ?? scan.status}
                          </span>
                          <strong>{buildScanScopeHeadline(scan, categories)}</strong>
                          {scan.use_ai && <span className="tag">AI</span>}
                        </div>
                        <span className="evidence-meta">
                          {scan.scope_document_count} văn bản · Ngày đối chiếu{" "}
                          {formatVnDate(scan.as_of_date) ?? scan.as_of_date}
                          {createdLabel ? ` · Quét lúc ${createdLabel}` : ""}
                          {typeof findingsCount === "number"
                            ? ` · ${findingsCount} phát hiện`
                            : scan.progress_total > 0
                              ? ` · ${scan.progress_done}/${scan.progress_total} cặp`
                              : ""}
                        </span>
                      </div>
                      <div className="conflict-recent-actions">
                        <button
                          className="secondary-button"
                          onClick={() => void handleSelectScan(scan.run_id)}
                          type="button"
                        >
                          <Eye aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                          {isCurrent ? "Đang xem" : "Xem kết quả"}
                        </button>
                        {canDelete && (
                          <button
                            aria-label={`Xóa lượt quét ${buildScanScopeHeadline(scan, categories)}`}
                            className="secondary-button conflict-delete-btn"
                            disabled={deletingRunId === scan.run_id || cleaningHistory}
                            onClick={() => void handleDeleteScan(scan)}
                            title="Xóa lượt quét khỏi lịch sử"
                            type="button"
                          >
                            <Trash2
                              aria-hidden="true"
                              className="ui-icon"
                              size={14}
                              strokeWidth={1.75}
                            />
                            Xóa
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {recentScans.length > DEFAULT_RECENT_VISIBLE && (
                <div className="conflict-recent-footer">
                  <button
                    className="link-button"
                    onClick={() => setRecentExpanded((prev) => !prev)}
                    type="button"
                  >
                    {recentExpanded
                      ? `Thu gọn về ${DEFAULT_RECENT_VISIBLE} lượt gần nhất`
                      : `Xem tất cả ${recentScans.length} lượt quét gần đây`}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {activeScan && (
        <section
          aria-label="Kết quả rà soát mâu thuẫn"
          aria-live="polite"
          className="admin-card conflict-results-section"
        >
          <div className="conflict-status-bar">
            <div>
              <h2>Chi tiết lượt quét</h2>
              <p className="conflict-status-text" role="status">
                Trạng thái:{" "}
                <strong>
                  {CONFLICT_RUN_STATUS_LABELS[activeScan.status] ?? activeScan.status}
                </strong>
                {activeScan.status === "running" || activeScan.progress_total > 0
                  ? ` (${activeScan.progress_done}/${activeScan.progress_total} cặp)`
                  : ""}
                {" · "}
                {activeScan.scope_document_count} văn bản · Tại ngày{" "}
                {formatVnDate(activeScan.as_of_date) ?? activeScan.as_of_date}
              </p>
              <div className="conflict-scope-banner" aria-label="Phạm vi đã quét">
                {activeCategoryNames.length > 0 && (
                  <span className="tag">
                    Danh mục: {activeCategoryNames.join(", ")}
                  </span>
                )}
                {activeTopicQuery && (
                  <span className="tag">Chủ đề: &ldquo;{activeTopicQuery}&rdquo;</span>
                )}
                {activeDocTypes.length > 0 && (
                  <span className="tag">
                    Loại văn bản:{" "}
                    {activeDocTypes.map((dt) => DOC_TYPE_LABELS[dt] ?? dt).join(", ")}
                  </span>
                )}
                {activeTaxonomies.length > 0 && (
                  <span className="tag">
                    Nhóm nội dung:{" "}
                    {activeTaxonomies.map((code) => CONTENT_TAXONOMY_LABELS[code] ?? code).join(", ")}
                  </span>
                )}
                <span className="tag">
                  {activeScan.use_ai ? "Quy tắc + AI" : "Quy tắc xác định"}
                </span>
                {activeDocLabels.length > 0 && (
                  <span className="evidence-meta">
                    Văn bản: {activeDocLabels.slice(0, 6).join(", ")}
                    {activeScan.scope_document_count > activeDocLabels.slice(0, 6).length
                      ? ` (+${activeScan.scope_document_count - activeDocLabels.slice(0, 6).length} văn bản khác)`
                      : ""}
                  </span>
                )}
              </div>
            </div>
            {isActiveScanStatus(activeScan.status) && (
              <button
                className="secondary-button"
                disabled={cancelling}
                onClick={() => void handleCancelScan()}
                type="button"
              >
                <XCircle aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                {cancelling ? "Đang hủy…" : "Hủy lượt quét"}
              </button>
            )}
          </div>

          {activeScan.error_message && (
            <p className="status-pill status-danger" role="alert">
              {activeScan.error_message}
            </p>
          )}

          {activeScan.hidden_due_to_acl > 0 && (
            <p className="status-pill status-warning" role="status">
              Có {activeScan.hidden_due_to_acl} phát hiện đã bị ẩn do quyền truy cập danh mục hoặc
              kiểm chứng nguồn thay đổi.
            </p>
          )}

          {activeScan.summary_json && (
            <div className="conflict-summary-grid" role="group" aria-label="Tổng hợp lượt quét">
              <div className="conflict-summary-card">
                <strong>{activeScan.summary_json.total_documents}</strong>
                <span>Văn bản đã quét</span>
              </div>
              <div className="conflict-summary-card">
                <strong>{activeScan.summary_json.candidate_pairs_evaluated}</strong>
                <span>Cặp điều khoản đối chiếu</span>
              </div>
              <div className="conflict-summary-card">
                <strong>{activeScan.summary_json.total_findings}</strong>
                <span>Phát hiện gợi ý</span>
              </div>
              <div className="conflict-summary-card">
                <strong>{activeScan.summary_json.ai_used ? "Có" : "Không"}</strong>
                <span>Phân tích AI</span>
              </div>
            </div>
          )}

          <div
            aria-label="Lọc theo loại phát hiện"
            className="conflict-filter-tabs"
            role="group"
          >
            {FINDING_FILTER_OPTIONS.map((option) => (
              <button
                aria-pressed={findingFilter === option.value}
                className={
                  findingFilter === option.value
                    ? "secondary-button active"
                    : "secondary-button"
                }
                key={option.value}
                onClick={() => setFindingFilter(option.value)}
                type="button"
              >
                {option.label}
              </button>
            ))}
          </div>

          {isActiveScanStatus(activeScan.status) ? (
            <p className="chat-progress" role="status">
              Đang xử lý lượt quét (tự động cập nhật mỗi 2 giây)…
            </p>
          ) : visibleFindings.length === 0 ? (
            <p className="evidence-meta">
              {activeScan.findings.length > 0
                ? "Không có phát hiện nào khớp bộ lọc loại hiện tại."
                : activeScan.summary_json?.empty_comparison_reason ??
                  "Chưa ghi nhận phát hiện mâu thuẫn hoặc chồng chéo nào trong phạm vi này."}
            </p>
          ) : (
            <div className="conflict-findings-list">
              {visibleFindings.map((finding) => (
                <ConflictFindingCard
                  accessToken={accessToken}
                  finding={finding}
                  key={finding.id}
                  onCompareDocuments={onOpenCompare}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
