import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { resolveClassification } from "./classification";
import { ClassificationBadge, ClassificationBanner } from "./ClassificationBadge";

describe("ClassificationBadge", () => {
  it("hides THUONG by default and renders when showNormal is true", () => {
    const { container, rerender } = render(<ClassificationBadge level="THUONG" rank={0} />);
    expect(container.textContent).toBe("");

    rerender(<ClassificationBadge level="THUONG" rank={0} showNormal />);
    expect(screen.getByText("Thường")).toBeInTheDocument();
  });

  it("renders MAT, TOI_MAT, TUYET_MAT labels from rank or level", () => {
    render(
      <div>
        <ClassificationBadge level="MAT" />
        <ClassificationBadge rank={2} />
        <ClassificationBadge level="TUYET_MAT" prefix="Quyền hạn" />
      </div>,
    );
    expect(screen.getByText("Mật")).toHaveAttribute("data-classification", "MAT");
    expect(screen.getByText("Tối mật")).toHaveAttribute("data-rank", "2");
    expect(screen.getByText("Quyền hạn: Tuyệt mật")).toHaveAttribute("data-classification", "TUYET_MAT");
  });

  it("renders High-Water Mark and AI disabled notice in ClassificationBanner", () => {
    render(<ClassificationBanner level="TOI_MAT" aiDisabledByClassification />);
    expect(screen.getByRole("status")).toHaveTextContent("Tối mật");
    expect(screen.getByRole("status")).toHaveTextContent("chế độ tổng hợp AI cục bộ đang tắt");
  });

  it("normalizes unknown classification to THUONG", () => {
    expect(resolveClassification("unknown", undefined)).toEqual({
      level: "THUONG",
      rank: 0,
      label: "Thường",
    });
  });
});
