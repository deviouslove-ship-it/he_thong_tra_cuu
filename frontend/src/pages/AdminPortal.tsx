import { PermissionChanges } from "../components/PermissionChanges";
import { WorkspaceHeading } from "../components/WorkspaceHeading";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Cpu,
  Database,
  FileCheck2,
  FileUp,
  Filter,
  FolderKanban,
  Landmark,
  LockKeyhole,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Tags,
  Unlock,
  UserPlus,
  Users,
  UserX,
  XCircle,
} from "lucide-react";
import {
  ApiRequestError,
  approveAdminDraft,
  createAdminCategory,
  deleteAdminCategory,
  deleteAdminUser,
  getAdminModelRegistry,
  inspectAdminDraftMetadata,
  listAdminAuditEvents,
  listAdminCategories,
  listAdminDraftsPage,
  listAdminUsers,
  lockAdminUser,
  rejectAdminDraft,
  restoreAdminCategory,
  submitAdminDraft,
  uploadAdminDraft,
  updateAdminCategory,
  upsertAdminUser,
} from "../api/client";
import type {
  AdminUserItem,
  AuditEventsResponse,
  AuthorizedCategory,
  ClassificationLevel,
  ModelRegistryState,
  PdfDraftListItem,
  UserInfo,
} from "../types";
import { DOC_TYPE_GROUPS } from "../components/categoryGroups";
import { AdminCategoryDirectory } from "../components/AdminCategoryDirectory";
import { GroupedCategoryPicker } from "../components/GroupedCategoryPicker";
import { CLASSIFICATION_OPTIONS } from "../components/classification";
import { ClassificationBadge } from "../components/ClassificationBadge";
import {
  ALLOWED_DOC_TYPES,
  guessUploadMetaFromFilename,
} from "../components/documentDisplay";
import {
  AUDIT_ACTION_LABELS,
  ROLE_LABELS,
  formatAuditAction,
  formatAuditDetails,
  formatAuditTarget,
  formatAuditTime,
  formatRoleList,
} from "../components/roleLabels";
import { DraftReviewPanel } from "../components/DraftReviewPanel";
import { AdminDocumentManager } from "../components/AdminDocumentManager";
import { EffectivityReviewPanel } from "../components/EffectivityReviewPanel";
import { AssignmentsPanel } from "../components/ai/AssignmentsPanel";
import { ModelProfilesPanel } from "../components/ai/ModelProfilesPanel";
import { EmbeddingManager } from "../components/EmbeddingManager";
import { LabelReviewPanel } from "../components/LabelReviewPanel";
import { ConflictTriagePanel } from "../components/ConflictTriagePanel";
import { AuthorityRulesPanel } from "../components/AuthorityRulesPanel";
import { ConceptDictionaryPanel } from "../components/ConceptDictionaryPanel";

export type AdminTab =
  | "manage_documents"
  | "documents"
  | "effectivity"
  | "conflicts"
  | "concepts"
  | "authority_rules"
  | "categories"
  | "users"
  | "ai_audit";

interface AdminPortalProps {
  accessToken: string;
  currentUser: UserInfo;
  activeTab?: AdminTab;
  onTabChange?: (tab: AdminTab) => void;
  hideHeaderNav?: boolean;
  pageTitle?: string;
}

const ALL_ROLES = ["USER", "CURATOR", "REVIEWER", "SYS_ADMIN", "AUDITOR"] as const;

const DRAFT_STATUS_LABELS: Record<string, string> = {
  draft: "Bản nháp mới",
  pending_review: "Chờ thẩm định",
  approved: "Đã phê duyệt",
  rejected: "Đã từ chối",
};

const MAX_PDF_BATCH = 50;

type UploadMetaField = "title" | "docType" | "docNumber" | "publicationDate" | "issuingBody";

interface BatchPdf {
  id: number;
  file: File;
  title: string;
  docType: string;
  docNumber: string;
  officialUrl: string;
  publicationDate: string;
  issuingBody: string;
  touched?: Partial<Record<UploadMetaField, boolean>>;
  // L21: each file in a batch keeps its own classification level.
  classificationLevel: ClassificationLevel;
  state: "ready" | "uploading" | "success" | "failed" | "unknown";
  message?: string;
}

function draftForm(
  file: File,
  title: string,
  type: string,
  number: string,
  url: string,
  classificationLevel: ClassificationLevel = "THUONG",
  secretRegistryNo = "",
  explicitAclOnly = false,
  publicationDate = "",
  issuingBody = "",
  resubmit?: { documentId: string; revision: number },
): FormData {
  const form = new FormData();
  form.append("file", file);
  form.append("title", title.trim());
  form.append("doc_type", type.trim());
  if (number.trim()) form.append("document_number", number.trim());
  if (url.trim()) form.append("official_url", url.trim());
  // L22: the reviewer can confirm the dates later, but the uploader may know them.
  if (publicationDate) form.append("publication_date", publicationDate);
  if (issuingBody.trim()) form.append("issuing_body", issuingBody.trim());
  // L20: an explicit resubmission creates the next version instead of a silent "Bản 2".
  if (resubmit) {
    form.append("document_id", resubmit.documentId);
    form.append("revision", String(resubmit.revision));
  }
  form.append("classification_level", classificationLevel);
  if (secretRegistryNo.trim()) form.append("secret_registry_no", secretRegistryNo.trim());
  if (explicitAclOnly) form.append("explicit_acl_only", "true");
  return form;
}

function uploadErrorMessage(caught: unknown): string {
  if (caught instanceof ApiRequestError && caught.code === "DUPLICATE_PDF_HASH") {
    const raw = caught.details?.duplicate_of;
    if (raw && typeof raw === "object") {
      const duplicate = raw as {
        title?: string; document_number?: string | null; version_number?: number;
      };
      const label = [duplicate.document_number, duplicate.title]
        .filter(Boolean).join(" · ");
      return `Bản PDF này đã có trong văn bản ${label || "(không rõ)"} — Bản `
        + `${duplicate.version_number ?? "?"}. Hãy chọn tệp khác hoặc mở văn bản đó để thêm phiên bản.`;
    }
    return "Bản PDF này đã được nhập trước đó. Hãy mở văn bản đã có để thêm phiên bản.";
  }
  return caught instanceof Error ? caught.message : "Không thể tải bản nháp.";
}

function draftOutcome(created: Awaited<ReturnType<typeof uploadAdminDraft>>): string {
  const duplicates = created.potential_duplicates ?? [];
  const notice = duplicates.length > 0
    ? `Có thể trùng nội dung với: ${duplicates.map((item) =>
      [item.document_number, item.title].filter(Boolean).join(" · ")).join("; ")}. Hãy đối chiếu nguồn và phiên bản.`
    : created.content_check_available
      ? "Chưa phát hiện nội dung trùng trong các tài liệu đã lập dấu vân tay."
      : "Chưa thể so sánh nội dung văn bản; cần kiểm tra bản scan hoặc lớp chữ. Trùng tệp vẫn được kiểm tra.";
  return `Đã lưu nháp (${created.page_count} trang, ${created.node_count} đoạn). Mã băm: ${created.sha256.slice(0, 12)}… ${notice}`;
}

export function AdminPortal({
  accessToken,
  currentUser,
  activeTab,
  onTabChange,
  hideHeaderNav = false,
  pageTitle,
}: AdminPortalProps) {
  const canCurate = currentUser.roles.includes("CURATOR");
  const canReview = currentUser.roles.includes("REVIEWER");
  const isSysAdmin = currentUser.roles.includes("SYS_ADMIN");
  const isAuditor = currentUser.roles.includes("AUDITOR") || isSysAdmin;

  const [internalTab, setInternalTab] = useState<AdminTab>(
    activeTab ?? (canCurate || canReview ? "documents" : isSysAdmin ? "categories" : "ai_audit"),
  );
  const tab = activeTab ?? internalTab;
  const setTab = useCallback(
    (next: AdminTab) => {
      // L37: a notice belongs to the action/tab that produced it.
      setStatusMsg(undefined);
      setErrorMsg(undefined);
      setInternalTab(next);
      onTabChange?.(next);
    },
    [onTabChange],
  );
  useEffect(() => {
    // L37: App owns the active tab in the main shell (sidebar switches the prop);
    // clear the previous action's banner whenever that prop changes.
    setStatusMsg(undefined);
    setErrorMsg(undefined);
  }, [activeTab]);
  const [drafts, setDrafts] = useState<PdfDraftListItem[]>([]);
  const [draftsTotal, setDraftsTotal] = useState(0);
  const [draftsLoadingMore, setDraftsLoadingMore] = useState(false);
  const [categories, setCategories] = useState<AuthorizedCategory[]>([]);
  const [deletedCategories, setDeletedCategories] = useState<AuthorizedCategory[]>([]);
  const [lastEditedCategoryId, setLastEditedCategoryId] = useState<string>();
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [registry, setRegistry] = useState<ModelRegistryState>({ profiles: [], routes: [] });
  const [audit, setAudit] = useState<AuditEventsResponse>();
  const [auditSelection, setAuditSelection] = useState<string>();
  const selectedEvent = audit?.events?.find((event) => event.id === auditSelection) ?? audit?.events?.[0];
  const [auditFilters, setAuditFilters] = useState({
    action: "", username: "", from: "", to: "",
  });
  const [auditQuery, setAuditQuery] = useState({
    action: "", username: "", from: "", to: "", offset: 0,
  });
  const categoryLabelById = new Map(
    [...categories, ...deletedCategories].map((category) => [
      category.id,
      `${category.name} (${category.code})`,
    ]),
  );
  const auditTargetText = (event: AuditEventsResponse["events"][number]): string => {
    const base = formatAuditTarget(event.target_type);
    const metaDocNum =
      typeof event.metadata?.document_number === "string"
        ? event.metadata.document_number.trim()
        : "";
    const metaTitle =
      typeof event.metadata?.title === "string" ? event.metadata.title.trim() : "";
    const metaLabel = [metaDocNum, metaTitle].filter(Boolean).join(" · ") || undefined;
    const named = event.target_label
      ?? metaLabel
      ?? (event.target_type === "category" && event.target_id
        ? categoryLabelById.get(event.target_id) : undefined);
    return named ? `${base}: ${named}` : base;
  };
  const auditDetailText = (event: AuditEventsResponse["events"][number]): string =>
    formatAuditDetails(event.metadata, {
      resolved: event.resolved,
      action: event.action,
      categoryName: (id) => categoryLabelById.get(id),
    });
  const [statusMsg, setStatusMsg] = useState<string>();
  const [errorMsg, setErrorMsg] = useState<string>();
  const [busy, setBusy] = useState(false);
  const mutationPending = useRef(false);

  // Upload draft state
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("decree");
  const [docNumber, setDocNumber] = useState("");
  const [officialUrl, setOfficialUrl] = useState("");
  const [docClassification, setDocClassification] = useState<ClassificationLevel>("THUONG");
  const [docRegistryNo, setDocRegistryNo] = useState("");
  const [docExplicitAclOnly, setDocExplicitAclOnly] = useState(false);
  const [docPublicationDate, setDocPublicationDate] = useState("");
  const [docIssuingBody, setDocIssuingBody] = useState("");
  const [resubmitTarget, setResubmitTarget] = useState<PdfDraftListItem>();
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [batchFiles, setBatchFiles] = useState<BatchPdf[]>([]);
  const [uploadProgress, setUploadProgress] = useState<{ current: number; total: number }>();
  const [batchNotice, setBatchNotice] = useState<string>();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadController = useRef<AbortController | null>(null);
  const uploadEpoch = useRef(0);
  const singleTouchedRef = useRef<Set<UploadMetaField>>(new Set());
  const singleMetaEpoch = useRef(0);

  // Review state — N13/N14: the source note and the category ticks belong to one draft,
  // never to the queue, so opening another document must not carry them over.
  const [reviewCategoryIdsByDraft, setReviewCategoryIdsByDraft] =
    useState<Record<string, string[]>>({});
  const [reviewNoteByDraft, setReviewNoteByDraft] = useState<Record<string, string>>({});
  const reviewRef = useRef<HTMLDivElement>(null);
  const [reviewDraftId, setReviewDraftId] = useState<string>();
  const reviewDraft = reviewDraftId ? drafts.find((item) => item.document_version_id === reviewDraftId) : undefined;
  // L41: a rejection has its own required reason, separate from the review note.
  const [rejectReason, setRejectReason] = useState("");
  const [rejectingVersion, setRejectingVersion] = useState<string>();
  const [rejectInlineError, setRejectInlineError] = useState<{
    versionId: string;
    message: string;
  }>();

  // Category state
  const [catCode, setCatCode] = useState("");
  const [catName, setCatName] = useState("");
  const [editingCategoryId, setEditingCategoryId] = useState<string>();

  // User state
  const [uName, setUName] = useState("");
  const [uDisplay, setUDisplay] = useState("");
  const [uPass, setUPass] = useState("");
  const [uRoles, setURoles] = useState<string[]>(["USER"]);
  const [uReviewCats, setUReviewCats] = useState<string[]>([]);
  const [uCategoryIds, setUCategoryIds] = useState<string[]>([]);
  const [uAllCategories, setUAllCategories] = useState(false);
  const [editingSelf, setEditingSelf] = useState(false);
  const [uMustChange, setUMustChange] = useState(true);
  const [uDisabled, setUDisabled] = useState(false);
  const [uClearanceRank, setUClearanceRank] = useState(0);
  const [uClearanceExpiresAt, setUClearanceExpiresAt] = useState("");
  const [uClearanceNote, setUClearanceNote] = useState("");
  const editorRef = useRef<HTMLElement>(null);
  const [userFilter, setUserFilter] = useState("");

  // AI Registry state
  const [aiSubTab, setAiSubTab] = useState<"profiles" | "routes" | "embedding" | "audit">(
    isSysAdmin ? "profiles" : "audit",
  );
  const switchAiSubTab = useCallback(
    (next: "profiles" | "routes" | "embedding" | "audit") => {
      // L37: switching sub-tab is a new action; do not keep the previous banner.
      setStatusMsg(undefined);
      setErrorMsg(undefined);
      setAiSubTab(next);
    },
    [],
  );
  useEffect(() => {
    // L37: success/error banners belong to one action; fade them instead of leaking
    // them into the next tab.
    if (!statusMsg && !errorMsg) return undefined;
    const timer = window.setTimeout(() => {
      setStatusMsg(undefined);
      setErrorMsg(undefined);
    }, 6000);
    return () => window.clearTimeout(timer);
  }, [statusMsg, errorMsg]);

  const refreshAudit = useCallback(async () => {
    if (!isAuditor) return;
    try {
      setAudit(await listAdminAuditEvents(accessToken, {
        action: auditQuery.action || undefined,
        username: auditQuery.username || undefined,
        occurredFrom: auditQuery.from || undefined,
        occurredTo: auditQuery.to || undefined,
        offset: auditQuery.offset || undefined,
      }));
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể tải nhật ký kiểm toán.");
    }
  }, [accessToken, auditQuery, isAuditor]);

  const refreshAll = useCallback(async () => {
    setErrorMsg(undefined);
    try {
      if (canCurate || canReview || isSysAdmin) {
        const cats = await listAdminCategories(accessToken, isSysAdmin);
        setCategories(cats.filter((cat) => !cat.deleted));
        setDeletedCategories(cats.filter((cat) => cat.deleted));
      }
      if (canCurate || canReview) {
        const page = await listAdminDraftsPage(accessToken, { limit: 50, offset: 0 });
        setDrafts(page.items);
        setDraftsTotal(page.total);
      }
      if (isSysAdmin) {
        setUsers(await listAdminUsers(accessToken));
        setRegistry(await getAdminModelRegistry(accessToken));
      }
      if (isAuditor) {
        setAudit(await listAdminAuditEvents(accessToken, {}));
      }
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể tải dữ liệu quản trị.");
    }
  }, [accessToken, canCurate, canReview, isAuditor, isSysAdmin]);

  const loadMoreDrafts = async () => {
    if (draftsLoadingMore || drafts.length >= draftsTotal) return;
    setDraftsLoadingMore(true);
    try {
      const next = await listAdminDraftsPage(accessToken, { limit: 50, offset: drafts.length });
      setDrafts((current) => {
        const seen = new Set(current.map((item) => item.document_version_id));
        return [...current, ...next.items.filter((item) => !seen.has(item.document_version_id))];
      });
      setDraftsTotal(next.total);
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể tải thêm bản nháp.");
    } finally {
      setDraftsLoadingMore(false);
    }
  };

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (tab !== "ai_audit" || aiSubTab !== "audit" || !isAuditor) return undefined;
    const timer = window.setTimeout(() => {
      void refreshAudit();
    }, 300);
    return () => window.clearTimeout(timer);
  }, [tab, aiSubTab, isAuditor, refreshAudit]);

  // L38: after saving/restoring, bring the affected category row back into view.
  useEffect(() => {
    if (!lastEditedCategoryId) return;
    const row = document.getElementById(`admin-category-${lastEditedCategoryId}`);
    // jsdom (unit tests) has no scrollIntoView; browsers do.
    if (row && typeof row.scrollIntoView === "function") {
      row.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [lastEditedCategoryId]);

  useEffect(() => {
    setPdfFile(null);
    setBatchFiles([]);
    setUploadProgress(undefined);
    setDocTitle("");
    setDocNumber("");
    setOfficialUrl("");
    singleTouchedRef.current.clear();
    singleMetaEpoch.current += 1;
    if (fileInputRef.current) fileInputRef.current.value = "";
    return () => {
      uploadEpoch.current += 1;
      singleMetaEpoch.current += 1;
      uploadController.current?.abort();
      uploadController.current = null;
    };
  }, [accessToken]);

  function batchItem(file: File, id: number): BatchPdf {
    const guess = guessUploadMetaFromFilename(file.name);
    return {
      id,
      file,
      title: guess.title || `Tệp ${id + 1}`,
      docType: guess.doc_type && ALLOWED_DOC_TYPES.has(guess.doc_type) ? guess.doc_type : docType,
      docNumber: guess.document_number ?? "",
      officialUrl: "",
      publicationDate: "",
      issuingBody: "",
      touched: {},
      classificationLevel: docClassification,
      state: "ready",
    };
  }

  function applySingleMetadataPreview(preview: {
    title?: string | null;
    doc_type?: string | null;
    document_number?: string | null;
    issuing_body?: string | null;
    publication_date?: string | null;
  }) {
    const touched = singleTouchedRef.current;
    if (!touched.has("title") && preview.title && preview.title.trim()) {
      setDocTitle(preview.title.trim());
    }
    if (!touched.has("docType") && preview.doc_type && ALLOWED_DOC_TYPES.has(preview.doc_type)) {
      setDocType(preview.doc_type);
    }
    if (!touched.has("docNumber") && preview.document_number && preview.document_number.trim()) {
      setDocNumber(preview.document_number.trim());
    }
    if (!touched.has("publicationDate") && preview.publication_date && preview.publication_date.trim()) {
      setDocPublicationDate(preview.publication_date.trim());
    }
    if (!touched.has("issuingBody") && preview.issuing_body && preview.issuing_body.trim()) {
      setDocIssuingBody(preview.issuing_body.trim());
    }
  }

  function inspectSingleFile(file: File) {
    const guess = guessUploadMetaFromFilename(file.name);
    if (guess.document_number || guess.doc_type) {
      applySingleMetadataPreview(guess);
    }
    if (!accessToken) return;
    const epoch = ++singleMetaEpoch.current;
    void inspectAdminDraftMetadata(accessToken, file)
      .then((preview) => {
        if (epoch !== singleMetaEpoch.current) return;
        if (!preview || Array.isArray(preview) || typeof preview !== "object") return;
        applySingleMetadataPreview(preview);
      })
      .catch(() => {
        // Optional helper: ignore inspect errors cleanly so upload stays manual-editable.
      });
  }

  function inspectBatchItemFiles(files: File[]) {
    if (!accessToken || files.length === 0) return;
    for (const file of files) {
      void inspectAdminDraftMetadata(accessToken, file)
        .then((preview) => {
          if (!preview || Array.isArray(preview) || typeof preview !== "object") return;
          setBatchFiles((current) =>
            current.map((entry) => {
              if (entry.file !== file) return entry;
              const touched = entry.touched ?? {};
              return {
                ...entry,
                title:
                  !touched.title && preview.title?.trim() ? preview.title.trim() : entry.title,
                docType:
                  !touched.docType && preview.doc_type && ALLOWED_DOC_TYPES.has(preview.doc_type)
                    ? preview.doc_type
                    : entry.docType,
                docNumber:
                  !touched.docNumber && preview.document_number?.trim()
                    ? preview.document_number.trim()
                    : entry.docNumber,
                publicationDate:
                  !touched.publicationDate && preview.publication_date?.trim()
                    ? preview.publication_date.trim()
                    : entry.publicationDate,
                issuingBody:
                  !touched.issuingBody && preview.issuing_body?.trim()
                    ? preview.issuing_body.trim()
                    : entry.issuingBody,
              };
            }),
          );
        })
        .catch(() => {
          // Optional helper: manual fields stay intact if inspect endpoint is unavailable.
        });
    }
  }

  function promotedBatchItem(file: File, id: number): BatchPdf {
    // Mixing the one-file form with a batch must not drop the metadata already typed.
    const base = batchItem(file, id);
    return {
      ...base,
      title: docTitle.trim() || base.title,
      docType: docType,
      docNumber: docNumber || base.docNumber,
      officialUrl,
      publicationDate: docPublicationDate,
      issuingBody: docIssuingBody,
      classificationLevel: docClassification,
    };
  }

  function addPdfFiles(incoming: File[]) {
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    if (incoming.length === 0) return;
    // N-D1: one file stays in one-document mode. Replacing it must not ask to start a
    // batch or wipe the title and number already typed.
    if (incoming.length === 1 && batchFiles.length === 0) {
      setPdfFile(incoming[0]);
      setBatchNotice(undefined);
      inspectSingleFile(incoming[0]);
      return;
    }
    // L21: another selection adds to the list instead of replacing it.  Moving from
    // the one-file form to a batch is confirmed because it changes how files are paired
    // with metadata; the old file is shown as row 1 with the values already typed.
    const switchingFromSingle = batchFiles.length === 0 && pdfFile !== null;
    let prior: BatchPdf[] = batchFiles;
    if (switchingFromSingle && pdfFile) {
      const keep = window.confirm(
        "Bạn đang chọn 1 tệp ở chế độ một văn bản. Tệp này sẽ được đưa vào lô ở dòng 1 "
        + "với thông tin đã nhập. Kiểm tra lại từng dòng trước khi tạo bản nháp. Tiếp tục?",
      );
      if (!keep) {
        if (fileInputRef.current) fileInputRef.current.value = "";
        return;
      }
      prior = [promotedBatchItem(pdfFile, 0)];
      setBatchNotice(
        "Tệp đã chọn trước đó được giữ ở dòng 1; lô mới được nối tiếp bên dưới.",
      );
      setDocTitle("");
      setDocNumber("");
      setOfficialUrl("");
      setDocPublicationDate("");
      setDocIssuingBody("");
      singleTouchedRef.current.clear();
    }
    const known = new Set(prior.map((item) => `${item.file.name}:${item.file.size}`));
    const fresh = incoming.filter(
      (file) => !known.has(`${file.name}:${file.size}`),
    );
    const items = [...prior, ...fresh.map((file, index) =>
      batchItem(file, prior.length + index))];
    if (items.length > MAX_PDF_BATCH) {
      setErrorMsg(`Chọn tối đa ${MAX_PDF_BATCH} tệp trong mỗi lần nhập.`);
      return;
    }
    const normalized = items.map((item, id) => ({ ...item, id }));
    if (normalized.length <= 1) {
      setBatchFiles([]);
      setBatchNotice(undefined);
      const only = normalized[0]?.file ?? null;
      setPdfFile(only);
      if (only) inspectSingleFile(only);
      return;
    }
    setBatchFiles(normalized);
    setPdfFile(null);
    inspectBatchItemFiles(fresh);
  }

  function removeBatchFile(id: number) {
    setBatchFiles((items) => items
      .filter((item) => item.id !== id)
      .map((item, index) => ({ ...item, id: index })));
    setBatchNotice(undefined);
  }

  function choosePdfFiles(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    // Keep a single chosen file in the control so the browser shows its name (N-D1).
    const keepNativeName = files.length === 1 && batchFiles.length === 0;
    addPdfFiles(files);
    if (!keepNativeName) event.target.value = "";
  }

  function handlePdfDrop(event: React.DragEvent<HTMLElement>) {
    event.preventDefault();
    addPdfFiles(Array.from(event.dataTransfer.files ?? []));
  }

  function updateBatchFile(id: number, update: Partial<BatchPdf>) {
    setBatchFiles((items) => items.map((item) => item.id === id ? { ...item, ...update } : item));
  }

  async function handleUploadDraft() {
    if (!docTitle.trim()) {
      setErrorMsg("Vui lòng nhập tiêu đề văn bản.");
      return;
    }
    if (!pdfFile) {
      setErrorMsg("Vui lòng chọn tệp văn bản gốc.");
      return;
    }
    if (resubmitTarget) {
      const nextVersion = (resubmitTarget.version_number ?? 1) + 1;
      const confirmed = window.confirm(
        `Lần nhập này sẽ tạo Bản ${nextVersion} cho văn bản `
        + `${resubmitTarget.document_number ?? resubmitTarget.title}. Tiếp tục?`,
      );
      if (!confirmed) return;
    }
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    try {
      const created = await uploadAdminDraft(
        accessToken,
        draftForm(
          pdfFile,
          docTitle,
          docType,
          docNumber,
          officialUrl,
          docClassification,
          docRegistryNo,
          docExplicitAclOnly,
          docPublicationDate,
          docIssuingBody,
          resubmitTarget
            ? {
                documentId: resubmitTarget.document_id,
                // The backend compares against the current source-review revision;
                // the new upload creates the next version on its own.
                revision: resubmitTarget.source_review_revision ?? 0,
              }
            : undefined,
        ),
      );
      setStatusMsg(draftOutcome(created));
      setDocTitle("");
      setDocNumber("");
      setOfficialUrl("");
      setDocPublicationDate("");
      setDocIssuingBody("");
      singleTouchedRef.current.clear();
      setResubmitTarget(undefined);
      setDocClassification("THUONG");
      setDocRegistryNo("");
      setDocExplicitAclOnly(false);
      setPdfFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refreshAll();
    } catch (caught) {
      setErrorMsg(uploadErrorMessage(caught));
      // N-D2: a rejected file must not stay selected behind the scenes, otherwise the
      // next single selection is treated as "one file plus another" and asks to start a batch.
      if (caught instanceof ApiRequestError && caught.code === "DUPLICATE_PDF_HASH") {
        setPdfFile(null);
        if (fileInputRef.current) fileInputRef.current.value = "";
      }
    }
  }

  async function handleUploadBatch() {
    const pending = batchFiles.filter((item) => item.state !== "success");
    if (pending.length === 0) return;
    if (pending.some((item) => !item.title.trim() || !item.docType.trim())) {
      setErrorMsg("Hãy điền tiêu đề và loại văn bản cho từng tệp.");
      return;
    }
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    const controller = new AbortController();
    uploadController.current = controller;
    const epoch = uploadEpoch.current;
    let processed = 0;
    let succeeded = 0;
    let stopped = false;
    try {
      for (let index = 0; index < pending.length; index += 1) {
        if (controller.signal.aborted || uploadEpoch.current !== epoch) break;
        const item = pending[index];
        setUploadProgress({ current: index + 1, total: pending.length });
        updateBatchFile(item.id, { state: "uploading", message: "Đang nhập tệp…" });
        try {
          const result = await uploadAdminDraft(
            accessToken,
            draftForm(
              item.file,
              item.title,
              item.docType,
              item.docNumber,
              item.officialUrl,
              item.classificationLevel,
              "",
              docExplicitAclOnly,
              item.publicationDate,
              item.issuingBody,
            ),
            { signal: controller.signal },
          );
          if (uploadEpoch.current !== epoch) return;
          processed += 1;
          succeeded += 1;
          updateBatchFile(item.id, { state: "success", message: draftOutcome(result) });
        } catch (caught) {
          if (uploadEpoch.current !== epoch) return;
          processed += 1;
          const uncertain = controller.signal.aborted || !(caught instanceof ApiRequestError) ||
            caught.status === 408 || caught.status >= 500;
          const message = uncertain
            ? "Chưa xác nhận kết quả; tệp có thể đã được lưu. Hãy kiểm tra hàng đợi trước khi thử lại."
            : uploadErrorMessage(caught);
          updateBatchFile(item.id, { state: uncertain ? "unknown" : "failed", message });
          if (uncertain || caught instanceof ApiRequestError && [401, 403].includes(caught.status)) {
            stopped = true;
            break;
          }
        }
      }
      if (uploadEpoch.current !== epoch) return;
      if (controller.signal.aborted) stopped = true;
      setStatusMsg(`Đã xử lý ${processed}/${pending.length} tệp; lưu ${succeeded} bản nháp.${stopped ? " Đã dừng các tệp còn lại." : ""}`);
      await refreshAll();
    } finally {
      if (uploadController.current === controller) uploadController.current = null;
      if (uploadEpoch.current === epoch) setUploadProgress(undefined);
    }
  }

  function reviewNoteFor(versionId: string): string {
    return reviewNoteByDraft[versionId] ?? "";
  }

  function setReviewNoteFor(versionId: string, value: string) {
    setReviewNoteByDraft((prev) => ({ ...prev, [versionId]: value }));
  }

  function reviewCategoriesFor(versionId: string): string[] {
    return reviewCategoryIdsByDraft[versionId] ?? [];
  }

  function draftApproveBlockedReason(item: PdfDraftListItem): string | undefined {
    if (item.open_review_tasks > 0) {
      return `Còn ${item.open_review_tasks} tác vụ rà soát mở chưa xử lý.`;
    }
    if (reviewCategoriesFor(item.document_version_id).length === 0) {
      return "Chọn ít nhất 1 danh mục áp dụng trước khi phê duyệt.";
    }
    if (!reviewNoteFor(item.document_version_id).trim()) {
      return "Nhập ghi chú thẩm định nguồn trước khi phê duyệt.";
    }
    return undefined;
  }

  async function handleSubmitDraft(versionId: string) {
    setErrorMsg(undefined);
    try {
      await submitAdminDraft(accessToken, versionId);
      setStatusMsg("Đã chuyển bản nháp sang hàng đợi chờ thẩm định.");
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể gửi duyệt.");
    }
  }

  async function handleApproveDraft(item: PdfDraftListItem) {
    setErrorMsg(undefined);
    const categoryIds = reviewCategoriesFor(item.document_version_id);
    if (categoryIds.length === 0) {
      setErrorMsg("Chọn ít nhất một danh mục thẩm định trước khi phê duyệt.");
      return;
    }
    try {
      const res = await approveAdminDraft(accessToken, item.document_version_id, {
        category_ids: categoryIds,
        review_note: reviewNoteFor(item.document_version_id),
        resolve_all_tasks: false,
        revision: item.source_review_revision,
      });
      setStatusMsg(`Đã phê duyệt nguồn (${res.approved_nodes} điều/khoản có hiệu lực tra cứu).`);
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể phê duyệt.");
    }
  }

  async function handleRejectDraft(item: PdfDraftListItem) {
    if (!rejectReason.trim()) {
      const msg = "Hãy nhập lý do từ chối riêng trước khi từ chối bản nháp.";
      setErrorMsg(msg);
      setRejectInlineError({ versionId: item.document_version_id, message: msg });
      return;
    }
    setErrorMsg(undefined);
    setRejectInlineError(undefined);
    try {
      await rejectAdminDraft(accessToken, item.document_version_id,
        rejectReason.trim(), item.source_review_revision);
      setDrafts((current) =>
        current.filter((draft) => draft.document_version_id !== item.document_version_id),
      );
      setDraftsTotal((total) => Math.max(0, total - 1));
      setRejectReason("");
      setRejectingVersion(undefined);
      setRejectInlineError(undefined);
      setStatusMsg("Đã từ chối phiên bản tài liệu.");
      await refreshAll();
    } catch (caught) {
      const msg = caught instanceof Error ? caught.message : "Không thể từ chối.";
      setErrorMsg(msg);
      setRejectInlineError({ versionId: item.document_version_id, message: msg });
    }
  }

  async function handleCreateCategory(event: React.FormEvent) {
    event.preventDefault();
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    if (!catCode.trim() || !catName.trim()) {
      setErrorMsg("Vui lòng nhập đầy đủ mã danh mục và tên danh mục.");
      return;
    }
    try {
      const wasEditing = Boolean(editingCategoryId);
      const saveCategory = editingCategoryId
        ? (payload: { code: string; name: string }) => updateAdminCategory(accessToken, editingCategoryId, payload)
        : (payload: { code: string; name: string }) => createAdminCategory(accessToken, payload);
      const saved = await saveCategory({
        code: catCode.trim(),
        name: catName.trim(),
      });
      setCatCode("");
      setCatName("");
      setEditingCategoryId(undefined);
      // L38: keep the edited row visible instead of silently re-sorting the list.
      setLastEditedCategoryId(saved.id);
      window.setTimeout(
        () => setLastEditedCategoryId((current) => (current === saved.id ? undefined : current)),
        4000,
      );
      setStatusMsg(
        wasEditing
          ? `Đã cập nhật danh mục "${saved.name}" (${saved.code}).`
          : `Đã tạo danh mục "${saved.name}" (${saved.code}).`,
      );
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể lưu danh mục.");
    }
  }

  async function handleDeleteCategory(category: AuthorizedCategory) {
    const count = category.document_count ?? 0;
    const question = count > 0
      ? `Danh mục "${category.name}" (${category.code}) còn ${count} văn bản nên hệ thống sẽ không cho xóa. Vẫn thử xóa?`
      : `Xóa danh mục "${category.name}" (${category.code}), hiện có 0 văn bản? Quyền danh mục đã cấp được giữ lại để có thể khôi phục.`;
    if (!window.confirm(question)) return;
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    try {
      await deleteAdminCategory(accessToken, category.id);
      setStatusMsg(`Đã xóa danh mục "${category.name}". Có thể khôi phục ở mục danh mục đã xóa.`);
      await refreshAll();
    } catch (caught) {
      const count = caught instanceof ApiRequestError
        ? caught.details?.document_count : undefined;
      setErrorMsg(
        typeof count === "number"
          ? `Danh mục "${category.name}" (${category.code}) còn ${count} văn bản nên không thể xóa. Hãy chuyển hoặc xóa các văn bản trước.`
          : caught instanceof Error ? caught.message : "Không thể xóa danh mục.",
      );
    }
  }

  async function handleRestoreCategory(category: AuthorizedCategory) {
    if (!window.confirm(
      `Khôi phục danh mục "${category.name}" (${category.code}) cùng quyền đã cấp trước đây?`,
    )) return;
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    try {
      await restoreAdminCategory(accessToken, category.id);
      setLastEditedCategoryId(category.id);
      window.setTimeout(
        () => setLastEditedCategoryId((current) => (current === category.id ? undefined : current)),
        4000,
      );
      setStatusMsg(`Đã khôi phục danh mục "${category.name}".`);
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể khôi phục danh mục.");
    }
  }

  function resetUserForm() {
    setUName("");
    setUDisplay("");
    setUPass("");
    setURoles(["USER"]);
    setUReviewCats([]);
    setUCategoryIds([]);
    setUAllCategories(false);
    setUDisabled(false);
    setUMustChange(true);
    setUClearanceRank(0);
    setUClearanceExpiresAt("");
    setUClearanceNote("");
    setEditingSelf(false);
  }

  async function handleUpsertUser(event: React.FormEvent) {
    event.preventDefault();
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    if (!uName.trim() || !uDisplay.trim()) {
      setErrorMsg("Vui lòng nhập đầy đủ tên đăng nhập và họ tên hiển thị.");
      return;
    }
    const existing = users.some((u) => u.username.toLowerCase() === uName.trim().toLowerCase());
    if (!existing && uPass.trim().length < 12) {
      setErrorMsg("Tài khoản tạo mới bắt buộc có mật khẩu khởi tạo tối thiểu 12 ký tự.");
      return;
    }
    if (uPass.trim().length > 0 && uPass.trim().length < 12) {
      setErrorMsg("Mật khẩu đặt lại phải có tối thiểu 12 ký tự.");
      return;
    }
    try {
      await upsertAdminUser(accessToken, {
        username: uName.trim(),
        display_name: uDisplay.trim(),
        password: uPass || undefined,
        roles: uRoles,
        category_ids: uCategoryIds,
        review_category_ids: uRoles.includes("REVIEWER") ? uReviewCats : [],
        must_change_password: uMustChange,
        disabled: uDisabled,
        clearance_rank: uClearanceRank,
        all_categories: uAllCategories,
        clearance_expires_at: uClearanceExpiresAt ? new Date(uClearanceExpiresAt).toISOString() : null,
        clearance_note: uClearanceNote.trim() || null,
      });
      setStatusMsg(
        uPass
          ? `Đã lưu tài khoản "${uName.trim()}" và cập nhật mật khẩu mới.`
          : `Đã cập nhật thông tin và phân quyền tài khoản "${uName.trim()}".`,
      );
      resetUserForm();
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể lưu tài khoản.");
    }
  }

  async function handleToggleUserLock(u: AdminUserItem) {
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    // Lỗi 14: an automatically locked account is not `disabled`, so the next click must
    // clear the credential lock instead of locking it a second time.
    const nextDisabled = !u.disabled && !u.auto_locked;
    try {
      // L02: a dedicated endpoint so lock/unlock cannot wipe category scope.
      await lockAdminUser(accessToken, u.id, nextDisabled);
      if (uName.trim().toLowerCase() === u.username.toLowerCase()) {
        setUDisabled(nextDisabled);
      }
      setStatusMsg(
        nextDisabled
          ? `Đã khóa tài khoản "${u.username}".`
          : u.disabled && u.lock_kind !== "admin_locked"
            ? `Đã kích hoạt lại tài khoản "${u.username}".`
            : `Đã mở khóa tài khoản "${u.username}".`,
      );
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể đổi trạng thái khóa tài khoản.");
    }
  }

  async function handleDeleteUser(userId: string, username: string) {
    if (!window.confirm(`Vô hiệu hóa tài khoản "${username}" và thu hồi các phiên đăng nhập đang hoạt động?`)) return;
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    try {
      await deleteAdminUser(accessToken, userId);
      if (uName.trim().toLowerCase() === username.toLowerCase()) {
        resetUserForm();
      }
      setStatusMsg(`Đã vô hiệu hóa tài khoản "${username}"; lịch sử kiểm toán được giữ lại.`);
      await refreshAll();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể vô hiệu hóa tài khoản.");
    }
  }

  async function runMutation(action: () => Promise<void>) {
    if (mutationPending.current) return;
    mutationPending.current = true;
    setBusy(true);
    // L37: a notice belongs to the action that produced it, not the next one.
    setStatusMsg(undefined);
    setErrorMsg(undefined);
    try { await action(); }
    finally { mutationPending.current = false; setBusy(false); }
  }

  // Reuse the same controls in the queue and the selected document. Only
  // one set is mounted so notes and approval actions always target one draft.
  function draftActions(item: PdfDraftListItem) {
    return (
      <>
      {canCurate && item.status === "draft" && (
        <button
          className="secondary-button"
          onClick={() => void runMutation(() => handleSubmitDraft(item.document_version_id))}
          type="button"
        >
          <Send aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
          Gửi duyệt
        </button>
      )}
      {canCurate && item.status === "rejected" && (
        <>
          {item.review_note && (
            <p className="evidence-meta">Lý do từ chối: {item.review_note}</p>
          )}
          <button
            className="secondary-button"
            onClick={() => {
              setReviewDraftId(undefined);
              setResubmitTarget(item);
              setDocTitle(item.title);
              setDocNumber(item.document_number ?? "");
              setTab("documents");
            }}
            type="button"
          >
            <FileUp aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            Mở sửa &amp; Nộp lại
          </button>
        </>
      )}
      {canReview && item.status === "pending_review" && (
        <div className="form-stack">
          {/* N13/N14: note and categories are bound to this draft's id. */}
          <label className="field-label">
            Ghi chú thẩm định nguồn
            <input
              aria-label="Ghi chú thẩm định nguồn"
              onChange={(e) =>
                setReviewNoteFor(item.document_version_id, e.target.value)}
              placeholder="Nhập kết quả đối chiếu bản gốc và nguồn công bố (bắt buộc)..."
              type="text"
              value={reviewNoteFor(item.document_version_id)}
            />
          </label>
          <fieldset className="field-set">
            <legend>Danh mục áp dụng khi phê duyệt</legend>
            <GroupedCategoryPicker
              categories={categories}
              compact
              highlightDocType={item.doc_type}
              maxHeight={200}
              onChange={(nextIds) =>
                setReviewCategoryIdsByDraft((prev) => ({
                  ...prev,
                  [item.document_version_id]: nextIds,
                }))}
              selectedIds={reviewCategoriesFor(item.document_version_id)}
              showDocCounts
            />
          </fieldset>
          {draftApproveBlockedReason(item) && (
            <p className="evidence-meta" role="status">
              Chưa thể phê duyệt: {draftApproveBlockedReason(item)}
            </p>
          )}
          <button
            className="primary-button"
            disabled={busy || reviewCategoriesFor(item.document_version_id).length === 0
              || item.open_review_tasks > 0
              || !reviewNoteFor(item.document_version_id).trim()}
            onClick={() => void runMutation(() => handleApproveDraft(item))}
            title={
              item.open_review_tasks > 0
                ? `Còn ${item.open_review_tasks} tác vụ rà soát mở chưa xử lý`
                : reviewCategoriesFor(item.document_version_id).length === 0
                ? "Chọn ít nhất 1 danh mục áp dụng trước khi phê duyệt"
                : !reviewNoteFor(item.document_version_id).trim()
                ? "Nhập ghi chú thẩm định nguồn trước khi phê duyệt"
                : undefined
            }
            type="button"
          >
            <CheckCircle2 aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            Phê duyệt & Phát hành
          </button>
          {rejectingVersion === item.document_version_id ? (
            <div className="form-stack">
              <input
                aria-label="Lý do từ chối riêng"
                disabled={busy}
                maxLength={2000}
                onChange={(event) => {
                  setRejectReason(event.target.value);
                  if (rejectInlineError?.versionId === item.document_version_id) {
                    setRejectInlineError(undefined);
                  }
                }}
                placeholder="Lý do từ chối (bắt buộc)"
                type="text"
                value={rejectReason}
              />
              {!rejectReason.trim() && (
                <p className="evidence-meta" role="status">
                  Nhập lý do từ chối ở trên để mở khóa nút Xác nhận từ chối.
                </p>
              )}
              {rejectInlineError?.versionId === item.document_version_id && (
                <p className="status-pill status-danger" role="alert">
                  {rejectInlineError.message}
                </p>
              )}
              <div className="form-actions">
                <button
                  className="primary-button"
                  disabled={busy || !rejectReason.trim()}
                  onClick={() => void runMutation(() => handleRejectDraft(item))}
                  title={
                    !rejectReason.trim()
                      ? "Nhập lý do từ chối trước khi xác nhận"
                      : undefined
                  }
                  type="button"
                >
                  Xác nhận từ chối
                </button>
                <button
                  className="secondary-button"
                  onClick={() => {
                    setRejectingVersion(undefined);
                    setRejectReason("");
                    setRejectInlineError(undefined);
                  }}
                  type="button"
                >
                  Hủy
                </button>
              </div>
            </div>
          ) : (
            <button
              className="secondary-button"
              onClick={() => {
                setRejectingVersion(item.document_version_id);
                setRejectReason("");
                setRejectInlineError(undefined);
              }}
              type="button"
            >
              <XCircle aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Từ chối
            </button>
          )}
        </div>
      )}
      </>
    );
  }

  return (
    <div className="admin-portal" aria-label="Cổng quản trị hệ thống">
      {hideHeaderNav && pageTitle && tab !== "manage_documents" && (
        <WorkspaceHeading title={pageTitle}>
          {tab === "ai_audit" && !isSysAdmin && <span className="workspace-count">Chỉ xem</span>}
        </WorkspaceHeading>
      )}
      {!hideHeaderNav && (
        <header className="admin-header">
          <div>
            <h1>Cổng quản trị hệ thống</h1>
          </div>
          <nav className="admin-subnav" aria-label="Phân khu quản trị">
          {(canCurate || canReview || isSysAdmin) && (
            <button
              className={tab === "manage_documents" ? "primary-button" : "secondary-button"}
              aria-current={tab === "manage_documents" ? "page" : undefined}
              onClick={() => setTab("manage_documents")}
              type="button"
            >
              <FolderKanban aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Quản lý văn bản
            </button>
          )}
          {(canCurate || canReview) && (
            <button
              aria-current={tab === "documents" ? "page" : undefined}
              className={tab === "documents" ? "primary-button" : "secondary-button"}
              onClick={() => setTab("documents")}
              type="button"
            >
              <FileCheck2 aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Tài liệu & Duyệt nguồn ({draftsTotal})
            </button>
          )}
          {(canReview || isSysAdmin) && (
            <button
              aria-current={tab === "effectivity" ? "page" : undefined}
              className={tab === "effectivity" ? "primary-button" : "secondary-button"}
              onClick={() => setTab("effectivity")}
              type="button"
            >
              <Clock3 aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Hiệu lực
            </button>
          )}
          {canReview && (
            <button
              className={tab === "conflicts" ? "primary-button" : "secondary-button"}
              aria-current={tab === "conflicts" ? "page" : undefined}
              onClick={() => setTab("conflicts")}
              type="button"
            >
              <AlertTriangle aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Thẩm định mâu thuẫn
            </button>
          )}
          {canReview && (
            <button
              className={tab === "concepts" ? "primary-button" : "secondary-button"}
              aria-current={tab === "concepts" ? "page" : undefined}
              onClick={() => setTab("concepts")}
              type="button"
            >
              <BookOpen aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Từ điển khái niệm
            </button>
          )}
          {isSysAdmin && (
            <button
              className={tab === "authority_rules" ? "primary-button" : "secondary-button"}
              aria-current={tab === "authority_rules" ? "page" : undefined}
              onClick={() => setTab("authority_rules")}
              type="button"
            >
              <Landmark aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Thứ bậc văn bản
            </button>
          )}
          {isSysAdmin && (
            <button
              aria-current={tab === "categories" ? "page" : undefined}
              className={tab === "categories" ? "primary-button" : "secondary-button"}
              onClick={() => setTab("categories")}
              type="button"
            >
              <Tags aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Danh mục ({categories.length})
            </button>
          )}
          {isSysAdmin && (
            <button
              aria-current={tab === "users" ? "page" : undefined}
              className={tab === "users" ? "primary-button" : "secondary-button"}
              onClick={() => setTab("users")}
              type="button"
            >
              <Users aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Tài khoản & Phân quyền ({users.length})
            </button>
          )}
          {(isSysAdmin || isAuditor) && (
            <button
              aria-current={tab === "ai_audit" ? "page" : undefined}
              className={tab === "ai_audit" ? "primary-button" : "secondary-button"}
              onClick={() => setTab("ai_audit")}
              type="button"
            >
              <Cpu aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Mô hình AI & Kiểm toán
            </button>
          )}
        </nav>
      </header>
      )}

      {statusMsg && (
        <p className="status-pill status-success admin-alert" role="status">
          {statusMsg}
        </p>
      )}
      {errorMsg && (
        <p className="status-pill status-danger admin-alert" role="alert">
          {errorMsg}
        </p>
      )}

      {tab === "manage_documents" && (canCurate || canReview || isSysAdmin) &&
        <AdminDocumentManager key={accessToken} accessToken={accessToken} categories={categories}
          canCurate={canCurate} canReview={canReview} isSysAdmin={isSysAdmin} onChanged={refreshAll} />}

      {tab === "documents" && (
        <div className="admin-grid draft-workspace" data-reviewing={!!reviewDraft}>
          {canCurate && (
            <section className="admin-card draft-upload" aria-label="Nhập văn bản PDF nháp" hidden={!!reviewDraft}>
              <h2>Nhập văn bản nguồn</h2>
              {resubmitTarget && (
                <p className="admin-banner status" role="status">
                  Nộp lại cho văn bản{" "}
                  <strong>{resubmitTarget.document_number ?? resubmitTarget.title}</strong>:
                  lần nhập này sẽ tạo{" "}
                  <strong>Bản {(resubmitTarget.version_number ?? 1) + 1}</strong>.
                  <button
                    className="link-button"
                    onClick={() => setResubmitTarget(undefined)}
                    type="button"
                  >
                    Hủy nộp lại
                  </button>
                </p>
              )}
              <form className="form-stack" noValidate
                onDragOver={(event) => event.preventDefault()}
                onDrop={handlePdfDrop}
                onSubmit={(event) => {
                  event.preventDefault();
                  void runMutation(batchFiles.length > 0 ? handleUploadBatch : handleUploadDraft);
                }}>
                {batchFiles.length === 0 && <>
                <label className="field-label">
                  Tiêu đề văn bản
                  <input
                    disabled={busy}
                    onChange={(e) => {
                      singleTouchedRef.current.add("title");
                      setDocTitle(e.target.value);
                    }}
                    required
                    type="text"
                    value={docTitle}
                  />
                </label>
                <label className="field-label">
                  Số hiệu
                  <input
                    disabled={busy}
                    onChange={(e) => {
                      singleTouchedRef.current.add("docNumber");
                      setDocNumber(e.target.value);
                    }}
                    type="text"
                    value={docNumber}
                  />
                </label>
                <div className="compact-form-grid">
                  <label className="field-label">
                    Ngày ban hành (nếu biết)
                    <input
                      disabled={busy}
                      onChange={(e) => {
                        singleTouchedRef.current.add("publicationDate");
                        setDocPublicationDate(e.target.value);
                      }}
                      type="date"
                      value={docPublicationDate}
                    />
                  </label>
                  <label className="field-label">
                    Cơ quan ban hành
                    <input
                      disabled={busy}
                      maxLength={300}
                      onChange={(e) => {
                        singleTouchedRef.current.add("issuingBody");
                        setDocIssuingBody(e.target.value);
                      }}
                      type="text"
                      value={docIssuingBody}
                    />
                  </label>
                </div>
                <label className="field-label">
                  Loại văn bản
                  <select
                    disabled={busy}
                    onChange={(e) => {
                      singleTouchedRef.current.add("docType");
                      setDocType(e.target.value);
                    }}
                    required
                    value={docType}
                  >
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
                  Đường dẫn nguồn chính thức (HTTPS)
                  <input
                    disabled={busy}
                    onChange={(e) => setOfficialUrl(e.target.value)}
                    placeholder="https://vanban.chinhphu.vn/..."
                    type="url"
                    value={officialUrl}
                  />
                </label>
                <div className="compact-form-grid">
                  <label className="field-label">
                    Độ mật văn bản
                    <select
                      aria-label="Độ mật văn bản"
                      className={docClassification !== "THUONG" ? "classification-text-secret" : undefined}
                      disabled={busy}
                      onChange={(e) => setDocClassification(e.target.value as ClassificationLevel)}
                      value={docClassification}
                    >
                      {CLASSIFICATION_OPTIONS.filter(
                        (opt) => opt.rank <= (currentUser.clearance_rank ?? 0),
                      ).map((opt) => (
                        <option
                          className={opt.rank >= 1 ? "classification-text-secret" : undefined}
                          key={opt.level}
                          value={opt.level}
                        >
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field-label">
                    Số đăng ký / sổ bí mật (nếu có)
                    <input
                      disabled={busy}
                      maxLength={120}
                      onChange={(e) => setDocRegistryNo(e.target.value)}
                      type="text"
                      value={docRegistryNo}
                    />
                  </label>
                </div>
                </>}
                <label className="checkbox-row">
                  <input
                    checked={docExplicitAclOnly}
                    disabled={busy}
                    onChange={(e) => setDocExplicitAclOnly(e.target.checked)}
                    type="checkbox"
                  />
                  <span>Chỉ người được chỉ định đích danh mới xem được (bỏ qua toàn bộ danh mục)</span>
                </label>
                <label className="field-label">
                  Tệp văn bản gốc (PDF, Word, TXT)
                  <input
                    accept="application/pdf,.pdf,.docx,.doc,.txt,text/plain,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    disabled={busy}
                    multiple
                    onChange={choosePdfFiles}
                    ref={fileInputRef}
                    required={batchFiles.length === 0 && !pdfFile}
                    type="file"
                  />
                </label>
                {batchFiles.length === 0 && pdfFile && (
                  <p className="evidence-meta" role="status">Đã chọn tệp: {pdfFile.name}</p>
                )}
                {batchFiles.length > 0 && <>
                  <p>Tiêu đề tạm lấy từ tên tệp; kiểm tra thông tin riêng cho từng văn bản trước khi nhập.</p>
                  {batchNotice && (
                    <p className="admin-banner status" role="status">{batchNotice}</p>
                  )}
                  {batchFiles.map((item, index) => <fieldset className="form-stack" key={item.id}
                    aria-label={`Tệp ${index + 1}: ${item.file.name}`} disabled={busy || item.state === "success"}>
                    <legend>{item.file.name}</legend>
                    <label className="field-label">Tiêu đề văn bản
                      <input aria-label={`Tiêu đề tệp ${index + 1}`} required maxLength={500}
                        value={item.title}
                        onChange={(event) =>
                          updateBatchFile(item.id, {
                            title: event.target.value,
                            touched: { ...(item.touched ?? {}), title: true },
                          })} />
                    </label>
                    <label className="field-label">Loại văn bản
                      <select aria-label={`Loại văn bản tệp ${index + 1}`} required
                        value={item.docType}
                        onChange={(event) =>
                          updateBatchFile(item.id, {
                            docType: event.target.value,
                            touched: { ...(item.touched ?? {}), docType: true },
                          })}>
                        {DOC_TYPE_GROUPS.map((group) => (
                          <optgroup key={group.key} label={group.label}>
                            {group.options.map((opt) => (
                              <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                          </optgroup>
                        ))}
                      </select>
                    </label>
                    <label className="field-label">Số hiệu
                      <input aria-label={`Số hiệu tệp ${index + 1}`} maxLength={100}
                        value={item.docNumber}
                        onChange={(event) =>
                          updateBatchFile(item.id, {
                            docNumber: event.target.value,
                            touched: { ...(item.touched ?? {}), docNumber: true },
                          })} />
                    </label>
                    <div className="compact-form-grid">
                      <label className="field-label">Ngày ban hành
                        <input aria-label={`Ngày ban hành tệp ${index + 1}`} type="date"
                          value={item.publicationDate}
                          onChange={(event) =>
                            updateBatchFile(item.id, {
                              publicationDate: event.target.value,
                              touched: { ...(item.touched ?? {}), publicationDate: true },
                            })} />
                      </label>
                      <label className="field-label">Cơ quan ban hành
                        <input aria-label={`Cơ quan ban hành tệp ${index + 1}`} maxLength={300}
                          value={item.issuingBody}
                          onChange={(event) =>
                            updateBatchFile(item.id, {
                              issuingBody: event.target.value,
                              touched: { ...(item.touched ?? {}), issuingBody: true },
                            })} />
                      </label>
                      <label className="field-label">Độ mật văn bản
                        <select
                          aria-label={`Độ mật tệp ${index + 1}`}
                          className={item.classificationLevel !== "THUONG"
                            ? "classification-text-secret" : undefined}
                          value={item.classificationLevel}
                          onChange={(event) => updateBatchFile(item.id, {
                            classificationLevel: event.target.value as ClassificationLevel,
                          })}
                        >
                          {CLASSIFICATION_OPTIONS.filter(
                            (opt) => opt.rank <= (currentUser.clearance_rank ?? 0),
                          ).map((opt) => (
                            <option
                              className={opt.rank >= 1 ? "classification-text-secret" : undefined}
                              key={opt.level}
                              value={opt.level}
                            >
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                    <label className="field-label">Đường dẫn nguồn chính thức (HTTPS)
                      <input aria-label={`Đường dẫn nguồn tệp ${index + 1}`} type="url" maxLength={2000}
                        value={item.officialUrl} onChange={(event) => updateBatchFile(item.id, { officialUrl: event.target.value })} />
                    </label>
                    {item.message && <p>{item.message}</p>}
                    <button
                      className="link-button"
                      disabled={busy || item.state === "uploading"}
                      onClick={() => removeBatchFile(item.id)}
                      type="button"
                    >
                      Bỏ tệp này
                    </button>
                  </fieldset>)}
                  <button className="secondary-button" disabled={busy} type="button" onClick={() => {
                    setBatchFiles([]);
                    if (fileInputRef.current) fileInputRef.current.value = "";
                  }}>Bỏ danh sách tệp</button>
                </>}
                {uploadProgress && <p role="status">Đang nhập tệp {uploadProgress.current}/{uploadProgress.total}…</p>}
                <div className="form-actions">
                  <button className="primary-button" disabled={busy ||
                    (batchFiles.length > 0 && batchFiles.every((item) => item.state === "success"))} type="submit">
                    <FileUp aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                    {batchFiles.length === 0 ? "Tạo bản nháp" : batchFiles.some((item) => item.state !== "ready")
                      ? "Thử lại các tệp chưa thành công" : `Tạo ${batchFiles.length} bản nháp`}
                  </button>
                  {uploadProgress && <button className="secondary-button" type="button"
                    onClick={() => uploadController.current?.abort()}>Dừng nhập tệp</button>}
                </div>
              </form>
            </section>
          )}

          <section className="admin-card draft-queue" aria-label="Hàng đợi rà soát và phê duyệt">
            <h2>
              Hàng đợi nháp & Phê duyệt
              {draftsTotal > 0 ? ` (${drafts.length}/${draftsTotal})` : ""}
            </h2>
            <div className="admin-list">
              {drafts.map((item) => (
                <article className="evidence-card" data-active={reviewDraft?.document_version_id === item.document_version_id} key={item.document_version_id}>
                  <h3>
                    {item.document_number ? `${item.document_number} · ` : ""}
                    {item.title}{" "}
                    <ClassificationBadge
                      level={item.classification_level}
                      rank={item.classification_rank}
                    />
                  </h3>
                  <p className="evidence-meta">
                    Trạng thái: <strong>{DRAFT_STATUS_LABELS[item.status] ?? item.status}</strong> ·{" "}
                    {item.page_count} trang · {item.open_review_tasks} tác vụ rà soát mở · Mã băm:{" "}
                    <code>{item.sha256.slice(0, 12)}…</code>
                  </p>
                  <footer>
                    <button className="secondary-button" type="button" onClick={() => {
                        setReviewDraftId(item.document_version_id);
                        requestAnimationFrame(() => {
                          reviewRef.current?.focus({ preventScroll: true });
                          reviewRef.current?.scrollIntoView?.({ block: "start" });
                        });
                      }}>
                      Mở PDF &amp; rà soát
                    </button>
                    {!reviewDraft && draftActions(item)}
                  </footer>
                </article>
              ))}
              {drafts.length === 0 && <p>Không có bản nháp nào đang chờ xử lý.</p>}
              {drafts.length < draftsTotal && (
                <div className="action-group">
                  <button
                    className="secondary-button"
                    disabled={draftsLoadingMore}
                    onClick={() => void loadMoreDrafts()}
                    type="button"
                  >
                    {draftsLoadingMore
                      ? "Đang tải thêm…"
                      : `Tải thêm bản nháp (còn ${draftsTotal - drafts.length})`}
                  </button>
                </div>
              )}
            </div>
          </section>
          {reviewDraft && <div className="review-workspace" ref={reviewRef} tabIndex={-1}>
            <div className="review-toolbar">
              <strong>Đối chiếu hồ sơ · {DRAFT_STATUS_LABELS[reviewDraft.status] ?? reviewDraft.status}</strong>
              <button type="button" className="secondary-button" onClick={() => setReviewDraftId(undefined)}>Đóng đối chiếu</button>
            </div>
            <DraftReviewPanel key={reviewDraft.document_version_id}
            draft={reviewDraft} accessToken={accessToken}
            canResolve={canReview && reviewDraft.status === "pending_review"}
            canReextract={canCurate}
            onUpdated={refreshAll} />
            <div className="draft-decision">{draftActions(reviewDraft)}</div>
          </div>}
        </div>
      )}

      {tab === "effectivity" && (canReview || isSysAdmin) && (
        <>
          <EffectivityReviewPanel accessToken={accessToken} canReviewProposals={canReview} />
          {canReview && <LabelReviewPanel accessToken={accessToken} />}
        </>
      )}

      {tab === "conflicts" && canReview && (
        <ConflictTriagePanel accessToken={accessToken} />
      )}

      {tab === "concepts" && canReview && (
        <ConceptDictionaryPanel
          accessToken={accessToken}
          canApprove={canReview}
          currentUserId={currentUser.id}
          onChanged={refreshAudit}
        />
      )}

      {tab === "authority_rules" && isSysAdmin && (
        <AuthorityRulesPanel accessToken={accessToken} />
      )}

      {tab === "categories" && isSysAdmin && (
        <div className="admin-cat-layout">
          <section className="admin-card admin-cat-create-card" aria-label="Tạo danh mục">
            <div className="compact-card-header">
              <div>
                <h2>{editingCategoryId ? "Sửa danh mục tài liệu" : "Tạo danh mục tài liệu"}</h2>
              </div>
              <button
                className="secondary-button"
                onClick={() => {
                  setCatCode("");
                  setEditingCategoryId(undefined);
                  setCatName("");
                }}
                type="button"
              >
                <Plus aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                Tạo mới (Làm trống)
              </button>
            </div>
            <div className="category-pills category-preset-row">
              <button
                className="secondary-button"
                onClick={() => {
                  setCatCode("CONG_VU");
                  setCatName("Chế độ công vụ");
                }}
                type="button"
              >
                Mẫu: Chế độ công vụ
              </button>
              <button
                className="secondary-button"
                onClick={() => {
                  setCatCode("NGAN_SACH");
                  setCatName("Tài chính - Ngân sách");
                }}
                type="button"
              >
                Mẫu: Tài chính - Ngân sách
              </button>
              <button
                className="secondary-button"
                onClick={() => {
                  setCatCode("HANH_CHINH");
                  setCatName("Thủ tục hành chính công");
                }}
                type="button"
              >
                Mẫu: Thủ tục hành chính công
              </button>
            </div>
            <form
              className="admin-cat-form-inline"
              noValidate
              onSubmit={(event) => { event.preventDefault(); void runMutation(() => handleCreateCategory(event)); }}
            >
              <label className="field-label">
                Mã danh mục
                <input
                  onChange={(e) => setCatCode(e.target.value)}
                  placeholder="CONG_VU"
                  required
                  type="text"
                  value={catCode}
                />
              </label>
              <label className="field-label">
                Tên danh mục
                <input
                  onChange={(e) => setCatName(e.target.value)}
                  placeholder="Chế độ công vụ"
                  required
                  type="text"
                  value={catName}
                />
              </label>
              <div className="form-actions admin-cat-form-submit">
                <button className="primary-button" disabled={busy} type="submit">
                  {editingCategoryId ? "Cập nhật danh mục" : "Tạo danh mục"}
                </button>
              </div>
            </form>
          </section>
          <AdminCategoryDirectory
            busy={busy}
            categories={categories}
            lastEditedCategoryId={lastEditedCategoryId}
            onDelete={(cat) => void runMutation(() => handleDeleteCategory(cat))}
            onEdit={(cat) => {
              setEditingCategoryId(cat.id);
              setCatCode(cat.code);
              setCatName(cat.name);
            }}
          />
          {isSysAdmin && deletedCategories.length > 0 && (
            <section className="admin-card" aria-label="Danh mục đã xóa">
              <h2>Danh mục đã xóa ({deletedCategories.length})</h2>
              <p className="evidence-meta">
                Quyền tra cứu/thẩm định của các tài khoản vẫn được giữ và sẽ có hiệu lực
                trở lại khi khôi phục danh mục.
              </p>
              <div className="admin-list">
                {deletedCategories.map((cat) => (
                  <div
                    className="compact-admin-item"
                    id={`admin-category-${cat.id}`}
                    key={cat.id}
                    style={cat.id === lastEditedCategoryId
                      ? { outline: "2px solid var(--color-action)", outlineOffset: "2px" }
                      : undefined}
                  >
                    <div className="compact-admin-main">
                      <div className="compact-admin-title">
                        <strong>{cat.name}</strong>
                        <span className="compact-badge">{cat.code}</span>
                      </div>
                      <div className="compact-admin-sub">
                        Số văn bản: <strong>{cat.document_count ?? 0}</strong>
                        {cat.deleted_at
                          ? ` · đã xóa lúc ${new Date(cat.deleted_at).toLocaleString("vi-VN")}`
                          : ""}
                      </div>
                    </div>
                    <div className="form-actions">
                      <button
                        className="secondary-button"
                        disabled={busy}
                        onClick={() => void runMutation(() => handleRestoreCategory(cat))}
                        type="button"
                      >
                        <RotateCcw aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                        Khôi phục danh mục
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      {tab === "users" && isSysAdmin && (() => {
        const current = users.find((u) => u.username.toLowerCase() === uName.trim().toLowerCase());
        function showEditor() {
          requestAnimationFrame(() => editorRef.current?.focus());
        }
        const needle = userFilter.trim().toLowerCase();
        const filteredUsers = needle
          ? users.filter((u) =>
              `${u.display_name} ${u.username} ${formatRoleList(u.roles)}`
                .toLowerCase()
                .includes(needle),
            )
          : users;
        return (
        <div className="admin-users-layout">
          <section className="admin-card admin-users-table-card" aria-label="Danh sách tài khoản">
            <div className="admin-table-toolbar">
              <h2>Tài khoản trong hệ thống ({filteredUsers.length}/{users.length})</h2>
              <div className="admin-table-tools">
                <input
                  aria-label="Lọc nhanh tài khoản"
                  className="admin-quick-search"
                  onChange={(e) => setUserFilter(e.target.value)}
                  placeholder="Lọc theo tên, tài khoản, vai trò…"
                  type="search"
                  value={userFilter}
                />
                <button
                  className="secondary-button btn-compact"
                  onClick={() => { resetUserForm(); showEditor(); }}
                  type="button"
                >
                  <UserPlus aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                  Thêm tài khoản mới
                </button>
              </div>
            </div>
            <div className="ui-table-scroll">
              <table className="ui-data-table">
                <thead>
                  <tr>
                    <th>Họ tên &amp; Tài khoản</th>
                    <th>Vai trò hệ thống</th>
                    <th>Danh mục được xem</th>
                    <th>Cấp độ mật</th>
                    <th>Trạng thái</th>
                    <th aria-label="Thao tác" />
                  </tr>
                </thead>
                <tbody>
                  {filteredUsers.map((u) => (
                    <tr key={u.id} data-active={current?.id === u.id}>
                      <td>
                        <strong>{u.display_name}</strong>
                        <div className="table-subtext">{u.username}</div>
                      </td>
                      <td>{formatRoleList(u.roles)}</td>
                      <td>
                        {u.all_categories
                          ? "Tất cả danh mục"
                          : (u.category_ids ?? [])
                              .map((id) => categories.find((c) => c.id === id)?.name)
                              .filter(Boolean)
                              .join(", ") || "Chưa cấp"}
                        {(u.review_category_ids ?? []).length > 0 && (
                          <div className="table-subtext">
                            Thẩm định: {(u.review_category_ids ?? [])
                              .map((id) => categories.find((c) => c.id === id)?.name)
                              .filter(Boolean)
                              .join(", ")}
                          </div>
                        )}
                      </td>
                      <td>
                        <ClassificationBadge
                          level={u.clearance_level}
                          rank={u.clearance_rank}
                          showNormal
                        />
                      </td>
                      <td>
                        <span className={
                          u.auto_locked || u.disabled
                            ? "compact-badge locked"
                            : "compact-badge active"
                        }>
                          {u.disabled
                            ? (u.lock_kind === "admin_locked" ? "Đang bị khóa" : "Đã vô hiệu hóa")
                            : u.auto_locked
                            ? "Tạm khóa (sai mật khẩu)"
                            : "Đang hoạt động"}
                        </span>
                      </td>
                      <td>
                        <div className="table-row-actions">
                          <button
                            className="secondary-button btn-compact"
                            onClick={() => {
                              showEditor();
                              setUName(u.username);
                              setUDisplay(u.display_name);
                              setUPass("");
                              setURoles(u.roles);
                              setUReviewCats(u.review_category_ids ?? []);
                              setUCategoryIds(u.category_ids ?? []);
                              setUAllCategories(Boolean(u.all_categories));
                              setUMustChange(u.must_change_password);
                              setUDisabled(u.disabled);
                              setEditingSelf(u.id === currentUser.id);
                              setUClearanceRank(u.clearance_rank ?? 0);
                              setUClearanceExpiresAt(u.clearance_expires_at ? u.clearance_expires_at.slice(0, 10) : "");
                              setUClearanceNote(u.clearance_note ?? "");
                            }}
                            type="button"
                          >
                            <Pencil aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                            Sửa
                          </button>
                          <button
                            className="secondary-button btn-compact"
                            disabled={u.id === currentUser.id}
                            onClick={() => void runMutation(() => handleToggleUserLock(u))}
                            title={
                              u.auto_locked && !u.disabled
                                ? "Mở khóa tài khoản đang bị tạm khóa do sai mật khẩu"
                                : u.disabled
                                ? "Kích hoạt lại tài khoản và thu hồi trạng thái vô hiệu hóa"
                                : "Khóa tài khoản tạm thời"
                            }
                            type="button"
                          >
                            {u.disabled || u.auto_locked
                              ? <Unlock aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                              : <LockKeyhole aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />}
                            {u.disabled
                              ? (u.lock_kind === "admin_locked" ? "Mở khóa" : "Kích hoạt lại")
                              : u.auto_locked
                              ? "Mở khóa"
                              : "Khóa"}
                          </button>
                          <button
                            className="secondary-button btn-compact"
                            disabled={u.id === currentUser.id || u.disabled}
                            onClick={() => void runMutation(() => handleDeleteUser(u.id, u.username))}
                            title={
                              u.id === currentUser.id
                                ? "Không thể tự xóa tài khoản đang đăng nhập"
                                : u.disabled
                                ? "Tài khoản đã bị vô hiệu hóa; dùng nút Kích hoạt lại để bật lại"
                                : "Vô hiệu hóa tài khoản và giữ lịch sử kiểm toán"
                            }
                            type="button"
                          >
                            <UserX aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                            Vô hiệu hóa
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {filteredUsers.length === 0 && (
                    <tr>
                      <td className="table-empty-cell" colSpan={6}>
                        Không tìm thấy tài khoản phù hợp.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section ref={editorRef} tabIndex={-1} className="admin-card admin-user-editor-card" aria-label="Tạo hoặc cập nhật tài khoản">
            <div className="compact-card-header">
              <h2>{current ? `Cập nhật: ${current.username}` : "Thêm tài khoản mới"}</h2>
              {current && <button type="button" className="link-button" onClick={resetUserForm}>Hủy chỉnh sửa</button>}
            </div>
            <form className="form-stack" noValidate onSubmit={(event) => { event.preventDefault(); void runMutation(() => handleUpsertUser(event)); }}>
              <div className="compact-form-grid">
                <label className="field-label">
                  Tên đăng nhập
                  <input
                    onChange={(e) => setUName(e.target.value)}
                    placeholder="chuyen_vien_01"
                    required
                    type="text"
                    value={uName}
                  />
                </label>
                <label className="field-label">
                  Họ tên hiển thị
                  <input
                    onChange={(e) => setUDisplay(e.target.value)}
                    placeholder="Nguyễn Văn A"
                    required
                    type="text"
                    value={uDisplay}
                  />
                </label>
              </div>
              <label className="field-label">
                {current ? "Mật khẩu mới (để trống nếu giữ nguyên)" : "Mật khẩu khởi tạo"}
                <input
                  onChange={(e) => setUPass(e.target.value)}
                  placeholder="Tối thiểu 12 ký tự"
                  type="password"
                  value={uPass}
                />
              </label>
              <fieldset className="field-set">
                <legend>Vai trò hệ thống</legend>
                <div className="category-pills">
                  {ALL_ROLES.map((role) => (
                    <label className="fact-chip" key={role}>
                      <input
                        checked={uRoles.includes(role)}
                        disabled={editingSelf}
                        onChange={() =>
                          setURoles((prev) => {
                            const next = prev.includes(role)
                              ? prev.filter((r) => r !== role)
                              : [...prev, role];
                            if (
                              role === "REVIEWER" &&
                              next.includes("REVIEWER") &&
                              uReviewCats.length === 0 &&
                              categories.length > 0
                            ) {
                              setUReviewCats(categories.map((cat) => cat.id));
                            }
                            return next;
                          })
                        }
                        type="checkbox"
                      />
                      <span>{ROLE_LABELS[role] ?? role}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
              {uRoles.includes("REVIEWER") && (
                <fieldset className="field-set">
                  <legend>Danh mục được xác nhận hiệu lực (người duyệt)</legend>
                  <GroupedCategoryPicker
                    categories={categories}
                    getCheckboxAriaLabel={(cat) => `Duyệt hiệu lực ${cat.name}`}
                    maxHeight={280}
                    onChange={setUReviewCats}
                    selectedIds={uReviewCats}
                    showDocCounts
                  />
                </fieldset>
              )}
              <fieldset className="field-set">
                <legend>Danh mục được tra cứu</legend>
                <label className="checkbox-row">
                  <input
                    checked={uAllCategories}
                    disabled={editingSelf && !uAllCategories}
                    onChange={(e) => setUAllCategories(e.target.checked)}
                    type="checkbox"
                  />
                  <span>Truy cập tất cả danh mục</span>
                </label>
                <GroupedCategoryPicker
                  categories={categories}
                  disabled={uAllCategories}
                  getCheckboxAriaLabel={(cat) => `Tra cứu ${cat.name}`}
                  maxHeight={280}
                  onChange={setUCategoryIds}
                  selectedIds={uCategoryIds}
                  showDocCounts
                />
              </fieldset>
              <div className="compact-form-grid">
                <label className="field-label">
                  Cấp độ mật được phép truy cập
                  <select
                    aria-label="Cấp độ mật"
                    className={uClearanceRank >= 1 ? "classification-text-secret" : undefined}
                    disabled={editingSelf}
                    onChange={(e) => setUClearanceRank(Number(e.target.value))}
                    value={uClearanceRank}
                  >
                    {CLASSIFICATION_OPTIONS.map((opt) => (
                      <option
                        className={opt.rank >= 1 ? "classification-text-secret" : undefined}
                        key={opt.level}
                        value={opt.rank}
                      >
                        {opt.label} (Mức {opt.rank})
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field-label">
                  Thời hạn cấp độ mật (để trống = không thời hạn)
                  <input
                    onChange={(e) => setUClearanceExpiresAt(e.target.value)}
                    type="date"
                    value={uClearanceExpiresAt}
                  />
                </label>
              </div>
              {editingSelf && (
                <p className="evidence-meta">
                  Không thể tự đổi vai trò hoặc cấp độ mật.
                </p>
              )}
              <label className="field-label">
                Ghi chú cấp độ mật / quyết định giao quyền
                <input
                  maxLength={500}
                  onChange={(e) => setUClearanceNote(e.target.value)}
                  placeholder="Số quyết định / ghi chú"
                  type="text"
                  value={uClearanceNote}
                />
              </label>
              <label className="checkbox-row">
                <input
                  checked={uMustChange}
                  onChange={(e) => setUMustChange(e.target.checked)}
                  type="checkbox"
                />
                <span>Buộc đổi mật khẩu ở lần đăng nhập kế tiếp</span>
              </label>
              <label className="checkbox-row">
                <input
                  checked={uDisabled}
                  disabled={editingSelf}
                  onChange={(e) => setUDisabled(e.target.checked)}
                  type="checkbox"
                />
                <span>
                  Khóa tài khoản (tạm ngừng quyền đăng nhập)
                  {editingSelf ? " — không thể tự khóa chính mình" : ""}
                </span>
              </label>
              <PermissionChanges current={current} categoryNames={categoryLabelById}
                roles={uRoles} rank={uClearanceRank} all={uAllCategories} categories={uCategoryIds}
                review={uReviewCats} disabled={uDisabled} expires={uClearanceExpiresAt}
                mustChange={uMustChange} resetPassword={!!uPass} />
              <div className="form-actions">
                <button className="primary-button" disabled={busy} type="submit">
                  Lưu tài khoản
                </button>
              </div>
            </form>
          </section>
        </div>
        );
      })()}

      {tab === "ai_audit" && (
        <div className="admin-ai-section">
          <div className="admin-subtabs" role="tablist" aria-label="Chức năng AI và Kiểm toán">
            {isSysAdmin && (
              <button
                className={aiSubTab === "profiles" ? "primary-button" : "secondary-button"}
                onClick={() => switchAiSubTab("profiles")}
                type="button"
              >
                <Cpu aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                1. Mô hình AI ({registry.profiles.length})
              </button>
            )}
            {isSysAdmin && (
              <button
                className={aiSubTab === "routes" ? "primary-button" : "secondary-button"}
                onClick={() => switchAiSubTab("routes")}
                type="button"
              >
                <SlidersHorizontal aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                2. Phân công AI
              </button>
            )}
            {isSysAdmin && (
              <button
                className={aiSubTab === "embedding" ? "primary-button" : "secondary-button"}
                onClick={() => switchAiSubTab("embedding")}
                type="button"
              >
                <Database aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                Embedding (tìm theo nghĩa)
              </button>
            )}
            {isAuditor && (
              <button
                className={aiSubTab === "audit" ? "primary-button" : "secondary-button"}
                onClick={() => switchAiSubTab("audit")}
                type="button"
              >
                <ShieldCheck aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                Nhật ký Kiểm toán ({audit?.total ?? audit?.events.length ?? 0})
              </button>
            )}
          </div>

          {isSysAdmin && aiSubTab === "profiles" && (
            <ModelProfilesPanel
              accessToken={accessToken}
              onChanged={refreshAll}
              onOpenEmbedding={() => setAiSubTab("embedding")}
              registry={registry}
            />
          )}

          {isSysAdmin && aiSubTab === "routes" && (
            <AssignmentsPanel
              accessToken={accessToken}
              onChanged={refreshAll}
              onOpenEmbedding={() => setAiSubTab("embedding")}
              registry={registry}
            />
          )}

          {isSysAdmin && aiSubTab === "embedding" && (
            <EmbeddingManager accessToken={accessToken} onRegistryChanged={() => void refreshAll()} />
          )}

          {isAuditor && aiSubTab === "audit" && (
            <section className="admin-card" aria-label="Nhật ký kiểm toán bất biến">
              <div className="admin-card-title-row">
                <h2>Nhật ký kiểm toán chuỗi băm</h2>
                <span className={audit?.chain.valid ? "status-pill status-success" : "status-pill status-danger"}>
                  {audit?.chain.valid
                    ? <ShieldCheck aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                    : <ShieldAlert aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />}
                  {audit?.chain.valid === null || !audit
                    ? "Chưa kiểm tra đầy đủ chuỗi kiểm toán"
                    : audit.chain.valid
                    ? `Chuỗi băm hợp lệ (${audit.chain.checked} sự kiện)`
                    : "Cảnh báo đứt chuỗi"}
                </span>
              </div>
              <form className="compact-form-grid" aria-label="Lọc nhật ký kiểm toán" onSubmit={(event) => {
                event.preventDefault();
                if (auditFilters.from && auditFilters.to && auditFilters.from > auditFilters.to) {
                  setErrorMsg("Ngày bắt đầu không được sau ngày kết thúc.");
                  return;
                }
                setAuditQuery({ ...auditFilters, offset: 0 });
              }}>
                <label className="field-label">Loại thao tác
                  <select aria-label="Lọc theo loại thao tác" value={auditFilters.action}
                    onChange={(event) => setAuditFilters((current) => ({
                      ...current, action: event.target.value,
                    }))}>
                    <option value="">Tất cả thao tác</option>
                    {Object.entries(AUDIT_ACTION_LABELS)
                      .map(([value, label]) => ({ value, label }))
                      .sort((left, right) => left.label.localeCompare(right.label, "vi"))
                      .map((option) => (
                        <option key={option.value} value={option.value}>{option.label}</option>
                      ))}
                  </select>
                </label>
                <label className="field-label">Tài khoản
                  <input aria-label="Lọc theo tài khoản" value={auditFilters.username}
                    onChange={(event) => setAuditFilters((current) => ({
                      ...current, username: event.target.value,
                    }))} />
                </label>
                <label className="field-label">Từ ngày
                  <input aria-label="Từ ngày" type="date" value={auditFilters.from}
                    onChange={(event) => setAuditFilters((current) => ({
                      ...current, from: event.target.value,
                    }))} />
                </label>
                <label className="field-label">Đến ngày
                  <input aria-label="Đến ngày" type="date" value={auditFilters.to}
                    onChange={(event) => setAuditFilters((current) => ({
                      ...current, to: event.target.value,
                    }))} />
                </label>
                <div className="form-actions">
                  <button className="secondary-button" type="submit">
                    <Filter aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                    Áp dụng bộ lọc
                  </button>
                  <button
                    className="secondary-button"
                    onClick={() => void refreshAudit()}
                    type="button"
                  >
                    <RefreshCw aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                    Làm mới nhật ký
                  </button>
                </div>
              </form>
              <div className="audit-workspace"><div className="admin-list">
                {(() => {
                  const total = audit?.total ?? audit?.events.length ?? 0;
                  const offset = audit?.offset ?? auditQuery.offset;
                  const shown = audit?.events.length ?? 0;
                  return <p className="evidence-meta">
                    {total === 0
                      ? "Không có sự kiện khớp bộ lọc."
                      : `Đang xem ${offset + 1}–${offset + shown} / ${total} sự kiện`}
                  </p>;
                })()}
                {audit?.events.map((ev) => {
                  const detail = auditDetailText(ev);
                  return <div className="evidence-card compact-admin-item" data-active={ev.id === selectedEvent?.id} key={ev.id}>
                    <div className="compact-admin-row">
                      <strong>
                        {formatAuditAction(ev.action)} · {auditTargetText(ev)}
                      </strong>
                      <button type="button" className="link-button" aria-pressed={ev.id === selectedEvent?.id}
                        onClick={() => setAuditSelection(ev.id)}>
                        Chi tiết #{ev.event_hash.slice(0, 10)}
                      </button>
                    </div>
                    <p className="evidence-meta">
                      Tài khoản: {ev.username ?? "hệ thống"} · {formatAuditTime(ev.occurred_at)}
                    </p>
                    {detail && <p className="evidence-meta">{detail}</p>}
                    {ev.metadata && Object.keys(ev.metadata).length > 0 && (
                      <details>
                        <summary>Dữ liệu gốc</summary>
                        <pre className="ocr-page-text">{JSON.stringify(ev.metadata, null, 2)}</pre>
                      </details>
                    )}
                  </div>;
                })}
                <div className="action-group">
                  <button className="secondary-button" type="button"
                    disabled={(audit?.offset ?? auditQuery.offset) <= 0}
                    onClick={() => setAuditQuery((current) => ({
                      ...current, offset: Math.max(0, current.offset - 100),
                    }))}>
                    <ChevronLeft aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                    Trang trước
                  </button>
                  <button className="secondary-button" type="button"
                    disabled={
                      (audit?.offset ?? auditQuery.offset) + (audit?.events.length ?? 0)
                      >= (audit?.total ?? audit?.events.length ?? 0)
                    }
                    onClick={() => setAuditQuery((current) => ({
                      ...current, offset: current.offset + 100,
                    }))}>
                    Trang sau
                    <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                  </button>
                </div>
              </div>
            {selectedEvent && (
                <aside className="event-inspector" aria-label="Chi tiết sự kiện" aria-live="polite">
                  <h3>Chi tiết sự kiện</h3>
                  <strong>{formatAuditAction(selectedEvent.action)}</strong>
                  <p>{formatAuditTime(selectedEvent.occurred_at)}</p>
                  <dl>
                    <dt>Người thực hiện</dt>
                    <dd>{selectedEvent.username ?? "Hệ thống"}</dd>
                    <dt>Đối tượng</dt>
                    <dd>{auditTargetText(selectedEvent)}</dd>
                    <dt>Mã băm sự kiện</dt>
                    <dd><code>{selectedEvent.event_hash}</code></dd>
                  </dl>
                  {selectedEvent.target_id && (
                    <>
                      <h4>Cùng đối tượng trên trang này</h4>
                      <ul>
                        {audit?.events.filter((event) => event.target_type === selectedEvent.target_type &&
                          event.target_id === selectedEvent.target_id).map((event) => (
                          <li key={event.id}>
                            <time>{formatAuditTime(event.occurred_at)}</time>
                            {formatAuditAction(event.action)} · {event.username ?? "Hệ thống"}
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </aside>
              )}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
