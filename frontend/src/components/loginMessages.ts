import { ApiRequestError } from "../api/client";

/** L36: say how long a credential lockout still lasts (minutes when it is long). */
export function formatWaitDuration(totalSeconds: number): string {
  const seconds = Math.max(1, Math.ceil(totalSeconds));
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  if (minutes <= 0) return `${seconds} giây`;
  if (rest === 0) return `${minutes} phút`;
  return `${minutes} phút ${rest} giây`;
}

export function loginFailureMessage(caught: unknown): string {
  if (caught instanceof ApiRequestError && caught.code === "ACCOUNT_LOCKED") {
    const retry = Number(caught.details?.retry_after_seconds);
    if (Number.isFinite(retry) && retry > 0) {
      return "Tài khoản tạm khóa do đăng nhập sai nhiều lần. "
        + `Vui lòng thử lại sau ${formatWaitDuration(retry)}.`;
    }
  }
  return caught instanceof Error ? caught.message : "Không thể đăng nhập.";
}
