import type { ModelRegistryState } from "../../types";

/**
 * Local AI Model Registry settings as the Admin Portal sees them.
 *
 * The backend contract is unchanged: a profile is adapter + endpoint + model id + roles
 * (capabilities) + privacy zone + parameters.  Only local runtimes (localhost / loopback
 * or allowlisted LAN servers) are supported.
 */

export type RegistryProfile = ModelRegistryState["profiles"][number];

export interface ModelProfilePayload {
  profile_id: string;
  adapter: string;
  endpoint: string;
  model_id: string;
  capabilities: string[];
  privacy_zone: string;
  revision: string;
  fallback: string[];
  provider_approved: boolean;
  params: {
    temperature?: number;
    top_p?: number;
    max_tokens?: number;
    json_mode: boolean;
    reasoning_effort?: string;
    token_limit_field?: string;
    embedding_dimensions?: number;
    ollama_native?: boolean;
    think?: boolean;
    num_ctx?: number;
  };
}

// ---------------------------------------------------------------- functions (stages)
export interface AiFunction {
  stage: string;
  label: string;
  hint: string;
  /** Assigned here; the embedding model is changed in "Embedding" (it needs a new index). */
  editable: boolean;
}

export const AI_FUNCTIONS: AiFunction[] = [
  { stage: "answer", label: "Hỏi đáp: chọn căn cứ",
    hint: "Chọn điều khoản trả lời câu hỏi của người dùng.", editable: true },
  { stage: "summarize", label: "Diễn giải AI",
    hint: "Viết Tổng quan AI và câu trả lời từ các căn cứ đã chọn.", editable: true },
  { stage: "report", label: "Tổng hợp & Báo cáo",
    hint: "Tổng hợp báo cáo nhiều tài liệu; chưa gán riêng sẽ dùng chung model Diễn giải AI.",
    editable: true },
  { stage: "expand", label: "Tìm kiếm: mở rộng khái niệm",
    hint: "Gợi ý từ đồng nghĩa cho câu hỏi để tìm đủ hơn.", editable: true },
  { stage: "relation", label: "Hiệu lực: nhận diện quan hệ văn bản",
    hint: "Đề xuất văn bản sửa đổi, thay thế để người duyệt xác nhận.", editable: true },
  { stage: "label", label: "Phân nhóm nội dung",
    hint: "Đề xuất nhóm nội dung cho điều khoản.", editable: true },
  { stage: "ocr", label: "OCR AI đọc trang scan",
    hint: "Đọc chữ và bảng từ ảnh trang PDF scan theo yêu cầu; chỉ dùng Ollama cục bộ.",
    editable: true },
  { stage: "rerank", label: "Xếp hạng lại kết quả",
    hint: "Sắp xếp lại kết quả tìm kiếm; mặc định đang tắt.", editable: true },
  { stage: "embedding", label: "Tìm theo nghĩa (embedding)",
    hint: "Tạo vector cho văn bản; đổi model ở mục Embedding để dựng lại chỉ mục.",
    editable: false },
];

export const GENERATION_STAGES = AI_FUNCTIONS
  .filter((item) => item.stage !== "embedding" && item.stage !== "ocr")
  .map((item) => item.stage);

export function functionLabel(stage: string): string {
  return AI_FUNCTIONS.find((item) => item.stage === stage)?.label ?? stage;
}

// ---------------------------------------------------------------- local runtimes
export interface Choice { value: string; label: string; baseUrl: string }

export const LOCAL_RUNTIMES: Choice[] = [
  { value: "ollama_local", label: "Ollama", baseUrl: "http://127.0.0.1:11434/v1" },
  { value: "vllm_local", label: "vLLM", baseUrl: "http://127.0.0.1:8000/v1" },
  { value: "llama_cpp_local", label: "llama.cpp", baseUrl: "http://127.0.0.1:8080/v1" },
];
const LEGACY_RUNTIME: Choice = {
  value: "openai_compatible", label: "Khác (cục bộ /v1)", baseUrl: "",
};

export function runtimeChoices(current: string): Choice[] {
  return LOCAL_RUNTIMES.some((item) => item.value === current)
    ? LOCAL_RUNTIMES : [...LOCAL_RUNTIMES, LEGACY_RUNTIME];
}

export function describeProfile(profile: RegistryProfile): string {
  return [...LOCAL_RUNTIMES, LEGACY_RUNTIME].find((item) => item.value === profile.adapter)?.label
    ?? profile.adapter;
}

// ---------------------------------------------------------------- derived defaults
export interface AdvancedForm {
  role: "text" | "embedding" | "ocr";
  functions: string[];
  temperature: string;
  topP: number | null;
  maxTokens: string;
  reasoningEffort: string;
  tokenField: string;
  jsonMode: boolean;
  embeddingDimensions: string;
  ollamaNative: boolean;
  think: "" | "false" | "true";
  numCtx: string;
  revision: string;
  fallback: string;
  privacyZone: string;
}

/** What the system chooses for a local runtime (nothing is asked). */
export function defaultAdvanced(choice: string): AdvancedForm {
  // Ollama starts thinking models in thinking mode; short JSON answers need it off.
  return {
    role: "text",
    functions: [...GENERATION_STAGES],
    temperature: "0",
    topP: null,
    maxTokens: "1024",
    reasoningEffort: choice === "ollama_local" ? "none" : "",
    tokenField: "max_tokens",
    jsonMode: true,
    embeddingDimensions: "",
    ollamaNative: false,
    think: "",
    numCtx: "",
    revision: "v1",
    fallback: "",
    privacyZone: "internal",
  };
}

// ---------------------------------------------------------------- form state
export interface ProfileForm {
  editing: boolean;
  name: string;
  /** Local adapter: ollama_local, vllm_local, llama_cpp_local (or openai_compatible). */
  choice: string;
  baseUrl: string;
  modelId: string;
  advanced: AdvancedForm;
  /** Once the person changed an advanced value, choices no longer rewrite it. */
  advancedTouched: boolean;
}

export function defaultBaseUrl(choice: string): string {
  return LOCAL_RUNTIMES.find((item) => item.value === choice)?.baseUrl ?? "";
}

export function emptyForm(): ProfileForm {
  const choice = LOCAL_RUNTIMES[0].value;
  return {
    editing: false,
    name: "",
    choice,
    baseUrl: defaultBaseUrl(choice),
    modelId: "",
    advanced: defaultAdvanced(choice),
    advancedTouched: false,
  };
}

/** Profile names are identifiers: no accents, no spaces. */
export function slugName(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d")
    .replace(/Đ/g, "D").replace(/\s+/g, "-").replace(/[^A-Za-z0-9_.:-]/g, "").slice(0, 100);
}

function withDerived(form: ProfileForm, choice: string): ProfileForm {
  return form.advancedTouched || form.editing
    ? form : { ...form, advanced: defaultAdvanced(choice) };
}

/** A new runtime fills the address, unless the person wrote a different one. */
export function chooseService(form: ProfileForm, choice: string): ProfileForm {
  const untouched = !form.baseUrl.trim() || form.baseUrl.trim() === defaultBaseUrl(form.choice);
  return withDerived({
    ...form, choice, baseUrl: untouched ? defaultBaseUrl(choice) : form.baseUrl,
  }, choice);
}

export function chooseModel(form: ProfileForm, modelId: string): ProfileForm {
  return { ...form, modelId };
}

export function formFromProfile(profile: RegistryProfile): ProfileForm {
  const params = profile.params ?? {};
  const embedding = profile.capabilities.length === 1 && profile.capabilities[0] === "embedding";
  const ocr = profile.capabilities.length === 1 && profile.capabilities[0] === "ocr";
  const str = (value: number | null | undefined) => (value != null ? String(value) : "");
  const thinkVal = typeof params.think === "boolean" ? (params.think ? "true" : "false") : "";
  return {
    editing: true, name: profile.profile_id,
    choice: profile.adapter,
    baseUrl: profile.endpoint, modelId: profile.model_id,
    advancedTouched: true,
    advanced: {
      role: embedding ? "embedding" : ocr ? "ocr" : "text",
      functions: embedding || ocr ? [] : [...profile.capabilities],
      temperature: str(params.temperature), topP: params.top_p ?? null,
      maxTokens: str(params.max_tokens), reasoningEffort: params.reasoning_effort ?? "",
      tokenField: params.token_limit_field ?? "max_tokens",
      jsonMode: Boolean(params.response_format), embeddingDimensions: str(params.dimensions),
      ollamaNative: Boolean(params.ollama_native), think: thinkVal, numCtx: str(params.num_ctx),
      revision: profile.revision, fallback: profile.fallback.join(", "),
      privacyZone: profile.privacy_zone === "restricted" ? "restricted" : "internal",
    },
  };
}

function numberField<K extends string>(key: K, value: string): Partial<Record<K, number>> {
  return value.trim() ? ({ [key]: Number(value) } as Record<K, number>) : {};
}

export function buildPayload(form: ProfileForm): ModelProfilePayload {
  const adv = form.advanced;
  const embedding = adv.role === "embedding";
  const ocr = adv.role === "ocr";
  const params: ModelProfilePayload["params"] = {
    json_mode: embedding || ocr ? false : adv.jsonMode,
  };
  if (embedding) {
    Object.assign(params, numberField("embedding_dimensions", adv.embeddingDimensions));
  } else if (ocr) {
    Object.assign(params, numberField("temperature", adv.temperature));
    params.ollama_native = true;
    params.think = adv.think === "true";
    params.num_ctx = adv.numCtx.trim() ? Number(adv.numCtx) : 8192;
  } else {
    Object.assign(params, numberField("temperature", adv.temperature),
      numberField("max_tokens", adv.maxTokens));
    if (adv.topP != null) params.top_p = adv.topP;
    if (adv.reasoningEffort) params.reasoning_effort = adv.reasoningEffort;
    if (adv.tokenField !== "max_tokens") params.token_limit_field = adv.tokenField;
    if (adv.ollamaNative) params.ollama_native = true;
    if (adv.think === "true" || adv.think === "false") params.think = adv.think === "true";
    if (adv.numCtx.trim()) Object.assign(params, numberField("num_ctx", adv.numCtx));
  }
  return {
    profile_id: form.name.trim(),
    adapter: form.choice,
    endpoint: form.baseUrl.trim(),
    model_id: form.modelId.trim(),
    capabilities: embedding ? ["embedding"] : ocr ? ["ocr"] : adv.functions,
    privacy_zone: adv.privacyZone,
    revision: adv.revision.trim() || "v1",
    fallback: adv.fallback.split(",").map((item) => item.trim()).filter(Boolean),
    // Saving a profile from this form is the administrator's approval of the service;
    // the server still enforces loopback/LAN endpoint rules on every call.
    provider_approved: true,
    params,
  };
}

const NAME_PATTERN = /^[A-Za-z0-9_.:-]{1,100}$/;

/** First problem a person can fix before anything is sent, or null. */
export function formProblem(form: ProfileForm): string | null {
  if (!NAME_PATTERN.test(form.name)) {
    return "Nhập tên hồ sơ (chữ không dấu, số, - _ . :).";
  }
  if (!/^https?:\/\/[^\s/]+/i.test(form.baseUrl.trim())) {
    return "Địa chỉ máy chủ cần dạng http://máy:cổng/v1.";
  }
  if (!form.modelId.trim()) return "Nhập Model ID.";
  const adv = form.advanced;
  if (adv.role === "ocr" && form.choice !== "ollama_local") {
    return "OCR AI chỉ hỗ trợ runtime Ollama chạy nội bộ (loopback).";
  }
  if (adv.role === "text" && adv.functions.length === 0) {
    return "Chọn ít nhất một chức năng cho model (Nâng cao).";
  }
  const temperature = adv.temperature.trim();
  if ((adv.role === "text" || adv.role === "ocr") && temperature && !(Number(temperature) >= 0 && Number(temperature) <= 2)) {
    return "Nhiệt độ phải từ 0 đến 2 (Nâng cao).";
  }
  const tokens = adv.maxTokens.trim();
  if (adv.role === "text" && tokens && !(Number(tokens) >= 1 && Number(tokens) <= 2048)) {
    return "Giới hạn token phải từ 1 đến 2048 (Nâng cao).";
  }
  const ctx = adv.numCtx.trim();
  if (ctx && !(Number(ctx) >= 1024 && Number(ctx) <= 32768)) {
    return "Ngữ cảnh num_ctx phải từ 1024 đến 32768 (Nâng cao).";
  }
  const dims = adv.embeddingDimensions.trim();
  if (adv.role === "embedding" && dims && !(Number(dims) >= 1 && Number(dims) <= 4000)) {
    return "Số chiều vector phải từ 1 đến 4000 (Nâng cao).";
  }
  return null;
}

// ---------------------------------------------------------------- status and assignments
export type ProfileStatus = "ready" | "unchecked" | "error" | "unapproved";

export function profileStatus(profile: RegistryProfile): ProfileStatus {
  if (!profile.provider_approved) return "unapproved";
  if (profile.health === "ready") return "ready";
  return profile.health === "unhealthy" ? "error" : "unchecked";
}

export const STATUS_TEXT: Record<ProfileStatus, string> = {
  ready: "Sẵn sàng", unchecked: "Chưa kiểm tra", error: "Lỗi kết nối",
  unapproved: "Chưa cho phép",
};

/** Local profiles that may be assigned to ``stage``. */
export function eligibleProfiles(registry: ModelRegistryState, stage: string): RegistryProfile[] {
  return registry.profiles.filter((profile) =>
    (profile.capabilities.includes(stage)
      || (stage === "report" && profile.capabilities.includes("summarize")))
    && profile.privacy_zone !== "public"
    && (stage !== "ocr" || profile.adapter === "ollama_local"));
}

export function routeOf(registry: ModelRegistryState, stage: string) {
  return registry.routes.find((route) => route.mode === "LOCAL" && route.stage === stage);
}

/** Where a profile is used: ["Hỏi đáp: chọn căn cứ", …]. */
export function usedBy(registry: ModelRegistryState, profileId: string): string[] {
  return registry.routes
    .filter((route) => route.mode === "LOCAL"
      && (route.profile_id === profileId || route.fallback.includes(profileId)))
    .map((route) => functionLabel(route.stage));
}

// ---------------------------------------------------------------- check results
export const CHECK_TITLES: Record<string, string> = {
  config: "Cấu hình hợp lệ", approval: "Cho phép sử dụng",
  connect: "Kết nối máy chủ", model: "Có model này",
  vision: "Hỗ trợ đọc ảnh (vision)", generate: "Gọi thử model",
  json: "Trả lời đúng JSON", embed: "Tạo vector",
};

const CODE_TEXT: Record<string, string> = {
  ADAPTER_UNSUPPORTED: "Loại runtime này chưa được hỗ trợ.",
  AI_ENDPOINT_INVALID: "Địa chỉ không hợp lệ: cần dạng http://máy:cổng/v1.",
  AI_LOCAL_ENDPOINT_DENIED: "Địa chỉ nội bộ chưa được cho phép: localhost và 127.0.0.1 luôn dùng được; máy khác trong LAN cần khai trong EVIDENCE_AI_ALLOWED_LAN_ENDPOINTS.",
  PROFILE_INVALID: "Tên hồ sơ, Model ID hoặc phiên bản không hợp lệ.",
  MODEL_CAPABILITY_UNAVAILABLE: "Hồ sơ chưa gắn chức năng nào.",
  CONNECTION_FAILED: "Không kết nối được tới máy chủ. Kiểm tra địa chỉ, cổng và dịch vụ đã chạy chưa.",
  AUTH_FAILED: "Máy chủ AI nội bộ từ chối xác thực (401/403). Kiểm tra biến môi trường EVIDENCE_LOCAL_AI_TOKEN nếu máy chủ LAN có bật --api-key.",
  ENDPOINT_NOT_FOUND: "Không tìm thấy đường dẫn dịch vụ. Địa chỉ thường kết thúc bằng /v1.",
  MODELS_LIST_UNSUPPORTED: "Dịch vụ không có danh sách model nên chưa xác nhận được tên model; vẫn gọi thử.",
  RATE_LIMITED: "Dịch vụ giới hạn tần suất hoặc hạn mức. Thử lại sau.",
  REQUEST_REFUSED: "Dịch vụ từ chối yêu cầu.",
  RESPONSE_INVALID: "Dịch vụ trả về dữ liệu không đúng định dạng tương thích OpenAI (/v1).",
  RESPONSE_TOO_LARGE: "Phản hồi quá lớn.",
  MODEL_NOT_FOUND: "Dịch vụ không có model này. Kiểm tra lại Model ID.",
  VISION_UNSUPPORTED: "Model này chưa có lớp đọc ảnh (projector/vision) để chạy OCR AI.",
  OCR_VISION_UNSUPPORTED: "Model này không hỗ trợ đọc ảnh (vision).",
  RESPONSE_TRUNCATED: "Phản hồi bị cắt do chạm giới hạn token đầu ra.",
  REQUEST_PARAMS_REJECTED: "Dịch vụ từ chối tham số gọi model. Xem mục Nâng cao: mức suy luận, ép đầu ra JSON.",
  CHAT_ENDPOINT_NOT_FOUND: "Dịch vụ không có điểm gọi chat (/chat/completions). Kiểm tra địa chỉ.",
  EMPTY_ANSWER: "Model trả lời rỗng, thường do model suy luận dùng hết số token. Tăng giới hạn token hoặc giảm mức suy luận (Nâng cao).",
  JSON_NOT_RETURNED: "Lần thử này model chưa trả JSON hợp lệ; các chức năng cần JSON có thể chập chờn.",
  PROVIDER_UNAPPROVED: "Hồ sơ chưa được cho phép sử dụng. Lưu lại hồ sơ qua biểu mẫu để kích hoạt.",
  MODEL_STAGE_UNSUPPORTED: "Chức năng gắn cho model không hợp lệ (embedding và ocr không đi chung với chức năng khác).",
};

export function codeText(code: string | undefined): string {
  return (code && CODE_TEXT[code]) || (code ? `Mã lỗi: ${code}` : "");
}

export interface ModelCheck {
  id: string;
  status: "ok" | "fail" | "warn" | "skip";
  code?: string;
  ms?: number;
  info?: { dimensions?: number; count?: number };
}

export interface ModelCheckResult {
  ok: boolean;
  usable: boolean;
  checks: ModelCheck[];
  stage?: string;
  latency_ms?: number | null;
  dimensions?: number | null;
  models?: string[];
  /** Saved-profile checks only. */
  health?: string;
  status?: string;
  profile_id?: string;
}
