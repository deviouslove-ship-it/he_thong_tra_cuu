import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import App from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
  window.sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  window.location.hash = "";
});

it("opens the document search view from the user portal navigation", async () => {
  window.sessionStorage.setItem("evidence_access_token", "stored-token");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((url: string) => {
      if (String(url).endsWith("/api/v1/system/mode")) {
        return Promise.resolve(
          new Response(JSON.stringify({ effective_mode: "LOCAL" }), { status: 200 }),
        );
      }
      if (String(url).endsWith("/api/v1/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "00000000-0000-0000-0000-000000000002",
              username: "chuyenvien",
              display_name: "Chuyên viên",
              roles: ["USER"],
              permissions: ["rag.query"],
              must_change_password: false,
              clearance_rank: 0,
              clearance_level: "THUONG",
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    }),
  );
  render(<App />);
  await screen.findByRole("button", { name: /Chuyên viên/ });

  fireEvent.click(await screen.findByRole("button", { name: "Tìm kiếm văn bản" }));

  expect(screen.getByRole("heading", { name: "Tìm kiếm văn bản" })).toBeInTheDocument();
  expect(
    screen.queryByText("Đăng nhập để tìm kiếm trong văn bản đã duyệt."),
  ).not.toBeInTheDocument();
});
