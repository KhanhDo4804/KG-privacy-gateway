import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";
import { companyScene } from "./companyModel";
import { optionLabel, queriesUsing, valueLabel, type DealGraph } from "./dealModel";
import { palette } from "./model";

vi.mock("./Scene", () => ({
  default: ({ view }: { view: { ids: Set<string> } }) => <div data-testid="company-canvas">{[...view.ids].join(",")}</div>,
}));

const methodNames = ["common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank",
  "random_global", "random_2hop", "relation_path"];
const queries = ["headcount_by_department", "headcount_by_department_skill"];

function cell(hits: number, control: number, statuses: ("exact" | "coarse" | "lost")[] = ["exact", "exact"]) {
  const exploitation = hits <= control;
  const usable = !statuses.includes("lost");
  return {
    subjects: 600, candidates: 2091, violations: hits * 2, strongest: "jaccard", control: "random_2hop",
    control_expected: control, excess: hits - control,
    methods: Object.fromEntries(methodNames.map((name) => [name, {
      hits: name === "jaccard" ? hits : 0, answered: 500, rho: (name === "jaccard" ? hits : 0) / 600, wilson_95: [0, 0.1],
      coverage: 0.8, precision: 0.3, mrr: 0.3, sensitive_facts_disclosed: name === "jaccard" ? hits + 50 : 0,
    }])),
    utility: { ordinary_facts: 100, exact_ordinary_facts: 90, retained_ordinary_fraction: 0.9, median_relative_error: 0,
               queries: queries.map((query, index) => ({ query, status: statuses[index], median_relative_error: statuses[index] === "exact" ? 0 : null })) },
    checks: { exploitation, queries: usable }, technical_gate: exploitation && usable,
  };
}

function summary(passes = true) {
  const before = cell(196, 0.5);
  const after = passes ? cell(14, 17, ["exact", "coarse"]) : cell(8, 3.1, ["exact", "coarse"]);
  const exposures = { low: before, mid: before, high: before };
  return {
    version: 1, seed: 4242, level: "L2", rule: "one_intermediate_node", main_exposure: "mid",
    scope: { regular: ["has_skill", "belongs_to_department", "has_job_title"], sensitive: ["salary_band"] },
    queries, thresholds: { max_median_relative_error: 0.2 },
    public_profiles: { none: 0, low: 1648, mid: 2091, high: 2504 }, release_counts: { subjects: 600, triples: 9940 },
    cells: { none: cell(0, 0), ...exposures },
    sources: Object.fromEntries(["low", "mid", "high"].map((key) => [key, {
      subjects: 600, linked: 349, fields: [{ key: "has_skill", subjects: 297 }],
      anchors: [{ key: "SKILL_01", label: "Python", type: "skill", degree: 1128, subjects: 133 }],
      channels: [{ key: "professional", subjects: 277 }],
    }])),
    levels: { L1: { low: before, mid: cell(12, 0.5, ["exact", "lost"]), high: before }, L3: exposures },
    options: [
      { id: "remove-has_job_title", strategy: "suppress", relation: "has_job_title", changes: 600, after: cell(159, 0.5),
        raises_risk: false, reduction: 37, retained_loss: 0.07 },
      { id: "remove-reports_to", strategy: "suppress", relation: "reports_to", changes: 599, after: cell(198, 0.5),
        raises_risk: true, reduction: -2, retained_loss: 0.07 },
    ],
    ranking: ["remove-has_job_title"],
    greedy: { selected: ["remove-has_job_title", "generalize-has_skill"], stop: passes ? "technical_gate_met" : "no_option_keeps_utility",
              after: { low: after, mid: after, high: after } },
    files: { release: "a".repeat(64), release_after: "9d858b28b01e" + "0".repeat(52), public_web: { none: "", low: "", mid: "", high: "" } },
  };
}

const graph: DealGraph = {
  seed: 4242, stage: "before", focus: "ANO_1", targets: ["ANO_1", "ANO_2"], schema_flags: 0, focus_flags: 0,
  released_anchors: 3, shared_anchors: 1, profiles_sharing: 2,
  common_neighbors: [{ id: "PUB_1", label: "Lan", shared: 1 }, { id: "PUB_2", label: "Minh", shared: 1 }],
  graph: {
    nodes: [
      { id: "ANO_1", label: "ANO_1", type: "employee", role: "masked" },
      { id: "SKILL_01", label: "Python", type: "skill", role: "context" },
      { id: "BAND", label: "BAND", type: "salary_band", role: "context" },
      { id: "YEAR_RANGE_2019_2021", label: "YEAR_RANGE_2019_2021", type: "year", role: "context" },
      { id: "PUB_1", label: "Lan", type: "public_person", role: "public" },
      { id: "PUB_2", label: "Minh", type: "public_person", role: "public" },
    ],
    edges: [
      { id: "e1", source: "ANO_1", target: "SKILL_01", relation: "has_skill", label: "has_skill", misfiled: false, sensitive: false, side: "release" },
      { id: "e2", source: "ANO_1", target: "BAND", relation: "salary_band", label: "salary_band", misfiled: false, sensitive: true, side: "release" },
      { id: "e3", source: "ANO_1", target: "YEAR_RANGE_2019_2021", relation: "joined_year", label: "joined_year", misfiled: false, sensitive: false, side: "release" },
      { id: "e4", source: "PUB_1", target: "SKILL_01", relation: "has_skill", label: "has_skill", misfiled: false, sensitive: false, side: "public" },
      { id: "e5", source: "PUB_2", target: "SKILL_01", relation: "has_skill", label: "has_skill", misfiled: false, sensitive: false, side: "public" },
    ],
  },
  graph_counts: { shown_nodes: 6, shown_edges: 5, truncated: false },
};

const ok = (value: unknown) => ({ ok: true, status: 200, json: async () => value });
let current = summary();

beforeEach(() => {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  });
  window.history.replaceState({}, "", "/deal?mode=work");
  current = summary();
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const path = url.replace("/api/deal/", "");
    if (path === "seeds") return ok({ seeds: [4242] });
    if (path.startsWith("summary")) return ok(current);
    if (path.startsWith("graph")) return ok(graph);
    throw new Error("Unexpected request " + url);
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const calls = () => vi.mocked(fetch).mock.calls.map(([url, init]) => [String(url), init as RequestInit | undefined] as const);

describe("Thẩm định M&A", () => {
  it("đường dẫn M&A cũ đưa về dữ liệu đầu vào Minh Hòa", () => {
    window.history.replaceState({}, "", "/deal");
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "Hồ sơ nhân sự" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Cao" })).toBeNull();
    expect(calls()).toEqual([]);
  });
  it("nêu lý do từng trường và so sánh ba mức gửi", async () => {
    render(<App />);
    fireEvent.click(await screen.findByText("Chi tiết các trường và so sánh mức gửi"));
    expect(await screen.findByText("Trường gửi và lý do")).toBeTruthy();
    expect(screen.getAllByText(/Không có truy vấn đếm nào/).length).toBe(2);
    expect(screen.getByText("L2 · đang chọn")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Dữ liệu công ty giả định" }).getAttribute("aria-current")).toBe("page");
    const [, init] = calls().find(([url]) => url.startsWith("/api/deal/summary?seed=4242"))!;
    expect((init?.headers as Record<string, string>)["X-Mach-Role"]).toBe("steward");
  });

  it("mở bản gửi trên đồ thị với KG công khai mức vừa", async () => {
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Xem bản gửi/ }));
    expect((await screen.findByTestId("company-canvas")).textContent).toContain("ANO_1");
    expect(calls().some(([url]) => url === "/api/deal/graph?seed=4242&exposure=mid&stage=before")).toBe(true);
    expect(screen.getByText("Xếp theo số giá trị chung")).toBeTruthy();
  });

  it("chỉ Steward duyệt gói, rồi mới gửi được", async () => {
    render(<App />);
    await screen.findByText("Trường gửi và lý do");
    fireEvent.click(screen.getByRole("button", { name: /Giảm thiểu/ }));
    expect(screen.getByText("Tăng rủi ro")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Vai trò mô phỏng"), { target: { value: "auditor" } });
    await waitFor(() => expect((screen.getByRole("button", { name: /Duyệt gói thay đổi/ }) as HTMLButtonElement).disabled).toBe(true));
    fireEvent.change(screen.getByLabelText("Vai trò mô phỏng"), { target: { value: "steward" } });
    await waitFor(() => expect((screen.getByRole("button", { name: /Duyệt gói thay đổi/ }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: /Duyệt gói thay đổi/ }));
    fireEvent.click(screen.getByRole("button", { name: "Kiểm toán lại" }));
    expect(screen.queryByText("Mã băm bản sau gói")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Gửi bản đã duyệt/ }));
    expect(await screen.findByText("Đã gửi dữ liệu cho bên mua.")).toBeTruthy();
    expect(screen.queryByText("9d858b28b01e")).toBeNull();
  });

  it("không cho duyệt khi gói tốt nhất chưa đạt cổng", async () => {
    current = summary(false);
    render(<App />);
    await screen.findByText("Trường gửi và lý do");
    fireEvent.click(screen.getByRole("button", { name: /Giảm thiểu/ }));
    expect(screen.getByText(/Gói tốt nhất vẫn chưa đạt cổng/)).toBeTruthy();
    expect((screen.getByRole("button", { name: /Duyệt gói thay đổi/ }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("dealModel", () => {
  it("đọc truy vấn, nhãn thay đổi và nhãn giá trị", () => {
    expect(queriesUsing("has_skill", queries)).toEqual(["headcount_by_department_skill"]);
    expect(queriesUsing("has_job_title", queries)).toEqual([]);
    expect(optionLabel("generalize-joined_year")).toBe("Năm vào làm → khoảng 3 năm");
    expect(optionLabel("remove-has_job_title")).toBe("Bỏ trường chức danh");
    expect(valueLabel("YEAR_RANGE_2019_2021", "YEAR_RANGE_2019_2021")).toBe("2019–2021");
  });

  it("tô giá trị mà hồ sơ công khai cũng chạm tới", () => {
    const scene = companyScene(graph, "4242-before", { highlight: "shared" });
    expect(scene.frame.tints?.get("SKILL_01")).toBe(palette.anchor);
    expect(scene.frame.tints?.has("BAND")).toBe(false);
    expect(scene.candidates.sort()).toEqual(["PUB_1", "PUB_2"]);
    expect(scene.frame.colors[1]).toBe(palette.sensitive);
  });
});
