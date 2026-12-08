import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Search, X } from "lucide-react";

import {
  type CategoryGroupKey,
  type CategoryLike,
  categoryGroupForDocType,
  foldVietnameseSearch,
  groupCategories,
} from "./categoryGroups";
import { getCategoryIcon, getGroupIcon } from "./categoryIcons";

export interface GroupedCategoryPickerProps<T extends CategoryLike> {
  categories: readonly T[];
  selectedIds: readonly string[];
  onChange: (nextIds: string[]) => void;
  disabled?: boolean;
  compact?: boolean;
  maxHeight?: number;
  defaultOpenGroups?: readonly CategoryGroupKey[];
  highlightDocType?: string | null;
  showDocCounts?: boolean;
  showSelectAll?: boolean;
  getCheckboxAriaLabel?: (cat: T) => string;
  searchPlaceholder?: string;
}

const DEFAULT_OPEN_KEYS: readonly CategoryGroupKey[] = [
  "statutory",
  "executive_consolidated",
];

export function GroupedCategoryPicker<T extends CategoryLike>({
  categories,
  selectedIds,
  onChange,
  disabled = false,
  compact = false,
  maxHeight,
  defaultOpenGroups = DEFAULT_OPEN_KEYS,
  highlightDocType = null,
  showDocCounts = false,
  showSelectAll = true,
  getCheckboxAriaLabel,
  searchPlaceholder = "Lọc nhanh danh mục...",
}: GroupedCategoryPickerProps<T>) {
  const [query, setQuery] = useState("");
  const [openOverrides, setOpenOverrides] = useState<Partial<Record<CategoryGroupKey, boolean>>>({});

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const groups = useMemo(() => groupCategories(categories), [categories]);
  const highlightedGroup = useMemo(() => categoryGroupForDocType(highlightDocType), [highlightDocType]);

  const foldedQuery = useMemo(() => foldVietnameseSearch(query), [query]);
  const filteredGroups = useMemo(() => {
    if (!foldedQuery) return groups;
    return groups
      .map((group) => ({
        ...group,
        items: group.items.filter((item) => {
          const nameFold = foldVietnameseSearch(item.name);
          const codeFold = foldVietnameseSearch(item.code ?? "");
          return nameFold.includes(foldedQuery) || codeFold.includes(foldedQuery);
        }),
      }))
      .filter((group) => group.items.length > 0);
  }, [groups, foldedQuery]);

  // For small category lists (<= 10), keep every group open so quick tests and small deployments
  // never hide any checkbox behind an extra click.
  const autoOpenAll = categories.length <= 10;

  const isGroupOpen = (groupKey: CategoryGroupKey, items: readonly T[]): boolean => {
    if (foldedQuery) return true;
    if (openOverrides[groupKey] !== undefined) return Boolean(openOverrides[groupKey]);
    if (autoOpenAll) return true;
    if (highlightedGroup && groupKey === highlightedGroup) return true;
    if (defaultOpenGroups.includes(groupKey)) return true;
    return items.some((item) => selectedSet.has(item.id));
  };

  const toggleGroupOpen = (groupKey: CategoryGroupKey, currentlyOpen: boolean) => {
    setOpenOverrides((prev) => ({ ...prev, [groupKey]: !currentlyOpen }));
  };

  const toggleItem = (id: string) => {
    if (disabled) return;
    if (selectedSet.has(id)) {
      onChange(selectedIds.filter((item) => item !== id));
    } else {
      onChange([...selectedIds, id]);
    }
  };

  const toggleGroupSelection = (items: readonly T[]) => {
    if (disabled) return;
    const itemIds = items.map((item) => item.id);
    const allSelected = itemIds.every((id) => selectedSet.has(id));
    if (allSelected) {
      const drop = new Set(itemIds);
      onChange(selectedIds.filter((id) => !drop.has(id)));
    } else {
      const next = [...selectedIds];
      for (const id of itemIds) {
        if (!selectedSet.has(id)) next.push(id);
      }
      onChange(next);
    }
  };

  const handleSelectAll = () => {
    if (disabled) return;
    onChange(categories.map((cat) => cat.id));
  };

  const handleClearAll = () => {
    if (disabled) return;
    onChange([]);
  };

  const effectiveMaxHeight = maxHeight ?? (compact ? 220 : 270);

  return (
    <div
      className={`cat-picker${compact ? " cat-picker-compact" : ""}`}
      data-disabled={disabled ? "true" : undefined}
    >
      {(categories.length > 6 || showSelectAll) && (
        <div className="cat-picker-toolbar">
          {categories.length > 6 && (
            <div className="cat-picker-search">
              <Search
                aria-hidden="true"
                className="ui-icon cat-picker-search-icon"
                size={14}
                strokeWidth={1.75}
              />
              <input
                aria-label={searchPlaceholder}
                className="cat-picker-search-input"
                disabled={disabled}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={searchPlaceholder}
                type="search"
                value={query}
              />
              {query && (
                <button
                  aria-label="Xóa lọc danh mục"
                  className="cat-picker-clear-query"
                  onClick={() => setQuery("")}
                  type="button"
                >
                  <X aria-hidden="true" size={13} strokeWidth={2} />
                </button>
              )}
            </div>
          )}
          <div className="cat-picker-meta-row">
            <span className="cat-picker-counter">
              Đã chọn <strong>{selectedIds.length}</strong>/{categories.length}
            </span>
            {showSelectAll && !disabled && (
              <div className="cat-picker-quick-actions">
                {selectedIds.length < categories.length && (
                  <button className="cat-picker-link-btn" onClick={handleSelectAll} type="button">
                    Chọn tất cả
                  </button>
                )}
                {selectedIds.length > 0 && (
                  <button className="cat-picker-link-btn" onClick={handleClearAll} type="button">
                    Bỏ chọn
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <div className="cat-picker-groups" style={{ maxHeight: `${effectiveMaxHeight}px` }}>
        {filteredGroups.map((group) => {
          const open = isGroupOpen(group.key, group.items);
          const groupSelectedCount = group.items.filter((item) => selectedSet.has(item.id)).length;
          const allGroupSelected = group.items.length > 0 && groupSelectedCount === group.items.length;
          const GroupIcon = getGroupIcon(group.key);

          return (
            <div className="cat-picker-group" data-group={group.key} key={group.key}>
              <div className="cat-picker-group-header">
                <button
                  aria-expanded={open}
                  className="cat-picker-group-toggle"
                  onClick={() => toggleGroupOpen(group.key, open)}
                  type="button"
                >
                  {open ? (
                    <ChevronDown aria-hidden="true" className="ui-icon" size={14} strokeWidth={2} />
                  ) : (
                    <ChevronRight aria-hidden="true" className="ui-icon" size={14} strokeWidth={2} />
                  )}
                  <span aria-hidden="true" className="cat-picker-group-icon">
                    <GroupIcon size={13} strokeWidth={1.9} />
                  </span>
                  <span className="cat-picker-group-title">{group.label}</span>
                  <span
                    className={`cat-picker-group-badge${groupSelectedCount > 0 ? " has-selection" : ""}`}
                  >
                    {groupSelectedCount > 0
                      ? `${groupSelectedCount}/${group.items.length}`
                      : `${group.items.length}`}
                  </span>
                </button>
                {!disabled && group.items.length > 1 && (
                  <button
                    className="cat-picker-group-action"
                    onClick={() => toggleGroupSelection(group.items)}
                    type="button"
                  >
                    {allGroupSelected ? "Bỏ nhóm" : "Chọn nhóm"}
                  </button>
                )}
              </div>

              {open && (
                <div className="category-pills cat-picker-pills">
                  {group.items.map((cat) => {
                    const checked = selectedSet.has(cat.id);
                    const isEmpty = typeof cat.document_count === "number" && cat.document_count === 0;
                    const CatIcon = getCategoryIcon(cat.code);
                    return (
                      <label
                        className={`fact-chip cat-picker-chip${checked ? " is-checked" : ""}${isEmpty ? " is-empty" : ""}`}
                        key={cat.id}
                        title={cat.code ? `${cat.name} (${cat.code})` : cat.name}
                      >
                        <input
                          aria-label={getCheckboxAriaLabel ? getCheckboxAriaLabel(cat) : undefined}
                          checked={checked}
                          disabled={disabled}
                          onChange={() => toggleItem(cat.id)}
                          type="checkbox"
                        />
                        <CatIcon
                          aria-hidden="true"
                          className="cat-picker-chip-icon"
                          size={13}
                          strokeWidth={1.85}
                        />
                        <span className="cat-picker-chip-name">{cat.name}</span>
                        {showDocCounts && typeof cat.document_count === "number" && (
                          <span
                            className={`cat-picker-doc-count${cat.document_count > 0 ? " has-docs" : ""}`}
                          >
                            {cat.document_count}
                          </span>
                        )}
                      </label>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}

        {filteredGroups.length === 0 && (
          <p className="cat-picker-empty">Không tìm thấy danh mục khớp &ldquo;{query}&rdquo;.</p>
        )}
      </div>
    </div>
  );
}
