import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InlinePdf } from "./InlinePdf";
import { MetricCell } from "./MetricCell";
import { PermissionChanges } from "./PermissionChanges";

afterEach(() => vi.unstubAllGlobals());

it("only draws unambiguous, explicit percentages and preserves displayed values", () => {
  const values = ["78,2%", "0%", "100%", "khoảng 84%", "101%", "5/8", "1.000%", "63 hồ sơ"];
  const { container } = render(<table><tbody><tr>
    {values.map((text) => <MetricCell key={text} text={text} />)}
  </tr></tbody></table>);
  expect(screen.getAllByRole("cell").map((cell) => cell.textContent)).toEqual(values);
  expect(container.querySelectorAll(".metric-track")).toHaveLength(3);
  expect(container.querySelector(".metric-track span")).toHaveStyle({ width: "78.2%" });
});

it("shows removed and added scopes before saving, without showing the password", () => {
  render(<PermissionChanges current={{
    id: "1", username: "user", display_name: "Người dùng", roles: ["USER"], category_ids: ["a"],
    created_at: "", disabled: false, must_change_password: false,
  }} categoryNames={new Map([["a", "Kế hoạch"], ["b", "Báo cáo"]])} roles={["USER"]}
    rank={0} all={false} categories={["b"]} review={[]} disabled={false}
    expires="" mustChange={false} resetPassword />);
  expect(screen.getByText(/Thêm Báo cáo/)).toBeInTheDocument();
  expect(screen.getByText(/Bỏ Kế hoạch/)).toBeInTheDocument();
  expect(screen.getByText("Đặt lại mật khẩu")).toBeInTheDocument();
});

it("loads the cited original only when requested and releases the file when closed", async () => {
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = () => "blob:test/preview";
    static revokeObjectURL = revokeObjectURL;
  });
  const fetcher = vi.fn().mockResolvedValue(new Response(new Blob(["%PDF-1.4"]), {
    headers: { "Content-Type": "application/pdf", "X-Source-Format": "pdf" },
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<InlinePdf url="/api/v1/citations/ev_aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/original" accessToken="test" page={4} />);
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button"));
  expect(await screen.findByTitle("Bản gốc tại trang 4")).toHaveAttribute("src", "blob:test/preview#page=4&view=FitH");
  fireEvent.click(screen.getByRole("button"));
  expect(revokeObjectURL).toHaveBeenCalledWith("blob:test/preview");
});
