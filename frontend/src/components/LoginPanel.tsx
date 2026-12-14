import { useLayoutEffect, useRef, useState } from "react";
import { KeyRound, LogIn } from "lucide-react";
import { changePassword, loginWithPassword } from "../api/client";
import type { LoginResponse, UserInfo } from "../types";
import { loginFailureMessage } from "./loginMessages";

interface LoginPanelProps {
  onAuthenticated: (session: { accessToken: string; user: UserInfo }) => void;
  onCancel?: () => void;
  // L33: while the forced password change is open the header must not look logged out.
  onPendingPasswordChange?: (username?: string) => void;
}

export function LoginPanel({
  onAuthenticated,
  onCancel,
  onPendingPasswordChange,
}: LoginPanelProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [pendingSession, setPendingSession] = useState<LoginResponse>();
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const dialog = useRef<HTMLElement>(null);

  useLayoutEffect(() => {
    const opener = document.activeElement;
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);

  useLayoutEffect(() => {
    dialog.current?.querySelector("input")?.focus();
  }, [pendingSession]);

  function handleDialogKey(event: React.KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape" && !busy && !pendingSession && onCancel) {
      event.preventDefault();
      onCancel();
      return;
    }
    if (event.key !== "Tab") return;
    const fields = event.currentTarget.querySelectorAll<HTMLElement>(
      "input:not(:disabled), button:not(:disabled)",
    );
    const first = fields[0];
    const last = fields[fields.length - 1];
    if (event.target === (event.shiftKey ? first : last)) {
      event.preventDefault();
      (event.shiftKey ? last : first)?.focus();
    }
  }

  async function submitLogin(event: React.FormEvent) {
    event.preventDefault();
    if (!username.trim() || !password) return;
    setBusy(true);
    setError(undefined);
    try {
      const response = await loginWithPassword(
        username.trim(),
        password,
        "web",
      );
      if (response.user.must_change_password) {
        setPendingSession(response);
        onPendingPasswordChange?.(response.user.username);
      } else {
        onAuthenticated({ accessToken: response.access_token, user: response.user });
      }
    } catch (caught) {
      setError(loginFailureMessage(caught));
    } finally {
      setBusy(false);
    }
  }

  async function submitPasswordChange(event: React.FormEvent) {
    event.preventDefault();
    if (!pendingSession) return;
    if (newPassword !== confirmPassword) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await changePassword(pendingSession.access_token, password, newPassword);
      onPendingPasswordChange?.(undefined);
      onAuthenticated({
        accessToken: pendingSession.access_token,
        user: { ...pendingSession.user, must_change_password: false },
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không thể đổi mật khẩu.");
    } finally {
      setBusy(false);
    }
  }

  if (pendingSession) {
    return (
      <section
        ref={dialog}
        onKeyDown={handleDialogKey}
        aria-label="Đổi mật khẩu lần đầu"
        aria-modal="true"
        className="login-dialog"
        role="dialog"
      >
        <h2>Đổi mật khẩu bắt buộc</h2>
        <p>
          Tài khoản <strong>{pendingSession.user.username}</strong> cần đổi mật khẩu (tối thiểu 12 ký
          tự) trước khi tra cứu hoặc quản trị.
        </p>
        <form onSubmit={submitPasswordChange} className="form-stack">
          <label className="field-label">
            Mật khẩu mới
            <input
              aria-label="Mật khẩu mới"
              autoComplete="new-password"
              onChange={(event) => setNewPassword(event.target.value)}
              required
              type="password"
              value={newPassword}
            />
          </label>
          <label className="field-label">
            Nhập lại mật khẩu mới
            <input
              aria-label="Nhập lại mật khẩu mới"
              autoComplete="new-password"
              onChange={(event) => setConfirmPassword(event.target.value)}
              required
              type="password"
              value={confirmPassword}
            />
          </label>
          <div className="form-actions">
            <button className="primary-button" disabled={busy} type="submit">
              <KeyRound aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              {busy ? "Đang cập nhật…" : "Lưu mật khẩu & tiếp tục"}
            </button>
          </div>
          {error && (
            <p className="status-pill status-danger" role="alert">
              {error}
            </p>
          )}
        </form>
      </section>
    );
  }

  return (
    <section
      ref={dialog}
      onKeyDown={handleDialogKey}
      aria-label="Đăng nhập hệ thống"
      aria-modal="true"
      className="login-dialog"
      role="dialog"
    >
      <h2>Đăng nhập Hệ thống tra cứu, tổng hợp và phân tích</h2>
      <p className="login-subtitle">
        Nền tảng tổng hợp dữ liệu, đối chiếu quy định, rà soát mâu thuẫn và kiểm chứng tính thống nhất của văn bản
      </p>
      <form onSubmit={submitLogin} className="form-stack">
        <label className="field-label">
          Tên đăng nhập
          <input
            aria-label="Tên đăng nhập"
            autoComplete="username"
            onChange={(event) => setUsername(event.target.value)}
            required
            type="text"
            value={username}
          />
        </label>
        <label className="field-label">
          Mật khẩu
          <input
            aria-label="Mật khẩu"
            autoComplete="current-password"
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />
        </label>
        <div className="form-actions">
          {onCancel && (
            <button className="secondary-button" disabled={busy} onClick={onCancel} type="button">
              Đóng
            </button>
          )}
          <button
            className="primary-button"
            disabled={busy || !username.trim() || !password}
            type="submit"
          >
            <LogIn aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            {busy ? "Đang xác thực…" : "Đăng nhập"}
          </button>
        </div>
        {error && (
          <p className="status-pill status-danger" role="alert">
            {error}
          </p>
        )}
      </form>
    </section>
  );
}
