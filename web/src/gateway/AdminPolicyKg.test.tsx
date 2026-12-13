import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminDashboard from "./AdminDashboard";
import AdminPolicy from "./AdminPolicy";
import PolicyView from "./PolicyView";
import { installMemoryStorage } from "./testStorage";

const ADMIN = { email: "admin", name: "Admin", dept: "Bảo vệ dữ liệu", role: "admin" };
const row = (quan_he: string, loai: string, nguoi_ngoai_biet: string, kieu_dau = "employee", kieu_duoi = "value", chieu_xuoi = "") =>
  ({ quan_he, loai, nguoi_ngoai_biet, kieu_dau, kieu_duoi, chieu_xuoi });
const RELATIONS = {
  nhay_cam: [row("belongs_to_department", "thuong", "co", "employee", "department"),
    row("department_has_member", "thuong", "khong", "department", "employee", "belongs_to_department"),
    row("salary_band", "nhay_cam", "khong"), row("skill_in_group", "danh_muc", "khong", "skill", "skill_group")],
  che_het: [row("has_skill", "thuong", "co", "employee", "skill"), row("salary_band", "nhay_cam", "khong"),
    row("skill_in_group", "danh_muc", "khong", "skill", "skill_group")],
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
  it("lưu loại quan hệ theo cặp và hiện phiên bản mới", async () => {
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
    const save = await screen.findByRole("button", { name: "Lưu thành v2" });
    expect(save).toHaveProperty("disabled", true);
    expect(screen.queryByLabelText(/Ngưỡng cận trên/)).toBeNull();
    const paired = screen.getByRole("combobox", { name: "Loại của department_has_member" });
    expect(within(paired).getAllByRole("option").map((option) => option.textContent)).toEqual(["Thường", "Nhạy cảm", "Danh mục"]);
    fireEvent.change(paired, { target: { value: "nhay_cam" } });
    expect(screen.getByLabelText("Loại của belongs_to_department")).toHaveProperty("value", "nhay_cam");
    expect(screen.queryByRole("columnheader", { name: "Người ngoài biết (chỉ xem)" })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Chiều xuôi" })).toBeNull();
    const pending = screen.getByRole("region", { name: "Thay đổi chưa lưu" });
    expect(within(pending).getByText(/belongs_to_department/)).toBeTruthy();
    fireEvent.click(save);

    expect(await screen.findByText(/Đã lưu chính sách v2/)).toBeTruthy();
    const put = calls.find((call) => call.init?.method === "PUT")!;
    expect(JSON.parse(String(put.init!.body))).toEqual({
      version: 1, relations: { nhay_cam: [{ quan_he: "belongs_to_department", loai: "nhay_cam" }] },
    });
    expect(await screen.findByRole("button", { name: "Lưu thành v3" })).toBeTruthy();
    expect(screen.getByText("v1 → v2")).toBeTruthy();
    expect(window.localStorage.length).toBe(0);
  });

  it("đổi loại của một quan hệ thì cả cặp chuyển nhóm và hiện cùng giá trị", async () => {
    serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok(POLICY) });
    render(<AdminPolicy />);
    fireEvent.change(await screen.findByLabelText("Loại của belongs_to_department"), { target: { value: "nhay_cam" } });
    expect(screen.getByLabelText("Loại của department_has_member")).toHaveProperty("value", "nhay_cam");
    const sensitive = screen.getByRole("heading", { name: /Quan hệ nhạy cảm/ });
    expect(sensitive.textContent).toContain("· 3");
  });

  it("chỉ trình bày tổng quát hóa khi xem chính sách bản che hết", async () => {
    serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok(POLICY) });
    render(<AdminPolicy />);
    fireEvent.click(await screen.findByText("Cách Fix"));
    expect(screen.getByText(/chuyển thông tin thường gắn nhầm/)).toBeTruthy();
    expect(screen.queryByText("Tổng quát hóa.")).toBeNull();
    expect(screen.queryByRole("heading", { name: /Quan hệ danh mục/ })).toBeNull();
    expect(screen.queryByLabelText("Loại của skill_in_group")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Che hết" }));
    expect(screen.getByText("Tổng quát hóa.")).toBeTruthy();
    expect(screen.queryByText(/chuyển thông tin thường gắn nhầm/)).toBeNull();
    expect(screen.getByRole("heading", { name: /Quan hệ danh mục/ })).toBeTruthy();
    expect(screen.getByLabelText("Loại của skill_in_group")).toHaveProperty("value", "danh_muc");
  });

  it("nhân viên xem điều kiện và danh sách thông tin theo loại dữ liệu đã chọn", async () => {
    serve({ "/api/gateway/policy": ok({ ...POLICY, version: 2, threshold: 0.06 }) });
    const { rerender } = render(<PolicyView id="p" kind="nhay_cam" onClose={() => {}} />);
    expect(await screen.findByText(/^Phiên bản 2/)).toBeTruthy();
    expect(screen.getByText(/Mục tiêu sau khi sửa.*trừ kết quả từ các phương pháp đoán ngẫu nhiên/)).toBeTruthy();
    expect(screen.queryByText(/6,0%/)).toBeNull();
    fireEvent.click(screen.getByText("Xem danh sách thông tin theo chính sách"));
    expect(screen.getByText("Dải lương")).toBeTruthy();
    expect(screen.getByText("Phòng ban")).toBeTruthy();
    expect(screen.queryByText("Có thể tìm thấy công khai")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByRole("link", { name: "Tải bảng chính sách" }).getAttribute("href")).toBe("/api/gateway/policy/nhay_cam/quan_he.csv");
    rerender(<PolicyView id="p" kind="che_het" onClose={() => {}} />);
    expect(screen.getByRole("heading", { name: "Quy tắc tạo bản chia sẻ" })).toBeTruthy();
    expect(screen.queryByText(/tính thêm phần dự phòng/)).toBeNull();
    expect(screen.queryByText(/khoảng tin cậy/i)).toBeNull();
    expect(screen.queryByText(/Mục tiêu sau khi sửa/)).toBeNull();
    expect(screen.getByText("Kỹ năng")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Tải bảng chính sách" }).getAttribute("href")).toBe("/api/gateway/policy/che_het/quan_he.csv");
  });
});

describe("Chọn miền chính sách", () => {
  it("chọn miền khác thì mở trang của miền đó", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, search: "", assign });
    serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok({ ...POLICY, domains: ["nhan_su", "benh_vien"] }) });
    render(<AdminPolicy />);
    const picker = await screen.findByLabelText("Miền dữ liệu");
    expect(within(picker).getAllByRole("option").map((option) => option.textContent)).toEqual(["Nhân sự", "benh_vien"]);
    fireEvent.change(picker, { target: { value: "benh_vien" } });
    expect(assign).toHaveBeenCalledWith("/admin/policy?mien=benh_vien");
  });

  it("quan hệ vừa bổ sung có nhãn phiên bản, chỉ ở bản chỉ che nhạy cảm", async () => {
    serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok({ ...POLICY, version: 4, added: { salary_band: 4 } }) });
    render(<AdminPolicy />);
    expect((await screen.findByText("Mới ở phiên bản 4")).closest("th")?.textContent).toContain("salary_band");
    expect(screen.getAllByText(/Mới ở phiên bản/)).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Che hết" }));
    expect(screen.queryByText(/Mới ở phiên bản/)).toBeNull();
  });

  it("miền mới chỉ để xem", async () => {
    window.history.pushState({}, "", "/admin/policy?mien=benh_vien");
    const calls = serve({ "/api/gateway/me": ok(ADMIN), "/api/gateway/admin/policy": ok({ mien: "benh_vien", domains: ["nhan_su", "benh_vien"], version: 2, added: { chan_doan: 2 },
      relations: { nhay_cam: [row("chan_doan", "nhay_cam", "khong", "benh_nhan", "benh")], che_het: [] } }) });
    render(<AdminPolicy />);
    const table = within(await screen.findByRole("table", { name: "Chính sách miền benh_vien" }));
    expect(table.getByText("Nhạy cảm")).toBeTruthy();
    expect(table.getByText("Mới ở phiên bản 2")).toBeTruthy();
    expect(screen.getByRole("heading", { name: /phiên bản v2/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Lưu thành/ })).toBeNull();
    expect(calls.map((call) => call.path)).toContain("/api/gateway/admin/policy?mien=benh_vien");
  });
});

describe("Ngoại lệ trên dashboard", () => {
  it("duyệt kèm ghi chú gửi đúng quyết định", async () => {
    const run = {
      run_id: "r".repeat(32), created_at: "2026-12-12T09:40:00+00:00", kind: "che_het",
      account: { email: "nv1", name: "Nhân viên 1", dept: "Phòng CNTT", role: "user" }, status: "exception_pending",
      audit: { passed: false, result: "Chưa đạt", exposed_count: 196, seconds: 4, steps: null, metrics: { hits: 196, subjects: 600, rate: 196 / 600 } },
      fix: { passed: false, result: "Chưa đạt", exposed_count: 22, seconds: 4, steps: ["generalize", "rare_values"],
        metrics: { hits: 22, subjects: 600, rate: 22 / 600, wilson_95: [0.024, 0.0549] } },
      exports: 0, last_export: null, policy_version: 2,
      exception: { status: "pending", reason: "Đối tác cần gấp", requested_at: "2026-12-12T10:00:00+00:00", account: "nv1",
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
      "/api/gateway/admin/policy-requests": ok({ pending: 0, drafting: 0, requests: [] }),
      [`/api/gateway/admin/exceptions/${run.run_id}`]: (init) => {
        const body = JSON.parse(String(init?.body));
        return { body: { ...run, status: "exception_approved", exception: { ...run.exception, status: "approved", note: body.note,
          decided_by: ADMIN.email, decided_at: "2026-12-12T10:05:00+00:00" } } };
      },
    });
    render(<AdminDashboard />);
    const group = await screen.findByRole("group", { name: "Ngoại lệ của Nhân viên 1" });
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
