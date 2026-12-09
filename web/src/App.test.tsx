import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import App from "./App";
vi.mock("reagraph", () => ({
  darkTheme: { canvas: {}, edge: {}, arrow: {} },
  GraphCanvas: ({ cameraMode }: { cameraMode: string }) => (
    <div data-testid="canvas">{cameraMode}</div>
  ),
}));
const cases = [
  { id: "high_margin_1", corpus: "05", target: "MASK_A" },
  { id: "ra_margin_1", corpus: "15", target: "MASK_B" },
];
function graph(target: string) {
  const nodes = [
    { id: target, kind: "masked_person" },
    { id: "A", kind: "entity" },
    { id: "IND_B", kind: "person" },
  ];
  const p = Object.fromEntries(
    nodes.map((n, i) => [n.id, { x: i, y: 1, z: 1 }]),
  );
  return { nodes, edges: [], layout: { positions: { "2": p, "3": p } } };
}
beforeEach(() => {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: () => ({
      matches: false,
      addEventListener() {},
      removeEventListener() {},
    }),
  });
  window.history.replaceState({}, "", "/paper");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const u = new URL(url, location.origin);
      const target = u.searchParams.get("target") || "MASK_A";
      const base = [{ id: "e1", source: target, target: "A", relation: "r" }];
      if (u.pathname === "/api/paper-flow/metrics")
        return {
          ok: true,
          json: async () => ({
            corpus: u.searchParams.get("corpus"),
            subjects: 8,
            methods: Object.fromEntries(
              [
                "common_neighbors",
                "jaccard",
                "adamic_adar",
                "resource_allocation",
                "weighted_anchor",
                "relation_path",
                "ppr_pagerank",
                "random_global",
                "random_2hop",
              ].map((m) => [m, { rho: 0.125, hits: 1, subjects: 8 }]),
            ),
          }),
        };
      if (u.pathname === "/api/audit") throw Error("bước 6 không được gọi /api/audit");
      if (u.pathname === "/api/explorer/reveal")
        return {
          ok: true,
          json: async () => ({
            identified: "IND_B",
            name: "Người B",
            labels: { IND_B: "Người B" },
          }),
        };
      const data = u.pathname.endsWith("cases")
        ? { cases }
        : u.pathname.endsWith("overview")
          ? graph("MASK_A")
          : {
              target,
              corpus: u.searchParams.get("corpus"),
              subgraph: graph(target),
              display: { candidates: ["IND_B"], ppr_candidates: [] },
              methods: {
                resource_allocation: {
                  steps: [
                    {
                      anchor: "A",
                      weight: 0.5,
                      contributions: [{ candidate: "IND_B", delta: 0.5 }],
                      hidden: { count: 0, total: 0 },
                    },
                  ],
                  final: {
                    prediction: "IND_B",
                    ranking: [{ candidate: "IND_B", score: 0.5 }],
                    score_margin: 0.5,
                    relative_margin: 1,
                    top_ties: 1,
                  },
                },
              },
              evolution: {
                "00": base,
                "05": base,
                "10": base,
                "15": [
                  ...base,
                  {
                    id: "e2",
                    source: target,
                    target: "IND_B",
                    relation: "added",
                  },
                ],
                "15_nested": base,
              },
            };
      return { ok: true, json: async () => data };
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
describe("Luồng bài báo", () => {
  it("giữ ca, corpus và bước khi đổi chiều, cho phép đi lùi và đổi ca", async () => {
    render(<App />);
    await screen.findByTestId("canvas");
    expect(screen.getByText(/mẫu 1.000 node/)).toBeTruthy();
    fireEvent.click(screen.getByText("Bước tiếp theo"));
    await screen.findByTestId("canvas");
    expect(screen.getByText("MASK_A")).toBeTruthy();
    fireEvent.click(screen.getByText("Bước tiếp theo"));
    fireEvent.change(screen.getByRole("slider"), { target: { value: "3" } });
    expect(
      screen.getByText("Cạnh hiển thị").nextElementSibling?.textContent,
    ).toBe("2");
    fireEvent.click(screen.getByText("2D"));
    expect(screen.getByTestId("canvas").textContent).toBe("pan");
    expect((screen.getByRole("slider") as HTMLInputElement).value).toBe("3");
    expect(
      (screen.getByLabelText("Ca minh họa") as HTMLSelectElement).value,
    ).toBe("05/MASK_A");
    fireEvent.click(screen.getByText("Bước tiếp theo"));
    fireEvent.change(screen.getByLabelText("Chọn corpus"), {
      target: { value: "15" },
    });
    await waitFor(() => expect(screen.getByText("MASK_B")).toBeTruthy());
    await screen.findByTestId("canvas");
    expect(screen.getByTestId("canvas").textContent).toBe("pan");
    fireEvent.click(screen.getByText("Quay lại"));
    expect(screen.getByRole("slider")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Ca minh họa"), {
      target: { value: "05/MASK_A" },
    });
    await screen.findByText("MASK_A");
  });
  it("phát lại thuật toán từng bước và đối chiếu đáp án ở bước kết quả", async () => {
    render(<App />);
    await screen.findByTestId("canvas");
    for (let i = 0; i < 4; i++) fireEvent.click(screen.getByText("Bước tiếp theo"));
    await screen.findByLabelText("Thuật toán");
    const slider = screen.getByRole("slider") as HTMLInputElement;
    expect(slider.value).toBe("0");
    expect(screen.getByText("Chưa có ứng viên nào có điểm dương.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Tiến một bước" }));
    expect((screen.getByRole("slider") as HTMLInputElement).value).toBe("1");
    expect(screen.getByText("Anchor: A")).toBeTruthy();
    expect(screen.getByText("Dự đoán: IND_B")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Về đầu" }));
    expect((screen.getByRole("slider") as HTMLInputElement).value).toBe("0");
    fireEvent.click(screen.getByText("Bước tiếp theo"));
    await waitFor(() => expect(screen.getAllByText("12,5%").length).toBeGreaterThan(0));
    expect(screen.getAllByRole("row")).toHaveLength(10);
    fireEvent.click(screen.getByRole("button", { name: /Hiện đáp án/ }));
    await screen.findByText("Mã đích là Người B");
    expect(screen.getByText("Đúng")).toBeTruthy();
    expect(screen.queryByText(/nằm ngoài vùng đang hiển thị/)).toBeNull();
    expect(screen.queryByText("Bước tiếp theo")).toBeNull();
  });
  it.each(["/", "/audit", "/explorer", "/company"])(
    "giữ trang chuyển tiếp %s",
    (path) => {
      window.history.replaceState({}, "", path);
      render(<App />);
      expect(
        screen.getByRole("heading", { name: "Màn này đang được làm lại" }),
      ).toBeTruthy();
      expect(
        screen
          .getByRole("link", { name: /Mở Luồng bài báo/ })
          .getAttribute("href"),
      ).toBe("/paper");
    },
  );
});
