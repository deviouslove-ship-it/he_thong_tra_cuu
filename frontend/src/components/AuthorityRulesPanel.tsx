import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Pencil, Plus, Search, X } from "lucide-react";

import {
  createAuthorityRule,
  listAuthorityRules,
  updateAuthorityRule,
} from "../api/client";
import { DOC_TYPE_GROUPS, foldVietnameseSearch } from "./categoryGroups";
import { getDocTypeGroupKey, getDocTypeIcon } from "./categoryIcons";
import { DOC_TYPE_LABELS } from "./documentDisplay";
import type { AuthorityRuleView } from "../types";

export interface AuthorityRulesPanelProps {
  accessToken: string;
}

const ISSUING_BODY_LABELS: Record<string, string> = {
  resolution_ubtvqh: "Ủy ban Thường vụ Quốc hội",
  resolution_national_assembly: "Quốc hội",
  resolution_government: "Chính phủ",
  resolution_hdnd_provincial: "HĐND cấp tỉnh",
  resolution_hdnd_local: "HĐND cấp huyện/xã/đơn vị",
  decision_president: "Chủ tịch nước",
  decision_prime_minister: "Thủ tướng Chính phủ",
  decision_ministry_or_province: "Bộ, cơ quan ngang Bộ hoặc UBND/HĐND cấp tỉnh",
  decision_department_or_local: "Cấp Sở, Huyện hoặc đơn vị trực thuộc",
  directive_prime_minister: "Thủ tướng Chính phủ",
  directive_ministry_or_province: "Bộ, cơ quan ngang Bộ hoặc UBND/HĐND cấp tỉnh",
  directive_department_or_local: "Cấp Sở, Huyện hoặc đơn vị trực thuộc",
  resolution_supreme_court_council: "Hội đồng Thẩm phán TAND tối cao",
  circular_judicial_audit: "Chánh án TANDTC / Viện trưởng VKSNDTC / Tổng Kiểm toán nhà nước",
  decision_state_audit: "Tổng Kiểm toán nhà nước",
  telegram_prime_minister: "Thủ tướng Chính phủ",
};

function formatIssuingBodySummary(rule: AuthorityRuleView): string {
  const mapped = ISSUING_BODY_LABELS[rule.rule_code];
  if (mapped) return mapped;
  const raw = rule.issuing_body_pattern ?? "";
  return raw
    .replace(/\(\^\| \)|\(\$\| \)|\.\*/g, " ")
    .replace(/\\(?:b|s\+)/g, " ")
    .replace(/[()^$]/g, "")
    .split("|")
    .map((part) => part.trim())
    .filter(Boolean)
    .join(", ") || "Theo từ khóa tùy chỉnh";
}

function isAbortError(caught: unknown): boolean {
  return caught instanceof DOMException
    ? caught.name === "AbortError"
    : caught instanceof Error && caught.name === "AbortError";
}

export function AuthorityRulesPanel({ accessToken }: AuthorityRulesPanelProps) {
  const [rules, setRules] = useState<AuthorityRuleView[]>([]);
  const [includeInactive, setIncludeInactive] = useState(true);
  const [ruleFilter, setRuleFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string>();
  const [errorMsg, setErrorMsg] = useState<string>();

  // Create rule state
  const [ruleCode, setRuleCode] = useState("");
  const [docType, setDocType] = useState("decree");
  const [issuingPattern, setIssuingPattern] = useState("");
  const [authorityRank, setAuthorityRank] = useState("45");
  const [tierLabel, setTierLabel] = useState("");
  const [matchPriority, setMatchPriority] = useState("100");
  const [ambiguousWithoutIssuer, setAmbiguousWithoutIssuer] = useState(false);
  const [note, setNote] = useState("");
  const [isActive, setIsActive] = useState(true);

  // Edit rule state
  const [editingRule, setEditingRule] = useState<AuthorityRuleView | null>(null);
  const [editPattern, setEditPattern] = useState("");
  const [editRank, setEditRank] = useState("45");
  const [editTierLabel, setEditTierLabel] = useState("");
  const [editPriority, setEditPriority] = useState("100");
  const [editAmbiguous, setEditAmbiguous] = useState(false);
  const [editNote, setEditNote] = useState("");
  const [editActive, setEditActive] = useState(true);

  const controllerRef = useRef<AbortController | null>(null);

  const loadRules = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setLoading(true);
    setErrorMsg(undefined);
    try {
      const response = await listAuthorityRules(accessToken, {
        include_inactive: includeInactive,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setRules(response.items);
    } catch (caught) {
      if (controller.signal.aborted || isAbortError(caught)) return;
      setErrorMsg(
        caught instanceof Error ? caught.message : "Không tải được danh sách quy tắc thứ bậc.",
      );
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
      }
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [accessToken, includeInactive]);

  useEffect(() => {
    void loadRules();
    return () => {
      controllerRef.current?.abort();
      controllerRef.current = null;
    };
  }, [loadRules]);

  async function handleCreateRule(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    const rankNum = Number.parseInt(authorityRank, 10);
    const priorityNum = Number.parseInt(matchPriority, 10);
    if (!Number.isFinite(rankNum) || rankNum < 1 || rankNum > 1000) {
      setErrorMsg("Bậc hiệu lực phải nằm trong khoảng 1–1000.");
      return;
    }
    if (!Number.isFinite(priorityNum) || priorityNum < 0 || priorityNum > 10000) {
      setErrorMsg("Độ ưu tiên khớp mẫu phải nằm trong khoảng 0–10000.");
      return;
    }
    setBusy(true);
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    try {
      const created = await createAuthorityRule(accessToken, {
        rule_code: ruleCode.trim(),
        doc_type: docType,
        issuing_body_pattern: issuingPattern.trim() || null,
        authority_rank: rankNum,
        authority_tier_label: tierLabel.trim(),
        is_ambiguous_without_issuer: ambiguousWithoutIssuer,
        match_priority: priorityNum,
        note: note.trim() || null,
        is_active: isActive,
      });
      setStatusMsg(`Đã thêm quy tắc thứ bậc "${created.authority_tier_label}".`);
      setRuleCode("");
      setIssuingPattern("");
      setAuthorityRank("45");
      setTierLabel("");
      setMatchPriority("100");
      setAmbiguousWithoutIssuer(false);
      setNote("");
      setIsActive(true);
      await loadRules();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể tạo quy tắc thứ bậc.");
    } finally {
      setBusy(false);
    }
  }

  function startEdit(rule: AuthorityRuleView) {
    setEditingRule(rule);
    setEditPattern(rule.issuing_body_pattern ?? "");
    setEditRank(String(rule.authority_rank));
    setEditTierLabel(rule.authority_tier_label);
    setEditPriority(String(rule.match_priority));
    setEditAmbiguous(rule.is_ambiguous_without_issuer);
    setEditNote(rule.note ?? "");
    setEditActive(rule.is_active);
    setErrorMsg(undefined);
    setStatusMsg(undefined);
  }

  async function handleUpdateRule(event: React.FormEvent) {
    event.preventDefault();
    if (!editingRule || busy) return;
    const rankNum = Number.parseInt(editRank, 10);
    const priorityNum = Number.parseInt(editPriority, 10);
    if (!Number.isFinite(rankNum) || rankNum < 1 || rankNum > 1000) {
      setErrorMsg("Bậc hiệu lực phải nằm trong khoảng 1–1000.");
      return;
    }
    if (!Number.isFinite(priorityNum) || priorityNum < 0 || priorityNum > 10000) {
      setErrorMsg("Độ ưu tiên khớp mẫu phải nằm trong khoảng 0–10000.");
      return;
    }
    setBusy(true);
    setErrorMsg(undefined);
    setStatusMsg(undefined);
    const trimmedPattern = editPattern.trim();
    const trimmedNote = editNote.trim();
    try {
      const updated = await updateAuthorityRule(accessToken, editingRule.id, {
        authority_rank: rankNum,
        authority_tier_label: editTierLabel.trim(),
        issuing_body_pattern: trimmedPattern || null,
        clear_pattern: trimmedPattern.length === 0,
        is_ambiguous_without_issuer: editAmbiguous,
        match_priority: priorityNum,
        note: trimmedNote || null,
        is_active: editActive,
      });
      setStatusMsg(`Đã cập nhật quy tắc "${updated.authority_tier_label}".`);
      setEditingRule(null);
      await loadRules();
    } catch (caught) {
      setErrorMsg(caught instanceof Error ? caught.message : "Không thể cập nhật quy tắc thứ bậc.");
    } finally {
      setBusy(false);
    }
  }

  const filteredRules = useMemo(() => {
    const q = foldVietnameseSearch(ruleFilter);
    if (!q) return rules;
    return rules.filter((rule) => {
      const label = foldVietnameseSearch(rule.authority_tier_label);
      const docLabel = foldVietnameseSearch(DOC_TYPE_LABELS[rule.doc_type] ?? rule.doc_type);
      const code = foldVietnameseSearch(rule.rule_code);
      const issuer = foldVietnameseSearch(formatIssuingBodySummary(rule));
      return label.includes(q) || docLabel.includes(q) || code.includes(q) || issuer.includes(q);
    });
  }, [rules, ruleFilter]);

  return (
    <div className="admin-grid conflict-authority-panel" aria-label="Quản lý thứ bậc văn bản">
      <section className="admin-card" aria-label="Thêm quy tắc thứ bậc văn bản">
        <h2>Thêm quy tắc thứ bậc hiệu lực</h2>

        {statusMsg && (
          <p className="status-pill status-success" role="status">
            {statusMsg}
          </p>
        )}
        {errorMsg && (
          <p className="status-pill status-danger" role="alert">
            {errorMsg}
          </p>
        )}

        <form className="form-stack" onSubmit={(event) => void handleCreateRule(event)}>
          <div className="compact-form-grid">
            <label className="field-label">
              Mã quy tắc
              <input
                disabled={busy}
                onChange={(event) => setRuleCode(event.target.value)}
                placeholder="qd_hoi_dong_quan_tri"
                required
                type="text"
                value={ruleCode}
              />
            </label>
            <label className="field-label">
              Loại văn bản
              <select
                disabled={busy}
                onChange={(event) => setDocType(event.target.value)}
                required
                value={docType}
              >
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
          </div>

          <label className="field-label">
            Từ khóa nhận diện cơ quan ban hành (tùy chọn)
            <input
              disabled={busy}
              onChange={(event) => setIssuingPattern(event.target.value)}
              placeholder="Hội đồng quản trị | Tổng giám đốc"
              type="text"
              value={issuingPattern}
            />
          </label>

          <div className="compact-form-grid">
            <label className="field-label">
              Bậc hiệu lực (1–1000)
              <input
                disabled={busy}
                max={1000}
                min={1}
                onChange={(event) => setAuthorityRank(event.target.value)}
                required
                type="number"
                value={authorityRank}
              />
            </label>
            <label className="field-label">
              Độ ưu tiên khớp mẫu (0–10000)
              <input
                disabled={busy}
                max={10000}
                min={0}
                onChange={(event) => setMatchPriority(event.target.value)}
                required
                type="number"
                value={matchPriority}
              />
            </label>
          </div>

          <label className="field-label">
            Nhãn bậc hiệu lực hiển thị
            <input
              disabled={busy}
              onChange={(event) => setTierLabel(event.target.value)}
              placeholder="Quyết định Hội đồng quản trị"
              required
              type="text"
              value={tierLabel}
            />
          </label>

          <label className="field-label">
            Ghi chú
            <input
              disabled={busy}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Mô tả phạm vi áp dụng..."
              type="text"
              value={note}
            />
          </label>

          <label className="checkbox-row">
            <input
              checked={ambiguousWithoutIssuer}
              disabled={busy}
              onChange={(event) => setAmbiguousWithoutIssuer(event.target.checked)}
              type="checkbox"
            />
            <span>Đánh dấu mơ hồ nếu văn bản thiếu cơ quan ban hành</span>
          </label>

          <label className="checkbox-row">
            <input
              checked={isActive}
              disabled={busy}
              onChange={(event) => setIsActive(event.target.checked)}
              type="checkbox"
            />
            <span>Kích hoạt quy tắc ngay</span>
          </label>

          <div className="form-actions">
            <button className="primary-button" disabled={busy} type="submit">
              <Plus aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Thêm quy tắc
            </button>
          </div>
        </form>
      </section>

      <section className="admin-card" aria-label="Danh sách quy tắc thứ bậc">
        <div className="compact-card-header authority-rules-header">
          <div>
            <h2>Quy tắc thứ bậc hiện có ({rules.length})</h2>
          </div>
          <div className="authority-rules-toolbar">
            <div className="cat-picker-search authority-rules-search">
              <Search aria-hidden="true" className="ui-icon cat-picker-search-icon" size={14} strokeWidth={1.75} />
              <input
                aria-label="Lọc nhanh quy tắc thứ bậc"
                className="cat-picker-search-input"
                onChange={(event) => setRuleFilter(event.target.value)}
                placeholder="Lọc quy tắc, loại văn bản..."
                type="search"
                value={ruleFilter}
              />
              {ruleFilter && (
                <button
                  aria-label="Xóa lọc quy tắc"
                  className="cat-picker-clear-query"
                  onClick={() => setRuleFilter("")}
                  type="button"
                >
                  <X aria-hidden="true" size={13} strokeWidth={2} />
                </button>
              )}
            </div>
            <label className="checkbox-row">
              <input
                checked={includeInactive}
                onChange={(event) => setIncludeInactive(event.target.checked)}
                type="checkbox"
              />
              <span>Hiển thị cả quy tắc đã tắt</span>
            </label>
          </div>
        </div>

        {editingRule && (
          <form
            aria-label={`Chỉnh sửa quy tắc ${editingRule.authority_tier_label}`}
            className="conflict-edit-rule form-stack"
            onSubmit={(event) => void handleUpdateRule(event)}
          >
            <h3>Chỉnh sửa: {editingRule.authority_tier_label}</h3>
            <div className="compact-form-grid">
              <label className="field-label">
                Sửa bậc hiệu lực (1–1000)
                <input
                  disabled={busy}
                  max={1000}
                  min={1}
                  onChange={(event) => setEditRank(event.target.value)}
                  required
                  type="number"
                  value={editRank}
                />
              </label>
              <label className="field-label">
                Sửa độ ưu tiên khớp (0–10000)
                <input
                  disabled={busy}
                  max={10000}
                  min={0}
                  onChange={(event) => setEditPriority(event.target.value)}
                  required
                  type="number"
                  value={editPriority}
                />
              </label>
            </div>
            <label className="field-label">
              Sửa nhãn bậc hiệu lực
              <input
                disabled={busy}
                onChange={(event) => setEditTierLabel(event.target.value)}
                required
                type="text"
                value={editTierLabel}
              />
            </label>
            <label className="field-label">
              Sửa từ khóa nhận diện cơ quan ban hành (để trống để xóa)
              <input
                disabled={busy}
                onChange={(event) => setEditPattern(event.target.value)}
                type="text"
                value={editPattern}
              />
            </label>
            <label className="field-label">
              Sửa ghi chú
              <input
                disabled={busy}
                onChange={(event) => setEditNote(event.target.value)}
                type="text"
                value={editNote}
              />
            </label>
            <label className="checkbox-row">
              <input
                checked={editAmbiguous}
                disabled={busy}
                onChange={(event) => setEditAmbiguous(event.target.checked)}
                type="checkbox"
              />
              <span>Mơ hồ nếu thiếu cơ quan ban hành</span>
            </label>
            <label className="checkbox-row">
              <input
                checked={editActive}
                disabled={busy}
                onChange={(event) => setEditActive(event.target.checked)}
                type="checkbox"
              />
              <span>Đang kích hoạt</span>
            </label>
            <div className="form-actions">
              <button className="primary-button" disabled={busy} type="submit">
                <Check aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                Lưu thay đổi
              </button>
              <button
                className="secondary-button"
                disabled={busy}
                onClick={() => setEditingRule(null)}
                type="button"
              >
                Hủy chỉnh sửa
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <p className="evidence-meta">Đang tải quy tắc thứ bậc…</p>
        ) : rules.length === 0 ? (
          <p className="evidence-meta">Chưa có quy tắc thứ bậc nào.</p>
        ) : (
          <div className="admin-list authority-rules-list">
            {filteredRules.map((rule) => {
              const groupKey = getDocTypeGroupKey(rule.doc_type);
              const RuleIcon = getDocTypeIcon(rule.doc_type);
              return (
                <article
                  className={`authority-rule-card${rule.is_active ? "" : " is-inactive"}`}
                  data-group={groupKey}
                  key={rule.id}
                >
                  <div aria-hidden="true" className="admin-cat-icon-box">
                    <RuleIcon size={16} strokeWidth={1.85} />
                  </div>
                  <div className="authority-rule-main">
                    <div className="authority-rule-title-row">
                      <strong>{rule.authority_tier_label}</strong>
                      <span className="compact-badge">Bậc {rule.authority_rank}</span>
                      <span className={rule.is_active ? "compact-badge active" : "compact-badge locked"}>
                        {rule.is_active ? "Đang bật" : "Đã tắt"}
                      </span>
                    </div>
                    <div className="compact-admin-sub">
                      Loại: <strong>{DOC_TYPE_LABELS[rule.doc_type] ?? rule.doc_type}</strong>
                      {rule.issuing_body_pattern ? (
                        <>
                          {" · "}Cơ quan ban hành: <strong>{formatIssuingBodySummary(rule)}</strong>
                        </>
                      ) : (
                        " · Quy tắc mặc định theo loại văn bản"
                      )}
                      {" · "}Ưu tiên: {rule.match_priority}
                      {rule.is_ambiguous_without_issuer ? " · Cần rõ cơ quan ban hành" : ""}
                    </div>
                    {rule.note && <div className="compact-admin-sub">{rule.note}</div>}
                  </div>
                  <div className="authority-rule-actions">
                    <button
                      className="secondary-button"
                      disabled={busy}
                      onClick={() => startEdit(rule)}
                      title={`Sửa quy tắc ${rule.authority_tier_label}`}
                      type="button"
                    >
                      <Pencil aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.8} />
                      Sửa
                    </button>
                  </div>
                </article>
              );
            })}
            {filteredRules.length === 0 && (
              <p className="evidence-meta">Không có quy tắc nào khớp &ldquo;{ruleFilter}&rdquo;.</p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
