import { useCallback, useEffect, useRef, useState } from "react";
import { Sparkles } from "lucide-react";

import {
  browseDocuments,
  listRelatedDocuments,
  runComprehensiveSearch,
  type ComprehensiveDocument,
} from "../api/client";
import type {
  AuthorizedCategory,
  BrowseDocumentItem,
  RelatedDocumentItem,
} from "../types";
import { DOC_TYPE_GROUPS, groupCategories } from "./categoryGroups";
import { getDocTypeGroupKey, getDocTypeIcon } from "./categoryIcons";
import { DOC_TYPE_LABELS, formatVnDate } from "./documentDisplay";
import { STATUS_LABELS } from "./effectivityLabels";

export interface SelectedBrowserDoc {
  id: string;
  title: string;
  document_number: string | null;
  doc_type: string;
  issuing_body: string | null;
  source_format: string;
}

export interface DocumentBrowserProps {
  accessToken?: string;
  mode: "single" | "multi";
  searchLabel: string;
  docTypeLabel?: string;
  placeholder?: string;
  categories?: AuthorizedCategory[];
  initialCategoryId?: string;
  docType?: string;
  onDocTypeChange?: (value: string) => void;
  selectedIds: string[];
  maxSelection?: number;
  // L29: documents already chosen on the other side cannot be picked again.
  excludedIds?: string[];
  relatedSourceId?: string;
  relatedSourceLabel?: string;
  includeExpired?: boolean;
  onIncludeExpiredChange?: (next: boolean) => void;
  hideIncludeExpiredToggle?: boolean;
  onSelect: (doc: SelectedBrowserDoc) => void;
}

const BROWSE_PAGE_SIZE = 15;

function errorMessage(caught: unknown, fallback: string): string {
  return caught instanceof Error ? caught.message : fallback;
}

function isAbortError(caught: unknown): boolean {
  return caught instanceof DOMException
    ? caught.name === "AbortError"
    : caught instanceof Error && caught.name === "AbortError";
}

function fromBrowseItem(item: BrowseDocumentItem): SelectedBrowserDoc {
  return {
    id: item.id,
    title: item.title,
    document_number: item.document_number ?? null,
    doc_type: item.doc_type,
    issuing_body: item.issuing_body ?? null,
    source_format: "pdf",
  };
}

function fromComprehensiveDoc(doc: ComprehensiveDocument): SelectedBrowserDoc {
  return {
    id: doc.document_id,
    title: doc.display_title ?? doc.title,
    document_number: doc.document_number ?? null,
    doc_type: doc.doc_type,
    issuing_body: doc.issuing_body ?? null,
    source_format: doc.source_format ?? "pdf",
  };
}

export function DocumentBrowser({
  accessToken,
  mode,
  searchLabel,
  docTypeLabel = "Loại văn bản",
  placeholder = "Số hiệu, tiêu đề hoặc từ khóa (ví dụ: trục xuất, 55/2021/TT-BCA)",
  categories,
  initialCategoryId = "",
  docType: controlledDocType,
  onDocTypeChange,
  selectedIds,
  maxSelection = 20,
  excludedIds = [],
  relatedSourceId,
  relatedSourceLabel,
  includeExpired: controlledIncludeExpired,
  onIncludeExpiredChange,
  hideIncludeExpiredToggle = false,
  onSelect,
}: DocumentBrowserProps) {
  const [query, setQuery] = useState("");
  const [localDocType, setLocalDocType] = useState("");
  const [categoryId, setCategoryId] = useState(initialCategoryId);
  const [localIncludeExpired, setLocalIncludeExpired] = useState(false);
  const includeExpired =
    controlledIncludeExpired !== undefined ? controlledIncludeExpired : localIncludeExpired;
  const setIncludeExpired = (next: boolean) => {
    if (onIncludeExpiredChange) onIncludeExpiredChange(next);
    else setLocalIncludeExpired(next);
  };

  const [browseItems, setBrowseItems] = useState<BrowseDocumentItem[] | null>(null);
  const [browseTotal, setBrowseTotal] = useState(0);
  const [browseLoading, setBrowseLoading] = useState(false);

  const [searchResults, setSearchResults] = useState<ComprehensiveDocument[] | undefined>();
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string>();

  const [relatedItems, setRelatedItems] = useState<RelatedDocumentItem[] | null>(null);
  const [relatedLoading, setRelatedLoading] = useState(false);
  const [relatedError, setRelatedError] = useState<string>();

  const browseControllerRef = useRef<AbortController | null>(null);
  const relatedControllerRef = useRef<AbortController | null>(null);
  const searchSeqRef = useRef(0);

  const effectiveDocType = controlledDocType !== undefined ? controlledDocType : localDocType;

  useEffect(() => {
    if (initialCategoryId !== undefined) {
      setCategoryId(initialCategoryId);
    }
  }, [initialCategoryId]);

  const setDocTypeValue = (next: string) => {
    if (onDocTypeChange) {
      onDocTypeChange(next);
    } else {
      setLocalDocType(next);
    }
  };

  const loadBrowsePage = useCallback(
    async (offset: number, append: boolean) => {
      if (!accessToken) return;
      browseControllerRef.current?.abort();
      const controller = new AbortController();
      browseControllerRef.current = controller;
      setBrowseLoading(true);
      try {
        const res = await browseDocuments(accessToken, {
          q: query.trim() || undefined,
          category_id: categoryId ? [categoryId] : undefined,
          doc_type: effectiveDocType ? [effectiveDocType] : undefined,
          limit: BROWSE_PAGE_SIZE,
          offset,
          include_expired: includeExpired,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        if (!Array.isArray(res?.items)) {
          // Graceful no-op when running against minimal mock backends without /documents/browse.
          if (!append) {
            setBrowseItems(null);
            setBrowseTotal(0);
          }
          return;
        }
        setBrowseTotal(typeof res.total === "number" ? res.total : res.items.length);
        setBrowseItems((prev) => (append && prev ? [...prev, ...res.items] : res.items));
      } catch (caught) {
        if (controller.signal.aborted || isAbortError(caught)) return;
        if (!append) {
          setBrowseItems(null);
          setBrowseTotal(0);
        }
      } finally {
        if (browseControllerRef.current === controller) {
          browseControllerRef.current = null;
          setBrowseLoading(false);
        }
      }
    },
    [accessToken, categoryId, effectiveDocType, includeExpired, query],
  );

  // Auto-load browsable document catalog on mount and filter changes (debounced for typing).
  useEffect(() => {
    if (!accessToken) {
      setBrowseItems(null);
      setBrowseTotal(0);
      return undefined;
    }
    const timer = window.setTimeout(() => {
      void loadBrowsePage(0, false);
    }, query.trim() ? 220 : 0);
    return () => {
      window.clearTimeout(timer);
      browseControllerRef.current?.abort();
    };
  }, [accessToken, categoryId, effectiveDocType, query, loadBrowsePage]);

  useEffect(() => {
    setRelatedItems(null);
    setRelatedError(undefined);
    return () => {
      relatedControllerRef.current?.abort();
    };
  }, [relatedSourceId]);

  async function handleSearchSubmit(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!accessToken || !trimmed) return;
    // L16: ignore stale responses so the same query always yields the same result
    // even when a browse-page request or an older search resolves later.
    browseControllerRef.current?.abort();
    const seq = ++searchSeqRef.current;
    setSearching(true);
    setSearchError(undefined);
    try {
      const response = await runComprehensiveSearch(accessToken, {
        q: trimmed,
        mode: "keywords",
        channels: ["exact"],
        display: includeExpired ? "all" : "default",
        include_expired: includeExpired,
        view: "documents",
        page_size: 12,
        clauses_per_document: 1,
        ...(effectiveDocType ? { doc_types: [effectiveDocType] } : {}),
        ...(categoryId ? { category_ids: [categoryId] } : {}),
      });
      if (seq !== searchSeqRef.current) return;
      setSearchResults(response.documents ?? []);
      setBrowseItems(null);
    } catch (caught) {
      if (seq !== searchSeqRef.current) return;
      setSearchError(errorMessage(caught, "Không tìm kiếm được văn bản."));
    } finally {
      if (seq === searchSeqRef.current) setSearching(false);
    }
  }

  async function handleLoadRelated() {
    if (!accessToken || !relatedSourceId) return;
    relatedControllerRef.current?.abort();
    const controller = new AbortController();
    relatedControllerRef.current = controller;
    setRelatedLoading(true);
    setRelatedError(undefined);
    try {
      const res = await listRelatedDocuments(accessToken, relatedSourceId, {
        limit: 10,
        include_expired: includeExpired,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setRelatedItems(Array.isArray(res?.items) ? res.items : []);
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught)) return;
      setRelatedError(errorMessage(caught, "Không tải được danh sách văn bản liên quan."));
    } finally {
      if (relatedControllerRef.current === controller) {
        relatedControllerRef.current = null;
        setRelatedLoading(false);
      }
    }
  }

  const limitReached = mode === "multi" && selectedIds.length >= maxSelection;
  const showingSearchResults = searchResults !== undefined;
  // L29: the document chosen on the other comparison side is not offered again.
  const excluded = new Set(excludedIds);
  const visibleRelated = (relatedItems ?? []).filter((item) => !excluded.has(item.id));
  const visibleSearch = (searchResults ?? []).filter(
    (doc) => !excluded.has(doc.document_id),
  );
  const visibleBrowse = (browseItems ?? []).filter((item) => !excluded.has(item.id));

  return (
    <div className="doc-browser">
      <form
        className="doc-browser-controls"
        onSubmit={(event) => {
          void handleSearchSubmit(event);
        }}
        role="search"
      >
        <label className="field-label">
          {searchLabel}
          <input
            autoComplete="off"
            onChange={(event) => {
              setQuery(event.target.value);
              if (!event.target.value.trim()) {
                setSearchResults(undefined);
                setSearchError(undefined);
              }
            }}
            placeholder={placeholder}
            type="search"
            value={query}
          />
        </label>
        <label className="field-label">
          {docTypeLabel}
          <select
            onChange={(event) => {
              setDocTypeValue(event.target.value);
              setSearchResults(undefined);
            }}
            value={effectiveDocType}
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
        {categories && categories.length > 0 && (
          <label className="field-label">
            Danh mục
            <select
              onChange={(event) => {
                setCategoryId(event.target.value);
                setSearchResults(undefined);
              }}
              value={categoryId}
            >
              <option value="">Tất cả danh mục</option>
              {groupCategories(categories).map((group) => (
                <optgroup key={group.key} label={group.label}>
                  {group.items.map((cat) => (
                    <option key={cat.id} value={cat.id}>
                      {cat.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
        )}
        <button
          className="secondary-button"
          disabled={searching || !accessToken || !query.trim()}
          type="submit"
        >
          {searching ? "Đang tìm…" : "Tìm văn bản"}
        </button>
        {!hideIncludeExpiredToggle && (
          <label className="checkbox-inline">
            <input
              checked={includeExpired}
              onChange={(event) => {
                setIncludeExpired(event.target.checked);
                setSearchResults(undefined);
              }}
              type="checkbox"
            />
            <span>Bao gồm văn bản đã hết hiệu lực</span>
          </label>
        )}
      </form>

      {searchError && (
        <p className="status-pill status-danger" role="alert">
          {searchError}
        </p>
      )}

      {relatedSourceId && (
        <div className="doc-browser-related">
          <div className="doc-browser-related-head">
            <span>
              Gợi ý các văn bản cùng chủ đề / có dẫn chiếu với{" "}
              <strong>{relatedSourceLabel || "văn bản đã chọn"}</strong>
            </span>
            <button
              className="secondary-button"
              disabled={relatedLoading || !accessToken}
              onClick={() => void handleLoadRelated()}
              type="button"
            >
              <Sparkles aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              {relatedLoading ? "Đang gợi ý…" : "Gợi ý văn bản liên quan"}
            </button>
          </div>
          {relatedError && (
            <p className="status-pill status-danger" role="alert">
              {relatedError}
            </p>
          )}
          {relatedItems && visibleRelated.length === 0 && (
            <p className="evidence-meta">Chưa tìm thấy văn bản liên quan khác trong phạm vi được phép.</p>
          )}
          {relatedItems && visibleRelated.length > 0 && (
            <ul className="compare-picker-results">
              {visibleRelated.map((item) => {
                const isSelected = selectedIds.includes(item.id);
                const disabled = mode === "multi" && (isSelected || limitReached);
                return (
                  <li key={item.id}>
                    <button
                      className="compare-pick-option"
                      data-selected={isSelected ? "true" : undefined}
                      disabled={disabled}
                      onClick={() => onSelect(fromBrowseItem(item))}
                      type="button"
                    >
                      <strong>
                        {item.document_number || item.title}
                        {isSelected ? " (Đã chọn)" : ""}
                      </strong>
                      {item.document_number && item.document_number !== item.title && (
                        <span>{item.title}</span>
                      )}
                      <small className="doc-browser-type-line" data-group={getDocTypeGroupKey(item.doc_type)}>
                        {(() => {
                          const TypeIcon = getDocTypeIcon(item.doc_type);
                          return <TypeIcon aria-hidden="true" className="doc-type-inline-icon" size={13} strokeWidth={1.85} />;
                        })()}
                        <span>
                          {DOC_TYPE_LABELS[item.doc_type] ?? item.doc_type}
                          {item.relation_reason ? ` · ${item.relation_reason}` : ""}
                        </span>
                      </small>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {showingSearchResults && (
        <>
          <div className="doc-browser-toolbar">
            <span>Kết quả tìm kiếm theo nội dung &amp; số hiệu ({visibleSearch.length})</span>
            <button
              className="link-button"
              onClick={() => setSearchResults(undefined)}
              type="button"
            >
              Quay lại danh sách kho văn bản
            </button>
          </div>
          {visibleSearch.length === 0 ? (
            <p className="evidence-meta">
              Không tìm thấy văn bản phù hợp trong phạm vi được phép.
            </p>
          ) : (
            <ul className="compare-picker-results">
              {visibleSearch.map((doc) => {
                const isSelected = selectedIds.includes(doc.document_id);
                const disabled = mode === "multi" && (isSelected || limitReached);
                return (
                  <li key={doc.document_id}>
                    <button
                      className="compare-pick-option"
                      data-selected={isSelected ? "true" : undefined}
                      disabled={disabled}
                      onClick={() => onSelect(fromComprehensiveDoc(doc))}
                      type="button"
                    >
                      <strong>
                        {doc.document_number || doc.display_title || doc.title}
                        {isSelected ? " (Đã chọn)" : ""}
                      </strong>
                      {doc.document_number && doc.document_number !== (doc.display_title || doc.title) && (
                        <span>{doc.display_title || doc.title}</span>
                      )}
                      <small className="doc-browser-type-line" data-group={getDocTypeGroupKey(doc.doc_type)}>
                        {(() => {
                          const TypeIcon = getDocTypeIcon(doc.doc_type);
                          return <TypeIcon aria-hidden="true" className="doc-type-inline-icon" size={13} strokeWidth={1.85} />;
                        })()}
                        <span>
                          {DOC_TYPE_LABELS[doc.doc_type] ?? doc.doc_type}
                          {doc.issuing_body ? ` · ${doc.issuing_body}` : ""}
                        </span>
                      </small>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}

      {!showingSearchResults && browseItems !== null && (
        <>
          <div className="doc-browser-toolbar">
            <span>
              {browseLoading && browseItems.length === 0
                ? "Đang tải danh sách văn bản…"
                : `Kho văn bản được phép: hiển thị ${visibleBrowse.length}/${browseTotal} văn bản`}
            </span>
          </div>
          {visibleBrowse.length === 0 ? (
            <p className="evidence-meta">
              Không có văn bản nào khớp bộ lọc hiện tại. Hãy thử từ khóa hoặc bấm &ldquo;Tìm văn bản&rdquo; để tìm sâu theo nội dung điều khoản.
            </p>
          ) : (
            <div className="doc-browser-list" role="region" aria-label="Danh sách văn bản có thể chọn">
              {visibleBrowse.map((item) => {
                const isSelected = selectedIds.includes(item.id);
                const disabled = mode === "multi" && (isSelected || limitReached);
                return (
                  <button
                    className="doc-browser-item"
                    data-selected={isSelected ? "true" : undefined}
                    disabled={disabled}
                    key={item.id}
                    onClick={() => onSelect(fromBrowseItem(item))}
                    type="button"
                  >
                    <span className="doc-browser-item-main">
                      <span className="doc-browser-item-head">
                        <strong>
                          {item.document_number || item.title}
                          {isSelected ? " (Đã chọn)" : ""}
                        </strong>
                        <span className="tag doc-type-tag" data-group={getDocTypeGroupKey(item.doc_type)}>
                          {(() => {
                            const TypeIcon = getDocTypeIcon(item.doc_type);
                            return <TypeIcon aria-hidden="true" className="doc-type-inline-icon" size={12} strokeWidth={1.9} />;
                          })()}
                          <span>{DOC_TYPE_LABELS[item.doc_type] ?? item.doc_type}</span>
                        </span>
                        {item.effective_status &&
                          (item.effective_status === "suspended" ||
                            item.effective_status === "repealed" ||
                            item.effective_status === "replaced") && (
                            <span className="tag">
                              {STATUS_LABELS[item.effective_status] ?? item.effective_status}
                            </span>
                          )}
                      </span>
                      {item.document_number && item.document_number !== item.title && (
                        <span className="doc-browser-item-title">{item.title}</span>
                      )}
                      <span className="doc-browser-item-meta">
                        {[
                          item.issuing_body,
                          item.publication_date
                            ? `Ban hành ${formatVnDate(item.publication_date)}`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          )}
          {visibleBrowse.length < browseTotal && (
            <div>
              <button
                className="secondary-button"
                disabled={browseLoading}
                onClick={() => void loadBrowsePage(browseItems?.length ?? 0, true)}
                type="button"
              >
                {browseLoading
                  ? "Đang tải thêm…"
                  : `Tải thêm (${browseTotal - visibleBrowse.length} văn bản còn lại)`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
