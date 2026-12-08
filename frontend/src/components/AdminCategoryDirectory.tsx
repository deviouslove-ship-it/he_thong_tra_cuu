import { useEffect, useMemo, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  MoreHorizontal,
  Pencil,
  Search,
  Trash2,
  X,
} from "lucide-react";

import type { AuthorizedCategory } from "../types";
import {
  type CategoryGroupKey,
  foldVietnameseSearch,
  groupCategories,
} from "./categoryGroups";
import { getCategoryIcon, getGroupIcon } from "./categoryIcons";

export interface AdminCategoryDirectoryProps {
  categories: readonly AuthorizedCategory[];
  busy: boolean;
  lastEditedCategoryId?: string;
  onEdit: (cat: AuthorizedCategory) => void;
  onDelete: (cat: AuthorizedCategory) => void;
}

export function AdminCategoryDirectory({
  categories,
  busy,
  lastEditedCategoryId,
  onEdit,
  onDelete,
}: AdminCategoryDirectoryProps) {
  const [query, setQuery] = useState("");
  const [hideEmpty, setHideEmpty] = useState(false);
  const [prioritizeNonEmpty, setPrioritizeNonEmpty] = useState(false);
  const [collapsedGroups, setCollapsedGroups] = useState<Partial<Record<CategoryGroupKey, boolean>>>({});
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const containerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!openMenuId) return;
    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (containerRef.current && target && !containerRef.current.contains(target)) {
        setOpenMenuId(null);
      } else if (target instanceof Element && !target.closest(".admin-cat-touch-menu")) {
        setOpenMenuId(null);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpenMenuId(null);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [openMenuId]);

  const emptyCount = useMemo(
    () => categories.filter((cat) => (cat.document_count ?? 0) === 0).length,
    [categories],
  );
  const totalDocs = useMemo(
    () => categories.reduce((sum, cat) => sum + (cat.document_count ?? 0), 0),
    [categories],
  );

  const foldedQuery = useMemo(() => foldVietnameseSearch(query), [query]);

  // Filter by search query first; keep all non-empty-match groups intact so empty-only groups
  // can still show their header with a subtle "Chưa có văn bản" note when hideEmpty is toggled on.
  const searchedCategories = useMemo(() => {
    if (!foldedQuery) return categories;
    return categories.filter(
      (cat) =>
        foldVietnameseSearch(cat.name).includes(foldedQuery)
        || foldVietnameseSearch(cat.code).includes(foldedQuery),
    );
  }, [categories, foldedQuery]);

  const groups = useMemo(() => {
    const rawGroups = groupCategories(searchedCategories);
    return rawGroups.map((group) => {
      const visibleItems = hideEmpty
        ? group.items.filter((cat) => (cat.document_count ?? 0) > 0)
        : group.items;

      const orderedItems = prioritizeNonEmpty
        ? [...visibleItems].sort((a, b) => {
            const countA = a.document_count ?? 0;
            const countB = b.document_count ?? 0;
            const hasA = countA > 0 ? 1 : 0;
            const hasB = countB > 0 ? 1 : 0;
            if (hasA !== hasB) return hasB - hasA;
            if (countA !== countB) return countB - countA;
            return 0;
          })
        : visibleItems;

      return {
        ...group,
        totalCount: group.items.length,
        visibleItems: orderedItems,
      };
    });
  }, [searchedCategories, hideEmpty, prioritizeNonEmpty]);

  const hiddenEmptyCount = useMemo(
    () => (hideEmpty ? searchedCategories.filter((cat) => (cat.document_count ?? 0) === 0).length : 0),
    [hideEmpty, searchedCategories],
  );

  const allExpanded = useMemo(
    () => groups.length > 0 && groups.every((group) => !collapsedGroups[group.key]),
    [groups, collapsedGroups],
  );

  const toggleAllGroups = () => {
    if (allExpanded) {
      const next: Partial<Record<CategoryGroupKey, boolean>> = {};
      for (const g of groups) next[g.key] = true;
      setCollapsedGroups(next);
    } else {
      setCollapsedGroups({});
    }
  };

  return (
    <section
      aria-label="Danh sách danh mục"
      className="admin-card admin-cat-directory"
      ref={containerRef}
    >
      <div className="admin-cat-dir-header">
        <div className="admin-cat-dir-title">
          <h2>Danh mục hiện có ({categories.length})</h2>
          <p className="evidence-meta">
            {groups.length} nhóm · <strong>{totalDocs}</strong> văn bản hiệu lực
          </p>
        </div>

        <div className="admin-cat-dir-controls">
          <div className="cat-picker-search admin-cat-search">
            <Search
              aria-hidden="true"
              className="ui-icon cat-picker-search-icon"
              size={14}
              strokeWidth={1.75}
            />
            <input
              aria-label="Tìm danh mục theo tên hoặc mã"
              className="cat-picker-search-input"
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Tìm tên hoặc mã danh mục..."
              type="search"
              value={query}
            />
            {query && (
              <button
                aria-label="Xóa từ khóa tìm danh mục"
                className="cat-picker-clear-query"
                onClick={() => setQuery("")}
                type="button"
              >
                <X aria-hidden="true" size={13} strokeWidth={2} />
              </button>
            )}
          </div>

          <label className="admin-cat-switch">
            <input
              checked={hideEmpty}
              onChange={(event) => setHideEmpty(event.target.checked)}
              type="checkbox"
            />
            <span aria-hidden="true" className="admin-cat-switch-track" />
            <span className="admin-cat-switch-label">
              Ẩn danh mục trống
              {emptyCount > 0 && (
                <span className="admin-cat-switch-count">
                  {hideEmpty ? ` (đang ẩn ${hiddenEmptyCount})` : ` (${emptyCount})`}
                </span>
              )}
            </span>
          </label>

          <label className="admin-cat-switch">
            <input
              checked={prioritizeNonEmpty}
              onChange={(event) => setPrioritizeNonEmpty(event.target.checked)}
              type="checkbox"
            />
            <span aria-hidden="true" className="admin-cat-switch-track" />
            <span className="admin-cat-switch-label">Ưu tiên danh mục có văn bản</span>
          </label>

          {groups.length > 1 && (
            <button
              className="secondary-button admin-cat-toggle-all"
              onClick={toggleAllGroups}
              type="button"
            >
              {allExpanded ? "Thu gọn tất cả" : "Mở rộng tất cả"}
            </button>
          )}
        </div>
      </div>

      {categories.length === 0 ? (
        <p>Chưa có danh mục nào.</p>
      ) : groups.length === 0 ? (
        <p className="evidence-meta">Không có danh mục nào khớp từ khóa &ldquo;{query}&rdquo;.</p>
      ) : (
        <div className="admin-cat-groups">
          {groups.map((group) => {
            const isOpen = Boolean(foldedQuery) || !collapsedGroups[group.key];
            const GroupIcon = getGroupIcon(group.key);
            return (
              <div className="admin-cat-group" data-group={group.key} key={group.key}>
                <button
                  aria-expanded={isOpen}
                  className="admin-cat-group-bar"
                  onClick={() =>
                    setCollapsedGroups((prev) => ({
                      ...prev,
                      [group.key]: !prev[group.key],
                    }))
                  }
                  type="button"
                >
                  <span className="admin-cat-group-bar-left">
                    {isOpen ? (
                      <ChevronDown aria-hidden="true" className="ui-icon admin-cat-chevron" size={16} strokeWidth={2} />
                    ) : (
                      <ChevronRight aria-hidden="true" className="ui-icon admin-cat-chevron" size={16} strokeWidth={2} />
                    )}
                    <span aria-hidden="true" className="admin-cat-group-icon">
                      <GroupIcon size={16} strokeWidth={1.9} />
                    </span>
                    <strong className="admin-cat-group-label">{group.label}</strong>
                    <span aria-hidden="true" className="admin-cat-group-dot">·</span>
                    <span className="admin-cat-group-meta">{group.totalCount} danh mục</span>
                  </span>
                  <span className="admin-cat-group-docs">
                    {group.totalDocuments} văn bản
                  </span>
                </button>

                {isOpen && (
                  <div className="admin-cat-group-body">
                    {group.visibleItems.length === 0 ? (
                      <p className="admin-cat-group-empty">Chưa có văn bản</p>
                    ) : (
                      <div className="admin-cat-grid">
                        {group.visibleItems.map((cat) => {
                          const docCount = cat.document_count ?? 0;
                          const isEmpty = docCount === 0;
                          const CatIcon = getCategoryIcon(cat.code);
                          const menuOpen = openMenuId === cat.id;

                          return (
                            <article
                              className={`admin-cat-card${isEmpty ? " is-empty" : ""}${menuOpen ? " has-open-menu" : ""}`}
                              data-empty={isEmpty ? "true" : undefined}
                              id={`admin-category-${cat.id}`}
                              key={cat.id}
                              style={cat.id === lastEditedCategoryId
                                ? { outline: "2px solid var(--color-action)", outlineOffset: "2px" }
                                : undefined}
                            >
                              <div aria-hidden="true" className="admin-cat-icon-box">
                                <CatIcon size={16} strokeWidth={1.85} />
                              </div>

                              <div className="admin-cat-card-info">
                                <span className="admin-cat-card-name" title={cat.name}>
                                  {cat.name}
                                </span>
                                <span className="admin-cat-code-text" title={cat.code}>
                                  {cat.code}
                                </span>
                              </div>

                              <div className="admin-cat-card-tail">
                                <span
                                  aria-label={`${docCount} văn bản hiệu lực`}
                                  className={`admin-cat-count-badge${docCount > 0 ? " has-docs" : " is-zero"}`}
                                  title={`Số văn bản hiệu lực: ${docCount}`}
                                >
                                  {docCount}
                                </span>

                                <div className="admin-cat-card-actions">
                                  <button
                                    aria-label={`Sửa danh mục ${cat.name}`}
                                    className="admin-cat-action-btn"
                                    disabled={busy}
                                    onClick={() => onEdit(cat)}
                                    title="Sửa danh mục"
                                    type="button"
                                  >
                                    <Pencil aria-hidden="true" size={14} strokeWidth={1.85} />
                                  </button>
                                  <button
                                    aria-label={`Xóa danh mục ${cat.name}`}
                                    className="admin-cat-action-btn is-danger"
                                    disabled={busy}
                                    onClick={() => onDelete(cat)}
                                    title="Xóa danh mục"
                                    type="button"
                                  >
                                    <Trash2 aria-hidden="true" size={14} strokeWidth={1.85} />
                                  </button>
                                </div>

                                <div className="admin-cat-touch-menu">
                                  <button
                                    aria-expanded={menuOpen}
                                    aria-haspopup="menu"
                                    aria-label={`Tùy chọn danh mục ${cat.name}`}
                                    className="admin-cat-action-btn"
                                    disabled={busy}
                                    onClick={() => setOpenMenuId((prev) => (prev === cat.id ? null : cat.id))}
                                    title="Tùy chọn"
                                    type="button"
                                  >
                                    <MoreHorizontal aria-hidden="true" size={15} strokeWidth={2} />
                                  </button>
                                  {menuOpen && (
                                    <div className="admin-cat-menu-popover" role="menu">
                                      <button
                                        className="admin-cat-menu-item"
                                        disabled={busy}
                                        onClick={() => {
                                          setOpenMenuId(null);
                                          onEdit(cat);
                                        }}
                                        role="menuitem"
                                        type="button"
                                      >
                                        <Pencil aria-hidden="true" size={14} strokeWidth={1.8} />
                                        <span>Sửa danh mục</span>
                                      </button>
                                      <button
                                        className="admin-cat-menu-item is-danger"
                                        disabled={busy}
                                        onClick={() => {
                                          setOpenMenuId(null);
                                          onDelete(cat);
                                        }}
                                        role="menuitem"
                                        type="button"
                                      >
                                        <Trash2 aria-hidden="true" size={14} strokeWidth={1.8} />
                                        <span>Xóa danh mục</span>
                                      </button>
                                    </div>
                                  )}
                                </div>
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
