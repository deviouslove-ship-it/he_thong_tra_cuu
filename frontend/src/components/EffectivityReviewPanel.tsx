import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, ShieldCheck, XCircle } from "lucide-react";

import {
  createEffectivityAttestation,
  listAdminDocuments,
  listEffectivityProposals,
  listExpiryReports,
  reviewEffectivityProposals,
  reviewExpiryReport,
  type EffectivityProposal,
  type EffectivityProposalGroup,
  type ExpiryReportItem,
} from "../api/client";
import type { AdminDocumentSummary } from "../types";
import { STATUS_LABELS } from "./effectivityLabels";

const ACTION_LABELS: Record<string, string> = {
  modify: "Sửa đổi, bổ sung",
  add: "Bổ sung",
  replace: "Thay thế",
  repeal: "Bãi bỏ toàn bộ",
  repeal_partial: "Bãi bỏ một phần",
  suspend: "Tạm ngưng hiệu lực",
  commence: "Ngày hiệu lực riêng",
};
const PROPOSER_LABELS: Record<string, string> = {
  rule: "Quy tắc",
  ai: "AI đề xuất",
  person: "Cán bộ đề xuất",
};
const MATCH_LABELS: Record<string, string> = {
  resolved: "Đã khớp",
  unresolved: "Chưa có trong kho",
  ambiguous: "Khớp mơ hồ — cần chọn",
};

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const [year, month, day] = value.slice(0, 10).split("-");
  return `${day}/${month}/${year}`;
}

function today(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/**
 * G1 review queue: rule/AI proposals grouped by the amending document.  A REVIEWER
 * with can_review approves or rejects a whole batch; every relation keeps its own
 * audit record.  AI never approves.
 */
export function EffectivityReviewPanel({
  accessToken,
  canReviewProposals = true,
}: {
  accessToken: string;
  canReviewProposals?: boolean;
}) {
  const [groups, setGroups] = useState<EffectivityProposalGroup[]>([]);
  const [expiryReports, setExpiryReports] = useState<ExpiryReportItem[]>([]);
  const [reportNotes, setReportNotes] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [dates, setDates] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [attestDoc, setAttestDoc] = useState("");
  const [attestQuery, setAttestQuery] = useState("");
  const [attestPage, setAttestPage] = useState(1);
  const [attestTotalPages, setAttestTotalPages] = useState(1);
  const [attestResult, setAttestResult] = useState("repealed");
  const [attestFrom, setAttestFrom] = useState(today());
  const [attestTo, setAttestTo] = useState("");
  const [attestSource, setAttestSource] = useState("");
  const [attestDocs, setAttestDocs] = useState<AdminDocumentSummary[]>([]);
  const isOpenEndResult =
    attestResult === "repealed" || attestResult === "replaced" || attestResult === "suspended";

  const load = useCallback(async () => {
    if (canReviewProposals) {
      try {
        const data = await listEffectivityProposals(accessToken);
        setGroups(data.groups);
      } catch (error) {
        setMessage(error instanceof Error ? error.message : "Không tải được hàng đợi.");
      }
    }
    try {
      const reports = await listExpiryReports(accessToken, "pending");
      setExpiryReports(Array.isArray(reports?.items) ? reports.items : []);
    } catch {
      setExpiryReports([]);
    }
  }, [accessToken, canReviewProposals]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const docs = await listAdminDocuments(
            accessToken,
            { review_status: "approved", ...(attestQuery.trim() ? { q: attestQuery.trim() } : {}) },
            attestPage,
          );
          if (cancelled) return;
          setAttestDocs(Array.isArray(docs?.items) ? docs.items : []);
          const total = typeof docs?.total === "number" ? docs.total : 0;
          const size = typeof docs?.page_size === "number" && docs.page_size > 0 ? docs.page_size : 20;
          setAttestTotalPages(Math.max(1, Math.ceil(total / size)));
        } catch {
          if (!cancelled) {
            setAttestDocs([]);
            setAttestTotalPages(1);
          }
        }
      })();
    }, 300);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [accessToken, attestQuery, attestPage]);

  const handleReviewExpiryReport = async (
    report: ExpiryReportItem,
    decision: "approve" | "reject",
  ) => {
    const reviewNote = (reportNotes[report.id] ?? "").trim() || (
      decision === "approve" ? `Xác nhận theo đề xuất: ${report.reason}` : ""
    );
    if (!reviewNote) {
      setMessage("Vui lòng nhập lý do khi từ chối đề xuất báo hết hiệu lực.");
      return;
    }
    setBusy(true);
    try {
      await reviewExpiryReport(accessToken, report.id, { decision, note: reviewNote });
      setMessage(
        decision === "approve"
          ? `Đã duyệt và đánh dấu hết hiệu lực văn bản ${report.document_number ?? report.title}.`
          : `Đã từ chối đề xuất báo hết hiệu lực đối với ${report.document_number ?? report.title}.`,
      );
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Không xử lý được đề xuất.");
    } finally {
      setBusy(false);
    }
  };

  const toggle = (proposal: EffectivityProposal) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(proposal.id)) next.delete(proposal.id);
      else next.add(proposal.id);
      return next;
    });
  };

  const selectGroup = (group: EffectivityProposalGroup) => {
    setSelected((current) => {
      const next = new Set(current);
      group.proposals
        .filter((item) => item.resolution_state === "resolved")
        .forEach((item) => next.add(item.id));
      return next;
    });
  };

  const submit = async (decision: "approve" | "reject") => {
    if (selected.size === 0 || !note.trim()) {
      setMessage("Chọn ít nhất một quan hệ và nhập ghi chú căn cứ duyệt.");
      return;
    }
    setBusy(true);
    try {
      const result = await reviewEffectivityProposals(accessToken, {
        note: note.trim(),
        decisions: [...selected].map((id) => ({
          relation_id: id,
          decision,
          ...(dates[id] ? { valid_from: dates[id] } : {}),
        })),
      });
      setMessage(
        `Đã ${decision === "approve" ? "duyệt" : "từ chối"} ${result.results.length} quan hệ` +
          ` (mã lô ${result.batch_id.slice(0, 8)}).`,
      );
      setSelected(new Set());
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Không lưu được quyết định.");
    } finally {
      setBusy(false);
    }
  };

  const attest = async () => {
    if (
      !attestDoc.trim() ||
      !attestFrom ||
      (!isOpenEndResult && !attestTo) ||
      !attestSource.trim()
    ) {
      setMessage("Bản xác nhận cần chọn văn bản, ngày bắt đầu, ngày kết thúc (nếu còn hiệu lực) và nguồn đối chiếu.");
      return;
    }
    setBusy(true);
    try {
      await createEffectivityAttestation(accessToken, {
        document_id: attestDoc.trim(),
        result: attestResult,
        valid_for_from: attestFrom,
        valid_for_to: isOpenEndResult ? (attestTo || null) : attestTo,
        source_note: attestSource.trim(),
      });
      setMessage("Đã lưu bản xác nhận hiệu lực.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Không lưu được bản xác nhận.");
    } finally {
      setBusy(false);
    }
  };

  const total = groups.reduce((sum, group) => sum + group.proposals.length, 0);
  return (
    <section className="admin-panel effectivity-review" aria-label="Duyệt quan hệ hiệu lực">
      <h2>Quan hệ hiệu lực chờ duyệt ({total})</h2>
      {message && <p className="status-pill status-warning" role="status">{message}</p>}
      <div className="effectivity-review-actions">
        <label className="field-label">
          Ghi chú căn cứ duyệt
          <input value={note} onChange={(event) => setNote(event.target.value)} />
        </label>
        <button className="primary-button" disabled={busy} onClick={() => void submit("approve")}
                type="button">
          Duyệt {selected.size} quan hệ đã chọn
        </button>
        <button className="secondary-button" disabled={busy}
                onClick={() => void submit("reject")} type="button">
          Từ chối
        </button>
      </div>
      {groups.map((group) => (
        <article className="effectivity-group" key={group.source_document_id}>
          <header>
            <h3>{group.source_number ?? group.source_title}</h3>
            <span>{group.source_title}</span>
            <button className="secondary-button" onClick={() => selectGroup(group)} type="button">
              Chọn các quan hệ đã khớp
            </button>
          </header>
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Chọn</th>
                <th scope="col">Hành động</th>
                <th scope="col">Văn bản đích</th>
                <th scope="col">Ngày áp dụng</th>
                <th scope="col">Câu gốc</th>
                <th scope="col">Nguồn đề xuất</th>
              </tr>
            </thead>
            <tbody>
              {group.proposals.map((item) => (
                <tr key={item.id}>
                  <td>
                    <input
                      aria-label={`Chọn ${item.target_number ?? item.target_path ?? item.id}`}
                      checked={selected.has(item.id)}
                      disabled={item.resolution_state !== "resolved"}
                      onChange={() => toggle(item)}
                      type="checkbox"
                    />
                  </td>
                  <td>
                    {item.action === "repeal" && (item.scope === "node" || Boolean(item.target_path))
                      ? ACTION_LABELS.repeal_partial
                      : (ACTION_LABELS[item.action] ?? item.action)}
                  </td>
                  <td>
                    {item.target_document_number ?? item.target_number ?? "—"}
                    {item.target_label ? ` · ${item.target_label}` : ""}
                    {item.target_path && !item.target_label ? ` · ${item.target_path}` : ""}
                    <br />
                    <small>
                      {item.resolution_state === "unresolved" &&
                      item.target_document_id &&
                      item.scope === "node"
                        ? "Đã khớp văn bản — chưa khớp điều khoản"
                        : MATCH_LABELS[item.resolution_state]}
                    </small>
                  </td>
                  <td>
                    <input
                      aria-label="Ngày áp dụng"
                      type="date"
                      value={dates[item.id] ?? item.valid_from ?? ""}
                      onChange={(event) =>
                        setDates((current) => ({ ...current, [item.id]: event.target.value }))
                      }
                    />
                    <br />
                    <small>{formatDate(item.valid_from)}</small>
                  </td>
                  <td>
                    <small>
                      {item.source_label ? `${item.source_label} · ` : ""}
                      Trang {item.source_page ?? "—"}
                    </small>
                    <blockquote className="quote">“{item.source_quote}”</blockquote>
                    {item.condition_text && (
                      <small>Có điều kiện: không tự tính hiệu lực.</small>
                    )}
                  </td>
                  <td>
                    {PROPOSER_LABELS[item.proposed_by] ?? item.proposed_by}
                    {item.confidence != null ? ` · ${Math.round(item.confidence * 100)}%` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>
      ))}
      <h2>Đề xuất báo hết hiệu lực từ người dùng ({expiryReports.length})</h2>
      {expiryReports.length === 0 ? (
        <p className="evidence-meta">Chưa có đề xuất báo hết hiệu lực nào đang chờ duyệt.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th scope="col">Văn bản</th>
              <th scope="col">Đề xuất</th>
              <th scope="col">Hết hiệu lực từ</th>
              <th scope="col">Căn cứ / Người gửi</th>
              <th scope="col">Xử lý</th>
            </tr>
          </thead>
          <tbody>
            {expiryReports.map((report) => (
              <tr key={report.id}>
                <td>
                  <strong>{report.document_number ?? "Chưa có số hiệu"}</strong>
                  <br />
                  <small>{report.title}</small>
                </td>
                <td>
                  {STATUS_LABELS[report.proposed_result] ?? report.proposed_result}
                  {report.replacing_document_number && (
                    <>
                      <br />
                      <small>VB thay thế: {report.replacing_document_number}</small>
                    </>
                  )}
                </td>
                <td>{formatDate(report.effective_from)}</td>
                <td>
                  {report.reason}
                  <br />
                  <small>Người gửi: {report.reported_by}</small>
                </td>
                <td>
                  <input
                    aria-label={`Ghi chú duyệt cho ${report.document_number ?? report.title}`}
                    placeholder="Ghi chú duyệt / lý do từ chối"
                    value={reportNotes[report.id] ?? ""}
                    onChange={(event) =>
                      setReportNotes((current) => ({ ...current, [report.id]: event.target.value }))
                    }
                  />
                  <div className="action-group" style={{ marginTop: "0.35rem" }}>
                    <button
                      className="primary-button"
                      disabled={busy}
                      onClick={() => void handleReviewExpiryReport(report, "approve")}
                      type="button"
                    >
                      <CheckCircle2 aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                      Duyệt hết hiệu lực
                    </button>
                    <button
                      className="secondary-button"
                      disabled={busy}
                      onClick={() => void handleReviewExpiryReport(report, "reject")}
                      type="button"
                    >
                      <XCircle aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                      Từ chối
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Bản xác nhận hiệu lực của cán bộ</h2>
      <div className="effectivity-attest-form">
        <label className="field-label">
          Tìm văn bản (số hiệu hoặc trích yếu)
          <input
            placeholder="Gõ số hiệu hoặc từ khóa để lọc danh sách…"
            type="search"
            value={attestQuery}
            onChange={(event) => {
              setAttestQuery(event.target.value);
              setAttestPage(1);
            }}
          />
        </label>
        <label className="field-label">
          Văn bản
          <select value={attestDoc} onChange={(event) => setAttestDoc(event.target.value)}>
            <option value="">Chọn văn bản cần xác nhận…</option>
            {attestDocs.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.document_number ? `${doc.document_number} · ${doc.title}` : doc.title}
              </option>
            ))}
          </select>
          {attestTotalPages > 1 && (
            <div className="action-group" style={{ marginTop: 6 }}>
              <button
                className="secondary-button"
                disabled={attestPage <= 1}
                onClick={() => setAttestPage((p) => Math.max(1, p - 1))}
                type="button"
              >
                <ChevronLeft aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
                Trang trước
              </button>
              <span className="evidence-meta">Trang {attestPage}/{attestTotalPages}</span>
              <button
                className="secondary-button"
                disabled={attestPage >= attestTotalPages}
                onClick={() => setAttestPage((p) => Math.min(attestTotalPages, p + 1))}
                type="button"
              >
                Trang sau
                <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.85} />
              </button>
            </div>
          )}
        </label>
        <label className="field-label">
          Kết quả
          <select value={attestResult} onChange={(event) => setAttestResult(event.target.value)}>
            {Object.entries(STATUS_LABELS)
              .filter(([key]) => key !== "unknown")
              .map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
          </select>
        </label>
        <label className="field-label">
          Từ ngày
          <input type="date" value={attestFrom}
                 onChange={(event) => setAttestFrom(event.target.value)} />
        </label>
        <label className="field-label">
          {isOpenEndResult ? "Đến ngày (để trống = vô thời hạn)" : "Đến ngày"}
          <input type="date" value={attestTo}
                 onChange={(event) => setAttestTo(event.target.value)} />
        </label>
        <label className="field-label">
          Nguồn đối chiếu
          <input value={attestSource} onChange={(event) => setAttestSource(event.target.value)} />
        </label>
        <button className="primary-button" disabled={busy} onClick={() => void attest()}
                type="button">
          <ShieldCheck aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
          Lưu bản xác nhận
        </button>
      </div>
    </section>
  );
}
