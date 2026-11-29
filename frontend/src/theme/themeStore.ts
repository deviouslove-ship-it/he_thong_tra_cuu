import { useCallback, useEffect, useState } from "react";

export type AppTheme = "civic" | "archival";

export const THEME_STORAGE_KEY = "evidence_rag_theme";
export const SIDEBAR_STORAGE_KEY = "evidence_rag_sidebar_collapsed";

export const THEME_OPTIONS: ReadonlyArray<{
  id: AppTheme;
  label: string;
  description: string;
  swatches: readonly [string, string, string];
}> = [
  {
    id: "civic",
    label: "Xanh Công Vụ",
    description: "Trang trọng, tương phản cao",
    swatches: ["#0f2744", "#1d4ed8", "#f4f6f9"],
  },
  {
    id: "archival",
    label: "Xanh Ngọc & Giấy Ngà",
    description: "Dịu mắt khi đọc văn bản dài",
    swatches: ["#12352c", "#0f766e", "#f6f5f0"],
  },
];

function isValidTheme(value: string | null): value is AppTheme {
  return value === "civic" || value === "archival";
}

export function readStoredTheme(): AppTheme {
  if (typeof window === "undefined") return "civic";
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isValidTheme(stored) ? stored : "civic";
  } catch {
    return "civic";
  }
}

export function applyTheme(theme: AppTheme): void {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage failures in restricted browser modes.
    }
  }
}

export function initTheme(): AppTheme {
  const initial = readStoredTheme();
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", initial);
  }
  return initial;
}

export function useAppTheme(): [AppTheme, (next: AppTheme) => void] {
  const [theme, setThemeState] = useState<AppTheme>(readStoredTheme);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.setAttribute("data-theme", theme);
    }
  }, [theme]);

  const setTheme = useCallback((next: AppTheme) => {
    setThemeState(next);
    applyTheme(next);
  }, []);

  return [theme, setTheme];
}

export function readSidebarCollapsed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function writeSidebarCollapsed(collapsed: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? "1" : "0");
  } catch {
    // Ignore storage failures in restricted browser modes.
  }
}
