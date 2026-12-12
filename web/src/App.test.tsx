import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "./App";

vi.mock("reagraph", () => ({
  darkTheme: { canvas: {} },
  GraphCanvas: ({ cameraMode }: { cameraMode: string }) => <div data-testid="canvas">{cameraMode}</div>,
}));

const before = { id: "before", source: "MASK_T", target: "A", relation: "/people/person/religion" };
const added = { id: "added", source: "MASK_T", target: "B", relation: "/people/person/profession" };
const candidateEdge = { ...added, id: "candidate", source: "IND_A" };
const candidateAttribute = {
  ...before, id: "attribute", source: "IND_A",
  relation: "/government/government_position_held/basic_title",
};
const demo = {
  case_id: "first",
  cases: [{ id: "first", corpus: "15" }, { id: "second", corpus: "05" }],
  target: "MASK_T",
  corpus: "15",
  evolution: { "00": [before], "15": [before, added] },
  attributes: [candidateAttribute],
  display: { candidates: ["IND_A"], ppr_candidates: [] },
  subgraph: {
    nodes: [
      { id: "MASK_T", kind: "masked_person", degree: 2 },
      { id: "A", label: "Thực thể A", kind: "entity" },
      { id: "B", label: "Thực thể B", kind: "entity" },
      { id: "IND_A", kind: "person" },
    ],
    edges: [before, added, candidateEdge, candidateAttribute],
  },
};
const secondDemo = {
  ...demo,
  case_id: "second",
  corpus: "05",
  evolution: { "00": [before], "05": [before] },
};
const result = {
  steps: [{
    anchor: "B",
    weight: 0.5,
    calculation: { kind: "allocation", anchor_degree: 2 },
    contributions: [{ candidate: "IND_A", delta: 0.5 }],
  }],
  final: { prediction: "IND_A", top_ties: 1, scored_candidates: 3, score_margin: 0.2 },
};
const ok = (value: unknown) => ({ ok: true, json: async () => value });
const compared = {
  case_id: "first",
  methods: {
    common_neighbors: { scores: { IND_A: 1 }, final: result.final },
    jaccard: { scores: { IND_A: 0.25 }, final: result.final },
    adamic_adar: { scores: { IND_A: 1.44 }, final: result.final },
    resource_allocation: { scores: { IND_A: 0.5 }, final: result.final },
    weighted_anchor: { scores: { IND_A: 2.28 }, final: result.final },
    ppr_pagerank: { scores: { IND_A: 0.17 }, final: result.final },
    random_global: { scores: { IND_A: null }, final: { prediction: "IND_SAMPLE", population: 4699 } },
    random_2hop: { scores: { IND_A: null }, final: { prediction: "IND_A", population: 51 } },
    relation_path: {
      scores: { IND_A: 2 },
      final: { ...result.final, prediction: null, top_ties: 3 },
    },
  },
};

beforeEach(() => {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  });
  window.history.replaceState({}, "", "/paper");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/paper-flow/demo") return ok(demo);
    if (url === "/api/paper-flow/demo?case_id=second") return ok(secondDemo);
    if (url === "/api/paper-flow/demo/run") return ok(result);
    if (url === "/api/paper-flow/demo/compare") return ok(compared);
    throw new Error("Unexpected request " + url);
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function openRun() {
  render(<App />);
  await screen.findByTestId("canvas");
  fireEvent.click(screen.getByRole("button", { name: /Chạy thuật toán/ }));
  return screen.getByRole("button", { name: "Phát" });
}

describe("Luồng bài báo", () => {
  it("hiện nhãn sẵn và dùng cùng ca qua hai bản phát hành", async () => {
    render(<App />);
    await screen.findByTestId("canvas");
    expect(screen.getByText("Thực thể A")).toBeTruthy();
    expect(screen.getByText("Tôn giáo")).toBeTruthy();
    expect(screen.getByTitle("MASK_T · bậc 1 (corpus 00)")).toBeTruthy();
    expect(screen.getByText("IND_A")).toBeTruthy();
    expect(screen.getByText("Chức danh").title).toContain("IND_A");
    expect(screen.queryByText("Nghề nghiệp")).toBeNull();
    expect(screen.queryByText("Thực thể B")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Xem over-masking" }));
    expect(screen.getByText("Thực thể A")).toBeTruthy();
    expect(screen.getByText("Chức danh").title).toContain("IND_A");
    expect(screen.getByText("Thực thể B")).toBeTruthy();
    expect(screen.getByText("Nghề nghiệp")).toBeTruthy();
    expect(screen.getByTitle("MASK_T · bậc 2 (corpus 15)")).toBeTruthy();
    expect(screen.getByText("IND_A")).toBeTruthy();
    expect(screen.getByText("+1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "3D" }));
    expect(screen.getByTestId("canvas").textContent).toBe("rotate");
    fireEvent.click(screen.getByRole("button", { name: "Quay lại" }));
    expect(screen.queryByText("Thực thể B")).toBeNull();
    expect(vi.mocked(fetch).mock.calls.map(([url]) => url)).toEqual(["/api/paper-flow/demo"]);
  });

  it("chạy phương pháp được chọn khi bấm Phát rồi hiện kết quả tính", async () => {
    const play = await openRun();
    expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1);
    expect(screen.getByText("IND_A")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Thuật toán"), { target: { value: "resource_allocation" } });
    fireEvent.click(play);
    expect(vi.mocked(fetch)).toHaveBeenLastCalledWith("/api/paper-flow/demo/run",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ method: "resource_allocation", case_id: "first" }) }));
    await screen.findByText("Dự đoán: IND_A", {}, { timeout: 3500 });
    const table = screen.getByRole("table");
    expect(within(table).getByText("0 + 1/2 ≈ 0,5")).toBeTruthy();
    expect(screen.getByText("1 / 2 ≈ 0,5")).toBeTruthy();
    expect(screen.getByText("Thực thể B · bậc 2")).toBeTruthy();
    expect(screen.getByText("IND_A · 0,5")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Lùi một bước" }));
    expect(screen.queryByText("Dự đoán: IND_A")).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("IND_A")).toBeTruthy();
    expect(screen.queryByText("IND_A · 0,5")).toBeNull();
  });

  it("hiện số đếm Jaccard trước khi thay số vào công thức chuẩn hóa", async () => {
    const play = await openRun();
    const steps = [
      { anchor: "B", weight: 1, calculation: { kind: "count" },
        contributions: [{ candidate: "IND_A", delta: 1 }] },
      { phase: "normalization", calculation: { kind: "jaccard", target_degree: 2, candidate_degrees: { IND_A: 3 } },
        contributions: [{ candidate: "IND_A", delta: -0.75, score: 0.25 }] },
    ];
    vi.mocked(fetch).mockResolvedValueOnce(ok({ ...result, steps }) as Response);
    fireEvent.change(screen.getByLabelText("Thuật toán"), { target: { value: "jaccard" } });
    fireEvent.click(play);
    const slider = await screen.findByRole("slider");
    fireEvent.change(slider, { target: { value: "1" } });
    expect(screen.getByText("0 + 1 = 1")).toBeTruthy();
    fireEvent.change(slider, { target: { value: "2" } });
    expect(screen.getByText("1 / (2 + 3 − 1) ≈ 0,25")).toBeTruthy();
  });

  it("hiện phép tính IDF và lý do không cộng điểm khi ngược chiều", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "3 baseline đối chứng" }));
    const steps = [{
      anchor: "B", idf: Math.log(7), relation: "/people/person/profession", direction: "out",
      calculation: { kind: "relation", triple_count: 34, relation_count: 4,
        checks: { IND_A: { matches: 0, reason: "direction" } } },
    }];
    vi.mocked(fetch).mockResolvedValueOnce(ok({ ...result, steps }) as Response);
    fireEvent.change(screen.getByLabelText("Phương pháp đối chứng"), { target: { value: "relation_path" } });
    fireEvent.click(screen.getByRole("button", { name: "Phát" }));
    const slider = await screen.findByRole("slider");
    fireEvent.change(slider, { target: { value: "1" } });
    expect(screen.getByText("IDF = ln((34 + 1) / (4 + 1)) ≈ 1,946")).toBeTruthy();
    expect(screen.getByText("Cùng quan hệ nhưng ngược chiều")).toBeTruthy();
    expect(screen.getByText("0 + 0 = 0")).toBeTruthy();
  });

  it("giữ các điều khiển thuật toán khi mở rộng khung và đóng bằng Escape", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "Mở rộng khung" }));
    expect(screen.getByRole("main").classList.contains("paper-expanded")).toBe(true);
    expect(screen.getByRole("button", { name: "Phát" })).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.getByRole("main").classList.contains("paper-expanded")).toBe(false);
  });

  it("so sánh chín phương pháp trên ca đang xem theo hai nhóm", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "Mở rộng khung" }));
    fireEvent.click(screen.getByRole("button", { name: "So sánh 9 phương pháp" }));
    const dialog = await screen.findByRole("dialog");
    const table = await within(dialog).findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(12);
    expect(within(table).getByText("Chỉ số cấu trúc")).toBeTruthy();
    expect(within(table).getByText("Baseline đối chứng")).toBeTruthy();
    const jaccard = within(table).getByRole("row", { name: /Jaccard/ });
    expect(within(jaccard).getByText("0,25")).toBeTruthy();
    expect(within(jaccard).getByText("IND_A")).toBeTruthy();
    expect(within(table).getByText("Hòa hạng đầu (3 ứng viên)")).toBeTruthy();
    const random = within(table).getByRole("row", { name: /Ngẫu nhiên toàn cục/ });
    expect(within(random).getByText("—")).toBeTruthy();
    expect(within(random).getByText("IND_SAMPLE")).toBeTruthy();
    expect(vi.mocked(fetch)).toHaveBeenLastCalledWith("/api/paper-flow/demo/compare",
      expect.objectContaining({ body: JSON.stringify({ case_id: "first" }) }));
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole("main").classList.contains("paper-expanded")).toBe(true);
  });

  it("chỉ mở đáp án khi bấm và đối chiếu cả lựa chọn đúng, sai và hòa hạng", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "So sánh 9 phương pháp" }));
    const dialog = await screen.findByRole("dialog");
    const table = await within(dialog).findByRole("table");
    expect(vi.mocked(fetch).mock.calls.some(([url]) => url === "/api/explorer/reveal")).toBe(false);
    expect(within(table).queryByText("Đối chiếu")).toBeNull();

    vi.mocked(fetch).mockResolvedValueOnce(ok({
      target: "MASK_T", identified: "IND_A", name: "Tên thử nghiệm",
    }) as Response);
    fireEvent.click(within(dialog).getByRole("button", { name: "Hiện đáp án cục bộ" }));
    expect(vi.mocked(fetch)).toHaveBeenLastCalledWith("/api/explorer/reveal", expect.objectContaining({
      method: "POST",
      cache: "no-store",
      body: JSON.stringify({ dataset: "fb15k_237", corpus: "15", target: "MASK_T", method: "resource_allocation" }),
    }));
    const answer = await within(dialog).findByRole("status");
    expect(within(answer).getByText("IND_A")).toBeTruthy();
    expect(screen.queryByText("Tên thử nghiệm")).toBeNull();
    expect(within(table).getByText("Đối chiếu")).toBeTruthy();
    expect(within(table).getAllByText("Đúng")).toHaveLength(7);
    expect(within(table).getAllByText("Sai")).toHaveLength(1);
    const tied = within(table).getByRole("row", { name: /Quan hệ|Relation Path/ });
    expect(within(tied).getAllByText("—")).toHaveLength(1);

    fireEvent.click(within(dialog).getByRole("button", { name: "Ẩn đáp án" }));
    expect(within(table).queryByText("Đối chiếu")).toBeNull();
    expect(within(dialog).queryByRole("status")).toBeNull();
  });

  it("ghi rõ khi đáp án nằm ngoài các cột đang xem và xóa đáp án khi rời bước chạy", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "So sánh 9 phương pháp" }));
    const dialog = await screen.findByRole("dialog");
    const table = await within(dialog).findByRole("table");
    vi.mocked(fetch).mockResolvedValueOnce(ok({ target: "MASK_T", identified: "IND_SAMPLE" }) as Response);
    fireEvent.click(within(dialog).getByRole("button", { name: "Hiện đáp án cục bộ" }));
    const answer = await within(dialog).findByRole("status");
    expect(within(answer).getByText("Ứng viên đúng nằm ngoài các cột điểm đang hiển thị.")).toBeTruthy();
    expect(within(table).getAllByText("Đúng")).toHaveLength(1);
    fireEvent.click(within(dialog).getByRole("button", { name: "Đóng bảng so sánh" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Ứng viên đúng nằm ngoài đồ thị đang xem.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Quay lại" }));
    expect(screen.queryByText("Đáp án cục bộ")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Chạy thuật toán/ }));
    expect(screen.queryByText("Đáp án cục bộ")).toBeNull();
  });

  it("hiện vòng lặp và phép tính PageRank từ khối lượng nhận vào", async () => {
    const play = await openRun();
    const frames = [
      { iteration: 1, mass: { IND_A: 0 }, incoming: { IND_A: 0 } },
      { iteration: 2, mass: { IND_A: 0.17 }, incoming: { IND_A: 0.2 } },
    ];
    vi.mocked(fetch).mockResolvedValueOnce(ok({ final: result.final, frames, alpha: 0.85 }) as Response);
    fireEvent.change(screen.getByLabelText("Thuật toán"), { target: { value: "ppr_pagerank" } });
    fireEvent.click(play);
    const slider = await screen.findByRole("slider");
    fireEvent.change(slider, { target: { value: "2" } });
    expect(screen.getByText("Vòng 2 / 2")).toBeTruthy();
    expect(screen.getByText(/0,85 × 0,2\s*≈ 0,17/)).toBeTruthy();
  });

  it("tách bộ chọn đối chứng và trình diễn tập bốc toàn cục bằng sơ đồ", async () => {
    await openRun();
    expect(within(screen.getByLabelText("Thuật toán")).getAllByRole("option")).toHaveLength(6);
    expect(screen.queryByText("Relation Path")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "3 baseline đối chứng" }));
    expect(within(screen.getByLabelText("Phương pháp đối chứng")).getAllByRole("option")).toHaveLength(3);
    expect(screen.queryByTestId("canvas")).toBeNull();
    const diagram = screen.getByRole("region", { name: "Quy trình lấy mẫu toàn cục" });
    const final = { prediction: "IND_SAMPLE", population: 4699 };
    vi.mocked(fetch).mockResolvedValueOnce(ok({ final, steps: [{ population: 4699 }], seed: 4242 }) as Response);
    fireEvent.click(screen.getByRole("button", { name: "Phát" }));
    const slider = await screen.findByRole("slider");
    expect(within(diagram).getByText("4.699 ứng viên")).toBeTruthy();
    expect(within(diagram).queryByText("IND_SAMPLE")).toBeNull();
    fireEvent.change(slider, { target: { value: "1" } });
    expect(within(diagram).getByText("IND_SAMPLE")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "6 chỉ số cấu trúc" }));
    expect(screen.getByTestId("canvas")).toBeTruthy();
    expect(screen.queryByText("IND_SAMPLE")).toBeNull();
  });

  it("phát mẫu ngẫu nhiên hai bước cùng quy mô tập chọn", async () => {
    await openRun();
    fireEvent.click(screen.getByRole("button", { name: "3 baseline đối chứng" }));
    const final = { prediction: "IND_SAMPLE", population: 51 };
    vi.mocked(fetch).mockResolvedValueOnce(ok({ final, steps: [{ population: 51 }], seed: 4242 }) as Response);
    fireEvent.change(screen.getByLabelText("Phương pháp đối chứng"), { target: { value: "random_2hop" } });
    expect(screen.getByTestId("canvas")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Phát" }));
    const slider = await screen.findByRole("slider");
    fireEvent.change(slider, { target: { value: "1" } });
    expect(screen.getByText("Mẫu bốc: IND_SAMPLE")).toBeTruthy();
    expect(screen.getByText(/Seed 4242.*1\/51/)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("đổi ca, trở về bước đầu và gửi đúng mã ca khi phát", async () => {
    const play = await openRun();
    fireEvent.click(play);
    await screen.findByRole("slider");
    fireEvent.change(screen.getByLabelText("Ca minh họa"), { target: { value: "second" } });
    await screen.findByRole("button", { name: "Xem over-masking" });
    expect(screen.queryByRole("slider")).toBeNull();
    expect(vi.mocked(fetch).mock.calls.some(([url]) => url === "/api/paper-flow/demo?case_id=second")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: /Chạy thuật toán/ }));
    fireEvent.click(screen.getByRole("button", { name: "Phát" }));
    expect(vi.mocked(fetch)).toHaveBeenLastCalledWith("/api/paper-flow/demo/run",
      expect.objectContaining({ body: JSON.stringify({ method: "common_neighbors", case_id: "second" }) }));
    await screen.findByRole("slider");
  });

  it("bỏ phản hồi cũ khi đổi thuật toán lúc máy chủ đang tính", async () => {
    const play = await openRun();
    let respond!: (r: Response) => void;
    vi.mocked(fetch).mockImplementationOnce(() => new Promise((resolve) => { respond = resolve; }));
    fireEvent.click(play);
    expect(screen.getByText("Đang tính…")).toBeTruthy();
    const signal = vi.mocked(fetch).mock.calls.at(-1)?.[1]?.signal;
    fireEvent.change(screen.getByLabelText("Thuật toán"), { target: { value: "jaccard" } });
    expect(signal?.aborted).toBe(true);
    respond(ok(result) as Response);
    await waitFor(() => expect(screen.getByRole("button", { name: "Phát" })).toBeTruthy());
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it.each(["/", "/audit", "/explorer"])("giữ trang chuyển tiếp %s", (path) => {
    window.history.replaceState({}, "", path);
    render(<App />);
    expect(screen.getByRole("heading", { name: "Màn này đang được làm lại" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /Mở Luồng bài báo/ }).getAttribute("href")).toBe("/paper");
  });
});
