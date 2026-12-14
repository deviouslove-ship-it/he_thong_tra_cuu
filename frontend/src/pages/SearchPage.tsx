import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Search, SlidersHorizontal } from "lucide-react";

import {
  ApiRequestError,
  getComprehensiveDocumentClauses,
  getComprehensivePage,
  listAuthorizedCategories,
  runComprehensiveSearch,
  type ComprehensiveResult,
} from "../api/client";
import { DOC_TYPE_GROUPS } from "../components/categoryGroups";
import { CLASSIFICATION_OPTIONS } from "../components/classification";
import { ClassificationBanner } from "../components/ClassificationBadge";
import { DocumentCard } from "../components/DocumentCard";
import { GroupedCategoryPicker } from "../components/GroupedCategoryPicker";
import {
  formatVnDate,
  fromSearchDocument,
  fromSearchItem,
  type DocView,
} from "../components/documentDisplay";
import { STATUS_LABELS, VERIFICATION_LABELS } from "../components/effectivityLabels";
import { SynthesisPanel } from "../components/SynthesisPanel";
import type { AuthorizedCategory, ClassificationLevel } from "../types";

/**
 * "Tìm kiếm văn bản": one page on top of the G2 comprehensive search (exact, semantic,
 * concept and relation channels fused by RRF into a fixed result set).  Results are one
 * card per document; clauses whose words only partly match, or that were found by
 * meaning without the query's phrases, are kept in a separate, collapsed list.
 */

export type SearchKind = "semantic" | "keywords" | "phrase";

const KIND_OPTIONS: Array<{ value: SearchKind; label: string; hint: string }> = [
  {
    value: "semantic", label: "Tìm theo nghĩa (toàn diện)",
    hint: "Từ khóa, cụm từ, cách diễn đạt tương đương, khái niệm mở rộng và văn bản có quan hệ.",
  },
  {
    value: "keywords", label: "Tìm đủ các từ",
    hint: "Điều khoản chứa đủ mọi từ đã nhập, không cần liền nhau.",
  },
  {
    value: "phrase", label: "Tìm chính xác cụm từ",
    hint: "Điều khoản chứa nguyên vẹn cụm từ đã nhập (có hoặc không dấu).",
  },
];
const RELEVANT_TIERS = ["direct", "related", "unscored"];
const PAGE_SIZE = 10;
const PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const;
const QUERY_MAX_CHARS = 500;

const ERROR_MESSAGES: Record<string, string> = {
  SEARCH_BUSY: "Máy chủ đang xử lý nhiều lượt tìm kiếm. Hãy thử lại sau vài giây.",
  AUDIT_UNAVAILABLE: "Hệ thống nhật ký kiểm toán tạm thời không khả dụng; từ chối trả dữ liệu mật.",
  QUERY_TOO_LONG: `Câu tìm kiếm quá dài. Rút gọn dưới ${QUERY_MAX_CHARS} ký tự.`,
  TOO_MANY_TERMS: "Câu tìm kiếm có quá nhiều từ. Giữ tối đa 20 từ.",
  RATE_LIMITED: "Bạn tìm kiếm quá nhanh. Thử lại sau vài giây.",
  SEARCH_TIMEOUT:
    "Tra cứu mất quá nhiều thời gian. Hãy rút gọn từ khóa, chọn loại văn bản hoặc chuyển sang chế độ «Tìm chính xác cụm từ».",
  CLIENT_TIMEOUT:
    "Tra cứu mất quá nhiều thời gian. Hãy rút gọn từ khóa, chọn loại văn bản hoặc chuyển sang chế độ «Tìm chính xác cụm từ».",
  RESULT_SET_EXPIRED: "Kết quả đã hết hạn hoặc kho văn bản đã thay đổi. Hãy tìm lại.",
  QUERY_EMPTY: "Hãy nhập nội dung cần tìm.",
};

interface SearchForm {
  q: string;
  kind: SearchKind;
  categoryIds: string[];
  classificationLevels: ClassificationLevel[];
  docType: string;
  asOfDate: string;
  publicationFrom: string;
  publicationTo: string;
  display: "default" | "all" | "history";
  aiExpand: boolean;
  includeExpired: boolean;
}

const EMPTY_FORM: SearchForm = {
  q: "", kind: "semantic", categoryIds: [], classificationLevels: [],
  docType: "", asOfDate: "", publicationFrom: "", publicationTo: "",
  display: "default", aiExpand: false, includeExpired: false,
};

/** Links of the former search page (?q=…&mode=phrase&category_id=…) keep working. */
function readForm(initialQuery?: string): SearchForm {
  const form = { ...EMPTY_FORM };
  if (typeof window !== "undefined") {
    try {
      const params = new URLSearchParams(window.location.search);
      form.q = params.get("q") ?? "";
      const mode = params.get("mode");
      form.kind = mode === "phrase" ? "phrase" : mode === "keywords" ? "keywords" : "semantic";
      form.categoryIds = params.getAll("category_id").filter(Boolean);
      form.docType = params.get("doc_type") ?? "";
      form.asOfDate = params.get("as_of_date") ?? "";
      form.publicationFrom = params.get("publication_date_from") ?? "";
      form.publicationTo = params.get("publication_date_to") ?? "";
      form.includeExpired = params.get("include_expired") === "true";
    } catch {
      // desktop shells without a usable location keep the defaults
    }
  }
  const trimmed = initialQuery?.trim();
  if (trimmed) form.q = trimmed;
  return form;
}

function writeLocation(form: SearchForm) {
  if (typeof window === "undefined") return;
  try {
    const params = new URLSearchParams();
    if (form.q.trim()) params.set("q", form.q.trim());
    if (form.kind !== "semantic") params.set("mode", form.kind);
    for (const id of form.categoryIds) params.append("category_id", id);
    if (form.docType) params.set("doc_type", form.docType);
    if (form.asOfDate) params.set("as_of_date", form.asOfDate);
    if (form.publicationFrom) params.set("publication_date_from", form.publicationFrom);
    if (form.publicationTo) params.set("publication_date_to", form.publicationTo);
    if (form.includeExpired) params.set("include_expired", "true");
    const query = params.toString();
    window.history.replaceState(window.history.state, "",
      `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`);
  } catch {
    // ignore: the URL is only a convenience
  }
}

function errorMessage(caught: unknown): string {
  if (caught instanceof ApiRequestError) return ERROR_MESSAGES[caught.code] ?? caught.message;
  return "Mất kết nối tới máy chủ. Nội dung bạn nhập vẫn được giữ.";
}

/** N25: replace the vague "vài giây" with the server's retry wait, in seconds. */
function withRetryWait(message: string, caught: unknown): string {
  if (!(caught instanceof ApiRequestError)) return message;
  const retryAfter = Number(caught.details?.retry_after_seconds);
  if (!Number.isFinite(retryAfter) || retryAfter <= 0) return message;
  const seconds = Math.max(1, Math.ceil(retryAfter));
  if (message.includes("vài giây")) return message.replace("vài giây", `${seconds} giây`);
  return message;
}

interface SearchPageProps {
  accessToken?: string;
  initialQuery?: string;
  userClearanceRank?: number;
  /** Quick access (Task C3): "So sánh" on a card opens the compare tab for that document. */
  onCompareDocument?: (documentId: string) => void;
}

export function SearchPage({
  accessToken, initialQuery, userClearanceRank = 0, onCompareDocument,
}: SearchPageProps) {
  const [form, setForm] = useState<SearchForm>(() => readForm(initialQuery));
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [categoriesLoaded, setCategoriesLoaded] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [verificationFilter, setVerificationFilter] = useState("");
  const [excluded, setExcluded] = useState<string[]>([]);
  const [result, setResult] = useState<ComprehensiveResult>();
  const [documents, setDocuments] = useState<DocView[]>([]);
  const [weak, setWeak] = useState<ComprehensiveResult>();
  const [weakOpen, setWeakOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadingDocument, setLoadingDocument] = useState<string>();
  const [error, setError] = useState<string>();
  const [pageSize, setPageSize] = useState<number>(PAGE_SIZE);
  const autoRun = useRef(false);
  const currentResultId = useRef<string>();

  useEffect(() => {
    if (!accessToken) {
      setCategories([]);
      setCategoriesLoaded(false);
      return undefined;
    }
    const controller = new AbortController();
    setCategoriesLoaded(false);
    listAuthorizedCategories(accessToken, { signal: controller.signal })
      .then((items) => {
        setCategories(items);
        setCategoriesLoaded(true);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setCategories([]);
          setCategoriesLoaded(false);
        }
      });
    return () => controller.abort();
  }, [accessToken]);

  const update = (patch: Partial<SearchForm>) => setForm((current) => ({ ...current, ...patch }));

  const pageFilters = useCallback((tiers: string[], status = statusFilter,
                                   verification = verificationFilter, nextPageSize = pageSize) => ({
    tier: tiers, status: status || undefined, verification: verification || undefined,
    view: "documents" as const, pageSize: nextPageSize, clausesPerDocument: 3,
  }), [pageSize, statusFilter, verificationFilter]);

  const expireResults = useCallback((resultSetId = currentResultId.current) => {
    if (resultSetId !== currentResultId.current) return;
    currentResultId.current = undefined;
    setResult(undefined);
    setDocuments([]);
    setWeak(undefined);
    setWeakOpen(false);
    setError(ERROR_MESSAGES.RESULT_SET_EXPIRED);
  }, []);

  const reportError = useCallback((caught: unknown, resultSetId = currentResultId.current) => {
    if (resultSetId !== currentResultId.current) return;
    // N25: an error belongs to the new query; never leave the previous query's
    // result on screen as if it were the answer to this one.
    setResult(undefined);
    setDocuments([]);
    setWeak(undefined);
    setWeakOpen(false);
    currentResultId.current = undefined;
    if (caught instanceof ApiRequestError && caught.code === "RESULT_SET_EXPIRED") {
      setError(ERROR_MESSAGES.RESULT_SET_EXPIRED);
    } else {
      setError(withRetryWait(errorMessage(caught), caught));
    }
  }, []);

  const searchAbortRef = useRef<AbortController | null>(null);
  const pageAbortRef = useRef<AbortController | null>(null);
  const weakAbortRef = useRef<AbortController | null>(null);
  const searchSeqRef = useRef(0);
  const pageSeqRef = useRef(0);
  const lastSearchedQueryRef = useRef("");

  useEffect(() => {
    return () => {
      searchAbortRef.current?.abort();
      pageAbortRef.current?.abort();
      weakAbortRef.current?.abort();
    };
  }, []);

  const search = useCallback(async (next: SearchForm = form, nextExcluded = excluded) => {
    const q = next.q.trim();
    if (!accessToken || !q) return;
    if (next.display === "history" && !next.asOfDate) {
      setError("Hãy chọn ngày hiệu lực để đối chiếu lịch sử ban hành.");
      return;
    }
    let effectiveExcluded = nextExcluded;
    if (lastSearchedQueryRef.current && lastSearchedQueryRef.current !== q) {
      effectiveExcluded = [];
      setExcluded([]);
    }
    lastSearchedQueryRef.current = q;
    searchAbortRef.current?.abort();
    pageAbortRef.current?.abort();
    weakAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;
    const seq = ++searchSeqRef.current;
    setBusy(true);
    setError(undefined);
    setWeak(undefined);
    setWeakOpen(false);
    writeLocation(next);
    try {
      const response = await runComprehensiveSearch(accessToken, {
        q,
        display: next.display,
        mode: next.kind === "semantic" ? "auto" : next.kind,
        channels: next.kind === "semantic" ? undefined : ["exact"],
        excluded_concepts: effectiveExcluded,
        category_ids: next.categoryIds.length ? next.categoryIds : undefined,
        classification_levels: next.classificationLevels.length
          ? next.classificationLevels : undefined,
        doc_types: next.docType ? [next.docType] : undefined,
        ...(next.asOfDate ? { as_of_date: next.asOfDate } : {}),
        ...(next.publicationFrom ? { publication_date_from: next.publicationFrom } : {}),
        ...(next.publicationTo ? { publication_date_to: next.publicationTo } : {}),
        view: "documents", page_size: pageSize, clauses_per_document: 3,
        tier: RELEVANT_TIERS,
        include_expired: next.includeExpired,
        ...(next.kind === "semantic" && next.aiExpand ? { ai_expand: true } : {}),
      }, { signal: controller.signal });
      if (controller.signal.aborted || seq !== searchSeqRef.current) return;
      setStatusFilter("");
      setVerificationFilter("");
      currentResultId.current = response.result_set_id;
      setResult(response);
      setDocuments((response.documents ?? []).map(fromSearchDocument));
    } catch (caught) {
      if (controller.signal.aborted || seq !== searchSeqRef.current) return;
      reportError(caught);
    } finally {
      if (seq === searchSeqRef.current) setBusy(false);
    }
  }, [accessToken, excluded, form, pageSize, reportError]);

  const initialForm = useRef(form);
  useEffect(() => {
    // Opened from Hỏi đáp ("Xem tất cả kết quả") or from an old link: run that query once.
    if (autoRun.current || !accessToken || !initialForm.current.q.trim()) return;
    autoRun.current = true;
    void search(initialForm.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  const lastInitial = useRef(initialQuery?.trim());
  useEffect(() => {
    const trimmed = initialQuery?.trim();
    if (!trimmed || trimmed === lastInitial.current) return;
    lastInitial.current = trimmed;
    const next = { ...form, q: trimmed };
    setForm(next);
    autoRun.current = true;
    void search(next);
    // Only a new question from Hỏi đáp re-runs the search.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuery]);

  async function goTo(
    page: number,
    status = statusFilter,
    verification = verificationFilter,
    nextPageSize = pageSize,
  ) {
    if (!accessToken || !result) return;
    const resultSetId = result.result_set_id;
    pageAbortRef.current?.abort();
    const controller = new AbortController();
    pageAbortRef.current = controller;
    const seq = ++pageSeqRef.current;
    setBusy(true);
    setError(undefined);
    try {
      const response = await getComprehensivePage(
        accessToken, resultSetId, page,
        pageFilters(RELEVANT_TIERS, status, verification, nextPageSize),
        { signal: controller.signal },
      );
      if (controller.signal.aborted || seq !== pageSeqRef.current || resultSetId !== currentResultId.current) return;
      setResult(response);
      setDocuments((response.documents ?? []).map(fromSearchDocument));
      if (weakOpen) await loadWeak(1, status, verification, nextPageSize);
    } catch (caught) {
      if (controller.signal.aborted || seq !== pageSeqRef.current) return;
      reportError(caught, resultSetId);
    } finally {
      if (seq === pageSeqRef.current) setBusy(false);
    }
  }

  async function loadWeak(
    page = 1,
    status = statusFilter,
    verification = verificationFilter,
    nextPageSize = pageSize,
  ) {
    if (!accessToken || !result) return;
    const resultSetId = result.result_set_id;
    weakAbortRef.current?.abort();
    const controller = new AbortController();
    weakAbortRef.current = controller;
    try {
      const response = await getComprehensivePage(
        accessToken, resultSetId, page, pageFilters(["weak"], status, verification, nextPageSize),
        { signal: controller.signal },
      );
      if (!controller.signal.aborted && resultSetId === currentResultId.current) setWeak(response);
    } catch (caught) {
      if (controller.signal.aborted) return;
      reportError(caught, resultSetId);
    }
  }

  async function loadMore(documentId: string, weakList = false) {
    if (!accessToken || !result) return;
    const resultSetId = result.result_set_id;
    setLoadingDocument(documentId);
    try {
      const response = await getComprehensiveDocumentClauses(
        accessToken, resultSetId, documentId, {
          tier: weakList ? ["weak"] : RELEVANT_TIERS,
          status: statusFilter || undefined, verification: verificationFilter || undefined,
        });
      if (resultSetId !== currentResultId.current) return;
      const replace = (items: DocView[]) => items.map((document) => document.key === documentId
        ? { ...document, clauses: response.clauses.map(fromSearchItem), moreClauses: 0 }
        : document);
      if (weakList) {
        setWeak((current) => current && {
          ...current,
          documents: current.documents?.map((document) => document.document_id === documentId
            ? { ...document, clauses: response.clauses, matched_clause_count: response.clauses.length }
            : document),
        });
      } else {
        setDocuments((current) => replace(current));
      }
    } catch (caught) {
      reportError(caught, resultSetId);
    } finally {
      setLoadingDocument(undefined);
    }
  }

  const toggleConcept = (expansion: string) => {
    const next = excluded.includes(expansion)
      ? excluded.filter((item) => item !== expansion)
      : [...excluded, expansion];
    setExcluded(next);
    void search(form, next);
  };

  const tiers = result?.tiers ?? {};
  const weakCount = tiers.weak ?? 0;
  const relevantCount = (tiers.direct ?? 0) + (tiers.related ?? 0) + (tiers.unscored ?? 0);
  const effectivePageSize = result?.page_size || pageSize || PAGE_SIZE;
  const totalPages = result?.total_documents
    ? Math.max(1, Math.ceil(result.total_documents / effectivePageSize)) : 1;
  const kindHint = KIND_OPTIONS.find((option) => option.value === form.kind)?.hint;
  const terminated = result?.sections.find((section) => section.key === "terminated");

  return (
    <div className="search-page">
      <h1 className="sr-only">Tìm kiếm văn bản</h1>

      <div className={filtersOpen ? "search-workspace" : "search-workspace filters-hidden"}>
        {filtersOpen && (
          <aside aria-label="Bộ lọc tìm kiếm" className="search-filter-rail" id="search-filters">
            <div className="search-filter-rail-head">
              <h2>Bộ lọc tra cứu</h2>
              <button
                aria-controls="search-filters"
                aria-expanded={filtersOpen}
                className="secondary-button btn-compact"
                onClick={() => setFiltersOpen(false)}
                type="button"
              >
                Ẩn bộ lọc
              </button>
            </div>
            <div className="search-filters" role="group">
              {userClearanceRank >= 1 && (
                <fieldset className="search-filter-field search-filter-classification">
                  <legend>Độ mật</legend>
                  <div className="category-pills">
                    {CLASSIFICATION_OPTIONS.filter((opt) => opt.rank <= userClearanceRank).map(
                      (option) => (
                        <label className="fact-chip" key={option.level}>
                          <input
                            checked={form.classificationLevels.includes(option.level)}
                            onChange={() => update({
                              classificationLevels: form.classificationLevels.includes(option.level)
                                ? form.classificationLevels.filter((item) => item !== option.level)
                                : [...form.classificationLevels, option.level],
                            })}
                            type="checkbox"
                          />
                          <span className={option.rank >= 1 ? "classification-text-secret" : undefined}>
                            {option.label}
                          </span>
                        </label>
                      ),
                    )}
                  </div>
                </fieldset>
              )}
              {categories.length > 0 && (
                <fieldset className="search-filter-field search-filter-categories">
                  <legend>Danh mục</legend>
                  <GroupedCategoryPicker
                    categories={categories}
                    collapseLabel="Thu gọn"
                    collapsible
                    compact
                    defaultCollapsed={categories.length > 10 && form.categoryIds.length === 0}
                    maxHeight={260}
                    onChange={(nextIds) => update({ categoryIds: nextIds })}
                    selectedIds={form.categoryIds}
                    showDocCounts
                  />
                </fieldset>
              )}
              {categoriesLoaded && categories.length === 0 && (
                <p className="evidence-meta zero-category-hint" role="status">
                  Tài khoản hiện chưa được gán danh mục văn bản nào. Nếu tìm kiếm trả về 0 văn bản,
                  vui lòng liên hệ Quản trị viên để cấp quyền danh mục.
                </p>
              )}
              <label className="field-label">
                Loại văn bản
                <select onChange={(event) => update({ docType: event.target.value })}
                        value={form.docType}>
                  <option value="">Tất cả loại văn bản</option>
                  {DOC_TYPE_GROUPS.map((group) => (
                    <optgroup key={group.key} label={group.label}>
                      {group.options.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="field-label">
                Hiệu lực tại ngày
                <input onChange={(event) => update({ asOfDate: event.target.value })} type="date"
                       required={form.display === "history"} value={form.asOfDate} />
              </label>
              <label className="field-label">
                Ban hành từ ngày
                <input
                  onChange={(event) => update({ publicationFrom: event.target.value })}
                  type="date"
                  value={form.publicationFrom}
                />
              </label>
              <label className="field-label">
                Ban hành đến ngày
                <input
                  onChange={(event) => update({ publicationTo: event.target.value })}
                  type="date"
                  value={form.publicationTo}
                />
              </label>
              <label className="field-label">
                Phạm vi thời gian
                <select
                  onChange={(event) => {
                    const nextDisplay = event.target.value as SearchForm["display"];
                    update({
                      display: nextDisplay,
                      includeExpired: nextDisplay !== "default",
                    });
                  }}
                  value={form.display}
                >
                  <option value="default">Mặc định (loại văn bản đã hết hiệu lực)</option>
                  <option value="all">Tất cả văn bản, kể cả hết hiệu lực</option>
                  <option value="history">Lịch sử đến ngày hiệu lực đã chọn</option>
                </select>
              </label>
              <label className="checkbox-inline">
                <input
                  checked={form.includeExpired}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    update({
                      includeExpired: checked,
                      display: checked
                        ? form.display === "default"
                          ? "all"
                          : form.display
                        : form.display === "all"
                          ? "default"
                          : form.display,
                    });
                  }}
                  type="checkbox"
                />
                <span>Bao gồm văn bản đã hết hiệu lực</span>
              </label>
              {result && (
                <>
                  <label className="field-label">
                    Trạng thái hiệu lực
                    <select onChange={(event) => {
                      setStatusFilter(event.target.value);
                      void goTo(1, event.target.value, verificationFilter);
                    }} value={statusFilter}>
                      <option value="">Tất cả</option>
                      {Object.entries(STATUS_LABELS).map(([key, label]) => (
                        <option key={key} value={key}>{label}</option>
                      ))}
                    </select>
                  </label>
                  <label className="field-label">
                    Trạng thái xác minh
                    <select onChange={(event) => {
                      setVerificationFilter(event.target.value);
                      void goTo(1, statusFilter, event.target.value);
                    }} value={verificationFilter}>
                      <option value="">Tất cả</option>
                      {Object.entries(VERIFICATION_LABELS).map(([key, label]) => (
                        <option key={key} value={key}>{label}</option>
                      ))}
                    </select>
                  </label>
                </>
              )}
            </div>
          </aside>
        )}

        <div className="search-main-col">
          <form
            className="search-form"
            onSubmit={(event) => {
              event.preventDefault();
              void search();
            }}
            role="search"
          >
            <div className="search-query-row">
              <label className="field-label search-query-field">
                Nội dung cần tìm
                <input
                  autoComplete="off"
                  className="search-input"
                  maxLength={QUERY_MAX_CHARS}
                  onChange={(event) => update({ q: event.target.value })}
                  placeholder="Ví dụ: bổ nhiệm, miễn nhiệm; báo cáo định kỳ; 55/2021/TT-BCA"
                  type="search"
                  value={form.q}
                />
              </label>
              <button className="primary-button" disabled={busy || !accessToken || !form.q.trim()}
                      type="submit">
                <Search aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                {busy ? "Đang tìm…" : "Tìm kiếm"}
              </button>
            </div>
            <div className="search-mode-bar">
              <fieldset className="search-kind">
                <legend className="sr-only">Cách tìm</legend>
                <div className="search-segmented">
                  {KIND_OPTIONS.map((option) => (
                    <label
                      className={
                        form.kind === option.value
                          ? "search-kind-option active"
                          : "search-kind-option"
                      }
                      key={option.value}
                    >
                      <input
                        checked={form.kind === option.value}
                        name="search-kind"
                        onChange={() => update({ kind: option.value })}
                        type="radio"
                      />
                      <span>{option.label}</span>
                    </label>
                  ))}
                </div>
                {kindHint && <small className="evidence-meta">{kindHint}</small>}
                {form.kind === "semantic" && (
                  <label className="checkbox-row">
                    <input
                      checked={form.aiExpand}
                      onChange={(event) => update({ aiExpand: event.target.checked })}
                      type="checkbox"
                    />
                    <span className="evidence-meta">
                      Mở rộng thêm khái niệm bằng AI (chậm hơn)
                    </span>
                  </label>
                )}
              </fieldset>
              {!filtersOpen && (
                <button
                  aria-controls="search-filters"
                  aria-expanded={filtersOpen}
                  className="secondary-button search-filter-toggle"
                  onClick={() => setFiltersOpen(true)}
                  type="button"
                >
                  <SlidersHorizontal aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                  Bộ lọc
                </button>
              )}
            </div>
          </form>

          {!accessToken && (
            <p className="status-pill status-warning" role="status">
              Đăng nhập để tìm kiếm trong văn bản đã duyệt.
            </p>
          )}
          {error && <p className="status-pill status-danger" role="alert">{error}</p>}
          {busy && !result && <p className="chat-progress" role="status">Đang tìm…</p>}

          {accessToken && !result && !busy && !error && (
            <section aria-label="Gợi ý tra cứu nhanh" className="search-welcome-panel">
              <div className="search-welcome-block">
                <h2 className="search-welcome-title">Gợi ý cụm từ tra cứu nhanh</h2>
                <div className="search-quick-chips">
                  {[
                    "báo cáo định kỳ",
                    "bổ nhiệm, miễn nhiệm",
                    "xử lý tố cáo",
                    "khen thưởng, kỷ luật",
                  ].map((sample) => (
                    <button
                      className="ai-prompt-chip"
                      key={sample}
                      onClick={() => {
                        const next = { ...form, q: sample };
                        setForm(next);
                        void search(next);
                      }}
                      type="button"
                    >
                      {sample}
                    </button>
                  ))}
                </div>
              </div>
            </section>
          )}

          {result && (
            <section aria-label="Kết quả tìm kiếm" className="search-result-area" aria-live="polite">
              <ClassificationBanner
                rank={Math.max(0, ...documents.map((item) => item.classificationRank ?? 0))}
              />
              <div className="search-summary-box">
                <p className="search-summary">
                  {result.total_documents ?? 0} văn bản có điều khoản liên quan
                  {" "}({tiers.direct ?? 0} điều khoản khớp trực tiếp, {tiers.related ?? 0} có liên
                  quan{tiers.unscored ? `, ${tiers.unscored} chưa chấm chi tiết (ngoài top 2.000)` : ""})
                  {weakCount > 0 ? `; ${weakCount} điều khoản chỉ khớp một phần` : ""}.
            </p>
            <p className="evidence-meta">
              Đã tìm trong {result.scope.documents_in_scope} văn bản được phép
              {result.scope.categories.length > 0 ? ` (${result.scope.categories.join(", ")})` : ""}
              ; hiệu lực tính tại ngày {formatVnDate(result.scope.as_of_date)}
              {result.scope.data_date ? `; kho dữ liệu đến ngày ${formatVnDate(result.scope.data_date)}` : ""}.
            </p>
            {result.understood && result.understood.phrases.length > 0 && (
              <p className="evidence-meta">
                Cụm từ dùng để đánh giá mức liên quan:{" "}
                {result.understood.phrases.map((phrase) => `«${phrase}»`).join(" · ")}
              </p>
            )}
            {terminated && terminated.count > 0 && (
              <p className="evidence-meta">
                {terminated.count} điều khoản thuộc văn bản hết hiệu lực, bị thay thế hoặc tạm
                ngưng được xếp sau cùng.
              </p>
            )}
            {result.clause_level_warning && (
              <p className="evidence-meta search-clause-warning">{result.clause_level_warning}</p>
            )}
          </div>

          {result.concepts.length > 0 && (
            <details className="concept-chips">
              <summary>Khái niệm mở rộng đã dùng ({result.concepts.length})</summary>
              <p className="evidence-meta">
                Bỏ chọn để loại khái niệm khỏi lượt tìm. Kết quả chỉ khớp khái niệm do AI gợi ý,
                chưa được duyệt, không được tính là liên quan trực tiếp.
              </p>
              {result.concepts.map((concept) => (
                <label className="fact-chip" key={concept.expansion}>
                  <input
                    checked={!excluded.includes(concept.expansion)}
                    onChange={() => toggleConcept(concept.expansion)}
                    type="checkbox"
                  />
                  <span>
                    {concept.expansion}
                    {concept.source === "ai" ? " (AI gợi ý, chưa duyệt)" : ""}
                  </span>
                </label>
              ))}
            </details>
          )}

          {documents.length === 0 && relevantCount === 0 && (
            <p className="search-empty">
              {result.empty_message ??
                "Chưa thấy điều khoản khớp với nội dung đã nhập. Thử bớt từ, đổi cách tìm hoặc mở kết quả khớp một phần bên dưới."}
            </p>
          )}
          <div className="doc-list">
            {documents.map((document, index) => (
              <DocumentCard
                accessToken={accessToken}
                document={document}
                index={(result.page - 1) * effectivePageSize + index + 1}
                key={document.key}
                loadingMore={loadingDocument === document.key}
                onCompare={onCompareDocument}
                onLoadMore={() => void loadMore(document.key)}
              />
            ))}
          </div>
          {(result.total_documents ?? 0) > 0 && (
            <nav aria-label="Phân trang kết quả" className="search-pagination">
              <label className="search-page-size-picker">
                <span>Hiển thị</span>
                <select
                  aria-label="Số văn bản mỗi trang"
                  disabled={busy}
                  onChange={(event) => {
                    const nextSize = Number(event.target.value) || PAGE_SIZE;
                    setPageSize(nextSize);
                    void goTo(1, statusFilter, verificationFilter, nextSize);
                  }}
                  value={pageSize}
                >
                  {PAGE_SIZE_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>{opt} văn bản/trang</option>
                  ))}
                </select>
              </label>
              {(result.total_documents ?? 0) > effectivePageSize && (
                <div className="search-pagination-nav">
                  <button className="secondary-button" disabled={busy || result.page <= 1}
                          onClick={() => void goTo(result.page - 1)} type="button">
                    <ChevronLeft aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                    Trang trước
                  </button>
                  <span className="search-page-indicator">Trang {result.page} / {totalPages}</span>
                  <button className="secondary-button" disabled={busy || !result.has_more}
                          onClick={() => void goTo(result.page + 1)} type="button">
                    Trang sau
                    <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                  </button>
                </div>
              )}
            </nav>
          )}

          {weakCount > 0 && (
            <section aria-label="Kết quả khớp một phần" className="search-weak">
              <button
                aria-expanded={weakOpen}
                className="secondary-button"
                onClick={() => {
                  const next = !weakOpen;
                  setWeakOpen(next);
                  if (next && !weak) void loadWeak(1);
                }}
                type="button"
              >
                {weakOpen ? "Thu gọn" : "Xem"} {weakCount} điều khoản chỉ khớp một phần hoặc chỉ theo
                nghĩa
              </button>
              {weakOpen && (
                <>
                  <p className="evidence-meta">
                    Các điều khoản này chỉ có một vài từ trùng (thường là từ chung) hoặc được tìm theo
                    nghĩa mà không chứa cụm từ của câu tìm kiếm; chỉ dùng để rà soát thêm.
                  </p>
                  <div className="doc-list">
                    {(weak?.documents ?? []).map((document) => {
                      const view = fromSearchDocument(document);
                      return (
                        <DocumentCard
                          accessToken={accessToken}
                          document={{ ...view, role: "weak" }}
                          key={view.key}
                          loadingMore={loadingDocument === view.key}
                          onCompare={onCompareDocument}
                          onLoadMore={() => void loadMore(view.key, true)}
                        />
                      );
                    })}
                  </div>
                  {weak && (weak.total_documents ?? 0) > (weak.page_size || effectivePageSize) && (
                    <nav aria-label="Phân trang kết quả khớp một phần"
                         className="search-pagination">
                      <button className="secondary-button" disabled={weak.page <= 1}
                              onClick={() => void loadWeak(weak.page - 1)} type="button">
                        <ChevronLeft aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                        Trang trước
                      </button>
                      <span className="search-page-indicator">Trang {weak.page}</span>
                      <button className="secondary-button" disabled={!weak.has_more}
                              onClick={() => void loadWeak(weak.page + 1)} type="button">
                        Trang sau
                        <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                      </button>
                    </nav>
                  )}
                </>
              )}
            </section>
          )}

          <details className="search-technical">
            <summary>Thông tin kỹ thuật của lượt tìm</summary>
            <ul className="chat-technical-list">
              {Object.entries(result.channels).map(([key, info]) => (
                <li key={key}>
                  {CHANNEL_LABELS[key] ?? key}: {info.enabled ? `${info.count} kết quả` : "tắt"}
                  {key === "semantic" && info.enabled && info.cap
                    ? ` (tối đa ${info.cap}, giữ từ ${Math.round((info.relative_threshold ?? 0) * 100)}% độ tương đồng của kết quả gần nhất)`
                    : ""}
                  {info.note ? ` — ${info.note}` : ""}
                </li>
              ))}
              <li>
                Xếp hạng: hợp kênh RRF{result.ranking.reranked
                  ? `, xếp lại ${result.ranking.reranked_count}/${result.ranking.total} kết quả đầu`
                  : ", không xếp lại bằng mô hình"}; trong mỗi nhóm hiệu lực, điều khoản khớp trực
                tiếp đứng trước.
              </li>
              <li>{result.scope.statement}</li>
            </ul>
          </details>

          {accessToken && (
            <SynthesisPanel
              accessToken={accessToken} key={result.result_set_id} onlyRelevant
              onExpired={expireResults} resultSetId={result.result_set_id}
            />
          )}
        </section>
      )}
        </div>
      </div>
    </div>
  );
}

const CHANNEL_LABELS: Record<string, string> = {
  exact: "Kênh chính xác (từ khóa, cụm từ, số hiệu)",
  semantic: "Kênh theo nghĩa",
  concept: "Kênh khái niệm mở rộng",
  relation: "Kênh quan hệ văn bản",
};
