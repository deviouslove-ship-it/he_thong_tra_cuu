import { afterEach, expect, it } from "vitest";

import {
  THEME_STORAGE_KEY,
  applyTheme,
  initTheme,
  readStoredTheme,
} from "./themeStore";

afterEach(() => {
  window.localStorage.removeItem(THEME_STORAGE_KEY);
  document.documentElement.removeAttribute("data-theme");
});

it("defaults to civic theme when storage is empty or invalid", () => {
  expect(readStoredTheme()).toBe("civic");
  window.localStorage.setItem(THEME_STORAGE_KEY, "unknown-theme");
  expect(readStoredTheme()).toBe("civic");
});

it("persists archival theme and synchronizes document data-theme attribute", () => {
  applyTheme("archival");
  expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("archival");
  expect(document.documentElement.getAttribute("data-theme")).toBe("archival");
  expect(readStoredTheme()).toBe("archival");

  document.documentElement.removeAttribute("data-theme");
  expect(initTheme()).toBe("archival");
  expect(document.documentElement.getAttribute("data-theme")).toBe("archival");
});
