import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ConceptDictionaryPanel } from "./ConceptDictionaryPanel";

describe("ConceptDictionaryPanel", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("loads proposed concepts, blocks self-approval, and approves eligible items", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/api/v1/admin/concepts/review") && init?.method === "POST") {
        return new Response(JSON.stringify({ decision: "approve", updated: 1 }), { status: 200 });
      }
      if (url.includes("/api/v1/admin/concepts")) {
        return new Response(
          JSON.stringify([
            {
              id: "c-other",
              term: "UBND",
              expansion: "Ủy ban nhân dân",
              status: "proposed",
              source: "dictionary",
              created_by: "user-other",
              created_at: "2026-12-05T00:00:00Z",
              reviewed_at: null,
            },
            {
              id: "c-self",
              term: "BHXH",
              expansion: "bảo hiểm xã hội",
              status: "proposed",
              source: "human",
              created_by: "user-me",
              created_at: "2026-12-05T00:00:00Z",
              reviewed_at: null,
            },
          ]),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 404 });
    });

    render(
      <ConceptDictionaryPanel
        accessToken="tok"
        canApprove={true}
        currentUserId="user-me"
      />,
    );

    await screen.findByText("UBND");
    expect(screen.getByText(/Do bạn đề xuất/)).toBeInTheDocument();
    // Only 1 item is selectable (not self-authored)
    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(1);
    fireEvent.click(checkboxes[0]);
    fireEvent.click(screen.getByRole("button", { name: /Duyệt đã chọn \(1\)/ }));

    await waitFor(() =>
      expect(screen.getByText(/Đã duyệt 1 cặp từ điển khái niệm/)).toBeInTheDocument(),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/admin/concepts/review"),
      expect.objectContaining({ method: "POST" }),
    );
  });
});
