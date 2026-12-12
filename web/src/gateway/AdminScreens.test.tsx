import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LadderCell, LadderReference, PersonDetail } from "./api";
import AdminDashboard from "./AdminDashboard";
import AdminLog from "./AdminLog";
import AdminRun from "./AdminRun";
import { ladderSteps } from "./gates";
import { installMemoryStorage } from "./testStorage";

// Cytoscape cần canvas, jsdom không có: thay đồ thị bằng một khối ghi lại dữ liệu nhận được.
vi.mock("./EvidenceGraph", () => ({
  default: ({ detail, reveal }: { detail: PersonDetail; reveal: boolean }) => (
    <div data-testid="evidence">{detail.target} · {detail.graph.candidates.map((c) => `${c.label}${reveal && c.truth ? "✓" : ""}`).join(", ")}</div>
  ),
}));

const ADMIN = { email: "hoa.nguyen@minhhoa.test", name: "Hoa Nguyễn", dept: "Bảo vệ dữ liệu", role: "admin" };
const RUN_ID = "a".repeat(32);
const brief = (passed: boolean, hits: number, extra = {}) => ({
  passed, result: passed ? "Đạt" : "Chưa đạt", exposed_count: hits, seconds: 1, steps: null,
  metrics: { strongest: "ppr_pagerank", hits, subjects: 600, rate: hits / 600, wilson_95: [0.08, 0.128], violations: passed ? 0 : 448,
    schema_flags: passed ? 0 : 1959, retained_ordinary_fraction: passed ? 1 : 0.879, median_relative_error: passed ? 0 : 0.071, ...extra },
});
const SUMMARY_RUN = {
  run_id: RUN_ID, created_at: "2026-12-12T09:40:00+00:00", kind: "nhay_cam",
  account: { email: "lan.tran@minhhoa.test", name: "Lan Trần", dept: "Phòng CNTT", role: "user" },
  status: "fix_passed", audit: brief(false, 61), fix: brief(true, 0), exports: 0, last_export: null,
};
const empty = { exported: 0, fix_passed: 0, fix_failed: 0, waiting_fix: 0, audit_passed: 0 };
const SUMMARY = {
  runs: 1, accounts: 1, recent: [SUMMARY_RUN], settings: { threshold: 0.09, seed: 4242, exposure: "mid", two_key: "v3_3" },
  by_kind: {
    nhay_cam: { runs: 1, passed: 1, failed: 0, audit_passed: 0, fixed: 1, exported: 0, status: { ...empty, fix_passed: 1 } },
    che_het: { runs: 0, passed: 0, failed: 0, audit_passed: 0, fixed: 0, exported: 0, status: empty },
  },
};
const methods = (hits: Record<string, number>) => Object.fromEntries(
  ["common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank", "random_global", "random_2hop", "relation_path"]
    .map((name) => [name, { hits: hits[name] ?? 1, answered: 600, rho: (hits[name] ?? 1) / 600, wilson_95: null, mrr: 0.05 }]));
const DETAIL = {
  ...SUMMARY_RUN, settings: { seed: 4242, exposure: "mid", two_key: "v3_3", corpus_label: "15", threshold: 0.09 },
  files: { "ban_nhap.tsv": { bytes: 460888 } },
  audit: { ...brief(false, 61), reasons: ["Còn 448 vi phạm luật một node trung gian (phải là 0)."], exposed: ["ANO_00022", "ANO_00026"],
    methods: methods({ ppr_pagerank: 61 }), reference_random_2hop: null, at: null },
  fix: { ...brief(true, 0), reasons: [], exposed: [], methods: methods({ ppr_pagerank: 0 }), reference_random_2hop: null, at: null,
    steps: [{ step: "relabel", label: "Chuyển fact thường về node có tên", changed: 1959, passed: true, metrics: {} }] },
};
const structural = (method: string, hit: boolean) => ({
  method, family: "structural", hit, prediction: hit ? "NV0028" : null, population: null, top1: "NV0028", score: 0.0017,
  margin: hit ? 0.0003 : 0, ties: hit ? 1 : 3, truth: { rank: 1, score: 0.0017, tied: hit ? 0 : 2 },
});
const PERSON = {
  run_id: RUN_ID, kind: "nhay_cam", stage: "audit", target: "ANO_00022", strongest: "ppr_pagerank", exposed: true, candidates: 600,
  note: "Điểm và độ chênh không phải xác suất.",
  graph: { target: "ANO_00022", sensitive: [{ relation: "salary_band", value: "SALARY_BAND_03" }], more_values: 0, own_values: 3,
    values: [{ id: "PROJ_34", type: "project", degree: 37, relations: ["works_on_project"] }],
    candidates: [{ label: "NV0028", score: 0.0017, rank: 1, in_top: true, truth: true, links: [0] },
      { label: "NV0320", score: 0.0013, rank: 2, in_top: true, truth: false, links: [0] }] },
  methods: [structural("common_neighbors", false), structural("ppr_pagerank", true),
    { method: "random_global", family: "control", hit: false, prediction: "NV0400", population: 600, top1: null, score: null, margin: null, ties: null, truth: null }],
};
const cell = (hits: number, upper: number, coarse: number): LadderCell => ({
  hits, subjects: 600, rho: hits / 600, strongest: hits > 100 ? "jaccard" : "ppr_pagerank", wilson_95: [upper / 2, upper] as [number, number],
  queries: { exact: 9 - coarse, coarse, lost: 0 }, retained_ordinary_fraction: 0.5,
  percent_gate: { passed: upper <= 0.09, wilson_upper: upper, lost: 0, threshold: 0.09 },
  reference_random_2hop: { control_expected: 8.4, passed: false },
});
const REFERENCE: LadderReference = {
  source: "reports/v3/full_mask_gate_percent.json", note: "Số tính sẵn của bộ demo, chỉ để tham khảo.",
  reference: { decided: "2026-12-12", threshold: 0.09, seeds: { "4242": { main_exposure: "mid", stop: "generalize", cells: {
    original: { mid: cell(196, 0.365, 0) }, generalize: { mid: cell(25, 0.061, 3) }, rare_values: { mid: cell(22, 0.055, 3) },
  } } } },
};

function serve(routes: Record<string, unknown>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    calls.push(path);
    const key = Object.keys(routes).find((route) => path === route || path.startsWith(`${route}?`));
    return key ? new Response(JSON.stringify(routes[key]), { status: 200 }) : new Response(JSON.stringify({ detail: "Không tìm thấy." }), { status: 404 });
  }));
  return calls;
}

beforeEach(() => { installMemoryStorage(); window.history.pushState({}, "", "/admin"); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("Cổng admin nối API", () => {
  it("tài khoản user bị chuyển về /user", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    serve({ "/api/gateway/me": { ...ADMIN, role: "user" } });
    render(<AdminLog />);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/user"));
  });

  it("dashboard lấy số từ API, có liên kết tới lần chạy và nhật ký", async () => {
    serve({
      "/api/gateway/me": ADMIN, "/api/gateway/admin/summary": SUMMARY, "/api/gateway/admin/reference/full-mask-ladder": REFERENCE,
      "/api/gateway/admin/exceptions": { pending: 0, exceptions: [] },
      "/api/gateway/admin/log": { total: 1, offset: 0, limit: 8, items: [
        { at: "2026-12-12T09:41:00+00:00", account: "lan.tran@minhhoa.test", name: "Lan Trần", role: "user", action: "fix", run_id: RUN_ID, kind: "nhay_cam", result: "Đạt" }] },
    });
    render(<AdminDashboard />);
    expect(await screen.findByText("61/600 · 10,2%")).toBeTruthy();
    expect(screen.getByText("0/600 · 0,0%")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Xem" }).getAttribute("href")).toBe(`/admin/run?id=${RUN_ID}`);
    expect(await screen.findByText("Lan Trần chạy Fix · Chỉ che nhạy cảm · Đạt")).toBeTruthy();
    expect(await screen.findByText("thang dừng ở đây")).toBeTruthy();
    expect(screen.getByText(/chỉ để tham khảo/)).toBeTruthy();
    expect(screen.getByText("Không có yêu cầu nào đang chờ.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("chi tiết lần chạy: bấm một mã mới tải bằng chứng, đáp án ẩn tới khi bấm hiện", async () => {
    window.history.pushState({}, "", `/admin/run?id=${RUN_ID}`);
    const calls = serve({
      "/api/gateway/me": ADMIN, [`/api/gateway/admin/runs/${RUN_ID}`]: DETAIL,
      [`/api/gateway/admin/runs/${RUN_ID}/people/ANO_00022`]: PERSON,
    });
    render(<AdminRun />);
    expect(await screen.findByText(/Chi tiết kiểm định · Lan Trần/)).toBeTruthy();
    const totals = screen.getByRole("table", { name: "Điểm tổng 9 phương pháp" });
    expect(within(totals).getByText("61 (10,2%)")).toBeTruthy();
    expect(calls.some((path) => path.includes("/people/"))).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "ANO_00022" }));
    expect(await screen.findByTestId("evidence")).toBeTruthy();
    expect(calls.filter((path) => path.includes("/people/"))).toEqual([`/api/gateway/admin/runs/${RUN_ID}/people/ANO_00022?stage=audit`]);
    const table = screen.getByRole("table", { name: "Điểm 9 phương pháp cho ANO_00022" });
    expect(within(table).getAllByText("Ẩn").length).toBeGreaterThan(0);
    expect(within(table).getByText("Hòa điểm (3 ứng viên)")).toBeTruthy();
    expect(within(table).getByText("Bốc ngẫu nhiên trong 600")).toBeTruthy();
    expect(screen.getByTestId("evidence").textContent).not.toContain("✓");

    fireEvent.click(screen.getByRole("button", { name: "Hiện đáp án cục bộ" }));
    expect(within(table).getByText("Đúng")).toBeTruthy();
    expect(screen.getByTestId("evidence").textContent).toContain("NV0028✓");

    fireEvent.click(screen.getByRole("button", { name: "Sau Fix" }));
    expect(screen.queryByTestId("evidence")).toBeNull();
    expect(screen.getByText("Không có mã nào bị nối đúng.")).toBeTruthy();
  });

  it("nhật ký có phân trang", async () => {
    const items = Array.from({ length: 50 }, (_, index) => ({ at: "2026-12-12T09:00:00+00:00", account: "lan.tran@minhhoa.test",
      name: "Lan Trần", role: "user", action: "login", run_id: null, index }));
    const calls = serve({ "/api/gateway/me": ADMIN, "/api/gateway/admin/log": { total: 120, offset: 0, limit: 50, items } });
    render(<AdminLog />);
    expect(await screen.findByText("120 dòng")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mới hơn" })).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByRole("button", { name: "Cũ hơn" }));
    await waitFor(() => expect(calls).toContain("/api/gateway/admin/log?offset=50&limit=50"));
  });

  it("đổi số tham khảo thành các bước của thang", () => {
    const steps = ladderSteps(REFERENCE.reference, "4242", "mid");
    expect(steps.map((step) => [step.step, step.hits, step.upper])).toEqual([["original", 196, 0.365], ["generalize", 25, 0.061], ["rare_values", 22, 0.055]]);
    expect(steps[1].strongest).toBe("Personalized PageRank");
    expect(ladderSteps(REFERENCE.reference, "7", "mid")).toEqual([]);
  });
});
