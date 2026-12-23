import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PersonDetail } from "./api";
import AdminAccounts from "./AdminAccounts";
import AdminDashboard from "./AdminDashboard";
import AdminLog from "./AdminLog";
import AdminRun from "./AdminRun";
import { elements } from "./EvidenceGraph";
import { installMemoryStorage } from "./testStorage";

// Cytoscape cần canvas, jsdom không có: thay đồ thị bằng một khối ghi lại dữ liệu nhận được.
vi.mock("./EvidenceGraph", async (importOriginal) => ({
  ...await importOriginal<typeof import("./EvidenceGraph")>(),
  default: ({ detail, reveal }: { detail: PersonDetail; reveal: boolean }) => (
    <div data-testid="evidence">{detail.target} · {detail.graph.candidates.map((c) => `${c.label}${reveal && c.truth ? "✓" : ""}`).join(", ")}</div>
  ),
}));

const ADMIN = { email: "admin", name: "Admin", dept: "Admin", role: "admin" };
const RUN_ID = "a".repeat(32);
const brief = (passed: boolean, hits: number, extra = {}) => ({
  passed, result: passed ? "Đạt" : "Chưa đạt", exposed_count: hits, seconds: 1, steps: null,
  metrics: { strongest: "ppr_pagerank", hits, subjects: 600, rate: hits / 600, wilson_95: [0.08, 0.128], violations: passed ? 0 : 448,
    schema_flags: passed ? 0 : 1959, retained_ordinary_fraction: passed ? 1 : 0.879, median_relative_error: passed ? 0 : 0.071, ...extra },
});
const SUMMARY_RUN = {
  run_id: RUN_ID, created_at: "2026-12-12T09:40:00+00:00", kind: "nhay_cam",
  account: { email: "nv1", name: "Nhân viên 1", dept: "Phòng CNTT", role: "user" },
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
const CANDIDATE = "Nguyễn Minh An (NV0028)";
const structural = (method: string, hit: boolean): PersonDetail["methods"][number] => ({
  method, family: "structural", hit, prediction: hit ? CANDIDATE : null, population: null, top1: CANDIDATE, score: 0.0017,
  margin: hit ? 0.0003 : 0, ties: hit ? 1 : 3, truth: { rank: 1, score: 0.0017, tied: hit ? 0 : 2 },
});
const PERSON: PersonDetail = {
  run_id: RUN_ID, kind: "nhay_cam", stage: "audit", target: "ANO_00022", strongest: "ppr_pagerank", exposed: true, candidates: 600,
  note: "Điểm và độ chênh không phải xác suất.",
  graph: { target: "ANO_00022", sensitive: [{ relation: "salary_band", value: "SALARY_BAND_03" }], more_values: 0, own_values: 3,
    values: [{ id: "PROJ_34", type: "project", degree: 37, relations: ["works_on_project"], named: 25, masked: 11 }],
    candidates: [{ label: CANDIDATE, score: 0.0017, rank: 1, in_top: true, truth: true, links: [0] },
      { label: "Trần Minh Bình (NV0320)", score: 0.0013, rank: 2, in_top: true, truth: false, links: [0] }],
    other_candidates: [{ label: "Lê Diệu Trâm (NV0083)", score: 0.0011, rank: 8, links: [0] }],
    other_keys: [{ id: "ANO_00226", links: [0] }] },
  methods: [structural("common_neighbors", false), structural("ppr_pagerank", true),
    { method: "random_global", family: "control", hit: false, prediction: "Lê Minh Chi (NV0400)", population: 600, top1: null, score: null, margin: null, ties: null, truth: null }],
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
  it("quản lý tài khoản: xem kiểm định theo nhân viên và khóa đăng nhập", async () => {
    const employee = { ...SUMMARY_RUN.account, active: true };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      const bodies: Record<string, unknown> = {
        "/api/gateway/me": ADMIN,
        "/api/gateway/admin/accounts": { accounts: [{ ...ADMIN, active: true }, employee], editable: true },
        "/api/gateway/admin/runs?account=nv1": { runs: [SUMMARY_RUN] },
        "/api/gateway/admin/accounts/nv1": { ...employee, ...JSON.parse(String(init?.body ?? "{}")) },
      };
      return new Response(JSON.stringify(bodies[path]), { status: bodies[path] ? 200 : 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AdminAccounts />);
    fireEvent.click(await screen.findByRole("button", { name: "Xem kiểm định của Nhân viên 1" }));
    const runs = await screen.findByRole("table", { name: "Các lần kiểm định" });
    expect(within(runs).getByRole("link", { name: "Xem" }).getAttribute("href")).toBe(`/admin/run?id=${RUN_ID}`);
    expect(screen.queryByRole("button", { name: "Sửa tài khoản admin" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sửa tài khoản nv1" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Cho phép đăng nhập" }));
    fireEvent.click(screen.getByRole("button", { name: "Lưu tài khoản" }));
    expect(await screen.findByText("Đã khóa")).toBeTruthy();
    const saved = fetchMock.mock.calls.find(([url]) => url === "/api/gateway/admin/accounts/nv1");
    expect(saved?.[1]?.method).toBe("PUT");
    expect(JSON.parse(String(saved?.[1]?.body))).toEqual({ name: employee.name, dept: employee.dept, active: false, password: null });
  });

  it("tài khoản user bị chuyển về /user", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    serve({ "/api/gateway/me": { ...ADMIN, role: "user" } });
    render(<AdminLog />);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/user"));
  });

  it("dashboard lấy số từ API, có liên kết tới lần chạy và nhật ký", async () => {
    const calls = serve({
      "/api/gateway/me": ADMIN, "/api/gateway/admin/summary": SUMMARY,
      "/api/gateway/admin/exceptions": { pending: 0, exceptions: [] },
      "/api/gateway/admin/policy-requests": { pending: 1, drafting: 1, requests: [
        { run_id: "req-1", kind: "nhay_cam", created_at: "2026-12-13T09:00:00Z", status: "cho_duyet", account: "nv2", account_name: "Nhân viên 2" },
        { run_id: "req-2", kind: "nhay_cam", created_at: "2026-12-13T09:05:00Z", status: "dang_soan_nhap", account: "nv2", account_name: "Nhân viên 2" },
        { run_id: "req-3", kind: "nhay_cam", created_at: "2026-12-13T08:00:00Z", status: "bi_tu_choi", account: "nv2", account_name: "Nhân viên 2" }] },
      "/api/gateway/admin/log": { total: 1, offset: 0, limit: 8, items: [
        { at: "2026-12-12T09:41:00+00:00", account: "nv1", name: "Nhân viên 1", role: "user", action: "fix", run_id: RUN_ID, kind: "nhay_cam", result: "Đạt" }] },
    });
    render(<AdminDashboard />);
    expect(await screen.findByText("61/600 · 10,2%")).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "Loại dữ liệu" })).toBeNull();
    expect(screen.getByText("0/600 · 0,0%")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Xem" }).getAttribute("href")).toBe(`/admin/run?id=${RUN_ID}`);
    expect(await screen.findByText("Nhân viên 1 chạy Fix · Chỉ che nhạy cảm · Đạt")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Bản che hết · thang Fix (số tham khảo)" })).toBeNull();
    expect(calls).not.toContain("/api/gateway/admin/reference/full-mask-ladder");
    expect(screen.getByText("Không có yêu cầu nào đang chờ.")).toBeTruthy();
    const requests = within(screen.getByRole("region", { name: "Yêu cầu chính sách chờ duyệt" }));
    expect(requests.getByText("Chờ duyệt chính sách")).toBeTruthy();
    expect(requests.getByText("Đang soạn nháp")).toBeTruthy();
    expect(requests.getAllByRole("link").map((link) => link.getAttribute("href")))
      .toEqual(["/admin/policy-request?id=req-1", "/admin/policy-request?id=req-2"]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("hiện cột loại dữ liệu khi bảng gần đây có hai loại", async () => {
    serve({
      "/api/gateway/me": ADMIN,
      "/api/gateway/admin/summary": { ...SUMMARY, recent: [SUMMARY_RUN, { ...SUMMARY_RUN, run_id: "second", kind: "che_het" }] },
      "/api/gateway/admin/exceptions": { exceptions: [] },
      "/api/gateway/admin/policy-requests": { requests: [] },
      "/api/gateway/admin/log": { items: [] },
    });
    render(<AdminDashboard />);
    const table = within(await screen.findByRole("table"));
    expect(table.getByRole("columnheader", { name: "Loại dữ liệu" })).toBeTruthy();
    expect(table.getByRole("cell", { name: "Chỉ che nhạy cảm" })).toBeTruthy();
    expect(table.getByRole("cell", { name: "Che hết" })).toBeTruthy();
  });

  it("mở file nhân viên đã tải lên, xem nội dung và thống kê", async () => {
    window.history.pushState({}, "", `/admin/run?id=${RUN_ID}`);
    HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    const calls: string[] = [];
    const file = `/api/gateway/admin/runs/${RUN_ID}/files/ban_nhap`;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      calls.push(path);
      if (path === file) return new Response("Nguyễn Minh An\tbelongs_to_department\tDEPT_01\nANO_00022\tsalary_band\tSALARY_BAND_03\n");
      const body = path === "/api/gateway/me" ? ADMIN : { ...DETAIL, uploaded_files: { ban_nhap: { name: "ban_nhap.tsv", bytes: 460888 } } };
      return new Response(JSON.stringify(body));
    }));
    render(<AdminRun />);
    const open = await screen.findByRole("button", { name: /File cần kiểm định/ });
    expect(calls).not.toContain(file);
    fireEvent.click(open);
    expect(await screen.findByText("Nguyễn Minh An")).toBeTruthy();
    expect(screen.getByText("Dòng gắn mã ANO_")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Số dòng theo quan hệ" })).toBeTruthy();
    expect(calls.filter((path) => path === file)).toHaveLength(1);
  });

  it("bấm một mã mới tải dự đoán của từng phương pháp và có thể đánh dấu đáp án trên đồ thị", async () => {
    window.history.pushState({}, "", `/admin/run?id=${RUN_ID}`);
    const calls = serve({
      "/api/gateway/me": ADMIN, [`/api/gateway/admin/runs/${RUN_ID}`]: DETAIL,
      [`/api/gateway/admin/runs/${RUN_ID}/people/ANO_00022`]: PERSON,
    });
    render(<AdminRun />);
    expect(await screen.findByText(/Chi tiết kiểm định · Nhân viên 1/)).toBeTruthy();
    const totals = screen.getByRole("table", { name: "Điểm tổng 9 phương pháp" });
    expect(within(totals).getAllByRole("columnheader").map((cell) => cell.textContent))
      .toEqual(["Phương pháp", "Trước Fix · đúng", "Sau Fix · đúng"]);
    expect(within(totals).getByText("61 (10,2%)")).toBeTruthy();
    expect(calls.some((path) => path.includes("/people/"))).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "ANO_00022" }));
    expect(await screen.findByTestId("evidence")).toBeTruthy();
    expect(calls.filter((path) => path.includes("/people/"))).toEqual([`/api/gateway/admin/runs/${RUN_ID}/people/ANO_00022?stage=audit`]);
    const table = screen.getByRole("table", { name: "Điểm 9 phương pháp cho ANO_00022" });
    expect(table.closest(".gw-evidence-layout")).toBeNull();
    expect(within(table).queryByText("Ẩn")).toBeNull();
    const tied = within(within(table).getByRole("row", { name: /Common Neighbors/ }));
    expect(tied.getByText("Hòa điểm (3 ứng viên)")).toBeTruthy();
    expect(tied.getByText("Không dự đoán")).toBeTruthy();
    const ppr = within(within(table).getByRole("row", { name: /Personalized PageRank/ }));
    expect(ppr.getByText(CANDIDATE)).toBeTruthy();
    expect(ppr.getByText("Đúng")).toBeTruthy();
    expect(ppr.getByText("1")).toBeTruthy();
    const random = within(within(table).getByRole("row", { name: /Ngẫu nhiên toàn cục/ }));
    expect(random.getByText("Lê Minh Chi (NV0400)")).toBeTruthy();
    expect(random.getByText("Chọn ngẫu nhiên trong 600 ứng viên")).toBeTruthy();
    expect(random.getByText("Sai")).toBeTruthy();
    expect(screen.getByTestId("evidence").textContent).not.toContain("✓");

    fireEvent.click(screen.getByRole("button", { name: "Hiện đáp án trên đồ thị" }));
    expect(screen.getByTestId("evidence").textContent).toContain(`${CANDIDATE}✓`);
    expect(elements(PERSON, true).find((element) => element.data.id === "c0")?.data.label).toContain(CANDIDATE);
    expect(screen.getByText(/Hiện thêm 1 ứng viên khác và 1 mã ẩn danh khác/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Sau Fix" }));
    expect(screen.queryByTestId("evidence")).toBeNull();
    expect(screen.getByText("Không có mã nào bị nối đúng.")).toBeTruthy();
  });

  it("nhật ký có phân trang", async () => {
    const items = Array.from({ length: 50 }, (_, index) => ({ at: "2026-12-12T09:00:00+00:00", account: "nv1",
      name: "Nhân viên 1", role: "user", action: "login", run_id: null, index }));
    const calls = serve({ "/api/gateway/me": ADMIN, "/api/gateway/admin/log": { total: 120, offset: 0, limit: 50, items } });
    render(<AdminLog />);
    expect(await screen.findByText("120 dòng")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mới hơn" })).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByRole("button", { name: "Cũ hơn" }));
    await waitFor(() => expect(calls).toContain("/api/gateway/admin/log?offset=50&limit=50"));
  });
});

describe("Đồ thị bằng chứng", () => {
  const classesOf = (detail: PersonDetail, reveal: boolean, id: string) =>
    elements(detail, reveal).find((element) => element.data.id === id)?.classes;

  it("vẽ thêm ứng viên khác và mã ẩn danh khác nối với giá trị chung", () => {
    const shown = elements(PERSON, false);
    expect(shown.find((element) => element.data.id === "o0")?.data.label).toContain("Lê Diệu Trâm (NV0083)\nhạng 8");
    expect(shown.find((element) => element.data.id === "k0")?.data.label).toBe("ANO_00226");
    expect(shown.some((element) => element.data.source === "k0" && element.data.target === "v0")).toBe(true);
    expect(shown.some((element) => element.data.source === "v0" && element.data.target === "o0")).toBe(true);
    expect(shown.find((element) => element.data.id === "v0")?.data.label).toBe("Dự án · PROJ_34\n25 node tên · 11 mã ẩn danh");
  });

  it("ứng viên đúng ngoài top-5 trông như ứng viên khác cho tới khi hiện đáp án", () => {
    const outside: PersonDetail = { ...PERSON, graph: { ...PERSON.graph, candidates: [
      ...PERSON.graph.candidates.map((cand) => ({ ...cand, truth: false })),
      { label: "Phạm Thu Hà (NV0101)", score: 0.0009, rank: 12, in_top: false, truth: true, links: [0] },
    ] } };
    expect(classesOf(outside, false, "c2")).toBe(classesOf(outside, false, "o0"));
    expect(elements(outside, false).find((element) => element.data.id === "c2")?.data.label).not.toContain("✓");
    expect(classesOf(outside, true, "c2")).toContain("truth");
  });
});
