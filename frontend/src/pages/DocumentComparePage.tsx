import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Copy, GitCompareArrows, Sparkles } from "lucide-react";

import {
  ApiRequestError,
  compareDocuments,
  getDocumentVersions,
  listAuthorizedCategories,
  summarizeComparison,
} from "../api/client";
import { CompareDiffView } from "../components/CompareDiffView";
import { DocumentBrowser } from "../components/DocumentBrowser";
import { formatStructuralKeyVi, formatVnDate } from "../components/documentDisplay";
import { EffectivityBadges } from "../components/EffectivityBadges";
import type {
  AuthorizedCategory,
  ChangeSignalsView,
  CompareMode,
  ComparePreset,
  CompareRequest,
  CompareResponse,
  ComparisonItem,
  DocumentMeta,
  DocumentSide,
  DocumentVersionsResponse,
  RelatedAmendmentDocument,
  SideView,
  SummarizeFallbackReason,
  SummarizeResponse,
} from "../types";
import {
  COMPARE_AMENDMENT_ACTION_LABELS,
  COMPARE_KIND_LABELS,
  COMPARE_MODE_LABELS,
} from "../types";

/**
 * "So sánh văn bản": three selection modes on top of the ACL-safe C2 comparison API.
 * Everything shown is read-only evidence — the deterministic engine produces the diff,
 * the optional AI summary is explicitly requested and always labeled, and every result
 * carries the reference disclaimer. No legal data is ever modified from this page.
 */

export interface DocumentComparePageProps {
  accessToken?: string;
  /** Quick access from SearchPage/DocumentCard: one document preselected as side A. */
  preset?: ComparePreset;
}

/** Document metadata carried from the picker (source_format drives OpenOriginalButton). */
interface PickedDocument {
  id: string;
  title: string;
  document_number: string | null;
  doc_type: string;
  issuing_body: string | null;
  source_format: string;
}

const MODE_ORDER: CompareMode[] = ["versions", "amendment_pair", "cross_document"];

const FALLBACK_REASON_LABELS: Record<SummarizeFallbackReason, string> = {
  no_changes: "Không có thay đổi nội dung để tóm tắt.",
  ai_not_configured: "Máy chủ chưa cấu hình mô hình AI cho tác vụ tóm tắt.",
  ai_timeout: "Mô hình AI phản hồi quá lâu; đã dùng kết quả xác định.",
  ai_unavailable: "Không gọi được mô hình AI; đã dùng kết quả xác định.",
  ai_error: "Mô hình AI trả lỗi; đã dùng kết quả xác định.",
  ai_output_rejected: "Kết quả AI không đạt kiểm tra căn cứ; đã dùng kết quả xác định.",
  ai_disabled_by_classification: "Tóm tắt AI cục bộ đang tắt theo giới hạn độ mật (chỉ hiển thị đối chiếu xác định).",
};

const IMPACT_FILTER_LABELS = {
  all: "Tất cả",
  high: "Thay đổi cốt lõi (số liệu, thời hạn, nghĩa vụ)",
};
const COMPARE_RENDER_BATCH = 40;

function metaToPick(meta: DocumentMeta): PickedDocument {
  // The versions/preset payloads carry no source_format; "pdf" is the repo default and
  // a wrong guess degrades gracefully inside OpenOriginalButton (tab → download).
  return {
    id: meta.id,
    title: meta.title,
    document_number: meta.document_number,
    doc_type: meta.doc_type,
    issuing_body: meta.issuing_body,
    source_format: "pdf",
  };
}

function errorMessage(caught: unknown): string {
  return caught instanceof Error ? caught.message : "Mất kết nối tới máy chủ. Hãy thử lại.";
}

/** Browsable + searchable picker over the ALLOWED store for one comparison side. */
function DocumentPicker({
  accessToken,
  label,
  categories,
  docType,
  onDocTypeChange,
  onPick,
  selectedId,
  relatedSourceId,
  relatedSourceLabel,
  excludedIds = [],
}: {
  accessToken?: string;
  label: string;
  categories?: AuthorizedCategory[];
  docType: string;
  onDocTypeChange: (value: string) => void;
  onPick: (document: PickedDocument) => void;
  selectedId?: string;
  relatedSourceId?: string;
  relatedSourceLabel?: string;
  excludedIds?: string[];
}) {
  return (
    <div className="compare-picker">
      <DocumentBrowser
        accessToken={accessToken}
        categories={categories}
        docType={docType}
        docTypeLabel="Loại văn bản"
        excludedIds={excludedIds}
        mode="single"
        onDocTypeChange={onDocTypeChange}
        onSelect={onPick}
        placeholder="Số hiệu hoặc từ khóa"
        relatedSourceId={relatedSourceId}
        relatedSourceLabel={relatedSourceLabel}
        searchLabel={label}
        selectedIds={selectedId ? [selectedId] : []}
      />
    </div>
  );
}

function sideCitation(doc: DocumentSide, side: SideView | null): string {
  if (!side) return "không có nội dung tương ứng";
  // L28: internal keys are never shown even when the API sent no citation label.
  const label = side.citation_label || formatStructuralKeyVi(side.structural_key) || "Đoạn văn";
  const pages = side.page_start == null
    ? ""
    : side.page_end != null && side.page_end > side.page_start
      ? `, trang ${side.page_start}–${side.page_end}`
      : `, trang ${side.page_start}`;
  return `${doc.document_number ?? doc.title} — ${label}${pages} (phiên bản ${doc.version_number})`;
}

function signalReportText(signals: ChangeSignalsView): string {
  const parts: string[] = [];
  if (signals.deadlines_changed.length > 0) {
    parts.push(`thời hạn: ${signals.deadlines_changed.map((span) => span.raw_text).join(", ")}`);
  }
  if (signals.amounts_changed.length > 0) {
    parts.push(`mức tiền/số lượng: ${signals.amounts_changed.map((span) => span.raw_text).join(", ")}`);
  }
  if (signals.dates_changed.length > 0) {
    parts.push(`ngày: ${signals.dates_changed
      .map(([day, month, year]) =>
        `${String(day).padStart(2, "0")}/${String(month).padStart(2, "0")}/${year}`)
      .join(", ")}`);
  }
  const changedNumbers = signals.numbers_changed ?? [];
  if (changedNumbers.length > 0) {
    parts.push(`số liệu: ${changedNumbers.join(", ")}`);
  }
  if (signals.modality_shifted) parts.push("thay đổi mức độ bắt buộc/cho phép/cấm");
  if (signals.exception_changed) parts.push("thay đổi ngoại lệ");
  return parts.join("; ");
}

function quoteBlock(text: string | null): string {
  if (!text) return "> (không có nội dung)";
  return text.split("\n").map((line) => `> ${line}`).join("\n");
}

function articleScope(articles: string[]): string {
  return articles.map((value, i) =>
    (i ? "Vế B" : "Vế A") + (value ? " · Điều " + value : " · Toàn văn")
  ).join(" — ");
}

/** Plain-text Markdown report: document numbers, Điều/Khoản labels and pages of both sides. */
function buildMarkdownReport(
  result: CompareResponse,
  items: ComparisonItem[],
  ai: SummarizeResponse | undefined,
  filters: { onlyChanges: boolean; impactFilter: "all" | "high"; articles: string[] },
): string {
  const summary = result.summary;
  const lines: string[] = [
    "# Báo cáo đối chiếu văn bản",
    "",
    `- Chế độ: ${COMPARE_MODE_LABELS[result.mode]}`,
    `- Ngày đối chiếu: ${formatVnDate(result.as_of_date) ?? result.as_of_date}`,
    `- Vế A: ${[result.left_doc.document_number, result.left_doc.title].filter(Boolean).join(" — ")} (phiên bản ${result.left_doc.version_number})`,
    `- Vế B: ${[result.right_doc.document_number, result.right_doc.title].filter(Boolean).join(" — ")} (phiên bản ${result.right_doc.version_number})`,
    `- Bộ lọc khi sao chép: ${filters.onlyChanges ? "chỉ điểm thay đổi" : "tất cả các mục"}${filters.impactFilter === "high" ? ", chỉ tác động cốt lõi" : ""}`,
    `- Tổng số mục: ${summary.total_items} — Chỉ có ở vế B: ${summary.added}; Chỉ có ở vế A: ${summary.removed}; Sửa đổi: ${summary.modified}; Đổi vị trí/số Điều: ${summary.moved_or_renumbered}; Không đổi: ${summary.unchanged}`,
    `- Thay đổi tác động cốt lõi (thời hạn/con số/nghĩa vụ – cấm đoán): ${summary.high_impact_changes}`,
  ];
  if (filters.articles.some(Boolean)) {
    lines.push(articleScope(filters.articles));
  }
  if (result.mode !== "versions" && !summary.explicit_amendment_links) {
    lines.push("Khác biệt về nội dung không xác nhận việc sửa đổi hoặc bãi bỏ.");
  }
  if (summary.explicit_amendment_links > 0) {
    lines.push(`- Căn chỉnh theo liên kết sửa đổi đã duyệt: ${summary.explicit_amendment_links}`);
  }
  lines.push("", `## Các mục đối chiếu (${items.length})`, "");
  items.forEach((item, index) => {
    const label = item.left?.citation_label || item.right?.citation_label
      || item.left?.structural_key || item.right?.structural_key || "Đoạn văn";
    lines.push(`### ${index + 1}. [${COMPARE_KIND_LABELS[item.change_kind]}] ${label}`);
    if (item.alignment_method) {
      const alignment = item.alignment_method === "semantic_lexical"
        && item.change_kind === "moved_or_renumbered"
        ? "Khớp nội dung — đổi số hiệu"
        : item.alignment_method === "explicit_amendment"
          ? "Liên kết sửa đổi đã duyệt"
          : item.alignment_method === "structural_key"
            ? "Khớp số Điều"
            : "Khớp nội dung";
      lines.push(`- Phương pháp căn chỉnh: ${alignment}`);
    }
    if (item.change_kind === "moved_or_renumbered" && item.content_also_modified) {
      lines.push("- Ghi chú: đổi vị trí/số Điều kèm sửa nội dung");
    }
    lines.push(`- Vế A: ${sideCitation(result.left_doc, item.left)}`);
    lines.push(`- Vế B: ${sideCitation(result.right_doc, item.right)}`);
    const signals = signalReportText(item.signals);
    if (signals) lines.push(`- Tín hiệu thay đổi: ${signals}`);
    if (item.amendment_link) {
      const action = item.amendment_link.action
        ? COMPARE_AMENDMENT_ACTION_LABELS[item.amendment_link.action] ?? item.amendment_link.action
        : "sửa đổi";
      const from = item.amendment_link.valid_from
        ? ` — hiệu lực từ ${formatVnDate(item.amendment_link.valid_from) ?? item.amendment_link.valid_from}`
        : "";
      lines.push(`- Liên kết sửa đổi đã duyệt: ${action}${from}`);
      if (item.amendment_link.source_quote) {
        lines.push(`  > «${item.amendment_link.source_quote}»`);
      }
    }
    lines.push("- Nguyên văn vế A:", quoteBlock(item.left?.text_original ?? null));
    lines.push("- Nguyên văn vế B:", quoteBlock(item.right?.text_original ?? null));
    lines.push("");
  });
  if (ai) {
    lines.push("## Tóm tắt thay đổi cốt lõi", "");
    lines.push(ai.mode_used === "ai"
      ? "Tóm tắt tham khảo từ AI — đã đối chiếu số liệu với căn cứ"
      : `Tóm tắt xác định (không dùng AI)${ai.reason ? ` — ${FALLBACK_REASON_LABELS[ai.reason] ?? ai.reason}` : ""}`);
    if (ai.executive_summary) lines.push("", ai.executive_summary);
    for (const change of ai.key_changes) {
      const status = change.status === "verified" ? "đã đối chiếu căn cứ" : "CẦN THẨM ĐỊNH";
      lines.push(`- ${change.point} [${status}]`);
      if (change.check_notes.length > 0) {
        lines.push(`  - Ghi chú kiểm tra: ${change.check_notes.join("; ")}`);
      }
    }
    lines.push("");
  }
  if (summary.deterministic_highlights.length > 0) {
    lines.push("## Điểm nhấn xác định", "");
    for (const highlight of summary.deterministic_highlights) lines.push(`- ${highlight}`);
    lines.push("");
  }
  lines.push(result.disclaimer);
  return lines.join("\n");
}

export function DocumentComparePage({ accessToken, preset }: DocumentComparePageProps) {
  const [mode, setMode] = useState<CompareMode>(preset?.mode ?? "versions");
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [leftPick, setLeftPick] = useState<PickedDocument>();
  const [rightPick, setRightPick] = useState<PickedDocument>();
  const [leftDocType, setLeftDocType] = useState("");
  const [rightDocType, setRightDocType] = useState("");
  const [versions, setVersions] = useState<DocumentVersionsResponse>();
  const [versionsError, setVersionsError] = useState<string>();
  const [leftVersionId, setLeftVersionId] = useState("");
  const [rightVersionId, setRightVersionId] = useState("");
  const [articles, setArticles] = useState(["", ""]);
  const [asOfDate, setAsOfDate] = useState("");
  const [onlyChanges, setOnlyChanges] = useState(true);
  const [impactFilter, setImpactFilter] = useState<"all" | "high">("all");
  const [displayMode, setDisplayMode] = useState<"side_by_side" | "inline">("side_by_side");
  const [result, setResult] = useState<CompareResponse>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [errorHint, setErrorHint] = useState<string>();
  // The summary is tied to the comparison_id of the result that was on screen when the
  // user asked for it (NOT aiResult.response.comparison_id — the server recomputes and
  // issues a fresh UUID per request). It renders only while that tie still matches.
  const [aiResult, setAiResult] =
    useState<{ comparisonId: string; response: SummarizeResponse }>();
  const [aiBusy, setAiBusy] = useState(false);
  const [aiError, setAiError] = useState<string>();
  const [copied, setCopied] = useState(false);
  const [copyMessage, setCopyMessage] = useState<string>();
  const [renderedCount, setRenderedCount] = useState(COMPARE_RENDER_BATCH);

  // Stale-response guards (review fix round 1): every selection change bumps the
  // sequence and aborts in-flight requests; a response may populate state only if its
  // captured sequence is still current and its own controller was not aborted.
  const requestSeq = useRef(0);
  const compareController = useRef<AbortController | null>(null);
  const aiController = useRef<AbortController | null>(null);

  const resetOutputs = useCallback(() => {
    requestSeq.current += 1;
    compareController.current?.abort();
    compareController.current = null;
    aiController.current?.abort();
    aiController.current = null;
    setResult(undefined);
    setAiResult(undefined);
    setError(undefined);
    setErrorHint(undefined);
    setAiError(undefined);
    setBusy(false);
    setAiBusy(false);
    setCopied(false);
    setCopyMessage(undefined);
    setRenderedCount(COMPARE_RENDER_BATCH);
  }, []);

  // Unmount: abort everything and invalidate any pending response so no state update
  // can leak after the page is gone (logout/tab switch unmounts it).
  useEffect(() => () => {
    requestSeq.current += 1;
    compareController.current?.abort();
    aiController.current?.abort();
  }, []);

  useEffect(() => {
    if (!accessToken) {
      setCategories([]);
      return undefined;
    }
    const controller = new AbortController();
    listAuthorizedCategories(accessToken, { signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted && Array.isArray(items)) {
          setCategories(items);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setCategories([]);
      });
    return () => controller.abort();
  }, [accessToken]);

  // Quick-access preset: resolve the preselected document id(s) to metadata.
  useEffect(() => {
    if (!preset || !accessToken) return undefined;
    setArticles(["", ""]);
    setMode(preset.mode);
    resetOutputs();
    let active = true;
    void (async () => {
      if (preset.leftDocumentId) {
        try {
          const response = await getDocumentVersions(accessToken, preset.leftDocumentId);
          if (!active) return;
          setLeftPick(metaToPick(response.document));
          if (preset.mode !== "cross_document") {
            setVersions(response);
            setRightVersionId(response.versions[0]?.id ?? "");
            setLeftVersionId(response.versions[1]?.id ?? response.versions[0]?.id ?? "");
          }
        } catch (caught) {
          if (active) setError(errorMessage(caught));
        }
      }
      if (preset.rightDocumentId && preset.mode !== "versions") {
        try {
          const response = await getDocumentVersions(accessToken, preset.rightDocumentId);
          if (active) setRightPick(metaToPick(response.document));
        } catch {
          // The right side can always be picked manually.
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [preset, accessToken, resetOutputs]);

  // Versions of the left document (versions + amendment_pair modes).
  useEffect(() => {
    if (!accessToken || !leftPick || mode === "cross_document") return undefined;
    if (versions?.document.id === leftPick.id) return undefined;
    let active = true;
    setVersionsError(undefined);
    getDocumentVersions(accessToken, leftPick.id)
      .then((response) => {
        if (!active) return;
        setVersions(response);
        // Default: newest (current) version on side B, the previous one on side A.
        setRightVersionId(response.versions[0]?.id ?? "");
        setLeftVersionId(response.versions[1]?.id ?? response.versions[0]?.id ?? "");
      })
      .catch((caught) => {
        if (active) setVersionsError(errorMessage(caught));
      });
    return () => {
      active = false;
    };
  }, [accessToken, leftPick, mode, versions]);

  const versionList = versions && leftPick && versions.document.id === leftPick.id
    ? versions.versions
    : [];
  const related: RelatedAmendmentDocument[] =
    mode === "amendment_pair" && versions && leftPick && versions.document.id === leftPick.id
      ? versions.related_amendment_documents
      : [];

  function changeMode(next: CompareMode) {
    setArticles(["", ""]);
    setMode(next);
    resetOutputs();
    if (next === "versions") setRightPick(undefined);
  }

  function pickLeft(document: PickedDocument) {
    setArticles(["", ""]);
    setLeftPick(document);
    setVersions(undefined);
    setLeftVersionId("");
    setRightVersionId("");
    if (mode !== "cross_document") setRightPick(undefined);
    resetOutputs();
  }

  function pickRight(document: PickedDocument) {
    setArticles(["", ""]);
    setRightPick(document);
    resetOutputs();
  }

  /** One-click suggestion: place the original on side A, the amending document on B. */
  function pickRelated(entry: RelatedAmendmentDocument) {
    setArticles(["", ""]);
    const picked = metaToPick(entry);
    if (entry.directions.includes("amends_this_document")) {
      setRightPick(picked);
    } else if (leftPick) {
      // The picked document amends this one: swap so the original stays on side A.
      setRightPick(leftPick);
      setLeftPick(picked);
      setVersions(undefined);
      setLeftVersionId("");
      setRightVersionId("");
    }
    resetOutputs();
  }

  const buildPayload = useCallback((): CompareRequest | undefined => {
    if (!leftPick) return undefined;
    const rightId = mode === "versions" ? leftPick.id : rightPick?.id;
    if (!rightId) return undefined;
    return {
      mode,
      left_document_id: leftPick.id,
      right_document_id: rightId,
      left_version_id: mode === "versions" ? leftVersionId || null : null,
      right_version_id: mode === "versions" ? rightVersionId || null : null,
      as_of_date: asOfDate || null,
      // The full pair list is fetched once; the toolbar filters client-side so toggling
      // is instant and the reading order (and summary counts) stay stable.
      only_changes: false,
      include_embeddings: true,
      ...(articles[0] && { left_article: articles[0] }),
      ...(articles[1] && { right_article: articles[1] }),
    };
  }, [mode, leftPick, rightPick, leftVersionId, rightVersionId, asOfDate, articles]);

  const canCompare = Boolean(
    accessToken && leftPick && !busy && (
      mode === "versions"
        ? versionList.length >= 2 && leftVersionId && rightVersionId
          && leftVersionId !== rightVersionId
        : rightPick && rightPick.id !== leftPick.id
    ),
  );

  async function runCompare() {
    const payload = buildPayload();
    if (!accessToken || !payload) return;
    resetOutputs();
    const seq = requestSeq.current;
    const controller = new AbortController();
    compareController.current = controller;
    setBusy(true);
    try {
      const response = await compareDocuments(accessToken, payload, { signal: controller.signal });
      // A selection change (or unmount) bumped the sequence: this response belongs to
      // an old selection and must never populate state.
      if (seq !== requestSeq.current || controller.signal.aborted) return;
      setResult(response);
    } catch (caught) {
      // Aborted requests (selection change/unmount) are silent, never an error banner.
      if (seq !== requestSeq.current || controller.signal.aborted) return;
      if (caught instanceof ApiRequestError) {
        setError(caught.message);
        const hint = caught.details?.hint;
        if (typeof hint === "string") setErrorHint(hint);
      } else {
        setError(errorMessage(caught));
      }
    } finally {
      if (seq === requestSeq.current && compareController.current === controller) {
        setBusy(false);
        compareController.current = null;
      }
    }
  }

  async function runSummarize() {
    const payload = buildPayload();
    if (!accessToken || !payload || !result) return;
    // Identity tie: remember which on-screen comparison this summary was requested for.
    const comparisonId = result.comparison_id;
    const seq = requestSeq.current;
    aiController.current?.abort();
    const controller = new AbortController();
    aiController.current = controller;
    setAiBusy(true);
    setAiError(undefined);
    setAiResult(undefined);
    try {
      const response = await summarizeComparison(accessToken, payload, { signal: controller.signal });
      if (seq !== requestSeq.current || controller.signal.aborted) return;
      setAiResult({ comparisonId, response });
    } catch (caught) {
      if (seq !== requestSeq.current || controller.signal.aborted) return;
      if (caught instanceof ApiRequestError) {
        const hint = caught.details?.hint;
        setAiError(typeof hint === "string" ? `${caught.message} ${hint}` : caught.message);
      } else {
        setAiError(errorMessage(caught));
      }
    } finally {
      if (seq === requestSeq.current && aiController.current === controller) {
        setAiBusy(false);
        aiController.current = null;
      }
    }
  }

  // The AI block (and the report's AI section) only renders when the stored tie still
  // matches the current result — a summary for comparison A can never appear under B.
  const aiForCurrentResult = aiResult && result && aiResult.comparisonId === result.comparison_id
    ? aiResult.response
    : undefined;

  const visibleItems = (result?.items ?? []).filter((item) =>
    (!onlyChanges || item.change_kind !== "unchanged")
    && (impactFilter === "all" || item.impact_level === "high"));

  useEffect(() => {
    setRenderedCount(COMPARE_RENDER_BATCH);
  }, [onlyChanges, impactFilter, result?.comparison_id]);

  const displayedItems = visibleItems.slice(0, renderedCount);
  const remainingCount = Math.max(0, visibleItems.length - displayedItems.length);

  function ensureItemRendered(key: string) {
    const idx = visibleItems.findIndex((item) => item.item_key === key);
    if (idx >= 0 && idx + 1 > renderedCount) {
      setRenderedCount(idx + 1);
      window.requestAnimationFrame(() => {
        const el = document.getElementById(`compare-item-${key}`);
        if (el && typeof el.scrollIntoView === "function") {
          el.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      });
    }
  }

  function copyReport() {
    if (!result) return;
    const text = buildMarkdownReport(result, visibleItems, aiForCurrentResult, { onlyChanges, impactFilter, articles });
    const report = (ok: boolean) => {
      setCopied(ok);
      setCopyMessage(ok
        ? "Đã sao chép báo cáo Markdown"
        : "Không thể sao chép tự động. Hãy thử lại hoặc sao chép thủ công.");
    };
    const fallback = () => {
      const focused = document.activeElement;
      const field = document.createElement("textarea");
      field.value = text;
      field.readOnly = true;
      field.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
      document.body.append(field);
      field.select();
      try {
        report(typeof document.execCommand === "function" && document.execCommand("copy"));
      } catch {
        report(false);
      } finally {
        field.remove();
        if (focused instanceof HTMLElement) focused.focus({ preventScroll: true });
      }
    };
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(text).then(() => report(true)).catch(fallback);
    } else {
      fallback();
    }
  }

  const leftSourceFormat = leftPick?.source_format ?? "pdf";
  // In versions mode both sides are the same picked document, so they share its format.
  const rightSourceFormat = mode === "versions"
    ? leftSourceFormat
    : rightPick?.source_format ?? "pdf";

  return (
    <div className="compare-page">
      {!accessToken && (
        <p className="status-pill status-warning" role="status">
          Đăng nhập để so sánh văn bản trong phạm vi được phép.
        </p>
      )}

      <fieldset className="compare-modes">
        <legend>Chế độ so sánh</legend>
        {MODE_ORDER.map((value) => (
          <label className="compare-mode-option" key={value}>
            <input
              checked={mode === value}
              name="compare-mode"
              onChange={() => changeMode(value)}
              type="radio"
            />
            <span>{COMPARE_MODE_LABELS[value]}</span>
          </label>
        ))}
      </fieldset>

      <section aria-label="Chọn văn bản so sánh" className="compare-selection admin-card">
        {mode === "versions" && (
          <>
            <DocumentPicker
              accessToken={accessToken}
              categories={categories}
              docType={leftDocType}
              label="Văn bản cần so sánh phiên bản"
              onDocTypeChange={setLeftDocType}
              onPick={pickLeft}
              selectedId={leftPick?.id}
            />
            {leftPick && versionList.length === 0 && !versionsError && (
              <p className="evidence-meta" role="status">Đang tải danh sách phiên bản…</p>
            )}
            {versionsError && (
              <p className="status-pill status-danger" role="alert">{versionsError}</p>
            )}
            {leftPick && versionList.length === 1 && (
              <p className="evidence-meta">
                Văn bản này chỉ có một phiên bản đã duyệt và kiểm chứng nguồn trong kho;
                không thể so sánh phiên bản.
              </p>
            )}
            {versionList.length >= 2 && (
              <div className="compare-version-row">
                <label className="field-label">
                  Phiên bản cũ (vế A)
                  <select
                    onChange={(event) => {
                      setLeftVersionId(event.target.value);
                      resetOutputs();
                    }}
                    value={leftVersionId}
                  >
                    {versionList.map((version) => (
                      <option key={version.id} value={version.id}>
                        Phiên bản {version.version_number} ({version.is_current ? "hiện hành" : "đã thay thế"})
                        {version.publication_date
                          ? ` — ban hành ${formatVnDate(version.publication_date)}`
                          : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field-label">
                  Phiên bản mới (vế B)
                  <select
                    onChange={(event) => {
                      setRightVersionId(event.target.value);
                      resetOutputs();
                    }}
                    value={rightVersionId}
                  >
                    {versionList.map((version) => (
                      <option key={version.id} value={version.id}>
                        Phiên bản {version.version_number} ({version.is_current ? "hiện hành" : "đã thay thế"})
                        {version.publication_date
                          ? ` — ban hành ${formatVnDate(version.publication_date)}`
                          : ""}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {leftVersionId && leftVersionId === rightVersionId && versionList.length >= 2 && (
              <p className="evidence-meta">Hai vế đang chọn cùng một phiên bản; hãy chọn hai phiên bản khác nhau.</p>
            )}
          </>
        )}

        {mode === "amendment_pair" && (
          <>
            <DocumentPicker
              accessToken={accessToken}
              categories={categories}
              docType={leftDocType}
              label="Văn bản gốc (vế A)"
              onDocTypeChange={setLeftDocType}
              onPick={pickLeft}
              selectedId={leftPick?.id}
            />
            {related.length > 0 && (
              <div aria-label="Văn bản sửa đổi/bổ sung liên kết" className="compare-related" role="group">
                <p className="evidence-meta">
                  Văn bản sửa đổi/bổ sung/thay thế đã duyệt, liên kết với văn bản gốc:
                </p>
                <ul>
                  {related.map((entry) => (
                    <li key={entry.id}>
                      <button
                        className="secondary-button"
                        data-selected={rightPick?.id === entry.id ? "true" : undefined}
                        onClick={() => pickRelated(entry)}
                        type="button"
                      >
                        {entry.document_number ?? entry.title}
                        {" — "}
                        {entry.actions.map((action) =>
                          COMPARE_AMENDMENT_ACTION_LABELS[action] ?? action).join(", ")}
                      </button>
                      <small>
                        {entry.title}
                        {entry.directions.includes("amended_by_this_document")
                          && !entry.directions.includes("amends_this_document")
                          ? " (văn bản gốc đã chọn sửa đổi văn bản này — hai vế sẽ đổi chỗ)"
                          : ""}
                      </small>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <DocumentPicker
              accessToken={accessToken}
              categories={categories}
              docType={rightDocType}
              label="Văn bản sửa đổi/bổ sung (vế B) — chọn thủ công"
              onDocTypeChange={setRightDocType}
              onPick={pickRight}
              excludedIds={leftPick ? [leftPick.id] : []}
              selectedId={rightPick?.id}
            />
          </>
        )}

        {mode === "cross_document" && (
          <div className="compare-cross-pickers">
            <DocumentPicker
              accessToken={accessToken}
              categories={categories}
              docType={leftDocType}
              label="Văn bản vế A"
              onDocTypeChange={setLeftDocType}
              onPick={pickLeft}
              selectedId={leftPick?.id}
            />
            <DocumentPicker
              accessToken={accessToken}
              categories={categories}
              docType={rightDocType}
              label="Văn bản vế B"
              onDocTypeChange={setRightDocType}
              onPick={pickRight}
              relatedSourceId={leftPick?.id}
              relatedSourceLabel="vế A"
              excludedIds={leftPick ? [leftPick.id] : []}
              selectedId={rightPick?.id}
            />
          </div>
        )}

        {leftPick && (
          <p className="compare-picked" data-side="left">
            Vế A: <strong>{leftPick.document_number ?? leftPick.title}</strong>{leftPick.document_number && " — " + leftPick.title}
          </p>
        )}
        {mode !== "versions" && rightPick && (
          <p className="compare-picked" data-side="right">
            Vế B: <strong>{rightPick.document_number ?? rightPick.title}</strong>{rightPick.document_number && " — " + rightPick.title}
          </p>
        )}
        {mode !== "versions" && leftPick && rightPick && leftPick.id === rightPick.id && (
          <p className="evidence-meta">Hai vế đang chọn cùng một văn bản; hãy chọn hai văn bản khác nhau.</p>
        )}

        <div className="compare-run-row">
          {articles.map((value, index) => (
            <label key={index} className="field-label">
              Số điều vế {index === 0 ? "A" : "B"}
              <input
                value={value}
                placeholder="Toàn văn"
                maxLength={6}
                onChange={(event) => {
                  const next = event.target.value.trim();
                  if (!/^([0-9]{1,5}[a-zA-ZđĐ]?)?$/.test(next)) return;
                  setArticles(articles.map((old, i) => i === index ? next : old));
                  resetOutputs();
                }}
              />
            </label>
          ))}
          <label className="field-label">
            Hiệu lực tại ngày
            <input
              onChange={(event) => {
                setAsOfDate(event.target.value);
                resetOutputs();
              }}
              type="date"
              value={asOfDate}
            />
          </label>
          <button
            className="primary-button"
            disabled={!canCompare}
            onClick={() => void runCompare()}
            type="button"
          >
            <GitCompareArrows aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            {busy ? "Đang so sánh…" : "So sánh"}
          </button>
        </div>
      </section>

      {error && (
        <p className="status-pill status-danger" role="alert">
          {error}
          {errorHint && !error.includes(errorHint) ? ` ${errorHint}` : ""}
        </p>
      )}
      {busy && <p className="chat-progress" role="status">Đang so sánh…</p>}

      {result && (
        <section aria-label="Kết quả so sánh" aria-live="polite" className="compare-result">
          <div className="compare-result-head">
            <div className="compare-result-doc" data-side="left">
              <strong>{result.left_doc.document_number ?? result.left_doc.title}</strong>
              {result.left_doc.document_number && <span>{result.left_doc.title}</span>}
              <small>Phiên bản {result.left_doc.version_number}</small>
              {result.left_doc.has_ocr && (
                <span className="tag tag-warning">OCR (từ bản scan)</span>
              )}
              <EffectivityBadges view={result.left_doc.effectivity} />
            </div>
            <span className="compare-vs">so với</span>
            <div className="compare-result-doc" data-side="right">
              <strong>{result.right_doc.document_number ?? result.right_doc.title}</strong>
              {result.right_doc.document_number && <span>{result.right_doc.title}</span>}
              <small>Phiên bản {result.right_doc.version_number}</small>
              {result.right_doc.has_ocr && (
                <span className="tag tag-warning">OCR (từ bản scan)</span>
              )}
              <EffectivityBadges view={result.right_doc.effectivity} />
            </div>
          </div>

          {articles.some(Boolean) && <p>{articleScope(articles)}</p>}

          {(result.left_doc.has_ocr ||
            result.right_doc.has_ocr ||
            result.items.some((item) => item.left?.ocr || item.right?.ocr)) && (
            <p className="compare-ocr-warning notice-box" role="note">
              Cảnh báo OCR: Một hoặc cả hai văn bản sử dụng nội dung nhận dạng từ bản scan (OCR)
              nên có thể có sai khác nhỏ về ký tự hoặc định dạng; vui lòng kiểm tra lại bằng bản
              PDF gốc trước khi kết luận.
            </p>
          )}

          <div aria-label="Tổng hợp kết quả so sánh" className="compare-summary-cards" role="group">
            <div className="compare-count-card" data-kind="added">
              <strong>{result.summary.added}</strong>
              <span>Chỉ có ở vế B</span>
            </div>
            <div className="compare-count-card" data-kind="removed">
              <strong>{result.summary.removed}</strong>
              <span>Chỉ có ở vế A</span>
            </div>
            <div className="compare-count-card" data-kind="modified">
              <strong>{result.summary.modified}</strong>
              <span>Sửa đổi</span>
            </div>
            <div className="compare-count-card" data-kind="moved_or_renumbered">
              <strong>{result.summary.moved_or_renumbered}</strong>
              <span>Đổi vị trí/số Điều</span>
            </div>
            <div className="compare-count-card" data-kind="unchanged">
              <strong>{result.summary.unchanged}</strong>
              <span>Không đổi</span>
            </div>
          </div>

          {result.mode !== "versions" && !result.summary.explicit_amendment_links && (
            <p className="status-pill">Chưa có liên kết sửa đổi được duyệt giữa các mục đang so sánh.
              Khác biệt về nội dung không xác nhận việc sửa đổi hoặc bãi bỏ.</p>
          )}
          {result.summary.high_impact_changes > 0 && (
            <p className="status-pill status-warning" role="status">
              {result.summary.high_impact_changes} điểm thay đổi về thời hạn / con số /
              nghĩa vụ – cấm đoán. Cần đối chiếu kỹ trước khi áp dụng.
            </p>
          )}
          <p className="evidence-meta">
            Tổng số mục đối chiếu: {result.summary.total_items}
            {result.summary.explicit_amendment_links > 0
              ? `; ${result.summary.explicit_amendment_links} cặp căn chỉnh theo liên kết sửa đổi đã duyệt`
              : ""}
            ; hiệu lực tính tại ngày {formatVnDate(result.as_of_date) ?? result.as_of_date}.
          </p>
          {result.summary.deterministic_highlights.length > 0 && (
            <details className="compare-highlights-block" open>
              <summary>
                Điểm nhấn xác định ({result.summary.deterministic_highlights.length})
              </summary>
              <ul className="compare-highlights">
                {result.summary.deterministic_highlights.map((highlight, index) => (
                  <li key={index}>{highlight}</li>
                ))}
              </ul>
            </details>
          )}

          <div aria-label="Bộ lọc kết quả so sánh" className="compare-toolbar" role="group">
            <label className="fact-chip compare-only-changes">
              <input
                checked={onlyChanges}
                onChange={(event) => setOnlyChanges(event.target.checked)}
                type="checkbox"
              />
              <span>Chỉ xem điểm thay đổi</span>
            </label>
            <label className="field-label">
              Mức tác động
              <select
                onChange={(event) => setImpactFilter(event.target.value as "all" | "high")}
                value={impactFilter}
              >
                <option value="all">{IMPACT_FILTER_LABELS.all}</option>
                <option value="high">{IMPACT_FILTER_LABELS.high}</option>
              </select>
            </label>
            <div aria-label="Chế độ hiển thị" className="compare-display-switch" role="group">
              <button
                aria-pressed={displayMode === "side_by_side"}
                className={displayMode === "side_by_side"
                  ? "secondary-button active" : "secondary-button"}
                onClick={() => setDisplayMode("side_by_side")}
                type="button"
              >
                Song song (2 cột)
              </button>
              <button
                aria-pressed={displayMode === "inline"}
                className={displayMode === "inline"
                  ? "secondary-button active" : "secondary-button"}
                onClick={() => setDisplayMode("inline")}
                type="button"
              >
                Gộp dòng (Inline)
              </button>
            </div>
            <button
              className="secondary-button"
              onClick={copyReport}
              type="button"
            >
              {copied
                ? <Check aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                : <Copy aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />}
              {copied ? "Đã sao chép" : "Sao chép báo cáo đối chiếu (Markdown)"}
            </button>
            <span role="status">{copyMessage}</span>
          </div>

          {visibleItems.length === 0 ? (
            <p className="compare-empty">
              {result.items.length === 0
                ? "Không có nội dung đã duyệt để so sánh giữa hai bên."
                : "Không có mục nào khớp bộ lọc hiện tại."}
            </p>
          ) : (
            <>
              <CompareDiffView
                accessToken={accessToken}
                displayMode={displayMode}
                items={displayedItems}
                leftDoc={result.left_doc}
                leftSourceFormat={leftSourceFormat}
                rightDoc={result.right_doc}
                rightSourceFormat={rightSourceFormat}
              />
              {remainingCount > 0 && (
                <div className="compare-load-more" role="status">
                  <span className="evidence-meta">
                    Đang hiển thị {displayedItems.length} / {visibleItems.length} mục đối chiếu.
                  </span>
                  <div className="compare-load-more-actions">
                    <button
                      className="secondary-button"
                      onClick={() =>
                        setRenderedCount((count) => Math.min(visibleItems.length, count + COMPARE_RENDER_BATCH))}
                      type="button"
                    >
                      Xem thêm {Math.min(COMPARE_RENDER_BATCH, remainingCount)} mục
                    </button>
                    <button
                      className="secondary-button"
                      onClick={() => setRenderedCount(visibleItems.length)}
                      type="button"
                    >
                      Hiển thị tất cả ({visibleItems.length})
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {result && (
        <section aria-label="Tóm tắt thay đổi cốt lõi bằng AI" className="compare-ai admin-card">
          <h2>Tóm tắt thay đổi cốt lõi bằng AI</h2>
          <button
            className="primary-button"
            disabled={aiBusy || !accessToken}
            onClick={() => void runSummarize()}
            type="button"
          >
            <Sparkles aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            {aiBusy ? "Đang tóm tắt…" : "Tóm tắt bằng AI"}
          </button>
          {aiBusy && (
            <p className="chat-progress" role="status">
              Đang tóm tắt… có thể mất tới một phút.
            </p>
          )}
          {aiError && <p className="status-pill status-danger" role="alert">{aiError}</p>}
          {aiForCurrentResult && (
            <div className="compare-ai-result">
              {aiForCurrentResult.mode_used === "ai" ? (
                <p className="compare-ai-label" data-mode="ai">
                  Tóm tắt tham khảo từ AI — đã đối chiếu số liệu với căn cứ
                </p>
              ) : (
                <p className="compare-ai-label" data-mode="fallback">
                  Tóm tắt xác định (không dùng AI)
                  {aiForCurrentResult.reason
                    ? ` — ${FALLBACK_REASON_LABELS[aiForCurrentResult.reason] ?? aiForCurrentResult.reason}`
                    : ""}
                </p>
              )}
              {aiForCurrentResult.summary_status === "needs_review" && (
                <span className="tag compare-review-tag" data-status="needs_review">
                  Cần thẩm định
                </span>
              )}
              {aiForCurrentResult.executive_summary && (
                <p className="compare-ai-summary">{aiForCurrentResult.executive_summary}</p>
              )}
              {aiForCurrentResult.key_changes.length > 0 && (
                <ul className="compare-ai-points">
                  {aiForCurrentResult.key_changes.map((change, index) => (
                    <li key={index}>
                      <span>{change.point}</span>{" "}
                      <span className="tag compare-review-tag" data-status={change.status}>
                        {change.status === "verified" ? "Đã đối chiếu căn cứ" : "Cần thẩm định"}
                      </span>
                      {change.check_notes.length > 0 && (
                        <small className="compare-ai-notes">
                          {" "}({change.check_notes.join("; ")})
                        </small>
                      )}
                      {change.item_keys.length > 0 && (
                        <small className="compare-ai-items">
                          {change.item_keys.map((key, keyIndex) => (
                            <a
                              href={`#compare-item-${key}`}
                              key={key}
                              onClick={() => ensureItemRendered(key)}
                            >
                              {keyIndex > 0 ? ", " : " "}[{formatStructuralKeyVi(key) || key}]
                            </a>
                          ))}
                        </small>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {aiForCurrentResult.mode_used === "deterministic_fallback"
                && aiForCurrentResult.deterministic_highlights.length > 0 && (
                <ul className="compare-highlights">
                  {aiForCurrentResult.deterministic_highlights.map((highlight, index) => (
                    <li key={index}>{highlight}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}