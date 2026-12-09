import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Clock3,
  FileUp,
  PauseCircle,
  Pencil,
  PlayCircle,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import {
  ApiRequestError, approveAdminDraft, fetchAdminDocumentOriginal, fetchAdminDocumentPdf,
  getAdminDocument,
  changeAdminDocumentAvailability, createEffectivityAttestation, getAdminDocumentAcl,
  listAdminUsers, listEffectivityAttestations,
  patchAdminDocument, rejectAdminDraft,
  reprocessAdminDocument, revokeEffectivityAttestation, submitAdminDraft,
  updateAdminDocumentAcl, uploadAdminDraft,
  type EffectivityAttestationItem,
} from "../api/client";
import type {
  AdminDocumentDetail, AdminDocumentMetadata, AdminDocumentPatch, AdminDocumentSummary,
  AdminUserItem, AuthorizedCategory, ClassificationLevel, DocumentAclResponse,
} from "../types";
import { DOC_TYPE_GROUPS } from "./categoryGroups";
import { CLASSIFICATION_OPTIONS } from "./classification";
import { ClassificationBadge } from "./ClassificationBadge";
import { DraftReviewPanel } from "./DraftReviewPanel";
import { GroupedCategoryPicker } from "./GroupedCategoryPicker";
import { OcrAiPanel } from "./OcrAiPanel";
import {
  DOC_TYPE_LABELS, DOCUMENT_AVAILABILITY_LABELS, DOCUMENT_REVIEW_LABELS,
  SOURCE_FORMAT_LABELS, formatVnDate, splitLabel,
} from "./documentDisplay";
import { STATUS_LABELS } from "./effectivityLabels";

const METADATA_FIELDS = {
  title: "Trích yếu",
  document_number: "Số hiệu",
  doc_type: "Loại văn bản",
  issuing_body: "Cơ quan ban hành",
  publication_date: "Ngày ban hành",
  effective_from: "Ngày bắt đầu có hiệu lực",
  official_url: "Địa chỉ nguồn công bố",
};
const METADATA_KEYS = Object.keys(METADATA_FIELDS) as Array<keyof AdminDocumentMetadata>;
const METADATA_LIMITS = { title: 500, document_number: 120, issuing_body: 300, official_url: 2048 };
const HISTORY_TIME = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });
const HISTORY_LABELS: Record<string, string> = {
  "document.create_draft": "Nhập văn bản",
  "document.add_version": "Nhập tệp cho phiên bản mới",
  "document.submit_review": "Gửi thẩm định",
  "document.resolve_review_task": "Xử lý tác vụ thẩm định",
  "document.confirm_page_text": "Xác nhận nội dung trang",
  "document.approve_version": "Phê duyệt phiên bản",
  "document.reject_version": "Từ chối phiên bản",
  "document.reextract_source": "Trích xuất lại nguồn",
  "document.reprocess": "Xử lý lại văn bản",
  "document.edit": "Cập nhật hồ sơ",
  "document.suspend": "Tạm ngừng tra cứu",
  "document.resume": "Mở lại tra cứu",
  "document.delete": "Xóa mềm văn bản",
  "document.restore": "Khôi phục văn bản",
};

type EditMode = "metadata" | "ocr" | "reprocess" | "upload";

function metadataOf(detail: AdminDocumentDetail): AdminDocumentMetadata {
  const { title, doc_type, document_number, issuing_body, publication_date } = detail.document;
  return { title, doc_type, document_number, issuing_body, publication_date,
    effective_from: detail.effective_from ?? null, official_url: detail.official_url ?? null };
}

function sentence(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "";
  return /[.!?…]$/.test(trimmed) ? trimmed : `${trimmed}.`;
}

/** #23: one sentence, a space before "ở", and no doubled period after the reason. */
function versionUploadNotice(
  reviewStatus: string,
  reviewNote: string | null | undefined,
  nextVersion: number,
): string {
  const reason = reviewStatus === "rejected" && reviewNote?.trim()
    ? `Bản này bị từ chối với lý do: ${sentence(reviewNote)} `
    : "";
  return `${reason}Tệp mới sẽ tạo Bản ${nextVersion} ở trạng thái nháp; `
    + "ngày ban hành và ngày bắt đầu có hiệu lực của bản hiện tại được giữ lại nếu bạn không sửa.";
}

function metadataValue(key: keyof AdminDocumentMetadata, value: string | null): string {
  if (!value) return "Chưa có";
  if (key === "doc_type") return DOC_TYPE_LABELS[value] ?? "Văn bản khác";
  if (key === "publication_date" || key === "effective_from") return formatVnDate(value) ?? "Chưa có";
  return value;
}

function DocumentHistory({ history }: Pick<AdminDocumentDetail, "history">) {
  return <div className="document-detail-section">
    <h3>Lịch sử xử lý</h3>
    {history.length === 0 && <p className="evidence-meta">Chưa có nhật ký thao tác.</p>}
    <ul className="document-records">
      {history.map((entry, index) => {
        const date = new Date(entry.occurred_at);
        const changes = entry.metadata?.changes as
          Partial<Record<keyof AdminDocumentMetadata, { from: string | null; to: string | null }>> | undefined;
        const changedKeys = METADATA_KEYS.filter((key) => changes?.[key]);
        const pages = Array.isArray(entry.metadata?.pages)
          ? entry.metadata.pages.filter((page): page is number => typeof page === "number") : [];
        return <li className="compact-admin-item" key={`${entry.occurred_at}-${index}`}>
          <strong>{HISTORY_LABELS[entry.action] ?? "Cập nhật văn bản"}</strong>
          <span className="evidence-meta">
            {[Number.isNaN(date.valueOf()) ? null : HISTORY_TIME.format(date), entry.actor].filter(Boolean).join(" · ")}
          </span>
          {typeof entry.metadata?.reason === "string" && <span>{entry.metadata.reason}</span>}
          {pages.length > 0 && <span>Trang được xử lý · {pages.join(", ")}</span>}
          {changedKeys.length > 0 && <details>
            <summary>Thông tin đã thay đổi</summary>
            <ul>{changedKeys.map((key) => {
              const change = changes?.[key];
              return change && <li key={key}>
                <strong>{METADATA_FIELDS[key]}</strong> · {metadataValue(key, change.from)}
                {" → "}{metadataValue(key, change.to)}
              </li>;
            })}</ul>
          </details>}
        </li>;
      })}
    </ul>
  </div>;
}

export function AdminDocumentDetailPanel({
  accessToken, item, categories, canReview = false, isSysAdmin = false, onBack, onChanged,
}: {
  accessToken: string;
  item: AdminDocumentSummary;
  categories: AuthorizedCategory[];
  canReview?: boolean;
  isSysAdmin?: boolean;
  onBack: () => void;
  onChanged: () => Promise<void>;
}) {
  const [detail, setDetail] = useState<AdminDocumentDetail>();
  useEffect(() => {
    const level = detail?.document.classification_level as ClassificationLevel | undefined;
    if (level) setReviewClassification(level);
  }, [detail?.document.classification_level]);
  const [versionId, setVersionId] = useState(item.version_id);
  const [pageNumber, setPageNumber] = useState(1);
  const [nodePage, setNodePage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<EditMode>();
  const [showReview, setShowReview] = useState(false);
  const [expireOpen, setExpireOpen] = useState(false);
  const [expireResult, setExpireResult] = useState<"repealed" | "replaced">("repealed");
  const [expireFrom, setExpireFrom] = useState(() => {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  });
  const [expireNote, setExpireNote] = useState("");
  const [attestations, setAttestations] = useState<EffectivityAttestationItem[]>([]);
  const canManageEffectivity = canReview || isSysAdmin;

  useEffect(() => {
    if (!canManageEffectivity) return;
    let active = true;
    void listEffectivityAttestations(accessToken, item.id)
      .then((rows) => { if (active) setAttestations(Array.isArray(rows) ? rows : []); })
      .catch(() => { if (active) setAttestations([]); });
    return () => { active = false; };
  }, [accessToken, canManageEffectivity, item.id, refresh]);

  const activeExpiredAttestation = attestations.find(
    (entry) =>
      entry.status === "valid" &&
      !entry.superseded_by &&
      (entry.result === "repealed" || entry.result === "replaced"),
  );

  async function handleMarkExpired() {
    if (!expireFrom || !expireNote.trim()) {
      setError("Vui lòng nhập ngày hết hiệu lực và căn cứ/nguồn đối chiếu.");
      return;
    }
    setBusy(true);
    setError(undefined);
    setStatus(undefined);
    try {
      await createEffectivityAttestation(accessToken, {
        document_id: item.id,
        result: expireResult,
        valid_for_from: expireFrom,
        valid_for_to: null,
        source_note: expireNote.trim(),
      });
      setExpireOpen(false);
      setExpireNote("");
      setStatus("Đã đánh dấu văn bản hết hiệu lực toàn bộ (tự động tách khỏi mặc định của ứng dụng).");
      setRefresh((value) => value + 1);
      await onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể cập nhật hiệu lực.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeExpired() {
    if (!activeExpiredAttestation) return;
    setBusy(true);
    setError(undefined);
    setStatus(undefined);
    try {
      await revokeEffectivityAttestation(
        accessToken,
        activeExpiredAttestation.id,
        "Thu hồi đánh dấu hết hiệu lực từ hồ sơ quản lý văn bản.",
      );
      setStatus("Đã thu hồi trạng thái hết hiệu lực của văn bản.");
      setRefresh((value) => value + 1);
      await onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể thu hồi xác nhận hiệu lực.");
    } finally {
      setBusy(false);
    }
  }
  const [metadata, setMetadata] = useState<AdminDocumentMetadata>();
  const [ocrText, setOcrText] = useState("");
  const [newSource, setNewSource] = useState<File>();
  const [preview, setPreview] = useState<string>();
  const [reviewNote, setReviewNote] = useState("");
  // L41: rejection has its own required reason, separate from the decision note.
  const [rejectReason, setRejectReason] = useState("");
  // The reviewer confirms the effective classification together with the approval.
  const [reviewClassification, setReviewClassification] = useState<ClassificationLevel>("THUONG");
  const [reviewCategories, setReviewCategories] = useState<string[]>();
  const [editClassification, setEditClassification] = useState<ClassificationLevel>("THUONG");
  const [editClassState, setEditClassState] = useState<"active" | "extended" | "declassified" | "recalled">("active");
  const [editRegistryNo, setEditRegistryNo] = useState("");
  const [editExplicitAcl, setEditExplicitAcl] = useState(false);
  const [aclInfo, setAclInfo] = useState<DocumentAclResponse>();
  const [aclUsers, setAclUsers] = useState<AdminUserItem[]>([]);
  const [aclSelectedIds, setAclSelectedIds] = useState<string[]>([]);
  const [aclExplicitOnly, setAclExplicitOnly] = useState(false);
  const [aclReason, setAclReason] = useState("");
  const [aclSaved, setAclSaved] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const editPanel = useRef<HTMLElement>(null);
  const mutating = useRef(false);
  const fileRequest = useRef<AbortController>();
  const previewUrl = useRef<string>();

  useEffect(() => { heading.current?.focus(); }, []);
  useEffect(() => { if (mode) editPanel.current?.focus(); }, [mode]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    getAdminDocument(accessToken, item.id, versionId, pageNumber, nodePage, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setDetail(result); })
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) {
          setDetail(undefined);
          setError(caught instanceof Error ? caught.message : "Không thể tải hồ sơ.");
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [accessToken, item.id, nodePage, pageNumber, refresh, versionId]);

  useEffect(() => {
    if (!isSysAdmin) return;
    const controller = new AbortController();
    Promise.all([
      getAdminDocumentAcl(accessToken, item.id, controller.signal),
      listAdminUsers(accessToken),
    ])
      .then(([acl, users]) => {
        if (controller.signal.aborted) return;
        setAclInfo(acl);
        setAclExplicitOnly(acl.explicit_acl_only);
        setAclSelectedIds(acl.entries.filter((entry) => entry.can_query).map((entry) => entry.user_id));
        setAclUsers(users.filter((u) => !u.disabled));
      })
      .catch(() => {
        // ACL metadata stays optional when SYS_ADMIN lacks directory read or endpoint is mocked.
      });
    return () => controller.abort();
  }, [accessToken, isSysAdmin, item.id, refresh]);

  useEffect(() => () => {
    fileRequest.current?.abort();
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
    previewUrl.current = undefined;
  }, [versionId]);

  const summary = detail?.document ?? item;
  const version = detail?.versions.find((entry) => entry.id === summary.version_id);
  const unavailable = busy || loading;
  // An approved or rejected Bản is history: editing it forks a new draft (Bản N).
  const isImmutableRevision = ["approved", "rejected"].includes(summary.review_status);

  function chooseVersion(nextId: string, nextPage = 1) {
    setMode(undefined);
    setMetadata(undefined);
    setNewSource(undefined);
    setShowReview(false);
    setReviewNote("");
    setReviewCategories(undefined);
    if (nextId !== versionId) setPreview(undefined);
    setLoading(true);
    setVersionId(nextId);
    setNodePage(1);
    setPageNumber(nextPage);
  }

  function navigatePage(next: number, kind: "ocr" | "nodes") {
    setError(undefined);
    setLoading(true);
    if (kind === "ocr") setPageNumber(next);
    else setNodePage(next);
  }

  function documentErrorMessage(caught: unknown): string {
    if (caught instanceof ApiRequestError && caught.code === "DUPLICATE_PDF_HASH") {
      const raw = caught.details?.duplicate_of;
      if (raw && typeof raw === "object") {
        const duplicate = raw as {
          title?: string; document_number?: string | null; version_number?: number;
        };
        const label = [duplicate.document_number, duplicate.title]
          .filter(Boolean).join(" · ");
        return `Bản PDF này đã có trong văn bản ${label || "(không rõ)"} — Bản `
          + `${duplicate.version_number ?? "?"}. Hãy mở văn bản đó để thêm phiên bản.`;
      }
      return "Bản PDF này đã được nhập trước đó nhưng bạn không đủ quyền xem chi tiết.";
    }
    return caught instanceof Error ? caught.message : "Không thể thực hiện thao tác.";
  }

  async function runMutation(action: () => Promise<void>) {
    if (mutating.current || loading) return;
    mutating.current = true;
    setBusy(true);
    setError(undefined);
    setStatus(undefined);
    try {
      await action();
    } catch (caught) {
      setError(documentErrorMessage(caught));
    } finally {
      mutating.current = false;
      setBusy(false);
    }
  }

  async function handleAvailability(action: "suspend" | "resume") {
    // L39: suspend/resume from the detail page, with the required reason.
    const reason = window.prompt(
      action === "suspend"
        ? "Lý do tạm ngừng tra cứu văn bản:"
        : "Lý do mở lại tra cứu văn bản:",
    )?.trim();
    if (!reason) return;
    await runMutation(async () => {
      await changeAdminDocumentAvailability(accessToken, [item.id], action, reason);
      setStatus(
        action === "suspend"
          ? "Đã tạm ngừng tra cứu văn bản."
          : "Đã mở lại tra cứu văn bản.",
      );
      await onChanged();
      await reload();
    });
  }

  async function reload() {
    setLoading(true);
    setRefresh((value) => value + 1);
    await onChanged();
  }

  async function savePatch(patch: AdminDocumentPatch, keepPage: boolean) {
    await runMutation(async () => {
      const result = await patchAdminDocument(accessToken, item.id, summary.version_id, patch);
      chooseVersion(result.version_id, keepPage ? pageNumber : 1);
      setStatus(result.status === "draft"
        ? "Đã lưu bản nháp. Gửi duyệt để thẩm định các thay đổi."
        : "Đã cập nhật thông tin và áp dụng ngay trên bản hiện tại, không tạo bản mới.");
      await reload();
    });
  }

  function saveMetadata() {
    if (!detail || !metadata) return;
    const previous = metadataOf(detail);
    const patch: AdminDocumentPatch = { revision: detail.revision };
    for (const key of METADATA_KEYS) {
      if (metadata[key] === previous[key]) continue;
      const next = metadata[key]?.trim() || null;
      if (next !== previous[key]) Object.assign(patch, { [key]: next });
    }
    const prevLevel = (detail.document.classification_level ?? "THUONG") as ClassificationLevel;
    const prevState = detail.document.classification_state ?? "active";
    const prevRegistry = detail.document.secret_registry_no ?? "";
    const prevExplicit = Boolean(detail.document.explicit_acl_only);
    if (editClassification !== prevLevel) patch.classification_level = editClassification;
    if (editClassState !== prevState) patch.classification_state = editClassState;
    if (editRegistryNo.trim() !== prevRegistry) patch.secret_registry_no = editRegistryNo.trim() || null;
    if (editExplicitAcl !== prevExplicit) patch.explicit_acl_only = editExplicitAcl;
    if (Object.keys(patch).length === 1) {
      setMode(undefined);
      return;
    }
    // Only the version fields fork a new draft on the server; độ mật is applied in place,
    // so the confirmation must not promise Bản N for it alone (N12).
    const forksRevision = METADATA_KEYS.some((key) => key in patch);
    if (forksRevision && isImmutableRevision && !confirmNewVersion()) return;
    void savePatch(patch, false);
  }

  function confirmNewVersion(): number | undefined {
    if (!detail) return undefined;
    const nextVersion = (detail.versions[0]?.version_number ?? summary.version_number) + 1;
    const line = summary.review_status === "approved"
      ? "Văn bản đã được phê duyệt."
      : summary.review_status === "rejected"
        ? "Phiên bản này đã bị từ chối."
        : "Phiên bản này cần một bản mới.";
    if (window.confirm(`${line} Lưu thay đổi sẽ tạo Bản ${nextVersion} ở trạng thái nháp. Tiếp tục?`)) {
      return nextVersion;
    }
    return undefined;
  }

  function startEdit(nextMode: EditMode) {
    // The metadata dialog also edits độ mật, a document attribute the server applies in
    // place. It confirms a new Bản only when a version field changed (N12), which is
    // decided in saveMetadata once the user presses Lưu.
    if (nextMode === "metadata") {
      setMode(nextMode);
      return;
    }
    if (isImmutableRevision && !confirmNewVersion()) return;
    setMode(nextMode);
  }

  async function uploadVersion() {
    if (!detail || !newSource) return;
    const nextVersion = confirmNewVersion();
    if (!nextVersion) return;
    await runMutation(async () => {
      const form = new FormData();
      form.append("file", newSource);
      form.append("document_id", item.id);
      form.append("revision", String(detail.revision));
      form.append("classification_level", detail.document.classification_level ?? "THUONG");
      for (const [key, value] of Object.entries(metadataOf(detail))) {
        if (value) form.append(key, value);
      }
      const created = await uploadAdminDraft(accessToken, form);
      chooseVersion(created.document_version_id);
      setStatus(created.potential_duplicates?.length
        ? `Đã tạo Bản ${nextVersion} (nháp). Có thể trùng nội dung, cần đối chiếu nguồn.`
        : `Đã tạo Bản ${nextVersion} (nháp) từ tệp mới; Bản này cần được thẩm định.`);
      await reload();
    });
  }

  async function openSource(asPdf: boolean) {
    if (fileRequest.current || unavailable) return;
    const controller = new AbortController();
    fileRequest.current = controller;
    await runMutation(async () => {
      try {
        if (asPdf) {
          const blob = await fetchAdminDocumentPdf(accessToken, item.id, summary.version_id, controller.signal);
          if (controller.signal.aborted) return;
          if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
          previewUrl.current = URL.createObjectURL(blob);
          setPreview(previewUrl.current);
        } else {
          const file = await fetchAdminDocumentOriginal(accessToken, item.id, summary.version_id, controller.signal);
          if (controller.signal.aborted) return;
          const url = URL.createObjectURL(file.blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = file.filename;
          document.body.appendChild(link);
          link.click();
          link.remove();
          window.setTimeout(() => URL.revokeObjectURL(url), 15000);
        }
      } catch (caught) {
        if (!controller.signal.aborted) throw caught;
      } finally {
        if (fileRequest.current === controller) fileRequest.current = undefined;
      }
    });
  }

  async function decide(approved: boolean) {
    if (!detail) return;
    if (approved && !reviewNote.trim()) return;
    if (!approved && !rejectReason.trim()) return;
    await runMutation(async () => {
      if (approved) {
        await approveAdminDraft(accessToken, summary.version_id, {
          category_ids: reviewCategories ?? detail.categories.map((category) => category.id),
          review_note: reviewNote.trim(), resolve_all_tasks: false, revision: detail.revision,
          classification_level: reviewClassification,
        });
      } else {
        await rejectAdminDraft(
          accessToken, summary.version_id, rejectReason.trim(), detail.revision,
        );
      }
      setReviewNote("");
      setRejectReason("");
      setShowReview(false);
      setStatus(approved ? "Đã phê duyệt phiên bản." : "Đã từ chối phiên bản.");
      await reload();
    });
  }

  const categoryIds = reviewCategories ?? detail?.categories.map((category) => category.id) ?? [];
  const availableCategories = categories.length ? categories : detail?.categories ?? [];
  const ocr = detail?.page;
  const ocrEditable = ocr && (ocr.extraction_method === "local_ocr" || ocr.text_quality === "needs_ocr");
  const pageSize = detail?.node_page_size ?? 25;

  return <section className="admin-card admin-document-detail" aria-label="Hồ sơ văn bản">
    <button type="button" className="secondary-button" onClick={onBack} disabled={busy}>
      <ArrowLeft aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
      Về danh sách văn bản
    </button>
    <header className="document-detail-header">
      <p className="evidence-meta">{summary.document_number ?? "Chưa có số hiệu"}</p>
      <h2 tabIndex={-1} ref={heading}>{summary.title}</h2>
      <div className="capability-pills">
        <span className="compact-badge">{DOCUMENT_REVIEW_LABELS[summary.review_status]}</span>
        <span className="compact-badge">{STATUS_LABELS[summary.effectivity ?? "unknown"]}</span>
        <span className="compact-badge">{DOCUMENT_AVAILABILITY_LABELS[summary.availability]}</span>
        {version?.retired && <span className="compact-badge">Đã được thay bằng bản sửa</span>}
      </div>
      {summary.review_status === "rejected" && version?.review_note && (
        <p className="admin-banner status" role="status">
          Lý do từ chối: {version.review_note}
        </p>
      )}
    </header>
    {error && <div className="admin-banner error" role="alert">
      <p>{error}</p>
      <button className="secondary-button" type="button" disabled={unavailable} onClick={() => {
        setMode(undefined);
        setError(undefined);
        void reload();
      }}>Tải lại hồ sơ</button>
    </div>}
    {status && <p className="admin-banner status" role="status">{status}</p>}
    {loading && <p role="status">Đang tải hồ sơ văn bản…</p>}
    {detail && <div className="document-detail-content" aria-busy={loading}>
      <label className="field-label document-version">Phiên bản
        <select value={versionId} disabled={unavailable || Boolean(mode)} onChange={(event) => {
          setError(undefined);
          setStatus(undefined);
          chooseVersion(event.target.value);
        }}>
          {detail.versions.map((entry, index) => {
            const isCurrent = !entry.retired
              && entry.review_status === "approved"
              && detail.versions.findIndex((candidate) =>
                candidate.review_status === "approved" && !candidate.retired) === index;
            return <option key={entry.id} value={entry.id}>
              Bản {entry.version_number} · {DOCUMENT_REVIEW_LABELS[entry.review_status]}
              {isCurrent ? " · Đang dùng" : ""}
              {entry.retired ? " · Đã thay bằng bản sửa" : ""}
            </option>;
          })}
        </select>
      </label>
      <div className="document-detail-section">
        <h3>Thông tin văn bản</h3>
        <dl className="document-metadata">
          {METADATA_KEYS.filter((key) => key !== "title" && key !== "document_number").map((key) =>
            <div key={key}>
              <dt>{METADATA_FIELDS[key]}</dt><dd>{metadataValue(key, metadataOf(detail)[key])}</dd>
            </div>)}
          <div>
            <dt>Độ mật</dt>
            <dd>
              <ClassificationBadge
                level={summary.classification_level as ClassificationLevel | undefined}
                rank={summary.classification_rank}
                showNormal
              />
              {summary.explicit_acl_only && " · Chỉ định đích danh"}
            </dd>
          </div>
          {summary.secret_registry_no && (
            <div><dt>Số sổ bí mật</dt><dd>{summary.secret_registry_no}</dd></div>
          )}
          <div><dt>Danh mục</dt><dd>{detail.categories.map((category) => category.name).join(", ") || "Chưa gắn"}</dd></div>
        </dl>
        {summary.can_edit && !mode && <div className="action-group">
          <button className="secondary-button" type="button" disabled={unavailable}
            onClick={() => {
              setMetadata(metadataOf(detail));
              setEditClassification((detail.document.classification_level ?? "THUONG") as ClassificationLevel);
              setEditClassState(detail.document.classification_state ?? "active");
              setEditRegistryNo(detail.document.secret_registry_no ?? "");
              setEditExplicitAcl(Boolean(detail.document.explicit_acl_only));
              startEdit("metadata");
            }}>
            <Pencil aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
            Sửa thông tin
          </button>
          <button className="secondary-button" type="button" disabled={unavailable}
            onClick={() => startEdit("reprocess")}>
            <RefreshCw aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
            Xử lý lại từ tệp gốc
          </button>
          {(summary.review_status === "approved" || summary.review_status === "rejected") &&
            <button className="secondary-button" type="button" disabled={unavailable}
              onClick={() => setMode("upload")}>
              <FileUp aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              {summary.review_status === "rejected"
                ? "Nộp lại bản mới từ tệp"
                : "Thêm phiên bản từ tệp mới"}
            </button>}
          {summary.availability === "active" && (
            <button className="secondary-button" type="button" disabled={unavailable}
              onClick={() => void handleAvailability("suspend")}>
              <PauseCircle aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              Tạm ngừng tra cứu
            </button>
          )}
          {summary.availability === "suspended" && (
            <button className="secondary-button" type="button" disabled={unavailable}
              onClick={() => void handleAvailability("resume")}>
              <PlayCircle aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              Mở lại tra cứu
            </button>
          )}
        </div>}
        {canManageEffectivity && summary.review_status === "approved" && !mode && (
          <div className="action-group" style={{ marginTop: "0.5rem" }}>
            {summary.effectivity !== "repealed" && summary.effectivity !== "replaced" ? (
              <button
                className="secondary-button"
                disabled={unavailable}
                onClick={() => {
                  setExpireOpen((open) => !open);
                  setError(undefined);
                }}
                type="button"
              >
                <Clock3 aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                Đánh dấu hết hiệu lực toàn bộ
              </button>
            ) : activeExpiredAttestation ? (
              <button
                className="secondary-button"
                disabled={unavailable}
                onClick={() => void handleRevokeExpired()}
                type="button"
              >
                <RotateCcw aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                Thu hồi trạng thái hết hiệu lực
              </button>
            ) : null}
          </div>
        )}
        {expireOpen && canManageEffectivity && (
          <section className="document-confirmation" aria-label="Đánh dấu hết hiệu lực toàn bộ">
            <h3>Đánh dấu hết hiệu lực toàn bộ</h3>
            <p className="evidence-meta">
              Văn bản sẽ tự động tách khỏi kết quả mặc định của Tìm kiếm, Hỏi đáp, So sánh và Rà soát
              mâu thuẫn kể từ ngày hết hiệu lực (vô thời hạn cho đến khi thu hồi).
            </p>
            <div className="effectivity-attest-form">
              <label className="field-label">
                Trạng thái
                <select
                  value={expireResult}
                  onChange={(event) => setExpireResult(event.target.value as "repealed" | "replaced")}
                >
                  <option value="repealed">Hết hiệu lực toàn bộ (bãi bỏ)</option>
                  <option value="replaced">Bị thay thế toàn bộ</option>
                </select>
              </label>
              <label className="field-label">
                Hết hiệu lực từ ngày
                <input
                  type="date"
                  value={expireFrom}
                  onChange={(event) => setExpireFrom(event.target.value)}
                />
              </label>
              <label className="field-label">
                Căn cứ / nguồn đối chiếu
                <input
                  placeholder="Ví dụ: Bị bãi bỏ theo Nghị định .../2026/NĐ-CP"
                  value={expireNote}
                  onChange={(event) => setExpireNote(event.target.value)}
                />
              </label>
              <div className="action-group">
                <button
                  className="primary-button"
                  disabled={busy}
                  onClick={() => void handleMarkExpired()}
                  type="button"
                >
                  Xác nhận hết hiệu lực
                </button>
                <button
                  className="secondary-button"
                  disabled={busy}
                  onClick={() => setExpireOpen(false)}
                  type="button"
                >
                  Hủy
                </button>
              </div>
            </div>
          </section>
        )}
        {mode === "metadata" && metadata && <section className="document-confirmation" tabIndex={-1} ref={editPanel}>
          <h3>Sửa thông tin phiên bản</h3>
          <p>Thay đổi nội dung cần thẩm định lại; thay đổi độ mật có hiệu lực kiểm soát truy cập ngay.</p>
          <form className="form-stack" onSubmit={(event) => { event.preventDefault(); saveMetadata(); }}>
            <div className="compact-form-grid">
              {METADATA_KEYS.map((key) => <label className="field-label" key={key}>
                {METADATA_FIELDS[key]}
                {key === "doc_type" ? <select value={metadata[key]} disabled={unavailable}
                  onChange={(event) => setMetadata({ ...metadata, [key]: event.target.value })}>
                  {!DOC_TYPE_LABELS[metadata[key]] && <option value={metadata[key]}>Loại hiện tại</option>}
                  {DOC_TYPE_GROUPS.map((group) => (
                    <optgroup key={group.key} label={group.label}>
                      {group.options.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </optgroup>
                  ))}
                </select> : <input value={metadata[key] ?? ""} required={key === "title"} disabled={unavailable}
                  maxLength={METADATA_LIMITS[key as keyof typeof METADATA_LIMITS]}
                  type={key === "publication_date" || key === "effective_from" ? "date" : key === "official_url" ? "url" : "text"}
                  onChange={(event) => setMetadata({ ...metadata, [key]: event.target.value })} />}
              </label>)}
              <label className="field-label">Độ mật
                <select
                  className={editClassification !== "THUONG" ? "classification-text-secret" : undefined}
                  value={editClassification}
                  disabled={unavailable}
                  onChange={(event) => setEditClassification(event.target.value as ClassificationLevel)}>
                  {CLASSIFICATION_OPTIONS.map((opt) => (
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
              <label className="field-label">Trạng thái bảo mật
                <select value={editClassState} disabled={unavailable}
                  onChange={(event) => setEditClassState(event.target.value as typeof editClassState)}>
                  <option value="active">Đang bảo vệ</option>
                  <option value="extended">Gia hạn</option>
                  <option value="declassified">Giải mật</option>
                  <option value="recalled">Thu hồi</option>
                </select>
              </label>
              <label className="field-label">Số sổ bí mật
                <input type="text" maxLength={120} disabled={unavailable} value={editRegistryNo}
                  onChange={(event) => setEditRegistryNo(event.target.value)} />
              </label>
            </div>
            <label className="checkbox-row">
              <input type="checkbox" checked={editExplicitAcl} disabled={unavailable}
                onChange={(event) => setEditExplicitAcl(event.target.checked)} />
              <span>Chỉ người được chỉ định đích danh (bỏ qua toàn bộ danh mục)</span>
            </label>
            <div className="action-group">
              <button className="primary-button" type="submit" disabled={unavailable || !metadata.title.trim()}>
                Lưu thông tin
              </button>
              <button className="secondary-button" type="button" disabled={busy} onClick={() => setMode(undefined)}>Hủy sửa</button>
            </div>
          </form>
        </section>}
        {mode === "reprocess" && <section className="document-confirmation" tabIndex={-1} ref={editPanel}>
          <h3>Xử lý lại từ tệp gốc</h3>
          <p>Hệ thống trích xuất lại nội dung để thẩm định. Kết quả có thể thay thế chữ OCR đã chỉnh trong bản nháp.</p>
          <div className="action-group">
            <button className="primary-button" type="button" disabled={unavailable} onClick={() => void runMutation(async () => {
              const next = await reprocessAdminDocument(accessToken, item.id, summary.version_id, detail.revision);
              chooseVersion(next.version_id);
              setStatus("Đã xử lý lại nguồn. Cần thẩm định bản nháp.");
              await reload();
            })}>Xác nhận xử lý lại</button>
            <button className="secondary-button" type="button" disabled={busy} onClick={() => setMode(undefined)}>Hủy thao tác</button>
          </div>
        </section>}
        {mode === "upload" && <section className="document-confirmation" tabIndex={-1} ref={editPanel}>
          <h3>{summary.review_status === "rejected"
            ? "Nộp lại bản mới từ tệp"
            : "Thêm phiên bản từ tệp mới"}</h3>
          <p className="admin-banner status">
            {versionUploadNotice(
              summary.review_status,
              version?.review_note,
              (detail.versions[0]?.version_number ?? summary.version_number) + 1,
            )}
          </p>
          <p>Hệ thống lưu tệp mới thành bản nháp của văn bản này và giữ lại các phiên bản trước.</p>
          <form className="form-stack" onSubmit={(event) => {
            event.preventDefault();
            void uploadVersion();
          }}>
            <label className="field-label">Tệp nguồn của phiên bản mới (PDF, Word, TXT)
              <input type="file" required disabled={unavailable} accept=".pdf,.docx,.doc,.txt"
                onChange={(event) => setNewSource(event.target.files?.[0])} />
            </label>
            <div className="action-group">
              <button className="primary-button" type="submit" disabled={unavailable || !newSource}>Tạo phiên bản nháp</button>
              <button className="secondary-button" type="button" disabled={busy}
                onClick={() => { setNewSource(undefined); setMode(undefined); }}>Hủy thao tác</button>
            </div>
          </form>
        </section>}
      </div>
      {summary.can_read ? <>
        <div className="document-detail-section">
          <h3>Tệp nguồn và nội dung OCR</h3>
          <p className="evidence-meta">{detail.original_filename ?? version?.original_filename}
            {version?.source_format && ` · ${SOURCE_FORMAT_LABELS[version.source_format] ?? "Tệp nguồn"}`}
            {` · ${detail.page_count} trang`}</p>
          <div className="action-group">
            <button className="secondary-button" type="button" disabled={unavailable}
              onClick={() => void openSource(false)}>Tải tệp gốc</button>
            <button className="secondary-button" type="button" disabled={unavailable}
              onClick={() => {
                if (preview) {
                  if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
                  previewUrl.current = undefined;
                  setPreview(undefined);
                } else void openSource(true);
              }}>{preview ? "Đóng bản xem PDF" : "Xem bản PDF"}</button>
          </div>
          {preview && <iframe className="pdf-frame document-source-preview" title="PDF đối chiếu nội dung"
            src={`${preview}#page=${pageNumber}`} />}
          {detail.page_count > 0 && <nav className="document-pagination" aria-label="Phân trang OCR">
            <button className="secondary-button" type="button" disabled={unavailable || Boolean(mode) || pageNumber <= 1}
              onClick={() => navigatePage(pageNumber - 1, "ocr")}>Trang OCR trước</button>
            <span>Trang {pageNumber}/{detail.page_count}</span>
            <button className="secondary-button" type="button"
              disabled={unavailable || Boolean(mode) || pageNumber >= detail.page_count}
              onClick={() => navigatePage(pageNumber + 1, "ocr")}>Trang OCR sau</button>
          </nav>}
          {ocr && <>
            <p className="evidence-meta">
              {ocr.extraction_method === "local_ocr" ? "Chữ OCR từ bản scan" : "Chữ trích xuất từ PDF"}
              {" · "}{ocr.reviewed ? "Đã đối chiếu trang" : ocr.text_quality !== "usable"
                ? "Cần đối chiếu với bản gốc" : "Chưa xác nhận riêng"}
              {Boolean(ocr.diagnostics?.flags?.length) && " · Có cảnh báo nhận dạng"}
            </p>
            {mode === "ocr" ? <section className="document-confirmation" tabIndex={-1} ref={editPanel}>
              <form className="form-stack" onSubmit={(event) => {
                event.preventDefault();
                void savePatch({ revision: detail.revision, ocr_page: {
                  page_number: ocr.page_number, text: ocrText,
                } }, true);
              }}>
                <label className="field-label">Chữ OCR đã đối chiếu
                  <textarea rows={10} value={ocrText} maxLength={50000} disabled={unavailable}
                    onChange={(event) => setOcrText(event.target.value)} />
                </label>
                <p>Trang đã sửa cần được thẩm định lại với bản gốc.</p>
                <div className="action-group">
                  <button className="primary-button" type="submit"
                    disabled={unavailable || ocrText === (ocr.text ?? "")}>Lưu sửa OCR</button>
                  <button className="secondary-button" type="button" disabled={busy} onClick={() => setMode(undefined)}>Hủy sửa</button>
                </div>
              </form>
            </section> : <details>
              <summary>Xem chữ trích xuất của trang {ocr.page_number}</summary>
              <pre className="ocr-page-text">{ocr.text || "(Chưa có chữ trích xuất)"}</pre>
            </details>}
            {summary.can_edit && ocrEditable && !mode && <>
              <button type="button" className="secondary-button"
                disabled={unavailable} onClick={() => { setOcrText(ocr.text ?? ""); setMode("ocr"); }}>Sửa chữ OCR</button>
              <OcrAiPanel
                accessToken={accessToken}
                currentText={ocr.text ?? ""}
                disabled={unavailable}
                documentId={item.id}
                onApplied={async (applied) => {
                  chooseVersion(applied.version_id, pageNumber);
                  setStatus("Đã áp dụng đề xuất OCR AI vào bản nháp. Gửi duyệt để thẩm định.");
                  await reload();
                }}
                pageNumber={ocr.page_number}
                revision={detail.revision}
                versionId={summary.version_id}
              />
            </>}
          </>}
        </div>
        <div className="document-detail-section">
          <h3>Điều, khoản và điểm</h3>
          <p className="evidence-meta">{detail.node_count} mục trích xuất</p>
          <ul className="document-records">
            {detail.nodes.map((node) => {
              const { label, heading: nodeHeading } = splitLabel(node.label ?? "", node.node_type, node.path);
              return <li key={node.id} className={`document-node document-node--${node.node_type}`}>
                <details>
                  <summary><strong>{label}</strong>{nodeHeading ? ` · ${nodeHeading}` : ""}
                    {node.page_start ? ` · trang ${node.page_start}${node.page_end && node.page_end !== node.page_start
                      ? `–${node.page_end}` : ""}` : ""}
                  </summary>
                  <pre className="ocr-page-text">{node.text}</pre>
                </details>
              </li>;
            })}
          </ul>
          {detail.node_count > pageSize && <nav className="document-pagination" aria-label="Phân trang điều khoản">
            <button className="secondary-button" type="button" disabled={unavailable || Boolean(mode) || nodePage <= 1}
              onClick={() => navigatePage(nodePage - 1, "nodes")}>Mục trước</button>
            <span>Trang {nodePage}/{Math.ceil(detail.node_count / pageSize)}</span>
            <button className="secondary-button" type="button"
              disabled={unavailable || Boolean(mode) || nodePage * pageSize >= detail.node_count}
              onClick={() => navigatePage(nodePage + 1, "nodes")}>Mục sau</button>
          </nav>}
          <p className="evidence-meta">Chỉ mục theo nghĩa: {detail.embedding.index_ready
            ? `${detail.embedding.indexed_nodes}/${detail.embedding.total_nodes} mục đã lập chỉ mục`
            : "Chưa có chỉ mục hoạt động"}
            {detail.embedding.index_ready
              && detail.embedding.indexed_nodes === 0
              && detail.embedding.total_nodes > 0
              && " (Quản trị viên có thể bổ sung vector tại mục Mô hình AI & Kiểm toán → Embedding)"}</p>
        </div>
      </> : <p className="evidence-meta">Tài khoản này chỉ có quyền xem thông tin quản lý của văn bản.</p>}
      {(detail.can_review || detail.can_submit) && <div className="document-detail-section">
        <h3>Thẩm định phiên bản</h3>
        <p className="evidence-meta">{detail.open_review_tasks} tác vụ cần xử lý</p>
        {detail.can_submit && <button className="primary-button" type="button" disabled={unavailable || Boolean(mode)}
          onClick={() => void runMutation(async () => {
            await submitAdminDraft(accessToken, summary.version_id);
            setStatus("Đã gửi phiên bản sang hàng đợi thẩm định.");
            await reload();
          })}>Gửi duyệt</button>}
        {detail.can_review && <>
          <button className="secondary-button" type="button" disabled={unavailable || Boolean(mode)}
            aria-expanded={showReview} onClick={() => setShowReview(!showReview)}>
            {showReview ? "Thu phần thẩm định" : "Mở PDF và thẩm định"}
          </button>
          {showReview && <>
            <DraftReviewPanel draft={{
              document_id: summary.id, document_version_id: summary.version_id, title: summary.title,
              doc_type: summary.doc_type, document_number: summary.document_number, status: summary.review_status,
              sha256: "", page_count: detail.page_count, open_review_tasks: detail.open_review_tasks,
              detected_issue_date: summary.publication_date, detected_effective_from: detail.effective_from,
            }} accessToken={accessToken} canResolve canReextract={false} onUpdated={reload} />
            <label className="field-label">Ghi chú quyết định
              <textarea value={reviewNote} maxLength={2000} disabled={unavailable}
                onChange={(event) => setReviewNote(event.target.value)} />
            </label>
            <label className="field-label">Lý do từ chối riêng (bắt buộc khi từ chối)
              <input aria-label="Lý do từ chối riêng" maxLength={2000} disabled={unavailable}
                value={rejectReason} onChange={(event) => setRejectReason(event.target.value)} />
            </label>
            <label className="field-label">Độ mật khi phê duyệt
              <select
                aria-label="Độ mật khi phê duyệt"
                className={reviewClassification !== "THUONG" ? "classification-text-secret" : undefined}
                disabled={unavailable}
                onChange={(event) => setReviewClassification(event.target.value as ClassificationLevel)}
                value={reviewClassification}
              >
                {CLASSIFICATION_OPTIONS.map((option) => (
                  <option
                    className={option.rank >= 1 ? "classification-text-secret" : undefined}
                    key={option.level}
                    value={option.level}
                  >
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <fieldset className="field-set" disabled={unavailable}>
              <legend>Danh mục áp dụng</legend>
              <GroupedCategoryPicker
                categories={availableCategories}
                compact
                disabled={unavailable}
                highlightDocType={detail.document.doc_type}
                maxHeight={200}
                onChange={setReviewCategories}
                selectedIds={categoryIds}
                showDocCounts
              />
            </fieldset>
            <div className="action-group">
              {(detail.open_review_tasks > 0 || !reviewNote.trim() || !categoryIds.length) && (
                <p className="evidence-meta" role="status">
                  Chưa thể phê duyệt: {detail.open_review_tasks > 0
                    ? `còn ${detail.open_review_tasks} tác vụ rà soát mở`
                    : !categoryIds.length
                      ? "chọn ít nhất 1 danh mục"
                      : "nhập ghi chú quyết định"}.
                </p>
              )}
              <button className="primary-button" type="button"
                disabled={unavailable || !reviewNote.trim() || !categoryIds.length || detail.open_review_tasks > 0}
                onClick={() => void decide(true)}>Phê duyệt phiên bản</button>
              <button className="secondary-button" type="button"
                disabled={unavailable || !rejectReason.trim()}
                onClick={() => void decide(false)}>Từ chối phiên bản</button>
            </div>
          </>}
        </>}
      </div>}
      {isSysAdmin && aclInfo && <div className="document-detail-section">
        <h3>Phân quyền truy cập đích danh</h3>
        {aclInfo.is_deleted && (
          <p className="admin-banner status" role="status">
            Văn bản đã được xóa mềm: phân quyền chỉ được xem, không sửa được cho tới khi khôi phục.
          </p>
        )}
        <form className="form-stack" onSubmit={(event) => {
          event.preventDefault();
          void runMutation(async () => {
            await updateAdminDocumentAcl(accessToken, item.id, {
              explicit_acl_only: aclExplicitOnly,
              reason: aclReason.trim() || null,
              entries: aclSelectedIds.map((userId) => ({
                user_id: userId,
                can_query: true,
                grant_reason: aclReason.trim() || null,
              })),
            });
            setStatus("Đã cập nhật phân quyền văn bản.");
            setAclSaved(true);
            await reload();
          });
        }}>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={aclExplicitOnly}
              disabled={unavailable || Boolean(aclInfo.is_deleted)}
              onChange={(event) => setAclExplicitOnly(event.target.checked)}
            />
            <span>Chỉ cho phép các tài khoản được chỉ định bên dưới (bỏ qua toàn bộ danh mục)</span>
          </label>
          <fieldset className="field-set" disabled={unavailable || Boolean(aclInfo?.is_deleted)}>
            <legend>Tài khoản được cấp quyền xem văn bản này</legend>
            <div className="category-pills">
              {aclUsers.map((u) => (
                <label className="fact-chip" key={u.id}>
                  <input
                    type="checkbox"
                    checked={aclSelectedIds.includes(u.id)}
                    onChange={(event) =>
                      setAclSelectedIds((prev) =>
                        event.target.checked ? [...prev, u.id] : prev.filter((id) => id !== u.id),
                      )
                    }
                  />
                  <span>{u.display_name} ({u.username})</span>
                </label>
              ))}
            </div>
          </fieldset>
          <label className="field-label">
            Lý do cấp quyền / ghi chú
            <input
              type="text"
              maxLength={500}
              disabled={unavailable || Boolean(aclInfo.is_deleted)}
              value={aclReason}
              onChange={(event) => setAclReason(event.target.value)}
            />
          </label>
          <div className="action-group">
            <button className="primary-button" type="submit"
              disabled={unavailable || Boolean(aclInfo.is_deleted)}>
              Lưu phân quyền văn bản
            </button>
            {aclSaved && (
              <span className="evidence-meta" role="status">Đã lưu phân quyền văn bản.</span>
            )}
          </div>
        </form>
      </div>}
      <DocumentHistory history={detail.history} />
    </div>}
  </section>;
}
