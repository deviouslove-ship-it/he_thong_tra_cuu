import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { ApiRequestError } from "../api/client";
import { LoginPanel } from "./LoginPanel";
import { formatWaitDuration, loginFailureMessage } from "./loginMessages";

it("formats a lockout of about 15 minutes in minutes and seconds (L36)", () => {
  expect(formatWaitDuration(899)).toBe("14 phút 59 giây");
  expect(formatWaitDuration(900)).toBe("15 phút");
  expect(formatWaitDuration(12)).toBe("12 giây");
  const message = loginFailureMessage(new ApiRequestError(
    "Tài khoản tạm khóa do đăng nhập sai nhiều lần. Vui lòng thử lại sau.",
    429,
    "ACCOUNT_LOCKED",
    undefined,
    { retry_after_seconds: 899 },
  ));
  expect(message).toBe(
    "Tài khoản tạm khóa do đăng nhập sai nhiều lần. Vui lòng thử lại sau 14 phút 59 giây.",
  );
  expect(message).not.toContain("Vui lòng thử lại sau.");
});

it("shows the lockout wait on the login form", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    code: "ACCOUNT_LOCKED",
    message: "Tài khoản tạm khóa do đăng nhập sai nhiều lần. Vui lòng thử lại sau.",
    details: { retry_after_seconds: 899 },
  }), { status: 429 })));
  render(<LoginPanel onAuthenticated={() => undefined} />);
  fireEvent.change(screen.getByLabelText("Tên đăng nhập"), { target: { value: "e2e_nocat" } });
  fireEvent.change(screen.getByLabelText("Mật khẩu"), { target: { value: "sai-mat-khau" } });
  fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("14 phút 59 giây");
  vi.unstubAllGlobals();
});
