import { expect, it } from "vitest";

import type { ModelRegistryState } from "../../types";
import {
  buildPayload,
  chooseModel,
  chooseService,
  defaultAdvanced,
  eligibleProfiles,
  emptyForm,
  formFromProfile,
  formProblem,
  profileStatus,
  routeOf,
  slugName,
  usedBy,
  type RegistryProfile,
} from "./aiConfig";

function profile(extra: Partial<RegistryProfile> = {}): RegistryProfile {
  return {
    id: "1", profile_id: "p", adapter: "ollama_local", endpoint: "http://127.0.0.1:11434/v1",
    provider_approved: true, model_id: "m", revision: "v1", capabilities: ["answer"],
    privacy_zone: "internal", fallback: [], health: "ready", ...extra,
  };
}

it("derives hidden settings from the local runtime", () => {
  expect(defaultAdvanced("ollama_local")).toMatchObject({
    reasoningEffort: "none", temperature: "0", maxTokens: "1024", jsonMode: true,
    tokenField: "max_tokens", privacyZone: "internal", revision: "v1" });
  expect(defaultAdvanced("vllm_local").reasoningEffort).toBe("");
  expect(defaultAdvanced("llama_cpp_local").reasoningEffort).toBe("");
  expect(defaultAdvanced("ollama_local").functions).toContain("rerank");
});

it("fills the address from the runtime but never overwrites one the person wrote", () => {
  let form = emptyForm();
  expect(form.baseUrl).toBe("http://127.0.0.1:11434/v1");
  form = chooseService(form, "vllm_local");
  expect(form.baseUrl).toBe("http://127.0.0.1:8000/v1");
  form = { ...form, baseUrl: "http://192.168.1.50:8000/v1" };
  expect(chooseService(form, "llama_cpp_local").baseUrl).toBe("http://192.168.1.50:8000/v1");
  expect(chooseService({ ...form, baseUrl: "" }, "llama_cpp_local").baseUrl)
    .toBe("http://127.0.0.1:8080/v1");
});

it("recomputes hidden settings from the runtime only until the person touches them", () => {
  const form = chooseModel(chooseService(emptyForm(), "ollama_local"), "qwen3:1.7b");
  expect(form.advanced.reasoningEffort).toBe("none");
  const touched = { ...form, advancedTouched: true,
    advanced: { ...form.advanced, reasoningEffort: "high" } };
  expect(chooseService(touched, "vllm_local").advanced.reasoningEffort).toBe("high");
  const editing = formFromProfile(profile({ params: { reasoning_effort: "none" } }));
  expect(chooseModel(editing, "another").advanced.reasoningEffort).toBe("none");
});

it("turns a profile name into a valid identifier", () => {
  expect(slugName("Máy Ollama số 1 – Đà Nẵng")).toBe("May-Ollama-so-1--Da-Nang");
  expect(slugName("a:b_c.d-e")).toBe("a:b_c.d-e");
});

it("builds the payload of a new local profile with nothing asked beyond the four fields", () => {
  const form = { ...emptyForm(), name: "ollama-qwen", modelId: "qwen3:1.7b" };
  expect(buildPayload(form)).toEqual({
    profile_id: "ollama-qwen", adapter: "ollama_local", endpoint: "http://127.0.0.1:11434/v1",
    model_id: "qwen3:1.7b",
    capabilities: ["answer", "summarize", "report", "expand", "relation", "label", "rerank"],
    privacy_zone: "internal", revision: "v1", fallback: [], provider_approved: true,
    params: { json_mode: true, temperature: 0, max_tokens: 1024, reasoning_effort: "none" },
  });
});

it("loads a saved profile as stored and sends it back unchanged", () => {
  const legacy = profile({
    profile_id: "local-summarize", capabilities: ["summarize"], privacy_zone: "restricted",
    adapter: "openai_compatible", revision: "r7", fallback: ["other"],
    params: { temperature: 0, top_p: 0.9, max_tokens: 777, response_format: { type: "json_object" },
      reasoning_effort: "none" },
  });
  const form = formFromProfile(legacy);
  expect(form).toMatchObject({ editing: true, choice: "openai_compatible" });
  expect(buildPayload(form)).toEqual({
    profile_id: "local-summarize", adapter: "openai_compatible", endpoint: legacy.endpoint,
    model_id: "m", capabilities: ["summarize"], privacy_zone: "restricted", revision: "r7",
    fallback: ["other"], provider_approved: true,
    params: { json_mode: true, temperature: 0, top_p: 0.9, max_tokens: 777,
      reasoning_effort: "none" },
  });
  const embedding = formFromProfile(profile({
    capabilities: ["embedding"], params: { dimensions: 1024 } }));
  expect(buildPayload(embedding)).toMatchObject({
    capabilities: ["embedding"], params: { json_mode: false, embedding_dimensions: 1024 } });
});

it("names the first problem a person can fix", () => {
  const ok = { ...emptyForm(), name: "a", modelId: "m" };
  expect(formProblem(ok)).toBeNull();
  expect(formProblem({ ...ok, name: "" })).toMatch(/tên hồ sơ/i);
  expect(formProblem({ ...ok, baseUrl: "127.0.0.1:11434" })).toMatch(/http/);
  expect(formProblem({ ...ok, modelId: " " })).toMatch(/Model ID/);
  expect(formProblem({ ...ok, advanced: { ...ok.advanced, functions: [] } })).toMatch(/chức năng/);
  expect(formProblem({ ...ok, advanced: { ...ok.advanced, temperature: "3" } })).toMatch(/Nhiệt độ/);
  expect(formProblem({ ...ok, advanced: { ...ok.advanced, maxTokens: "9999" } })).toMatch(/token/);
});

it("classifies status, eligibility, routes and usage in local-only mode", () => {
  expect(profileStatus(profile())).toBe("ready");
  expect(profileStatus(profile({ health: "unknown" }))).toBe("unchecked");
  expect(profileStatus(profile({ health: "unhealthy" }))).toBe("error");
  expect(profileStatus(profile({ provider_approved: false }))).toBe("unapproved");
  const registry: ModelRegistryState = {
    profiles: [
      profile({ profile_id: "local", capabilities: ["answer", "summarize"] }),
      profile({ profile_id: "legacy-public", privacy_zone: "public", capabilities: ["answer"] }),
      profile({ profile_id: "emb", capabilities: ["embedding"] }),
    ],
    routes: [
      { mode: "LOCAL", stage: "answer", profile_id: "local", fallback: [] },
      { mode: "LOCAL", stage: "summarize", profile_id: "local", fallback: [] },
    ],
  };
  expect(eligibleProfiles(registry, "answer").map((p) => p.profile_id)).toEqual(["local"]);
  expect(eligibleProfiles(registry, "embedding").map((p) => p.profile_id)).toEqual(["emb"]);
  expect(routeOf(registry, "answer")?.profile_id).toBe("local");
  expect(usedBy(registry, "local")).toEqual(["Hỏi đáp: chọn căn cứ", "Diễn giải AI"]);
});

it("supports ocr role and native ollama params without changing legacy profiles", () => {
  const form = emptyForm();
  const ocrForm = {
    ...form,
    name: "local-qwen35-ocr",
    modelId: "qwen3.5:4b",
    advancedTouched: true,
    advanced: {
      ...form.advanced,
      role: "ocr" as const,
      ollamaNative: true,
      think: "false" as const,
      numCtx: "8192",
    },
  };
  expect(formProblem(ocrForm)).toBeNull();
  expect(buildPayload(ocrForm)).toMatchObject({
    profile_id: "local-qwen35-ocr",
    adapter: "ollama_local",
    capabilities: ["ocr"],
    params: { json_mode: false, ollama_native: true, think: false, num_ctx: 8192 },
  });
  expect(formProblem({ ...ocrForm, choice: "vllm_local" })).toMatch(/Ollama/);

  const parsed = formFromProfile(profile({
    profile_id: "local-qwen35-ocr",
    capabilities: ["ocr"],
    params: { ollama_native: true, think: false, num_ctx: 8192 },
  }));
  expect(parsed.advanced.role).toBe("ocr");
  expect(parsed.advanced.ollamaNative).toBe(true);
  expect(parsed.advanced.think).toBe("false");
  expect(parsed.advanced.numCtx).toBe("8192");
});
