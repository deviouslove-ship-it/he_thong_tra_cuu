import { useState } from "react";

import { testAdminModelDraft, testAdminModelProfile, upsertAdminModelProfile } from "../../api/client";
import {
  AI_FUNCTIONS,
  buildPayload,
  chooseModel,
  chooseService,
  formProblem,
  runtimeChoices,
  slugName,
  STATUS_TEXT,
  type AdvancedForm,
  type ModelCheckResult,
  type ProfileForm,
} from "./aiConfig";
import { CheckResult } from "./CheckResult";

interface ProfileEditorProps {
  accessToken: string;
  initial: ProfileForm;
  onSaved: (message: string) => Promise<void> | void;
  onCancel: () => void;
}

const EFFORTS: Array<[string, string]> = [
  ["", "Mặc định của mô hình"], ["none", "Tắt suy luận"], ["minimal", "Tối thiểu"],
  ["low", "Thấp"], ["medium", "Trung bình"], ["high", "Cao"],
];

/**
 * Local AI profile form (name, runtime, base URL, model id). Everything else is
 * derived under "Nâng cao". "Kiểm tra & Lưu" checks connection and model first.
 */
export function ProfileEditor({
  accessToken, initial, onSaved, onCancel,
}: ProfileEditorProps) {
  const [form, setForm] = useState<ProfileForm>(initial);
  const [busy, setBusy] = useState<"test" | "save" | undefined>();
  const [check, setCheck] = useState<ModelCheckResult>();
  const [error, setError] = useState<string>();
  const [forceOffered, setForceOffered] = useState(false);
  const adv = form.advanced;
  const embedding = adv.role === "embedding";
  const ocr = adv.role === "ocr";
  const problem = formProblem(form);

  /** Any change invalidates the last check: the next save checks again. */
  function update(change: (current: ProfileForm) => ProfileForm) {
    setForm(change);
    setCheck(undefined);
    setForceOffered(false);
  }
  function edit(change: Partial<ProfileForm>) {
    update((current) => ({ ...current, ...change }));
  }
  function editAdvanced(change: Partial<AdvancedForm>) {
    update((current) => ({
      ...current, advanced: { ...current.advanced, ...change }, advancedTouched: true,
    }));
  }
  function toggleFunction(stage: string, on: boolean) {
    const next = on ? [...adv.functions, stage] : adv.functions.filter((item) => item !== stage);
    editAdvanced({ functions: next });
  }

  async function runCheck(): Promise<ModelCheckResult | undefined> {
    setBusy("test");
    setError(undefined);
    try {
      const result = await testAdminModelDraft(accessToken, buildPayload(form));
      setCheck(result);
      return result;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không kiểm tra được.");
      return undefined;
    } finally {
      setBusy(undefined);
    }
  }

  async function save(force: boolean) {
    if (problem) { setError(problem); return; }
    setError(undefined);
    if (!force) {
      const result = await runCheck();
      if (!result) return;
      if (!result.usable) { setForceOffered(true); return; }
    }
    setBusy("save");
    try {
      const payload = buildPayload(form);
      await upsertAdminModelProfile(accessToken, payload);
      // The runtime uses a profile only once its health is recorded as ready.
      const saved = await testAdminModelProfile(accessToken, payload.profile_id);
      const statusDisplay =
        saved.status && saved.status in STATUS_TEXT
          ? STATUS_TEXT[saved.status as keyof typeof STATUS_TEXT]
          : saved.status === "unhealthy"
            ? "Lỗi kết nối"
            : saved.status === "degraded"
              ? "Hoạt động hạn chế"
              : "Chưa kiểm tra";
      const message = saved.usable && saved.health === "ready"
        ? `Đã lưu hồ sơ ${payload.profile_id}: sẵn sàng. Gán cho chức năng ở mục “Phân công AI”.`
        : `Đã lưu hồ sơ ${payload.profile_id} nhưng chưa dùng được (${statusDisplay}). Sửa cấu hình rồi kiểm tra lại.`;
      await onSaved(message);
    } catch (caught) {
      const text = caught instanceof Error ? caught.message : "Không lưu được hồ sơ.";
      setError(text);
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <form
      aria-label="Cấu hình mô hình AI nội bộ"
      className="form-stack ai-form"
      onSubmit={(event) => { event.preventDefault(); void save(false); }}
    >
      <label className="field-label">
        Tên hồ sơ
        <input
          disabled={form.editing}
          onChange={(e) => edit({ name: slugName(e.target.value) })}
          placeholder="Ví dụ: ollama-qwen3"
          required
          value={form.name}
        />
      </label>

      <label className="field-label">
        Runtime
        <select onChange={(e) => update((current) => chooseService(current, e.target.value))}
                value={form.choice}>
          {runtimeChoices(form.choice).map((item) => (
            <option key={item.value} value={item.value}>{item.label}</option>
          ))}
        </select>
      </label>

      <label className="field-label">
        Địa chỉ máy chủ
        <input onChange={(e) => edit({ baseUrl: e.target.value })}
               placeholder="http://127.0.0.1:11434/v1"
               required value={form.baseUrl} />
      </label>

      <label className="field-label">
        Model ID
        <input onChange={(e) => update((current) => chooseModel(current, e.target.value))}
               placeholder="Ví dụ: qwen3:1.7b"
               required value={form.modelId} />
      </label>

      <details className="ai-advanced">
        <summary>Nâng cao</summary>
        <div className="ai-advanced-body">
          <p className="evidence-meta">
            Hệ thống đã tự chọn các giá trị này theo runtime cục bộ. Chỉ đổi khi dịch vụ yêu cầu.
          </p>
          <label className="field-label">
            Vai trò
            <select
              onChange={(e) => {
                const nextRole = e.target.value as "text" | "embedding" | "ocr";
                if (nextRole === "ocr") {
                  editAdvanced({
                    role: nextRole,
                    ollamaNative: true,
                    think: "false",
                    numCtx: adv.numCtx || "8192",
                  });
                } else {
                  editAdvanced({ role: nextRole });
                }
              }}
              value={adv.role}
            >
              <option value="text">Sinh văn bản (hỏi đáp, diễn giải, mở rộng…)</option>
              <option value="ocr">Đọc ảnh trang scan (OCR AI)</option>
              <option value="embedding">Tạo vector (embedding) cho tìm theo nghĩa</option>
            </select>
          </label>

          {embedding ? (
            <label className="field-label">
              Số chiều vector (1–4000; trống = số chiều gốc của model)
              <input max={4000} min={1} onChange={(e) => editAdvanced({
                embeddingDimensions: e.target.value })} type="number"
                value={adv.embeddingDimensions} />
            </label>
          ) : ocr ? (
            <>
              <div className="admin-form-grid-2">
                <label className="field-label">
                  Nhiệt độ (0–2)
                  <input max={2} min={0} onChange={(e) => editAdvanced({
                    temperature: e.target.value })} step="0.1" type="number"
                    value={adv.temperature} />
                </label>
                <label className="field-label">
                  Độ dài ngữ cảnh (1024–32768)
                  <input max={32768} min={1024} onChange={(e) => editAdvanced({
                    numCtx: e.target.value })} placeholder="8192" type="number"
                    value={adv.numCtx} />
                </label>
              </div>
              <label className="field-label">
                Chế độ suy luận sâu
                <select onChange={(e) => editAdvanced({
                  think: e.target.value as "" | "false" | "true" })}
                  value={adv.think || "false"}>
                  <option value="false">Tắt (khuyến nghị cho OCR)</option>
                  <option value="true">Bật</option>
                </select>
              </label>
            </>
          ) : (
            <>
              <fieldset className="ai-functions">
                <legend>Chức năng được dùng</legend>
                {AI_FUNCTIONS.filter((item) => item.stage !== "embedding" && item.stage !== "ocr")
                  .map((item) => (
                  <label className="checkbox-row" key={item.stage}>
                    <input checked={adv.functions.includes(item.stage)}
                           onChange={(e) => toggleFunction(item.stage, e.target.checked)}
                           type="checkbox" />
                    <span>{item.label}</span>
                  </label>
                ))}
              </fieldset>
              <div className="admin-form-grid-2">
                <label className="field-label">
                  Nhiệt độ (0–2)
                  <input max={2} min={0} onChange={(e) => editAdvanced({
                    temperature: e.target.value })} step="0.1" type="number"
                    value={adv.temperature} />
                </label>
                <label className="field-label">
                  Token trả về tối đa (≤ 2048; riêng Tổng hợp &amp; Báo cáo chỉnh tới 8192 ở Phân công AI)
                  <input max={2048} min={1} onChange={(e) => editAdvanced({
                    maxTokens: e.target.value })} type="number" value={adv.maxTokens} />
                </label>
                  <label className="field-label">
                    Mức suy luận
                    <select onChange={(e) => editAdvanced({ reasoningEffort: e.target.value })}
                            value={adv.reasoningEffort}>
                      {EFFORTS.map(([value, label]) => (
                        <option key={value} value={value}>{label}</option>
                      ))}
                    </select>
                  </label>
                </div>
              {form.choice === "ollama_local" && (
                <div className="admin-form-grid-2">
                  <label className="field-label">
                    Chế độ suy luận sâu (Ollama)
                    <select onChange={(e) => editAdvanced({
                      think: e.target.value as "" | "false" | "true" })}
                      value={adv.think}>
                      <option value="">Theo mức suy luận</option>
                      <option value="false">Tắt</option>
                      <option value="true">Bật</option>
                    </select>
                  </label>
                  <label className="field-label">
                    Độ dài ngữ cảnh (1024–32768)
                    <input max={32768} min={1024} onChange={(e) => editAdvanced({
                      numCtx: e.target.value })} placeholder="Mặc định máy chủ"
                      type="number" value={adv.numCtx} />
                  </label>
                </div>
              )}
              {form.choice === "ollama_local" && (
                <label className="checkbox-row">
                  <input checked={adv.ollamaNative}
                         onChange={(e) => editAdvanced({ ollamaNative: e.target.checked })}
                         type="checkbox" />
                  <span>Giao tiếp trực tiếp với Ollama (/api/chat)</span>
                </label>
              )}
              <label className="checkbox-row">
                <input checked={adv.jsonMode}
                       onChange={(e) => editAdvanced({ jsonMode: e.target.checked })}
                       type="checkbox" />
                <span>Yêu cầu đầu ra JSON (chỉ bật nếu dịch vụ hỗ trợ)</span>
              </label>
            </>
          )}

          <div className="admin-form-grid-2">
            <label className="field-label">
              Phiên bản cấu hình
              <input onChange={(e) => editAdvanced({ revision: e.target.value })}
                     value={adv.revision} />
            </label>
            <label className="field-label">
              Hồ sơ dự phòng (cách nhau bằng dấu phẩy)
              <input onChange={(e) => editAdvanced({ fallback: e.target.value })}
                     value={adv.fallback} />
            </label>
          </div>
        </div>
      </details>

      {error && <p className="status-pill status-danger" role="alert">{error}</p>}
      {busy === "test" && <p className="evidence-meta" role="status">Đang kiểm tra kết nối và gọi thử model…</p>}
      {check && <CheckResult result={check} />}

      <div className="form-actions">
        <button className="secondary-button" disabled={Boolean(busy) || Boolean(problem)}
                onClick={() => void runCheck()} type="button">
          Kiểm tra kết nối
        </button>
        <button className="primary-button" disabled={Boolean(busy) || Boolean(problem)}
                type="submit">
          {busy === "save" ? "Đang lưu…" : "Kiểm tra & Lưu"}
        </button>
        {forceOffered && (
          <button className="secondary-button" disabled={Boolean(busy)}
                  onClick={() => void save(true)} type="button">
            Vẫn lưu (chưa dùng được)
          </button>
        )}
        <button className="secondary-button" onClick={onCancel} type="button">Hủy</button>
      </div>
      {problem && <p className="evidence-meta">{problem}</p>}
    </form>
  );
}
