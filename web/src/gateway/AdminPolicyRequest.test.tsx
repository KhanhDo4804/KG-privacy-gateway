import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AdminPolicyRequest from "./AdminPolicyRequest";
import type { PolicyRequestDetail } from "./api";
import { installMemoryStorage } from "./testStorage";

const ADMIN = { email: "admin", name: "Admin", dept: "Bảo vệ dữ liệu", role: "admin" };
const URL_BASE = "/api/gateway/admin/policy-requests/req-1";
const counts = (facts: number, ano_heads: number) =>
  ({ facts, distinct_tails: 5, unique_tail_ratio: 0.1, ano_heads, ano_tails: 0, person_heads: facts, person_tails: 0 });
const row = (quan_he: string, loai: "thuong" | "nhay_cam", flags: string[]) => ({
  quan_he, loai, nguoi_ngoai_biet: "khong" as const, kieu_dau: "benh_nhan", kieu_duoi: "gia_tri", chieu_xuoi: "",
  can_cu: "ten_quan_he", chac_chan: "cao" as const, loai_de_xuat: loai, mo_ta_noi: "khong_nhac" as const, trich_mo_ta: null, flags,
});
const ROWS = [row("chan_doan", "nhay_cam", ["Có thể quên che"]), row("kham_tai_khoa", "thuong", [])];
// Bản nháp giả của máy chủ thử, không phải kết quả LLM thật.
const DETAIL: PolicyRequestDetail = {
  run_id: "req-1", kind: "nhay_cam", created_at: "2026-12-13T09:00:00Z", status: "cho_duyet", reason: null, decided_at: null, mien: null,
  policy_version: null, account: "nv1", account_name: "Nhân viên 1", description: "Hồ sơ khám bệnh.", choices: [], rows: ROWS, flags: [],
  stats: ROWS.map(({ quan_he }) => ({ quan_he, kg_goc: counts(40, 0), ban_nhap: counts(40, 10), chieu_xuoi: "", person_tail: false })),
  attempts: 1, reruns_remaining: 2, draft_started_at: null, decided_by: null,
  draft: { rows: ROWS, meta: { status: "ok", provider: "test", model: "test-model", served_model: "test-model", ly_do: null, prompt_version: "lp-policy-v2" } },
};

const SUPPLEMENT: PolicyRequestDetail = {
  ...DETAIL, overlaps: [{ mien: "nhan_su", policy_version: 3, trung: 1, tong: 2 }],
  choice: { kieu: "bo_sung", mien: "nhan_su", policy_version: 3, tu_dong: true },
  rows: [{ ...row("ky_nang", "thuong", []), loai_de_xuat: null, khoa: true }, row("nhom_mau", "nhay_cam", [])],
};

type Call = { path: string; method: string; body: unknown };
function serve(answer: (call: Call) => { status?: number; body: unknown } | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const call = { path: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    const known = call.path === "/api/gateway/me" ? { body: ADMIN }
      : call.path === "/api/gateway/admin/policy" ? { body: { domains: ["nhan_su", "truong_hoc"] } } : answer(call);
    return new Response(JSON.stringify(known?.body ?? { detail: "Không tìm thấy." }), { status: known ? known.status ?? 200 : 404 });
  }));
  return calls;
}

beforeEach(() => { installMemoryStorage(); window.history.pushState({}, "", "/admin/policy-request?id=req-1"); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("Màn duyệt yêu cầu chính sách", () => {
  it("tô nổi quan hệ có cờ; duyệt thì lưu bản sửa trước rồi mới kiểm định", async () => {
    const edited = { ...DETAIL, rows: [ROWS[0], { ...ROWS[1], loai: "nhay_cam" as const }] };
    const calls = serve(({ path, method }) => {
      if (path === URL_BASE) return { body: DETAIL };
      if (path === `${URL_BASE}/relations` && method === "PUT") return { body: edited };
      if (path === `${URL_BASE}/approve`) return { body: { ...edited, status: "da_kiem_dinh", mien: "benh_vien", policy_version: 1, decided_at: "2026-12-13T09:20:00Z" } };
    });
    render(<AdminPolicyRequest />);
    const table = within(await screen.findByRole("table", { name: "Bảng chính sách nháp" }));
    expect(screen.getByRole("heading", { name: "Đề xuất của LLM, cần Bảo vệ dữ liệu duyệt" })).toBeTruthy();
    expect(table.getByText("Có thể quên che").closest("tr")?.dataset.flagged).toBe("true");
    expect(table.getByRole("rowheader", { name: /kham_tai_khoa/ }).closest("tr")?.dataset.flagged).toBe("false");
    const approve = screen.getByRole("button", { name: "Duyệt và kiểm định" });
    expect(approve).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Tên miền"), { target: { value: "nhan_su" } });
    expect(approve).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Tên miền"), { target: { value: "benh_vien" } });
    fireEvent.change(screen.getByLabelText("Loại của kham_tai_khoa"), { target: { value: "nhay_cam" } });
    fireEvent.click(approve);
    expect((await screen.findByRole("link", { name: "Xem kết quả kiểm định" })).getAttribute("href")).toBe("/admin/run?id=req-1");
    expect(calls.filter((call) => call.method !== "GET")).toEqual([
      { path: `${URL_BASE}/relations`, method: "PUT", body: { relations: [{ quan_he: "kham_tai_khoa", loai: "nhay_cam" }] } },
      { path: `${URL_BASE}/approve`, method: "POST", body: { mien: "benh_vien" } },
    ]);
    expect(screen.queryByRole("button", { name: "Duyệt và kiểm định" })).toBeNull();
  });

  it("còn lỗi phải xử lý thì không gửi duyệt; từ chối cần có lý do", async () => {
    const calls = serve(({ path, body }) => {
      if (path === URL_BASE) return { body: { ...DETAIL, flags: [{ message: "Cần điền kiểu đầu và kiểu đuôi.", blocking: true }] } };
      if (path === `${URL_BASE}/reject`) return { body: { ...DETAIL, status: "bi_tu_choi", reason: (body as { reason: string }).reason, decided_at: "2026-12-13T09:20:00Z" } };
    });
    render(<AdminPolicyRequest />);
    expect(await screen.findByRole("region", { name: "Lỗi phải xử lý trước khi duyệt" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Tên miền"), { target: { value: "benh_vien" } });
    fireEvent.click(screen.getByRole("button", { name: "Duyệt và kiểm định" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Chưa duyệt được");
    expect(calls.some((call) => call.path.endsWith("/approve"))).toBe(false);
    const reject = screen.getByRole("button", { name: "Từ chối yêu cầu" });
    expect(reject).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Lý do gửi nhân viên"), { target: { value: "Xuất lại file." } });
    fireEvent.click(reject);
    expect(await screen.findByText(/Lý do: Xuất lại file\./)).toBeTruthy();
  });

  it("đang soạn nháp: khóa bảng, tự cập nhật khi xong", async () => {
    const intervals = vi.spyOn(window, "setInterval");
    let done = false;
    serve(({ path }) => (path === URL_BASE
      ? { body: done ? DETAIL : { ...DETAIL, status: "dang_soan_nhap", draft: null, reruns_remaining: 0, draft_started_at: "2026-12-13T09:00:00Z" } } : undefined));
    render(<AdminPolicyRequest />);
    expect(await screen.findByText(/LLM đang soạn nháp từ/)).toBeTruthy();
    expect(screen.getByLabelText("Loại của chan_doan")).toHaveProperty("disabled", true);
    expect(screen.queryByRole("button", { name: /Chạy lại LLM|Duyệt và kiểm định/ })).toBeNull();
    done = true;
    const poll = intervals.mock.calls.find(([, delay]) => delay === 3000)?.[0];
    await act(async () => { if (typeof poll === "function") poll(); });
    expect(await screen.findByRole("button", { name: "Duyệt và kiểm định" })).toBeTruthy();
    expect(screen.getByLabelText("Loại của chan_doan")).toHaveProperty("disabled", false);
  });

  it("lượt soạn bị ngắt thì chạy lại được", async () => {
    const broken = { ...DETAIL, status: "dang_soan_nhap", draft: null, reruns_remaining: 3 };
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: broken };
      if (path === `${URL_BASE}/draft`) return { body: { ...broken, reruns_remaining: 0 } };
    });
    render(<AdminPolicyRequest />);
    fireEvent.click(await screen.findByRole("button", { name: "Chạy lại LLM" }));
    await waitFor(() => expect(calls.some((call) => call.path === `${URL_BASE}/draft` && call.method === "POST")).toBe(true));
    expect(await screen.findByText(/LLM đang soạn nháp từ/)).toBeTruthy();
    expect(calls.some((call) => call.path.endsWith("/relations"))).toBe(false);
  });

  it("hết lượt tự chạy lại: báo lỗi, vẫn chạy lại hoặc sửa tay được", async () => {
    const failed = { ...DETAIL, status: "loi_soan_nhap", draft: null, attempts: 0, reruns_remaining: 3 };
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: failed };
      if (path === `${URL_BASE}/draft`) return { body: { ...failed, status: "dang_soan_nhap", reruns_remaining: 0 } };
    });
    render(<AdminPolicyRequest />);
    expect(await screen.findByText("Lỗi soạn nháp")).toBeTruthy();
    expect(screen.getByLabelText("Loại của chan_doan")).toHaveProperty("disabled", false);
    fireEvent.click(screen.getByRole("button", { name: /Chạy lại LLM/ }));
    expect(await screen.findByText(/LLM đang soạn nháp từ/)).toBeTruthy();
    expect(calls.filter((call) => call.method === "POST").map((call) => call.path)).toEqual([`${URL_BASE}/draft`]);
  });

  it("LLM lỗi thì nói rõ và để admin tự điền", async () => {
    serve(({ path }) => (path === URL_BASE ? { body: { ...DETAIL, draft: { rows: ROWS.map((item) => ({ ...item, loai_de_xuat: null })),
      meta: { ...DETAIL.draft!.meta, status: "Chưa có kết quả LLM", served_model: null, ly_do: "Hết thời gian chờ." } } } } : undefined));
    render(<AdminPolicyRequest />);
    expect(await screen.findByText(/Chưa có kết quả LLM: Hết thời gian chờ\. Mọi quan hệ tạm đặt là nhạy cảm/)).toBeTruthy();
    expect(screen.queryByText(/Đề xuất của LLM, cần/)).toBeNull();
  });

  it("khớp nhiều miền thì chọn miền, không sửa bảng", async () => {
    const choosing = { ...DETAIL, rows: [], draft: null, choices: [{ mien: "nhan_su", policy_version: 3 }, { mien: "truong_hoc", policy_version: 1 }] };
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: choosing };
      if (path === `${URL_BASE}/approve`) return { body: { ...choosing, status: "da_kiem_dinh", mien: "nhan_su", policy_version: 3 } };
    });
    render(<AdminPolicyRequest />);
    fireEvent.click(await screen.findByRole("radio", { name: "Nhân sự · v3" }));
    expect(screen.queryByRole("table", { name: "Bảng chính sách nháp" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Duyệt và kiểm định" }));
    await screen.findByRole("link", { name: "Xem kết quả kiểm định" });
    expect(calls.filter((call) => call.method !== "GET")).toEqual([{ path: `${URL_BASE}/approve`, method: "POST", body: { mien: "nhan_su" } }]);
  });

  it("bổ sung vào miền đã có: khối đối chiếu, dòng khóa, duyệt theo phiên bản đang xem", async () => {
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: SUPPLEMENT };
      if (path === `${URL_BASE}/approve`) return { body: { ...SUPPLEMENT, status: "da_kiem_dinh", mien: "nhan_su", policy_version: 4, added: ["nhom_mau"] } };
    });
    render(<AdminPolicyRequest />);
    const compare = within(await screen.findByRole("region", { name: "Đối chiếu với miền đã có" }));
    expect(compare.getByText("Trùng 1/2 quan hệ với Nhân sự (phiên bản 3)").closest(".gw-choice")?.getAttribute("data-current")).toBe("true");
    expect(compare.getByText(/Đang áp dụng: Bổ sung vào Nhân sự/)).toBeTruthy();
    expect(compare.queryByRole("button", { name: "Bổ sung vào Nhân sự" })).toBeNull();
    const table = within(screen.getByRole("table", { name: "Bảng chính sách nháp" }));
    expect(table.getAllByRole("rowheader")[0].textContent).toContain("nhom_mau");
    const locked = table.getByRole("rowheader", { name: /ky_nang/ }).closest("tr")!;
    expect(locked.textContent).toContain("Đã duyệt, phiên bản 3");
    expect(locked.querySelector("svg")).toBeTruthy();
    expect(locked.querySelectorAll("select, input")).toHaveLength(0);
    expect(screen.getByLabelText("Loại của nhom_mau")).toHaveProperty("disabled", false);
    expect(table.queryByRole("columnheader", { name: /Nhãn ở miền/ })).toBeNull();
    expect(screen.queryByLabelText("Tên miền")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Duyệt và kiểm định" }));
    await screen.findByRole("link", { name: "Xem kết quả kiểm định" });
    expect(calls.filter((call) => call.method !== "GET")).toEqual([
      { path: `${URL_BASE}/approve`, method: "POST", body: { mien: "nhan_su", policy_version: 3 } }]);
  });

  it("đổi lựa chọn thì hỏi lại; miền mới có cột tham khảo và cờ khác miền", async () => {
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: SUPPLEMENT };
      if (path === `${URL_BASE}/choice`) return { body: { ...SUPPLEMENT, reruns_remaining: 1, choice: { kieu: "mien_moi", mien: null, policy_version: null, tu_dong: false },
        rows: [{ ...row("ky_nang", "nhay_cam", ["Khác miền Nhân sự"]), nhan_tham_khao: [{ mien: "nhan_su", loai: "thuong" }] }, { ...row("nhom_mau", "nhay_cam", []), nhan_tham_khao: [] }] } };
    });
    render(<AdminPolicyRequest />);
    fireEvent.click(await screen.findByRole("button", { name: "Tạo miền mới" }));
    const dialog = within(screen.getByRole("alertdialog", { name: "Xác nhận đổi lựa chọn" }));
    expect(dialog.getByText(/dùng 1 trong 2 lượt còn lại/)).toBeTruthy();
    fireEvent.click(dialog.getByRole("button", { name: "Giữ lựa chọn hiện tại" }));
    expect(calls.some((call) => call.method === "POST")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Tạo miền mới" }));
    fireEvent.click(screen.getByRole("button", { name: "Đổi và soạn lại" }));
    expect(await screen.findByText("Đang áp dụng: Tạo miền mới")).toBeTruthy();
    expect(calls.filter((call) => call.method === "POST").map((call) => call.body)).toEqual([{ kieu: "mien_moi", mien: null }]);
    const table = within(screen.getByRole("table", { name: "Bảng chính sách nháp" }));
    expect(table.getByRole("columnheader", { name: "Nhãn ở miền Nhân sự" })).toBeTruthy();
    const flagged = table.getByText("Khác miền Nhân sự").closest("tr")!;
    expect(flagged.dataset.flagged).toBe("true");
    expect(flagged.querySelector("td:last-child")?.textContent).toBe("Thường");
    expect(table.getByRole("rowheader", { name: /nhom_mau/ }).closest("tr")!.querySelector("td:last-child")?.textContent).toBe("—");
    fireEvent.change(screen.getByLabelText("Tên miền"), { target: { value: "nhan_su" } });
    expect(screen.getByText(/Miền này đã có và trùng quan hệ/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Duyệt và kiểm định" })).toHaveProperty("disabled", true);
  });

  it("chờ chọn miền: chưa có bảng, chọn lần đầu không hỏi lại, đang soạn thì khóa nút", async () => {
    const waiting = { ...SUPPLEMENT, status: "cho_chon_mien", choice: null, rows: [], draft: null, attempts: 0, reruns_remaining: 3,
      overlaps: [...SUPPLEMENT.overlaps!, { mien: "truong_hoc", policy_version: 1, trung: 1, tong: 2 }] };
    const calls = serve(({ path }) => {
      if (path === URL_BASE) return { body: waiting };
      if (path === `${URL_BASE}/choice`) return { body: { ...waiting, status: "dang_soan_nhap", reruns_remaining: 0, rows: SUPPLEMENT.rows, choice: SUPPLEMENT.choice } };
    });
    render(<AdminPolicyRequest />);
    expect(await screen.findByText("Chờ admin chọn miền")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("button", { name: "Duyệt và kiểm định" })).toBeNull();
    expect(screen.getByRole("button", { name: "Bổ sung vào truong_hoc" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Bổ sung vào Nhân sự" }));
    expect(await screen.findByText(/LLM đang soạn nháp từ/)).toBeTruthy();
    expect(calls.filter((call) => call.method === "POST").map((call) => call.body)).toEqual([{ kieu: "bo_sung", mien: "nhan_su" }]);
    expect(screen.getByText("Đang soạn nháp")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tạo miền mới" })).toHaveProperty("disabled", true);
  });

  it("danh sách yêu cầu có liên kết tới từng yêu cầu", async () => {
    window.history.pushState({}, "", "/admin/policy-request");
    serve(({ path }) => (path === "/api/gateway/admin/policy-requests" ? { body: { pending: 1, drafting: 0, requests: [DETAIL, { ...SUPPLEMENT, run_id: "req-2" },
      { ...DETAIL, run_id: "req-3", choice: { kieu: "mien_moi", mien: null, policy_version: null, tu_dong: true } }] } } : undefined));
    render(<AdminPolicyRequest />);
    const table = within(await screen.findByRole("table", { name: "Các yêu cầu chính sách" }));
    expect(table.getAllByText("Chờ duyệt chính sách")).toHaveLength(3);
    for (const type of ["Chờ chọn", "Bổ sung vào Nhân sự", "Miền mới"]) expect(table.getByText(type)).toBeTruthy();
    expect(table.getAllByRole("link", { name: "Mở" })[0].getAttribute("href")).toBe("/admin/policy-request?id=req-1");
  });
});
