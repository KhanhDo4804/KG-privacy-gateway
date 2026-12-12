import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PublicKgView } from "./api";
import AdminDashboard from "./AdminDashboard";
import AdminPolicy from "./AdminPolicy";
import AdminPublicKG from "./AdminPublicKG";
import PolicyView from "./PolicyView";
import { installMemoryStorage } from "./testStorage";

// Sigma cần WebGL, jsdom không có: thay đồ thị bằng một khối ghi lại đồ thị con nhận được.
vi.mock("./PublicKgGraph", () => ({
  PERSON_TYPE: "public_person",
  NODE_COLORS: { public_person: "#5EEAD4" },
  default: ({ subgraph }: { subgraph: PublicKgView["subgraph"] }) => (
    <div data-testid="kg">{subgraph.focus} · {subgraph.nodes.map((node) => node.label).join(", ")}</div>
  ),
}));

const ADMIN = { email: "hoa.nguyen@minhhoa.test", name: "Hoa Nguyễn", dept: "Bảo vệ dữ liệu", role: "admin" };
const row = (quan_he: string, loai: string, nguoi_ngoai_biet: string, kieu_dau = "employee", kieu_duoi = "value", chieu_xuoi = "") =>
  ({ quan_he, loai, nguoi_ngoai_biet, kieu_dau, kieu_duoi, chieu_xuoi });
const RELATIONS = {
  nhay_cam: [row("belongs_to_department", "thuong", "co", "employee", "department"),
    row("department_has_member", "thuong", "khong", "department", "employee", "belongs_to_department"),
    row("salary_band", "nhay_cam", "khong"), row("skill_in_group", "danh_muc", "khong", "skill", "skill_group")],
  che_het: [row("has_skill", "thuong", "co", "employee", "skill"), row("salary_band", "nhay_cam", "khong")],
};
const POLICY = {
  version: 1, threshold: 0.09, threshold_max: 0.09, updated_at: "2026-12-12", updated_by: null,
  editable: { loai: ["thuong", "nhay_cam", "danh_muc"] }, relations: RELATIONS, history: [],
};

type Route = (init?: RequestInit) => { status?: number; body: unknown };
function serve(routes: Record<string, Route>) {
  const calls: { path: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    calls.push({ path, init });
    const key = Object.keys(routes).find((route) => path === route || path.startsWith(`${route}?`));
    if (!key) return new Response(JSON.stringify({ detail: "Không tìm thấy." }), { status: 404 });
    const { status = 200, body } = routes[key](init);
    return new Response(JSON.stringify(body), { status });
  }));
  return calls;
}
const ok = (body: unknown): Route => () => ({ body });

beforeEach(() => { installMemoryStorage(); window.history.pushState({}, "", "/admin"); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("Chính sách qua API", () => {
  it("chặn ngưỡng lỏng hơn 9%, gửi đúng thay đổi và hiện phiên bản mới", async () => {
    let saved = false;
    const calls = serve({
      "/api/gateway/me": ok(ADMIN),
      "/api/gateway/admin/policy": (init) => {
        if (init?.method === "PUT") {
          saved = true;
          return { body: { ...POLICY, version: 2, threshold: 0.06, changes: [
            { field: "threshold", old: 0.09, new: 0.06, text: "Ngưỡng bản che hết 9,0% → 6,0%" },
            { field: "relation", kind: "nhay_cam", quan_he: "belongs_to_department", cot: "loai", old: "thuong", new: "nhay_cam",
              text: "nhay_cam · belongs_to_department · loai: thuong → nhay_cam" }] } };
        }
        return { body: saved ? { ...POLICY, version: 2, threshold: 0.06, history: [{ at: "2026-12-12T10:00:00+00:00", account: ADMIN.email,
          name: ADMIN.name, role: "admin", action: "policy_change", run_id: null, version_from: 1, version_to: 2,
          changes: ["Ngưỡng bản che hết 9,0% → 6,0%"] }] } : POLICY };
      },
    });
    render(<AdminPolicy />);
    const input = await screen.findByLabelText(/Ngưỡng cận trên/);
    expect((input as HTMLInputElement).value).toBe("9");
    expect(screen.getByText(/EMA Policy 0070 và Health Canada PRCI/)).toBeTruthy();
    const save = screen.getByRole("button", { name: "Lưu thành v2" });
    expect(save).toHaveProperty("disabled", true);

    fireEvent.change(input, { target: { value: "12" } });
    expect(screen.getByRole("alert").textContent).toContain("không vượt 9%");
    expect(save).toHaveProperty("disabled", true);

    fireEvent.change(input, { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Loại của belongs_to_department"), { target: { value: "nhay_cam" } });
    // Cột người ngoài biết chỉ để xem: không có ô chọn, có ghi chú.
    expect(screen.queryByLabelText("Người ngoài biết belongs_to_department")).toBeNull();
    expect(screen.getByText(/mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, chưa đổi theo cột này/)).toBeTruthy();
    // Chiều ngược không có ô chọn loại: luôn theo chiều xuôi.
    expect(screen.queryByLabelText("Loại của department_has_member")).toBeNull();
    const pending = screen.getByRole("region", { name: "Thay đổi chưa lưu" });
    expect(within(pending).getByText("Ngưỡng bản che hết 9,0% → 6,0%")).toBeTruthy();
    fireEvent.click(save);

    expect(await screen.findByText(/Đã lưu chính sách v2/)).toBeTruthy();
    const put = calls.find((call) => call.init?.method === "PUT")!;
    expect(JSON.parse(String(put.init!.body))).toEqual({
      version: 1, threshold: 0.06, relations: { nhay_cam: [{ quan_he: "belongs_to_department", loai: "nhay_cam" }] },
    });
    expect(await screen.findByRole("button", { name: "Lưu thành v3" })).toBeTruthy();
    expect(screen.getByText("v1 → v2")).toBeTruthy();
    expect(window.localStorage.length).toBe(0);
  });

  it("đổi loại của chiều xuôi thì chiều ngược đi theo trên màn", async () => {
    serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok(POLICY) });
    render(<AdminPolicy />);
    fireEvent.change(await screen.findByLabelText("Loại của belongs_to_department"), { target: { value: "nhay_cam" } });
    const sensitive = screen.getByRole("heading", { name: /Quan hệ nhạy cảm/ });
    expect(sensitive.textContent).toContain("· 3");
  });

  it("nhân viên xem chính sách hiện hành, chỉ đọc", async () => {
    serve({ "/api/gateway/policy": ok({ ...POLICY, version: 2, threshold: 0.06 }) });
    render(<PolicyView id="p" kind="nhay_cam" onClose={() => {}} />);
    expect(await screen.findByText("Chính sách hiện hành · v2")).toBeTruthy();
    expect(screen.getByText(/mạnh nhất\) ≤ 6,0%/)).toBeTruthy();
    expect(screen.getByText("Dải lương")).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByRole("link", { name: "Tải quan_he.csv" }).getAttribute("href")).toBe("/api/gateway/policy/nhay_cam/quan_he.csv");
  });
});

describe("Ngoại lệ trên dashboard", () => {
  it("duyệt kèm ghi chú gửi đúng quyết định", async () => {
    const run = {
      run_id: "r".repeat(32), created_at: "2026-12-12T09:40:00+00:00", kind: "che_het",
      account: { email: "lan.tran@minhhoa.test", name: "Lan Trần", dept: "Phòng CNTT", role: "user" }, status: "exception_pending",
      audit: { passed: false, result: "Chưa đạt", exposed_count: 196, seconds: 4, steps: null, metrics: { hits: 196, subjects: 600, rate: 196 / 600 } },
      fix: { passed: false, result: "Chưa đạt", exposed_count: 22, seconds: 4, steps: ["generalize", "rare_values"],
        metrics: { hits: 22, subjects: 600, rate: 22 / 600, wilson_95: [0.024, 0.0549] } },
      exports: 0, last_export: null, policy_version: 2,
      exception: { status: "pending", reason: "Đối tác cần gấp", requested_at: "2026-12-12T10:00:00+00:00", account: "lan.tran@minhhoa.test",
        decided_at: null, decided_by: null, note: null },
    };
    const empty = { exported: 0, fix_passed: 0, fix_failed: 0, waiting_fix: 0, audit_passed: 0, exception_pending: 0, exception_approved: 0, exception_rejected: 0 };
    const summary = { runs: 1, accounts: 1, recent: [run], exceptions_pending: 1, settings: { threshold: 0.05, seed: 4242, exposure: "mid", two_key: "v3_3" },
      by_kind: { nhay_cam: { runs: 0, passed: 0, failed: 0, audit_passed: 0, fixed: 0, exported: 0, status: empty },
        che_het: { runs: 1, passed: 0, failed: 1, audit_passed: 0, fixed: 1, exported: 0, status: { ...empty, exception_pending: 1 } } } };
    const calls = serve({
      "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/summary": ok(summary),
      "/api/gateway/admin/log": ok({ total: 0, offset: 0, limit: 8, items: [] }),
      "/api/gateway/admin/exceptions": ok({ pending: 1, exceptions: [run] }),
      [`/api/gateway/admin/exceptions/${run.run_id}`]: (init) => {
        const body = JSON.parse(String(init?.body));
        return { body: { ...run, status: "exception_approved", exception: { ...run.exception, status: "approved", note: body.note,
          decided_by: ADMIN.email, decided_at: "2026-12-12T10:05:00+00:00" } } };
      },
    });
    render(<AdminDashboard />);
    const group = await screen.findByRole("group", { name: "Ngoại lệ của Lan Trần" });
    expect(within(group).getByText(/Đối tác cần gấp/)).toBeTruthy();
    expect(within(group).getByText(/cận trên 5,5%/)).toBeTruthy();
    fireEvent.change(within(group).getByLabelText(/Ghi chú gửi nhân viên/), { target: { value: "Chỉ gửi đối tác A" } });
    fireEvent.click(within(group).getByRole("button", { name: "Duyệt ngoại lệ" }));
    await waitFor(() => expect(screen.getByText("Không có yêu cầu nào đang chờ.")).toBeTruthy());
    const post = calls.find((call) => call.init?.method === "POST")!;
    expect(post.path).toBe(`/api/gateway/admin/exceptions/${run.run_id}`);
    expect(JSON.parse(String(post.init!.body))).toEqual({ decision: "approve", note: "Chỉ gửi đối tác A" });
  });
});

describe("KG công khai qua API", () => {
  const view = (exposure: string, focus: string, profiles: number): PublicKgView => ({
    seed: 4242, exposure: exposure as PublicKgView["exposure"], main_exposure: "mid",
    totals: { nodes: profiles + 316, edges: 13239, profiles, nodes_by_type: { public_person: profiles, skill: 66 },
      edges_by_relation: { has_skill: 4967, works_at_company: 1393 }, profiles_by_channel: { "Hồ sơ nghề nghiệp": 1477 },
      facts_by_channel: { "Hồ sơ nghề nghiệp": 11616 }, by_exposure: { low: 1648, mid: 2091, high: 2504 } },
    suggestions: [{ id: "PROV_01", label: "Hà Nội", type: "province", degree: 893 }, { id: "SKILL_01", label: "Python", type: "skill", degree: 689 }],
    subgraph: { focus, limit: 150, truncated: true, nodes: [{ id: focus, label: focus === "PROV_01" ? "Hà Nội" : "Python", type: "province", degree: 893 },
      { id: "PUB_00001", label: "PUB_00001", type: "public_person", degree: 6 }], edges: [{ source: "PUB_00001", relation: "works_in_city", target: focus }] },
  });

  it("đổi mức và node trung tâm thì tải lại từ máy chủ; không có mã NV hay SRC_", async () => {
    const calls = serve({
      "/api/gateway/me": ok(ADMIN),
      "/api/gateway/admin/public-kg": () => {
        const last = new URL(calls[calls.length - 1].path, "http://x").searchParams;
        const exposure = last.get("exposure") ?? "mid";
        return { body: view(exposure, last.get("focus") ?? "PROV_01", exposure === "high" ? 2504 : 2091) };
      },
    });
    render(<AdminPublicKG />);
    expect(await screen.findByText("2.091", { selector: "b" })).toBeTruthy();
    expect(screen.getByTestId("kg").textContent).toBe("PROV_01 · Hà Nội, PUB_00001");
    expect(screen.getByText(/cắt ở 150 node/)).toBeTruthy();
    expect(screen.getByText("Nơi làm việc (công ty)")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Cao" }));
    expect(await screen.findByText("2.504", { selector: "b" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Xem quanh"), { target: { value: "SKILL_01" } });
    await waitFor(() => expect(screen.getByTestId("kg").textContent).toContain("SKILL_01"));
    expect(calls.map((call) => call.path).filter((path) => path.includes("public-kg"))).toEqual([
      "/api/gateway/admin/public-kg", "/api/gateway/admin/public-kg?exposure=high",
      "/api/gateway/admin/public-kg?exposure=high&focus=SKILL_01",
    ]);
    expect(document.body.textContent ?? "").not.toMatch(/NV\d{4}|SRC_/);
  });
});
