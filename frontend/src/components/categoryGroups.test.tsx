import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AdminCategoryDirectory } from "./AdminCategoryDirectory";
import { CATEGORY_GROUP_SPECS, DOC_TYPE_GROUPS, groupCategories } from "./categoryGroups";
import {
  CATEGORY_ICON_BY_CODE,
  DEFAULT_CATEGORY_ICON,
  getCategoryIcon,
  getGroupIcon,
} from "./categoryIcons";
import { GroupedCategoryPicker } from "./GroupedCategoryPicker";
import type { AuthorizedCategory } from "../types";

function buildFull33Categories(): AuthorizedCategory[] {
  const allCodes = CATEGORY_GROUP_SPECS.flatMap((spec) => spec.codes);
  return allCodes.map((code, idx) => ({
    id: `cat-${idx + 1}`,
    code,
    name:
      code === "CONG_DIEN"
        ? "Công điện"
        : code === "THONG_TU"
          ? "Thông tư"
          : code === "VAN_BAN_HOP_NHAT"
            ? "Văn bản hợp nhất"
            : code === "HIEN_PHAP"
              ? "Hiến pháp"
              : `Danh mục ${code}`,
    document_count: code === "THONG_TU" ? 286 : code === "VAN_BAN_HOP_NHAT" ? 262 : 0,
  }));
}

describe("categoryGroups, categoryIcons & GroupedCategoryPicker", () => {
  it("maps every one of the 33 standard codes to an icon and safely falls back for custom categories", () => {
    const allCodes = CATEGORY_GROUP_SPECS.flatMap((spec) => spec.codes);
    expect(allCodes).toHaveLength(33);
    for (const code of allCodes) {
      expect(CATEGORY_ICON_BY_CODE[code]).toBeDefined();
      expect(getCategoryIcon(code)).toBe(CATEGORY_ICON_BY_CODE[code]);
    }
    expect(getCategoryIcon("DANH_MUC_TU_THEM")).toBe(DEFAULT_CATEGORY_ICON);
    expect(getCategoryIcon(undefined)).toBe(DEFAULT_CATEGORY_ICON);
    for (const spec of CATEGORY_GROUP_SPECS) {
      expect(getGroupIcon(spec.key)).toBeDefined();
    }
  });

  it("groups all 33 standard + test categories cleanly into 5 groups and routes custom categories to group 5", () => {
    const full33 = buildFull33Categories();
    const grouped = groupCategories([
      ...full33,
      { id: "custom-1", code: "TAI_CHINH_NOI_BO", name: "Tài chính nội bộ", document_count: 4 },
    ]);

    expect(grouped.map((g) => [g.key, g.items.length])).toEqual([
      ["statutory", 11],
      ["executive_consolidated", 4],
      ["administrative", 7],
      ["internal_party", 8],
      ["other_custom", 4],
    ]);
    expect(grouped[0].totalDocuments).toBe(286);
    expect(grouped[1].totalDocuments).toBe(262);
    expect(DOC_TYPE_GROUPS.reduce((sum, g) => sum + g.options.length, 0)).toBe(31);
  });

  it("supports accent-insensitive quick search and select-group in GroupedCategoryPicker", () => {
    const categories = buildFull33Categories();
    const onChange = vi.fn();

    render(
      <GroupedCategoryPicker
        categories={categories}
        getCheckboxAriaLabel={(cat) => `Tra cứu ${cat.name}`}
        onChange={onChange}
        selectedIds={[]}
      />,
    );

    const searchInput = screen.getByLabelText("Lọc nhanh danh mục...");
    fireEvent.change(searchInput, { target: { value: "cong dien" } });
    expect(screen.getByLabelText("Tra cứu Công điện")).toBeInTheDocument();

    fireEvent.change(searchInput, { target: { value: "" } });
    const selectGroupButtons = screen.getAllByRole("button", { name: "Chọn nhóm" });
    fireEvent.click(selectGroupButtons[0]);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toHaveLength(11);
  });

  it("keeps new switches OFF by default, preserves order, hides empty safely, prioritizes non-empty, and triggers Edit/Delete & touch menu", () => {
    const categories = [
      ...buildFull33Categories(),
      { id: "custom-1", code: "TUY_BIEN_01", name: "Danh mục tùy biến", document_count: 0 },
    ];
    const onEdit = vi.fn();
    const onDelete = vi.fn();

    render(
      <AdminCategoryDirectory
        busy={false}
        categories={categories}
        onDelete={onDelete}
        onEdit={onEdit}
      />,
    );

    expect(screen.getByText("Danh mục hiện có (34)")).toBeInTheDocument();
    // Both toggles must default to OFF for backwards compatibility
    const hideEmptyToggle = screen.getByLabelText(/Ẩn danh mục trống/);
    const prioritizeToggle = screen.getByLabelText("Ưu tiên danh mục có văn bản");
    expect(hideEmptyToggle).not.toBeChecked();
    expect(prioritizeToggle).not.toBeChecked();

    // Default order in statutory group starts with Hiến pháp (0 VB)
    const statutoryGroup = document.querySelector('[data-group="statutory"]') as HTMLElement;
    const defaultCards = within(statutoryGroup).getAllByRole("article");
    expect(defaultCards[0]).toHaveTextContent("Hiến pháp");

    // Prioritize non-empty temporarily moves Thông tư (286 VB) first in statutory group
    fireEvent.click(prioritizeToggle);
    const prioritizedCards = within(statutoryGroup).getAllByRole("article");
    expect(prioritizedCards[0]).toHaveTextContent("Thông tư");

    // Hide empty hides 0-VB cards AND keeps empty-only groups with "Chưa có văn bản"
    fireEvent.click(hideEmptyToggle);
    expect(screen.getByText(/đang ẩn 32/)).toBeInTheDocument();
    expect(screen.queryByText("Hiến pháp")).not.toBeInTheDocument();
    expect(screen.getAllByText("Chưa có văn bản").length).toBeGreaterThanOrEqual(3);

    // Icon-only Edit/Delete buttons trigger exact handlers with accessible aria-labels
    fireEvent.click(screen.getByRole("button", { name: "Sửa danh mục Thông tư" }));
    expect(onEdit).toHaveBeenCalledWith(expect.objectContaining({ code: "THONG_TU" }));

    fireEvent.click(screen.getByRole("button", { name: "Xóa danh mục Thông tư" }));
    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ code: "THONG_TU" }));

    // Touch overflow menu opens and closes cleanly with Escape
    fireEvent.click(screen.getByRole("button", { name: "Tùy chọn danh mục Thông tư" }));
    const menu = screen.getByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Sửa danh mục" })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("supports collapsible compact summary bar with removable chips and expand/collapse toggle", () => {
    const categories = buildFull33Categories();
    const thongTu = categories.find((c) => c.code === "THONG_TU")!;
    const congDien = categories.find((c) => c.code === "CONG_DIEN")!;
    const onChange = vi.fn();

    render(
      <GroupedCategoryPicker
        categories={categories}
        collapseLabel="Thu gọn"
        collapsible
        defaultCollapsed
        onChange={onChange}
        selectedIds={[thongTu.id, congDien.id]}
      />,
    );

    // Collapsed view renders compact chips + Sửa (2), hiding the full search box
    expect(screen.queryByLabelText("Lọc nhanh danh mục...")).not.toBeInTheDocument();
    expect(screen.getByText("Thông tư")).toBeInTheDocument();
    expect(screen.getByText("Công điện")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sửa (2)" })).toBeInTheDocument();

    // Removing a chip directly from the summary bar calls onChange without expanding
    fireEvent.click(screen.getByRole("button", { name: "Bỏ danh mục Thông tư" }));
    expect(onChange).toHaveBeenCalledWith([congDien.id]);

    // Expanding shows the search input & Thu gọn button, and collapsing hides it again
    fireEvent.click(screen.getByRole("button", { name: "Sửa (2)" }));
    expect(screen.getByLabelText("Lọc nhanh danh mục...")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Thu gọn" }));
    expect(screen.queryByLabelText("Lọc nhanh danh mục...")).not.toBeInTheDocument();
  });
});
