import { memo, useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { BookOpen, CalendarDays, ChevronDown, ChevronLeft, ChevronRight, Plus, Search, Send, SlidersHorizontal } from "lucide-react";
import {
  ApiRequestError,
  cancelAgentTurn,
  cancelPageTextTask,
  clearMemory,
  createAgentSession,
  deleteAgentSession,
  deleteMemoryItem,
  deleteSessionFact,
  getMemoryPreferences,
  getPageTextTask,
  listAuthorizedCategories,
  listMemory,
  requestPageText,
  retryAgentTurn,
  runAgentTurn,
  searchDocuments,
  setMemoryPreferences,
  type MemoryItem,
  type SynthesisResult,
  type TurnPayload,
} from "../api/client";
import { AiInterpretation } from "../components/AiInterpretation";
import { ClassificationBanner } from "../components/ClassificationBadge";
import { DocumentCard } from "../components/DocumentCard";
import { FormattedClaimText } from "../components/FormattedClaimText";
import { GroupedCategoryPicker } from "../components/GroupedCategoryPicker";
import { PageTextPanel } from "../components/PageTextPanel";
import {
  detectPageTextIntent,
  type PageTextCandidateDoc,
  type PageTextEntryState,
} from "../components/pageTextIntent";
import { DOC_TYPE_GROUPS } from "../components/categoryGroups";
import {
  DOC_TYPE_LABELS,
  formatVnDate,
  fromAnswerDocument,
  fromEvidence,
  type DocView,
} from "../components/documentDisplay";
import { FactChips } from "../components/FactChips";
import { localDateISO } from "../localDate";
import { makeClientRequestId } from "../requestId";
import type { AuthorizedCategory, EvidenceRef, QueryResponse } from "../types";

interface Fact {
  key: string;
  value: string;
  status: "user_confirmed" | "extracted_unconfirmed" | "inferred_uncertain";
  dirty?: boolean;
}

interface EvidenceChatProps {
  accessToken?: string;
  isLoggingOut?: () => boolean;
  /** Optional: opens the document search page with the submitted question. */
  onViewAllResults?: (question: string) => void;
}

// Backend enum values shown to users in Vietnamese; unknown values fall back to the raw code.
const RESULT_STATUS_LABELS: Record<string, string> = {
  evidence_found: "đã tìm thấy căn cứ",
  conditional: "có căn cứ, cần đối chiếu điều kiện áp dụng",
  insufficient: "chưa đủ căn cứ",
  conflicting: "các căn cứ có điểm mâu thuẫn",
};
const CLAIM_STATUS_LABELS: Record<string, string> = {
  supported: "được nguồn hỗ trợ",
  conditional: "có điều kiện",
  needs_review: "cần rà soát",
  blocked: "không dùng được",
};
const COVERAGE_LABELS: Record<string, string> = {
  source_verified: "Nguồn",
  effective_checked: "Hiệu lực",
  applicability_checked: "Phạm vi áp dụng",
  claim_supported: "Căn cứ",
  transition_checked: "Chuyển tiếp",
  required_facts_complete: "Dữ kiện",
  scope_expansion: "Phạm vi tra cứu",
};
const COVERAGE_STATE_LABELS: Record<string, string> = {
  passed: "đạt",
  failed: "không đạt",
  unknown: "chưa xác định",
};

function newIdempotencyKey(): string {
  const cryptoApi = globalThis.crypto as Crypto | undefined;
  if (cryptoApi?.randomUUID) return cryptoApi.randomUUID();
  return `turn-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

/**
 * Facts come only from what the user typed (a document number, an Điều).  Nothing is
 * taken from the evidence: a number the user did not write must never become a search
 * condition, and a fact of an earlier question is not carried into a new one.
 */
function extractFactsFromQuestion(questionText: string, kept: Fact[]): Fact[] {
  const next: Fact[] = kept
    .filter((fact) => fact.status === "user_confirmed" && fact.value.trim())
    .map((fact) => ({ ...fact, dirty: false }));
  const docNum = questionText.match(/\b\d{1,4}\/\d{4}\/[A-ZĐa-zđ0-9-]+\b/)?.[0];
  if (docNum && !next.some((f) => f.key === "Số hiệu văn bản")) {
    next.push({ key: "Số hiệu văn bản", value: docNum, status: "extracted_unconfirmed" });
  }
  const articleMatch = questionText.match(/\bĐiều\s+\d+[a-zđ]?\b/i)?.[0];
  if (articleMatch && !next.some((f) => f.key === "Điều khoản")) {
    next.push({ key: "Điều khoản", value: articleMatch, status: "extracted_unconfirmed" });
  }
  return next;
}

function shortClauseLabel(label: string, number?: string | null): string {
  return number ? `${label}, ${number}` : label;
}

/** One question of the session with its own result; kept in RAM until logout. */
interface ChatEntry {
  id: string;
  question: string;
  autoOverview?: boolean;
  status: "loading" | "done" | "stopped" | "error";
  result?: QueryResponse;
  pageText?: PageTextEntryState;
  error?: string;
}

function settleStoppedEntry(entry: ChatEntry): ChatEntry {
  if (entry.pageText?.kind === "loading") {
    return { ...entry, status: "done", pageText: {
      kind: "error", candidate: entry.pageText.candidate,
      pageNumber: entry.pageText.pageNumber, message: "Đã dừng đọc trang PDF.",
    } };
  }
  return entry.status === "loading"
    ? { ...entry, status: "stopped", error: STOPPED_MESSAGE } : entry;
}

function uniqueCandidateDocs(evidence: EvidenceRef[], fallback?: PageTextEntryState): PageTextCandidateDoc[] {
  const byDoc = new Map<string, PageTextCandidateDoc>();
  for (const item of evidence) {
    if (!byDoc.has(item.document_id)) {
      byDoc.set(item.document_id, {
        document_id: item.document_id,
        document_version_id: item.document_version_id,
        title: item.title,
        document_number: item.document_number,
      });
    }
  }
  if (byDoc.size === 0 && fallback && "candidate" in fallback && fallback.candidate) {
    byDoc.set(fallback.candidate.document_id, fallback.candidate);
  }
  return Array.from(byDoc.values());
}

function sleepWithAbort(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

const SPLIT_WIDTH_KEY = "evidence-rag.chat.left-width";
const AUTO_AI_STORAGE_KEY = "evidence-rag.chat.auto-ai-overview";
const SPLIT_DEFAULT = 56;
const SPLIT_MIN = 28;
const SPLIT_MAX = 72;
const STOPPED_MESSAGE = "Đã dừng lượt tra cứu hiện tại.";
const EXPIRED_MESSAGE = "Căn cứ đã hết hạn hoặc kho văn bản đã thay đổi. Hãy tra cứu lại.";

function readStoredAutoAi(): boolean {
  try {
    if (window.localStorage.getItem(AUTO_AI_STORAGE_KEY) === "0") return false;
  } catch {
    // Ignore storage restrictions.
  }
  return true;
}

function clampSplit(value: number): number {
  return Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, value));
}

function readStoredSplit(): number {
  try {
    const raw = window.localStorage.getItem(SPLIT_WIDTH_KEY);
    const value = raw === null ? Number.NaN : Number(raw);
    return Number.isFinite(value) ? clampSplit(value) : SPLIT_DEFAULT;
  } catch {
    return SPLIT_DEFAULT;
  }
}

/** Below this width the two panes become two tabs. */
function useNarrow(query = "(max-width: 900px)"): boolean {
  const read = () =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia(query).matches
      : false;
  const [narrow, setNarrow] = useState(read);
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const media = window.matchMedia(query);
    const onChange = () => setNarrow(media.matches);
    onChange();
    media.addEventListener?.("change", onChange);
    return () => media.removeEventListener?.("change", onChange);
  }, [query]);
  return narrow;
}

function buildViews(result?: QueryResponse) {
  const evidence = result?.evidence ?? [];
  const labels = new Map<string, string>();
  for (const document of result?.documents ?? []) {
    for (const clause of document.clauses) {
      labels.set(clause.evidence_id, shortClauseLabel(clause.label, document.document_number));
    }
  }
  for (const item of evidence) {
    if (!labels.has(item.evidence_id)) {
      labels.set(item.evidence_id, shortClauseLabel(item.label, item.document_number));
    }
  }
  let documentViews: DocView[] = [];
  if (result) {
    if (result.documents && result.documents.length > 0) {
      const quotes = new Map(evidence.map((item) => [item.evidence_id, item.quote_exact]));
      documentViews = result.documents.map((document) =>
        fromAnswerDocument(document, quotes, labels));
    } else {
      documentViews = fromEvidence(evidence);
    }
  }
  const mainDocuments = documentViews.filter((document) => document.role !== "reference");
  const referenceDocuments = documentViews.filter((document) => document.role === "reference");
  return { evidence, clauseLabels: labels, documentViews, mainDocuments, referenceDocuments };
}

/** Card numbers [n] a sentence of the answer refers to (by document number or clause label). */
function citedNumbers(text: string, documents: DocView[], fallbackIdx?: number): number[] {
  const hits: number[] = [];
  const lower = text.toLowerCase();
  documents.forEach((document, index) => {
    const num = document.number?.trim().toLowerCase();
    const bareNum = num?.replace(/^0+/, "");
    if ((num && lower.includes(num)) || (bareNum && lower.includes(bareNum))) {
      hits.push(index + 1);
    }
  });
  if (hits.length > 0) return hits;
  documents.forEach((document, index) => {
    const matchedClause = document.clauses.some((clause) => {
      const label = clause.label?.trim().toLowerCase();
      return Boolean(label && label.length >= 5 && lower.includes(label));
    });
    if (matchedClause) hits.push(index + 1);
  });
  if (hits.length > 0) return hits;
  if (fallbackIdx !== undefined && fallbackIdx >= 0 && fallbackIdx < documents.length) {
    return [fallbackIdx + 1];
  }
  return hits;
}

function CiteLinks({ numbers, onCite }: { numbers: number[]; onCite: (n: number) => void }) {
  if (numbers.length === 0) return null;
  return (
    <span className="ai-cites">
      {numbers.map((n) => (
        <button
          aria-label={`Căn cứ ${n}`}
          className="ai-cite chat-cite"
          key={n}
          onClick={() => onCite(n)}
          type="button"
        >
          [{n}]
        </button>
      ))}
    </span>
  );
}

interface ChatTurnProps {
  entry: ChatEntry;
  selected: boolean;
  accessToken?: string;
  autoAiOverview: boolean;
  onSelect: (entryId: string) => void;
  onCite: (entryId: string, n: number) => void;
  onCiteEvidence: (entry: ChatEntry, evidenceId: string) => void;
  onExpired: (entry: ChatEntry) => void;
  onAiResultChange: (entryId: string, result: SynthesisResult | undefined) => void;
}

/** A question with its AI Overview + instant Tier 1 answer; selecting it shows sources on the right. */
const ChatTurn = memo(function ChatTurn({
  entry,
  selected,
  accessToken,
  autoAiOverview,
  onSelect,
  onCite: cite,
  onCiteEvidence,
  onExpired,
  onAiResultChange,
}: ChatTurnProps) {
  const onCite = (n: number) => cite(entry.id, n);
  const views = useMemo(() => buildViews(entry.result), [entry.result]);
  const { evidence, mainDocuments } = views;
  const result = entry.result;
  const answer = result?.answer ?? undefined;
  const [aiResult, setAiResult] = useState<SynthesisResult>();
  const hasAiOverview = Boolean(
    aiResult?.answer &&
      (aiResult.answer.status === "answered" || aiResult.answer.status === "partial"),
  );
  const handleAiResult = useCallback(
    (next: SynthesisResult | undefined) => {
      setAiResult(next);
      onAiResultChange(entry.id, next);
    },
    [entry.id, onAiResultChange],
  );
  const tier1Body = (
    <>
      <p className="answer-summary">
        <FormattedClaimText
          text={
            answer?.summary ??
            (evidence.length > 0
              ? `Tìm thấy ${views.documentViews.length} văn bản có nội dung liên quan; đọc trích dẫn nguyên văn ở khung kết quả.`
              : "Chưa tìm thấy căn cứ phù hợp trong phạm vi đã chọn.")
          }
        />
      </p>
      {answer && answer.points.length > 0 && (
        <ul className="answer-points">
          {answer.points.map((point, idx) => (
            <li key={point}>
              <FormattedClaimText text={point} />{" "}
              <CiteLinks numbers={citedNumbers(point, mainDocuments, idx)} onCite={onCite} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
  return (
    <article className="chat-turn" data-selected={selected} data-status={entry.status}>
      <button
        aria-pressed={selected}
        className="chat-turn-question message-user"
        onClick={() => onSelect(entry.id)}
        type="button"
      >
        {entry.question}
      </button>
      {entry.status === "loading" && (
        <p className="chat-progress" role="status">
          Đang tìm văn bản và điều khoản liên quan…
        </p>
      )}
      {entry.status === "stopped" && (
        <p className="chat-turn-stopped" role="status">{entry.error ?? STOPPED_MESSAGE}</p>
      )}
      {entry.status === "error" && (
        <p className="chat-turn-error">Chưa có kết quả cho câu hỏi này. Xem chi tiết ở khung bên phải.</p>
      )}
      {entry.status === "done" && entry.pageText && (
        <section aria-label={selected ? "Nội dung trang PDF" : undefined} className="answer-panel chat-answer">
          <p className="answer-summary">
            {entry.pageText.kind === "ready"
              ? `Trang PDF ${entry.pageText.response.page_number}/${entry.pageText.response.total_pages} — ${
                entry.pageText.response.verified
                  ? "Chữ đã trích xuất của trang"
                  : (entry.pageText.response.warning ?? "AI đọc từ ảnh trang — chưa đối chiếu thủ công")
              }`
              : entry.pageText.kind === "loading"
                ? `Đang đọc trang PDF ${entry.pageText.pageNumber}…`
                : entry.pageText.kind === "choose_doc"
                  ? `Cần chọn văn bản để đọc trang ${entry.pageText.pageNumber} ở khung bên phải.`
                  : entry.pageText.kind === "confirm_pdf_page"
                    ? `Cần xác nhận số trang PDF cho trang in ${entry.pageText.pageNumber}.`
                    : entry.pageText.kind === "error"
                      ? entry.pageText.message
                      : "Xem hướng dẫn đọc trang ở khung kết quả bên phải."}
          </p>
        </section>
      )}
      {entry.status === "done" && result && (
        <section
          aria-label={selected ? "Câu trả lời" : undefined}
          className="answer-panel chat-answer"
          data-outcome={answer?.outcome}
        >
          {mainDocuments.length > 0 && answer?.result_set_id && (
            <AiInterpretation
              accessToken={accessToken}
              autoRun={autoAiOverview && !result.ai_disabled_by_classification}
              compactInline
              key={answer.result_set_id}
              onCiteEvidence={(evId) => onCiteEvidence(entry, evId)}
              onExpired={() => onExpired(entry)}
              onResultChange={handleAiResult}
              resultSetId={answer.result_set_id}
            />
          )}
          {hasAiOverview ? (
            <details className="chat-tier1-details">
              <summary>Xem tóm tắt nhanh theo điều khoản gốc</summary>
              <div className="chat-tier1-body">{tier1Body}</div>
            </details>
          ) : (
            tier1Body
          )}
          {mainDocuments.length > 0 && (
            <p className="chat-cites">
              <span className="evidence-meta">Căn cứ:</span>{" "}
              <CiteLinks
                numbers={mainDocuments.map((_, index) => index + 1)}
                onCite={onCite}
              />
            </p>
          )}
        </section>
      )}
    </article>
  );
});

export function EvidenceChat({
  accessToken, onViewAllResults, isLoggingOut,
}: EvidenceChatProps) {
  const [question, setQuestion] = useState("");
  const [submittedQuestion, setSubmittedQuestion] = useState<string>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [categoriesLoading, setCategoriesLoading] = useState(false);
  const [categoriesLoaded, setCategoriesLoaded] = useState(false);
  const [categoriesError, setCategoriesError] = useState<string>();
  const [scopeMode, setScopeMode] = useState<"ALL_AUTHORIZED" | "SELECTED">("ALL_AUTHORIZED");
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const filtersButton = useRef<HTMLButtonElement>(null);
  const [categoryPickerOpen, setCategoryPickerOpen] = useState(false);
  const [selectedDocType, setSelectedDocType] = useState("");
  const categoryScopeRef = useRef<HTMLDivElement | null>(null);
  const [asOfDate, setAsOfDate] = useState(localDateISO);
  const [includeExpired, setIncludeExpired] = useState(false);
  const [autoAiOverview, setAutoAiOverview] = useState(readStoredAutoAi);
  const [aiCitedDocIdsByEntry, setAiCitedDocIdsByEntry] = useState<Record<string, string[]>>({});
  const [sourceFilter, setSourceFilter] = useState<"all" | "ai_cited">("all");
  const [history, setHistory] = useState<ChatEntry[]>([]);
  const [selectedId, setSelectedId] = useState<string>();
  const [tab, setTab] = useState<"chat" | "results">("chat");
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const [leftPct, setLeftPct] = useState(readStoredSplit);
  const [cited, setCited] = useState<{ entryId: string; n: number; tick: number }>();
  const [docPage, setDocPage] = useState(1);
  const [docPageSize, setDocPageSize] = useState(8);
  const narrow = useNarrow();
  const splitRef = useRef<HTMLDivElement | null>(null);
  const messagesRef = useRef<HTMLDivElement | null>(null);
  const resultsScrollRef = useRef<HTMLDivElement | null>(null);
  const docListRef = useRef<HTMLDivElement | null>(null);
  const draggingRef = useRef(false);
  const entrySeq = useRef(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const abortRef = useRef<AbortController | null>(null);
  const sessionRef = useRef<{ id: string; token: string } | null>(null);
  const sessionEpoch = useRef(0);
  const memoryBusyRef = useRef(false);
  const dateManuallySet = useRef(false);
  const lastTurnRef = useRef<{ sessionId: string; turnId: string; payloadKey: string } | null>(null);
  const activePageTaskRef = useRef<{ taskId: string; token: string } | null>(null);
  const [memoryItems, setMemoryItems] = useState<MemoryItem[]>([]);
  const [prefsEnabled, setPrefsEnabled] = useState(false);
  const [defaultCategoryIds, setDefaultCategoryIds] = useState<string[]>([]);
  const [memoryBusy, setMemoryBusy] = useState(false);

  const effectiveToken = accessToken;

  useEffect(() => {
    if (!categoryPickerOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (categoryScopeRef.current && !categoryScopeRef.current.contains(event.target as Node)) {
        setCategoryPickerOpen(false);
      }
    };
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setCategoryPickerOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [categoryPickerOpen]);

  useEffect(() => {
    const refreshDefaultDate = () => {
      if (!dateManuallySet.current) setAsOfDate(localDateISO());
    };
    window.addEventListener("focus", refreshDefaultDate);
    const timer = window.setInterval(refreshDefaultDate, 60_000);
    return () => {
      window.removeEventListener("focus", refreshDefaultDate);
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    // End the RAM session of the previous login (or on unmount) so no memory outlives it.
    return () => {
      sessionEpoch.current += 1;
      const activeTask = activePageTaskRef.current;
      activePageTaskRef.current = null;
      if (activeTask) {
        void cancelPageTextTask(activeTask.token, activeTask.taskId).catch(() => undefined);
      }
      const owned = sessionRef.current;
      sessionRef.current = null;
      lastTurnRef.current = null;
      // Logout already purges all session memory on the server.
      if (owned && !isLoggingOut?.()) {
        void deleteAgentSession(owned.token, owned.id).catch(() => undefined);
      }
    };
  }, [accessToken, isLoggingOut]);

  useEffect(() => {
    abortRef.current?.abort();
    setMemoryItems([]);
    setPrefsEnabled(false);
    setDefaultCategoryIds([]);
    setScopeMode("ALL_AUTHORIZED");
    setSelectedCategories([]);
    setFiltersOpen(false);
    setCategoryPickerOpen(false);
    dateManuallySet.current = false;
    setAsOfDate(localDateISO());
    memoryBusyRef.current = false;
    setMemoryBusy(false);
    setQuestion("");
    setSubmittedQuestion(undefined);
    setFacts([]);
    setHistory([]);
    setSelectedId(undefined);
    setCited(undefined);
    setTab("chat");
    setError(undefined);
    setBusy(false);
  }, [accessToken]);

  useEffect(() => {
    try {
      window.localStorage.setItem(SPLIT_WIDTH_KEY, String(Math.round(leftPct * 10) / 10));
    } catch {
      /* layout preference only */
    }
  }, [leftPct]);

  useEffect(() => {
    const box = messagesRef.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [history]);

  useEffect(() => {
    if (!accessToken) {
      setCategories([]);
      setCategoriesLoading(false);
      setCategoriesError(undefined);
      return;
    }
    let active = true;
    const controller = new AbortController();
    setCategoriesLoading(true);
    setCategoriesError(undefined);
    listAuthorizedCategories(accessToken, { signal: controller.signal })
      .then((items) => {
        if (active && !controller.signal.aborted) {
          setCategories(items);
          setCategoriesLoaded(true);
          setCategoriesLoading(false);
        }
      })
      .catch((caught) => {
        if (active && !controller.signal.aborted) {
          setCategories([]);
          setCategoriesLoading(false);
          setCategoriesError(
            caught instanceof Error
              ? caught.message
              : "Không thể tải phạm vi danh mục được phép.",
          );
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [accessToken]);

  const selectedEntry = history.find((entry) => entry.id === selectedId);
  const result = selectedEntry?.status === "done" ? selectedEntry.result : undefined;
  const views = useMemo(() => buildViews(result), [result]);
  const { evidence, clauseLabels, mainDocuments, referenceDocuments } = views;
  const latestEntry = history[history.length - 1];
  const factsDirty = useMemo(() => facts.some((fact) => fact.dirty), [facts]);
  const answer = result?.answer ?? undefined;

  const docPageSizeRef = useRef(docPageSize);
  docPageSizeRef.current = docPageSize;
  const docPageRef = useRef(docPage);
  docPageRef.current = docPage;

  const recalculateDocPageSize = useCallback((allowGrow = true) => {
    const scrollEl = resultsScrollRef.current;
    if (!scrollEl || scrollEl.clientHeight <= 0) {
      setDocPageSize(Math.max(8, mainDocuments.length || 8));
      return;
    }
    const paneHeight = scrollEl.clientHeight;
    const listEl = docListRef.current;
    const scrollRect = scrollEl.getBoundingClientRect();
    const listRect = listEl?.getBoundingClientRect();
    const rawTopOffset =
      listRect && scrollRect.height > 0 && listRect.top >= scrollRect.top
        ? listRect.top - scrollRect.top + scrollEl.scrollTop
        : (listEl ? listEl.offsetTop : 88);
    const headerAllowance = Math.min(Math.max(48, rawTopOffset), Math.floor(paneHeight * 0.42));
    const budget = Math.max(140, paneHeight - headerAllowance - 20);
    const cards = listEl
      ? Array.from(listEl.querySelectorAll<HTMLElement>(":scope > .doc-card-slot"))
      : [];
    const currentSize = docPageSizeRef.current;
    const currentPage = docPageRef.current;
    let nextSize = currentSize;
    if (cards.length === 0) {
      const estimatedCardHeight = leftPct >= 52 ? 235 : 195;
      nextSize = Math.max(1, Math.floor(budget / estimatedCardHeight));
    } else {
      let usedHeight = 0;
      let fitCount = 0;
      for (const card of cards) {
        const h = card.getBoundingClientRect().height || card.offsetHeight || 190;
        const nextUsed = usedHeight + (fitCount > 0 ? 10 : 0) + h;
        if (fitCount > 0 && nextUsed > budget) {
          break;
        }
        usedHeight = nextUsed;
        fitCount += 1;
      }
      if (fitCount < cards.length) {
        nextSize = Math.max(1, fitCount);
      } else if (allowGrow) {
        const avgHeight = Math.max(145, usedHeight / cards.length);
        const remaining = budget - usedHeight;
        const extraFit = remaining > avgHeight + 20 ? Math.floor(remaining / (avgHeight + 12)) : 0;
        if (extraFit > 0 && cards.length < mainDocuments.length) {
          nextSize = Math.min(mainDocuments.length, cards.length + extraFit);
        } else if (cards.length >= mainDocuments.length && currentSize < mainDocuments.length) {
          nextSize = Math.max(1, cards.length);
        }
      }
    }
    if (nextSize !== currentSize) {
      const anchorOneBased =
        cited && cited.entryId === selectedEntry?.id
          ? cited.n
          : (Math.max(1, currentPage) - 1) * Math.max(1, currentSize) + 1;
      const maxPages = Math.max(1, Math.ceil(mainDocuments.length / nextSize));
      const nextTargetPage = Math.min(
        maxPages,
        Math.max(1, Math.floor((anchorOneBased - 1) / nextSize) + 1),
      );
      setDocPageSize(nextSize);
      if (nextTargetPage !== currentPage) {
        setDocPage(nextTargetPage);
      }
    }
  }, [cited, leftPct, mainDocuments.length, selectedEntry?.id]);

  useEffect(() => {
    setDocPage(1);
  }, [selectedEntry?.id]);

  useEffect(() => {
    recalculateDocPageSize(docPageRef.current === 1);
    const scrollEl = resultsScrollRef.current;
    let rafId: number | undefined;
    const scheduleRecalc = (allowGrow: boolean) => {
      if (rafId !== undefined) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        rafId = undefined;
        recalculateDocPageSize(allowGrow);
      });
    };
    const onResize = () => scheduleRecalc(true);
    const onToggle = () => scheduleRecalc(docPageRef.current === 1);
    window.addEventListener("resize", onResize);
    scrollEl?.addEventListener("toggle", onToggle, true);
    let observer: ResizeObserver | undefined;
    if (typeof ResizeObserver !== "undefined" && scrollEl) {
      observer = new ResizeObserver(() => scheduleRecalc(true));
      observer.observe(scrollEl);
    }
    return () => {
      if (rafId !== undefined) cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      scrollEl?.removeEventListener("toggle", onToggle, true);
      observer?.disconnect();
    };
  }, [recalculateDocPageSize, mainDocuments.length, narrow, tab]);

  const selectedAiCitedIds = useMemo(
    () => (selectedEntry ? new Set(aiCitedDocIdsByEntry[selectedEntry.id] ?? []) : new Set<string>()),
    [aiCitedDocIdsByEntry, selectedEntry],
  );
  const visibleMainDocuments = useMemo(() => {
    if (sourceFilter !== "ai_cited" || selectedAiCitedIds.size === 0) return mainDocuments;
    const filtered = mainDocuments.filter((doc) => selectedAiCitedIds.has(doc.key));
    return filtered.length > 0 ? filtered : mainDocuments;
  }, [mainDocuments, selectedAiCitedIds, sourceFilter]);

  useEffect(() => {
    setSourceFilter("all");
  }, [selectedEntry?.id]);

  const safeDocPageSize = Math.max(1, docPageSize);
  const totalDocPages = Math.max(1, Math.ceil(visibleMainDocuments.length / safeDocPageSize));
  const currentDocPage = Math.min(docPage, totalDocPages);
  const pageStartIndex = (currentDocPage - 1) * safeDocPageSize;
  const pagedMainDocuments = visibleMainDocuments.slice(
    pageStartIndex,
    pageStartIndex + safeDocPageSize,
  );

  useEffect(() => {
    if (docPage > totalDocPages) {
      setDocPage(totalDocPages);
    }
  }, [docPage, totalDocPages]);

  useEffect(() => {
    if (!cited) return;
    const targetPage = Math.min(
      totalDocPages,
      Math.max(1, Math.floor((cited.n - 1) / safeDocPageSize) + 1),
    );
    if (targetPage !== currentDocPage) {
      setDocPage(targetPage);
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      const target = document.getElementById(`chat-doc-${cited.entryId}-${cited.n}`);
      target?.scrollIntoView?.({ behavior: "smooth", block: "start" });
      target?.focus?.({ preventScroll: true });
    });
    const timer = window.setTimeout(
      () => setCited((current) => (current?.tick === cited.tick ? undefined : current)), 2600);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(timer);
    };
  }, [cited, currentDocPage, safeDocPageSize, totalDocPages]);

  const canSubmit =
    Boolean(effectiveToken) &&
    !busy &&
    !memoryBusy &&
    !categoriesLoading &&
    !categoriesError &&
    Boolean(question.trim()) &&
    (scopeMode !== "SELECTED" || selectedCategories.length > 0);

  async function ensureSession(token: string, signal: AbortSignal): Promise<string> {
    if (signal.aborted) throw new DOMException("Đã dừng", "AbortError");
    const owned = sessionRef.current;
    if (owned && owned.token === token) return owned.id;
    const epoch = sessionEpoch.current;
    // Once the server creates a session, retain the response long enough to
    // delete it if the user stopped or changed accounts in the meantime.
    const created = await createAgentSession(token);
    if (signal.aborted || epoch !== sessionEpoch.current) {
      void deleteAgentSession(token, created.session_id).catch(() => undefined);
      throw new DOMException("Đã dừng", "AbortError");
    }
    const existing = sessionRef.current;
    if (existing && existing.token === token) {
      void deleteAgentSession(token, created.session_id).catch(() => undefined);
      return existing.id;
    }
    sessionRef.current = { id: created.session_id, token };
    return created.session_id;
  }

  async function refreshMemory() {
    const owned = sessionRef.current;
    if (!owned) {
      setMemoryItems([]);
      setPrefsEnabled(false);
      setDefaultCategoryIds([]);
      return;
    }
    try {
      const [items, prefs] = await Promise.all([
        listMemory(owned.token, owned.id),
        getMemoryPreferences(owned.token, owned.id),
      ]);
      if (sessionRef.current?.id !== owned.id) return;
      setMemoryItems(items);
      setPrefsEnabled(prefs.enabled);
      setDefaultCategoryIds(prefs.default_category_ids);
    } catch (caught) {
      if (sessionRef.current?.id === owned.id && caught instanceof ApiRequestError && caught.status === 410) {
        sessionEpoch.current += 1;
        sessionRef.current = null;
        lastTurnRef.current = null;
        setMemoryItems([]);
        setPrefsEnabled(false);
        setDefaultCategoryIds([]);
        setFacts([]);
        memoryBusyRef.current = false;
        setMemoryBusy(false);
        setError("Phiên bộ nhớ đã hết hạn và dữ kiện tạm đã được xóa. Hãy kiểm tra rồi thử lại.");
      }
    }
  }

  async function executeTurn(
    token: string,
    payload: TurnPayload,
    controller: AbortController,
    retry: boolean,
  ): Promise<QueryResponse> {
    const payloadKey = JSON.stringify(payload);
    let attemptedSessionId: string | undefined;
    const attempt = async (): Promise<QueryResponse> => {
      const sessionId = await ensureSession(token, controller.signal);
      attemptedSessionId = sessionId;
      const previous = lastTurnRef.current;
      const onTurnId = (turnId: string) => {
        if (!controller.signal.aborted && abortRef.current === controller &&
            sessionRef.current?.id === sessionId) {
          lastTurnRef.current = { sessionId, turnId, payloadKey };
        }
      };
      if (retry && previous && previous.sessionId === sessionId && previous.payloadKey === payloadKey) {
        lastTurnRef.current = null;
        try {
          return await retryAgentTurn(token, sessionId, previous.turnId, {
            signal: controller.signal, idempotencyKey: newIdempotencyKey(), onTurnId,
          });
        } catch (caught) {
          // If the failed turn cannot be retried cleanly (not found, cancelled,
          // busy or server error), start a fresh turn instead of repeating the old failure.
          if (!(caught instanceof ApiRequestError) ||
              caught.status === 401 ||
              caught.status === 410 ||
              caught.status === 429 ||
              caught.code === "CLIENT_TIMEOUT" ||
              caught.code === "QUERY_TIMEOUT") {
            throw caught;
          }
        }
      }
      lastTurnRef.current = null;
      return runAgentTurn(token, sessionId, payload, {
        signal: controller.signal, idempotencyKey: newIdempotencyKey(), onTurnId,
      });
    };
    try {
      return await attempt();
    } catch (caught) {
      if (caught instanceof ApiRequestError && caught.status === 410 &&
          caught.code !== "RESULT_SET_EXPIRED" &&
          !controller.signal.aborted && abortRef.current === controller &&
          sessionRef.current?.id === attemptedSessionId) {
        sessionEpoch.current += 1;
        sessionRef.current = null;
        lastTurnRef.current = null;
        setMemoryItems([]);
        setPrefsEnabled(false);
        setDefaultCategoryIds([]);
        setFacts([]);
        throw new ApiRequestError(
          "Phiên bộ nhớ đã hết hạn và dữ kiện tạm đã được xóa. Hãy kiểm tra rồi thử lại.",
          410, "SESSION_EXPIRED",
        );
      }
      throw caught;
    }
  }

  const patchEntry = useCallback((id: string, patch: Partial<ChatEntry>) => {
    setHistory((prev) => prev.map((entry) => entry.id === id ? { ...entry, ...patch } : entry));
  }, []);

  function resetHistory() {
    setHistory([]);
    setSelectedId(undefined);
    setCited(undefined);
    setSubmittedQuestion(undefined);
  }

  const citeEntry = useCallback((entryId: string, n: number) => {
    setSelectedId(entryId);
    setTab("results");
    setCited({ entryId, n, tick: Date.now() });
  }, []);

  const citeByEvidenceId = useCallback(
    (targetEntry: ChatEntry, evidenceId: string) => {
      if (!targetEntry.result) return;
      const entryId = targetEntry.id;
      const docs = buildViews(targetEntry.result).mainDocuments;
      const idx = docs.findIndex((doc) =>
        doc.clauses.some((clause) => clause.key === evidenceId),
      );
      setSourceFilter("all");
      if (idx >= 0) {
        citeEntry(entryId, idx + 1);
      } else {
        setSelectedId(entryId);
        setTab("results");
      }
    },
    [citeEntry],
  );

  const selectEntry = useCallback((entryId: string) => {
    setSelectedId(entryId);
    setCited(undefined);
    if (narrow) setTab("results");
  }, [narrow]);

  const expireEntry = useCallback((entry: ChatEntry) => {
    lastTurnRef.current = null;
    patchEntry(entry.id, { status: "error", error: EXPIRED_MESSAGE, result: undefined });
    setQuestion(entry.question);
  }, [patchEntry]);

  const updateAiCitations = useCallback((entryId: string, next: SynthesisResult | undefined) => {
    const ids = (next?.answer?.documents ?? []).map((doc) => doc.document_id);
    setAiCitedDocIdsByEntry((prev) => ({ ...prev, [entryId]: ids }));
  }, []);

  function cancelQueuedPageRead() {
    const active = activePageTaskRef.current;
    activePageTaskRef.current = null;
    if (active) {
      void cancelPageTextTask(active.token, active.taskId).catch(() => undefined);
    }
  }

  async function fetchAndPollPageText(
    entryId: string,
    token: string,
    candidate: PageTextCandidateDoc,
    pageNumber: number,
    preferAi: boolean,
    controller: AbortController,
  ) {
    patchEntry(entryId, {
      status: "done",
      result: undefined,
      pageText: { kind: "loading", candidate, pageNumber },
      error: undefined,
    });
    setTab("results");
    let response = await requestPageText(
      token,
      candidate.document_id,
      candidate.document_version_id,
      { page_number: pageNumber, prefer_ai: preferAi, request_id: makeClientRequestId() },
      controller.signal,
    );
    if (abortRef.current !== controller || controller.signal.aborted) {
      if (response.task_id && (response.status === "queued" || response.status === "running")) {
        void cancelPageTextTask(token, response.task_id).catch(() => undefined);
      }
      return;
    }

    while ((response.status === "queued" || response.status === "running") && response.task_id) {
      activePageTaskRef.current = { taskId: response.task_id, token };
      patchEntry(entryId, {
        status: "done",
        pageText: { kind: "loading", candidate, pageNumber, response },
      });
      await sleepWithAbort(1000, controller.signal);
      if (abortRef.current !== controller || controller.signal.aborted) return;
      response = await getPageTextTask(token, response.task_id, controller.signal);
      if (abortRef.current !== controller || controller.signal.aborted) return;
    }

    if (activePageTaskRef.current?.taskId === response.task_id) {
      activePageTaskRef.current = null;
    }

    if (response.status === "ready") {
      patchEntry(entryId, {
        status: "done",
        pageText: { kind: "ready", candidate, response },
      });
      return;
    }
    const errMessage =
      response.status === "cancelled"
        ? "Đã hủy đọc trang PDF."
        : response.error_code === "PAGE_OUT_OF_RANGE"
          ? "Số trang PDF không hợp lệ hoặc vượt quá tổng số trang."
          : "Không thể đọc nội dung trang PDF lúc này.";
    patchEntry(entryId, {
      status: "done",
      pageText: { kind: "error", candidate, pageNumber, message: errMessage },
    });
  }

  async function selectPageTextCandidate(
    entryId: string,
    candidate: PageTextCandidateDoc,
    pageNumber: number,
    preferAi = false,
  ) {
    if (!effectiveToken) return;
    abortRef.current?.abort();
    cancelQueuedPageRead();
    setHistory((prev) => prev.map(settleStoppedEntry));
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    try {
      await fetchAndPollPageText(entryId, effectiveToken, candidate, pageNumber, preferAi, controller);
    } catch (caught) {
      if (abortRef.current !== controller || controller.signal.aborted) return;
      const message = caught instanceof Error ? caught.message : "Không thể đọc trang PDF lúc này.";
      patchEntry(entryId, {
        status: "done",
        pageText: { kind: "error", candidate, pageNumber, message },
      });
    } finally {
      if (abortRef.current === controller) setBusy(false);
    }
  }

  async function cancelActivePageTask(taskId: string) {
    if (!effectiveToken) return;
    if (activePageTaskRef.current?.taskId === taskId) {
      abortRef.current?.abort();
      cancelQueuedPageRead();
      setBusy(false);
      setHistory((prev) => prev.map(settleStoppedEntry));
    } else {
      void cancelPageTextTask(effectiveToken, taskId).catch(() => undefined);
    }
  }

  async function runQuery(
    textToRun: string, options: { retry?: boolean; entryId?: string } = {},
  ) {
    const clean = textToRun.trim();
    if (!clean) return;
    if (memoryBusyRef.current) return;
    if (!effectiveToken) {
      setError("Hãy đăng nhập tài khoản trước khi tra cứu.");
      return;
    }
    if (categoriesLoading || categoriesError) {
      setError("Chưa tải được phạm vi danh mục. Hãy thử lại sau.");
      return;
    }
    if (scopeMode === "SELECTED" && selectedCategories.length === 0) {
      setError("Hãy chọn ít nhất một danh mục trước khi tra cứu.");
      return;
    }
    setFiltersOpen(false);
    setCategoryPickerOpen(false);
    abortRef.current?.abort();
    cancelQueuedPageRead();
    const controller = new AbortController();
    abortRef.current = controller;
    // Facts belong to the question they were read from: re-running that question keeps
    // them (after the user edits or confirms one); a new question starts without any.
    const sameQuestion = clean === submittedQuestion;
    const sentFacts = sameQuestion ? facts : [];
    if (!sameQuestion) setFacts([]);
    setSubmittedQuestion(clean);
    entrySeq.current += 1;
    const entryId = options.entryId ?? `entry-${entrySeq.current}`;
    const replaced = options.entryId !== undefined;
    setHistory((prev) => {
      // Preserve unchanged turns so typing or submitting another question
      // doesn't re-render the entire history.
      const settled = prev.map((entry) => {
        const turn = settleStoppedEntry(entry);
        return turn.autoOverview ? { ...turn, autoOverview: false } : turn;
      });
      return replaced && settled.some((entry) => entry.id === entryId)
        ? settled.map((entry) => entry.id === entryId
          ? { ...entry, autoOverview: autoAiOverview, status: "loading" as const,
              error: undefined, result: undefined } : entry)
        : [...settled, { id: entryId, question: clean, autoOverview: autoAiOverview,
            status: "loading" as const }];
    });
    setSelectedId(entryId);
    setCited(undefined);
    setBusy(true);
    setError(undefined);
    try {
      const queryDate = dateManuallySet.current ? asOfDate : localDateISO();
      setAsOfDate(queryDate);
      const pageIntent = detectPageTextIntent(clean);
      if (pageIntent) {
        let candidates: PageTextCandidateDoc[] = [];
        if (pageIntent.docHint) {
          const searchRes = await searchDocuments(
            {
              q: pageIntent.docHint,
              pageSize: 5,
              categoryIds: scopeMode === "SELECTED" ? selectedCategories : undefined,
              asOfDate: queryDate,
              includeExpired,
            },
            { accessToken: effectiveToken, signal: controller.signal },
          );
          if (abortRef.current !== controller) return;
          const seen = new Set<string>();
          for (const doc of searchRes.results) {
            if (!seen.has(doc.document_id)) {
              seen.add(doc.document_id);
              candidates.push({
                document_id: doc.document_id,
                document_version_id: doc.document_version_id,
                title: doc.title,
                document_number: doc.document_number,
              });
            }
          }
          if (candidates.length === 0) {
            patchEntry(entryId, {
              status: "done",
              pageText: { kind: "not_found", query: pageIntent.docHint },
            });
            setTab("results");
            return;
          }
        } else {
          candidates = uniqueCandidateDocs(selectedEntry?.result?.evidence ?? [], selectedEntry?.pageText);
          if (candidates.length === 0) {
            patchEntry(entryId, {
              status: "done",
              pageText: { kind: "missing_doc", pageNumber: pageIntent.pageNumber },
            });
            setTab("results");
            return;
          }
        }

        if (candidates.length > 1) {
          patchEntry(entryId, {
            status: "done",
            pageText: {
              kind: "choose_doc",
              pageNumber: pageIntent.pageNumber,
              isPrintedPage: pageIntent.isPrintedPage,
              preferAi: pageIntent.preferAi,
              candidates,
            },
          });
          setTab("results");
          return;
        }

        if (pageIntent.isPrintedPage) {
          patchEntry(entryId, {
            status: "done",
            pageText: {
              kind: "confirm_pdf_page",
              pageNumber: pageIntent.pageNumber,
              candidate: candidates[0],
              preferAi: pageIntent.preferAi,
            },
          });
          setTab("results");
          return;
        }

        await fetchAndPollPageText(
          entryId,
          effectiveToken,
          candidates[0],
          pageIntent.pageNumber,
          pageIntent.preferAi,
          controller,
        );
        return;
      }

      const payload = {
        question: clean,
        facts: sentFacts
          .filter((fact) => fact.value.trim())
          .map(({ key, value, status }) => ({ key, value, status })),
        scope: {
          scope_mode: scopeMode,
          category_ids: scopeMode === "SELECTED" ? selectedCategories : [],
          document_types: selectedDocType ? [selectedDocType] : [],
          as_of_date: queryDate,
          ...(includeExpired ? { include_expired: true } : {}),
        },
      };
      const response = await executeTurn(
        effectiveToken, payload, controller, options.retry === true,
      );
      if (abortRef.current !== controller) return;
      patchEntry(entryId, { status: "done", result: response, error: undefined });
      setTab("results");
      setFacts(extractFactsFromQuestion(clean, sentFacts));
      void refreshMemory();
    } catch (caught) {
      if (abortRef.current !== controller) return;
      let message: string;
      const stopped = controller.signal.aborted;
      if (stopped) {
        message = STOPPED_MESSAGE;
      } else if (caught instanceof ApiRequestError && caught.status === 401) {
        message = "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
      } else if (caught instanceof ApiRequestError && caught.code === "RESULT_SET_EXPIRED") {
        message = EXPIRED_MESSAGE;
      } else {
        message = caught instanceof Error ? caught.message : "Không thể tra cứu lúc này.";
      }
      patchEntry(entryId, { status: stopped ? "stopped" : "error", error: message, result: undefined });
    } finally {
      if (abortRef.current === controller) {
        setBusy(false);
      }
    }
  }

  function submit() {
    void runQuery(question);
  }

  function stopCurrentQuery() {
    abortRef.current?.abort();
    setBusy(false);
    setHistory((prev) => prev.map(settleStoppedEntry));
    // Aborting the HTTP stream does not stop server work; cancel the turn explicitly.
    const turn = lastTurnRef.current;
    const owned = sessionRef.current;
    if (turn && owned && owned.id === turn.sessionId) {
      void cancelAgentTurn(owned.token, turn.sessionId, turn.turnId).catch(() => undefined);
    }
    cancelQueuedPageRead();
  }

  async function clearSessionMemory() {
    if (memoryBusyRef.current) return;
    memoryBusyRef.current = true;
    setMemoryBusy(true);
    sessionEpoch.current += 1;
    const epoch = sessionEpoch.current;
    abortRef.current?.abort();
    cancelQueuedPageRead();
    abortRef.current = null;
    const owned = sessionRef.current;
    setBusy(false);
    try {
      if (owned) {
        try { await clearMemory(owned.token, owned.id); }
        catch (caught) {
          if (!(caught instanceof ApiRequestError && caught.status === 410)) throw caught;
        }
      }
      if (sessionEpoch.current !== epoch) return;
      sessionRef.current = null;
      lastTurnRef.current = null;
      setFacts([]);
      setMemoryItems([]);
      setPrefsEnabled(false);
      setDefaultCategoryIds([]);
      resetHistory();
      setQuestion("");
      setError(undefined);
    } catch {
      if (sessionEpoch.current === epoch) {
        setError("Không thể xác nhận việc xóa bộ nhớ trên máy chủ. Hãy thử lại.");
      }
    } finally {
      if (sessionEpoch.current === epoch) {
        memoryBusyRef.current = false;
        setMemoryBusy(false);
      }
    }
  }

  async function removeMemoryItem(itemId: string) {
    const owned = sessionRef.current;
    if (!owned || memoryBusyRef.current) return;
    memoryBusyRef.current = true;
    setMemoryBusy(true);
    const epoch = sessionEpoch.current;
    try {
      await deleteMemoryItem(owned.token, owned.id, itemId);
      if (sessionEpoch.current !== epoch || sessionRef.current?.id !== owned.id) return;
      lastTurnRef.current = null;
      setFacts([]);
      resetHistory();
      await refreshMemory();
    } catch (caught) {
      if (sessionEpoch.current === epoch) {
        setError(caught instanceof Error ? caught.message : "Không thể xóa mục bộ nhớ.");
      }
    } finally {
      if (sessionEpoch.current === epoch) {
        memoryBusyRef.current = false;
        setMemoryBusy(false);
      }
    }
  }

  async function updateFacts(next: Fact[]) {
    const removed = facts.find((fact) => !next.some((item) => item.key === fact.key));
    const owned = sessionRef.current;
    if (!removed || !owned) {
      setFacts(next);
      return;
    }
    if (memoryBusyRef.current) return;
    memoryBusyRef.current = true;
    setMemoryBusy(true);
    const epoch = sessionEpoch.current;
    try {
      await deleteSessionFact(owned.token, owned.id, removed.key);
      if (sessionEpoch.current !== epoch || sessionRef.current?.id !== owned.id) return;
      setFacts(next);
      // The result of the latest question was built with the removed fact.
      setHistory((prev) => prev.slice(0, -1));
      setSelectedId(history[history.length - 2]?.id);
      lastTurnRef.current = null;
      await refreshMemory();
    } catch (caught) {
      if (sessionEpoch.current === epoch) {
        setError(caught instanceof Error ? caught.message : "Không thể xóa dữ kiện trong phiên.");
      }
    } finally {
      if (sessionEpoch.current === epoch) {
        memoryBusyRef.current = false;
        setMemoryBusy(false);
      }
    }
  }

  async function togglePreferences(enabled: boolean) {
    if (!effectiveToken || memoryBusyRef.current ||
        (enabled && (scopeMode !== "SELECTED" || selectedCategories.length === 0))) return;
    memoryBusyRef.current = true;
    setMemoryBusy(true);
    const epoch = sessionEpoch.current;
    const controller = new AbortController();
    try {
      const sessionId = await ensureSession(effectiveToken, controller.signal);
      const preferences = {
        enabled,
        default_category_ids: enabled ? selectedCategories : [],
        default_as_of_date: null,
      };
      await setMemoryPreferences(effectiveToken, sessionId, preferences);
      if (sessionEpoch.current !== epoch) return;
      lastTurnRef.current = null;
      setPrefsEnabled(enabled);
      setDefaultCategoryIds(preferences.default_category_ids);
      await refreshMemory();
    } catch (caught) {
      if (sessionEpoch.current === epoch) {
        setError(caught instanceof Error ? caught.message : "Không thể lưu tùy chọn tra cứu.");
      }
    } finally {
      if (sessionEpoch.current === epoch) {
        memoryBusyRef.current = false;
        setMemoryBusy(false);
      }
    }
  }

  const scopeLabel =
    scopeMode === "ALL_AUTHORIZED"
      ? prefsEnabled && defaultCategoryIds.length > 0
        ? `Danh mục mặc định đã lưu (${defaultCategoryIds.length})`
        : "Tất cả danh mục được phép"
      : `Đã chọn ${selectedCategories.length} danh mục`;
  const filterSummary = [
    selectedDocType && DOC_TYPE_LABELS[selectedDocType],
    includeExpired && "Cả văn bản hết hiệu lực",
    scopeLabel,
  ].filter(Boolean).join(" · ");
  const filterCount = [scopeMode === "SELECTED", selectedDocType, includeExpired, asOfDate !== localDateISO()]
    .filter(Boolean).length;
  const coverageEntries = Object.entries(result?.coverage_checks ?? {});
  const selectedIsLatest = Boolean(selectedEntry) && selectedEntry?.id === latestEntry?.id;

  function startDrag(event: PointerEvent<HTMLDivElement>) {
    draggingRef.current = true;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    event.preventDefault();
  }

  function moveDrag(event: PointerEvent<HTMLDivElement>) {
    if (!draggingRef.current) return;
    const box = splitRef.current?.getBoundingClientRect();
    if (!box || box.width <= 0) return;
    setLeftPct(clampSplit(((event.clientX - box.left) / box.width) * 100));
  }

  function endDrag(event: PointerEvent<HTMLDivElement>) {
    draggingRef.current = false;
    event.currentTarget.releasePointerCapture?.(event.pointerId);
  }

  function keyResize(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "ArrowLeft") setLeftPct((value) => clampSplit(value - 2));
    else if (event.key === "ArrowRight") setLeftPct((value) => clampSplit(value + 2));
    else if (event.key === "Home") setLeftPct(SPLIT_MIN);
    else if (event.key === "End") setLeftPct(SPLIT_MAX);
    else return;
    event.preventDefault();
  }

  const showChatPane = !narrow || tab === "chat";
  const showResultsPane = !narrow || tab === "results";

  function startQuestion() {
    // Keep an unsent draft, previous answers and scope available.
    if (question.trim() === submittedQuestion) setQuestion("");
    setSelectedId(undefined);
    setCited(undefined);
    setError(undefined);
    setTab("chat");
    requestAnimationFrame(() => composerRef.current?.focus());
  }

  const newQuestion = selectedEntry && (
    <button type="button" className="primary-button" disabled={busy} onClick={startQuestion}>
      <Plus size={17} aria-hidden="true" /> Câu hỏi mới
    </button>
  );

  return (
    <div className="chat-page chat-split-page">
      {!narrow && newQuestion && (
        <div className="chat-action-bar">{newQuestion}</div>
      )}
      {narrow && (
        <div className="chat-tab-row">
          <div aria-label="Chọn khung hiển thị" className="chat-tabs" role="tablist">
            <button
              aria-selected={tab === "chat"}
              className="chat-tab"
              onClick={() => setTab("chat")}
              role="tab"
              type="button"
            >
              Hỏi đáp
            </button>
            <button
              aria-selected={tab === "results"}
              className="chat-tab"
              onClick={() => setTab("results")}
              role="tab"
              type="button"
            >
              Kết quả
            </button>
          </div>
          {newQuestion}
        </div>
      )}
      <div
        className="chat-split"
        data-narrow={narrow}
        ref={splitRef}
        style={narrow ? undefined : { gridTemplateColumns: `${leftPct}% 10px minmax(0, 1fr)` }}
      >
        <section aria-label="Hỏi đáp" className="chat-pane chat-pane-left" hidden={!showChatPane}>
          <div className="chat-messages" ref={messagesRef} hidden={!history.length}>
            {history.map((entry) => (
              <ChatTurn
                accessToken={effectiveToken}
                autoAiOverview={Boolean(entry.autoOverview)}
                entry={entry}
                key={entry.id}
                onAiResultChange={updateAiCitations}
                onCite={citeEntry}
                onCiteEvidence={citeByEvidenceId}
                onExpired={expireEntry}
                onSelect={selectEntry}
                selected={entry.id === selectedEntry?.id}
              />
            ))}
          </div>

          <div
            className="composer chat-composer"
            onKeyDown={(event) => {
              if (event.key === "Escape" && filtersOpen && !categoryPickerOpen) {
                setFiltersOpen(false);
                filtersButton.current?.focus();
              }
            }}
          >
            <div className="composer-input">
              <textarea
                ref={composerRef}
                aria-label="Câu hỏi tra cứu"
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && canSubmit) {
                    event.preventDefault();
                    submit();
                  }
                }}
                placeholder="Nhập câu hỏi, số hiệu hoặc từ khóa…"
                rows={1}
                value={question}
              />
              {busy ? (
                <button className="secondary-button" onClick={stopCurrentQuery} type="button">
                  Dừng
                </button>
              ) : (
                <button
                  aria-label="Tra cứu"
                  className="primary-button"
                  title="Tra cứu (Ctrl + Enter)"
                  disabled={!canSubmit}
                  onClick={submit}
                  type="button"
                >
                  <Send aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.75} />
                  <span>Tra cứu</span>
                </button>
              )}
            </div>
            <div className="composer-actions">
              <button
                ref={filtersButton}
                aria-controls="chat-filters"
                aria-expanded={filtersOpen}
                className="composer-filters secondary-button btn-compact"
                onClick={() => {
                  setCategoryPickerOpen(false);
                  setFiltersOpen(!filtersOpen);
                }}
                type="button"
              >
                <SlidersHorizontal aria-hidden="true" size={15} />
                Bộ lọc{filterCount > 0 && ` (${filterCount})`}
                <ChevronDown aria-hidden="true" size={14} />
              </button>
              <span className="composer-date" title="Ngày hiệu lực">
                <CalendarDays aria-hidden="true" size={15} />
                {formatVnDate(asOfDate) ?? asOfDate}
              </span>
              <span className="scope-line" title={filterSummary}>
                Phạm vi: {filterSummary}
              </span>
              <label
                className="composer-ai"
                title="Tự động tạo tổng quan AI và đối chiếu song song với văn bản gốc ngay sau mỗi câu hỏi"
              >
                <input
                  aria-label="Tự động tổng quan AI"
                  checked={autoAiOverview}
                  onChange={(event) => {
                    const next = event.target.checked;
                    setAutoAiOverview(next);
                    try {
                      window.localStorage.setItem(AUTO_AI_STORAGE_KEY, next ? "1" : "0");
                    } catch {
                      // Ignore storage restrictions.
                    }
                  }}
                  type="checkbox"
                />{" "}
                <span>Tự động tổng quan AI</span>
                <span aria-hidden="true">AI</span>
              </label>
            </div>
            {categoriesError && (
              <p className="status-pill status-danger" role="alert">
                {categoriesError}
              </p>
            )}
            {categoriesLoading && (
              <p className="status-pill status-warning" role="status">
                Đang tải phạm vi danh mục được phép…
              </p>
            )}
            {categoriesLoaded && !categoriesLoading && !categoriesError && categories.length === 0 && (
              <p className="evidence-meta zero-category-hint" role="status">
                Tài khoản hiện chưa được gán danh mục văn bản nào.
              </p>
            )}
            <div className="composer-options" id="chat-filters" hidden={!filtersOpen}>
              {categories.length > 0 && (
                <div
                  className="scope-selector"
                  aria-label="Chọn phạm vi danh mục"
                  ref={categoryScopeRef}
                >
                  <label>
                    <input
                      checked={scopeMode === "ALL_AUTHORIZED"}
                      name="scope_mode"
                      onChange={() => {
                        setScopeMode("ALL_AUTHORIZED");
                        setCategoryPickerOpen(false);
                      }}
                      type="radio"
                    />{" "}
                    {prefsEnabled && defaultCategoryIds.length > 0
                      ? `Danh mục mặc định đã lưu (${defaultCategoryIds.length})`
                      : `Tất cả danh mục (${categories.length})`}
                  </label>
                  <label
                    onClick={() => {
                      if (scopeMode === "SELECTED") {
                        setCategoryPickerOpen((prev) => !prev);
                      }
                    }}
                  >
                    <input
                      checked={scopeMode === "SELECTED"}
                      name="scope_mode"
                      onChange={() => {
                        setScopeMode("SELECTED");
                        setCategoryPickerOpen(true);
                      }}
                      type="radio"
                    />{" "}
                    Chọn danh mục{selectedCategories.length > 0 ? ` (${selectedCategories.length})` : ""}
                  </label>
                  {scopeMode === "SELECTED" && (
                    <div
                      className={`chat-category-picker-wrap${categoryPickerOpen ? " is-open" : " is-collapsed"}`}
                    >
                      <GroupedCategoryPicker
                        categories={categories}
                        collapseLabel="Xong"
                        collapsed={!categoryPickerOpen}
                        collapsible
                        compact
                        maxHeight={210}
                        onChange={setSelectedCategories}
                        onCollapsedChange={(nextCollapsed) => setCategoryPickerOpen(!nextCollapsed)}
                        selectedIds={selectedCategories}
                        showDocCounts
                      />
                    </div>
                  )}
                </div>
              )}
              <label className="date-inline">
                Loại văn bản{" "}
                <select
                  aria-label="Lọc loại văn bản"
                  className="chat-doctype-select"
                  onChange={(event) => setSelectedDocType(event.target.value)}
                  value={selectedDocType}
                >
                  <option value="">Tất cả loại</option>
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
              <label className="date-inline">
                Hiệu lực tại ngày{" "}
                <input
                  aria-label="Ngày hiệu lực"
                  onChange={(event) => {
                    dateManuallySet.current = Boolean(event.target.value);
                    setAsOfDate(event.target.value || localDateISO());
                  }}
                  type="date"
                  value={asOfDate}
                />
              </label>
              <label className="date-inline">
                <input
                  checked={includeExpired}
                  onChange={(event) => setIncludeExpired(event.target.checked)}
                  type="checkbox"
                />{" "}
                Bao gồm văn bản đã hết hiệu lực
              </label>
            </div>
            {error && (
              <p className="status-pill status-danger" role="alert">
                {error}
              </p>
            )}
            {!effectiveToken && (
              <p className="status-pill status-warning" role="status">
                Đăng nhập để tra cứu.
              </p>
            )}
          </div>
        </section>

        {!narrow && (
          <div
            aria-label="Kéo để chỉnh độ rộng hai khung"
            aria-orientation="vertical"
            aria-valuemax={SPLIT_MAX}
            aria-valuemin={SPLIT_MIN}
            aria-valuenow={Math.round(leftPct)}
            className="chat-resizer"
            onKeyDown={keyResize}
            onPointerCancel={endDrag}
            onPointerDown={startDrag}
            onPointerMove={moveDrag}
            onPointerUp={endDrag}
            role="separator"
            tabIndex={0}
          />
        )}

        <section
          aria-label="Kết quả và căn cứ"
          className="chat-pane chat-pane-right"
          hidden={!showResultsPane}
        >
          <div
            className="chat-results-scroll"
            ref={resultsScrollRef}
          >
            {!selectedEntry && (
              <div className="workspace-empty">
                  <BookOpen size={32} aria-hidden="true" />
                  <strong>Kết quả và căn cứ</strong>
                </div>
            )}
            {selectedEntry?.status === "loading" && (
              <p className="chat-pane-empty" role="status">Đang tìm căn cứ…</p>
            )}
            {(selectedEntry?.status === "error" || selectedEntry?.status === "stopped") && (
              <div className="chat-pane-error">
                <p
                  className={selectedEntry.status === "stopped"
                    ? "status-pill" : "status-pill status-danger"}
                  role={selectedEntry.status === "stopped" ? "status" : "alert"}
                >
                  {selectedEntry.error ?? (selectedEntry.status === "stopped"
                    ? STOPPED_MESSAGE : "Không thể tra cứu lúc này.")}
                </p>
                <button
                  className="secondary-button"
                  disabled={busy || memoryBusy}
                  onClick={() => void runQuery(selectedEntry.question, {
                    retry: true, entryId: selectedEntry.id,
                  })}
                  type="button"
                >
                  Thử lại
                </button>
              </div>
            )}

            {selectedEntry?.status === "done" && selectedEntry.pageText && (
              <PageTextPanel
                accessToken={effectiveToken}
                onCancelTask={(taskId) => void cancelActivePageTask(taskId)}
                onConfirmPdfPage={(candidate, pdfPage) =>
                  void selectPageTextCandidate(selectedEntry.id, candidate, pdfPage,
                    selectedEntry.pageText?.kind === "confirm_pdf_page" && Boolean(selectedEntry.pageText.preferAi))}
                onRequestAiRetry={(candidate, pageNum) =>
                  void selectPageTextCandidate(selectedEntry.id, candidate, pageNum, true)}
                onSelectCandidate={(candidate, pageNum) => {
                  const isPrinted = selectedEntry.pageText?.kind === "choose_doc" && selectedEntry.pageText.isPrintedPage;
                  if (isPrinted) {
                    patchEntry(selectedEntry.id, {
                      pageText: { kind: "confirm_pdf_page", pageNumber: pageNum, candidate,
                        preferAi: selectedEntry.pageText?.kind === "choose_doc" && selectedEntry.pageText.preferAi },
                    });
                  } else {
                    void selectPageTextCandidate(selectedEntry.id, candidate, pageNum,
                      selectedEntry.pageText?.kind === "choose_doc" && Boolean(selectedEntry.pageText.preferAi));
                  }
                }}
                state={selectedEntry.pageText}
              />
            )}

            {result && selectedEntry && (
              <>
                <header className="results-header">
                  <h2>Kết quả và căn cứ</h2>
                  <span
                    className={evidence.length === 0
                      ? "status-pill status-warning" : "status-pill status-success"}
                  >
                    {evidence.length} căn cứ
                  </span>
                </header>
                {answer && answer.topics.length > 0 && (
                  <div className="answer-topics">
                    <h3>Theo nhóm nội dung</h3>
                    <ul>
                      {answer.topics.map((topic) => (
                        <li key={topic.name}>
                          <strong>{topic.name}:</strong> {topic.references.join("; ")}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {answer && answer.notes.length > 0 && (
                  <ul className="answer-notes" aria-label="Lưu ý">
                    {answer.notes.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                )}
                <ClassificationBanner
                  aiDisabledByClassification={result.ai_disabled_by_classification}
                  level={result.max_classification_level}
                  rank={result.max_classification_rank ?? Math.max(
                    0,
                    ...mainDocuments.map((item) => item.classificationRank ?? 0),
                    ...referenceDocuments.map((item) => item.classificationRank ?? 0),
                  )}
                />
                {mainDocuments.length === 0 && (
                  <p className="evidence-meta">Không có văn bản liên quan để hiển thị.</p>
                )}
                {mainDocuments.length > 0 && (
                  <section aria-label="Văn bản liên quan" className="doc-list-section">
                    <div className="doc-list-header-row">
                      <h2>Văn bản liên quan ({visibleMainDocuments.length})</h2>
                      {selectedAiCitedIds.size > 0 && (
                        <div className="source-filter-pills" role="group" aria-label="Lọc nguồn kiểm chứng">
                          <button
                            className={`source-filter-pill${sourceFilter === "all" ? " is-active" : ""}`}
                            onClick={() => { setSourceFilter("all"); setDocPage(1); }}
                            type="button"
                          >
                            Tất cả ({mainDocuments.length})
                          </button>
                          <button
                            className={`source-filter-pill${sourceFilter === "ai_cited" ? " is-active" : ""}`}
                            onClick={() => { setSourceFilter("ai_cited"); setDocPage(1); }}
                            type="button"
                          >
                            Nguồn AI viện dẫn ({selectedAiCitedIds.size})
                          </button>
                        </div>
                      )}
                    </div>
                    <div className="doc-list" ref={docListRef}>
                      {pagedMainDocuments.map((document, offset) => {
                        const docIndex = pageStartIndex + offset;
                        return (
                          <div
                            className={cited?.entryId === selectedEntry.id && cited.n === docIndex + 1
                              ? "doc-card-slot is-cited" : "doc-card-slot"}
                            id={`chat-doc-${selectedEntry.id}-${docIndex + 1}`}
                            key={document.key}
                            tabIndex={-1}
                          >
                            <DocumentCard
                              accessToken={effectiveToken}
                              document={document}
                              index={docIndex + 1}
                            />
                          </div>
                        );
                      })}
                    </div>
                  </section>
                )}
                {referenceDocuments.length > 0 && (
                  <details className="doc-reference">
                    <summary>
                      Văn bản chỉ nhắc đến nội dung này trong danh mục, liệt kê ({referenceDocuments.length})
                    </summary>
                    <p className="evidence-meta">
                      Các đoạn dưới đây liệt kê tên văn bản khác có cụm từ của câu hỏi; không dùng làm căn
                      cứ trực tiếp.
                    </p>
                    <div className="doc-list">
                      {referenceDocuments.map((document) => (
                        <DocumentCard
                          accessToken={effectiveToken}
                          document={document}
                          key={document.key}
                        />
                      ))}
                    </div>
                  </details>
                )}
                {onViewAllResults && (
                  <div className="chat-search-link">
                    <button
                      className="secondary-button"
                      onClick={() => onViewAllResults(selectedEntry.question)}
                      type="button"
                    >
                      <Search aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                      Xem tất cả kết quả tìm kiếm
                    </button>
                  </div>
                )}
              </>
            )}

            <details className="chat-technical">
              <summary>Thông tin kỹ thuật và phiên làm việc</summary>
              <div className="chat-technical-body">
                {answer && (answer.understood_phrases ?? []).length > 0 && (
                  <p className="evidence-meta">
                    Cụm từ dùng để tìm: {(answer.understood_phrases ?? []).map((phrase) => `«${phrase}»`).join(" · ")}
                  </p>
                )}
                <div className="chat-facts">
                  <span className="evidence-meta">Dữ kiện đọc từ câu hỏi:</span>
                  {facts.length === 0 && <span className="evidence-meta"> chưa có.</span>}
                  {facts.length > 0 && !selectedIsLatest && (
                    <span className="evidence-meta"> (của câu hỏi mới nhất)</span>
                  )}
                  <FactChips
                    facts={facts}
                    onChange={busy || memoryBusy ? undefined : (next) => void updateFacts(next)}
                  />
                  {factsDirty && result && selectedIsLatest && (
                    <div className="status-pill status-warning" role="status">
                      Đã chỉnh sửa dữ kiện — kết quả bên trên dựa trên dữ kiện trước đó.
                      <button
                        className="inline-action-button"
                        disabled={busy || memoryBusy}
                        onClick={() => {
                          if (submittedQuestion && latestEntry) {
                            void runQuery(submittedQuestion, { entryId: latestEntry.id });
                          }
                        }}
                        type="button"
                      >
                        Cập nhật dữ kiện &amp; tra cứu lại
                      </button>
                    </div>
                  )}
                </div>
                {result && (
                  <ul className="chat-technical-list">
                    {result.status && (
                      <li>Trạng thái kết quả: {RESULT_STATUS_LABELS[result.status] ?? result.status}.</li>
                    )}
                    {coverageEntries.length > 0 && (
                      <li>
                        Kiểm tra: {coverageEntries
                          .map(([key, value]) =>
                            `${COVERAGE_LABELS[key] ?? key}: ${COVERAGE_STATE_LABELS[value] ?? value}`)
                          .join(" · ")}
                      </li>
                    )}
                    {result.ai_selection_applied && (
                      <li>Model đã hỗ trợ chọn căn cứ; nội dung hiển thị lấy nguyên văn từ nguồn.</li>
                    )}
                    {result.claims.map((claim) => (
                      <li key={`${claim.evidence_ids.join(",")}-${claim.text.slice(0, 24)}`}>
                        Trích dẫn {clauseLabels.get(claim.evidence_ids[0]) ?? "căn cứ"}: mức hỗ trợ{" "}
                        {CLAIM_STATUS_LABELS[claim.status] ?? claim.status}.
                      </li>
                    ))}
                    {(result.missing_information ?? []).map((info) => (
                      <li key={info}>{info}</li>
                    ))}
                  </ul>
                )}
                {effectiveToken && (
                  <details className="memory-panel">
                    <summary>Bộ nhớ phiên ({memoryItems.length})</summary>
                    <label className="checkbox-row">
                      <input
                        checked={prefsEnabled}
                        disabled={busy || memoryBusy || (!prefsEnabled &&
                          (scopeMode !== "SELECTED" || selectedCategories.length === 0))}
                        onChange={(event) => void togglePreferences(event.target.checked)}
                        type="checkbox"
                      />
                      <span>
                        Dùng phạm vi danh mục hiện tại làm mặc định cho các lượt sau (khi chọn "Tất cả
                        danh mục")
                      </span>
                    </label>
                    {memoryItems.length === 0 ? (
                      <p className="evidence-meta">Chưa có mục nào được ghi nhớ trong phiên này.</p>
                    ) : (
                      <ul className="memory-list">
                        {memoryItems.map((item) => (
                          <li key={item.id}>
                            <span title={item.content}>
                              {item.kind === "preferences" ? "Tùy chọn mặc định: " : "Câu hỏi: "}
                              {item.content.length > 80 ? `${item.content.slice(0, 78)}…` : item.content}
                            </span>
                            <button
                              className="inline-action-button"
                              disabled={busy || memoryBusy}
                              onClick={() => void removeMemoryItem(item.id)}
                              type="button"
                            >
                              Xóa
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                    <p className="evidence-meta">
                      Dữ liệu phiên chỉ nằm trong RAM, tự xóa khi hết hạn hoặc đăng xuất. Xóa một mục sẽ
                      làm mới ngữ cảnh nối tiếp của phiên.
                    </p>
                  </details>
                )}
                {(facts.length > 0 || history.length > 0 || memoryItems.length > 0) && (
                  <button
                    className="secondary-button"
                    disabled={memoryBusy}
                    onClick={() => void clearSessionMemory()}
                    title="Xóa dữ kiện và lịch sử tạm thời trong RAM của phiên này"
                    type="button"
                  >
                    Xóa dữ liệu tạm ({facts.length + history.length + memoryItems.length})
                  </button>
                )}
              </div>
            </details>
          </div>
          {result && selectedEntry && mainDocuments.length > 0 && (
            <nav
              aria-label="Phân trang kết quả"
              className="search-pagination chat-pagination"
              data-doc-page={currentDocPage}
              data-doc-page-size={safeDocPageSize}
            >
              <button
                className="secondary-button"
                disabled={currentDocPage <= 1}
                onClick={() => {
                  setDocPage((page) => Math.max(1, page - 1));
                  resultsScrollRef.current?.scrollTo?.({ top: 0, behavior: "smooth" });
                }}
                type="button"
              >
                <ChevronLeft aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                Trang trước
              </button>
              <span className="search-page-indicator">
                Trang {currentDocPage} / {totalDocPages} ({pageStartIndex + 1}–{Math.min(visibleMainDocuments.length, pageStartIndex + pagedMainDocuments.length)} / {visibleMainDocuments.length} văn bản)
              </span>
              <button
                className="secondary-button"
                disabled={currentDocPage >= totalDocPages}
                onClick={() => {
                  setDocPage((page) => Math.min(totalDocPages, page + 1));
                  resultsScrollRef.current?.scrollTo?.({ top: 0, behavior: "smooth" });
                }}
                type="button"
              >
                Trang sau
                <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
              </button>
            </nav>
          )}
        </section>
      </div>
    </div>
  );
}
