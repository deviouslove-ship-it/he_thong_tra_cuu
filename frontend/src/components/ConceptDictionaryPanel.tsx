import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, Plus, XCircle } from "lucide-react";

import {
  listConcepts,
  proposeConcept,
  reviewConcepts,
  type ConceptTermItem,
} from "../api/client";

const STATUS_LABELS: Record<ConceptTermItem["status"], string> = {
  proposed: "Chờ duyệt",
  approved: "Đã duyệt",
  rejected: "Đã từ chối",
};

const SOURCE_LABELS: Record<string, string> = {
  person: "Từ điển / Thủ công",
  dictionary: "Từ điển",
  ai: "AI gợi ý",
  human: "Thủ công",
};

interface ConceptDictionaryPanelProps {
  accessToken: string;
  currentUserId: string;
  canApprove: boolean;
  onChanged?: () => void | Promise<void>;
}

/** Quản trị và phê duyệt từ điển khái niệm/viết tắt cho kênh concept (tách bạch người đề xuất và duyệt). */
export function ConceptDictionaryPanel({
  accessToken,
  currentUserId,
  canApprove,
  onChanged,
}: ConceptDictionaryPanelProps) {
  const [items, setItems] = useState<ConceptTermItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<"" | "proposed" | "approved" | "rejected">(
    "proposed",
  );
  const [term, setTerm] = useState("");
  const [expansion, setExpansion] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string>();
  const [error, setError] = useState<string>();
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback(
    async (filter = statusFilter) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setBusy(true);
      setError(undefined);
      try {
        const rows = await listConcepts(
          accessToken,
          filter || undefined,
          { signal: controller.signal },
        );
        if (!controller.signal.aborted) {
          setItems(rows);
          setSelected(new Set());
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(caught instanceof Error ? caught.message : "Không tải được từ điển khái niệm.");
        }
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    },
    [accessToken, statusFilter],
  );

  useEffect(() => {
    void load(statusFilter);
    return () => abortRef.current?.abort();
  }, [load, statusFilter]);

  const reviewable = items.filter(
    (item) => item.status === "proposed" && item.created_by !== currentUserId,
  );

  async function handlePropose(event: React.FormEvent) {
    event.preventDefault();
    const cleanTerm = term.trim();
    const cleanExpansion = expansion.trim();
    if (!cleanTerm || !cleanExpansion) return;
    setBusy(true);
    setError(undefined);
    setMessage(undefined);
    try {
      await proposeConcept(accessToken, { term: cleanTerm, expansion: cleanExpansion });
      setTerm("");
      setExpansion("");
      setMessage(`Đã thêm đề xuất "${cleanTerm}" → "${cleanExpansion}". Chờ người thẩm định khác duyệt.`);
      await load(statusFilter);
      await onChanged?.();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thêm được khái niệm.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReview(decision: "approve" | "reject") {
    const ids = [...selected];
    if (!ids.length) return;
    setBusy(true);
    setError(undefined);
    setMessage(undefined);
    try {
      const res = await reviewConcepts(accessToken, { ids, decision });
      setMessage(
        `Đã ${decision === "approve" ? "duyệt" : "từ chối"} ${res.updated} cặp từ điển khái niệm.`,
      );
      await load(statusFilter);
      await onChanged?.();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không cập nhật được trạng thái duyệt.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="admin-grid">
      <section className="admin-card" aria-label="Đề xuất từ điển khái niệm">
        <h2>Đề xuất viết tắt / từ đồng nghĩa</h2>
        <p className="evidence-meta">
          Các cặp đã duyệt sẽ tự động hỗ trợ tìm kiếm. Người đề xuất không được tự duyệt mục do mình tạo.
        </p>
        <form className="form-stack" onSubmit={(e) => void handlePropose(e)}>
          <label className="field-label">
            Từ khóa / chữ viết tắt
            <input
              disabled={busy}
              maxLength={200}
              onChange={(e) => setTerm(e.target.value)}
              placeholder="Ví dụ: UBND, cho thôi việc, BHXH"
              required
              type="text"
              value={term}
            />
          </label>
          <label className="field-label">
            Cụm từ mở rộng / thuật ngữ pháp lý
            <input
              disabled={busy}
              maxLength={200}
              onChange={(e) => setExpansion(e.target.value)}
              placeholder="Ví dụ: Ủy ban nhân dân, miễn nhiệm, bảo hiểm xã hội"
              required
              type="text"
              value={expansion}
            />
          </label>
          <button
            className="primary-button"
            disabled={busy || !term.trim() || !expansion.trim()}
            type="submit"
          >
            <Plus aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            Thêm đề xuất
          </button>
        </form>
      </section>

      <section className="admin-card" aria-label="Danh sách từ điển khái niệm">
        <h2>Từ điển khái niệm ({items.length})</h2>
        {message && (
          <p className="status-pill status-success" role="status">
            {message}
          </p>
        )}
        {error && (
          <p className="status-pill status-danger" role="alert">
            {error}
          </p>
        )}
        <div className="effectivity-review-actions">
          <label className="field-label">
            Trạng thái
            <select
              disabled={busy}
              onChange={(e) =>
                setStatusFilter(e.target.value as "" | "proposed" | "approved" | "rejected")
              }
              value={statusFilter}
            >
              <option value="proposed">Chờ duyệt</option>
              <option value="approved">Đã duyệt</option>
              <option value="rejected">Đã từ chối</option>
              <option value="">Tất cả</option>
            </select>
          </label>
          {canApprove && reviewable.length > 0 && (
            <>
              <button
                className="secondary-button"
                disabled={busy}
                onClick={() => setSelected(new Set(reviewable.map((item) => item.id)))}
                type="button"
              >
                Chọn tất cả ({reviewable.length})
              </button>
              <button
                className="primary-button"
                disabled={busy || selected.size === 0}
                onClick={() => void handleReview("approve")}
                type="button"
              >
                <CheckCircle2 aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                Duyệt đã chọn ({selected.size})
              </button>
              <button
                className="secondary-button"
                disabled={busy || selected.size === 0}
                onClick={() => void handleReview("reject")}
                type="button"
              >
                <XCircle aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                Từ chối đã chọn
              </button>
            </>
          )}
        </div>

        {items.length === 0 ? (
          <p className="evidence-meta">Chưa có mục từ điển nào ở trạng thái này.</p>
        ) : (
          <ul className="admin-list">
            {items.map((item) => {
              const isSelf = item.created_by === currentUserId;
              const selectable = canApprove && item.status === "proposed" && !isSelf;
              return (
                <li className="compact-admin-item" key={item.id}>
                  <div className="compact-admin-main">
                    <label className="checkbox-row">
                      {selectable && (
                        <input
                          checked={selected.has(item.id)}
                          onChange={() =>
                            setSelected((current) => {
                              const next = new Set(current);
                              if (next.has(item.id)) next.delete(item.id);
                              else next.add(item.id);
                              return next;
                            })
                          }
                          type="checkbox"
                        />
                      )}
                      <span>
                        <strong>{item.term}</strong> → {item.expansion}
                      </span>
                    </label>
                    <p className="evidence-meta">
                      Trạng thái: <strong>{STATUS_LABELS[item.status]}</strong> · Nguồn:{" "}
                      {SOURCE_LABELS[item.source] ?? item.source}
                      {isSelf && item.status === "proposed"
                        ? " · Do bạn đề xuất (cần người khác duyệt)"
                        : ""}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
