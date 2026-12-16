import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  Building2,
  ChevronDown,
  ChevronRight,
  Files,
  Clock3,
  Cpu,
  FileCheck2,
  FileSpreadsheet,
  FolderKanban,
  GitCompareArrows,
  KeyRound,
  Landmark,
  Leaf,
  LogIn,
  LogOut,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Search,
  Tags,
  Users,
  X,
} from "lucide-react";

import {
  ApiRequestError,
  changePassword,
  getCurrentUser,
  getSystemMode,
  logoutSession,
  registerUnauthorizedHandler,
} from "./api/client";
import { ClassificationBadge } from "./components/ClassificationBadge";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { LoginPanel } from "./components/LoginPanel";
import { formatRoleList } from "./components/roleLabels";
import { installVietnameseValidation } from "./components/viValidation";
import { AdminPortal, type AdminTab } from "./pages/AdminPortal";
import { ConflictReviewPage } from "./pages/ConflictReviewPage";
import { DocumentComparePage } from "./pages/DocumentComparePage";
import { EvidenceChat } from "./pages/EvidenceChat";
import { ReportSynthesisPage } from "./pages/ReportSynthesisPage";
import { SearchPage } from "./pages/SearchPage";
import {
  THEME_OPTIONS,
  readSidebarCollapsed,
  useAppTheme,
  writeSidebarCollapsed,
} from "./theme/themeStore";
import type { ComparePreset, UserInfo } from "./types";

const ADMIN_ROLES = new Set(["CURATOR", "REVIEWER", "SYS_ADMIN", "AUDITOR"]);

// L19: the access token survives a page reload; the session is re-validated with
// /auth/me before any protected screen renders.
const SESSION_TOKEN_KEY = "evidence_access_token";
const THEME_TEXT: Record<string, string> = { civic: "Công vụ", archival: "Xanh ngọc" };

function clearUrlSearchParams(): void {
  if (typeof window === "undefined") return;
  try {
    if (window.location.search) {
      window.history.replaceState(null, "", window.location.pathname + window.location.hash);
    }
  } catch {
    // Ignore history API restrictions.
  }
}

function readStoredToken(): string | undefined {
  try {
    return window.sessionStorage.getItem(SESSION_TOKEN_KEY) ?? undefined;
  } catch {
    return undefined;
  }
}

function writeStoredToken(token: string): void {
  try {
    window.sessionStorage.setItem(SESSION_TOKEN_KEY, token);
  } catch {
    // Storage disabled: the session still works for this tab only.
  }
}

function clearStoredToken(): void {
  try {
    window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
  } catch {
    // Storage disabled: nothing was stored.
  }
}

const USER_VIEW_TITLES: Record<"chat" | "search" | "compare" | "conflicts" | "report", string> = {
  chat: "Hỏi đáp có căn cứ",
  search: "Tìm kiếm văn bản",
  compare: "So sánh văn bản",
  conflicts: "Rà soát mâu thuẫn",
  report: "Tổng hợp & Báo cáo",
};

const ADMIN_TAB_TITLES: Record<AdminTab, string> = {
  manage_documents: "Quản lý văn bản",
  documents: "Tài liệu & Duyệt nguồn",
  effectivity: "Hiệu lực văn bản",
  conflicts: "Thẩm định mâu thuẫn",
  concepts: "Từ điển khái niệm",
  authority_rules: "Thứ bậc văn bản",
  categories: "Danh mục",
  users: "Tài khoản & Phân quyền",
  ai_audit: "Mô hình AI & Kiểm toán",
};

function defaultAdminTabForUser(user: UserInfo): AdminTab {
  if (user.roles.includes("CURATOR") || user.roles.includes("REVIEWER")) return "documents";
  if (user.roles.includes("SYS_ADMIN")) return "categories";
  return "ai_audit";
}

const USER_VIEWS = ["chat", "search", "compare", "conflicts", "report"] as const;
type UserView = (typeof USER_VIEWS)[number];
// F5: remember the last screen so a reload does not always return to Hỏi đáp.
const LAST_VIEW_KEY = "evidence_last_view";

function readStoredView(): {
  surface?: "user" | "admin";
  userView?: UserView;
  adminTab?: AdminTab;
} {
  try {
    const raw = window.sessionStorage.getItem(LAST_VIEW_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    return {
      surface:
        parsed.surface === "user" || parsed.surface === "admin"
          ? parsed.surface
          : undefined,
      userView:
        typeof parsed.userView === "string" &&
        (USER_VIEWS as readonly string[]).includes(parsed.userView)
          ? (parsed.userView as UserView)
          : undefined,
      adminTab:
        typeof parsed.adminTab === "string" &&
        Object.prototype.hasOwnProperty.call(ADMIN_TAB_TITLES, parsed.adminTab)
          ? (parsed.adminTab as AdminTab)
          : undefined,
    };
  } catch {
    return {};
  }
}

function writeStoredView(value: {
  surface: "user" | "admin";
  userView: UserView;
  adminTab: AdminTab;
}): void {
  try {
    window.sessionStorage.setItem(LAST_VIEW_KEY, JSON.stringify(value));
  } catch {
    // Storage disabled: only F5 persistence is lost.
  }
}

function clearStoredView(): void {
  try {
    window.sessionStorage.removeItem(LAST_VIEW_KEY);
  } catch {
    // Storage disabled.
  }
}

function userInitials(displayName: string, username: string): string {
  const parts = displayName.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0] ?? ""}${parts[parts.length - 1][0] ?? ""}`.toUpperCase();
  }
  return (displayName.trim().slice(0, 2) || username.slice(0, 2) || "ND").toUpperCase();
}

/** A shared search link (?q=…) opens the search page; everything else starts in Hỏi đáp. */
function initialUserView(): "chat" | "search" {
  if (typeof window === "undefined") return "chat";
  try {
    return new URLSearchParams(window.location.search).get("q") ? "search" : "chat";
  } catch {
    return "chat";
  }
}

export default function App() {
  const [theme, setTheme] = useAppTheme();
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(readSidebarCollapsed);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const menuTriggerRef = useRef<HTMLButtonElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const content = contentRef.current;
    const trigger = menuTriggerRef.current;
    const desktop = window.matchMedia?.("(min-width: 981px)");
    const onResize = () => {
      if (desktop?.matches) setMobileNavOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    if (content) content.inert = true;
    sidebarRef.current?.querySelector<HTMLButtonElement>(".sidebar-item.active, .sidebar-collapse-btn")?.focus();
    document.addEventListener("keydown", onKey);
    desktop?.addEventListener?.("change", onResize);
    return () => {
      document.removeEventListener("keydown", onKey);
      desktop?.removeEventListener?.("change", onResize);
      if (content) content.inert = false;
      if (!desktop?.matches) trigger?.focus({ preventScroll: true });
    };
  }, [mobileNavOpen]);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement | null>(null);

  const [session, setSession] = useState<{ accessToken: string; user: UserInfo }>();
  const [sessionEpoch, setSessionEpoch] = useState(0);
  const [pendingAuthUser, setPendingAuthUser] = useState<string>();
  const [authNotice, setAuthNotice] = useState<string>();
  const [showLogin, setShowLogin] = useState(false);
  const [showChangePassword, setShowChangePassword] = useState(false);
  const [cpCurrent, setCpCurrent] = useState("");
  const [cpNew, setCpNew] = useState("");
  const [cpConfirm, setCpConfirm] = useState("");
  const [cpMessage, setCpMessage] = useState<string>();
  const [cpError, setCpError] = useState<string>();
  const [surface, setSurface] = useState<"user" | "admin">("user");
  const [userView, setUserView] = useState<UserView>(initialUserView);
  const [adminTab, setAdminTab] = useState<AdminTab>("categories");
  const [searchQuery, setSearchQuery] = useState<string>();
  const [comparePreset, setComparePreset] = useState<ComparePreset>();

  useEffect(() => installVietnameseValidation(), []);

  const clearSessionState = useCallback(() => {
    clearStoredToken();
    setSession(undefined);
    setShowLogin(false);
    setShowChangePassword(false);
    clearStoredView();
    // A shared link may seed the first search. Never carry its query or filters
    // across logout or revocation into another account in the same tab.
    clearUrlSearchParams();
    setCpCurrent("");
    setCpNew("");
    setCpConfirm("");
    setCpMessage(undefined);
    setCpError(undefined);
    setSurface("user");
    setUserView("chat");
    setSearchQuery(undefined);
    setComparePreset(undefined);
    setPendingAuthUser(undefined);
    setUserMenuOpen(false);
    setMobileNavOpen(false);
    // Bumping the epoch unmounts every screen so revoked data cannot stay on screen.
    setSessionEpoch((current) => current + 1);
  }, []);

  const loggingOutRef = useRef(false);
  const isLoggingOut = useCallback(() => loggingOutRef.current, []);

  const handleUnauthorized = useCallback((code?: string) => {
    if (loggingOutRef.current) return;
    clearSessionState();
    setAuthNotice(
      code === "PASSWORD_CHANGE_REQUIRED"
        ? "Phiên đăng nhập cần đổi mật khẩu trước khi tiếp tục sử dụng."
        : "Phiên đăng nhập đã hết hiệu lực hoặc quyền truy cập đã thay đổi. Vui lòng đăng nhập lại.",
    );
    setShowLogin(true);
  }, [clearSessionState]);

  const onAuthenticated = useCallback(
    (next: { accessToken: string; user: UserInfo }) => {
      writeStoredToken(next.accessToken);
      setSession(next);
      setSessionEpoch((current) => current + 1);
      setAuthNotice(undefined);
      setPendingAuthUser(undefined);
      setShowLogin(false);
      setUserMenuOpen(false);
      setSearchQuery(undefined);
      setComparePreset(undefined);
      const hasAdmin = next.user.roles.some((role) => ADMIN_ROLES.has(role));
      const hasUser = next.user.roles.includes("USER");
      const defaultSurface = !hasUser && hasAdmin ? "admin" : "user";
      const stored = readStoredView();
      const nextSurface =
        stored.surface === "admin" && hasAdmin
          ? "admin"
          : stored.surface === "user" && hasUser
            ? "user"
            : defaultSurface;
      setSurface(nextSurface);
      setUserView(hasUser ? stored.userView ?? initialUserView() : initialUserView());
      setAdminTab(
        hasAdmin && stored.adminTab
          ? stored.adminTab
          : defaultAdminTabForUser(next.user),
      );
    },
    [],
  );

  useEffect(() => {
    registerUnauthorizedHandler(handleUnauthorized);
    return () => registerUnauthorizedHandler(undefined);
  }, [handleUnauthorized]);

  useEffect(() => {
    // F5: persist the current screen while a session exists (sessionStorage = this tab).
    if (!session) return;
    writeStoredView({ surface, userView, adminTab });
  }, [session, surface, userView, adminTab]);

  useEffect(() => {
    // L19: restore the session after F5 instead of forcing a new login.
    const token = readStoredToken();
    if (!token) return undefined;
    let cancelled = false;
    void (async () => {
      try {
        const user = await getCurrentUser(token);
        if (cancelled) return;
        if (user.must_change_password) {
          // L19/L33: a restored session that still needs a password change must not
          // enter the app; return to the forced-change flow with a clear notice.
          clearSessionState();
          setPendingAuthUser(user.username);
          setAuthNotice("Phiên đăng nhập cần đổi mật khẩu trước khi tiếp tục sử dụng.");
          setShowLogin(true);
          return;
        }
        onAuthenticated({ accessToken: token, user });
      } catch (caught) {
        if (cancelled) return;
        // A transient network failure must not destroy a still-valid stored token.
        if (caught instanceof ApiRequestError && caught.status === 401) {
          clearStoredToken();
          clearStoredView();
          clearUrlSearchParams();
          setUserView("chat");
        } else {
          setAuthNotice("Không kết nối được máy chủ; phiên đăng nhập được giữ lại để thử lại.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [onAuthenticated, clearSessionState]);

  useEffect(() => {
    if (!userMenuOpen) return undefined;
    const onDocClick = (event: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [userMenuOpen]);

  useEffect(() => {
    void getSystemMode().catch(() => undefined);
  }, []);

  const handleLogout = useCallback(async () => {
    const token = session?.accessToken;
    loggingOutRef.current = true;
    clearSessionState();
    setAuthNotice(undefined);
    try {
      if (token) {
        await logoutSession(token);
      }
    } catch {
      // Ignore network failure during logout; local state is already cleared.
    } finally {
      window.setTimeout(() => {
        loggingOutRef.current = false;
      }, 1000);
    }
  }, [clearSessionState, session?.accessToken]);

  const openSearch = useCallback((query?: string) => {
    const trimmed = query?.trim();
    setSearchQuery(trimmed ? trimmed : undefined);
    setSurface("user");
    setUserView("search");
    setMobileNavOpen(false);
  }, []);

  const openCompare = useCallback((preset?: ComparePreset) => {
    clearUrlSearchParams();
    setComparePreset(preset);
    setSurface("user");
    setUserView("compare");
    setMobileNavOpen(false);
  }, []);

  const openUserView = useCallback(
    (nextView: "chat" | "search" | "compare" | "conflicts" | "report") => {
    setSurface("user");
    if (nextView !== "search") {
      clearUrlSearchParams();
    }
    if (nextView === "search") {
      setSearchQuery(undefined);
    }
    if (nextView === "compare") {
      setComparePreset(undefined);
    }
    setUserView(nextView);
    setMobileNavOpen(false);
  }, []);

  const openAdminSection = useCallback((nextTab: AdminTab) => {
    clearUrlSearchParams();
    setSurface("admin");
    setAdminTab(nextTab);
    setMobileNavOpen(false);
  }, []);

  const toggleSidebarCollapsed = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      writeSidebarCollapsed(next);
      return next;
    });
  }, []);

  const roles = session?.user.roles ?? [];
  const canOpenAdmin = Boolean(session && roles.some((role) => ADMIN_ROLES.has(role)));
  // Only authenticated USER accounts see the tra-cứu menu; before login the page
  // offers the login button instead of a disabled menu.
  const canQuery = Boolean(session) && roles.includes("USER");
  const canCurate = roles.includes("CURATOR");
  const canReview = roles.includes("REVIEWER");
  const isSysAdmin = roles.includes("SYS_ADMIN");
  const isAuditor = roles.includes("AUDITOR") || isSysAdmin;

  async function handleTopbarChangePassword(event: React.FormEvent) {
    event.preventDefault();
    if (!session) return;
    setCpError(undefined);
    setCpMessage(undefined);
    if (cpNew.length < 12) {
      setCpError("Mật khẩu mới phải có tối thiểu 12 ký tự.");
      return;
    }
    if (cpNew !== cpConfirm) {
      setCpError("Xác nhận mật khẩu mới không khớp.");
      return;
    }
    try {
      await changePassword(session.accessToken, cpCurrent, cpNew);
      setCpCurrent("");
      setCpNew("");
      setCpConfirm("");
      setCpMessage("Đã đổi mật khẩu thành công.");
    } catch (caught) {
      setCpError(caught instanceof Error ? caught.message : "Không thể đổi mật khẩu.");
    }
  }

  const activePageTitle =
    surface === "admin" && canOpenAdmin
      ? (adminTab === "ai_audit" && !isSysAdmin ? "Nhật ký kiểm toán" : ADMIN_TAB_TITLES[adminTab])
      : USER_VIEW_TITLES[userView];

  return (
    <div
      className={`app-shell${sidebarCollapsed ? " sidebar-collapsed" : ""}${
        mobileNavOpen ? " mobile-nav-open" : ""
      }`}
    >
      {mobileNavOpen && (
        <div
          aria-hidden="true"
          className="sidebar-backdrop"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <aside id="main-sidebar" ref={sidebarRef} aria-label="Điều hướng chính" className="app-sidebar">
        <div className="sidebar-brand">
          <span aria-hidden="true" className="brand-mark">
            <Files size={27} strokeWidth={1.9} />
          </span>
          <div className="sidebar-brand-text">
            <strong>Hệ thống tra cứu</strong>
          </div>
        </div>

        <div className="sidebar-scroll">
          {canQuery && (
            <nav aria-label="Khu vực tra cứu" className="sidebar-group">
              <div className="sidebar-section-label">Tra cứu &amp; Phân tích</div>
              <button
                aria-current={surface === "user" && userView === "chat" ? "page" : undefined}
                className={
                  surface === "user" && userView === "chat"
                    ? "sidebar-item active"
                    : "sidebar-item"
                }
                onClick={() => openUserView("chat")}
                title="Hỏi đáp có căn cứ"
                type="button"
              >
                <MessageSquareText aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                <span className="sidebar-item-label">Hỏi đáp</span>
              </button>
              <button
                aria-current={surface === "user" && userView === "search" ? "page" : undefined}
                className={
                  surface === "user" && userView === "search"
                    ? "sidebar-item active"
                    : "sidebar-item"
                }
                onClick={() => openUserView("search")}
                title="Tìm kiếm văn bản"
                type="button"
              >
                <Search aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                <span className="sidebar-item-label">Tìm kiếm văn bản</span>
              </button>
              <button
                aria-current={surface === "user" && userView === "compare" ? "page" : undefined}
                className={
                  surface === "user" && userView === "compare"
                    ? "sidebar-item active"
                    : "sidebar-item"
                }
                onClick={() => openUserView("compare")}
                title="So sánh văn bản"
                type="button"
              >
                <GitCompareArrows aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                <span className="sidebar-item-label">So sánh văn bản</span>
              </button>
              <button
                aria-current={surface === "user" && userView === "conflicts" ? "page" : undefined}
                className={
                  surface === "user" && userView === "conflicts"
                    ? "sidebar-item active"
                    : "sidebar-item"
                }
                onClick={() => openUserView("conflicts")}
                title="Rà soát mâu thuẫn"
                type="button"
              >
                <Scale aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                <span className="sidebar-item-label">Rà soát mâu thuẫn</span>
              </button>
              <button
                aria-current={surface === "user" && userView === "report" ? "page" : undefined}
                className={
                  surface === "user" && userView === "report"
                    ? "sidebar-item active"
                    : "sidebar-item"
                }
                onClick={() => openUserView("report")}
                title="Tổng hợp & Báo cáo"
                type="button"
              >
                <FileSpreadsheet aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                <span className="sidebar-item-label">Tổng hợp &amp; Báo cáo</span>
              </button>
            </nav>
          )}

          {canOpenAdmin && (
            <nav aria-label="Cổng quản trị" className="sidebar-group">
              <div className="sidebar-section-label">Quản trị &amp; Kiểm duyệt</div>
              {(canCurate || canReview || isSysAdmin) && (
                <button
                  aria-current={
                    surface === "admin" && adminTab === "manage_documents" ? "page" : undefined
                  }
                  className={
                    surface === "admin" && adminTab === "manage_documents"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("manage_documents")}
                  title="Quản lý văn bản"
                  type="button"
                >
                  <FolderKanban aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Quản lý văn bản</span>
                </button>
              )}
              {(canCurate || canReview) && (
                <button
                  aria-current={surface === "admin" && adminTab === "documents" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "documents"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("documents")}
                  title="Tài liệu & Duyệt nguồn"
                  type="button"
                >
                  <FileCheck2 aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Tài liệu &amp; Duyệt nguồn</span>
                </button>
              )}
              {canReview && (
                <button
                  aria-current={
                    surface === "admin" && adminTab === "effectivity" ? "page" : undefined
                  }
                  className={
                    surface === "admin" && adminTab === "effectivity"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("effectivity")}
                  title="Hiệu lực văn bản"
                  type="button"
                >
                  <Clock3 aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Hiệu lực văn bản</span>
                </button>
              )}
              {canReview && (
                <button
                  aria-current={surface === "admin" && adminTab === "conflicts" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "conflicts"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("conflicts")}
                  title="Thẩm định mâu thuẫn"
                  type="button"
                >
                  <AlertTriangle aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Thẩm định mâu thuẫn</span>
                </button>
              )}
              {canReview && (
                <button
                  aria-current={surface === "admin" && adminTab === "concepts" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "concepts"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("concepts")}
                  title="Từ điển khái niệm"
                  type="button"
                >
                  <BookOpen aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Từ điển khái niệm</span>
                </button>
              )}
              {isSysAdmin && (
                <button
                  aria-current={
                    surface === "admin" && adminTab === "authority_rules" ? "page" : undefined
                  }
                  className={
                    surface === "admin" && adminTab === "authority_rules"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("authority_rules")}
                  title="Thứ bậc văn bản"
                  type="button"
                >
                  <Landmark aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Thứ bậc văn bản</span>
                </button>
              )}
              {isSysAdmin && (
                <button
                  aria-current={surface === "admin" && adminTab === "categories" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "categories"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("categories")}
                  title="Danh mục"
                  type="button"
                >
                  <Tags aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Danh mục</span>
                </button>
              )}
              {isSysAdmin && (
                <button
                  aria-current={surface === "admin" && adminTab === "users" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "users"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("users")}
                  title="Tài khoản & Phân quyền"
                  type="button"
                >
                  <Users aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">Tài khoản &amp; Phân quyền</span>
                </button>
              )}
              {(isSysAdmin || isAuditor) && (
                <button
                  aria-current={surface === "admin" && adminTab === "ai_audit" ? "page" : undefined}
                  className={
                    surface === "admin" && adminTab === "ai_audit"
                      ? "sidebar-item active"
                      : "sidebar-item"
                  }
                  onClick={() => openAdminSection("ai_audit")}
                  title={isSysAdmin ? "Mô hình AI & Kiểm toán" : "Nhật ký kiểm toán"}
                  type="button"
                >
                  <Cpu aria-hidden="true" className="ui-icon" size={17} strokeWidth={1.75} />
                  <span className="sidebar-item-label">{isSysAdmin ? "Mô hình AI & Kiểm toán" : "Nhật ký kiểm toán"}</span>
                </button>
              )}
            </nav>
          )}
        </div>

        <div className="sidebar-footer">
          <button
            aria-label={mobileNavOpen ? "Đóng menu điều hướng" : sidebarCollapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"}
            className="sidebar-collapse-btn"
            onClick={mobileNavOpen ? () => setMobileNavOpen(false) : toggleSidebarCollapsed}
            type="button"
          >
            {mobileNavOpen ? (
              <X aria-hidden="true" className="ui-icon" size={16} />
            ) : sidebarCollapsed ? (
              <PanelLeftOpen aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.75} />
            ) : (
              <PanelLeftClose aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.75} />
            )}
            <span className="sidebar-item-label">{mobileNavOpen ? "Đóng menu" : "Thu gọn thanh bên"}</span>
          </button>
        </div>
      </aside>

      <div className="app-content-col" ref={contentRef}>
        <header className="app-topbar">
          <div className="topbar-left">
            <button
              ref={menuTriggerRef}
              aria-controls="main-sidebar"
              aria-expanded={mobileNavOpen}
              aria-label="Mở menu điều hướng"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen((prev) => !prev)}
              type="button"
            >
              <Menu aria-hidden="true" className="ui-icon" size={18} strokeWidth={1.8} />
            </button>
            <div className="brand-text">
              <div className="topbar-title-row">
                {session && (
                  <span className="workspace-path">
                    {surface === "admin" ? (isSysAdmin ? "Quản trị" : canReview ? "Thẩm định" : canCurate ? "Biên tập" : "Kiểm toán") : "Tra cứu"}
                    <ChevronRight size={16} aria-hidden="true" />
                  </span>
                )}
                <h1 className="topbar-page-crumb">{activePageTitle}</h1>
              </div>
            </div>
          </div>

          <div className="topbar-controls">
            {session ? (
              <div className="session-bar">
                <div className="user-menu-wrap" ref={userMenuRef}>
                  <button
                    aria-expanded={userMenuOpen}
                    aria-haspopup="menu"
                    className="user-menu-trigger"
                    onClick={() => setUserMenuOpen((prev) => !prev)}
                    title={`${session.user.display_name} — ${formatRoleList(session.user.roles)}`}
                    type="button"
                  >
                    <span aria-hidden="true" className="user-avatar">
                      {userInitials(session.user.display_name, session.user.username)}
                    </span>
                    <span className="user-trigger-name">
                      <strong>{session.user.display_name}</strong>
                      <small aria-hidden="true">
                        {session.user.roles.length > 2
                          ? `${formatRoleList(session.user.roles.slice(0, 2))} +${session.user.roles.length - 2}`
                          : formatRoleList(session.user.roles)}
                      </small>
                    </span>
                    <ChevronDown aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.8} />
                  </button>

                  {userMenuOpen && (
                    <div aria-label="Menu tài khoản" className="user-dropdown" role="menu">
                      <div className="user-dropdown-head">
                        <strong>{session.user.display_name}</strong>
                        <span>
                          {session.user.username} · {formatRoleList(session.user.roles)}
                        </span>
                        <div className="user-dropdown-clearance">
                          <ClassificationBadge
                            level={session.user.clearance_level}
                            prefix="Cấp độ mật"
                            rank={session.user.clearance_rank}
                            showNormal
                          />
                        </div>
                      </div>

                      <div
                        aria-label="Chọn giao diện màu sắc"
                        className="user-dropdown-theme-row"
                        role="group"
                      >
                        {THEME_OPTIONS.map((opt) => (
                          <button
                            aria-checked={theme === opt.id}
                            aria-label={opt.label}
                            className={
                              theme === opt.id ? "theme-icon-btn active" : "theme-icon-btn"
                            }
                            data-theme-choice={opt.id}
                            key={opt.id}
                            onClick={() => setTheme(opt.id)}
                            role="menuitemradio"
                            title={opt.label}
                            type="button"
                          >
                            {opt.id === "civic" ? (
                              <Building2 aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.85} />
                            ) : (
                              <Leaf aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.85} />
                            )}
                            <span className="theme-btn-text">{THEME_TEXT[opt.id] ?? opt.label}</span>
                          </button>
                        ))}
                      </div>

                      <div className="user-dropdown-divider" />

                      <button
                        className="user-dropdown-item"
                        onClick={() => {
                          setCpError(undefined);
                          setCpMessage(undefined);
                          setUserMenuOpen(false);
                          setShowChangePassword(true);
                        }}
                        role="menuitem"
                        type="button"
                      >
                        <KeyRound aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                        <span>Đổi mật khẩu cá nhân</span>
                      </button>
                      <button
                        className="user-dropdown-item danger"
                        onClick={() => void handleLogout()}
                        role="menuitem"
                        type="button"
                      >
                        <LogOut aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                        <span>Đăng xuất</span>
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="session-bar">
                <div
                  aria-label="Chọn giao diện màu sắc"
                  className="topbar-theme-group"
                  role="group"
                >
                  {THEME_OPTIONS.map((opt) => (
                    <button
                      aria-label={opt.label}
                      aria-pressed={theme === opt.id}
                      className={theme === opt.id ? "theme-icon-btn active" : "theme-icon-btn"}
                      data-theme-choice={opt.id}
                      key={opt.id}
                      onClick={() => setTheme(opt.id)}
                      title={opt.label}
                      type="button"
                    >
                      {opt.id === "civic" ? (
                        <Building2 aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.85} />
                      ) : (
                        <Leaf aria-hidden="true" className="ui-icon" size={16} strokeWidth={1.85} />
                      )}
                      <span className="theme-btn-text">{THEME_TEXT[opt.id] ?? opt.label}</span>
                    </button>
                  ))}
                </div>
                {pendingAuthUser ? (
                  <span className="auth-pending-note" role="status">
                    Đang đổi mật khẩu bắt buộc: <strong>{pendingAuthUser}</strong>
                  </span>
                ) : (
                  <button
                    className="primary-button topbar-login-btn"
                    onClick={() => setShowLogin((prev) => !prev)}
                    type="button"
                  >
                    <LogIn aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
                    {showLogin ? "Đóng đăng nhập" : "Đăng nhập"}
                  </button>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="app-main">
          {authNotice && (
            <div className="admin-banner status" role="status">
              {authNotice}
            </div>
          )}
          {showLogin && !session && (
            <div
              className="login-backdrop"
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setPendingAuthUser(undefined);
                  setShowLogin(false);
                }
              }}
            >
              <LoginPanel
                onAuthenticated={onAuthenticated}
                onPendingPasswordChange={setPendingAuthUser}
                onCancel={() => {
                  setPendingAuthUser(undefined);
                  setShowLogin(false);
                }}
              />
            </div>
          )}
          {showChangePassword && session && (
            <div
              className="login-backdrop"
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setShowChangePassword(false);
                }
              }}
            >
              <section
                aria-label="Đổi mật khẩu tài khoản"
                aria-modal="true"
                className="login-dialog"
                role="dialog"
              >
                <h2>Đổi mật khẩu tài khoản ({session.user.username})</h2>
                {cpMessage && <div className="admin-banner status">{cpMessage}</div>}
                {cpError && <div className="admin-banner error">{cpError}</div>}
                <form className="form-stack" onSubmit={handleTopbarChangePassword}>
                  <label className="field-label">
                    Mật khẩu hiện tại
                    <input
                      onChange={(e) => setCpCurrent(e.target.value)}
                      required
                      type="password"
                      value={cpCurrent}
                    />
                  </label>
                  <label className="field-label">
                    Mật khẩu mới (≥ 12 ký tự)
                    <input
                      onChange={(e) => setCpNew(e.target.value)}
                      required
                      type="password"
                      value={cpNew}
                    />
                  </label>
                  <label className="field-label">
                    Xác nhận mật khẩu mới
                    <input
                      onChange={(e) => setCpConfirm(e.target.value)}
                      required
                      type="password"
                      value={cpConfirm}
                    />
                  </label>
                  <div className="form-actions">
                    <button className="primary-button" type="submit">
                      Lưu mật khẩu mới
                    </button>
                    <button
                      className="secondary-button"
                      onClick={() => setShowChangePassword(false)}
                      type="button"
                    >
                      Đóng
                    </button>
                  </div>
                </form>
              </section>
            </div>
          )}
          <ErrorBoundary resetKey={`${sessionEpoch}:${surface}:${userView}:${adminTab}`}>
          <Fragment key={sessionEpoch}>
            {session && surface === "admin" && canOpenAdmin ? (
            <AdminPortal
              accessToken={session.accessToken}
              activeTab={adminTab}
              currentUser={session.user}
              hideHeaderNav
              onTabChange={setAdminTab}
            />
          ) : (
            <>
              <div className="user-view" hidden={userView !== "chat"}>
                <EvidenceChat
                  accessToken={session?.accessToken}
                  isLoggingOut={isLoggingOut}
                  onViewAllResults={openSearch}
                />
              </div>
              {userView === "search" && (
                <div className="user-view">
                  <SearchPage
                    accessToken={session?.accessToken}
                    initialQuery={searchQuery}
                    onCompareDocument={(documentId) =>
                      openCompare({ mode: "versions", leftDocumentId: documentId })
                    }
                    userClearanceRank={session?.user.clearance_rank ?? 0}
                  />
                </div>
              )}
              {userView === "compare" && (
                <div className="user-view">
                  <DocumentComparePage
                    accessToken={session?.accessToken}
                    preset={comparePreset}
                  />
                </div>
              )}
              {userView === "conflicts" && (
                <div className="user-view">
                  <ConflictReviewPage
                    accessToken={session?.accessToken}
                    onOpenCompare={(leftId, rightId) =>
                      openCompare({
                        mode: "cross_document",
                        leftDocumentId: leftId,
                        rightDocumentId: rightId,
                      })
                    }
                  />
                </div>
              )}
              {userView === "report" && (
                <div className="user-view">
                  <ReportSynthesisPage accessToken={session?.accessToken} />
                </div>
              )}
            </>
          )}
          </Fragment>
          </ErrorBoundary>
        </main>

        <footer className="app-footer">
          <div>© 2026 Tuấn Anh. Phát hành theo giấy phép Apache-2.0.</div>
          <div className="app-footer-version">Phiên bản 1.8.5 (14/12/2026)</div>
        </footer>
      </div>
    </div>
  );
}
