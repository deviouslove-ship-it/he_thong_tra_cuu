import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import App from "./App";

afterEach(() => {
  window.location.hash = "";
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("closes the mobile drawer without changing desktop collapse state", () => {
  vi.stubGlobal("fetch", vi.fn().mockImplementation(() => Promise.resolve(jsonResponse({}))));
  render(<App />);
  const trigger = screen.getByRole("button", { name: "Mở menu điều hướng" });
  fireEvent.click(trigger);
  expect(within(screen.getByRole("complementary", { name: "Điều hướng chính" })).getByText("Hệ thống tra cứu")).toBeVisible();
  expect(trigger).toHaveAttribute("aria-expanded", "true");
  fireEvent.click(screen.getByRole("button", { name: "Đóng menu điều hướng" }));
  expect(trigger).toHaveAttribute("aria-expanded", "false");
  expect(trigger).toHaveFocus();
  expect(screen.getByRole("button", { name: "Thu gọn thanh điều hướng" })).toBeInTheDocument();
  fireEvent.click(trigger);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(trigger).toHaveAttribute("aria-expanded", "false");
});

const RESTORED_USER = {
  id: "00000000-0000-0000-0000-000000000002",
  username: "chuyenvien",
  display_name: "Chuyên viên",
  roles: ["USER"],
  permissions: ["rag.query"],
  must_change_password: false,
  clearance_rank: 0,
  clearance_level: "THUONG",
};

function jsonResponse(value: unknown, status = 200): Response {
  return new Response(JSON.stringify(value), { status });
}

it("keeps keyboard focus inside login and restores the opener on Escape", async () => {
  vi.stubGlobal("fetch", vi.fn().mockImplementation(() => Promise.resolve(jsonResponse({}))));
  render(<App />);
  const opener = screen.getByRole("button", { name: "Đăng nhập" });
  opener.focus();
  fireEvent.click(opener);
  const dialog = await screen.findByRole("dialog", { name: "Đăng nhập hệ thống" });
  const first = within(dialog).getByLabelText("Tên đăng nhập");
  const last = within(dialog).getByRole("button", { name: "Đóng" });
  expect(first).toHaveFocus();
  fireEvent.keyDown(first, { key: "Tab", shiftKey: true });
  expect(last).toHaveFocus();
  fireEvent.keyDown(last, { key: "Tab" });
  expect(first).toHaveFocus();
  fireEvent.keyDown(first, { key: "Escape" });
  expect(dialog).not.toBeInTheDocument();
  expect(opener).toHaveFocus();
});

it("hides the operating mode badge even when the backend responds", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ effective_mode: "LOCAL" }), { status: 200 }),
    ),
  );
  render(<App />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(screen.queryByText("Chế độ Local")).not.toBeInTheDocument();
  expect(screen.queryByText("Chế độ API")).not.toBeInTheDocument();
});

it("does not show any mode badge when the backend is unavailable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("network unavailable")));
  render(<App />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(screen.queryByText("Chưa xác nhận chế độ")).not.toBeInTheDocument();
  expect(screen.queryByText(/offline/)).not.toBeInTheDocument();
});

it("keeps the page and login titles concise and retains the versioned footer", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ effective_mode: "LOCAL" }), { status: 200 }),
    ),
  );
  render(<App />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());

  const header = screen.getAllByRole("banner")[0];
  expect(within(header).getByRole("heading", { name: "Hỏi đáp có căn cứ" })).toBeInTheDocument();
  expect(screen.getAllByText("Hỏi đáp có căn cứ")).toHaveLength(1);
  expect(within(header).queryByText(/Nền tảng tổng hợp dữ liệu/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Văn bản nào mới nhất|Những báo cáo nào/ })).not.toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Câu hỏi tra cứu" })).toHaveAttribute(
    "placeholder", "Nhập câu hỏi, số hiệu hoặc từ khóa…",
  );

  const footer = screen.getByRole("contentinfo");
  expect(footer).toHaveTextContent("© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.");
  expect(footer).toHaveTextContent("Phiên bản 1.8.5 (14/12/2026)");

  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
  const loginDialog = await screen.findByRole("dialog", { name: "Đăng nhập hệ thống" });
  expect(within(loginDialog).getByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
  expect(within(loginDialog).queryByText(/Nền tảng tổng hợp dữ liệu/)).not.toBeInTheDocument();
});

it("keeps Admin Portal hidden for a pure USER and exposes it for SYS_ADMIN", async () => {
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(
        new Response(JSON.stringify({ effective_mode: "LOCAL" }), { status: 200 }),
      );
    }
    if (url.endsWith("/api/v1/auth/login")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            access_token: "tok_admin",
            token_type: "bearer",
            expires_at: "2026-10-23T00:00:00Z",
            user: {
              id: "00000000-0000-0000-0000-000000000001",
              username: "sysadmin",
              display_name: "Quản trị viên",
              roles: ["SYS_ADMIN", "USER"],
              permissions: ["admin.config", "rag.query"],
              must_change_password: false,
            },
          }),
          { status: 200 },
        ),
      );
    }
    if (url.endsWith("/api/v1/categories") || url.includes("/api/v1/admin/categories")) {
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
    }
    if (url.endsWith("/api/v1/admin/users")) {
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
    }
    if (url.endsWith("/api/v1/admin/model-registry")) {
      return Promise.resolve(
        new Response(JSON.stringify({ profiles: [], routes: [] }), { status: 200 }),
      );
    }
    if (url.endsWith("/api/v1/admin/audit-events")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({ chain: { valid: true, checked: 1 }, events: [] }),
          { status: 200 },
        ),
      );
    }
    return Promise.resolve(new Response("{}", { status: 200 }));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
  fireEvent.change(screen.getByLabelText("Tên đăng nhập"), { target: { value: "sysadmin" } });
  fireEvent.change(screen.getByLabelText("Mật khẩu"), { target: { value: "AdminPassword!2026" } });
  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));

  const adminNav = await screen.findByRole("navigation", { name: "Cổng quản trị" });
  fireEvent.click(within(adminNav).getByRole("button", { name: "Danh mục" }));
  await waitFor(() =>
    expect(screen.getByRole("region", { name: "Tạo danh mục" })).toBeInTheDocument(),
  );

  // Clearance badge lives inside account dropdown with label "Cấp độ mật"
  expect(screen.queryByText(/Cấp độ mật:/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Quản trị viên/ }));
  const menu = await screen.findByRole("menu", { name: "Menu tài khoản" });
  expect(within(menu).getByText("Cấp độ mật: Thường")).toBeInTheDocument();
  fireEvent.click(within(menu).getByRole("menuitemradio", { name: "Xanh Ngọc & Giấy Ngà" }));
  expect(document.documentElement.getAttribute("data-theme")).toBe("archival");
  fireEvent.click(within(menu).getByRole("menuitemradio", { name: "Xanh Công Vụ" }));
  expect(document.documentElement.getAttribute("data-theme")).toBe("civic");
});

it("restores the session from sessionStorage after a reload (L19)", async () => {
  window.sessionStorage.setItem("evidence_access_token", "stored-token");
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    if (url.endsWith("/api/v1/auth/me")) return Promise.resolve(jsonResponse(RESTORED_USER));
    if (url.includes("/api/v1/categories")) return Promise.resolve(jsonResponse([]));
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);

  expect(
    await screen.findByRole("button", { name: /Chuyên viên/ }),
  ).toBeInTheDocument();
  expect(
    fetcher.mock.calls.some(([url]) => String(url).endsWith("/api/v1/auth/me")),
  ).toBe(true);
  expect(screen.queryByRole("button", { name: "Đăng nhập" })).not.toBeInTheDocument();
});

it("does not restore a session that still requires a password change (L19)", async () => {
  window.sessionStorage.setItem("evidence_access_token", "stored-token");
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    if (url.endsWith("/api/v1/auth/me")) {
      return Promise.resolve(
        jsonResponse({ ...RESTORED_USER, must_change_password: true }),
      );
    }
    if (url.includes("/api/v1/categories")) return Promise.resolve(jsonResponse([]));
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);

  expect(
    await screen.findByRole("dialog", { name: "Đăng nhập hệ thống" }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Chuyên viên/ })).not.toBeInTheDocument();
  expect(
    screen.getByText(/Phiên đăng nhập cần đổi mật khẩu/),
  ).toBeInTheDocument();
  expect(window.sessionStorage.getItem("evidence_access_token")).toBeNull();
});

it("clears the screen and returns to login on a global 401 (L18)", async () => {
  window.sessionStorage.setItem("evidence_access_token", "stored-token");
  let unauthorized = false;
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    if (url.endsWith("/api/v1/auth/me")) return Promise.resolve(jsonResponse(RESTORED_USER));
    if (url.includes("/api/v1/categories")) {
      return unauthorized
        ? Promise.resolve(jsonResponse({ code: "AUTH_REQUIRED", message: "Hết phiên." }, 401))
        : Promise.resolve(jsonResponse([]));
    }
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);
  await screen.findByRole("button", { name: /Chuyên viên/ });

  unauthorized = true;
  fireEvent.click(screen.getByRole("button", { name: /Tìm kiếm văn bản/ }));

  expect(
    await screen.findByRole("dialog", { name: "Đăng nhập hệ thống" }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Chuyên viên/ })).not.toBeInTheDocument();
  expect(
    screen.getByText(/Phiên đăng nhập đã hết hiệu lực/),
  ).toBeInTheDocument();
  expect(window.sessionStorage.getItem("evidence_access_token")).toBeNull();
});

it("header shows the forced password change state instead of a login button (L33)", async () => {
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    if (url.endsWith("/api/v1/auth/login")) {
      return Promise.resolve(
        jsonResponse({
          access_token: "tok_pending",
          token_type: "bearer",
          expires_at: "2026-12-01T00:00:00Z",
          user: {
            ...RESTORED_USER,
            username: "nhanvienmoi",
            display_name: "Nhân viên mới",
            must_change_password: true,
          },
        }),
      );
    }
    if (url.includes("/api/v1/categories")) return Promise.resolve(jsonResponse([]));
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
  fireEvent.change(screen.getByLabelText("Tên đăng nhập"), {
    target: { value: "nhanvienmoi" },
  });
  fireEvent.change(screen.getByLabelText("Mật khẩu"), {
    target: { value: "Password!2026" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));

  expect(
    await screen.findByRole("dialog", { name: "Đổi mật khẩu lần đầu" }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Đăng nhập" })).not.toBeInTheDocument();
  expect(screen.getByText(/Đang đổi mật khẩu bắt buộc/)).toBeInTheDocument();
});

it("theme controls carry a readable text label (L34)", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/api/v1/system/mode")) {
        return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
      }
      return Promise.resolve(jsonResponse({}));
    }),
  );
  render(<App />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(screen.getByText("Công vụ")).toBeInTheDocument();
  expect(screen.getByText("Xanh ngọc")).toBeInTheDocument();
});


it("restores the last screen after F5 instead of always Hỏi đáp", async () => {
  window.sessionStorage.setItem("evidence_access_token", "stored-token");
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    if (url.endsWith("/api/v1/auth/me")) return Promise.resolve(jsonResponse(RESTORED_USER));
    if (url.includes("/api/v1/categories")) return Promise.resolve(jsonResponse([]));
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  const first = render(<App />);
  await screen.findByRole("button", { name: /Chuyên viên/ });
  fireEvent.click(screen.getByRole("button", { name: "Tìm kiếm văn bản" }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Tìm kiếm văn bản" })).toHaveAttribute(
      "aria-current",
      "page",
    ),
  );
  first.unmount();

  render(<App />);
  await screen.findByRole("button", { name: /Chuyên viên/ });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Tìm kiếm văn bản" })).toHaveAttribute(
      "aria-current",
      "page",
    ),
  );
});

it("hides the tra-cứu menu before login", async () => {
  const fetcher = vi.fn().mockImplementation((url: string) => {
    if (url.endsWith("/api/v1/system/mode")) {
      return Promise.resolve(jsonResponse({ effective_mode: "LOCAL" }));
    }
    return Promise.resolve(jsonResponse({}));
  });
  vi.stubGlobal("fetch", fetcher);

  render(<App />);

  await screen.findByRole("button", { name: "Đăng nhập" });
  expect(
    screen.queryByRole("navigation", { name: "Khu vực tra cứu" }),
  ).not.toBeInTheDocument();
});
