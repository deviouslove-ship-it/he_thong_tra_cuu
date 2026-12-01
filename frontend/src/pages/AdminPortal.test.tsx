import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AdminPortal } from "./AdminPortal";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const ADMIN = {
  id: "admin", username: "admin", display_name: "Quản trị", roles: ["SYS_ADMIN"],
  permissions: [], must_change_password: false,
};
const PASSED = {
  ok: true, usable: true, latency_ms: 80, health: "ready", status: "ready",
  checks: [{ id: "config", status: "ok" }, { id: "connect", status: "ok" }],
};

function registryFetcher(): ReturnType<typeof vi.fn> {
  return vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("model-registry/test")) return reply(PASSED);
    if (url.endsWith("/test")) return reply(PASSED);
    if (url.endsWith("model-registry") && init?.method === "POST") return reply({ profile_id: "x" }, 201);
    if (url.endsWith("model-registry")) {
      return reply({ profiles: [], routes: [] });
    }
    if (url.endsWith("audit-events")) return reply({ chain: { valid: true, checked: 0 }, events: [] });
    return reply([]);
  });
}

async function openAiTab(fetcher: ReturnType<typeof vi.fn>) {
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="admin-fixture" currentUser={ADMIN} />);
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(4));
  fireEvent.click(screen.getByRole("button", { name: "Mô hình AI & Kiểm toán" }));
}

function postedPayloads(fetcher: ReturnType<typeof vi.fn>): Record<string, unknown>[] {
  return fetcher.mock.calls
    .filter(([url, init]) => String(url).endsWith("model-registry") && (init as RequestInit)?.method === "POST")
    .map(([, init]) => JSON.parse(String((init as RequestInit).body)) as Record<string, unknown>);
}

it("splits AI setup into models, assignments and embedding, and saves a local model after checking it", async () => {
  const fetcher = registryFetcher();
  await openAiTab(fetcher);
  expect(screen.getByRole("button", { name: /1\. Mô hình AI/ })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "2. Phân công AI" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Embedding/ })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Thêm mô hình AI" }));
  const form = screen.getByRole("form", { name: "Cấu hình mô hình AI nội bộ" });
  expect(screen.queryByRole("option", { name: /Anthropic/ })).not.toBeInTheDocument();
  fireEvent.change(within(form).getByLabelText("Tên hồ sơ"), { target: { value: "configured-profile" } });
  fireEvent.change(within(form).getByLabelText("Model ID"), { target: { value: "configured-model" } });
  fireEvent.change(within(form).getByLabelText("Địa chỉ máy chủ"), { target: { value: "http://127.0.0.1:9000/v1" } });
  fireEvent.click(within(form).getByRole("button", { name: "Kiểm tra & Lưu" }));
  await waitFor(() => expect(postedPayloads(fetcher)).toHaveLength(1));
  const urls = fetcher.mock.calls.map(([url]) => String(url));
  const test = urls.findIndex((url) => url.endsWith("model-registry/test"));
  const save = fetcher.mock.calls.findIndex(([url, init]) =>
    String(url).endsWith("model-registry") && (init as RequestInit)?.method === "POST");
  expect(test).toBeGreaterThan(-1);
  expect(test).toBeLessThan(save);
  expect(postedPayloads(fetcher)[0]).toMatchObject({
    profile_id: "configured-profile", model_id: "configured-model",
    endpoint: "http://127.0.0.1:9000/v1", provider_approved: true,
  });
});

it("saves an embedding profile from the advanced role with no chat parameters", async () => {
  const fetcher = registryFetcher();
  await openAiTab(fetcher);
  fireEvent.click(screen.getByRole("button", { name: "Thêm mô hình AI" }));
  const form = screen.getByRole("form", { name: "Cấu hình mô hình AI nội bộ" });
  fireEvent.change(within(form).getByLabelText("Vai trò"), { target: { value: "embedding" } });
  expect(within(form).queryByLabelText("Mức suy luận")).not.toBeInTheDocument();
  fireEvent.change(within(form).getByLabelText("Tên hồ sơ"), { target: { value: "embed-profile" } });
  fireEvent.change(within(form).getByLabelText("Model ID"), { target: { value: "embed-model" } });
  fireEvent.change(within(form).getByLabelText("Địa chỉ máy chủ"), { target: { value: "http://127.0.0.1:9001/v1" } });
  fireEvent.change(within(form).getByLabelText(/Số chiều vector/), { target: { value: "512" } });
  fireEvent.click(within(form).getByRole("button", { name: "Kiểm tra & Lưu" }));
  await waitFor(() => expect(postedPayloads(fetcher)).toHaveLength(1));
  const payload = postedPayloads(fetcher)[0] as { params: Record<string, unknown> };
  expect(payload).toMatchObject({ capabilities: ["embedding"], model_id: "embed-model" });
  expect(payload.params).toMatchObject({ json_mode: false, embedding_dimensions: 512 });
});

it("warns about a possible content duplicate after creating a PDF draft", async () => {
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    if (url.endsWith("/documents/drafts") && init?.method === "POST") {
      return Promise.resolve(new Response(JSON.stringify({
        document_id: "new-doc", document_version_id: "new-version", sha256: "a".repeat(64),
        page_count: 1, node_count: 2, review_required_pages: 0, content_check_available: true,
        potential_duplicates: [{ document_version_id: "old-version", title: "Văn bản đã có",
          document_number: "01/2026", status: "draft" }],
      }), { status: 201 }));
    }
    return Promise.resolve(new Response("[]", { status: 200 }));
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="curator-fixture" currentUser={{
    id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
    permissions: [], must_change_password: false,
  }} />);
  fireEvent.change(screen.getByLabelText("Tiêu đề văn bản"), { target: { value: "Văn bản mới" } });
  const singleChooser = screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)");
  fireEvent.change(singleChooser, {
    target: { files: [new File(["%PDF-"], "source.pdf", { type: "application/pdf" })] },
  });
  // The input is cleared after selection; the form must still validate because the
  // file lives in React state rather than in the native input value.
  expect(singleChooser).not.toBeRequired();
  fireEvent.submit(screen.getByRole("button", { name: "Tạo bản nháp" }).closest("form")!);
  expect(await screen.findByText(/có thể trùng nội dung/i)).toHaveTextContent("Văn bản đã có");
});

it("uploads several PDFs one at a time, keeps their metadata separate, and retries failures only", async () => {
  let releaseFirst!: (response: Response) => void;
  const firstResponse = new Promise<Response>((resolve) => { releaseFirst = resolve; });
  const sent: Array<{ filename: string; title: string; number: string | null;
    source: string | null; publicationDate: string | null; issuingBody: string | null;
    classification: string | null }> = [];
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    if (url.endsWith("/documents/drafts") && init?.method === "POST") {
      const form = init.body as FormData;
      sent.push({ filename: (form.get("file") as File).name, title: String(form.get("title")),
        number: form.get("document_number") as string | null, source: form.get("official_url") as string | null,
        publicationDate: form.get("publication_date") as string | null,
        issuingBody: form.get("issuing_body") as string | null,
        classification: form.get("classification_level") as string | null });
      if (sent.length === 1) return firstResponse;
      if (sent.length === 2) return Promise.resolve(new Response(JSON.stringify({
        code: "DUPLICATE_PDF_HASH", message: "Bản PDF này đã được nhập.",
      }), { status: 409 }));
      return Promise.resolve(new Response(JSON.stringify({
        document_id: `doc-${sent.length}`, document_version_id: `version-${sent.length}`,
        sha256: "a".repeat(64), page_count: 1, node_count: 2, review_required_pages: 0,
        content_check_available: true, potential_duplicates: [],
      }), { status: 201 }));
    }
    return Promise.resolve(new Response("[]", { status: 200 }));
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="curator-fixture" currentUser={{
    id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
    permissions: [], must_change_password: false, clearance_rank: 3,
  }} />);
  const chooser = screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)");
  expect(chooser).toHaveAttribute("multiple");
  fireEvent.change(chooser, { target: { files: [
    new File(["one"], "mot.pdf", { type: "application/pdf" }),
    new File(["two"], "hai.pdf", { type: "application/pdf" }),
    new File(["three"], "ba.pdf", { type: "application/pdf" }),
  ] } });
  fireEvent.change(screen.getByLabelText("Tiêu đề tệp 1"), { target: { value: "Văn bản một" } });
  fireEvent.change(screen.getByLabelText("Số hiệu tệp 1"), { target: { value: "01/2026" } });
  fireEvent.change(screen.getByLabelText("Ngày ban hành tệp 1"), { target: { value: "2026-01-05" } });
  fireEvent.change(screen.getByLabelText("Cơ quan ban hành tệp 1"), { target: { value: "Bộ Công an" } });
  // L21: each batch file keeps its own classification level.
  fireEvent.change(screen.getByLabelText("Độ mật tệp 1"), { target: { value: "MAT" } });
  fireEvent.change(screen.getByLabelText("Đường dẫn nguồn tệp 2"), { target: { value: "https://example.org/two" } });
  // L21: a second selection appends instead of replacing the current batch.
  fireEvent.change(chooser, { target: { files: [
    new File(["four"], "bon.pdf", { type: "application/pdf" }),
  ] } });
  expect(screen.getByRole("group", { name: "Tệp 4: bon.pdf" })).toBeInTheDocument();
  fireEvent.submit(screen.getByRole("button", { name: /Tạo.*bản nháp/ }).closest("form")!);
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toEqual({ filename: "mot.pdf", title: "Văn bản một", number: "01/2026",
    source: null, publicationDate: "2026-01-05", issuingBody: "Bộ Công an",
    classification: "MAT" });
  releaseFirst(new Response(JSON.stringify({
    document_id: "doc-1", document_version_id: "version-1", sha256: "a".repeat(64),
    page_count: 1, node_count: 2, review_required_pages: 0, content_check_available: true,
    potential_duplicates: [],
  }), { status: 201 }));
  await waitFor(() => expect(sent).toHaveLength(4));
  expect(sent[1]).toEqual({ filename: "hai.pdf", title: "hai", number: null,
    source: "https://example.org/two", publicationDate: null, issuingBody: null,
    classification: "THUONG" });
  expect(sent[2].filename).toBe("ba.pdf");
  expect(sent[3].filename).toBe("bon.pdf");
  const second = screen.getByRole("group", { name: "Tệp 2: hai.pdf" });
  await within(second).findByText(/Bản PDF này đã được nhập/);
  expect(within(screen.getByRole("group", { name: "Tệp 1: mot.pdf" })).getByText(/Đã lưu nháp/)).toBeInTheDocument();
  expect(within(screen.getByRole("group", { name: "Tệp 3: ba.pdf" })).getByText(/Đã lưu nháp/)).toBeInTheDocument();
  fireEvent.submit(screen.getByRole("button", { name: /Thử lại các tệp chưa thành công/ }).closest("form")!);
  await waitFor(() => expect(sent).toHaveLength(5));
  expect(sent[4].filename).toBe("hai.pdf");
});

it("removes redundant ABAC category lookup UI and shows Vietnamese roles and audit labels", async () => {
  const userPosts: Array<Record<string, unknown>> = [];
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.includes("/admin/categories")) {
      return reply([
        { id: "cat-1", code: "CONG_VU", name: "Công vụ", can_query: true, can_review: true, document_count: 2 },
        { id: "cat-2", code: "AN_NINH", name: "An ninh", document_count: 0, deleted: true,
          deleted_at: "2026-11-28T10:00:00Z" },
      ]);
    }
    if (url.endsWith("/admin/users") && init?.method === "POST") {
      userPosts.push(JSON.parse(String(init.body)) as Record<string, unknown>);
      return reply({ id: "u-new" }, 201);
    }
    if (url.endsWith("/admin/users")) {
      return reply([
        {
          id: "u-1",
          username: "canbo1",
          display_name: "Cán bộ 1",
          roles: ["USER", "CURATOR"],
          category_ids: [],
          must_change_password: false,
          disabled: false,
          clearance_rank: 1,
          clearance_level: "MAT",
          all_categories: true,
        },
        {
          id: "u-legacy",
          username: "canbo_cu",
          display_name: "Cán bộ cũ",
          roles: ["REVIEWER"],
          category_ids: [],
          must_change_password: false,
          disabled: false,
          clearance_rank: 0,
          clearance_level: "THUONG",
          all_categories: false,
        },
      ]);
    }
    if (url.endsWith("/admin/model-registry")) return reply({ profiles: [], routes: [] });
    if (url.endsWith("/admin/audit-events")) {
      return reply({
        chain: { valid: true, checked: 1 },
        events: [
          {
            id: 1,
            occurred_at: "2026-11-28T10:00:00Z",
            principal_id: "u-1",
            username: "canbo1",
            action: "auth.login",
            target_type: "user",
            target_id: "u-1",
            event_hash: "abcdef1234567890",
            metadata: {},
          },
        ],
      });
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);

  render(<AdminPortal accessToken="admin-fixture" currentUser={ADMIN} />);
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(4));

  fireEvent.click(screen.getByRole("button", { name: /Tài khoản & Phân quyền/ }));
  expect(screen.queryByText(/Danh mục được phép tra cứu/)).not.toBeInTheDocument();
  expect(screen.queryByText(/Phạm vi cũ theo danh mục/)).not.toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Đổi mật khẩu cá nhân" })).not.toBeInTheDocument();
  expect(screen.queryByText(/RBAC|ABAC|\(USER\)|\(CURATOR\)/)).not.toBeInTheDocument();
  expect(screen.getByText("Người tra cứu, Biên tập nguồn")).toBeInTheDocument();

  const quickFilter = screen.getByRole("searchbox", { name: "Lọc nhanh tài khoản" });
  fireEvent.change(quickFilter, { target: { value: "canbo_cu" } });
  expect(screen.getByText("Cán bộ cũ")).toBeInTheDocument();
  expect(screen.queryByText("Cán bộ 1")).not.toBeInTheDocument();
  fireEvent.change(quickFilter, { target: { value: "" } });

  const createForm = screen.getByRole("region", { name: "Tạo hoặc cập nhật tài khoản" });
  fireEvent.change(within(createForm).getByLabelText("Tên đăng nhập"), { target: { value: "canbo2" } });
  fireEvent.change(within(createForm).getByLabelText("Họ tên hiển thị"), { target: { value: "Cán bộ 2" } });
  fireEvent.change(within(createForm).getByLabelText(/Mật khẩu khởi tạo/), { target: { value: "MatKhauManh!2026" } });
  fireEvent.click(within(createForm).getByRole("button", { name: "Lưu tài khoản" }));

  await waitFor(() => expect(userPosts).toHaveLength(1));
  expect(userPosts[0]).toMatchObject({ username: "canbo2", category_ids: [], all_categories: false });

  fireEvent.click(screen.getByRole("button", { name: "Mô hình AI & Kiểm toán" }));
  fireEvent.click(screen.getByRole("button", { name: /Nhật ký Kiểm toán/ }));
  expect(await screen.findByText("Đăng nhập · Tài khoản")).toBeInTheDocument();
  expect(screen.queryByText("auth.login · user")).not.toBeInTheDocument();
});

it("hides conflict triage tab for pure CURATOR and omits redundant draft approval boilerplate", async () => {
  const fetcher = vi.fn().mockImplementation(() => Promise.resolve(new Response("[]", { status: 200 })));
  vi.stubGlobal("fetch", fetcher);

  render(
    <AdminPortal
      accessToken="curator-token"
      currentUser={{
        id: "curator-1",
        username: "curator",
        display_name: "Biên tập",
        roles: ["CURATOR"],
        permissions: [],
        must_change_password: false,
      }}
    />,
  );
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(2));

  expect(screen.queryByRole("button", { name: "Rà soát mâu thuẫn" })).not.toBeInTheDocument();
  expect(screen.queryByText(/Tách biệt nhiệm vụ/)).not.toBeInTheDocument();
});

it("keeps user category scope, uses the lock endpoint and restores deleted categories", async () => {
  const userPosts: Array<Record<string, unknown>> = [];
  const lockCalls: Array<{ url: string; body: Record<string, unknown> }> = [];
  const restoreCalls: string[] = [];
  const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
  const users = [
    {
      id: "admin",
      username: "admin",
      display_name: "Quản trị",
      roles: ["SYS_ADMIN"],
      category_ids: [],
      must_change_password: false,
      disabled: false,
      clearance_rank: 0,
      clearance_level: "THUONG",
      all_categories: false,
      lock_kind: "disabled",
    },
    {
      id: "u-2",
      username: "canbo2",
      display_name: "Cán bộ đã vô hiệu hóa",
      roles: ["USER"],
      category_ids: ["cat-2"],
      review_category_ids: [],
      must_change_password: false,
      disabled: true,
      clearance_rank: 0,
      clearance_level: "THUONG",
      all_categories: false,
      lock_kind: "disabled",
    },
    {
      id: "u-1",
      username: "canbo1",
      display_name: "Cán bộ 1",
      roles: ["USER"],
      category_ids: ["cat-1"],
      review_category_ids: [],
      must_change_password: false,
      disabled: false,
      clearance_rank: 0,
      clearance_level: "THUONG",
      all_categories: false,
      lock_kind: "disabled",
    },
  ];
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.includes("/admin/categories") && url.includes("/restore")) {
      restoreCalls.push(url);
      return reply({ id: "cat-2", code: "AN_NINH", name: "An ninh" });
    }
    if (url.includes("/admin/categories")) {
      return reply([
        { id: "cat-1", code: "CONG_VU", name: "Công vụ", document_count: 2 },
        { id: "cat-2", code: "AN_NINH", name: "An ninh", document_count: 0, deleted: true },
      ]);
    }
    if (url.includes("/admin/users/") && url.endsWith("/lock")) {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      lockCalls.push({ url, body });
      return reply({
        id: "u-1", username: "canbo1", disabled: Boolean(body.disabled),
        lock_kind: body.disabled ? "admin_locked" : "disabled",
      });
    }
    if (url.endsWith("/admin/users") && init?.method === "POST") {
      userPosts.push(JSON.parse(String(init.body)) as Record<string, unknown>);
      return reply({ id: "u-1" }, 201);
    }
    if (url.endsWith("/admin/users")) return reply(users);
    if (url.endsWith("/admin/model-registry")) return reply({ profiles: [], routes: [] });
    if (url.endsWith("/admin/audit-events")) {
      return reply({
        chain: { valid: true, checked: 1 },
        events: [{
          id: "ev-1", action: "admin.delete_category", target_type: "category",
          target_id: "cat-1", metadata: { category_ids: ["cat-1"] },
          event_hash: "a".repeat(64), occurred_at: "2026-01-01T00:00:00Z",
        }],
      });
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="admin-fixture" currentUser={ADMIN} />);
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(3));

  fireEvent.click(screen.getByRole("button", { name: /Tài khoản & Phân quyền/ }));
  const userRow = () => screen.getByText("Cán bộ 1").closest("tr") as HTMLElement;

  // New UX: the list shows the categories a user may query and a disabled account
  // offers "Kích hoạt lại" while its "Vô hiệu hóa" action is disabled.
  expect(within(userRow()).getByText("Công vụ")).toBeInTheDocument();
  const disabledRow = screen.getByText("Cán bộ đã vô hiệu hóa").closest("tr") as HTMLElement;
  expect(within(disabledRow).getByRole("button", { name: "Kích hoạt lại" })).toBeEnabled();
  expect(within(disabledRow).getByRole("button", { name: "Vô hiệu hóa" })).toBeDisabled();
  fireEvent.click(within(disabledRow).getByRole("button", { name: "Kích hoạt lại" }));
  await waitFor(() => expect(lockCalls).toHaveLength(1));
  expect(lockCalls[0].body).toEqual({ disabled: false, reason: null });
  expect(await screen.findByText('Đã kích hoạt lại tài khoản "canbo2".')).toBeInTheDocument();
  expect(screen.queryByText(/Đã mở khóa tài khoản "canbo2"/)).not.toBeInTheDocument();

  // L02: editing loads the stored category scope instead of "all categories".
  fireEvent.click(within(userRow()).getByRole("button", { name: /Sửa/ }));
  const form = screen.getByRole("region", { name: "Tạo hoặc cập nhật tài khoản" });
  expect(within(form).getByLabelText("Tra cứu Công vụ")).toBeChecked();
  expect(within(form).getByLabelText("Truy cập tất cả danh mục")).not.toBeChecked();
  fireEvent.click(within(form).getByRole("button", { name: "Lưu tài khoản" }));
  await waitFor(() => expect(userPosts).toHaveLength(1));
  expect(userPosts[0]).toMatchObject({ category_ids: ["cat-1"], all_categories: false });

  // L02/L35: lock goes through the dedicated endpoint, never a full user upsert.
  fireEvent.click(within(userRow()).getByRole("button", { name: "Khóa" }));
  await waitFor(() => expect(lockCalls).toHaveLength(2));
  expect(lockCalls[1].url).toContain("/admin/users/u-1/lock");
  expect(lockCalls[1].body).toEqual({ disabled: true, reason: null });
  expect(userPosts).toHaveLength(1);

  // L01: the administrator cannot lock or edit-lock their own account.
  const adminRow = screen.getByText("Quản trị").closest("tr") as HTMLElement;
  expect(within(adminRow).getByRole("button", { name: "Khóa" })).toBeDisabled();
  fireEvent.click(within(adminRow).getByRole("button", { name: /Sửa/ }));
  expect(within(form).getByLabelText(/Khóa tài khoản/)).toBeDisabled();

  // L04/L38: deleted categories are listed and can be restored.
  fireEvent.click(screen.getByRole("button", { name: /Danh mục/ }));
  expect(screen.getByText("Danh mục đã xóa (1)")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Khôi phục danh mục" }));
  await waitFor(() => expect(restoreCalls).toHaveLength(1));
  expect(restoreCalls[0]).toContain("/admin/categories/cat-2/restore");
  // L43/new UX: audit entries show category names instead of UUIDs.
  fireEvent.click(screen.getByRole("button", { name: /Mô hình AI & Kiểm toán/ }));
  fireEvent.click(await screen.findByRole("button", { name: /Nhật ký Kiểm toán/ }));
  expect((await screen.findAllByText(/Công vụ \(CONG_VU\)/)).length).toBeGreaterThan(0);
  confirmSpy.mockRestore();
});


it("carries single-file metadata into a batch and lets the user remove a file", async () => {
  const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
  const fetcher = vi.fn().mockImplementation((url: string) => {
    const reply = (value: unknown) =>
      Promise.resolve(new Response(JSON.stringify(value), { status: 200 }));
    if (url.includes("/admin/categories")) return reply([]);
    if (url.includes("/admin/documents/drafts")) return reply([]);
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="curator-fixture" currentUser={{
    id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
    permissions: [], must_change_password: false,
  }} />);
  const chooser = screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)");

  fireEvent.change(chooser, { target: { files: [
    new File(["one"], "luat.pdf", { type: "application/pdf" }),
  ] } });
  fireEvent.change(screen.getByLabelText("Tiêu đề văn bản"), { target: { value: "Luật đã nhập" } });
  fireEvent.change(chooser, { target: { files: [
    new File(["two"], "nghi-dinh.pdf", { type: "application/pdf" }),
    new File(["three"], "thong-tu.pdf", { type: "application/pdf" }),
  ] } });

  // The old single file is visible as row 1 with the metadata already typed.
  expect(screen.getByRole("group", { name: "Tệp 1: luat.pdf" })).toBeInTheDocument();
  expect(screen.getByLabelText("Tiêu đề tệp 1")).toHaveValue("Luật đã nhập");
  expect(screen.getByRole("group", { name: "Tệp 2: nghi-dinh.pdf" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Tệp 3: thong-tu.pdf" })).toBeInTheDocument();

  fireEvent.click(within(screen.getByRole("group", { name: "Tệp 2: nghi-dinh.pdf" }))
    .getByRole("button", { name: "Bỏ tệp này" }));
  expect(screen.queryByRole("group", { name: "Tệp 2: nghi-dinh.pdf" })).not.toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Tệp 2: thong-tu.pdf" })).toBeInTheDocument();
  confirmSpy.mockRestore();
});


it("shows a single chosen filename and does not ask to start a batch (N-D1)", async () => {
  const confirmSpy = vi.spyOn(window, "confirm");
  const fetcher = vi.fn().mockImplementation((url: string) => {
    const reply = (value: unknown) =>
      Promise.resolve(new Response(JSON.stringify(value), { status: 200 }));
    if (url.includes("/admin/categories")) return reply([]);
    if (url.includes("/admin/documents/drafts")) return reply([]);
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="curator-fixture" currentUser={{
    id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
    permissions: [], must_change_password: false,
  }} />);
  fireEvent.change(screen.getByLabelText("Tiêu đề văn bản"), { target: { value: "Nghị định thử" } });
  fireEvent.change(screen.getByLabelText(/Số hiệu/), { target: { value: "01/2026/NĐ-CP" } });
  const chooser = screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)") as HTMLInputElement;
  fireEvent.change(chooser, { target: { files: [
    new File(["one"], "nghi-dinh-thu.pdf", { type: "application/pdf" }),
  ] } });
  expect(confirmSpy).not.toHaveBeenCalled();
  expect(screen.getByText("Đã chọn tệp: nghi-dinh-thu.pdf")).toBeInTheDocument();
  expect(chooser.files?.[0]?.name).toBe("nghi-dinh-thu.pdf");
  expect(screen.getByLabelText("Tiêu đề văn bản")).toHaveValue("Nghị định thử");
  expect(screen.getByLabelText(/Số hiệu/)).toHaveValue("01/2026/NĐ-CP");

  fireEvent.change(chooser, { target: { files: [
    new File(["two"], "khac.pdf", { type: "application/pdf" }),
  ] } });
  expect(confirmSpy).not.toHaveBeenCalled();
  expect(screen.getByText("Đã chọn tệp: khac.pdf")).toBeInTheDocument();
  expect(screen.queryByText("Đã chọn tệp: nghi-dinh-thu.pdf")).not.toBeInTheDocument();
  expect(screen.getByLabelText("Tiêu đề văn bản")).toHaveValue("Nghị định thử");
  expect(screen.getByLabelText(/Số hiệu/)).toHaveValue("01/2026/NĐ-CP");
  expect(screen.queryByRole("group", { name: /Tệp 1/ })).not.toBeInTheDocument();
  confirmSpy.mockRestore();
});


it("filters and pages the audit log with readable names (N04)", async () => {
  const fetcher = vi.fn().mockImplementation((url: string) => {
    const reply = (value: unknown) =>
      Promise.resolve(new Response(JSON.stringify(value), { status: 200 }));
    if (url.includes("/admin/categories")) return reply([]);
    if (url.includes("/admin/users")) return reply([]);
    if (url.includes("/admin/model-registry")) return reply({ profiles: [], routes: [] });
    if (url.includes("/admin/audit-events")) {
      const params = new URL(url, "http://localhost").searchParams;
      const offset = Number(params.get("offset") ?? "0");
      if (params.get("action") === "authority_rule.updated") {
        return reply({
          chain: { valid: true, checked: 849 },
          total: 1, limit: 100, offset: 0,
          events: [{
            id: "rule-1",
            action: "authority_rule.updated",
            target_type: "legal_authority_rule",
            target_label: "Bộ luật (Quốc hội) (code_national_assembly)",
            username: "admin",
            event_hash: "abc1234567890fff",
            occurred_at: "2026-11-30T10:00:00Z",
            metadata: {
              rule_code: "code_national_assembly",
              authority_tier_label: "Bộ luật (Quốc hội)",
              changes: [{ field: "note", from: "ghi chú gốc", to: "ghi chú mới" }],
            },
          }],
        });
      }
      return reply({
        chain: { valid: true, checked: 849 },
        total: 849, limit: 100, offset,
        events: [{
          id: `ev-${offset}`,
          action: "document.delete",
          target_type: "document",
          target_label: "46/2026/TT-BYT · Bản thử",
          username: "admin",
          event_hash: "def1234567890fff",
          occurred_at: "2026-11-30T09:00:00Z",
          resolved: { "98ac950e-1111-4111-8111-111111111111": "46/2026/TT-BYT · Bản thử" },
          metadata: {
            document_id: "98ac950e-1111-4111-8111-111111111111",
            reason: "Nhập nhầm",
          },
        }],
      });
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="admin-fixture" currentUser={ADMIN} />);
  fireEvent.click(screen.getByRole("button", { name: "Mô hình AI & Kiểm toán" }));
  fireEvent.click(await screen.findByRole("button", { name: /Nhật ký Kiểm toán \(849\)/ }));
  const card = (await screen.findByText(/Xóa mềm văn bản · Văn bản: 46\/2026\/TT-BYT/))
    .closest("div.evidence-card") as HTMLElement;
  expect(card).toHaveTextContent("46/2026/TT-BYT · Bản thử");
  const summary = within(card).getAllByText(/./, { selector: "p" })
    .map((node) => node.textContent ?? "").join(" ");
  expect(summary).toContain("Lý do: Nhập nhầm");
  expect(summary).toContain("Văn bản: 46/2026/TT-BYT · Bản thử");
  expect(summary).not.toContain("98ac950e");
  expect(summary).not.toContain("document_id");
  expect(within(card).getByText("Dữ liệu gốc")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Trang sau" }));
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => String(url).includes("offset=100"))).toBe(true));
  expect(await screen.findByText(/Đang xem 101–101 \/ 849 sự kiện/)).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Lọc theo loại thao tác"), {
    target: { value: "authority_rule.updated" },
  });
  fireEvent.change(screen.getByLabelText("Lọc theo tài khoản"), { target: { value: "admin" } });
  fireEvent.click(screen.getByRole("button", { name: "Áp dụng bộ lọc" }));
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => {
    const text = String(url);
    return text.includes("action=authority_rule.updated") && text.includes("username=admin");
  })).toBe(true));
  expect(await screen.findByText(/Sửa quy tắc thứ bậc văn bản · Quy tắc thứ bậc văn bản:/)).toBeInTheDocument();
  expect(screen.getAllByText(/Bộ luật \(Quốc hội\)/).length).toBeGreaterThan(0);
  expect(screen.getByText(/Ghi chú: ghi chú gốc → ghi chú mới/)).toBeInTheDocument();
  expect(screen.queryByText(/is_active/)).not.toBeInTheDocument();
});


it("clears an action error when the App-controlled tab changes (L37)", async () => {
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("/documents/drafts") && init?.method === "POST") {
      return reply({ code: "DUPLICATE_PDF_HASH", message: "Bản PDF này đã được nhập." }, 409);
    }
    if (url.endsWith("/documents/drafts")) return reply([]);
    if (url.includes("/admin/categories")) return reply([]);
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  const { rerender } = render(
    <AdminPortal
      accessToken="curator-fixture"
      activeTab="documents"
      currentUser={{
        id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
        permissions: [], must_change_password: false,
      }}
      onTabChange={() => undefined}
    />,
  );
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThan(0));
  fireEvent.change(screen.getByLabelText("Tiêu đề văn bản"), { target: { value: "Văn bản" } });
  fireEvent.change(screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)"), {
    target: { files: [new File(["%PDF-"], "trung.pdf", { type: "application/pdf" })] },
  });
  fireEvent.submit(screen.getByRole("button", { name: "Tạo bản nháp" }).closest("form")!);
  await screen.findByText(/Bản PDF này/);

  rerender(
    <AdminPortal
      accessToken="curator-fixture"
      activeTab="users"
      currentUser={{
        id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
        permissions: [], must_change_password: false,
      }}
      onTabChange={() => undefined}
    />,
  );
  await waitFor(() => expect(screen.queryByText(/Bản PDF này/)).not.toBeInTheDocument());
});

// N-D2: after a duplicate-PDF rejection the rejected file must not stay selected,
// otherwise the next single pick is offered as "one file plus this one".
it("forgets the rejected file after a duplicate PDF so the next pick is a normal single choice", async () => {
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("/documents/drafts") && init?.method === "POST") {
      return reply({ code: "DUPLICATE_PDF_HASH", message: "Bản PDF này đã được nhập." }, 409);
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<AdminPortal accessToken="curator-fixture" activeTab="documents" currentUser={{
    id: "curator", username: "curator", display_name: "Biên tập", roles: ["CURATOR"],
    permissions: [], must_change_password: false,
  }} onTabChange={() => undefined} />);
  await waitFor(() => expect(fetcher.mock.calls.length).toBeGreaterThan(0));
  fireEvent.change(screen.getByLabelText("Tiêu đề văn bản"), { target: { value: "Văn bản" } });
  fireEvent.change(screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)"), {
    target: { files: [new File(["%PDF-"], "trung.pdf", { type: "application/pdf" })] },
  });
  fireEvent.submit(screen.getByRole("button", { name: "Tạo bản nháp" }).closest("form")!);
  await screen.findByText(/Bản PDF này/);
  // Selecting two files is what promotes a still-remembered single file into batch row 1.
  // After the rejection nothing may be remembered, so no promotion box may appear.
  fireEvent.change(screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)"), {
    target: { files: [
      new File(["%PDF-2"], "khac-1.pdf", { type: "application/pdf" }),
      new File(["%PDF-3"], "khac-2.pdf", { type: "application/pdf" }),
    ] },
  });
  expect(window.confirm).not.toHaveBeenCalled();
  expect(screen.queryByText(/chế độ một văn bản/)).not.toBeInTheDocument();
  expect(screen.queryByText(/trung\.pdf/)).not.toBeInTheDocument();
});

// N13/N14: the review note and the category ticks belong to one draft, not the queue.
it("keeps the review note and category ticks bound to one draft (N13/N14)", async () => {
  const draft = (id: string, number: string) => ({
    document_version_id: id, document_id: `doc-${id}`, document_number: number,
    title: `Văn bản ${number}`, status: "pending_review", page_count: 1,
    open_review_tasks: 0, sha256: "a".repeat(64), source_review_revision: 1,
    classification_level: "THUONG", classification_rank: 0,
  });
  const fetcher = vi.fn().mockImplementation((url: string) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("/documents/drafts")) {
      return reply([draft("v-a", "127/2026"), draft("v-b", "46/2026")]);
    }
    if (url.includes("/admin/categories")) {
      return reply([{ id: "cat-1", code: "DD", name: "Đất đai – Xây dựng" }]);
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="reviewer-fixture" activeTab="documents" currentUser={{
    id: "reviewer", username: "reviewer", display_name: "Thẩm định", roles: ["REVIEWER"],
    permissions: [], must_change_password: false,
  }} onTabChange={() => undefined} />);
  const notes = await screen.findAllByLabelText("Ghi chú thẩm định nguồn");
  expect(notes).toHaveLength(2);
  fireEvent.change(notes[0], { target: { value: "GHI CHU A" } });
  const categoryGroups = screen.getAllByText("Đất đai – Xây dựng");
  fireEvent.click(categoryGroups[0].closest("label")!.querySelector("input")!);
  // The second draft must start empty: nothing carries over from the first.
  expect((screen.getAllByLabelText("Ghi chú thẩm định nguồn")[1] as HTMLInputElement).value)
    .toBe("");
  const secondTicks = screen.getAllByText("Đất đai – Xây dựng")[1]
    .closest("label")!.querySelector("input") as HTMLInputElement;
  expect(secondTicks.checked).toBe(false);
  expect((screen.getAllByLabelText("Ghi chú thẩm định nguồn")[0] as HTMLInputElement).value)
    .toBe("GHI CHU A");
});

// Lỗi 14: an automatically locked account must show as locked and offer "Mở khóa".
it("shows an automatically locked account as locked and offers to unlock it", async () => {
  const fetcher = vi.fn().mockImplementation((url: string) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("/admin/users")) {
      return reply([{
        id: "user-1", username: "e2e_nocat", display_name: "E2E", roles: ["USER"],
        category_ids: [], review_category_ids: [], must_change_password: false,
        disabled: false, auto_locked: true, locked_until: "2026-12-01T10:00:00Z",
        created_at: "2026-01-01T00:00:00Z",
      }]);
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<AdminPortal accessToken="admin-fixture" activeTab="users" currentUser={ADMIN}
    onTabChange={() => undefined} />);
  expect(await screen.findByText(/Tạm khóa \(sai mật khẩu\)/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Mở khóa" })).toBeInTheDocument();
});

it("offers Nghị quyết doc type, auto-fills metadata on file select, and validates forms in Vietnamese (Bugs 14 & 15)", async () => {
  const fetcher = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const reply = (value: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (url.endsWith("/documents/drafts/inspect-metadata") && init?.method === "POST") {
      return reply({
        title: "Nghị quyết quy định mức thu lệ phí cư trú",
        doc_type: "resolution",
        document_number: "04/2022/NQ-HĐND",
        issuing_body: "Hội đồng nhân dân tỉnh Tuyên Quang",
        publication_date: "2022-07-07",
        source_format: "pdf",
        detected_from: "content",
      });
    }
    return reply([]);
  });
  vi.stubGlobal("fetch", fetcher);

  render(
    <AdminPortal
      accessToken="curator-fixture"
      activeTab="documents"
      currentUser={{
        id: "curator",
        username: "curator",
        display_name: "Biên tập",
        roles: ["CURATOR"],
        permissions: [],
        must_change_password: false,
      }}
      onTabChange={() => undefined}
    />,
  );

  // Nghị quyết option is present in Loại văn bản selector.
  const docTypeSelect = screen.getByLabelText("Loại văn bản") as HTMLSelectElement;
  expect(within(docTypeSelect).getByRole("option", { name: "Nghị quyết" })).toHaveValue("resolution");

  // Submitting empty form shows Vietnamese error rather than native English popup.
  fireEvent.submit(screen.getByRole("button", { name: "Tạo bản nháp" }).closest("form")!);
  expect(await screen.findByText("Vui lòng nhập tiêu đề văn bản.")).toBeInTheDocument();

  // Picking a file auto-fills metadata from inspect-metadata response.
  const chooser = screen.getByLabelText("Tệp văn bản gốc (PDF, Word, TXT)");
  fireEvent.change(chooser, {
    target: { files: [new File(["%PDF-1.4"], "04-2022-NQ-HDND.pdf", { type: "application/pdf" })] },
  });

  await waitFor(() => {
    expect(screen.getByLabelText("Tiêu đề văn bản")).toHaveValue(
      "Nghị quyết quy định mức thu lệ phí cư trú",
    );
  });
  expect(docTypeSelect).toHaveValue("resolution");
  expect(screen.getByLabelText(/Số hiệu/)).toHaveValue("04/2022/NQ-HĐND");
  expect(screen.getByLabelText(/Cơ quan ban hành/)).toHaveValue(
    "Hội đồng nhân dân tỉnh Tuyên Quang",
  );
  expect(screen.getByLabelText(/Ngày ban hành/)).toHaveValue("2022-07-07");
});
