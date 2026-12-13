import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunResult } from "./api";
import { installMemoryStorage } from "./testStorage";
import UserPortal from "./UserPortal";

// Máy chủ giả: trả đúng dạng phản hồi của audit_demo/gateway.py, số lấy từ bộ demo seed 4242 (phase_UI8).
const ACCOUNT = { email: "nv1", name: "Nhân viên 1", dept: "Phòng CNTT", role: "user" };
const EXPOSED = ["ANO_00012", "ANO_00450"];
const UPLOAD_FILES = [
  ["File cần kiểm định", "ban_nhap.tsv"], ["Bảng ánh xạ", "anh_xa.tsv"], ["Knowledge Graph gốc", "kg_goc.tsv"],
] as const;

const fullMetrics = (hits: number, strongest: string, wilson: [number, number], queries = { exact: 9, coarse: 0, lost: 0 }) => ({
  strongest, hits, subjects: 600, rate: hits / 600, wilson_95: wilson, threshold: 0.09, exposure: "mid", queries,
  retained_ordinary_fraction: hits === 196 ? 1 : 0.49, violations: 0, schema_flags: 0, median_relative_error: null,
});

const FULL_AUDIT = {
  run_id: "run-full", kind: "che_het", stage: "audit", passed: false, result: "Chưa đạt",
  reasons: ["Cận trên khoảng tin cậy 95% là 36,5%, vượt ngưỡng 9,0%."],
  metrics: fullMetrics(196, "jaccard", [0.29, 0.365]), exposed: EXPOSED, exposed_count: 196, seconds: 3.9,
  exposed_people: [{ name: "Nguyễn Minh An", shared_fields: ["has_skill", "born_in"] }],
} as unknown as RunResult;
const FULL_FIX = {
  ...FULL_AUDIT, stage: "fix", passed: true, result: "Đạt", reasons: [], exposed: ["ANO_00012"], exposed_count: 25,
  exposed_people: [{ name: "Lê Minh Chi", shared_fields: ["has_skill"] }],
  metrics: fullMetrics(25, "ppr", [0.028, 0.061], { exact: 6, coarse: 3, lost: 0 }),
  steps: [{ step: "generalize", label: "Bước 1 · Tổng quát hóa", changed: 4451, passed: true,
    metrics: fullMetrics(25, "ppr", [0.028, 0.061], { exact: 6, coarse: 3, lost: 0 }) }],
} as unknown as RunResult;
const strictMetrics = {
  ...fullMetrics(22, "ppr", [0.024, 0.055], { exact: 6, coarse: 3, lost: 0 }), threshold: 0.05,
};
const FULL_FIX_STRICT: RunResult = {
  ...FULL_FIX, passed: false, result: "Chưa đạt", reasons: ["Cận trên khoảng tin cậy 95% là 5,5%, vượt ngưỡng 5,0%."],
  metrics: strictMetrics,
  steps: [
    { ...FULL_FIX.steps![0], passed: false, metrics: { ...FULL_FIX.metrics, threshold: 0.05 } },
    { step: "rare_values", label: "Bước 2 · Lược bỏ giá trị hiếm", changed: 120, passed: false, metrics: strictMetrics },
  ],
};

type Handler = (init?: RequestInit) => { status: number; body: unknown; headers?: Record<string, string> };

// Lịch sử trống nếu test không khai báo: cổng tải lịch sử ngay sau khi đăng nhập.
const EMPTY_HISTORY: Handler = () => ({ status: 200, body: { runs: [], total: 0 } });

function serve(given: Record<string, Handler>) {
  const routes: Record<string, Handler> = { "/api/gateway/runs": EMPTY_HISTORY, ...given };
  const calls: { path: string; init?: RequestInit }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    calls.push({ path, init });
    const handler = routes[path];
    const { status, body, headers = {} } = handler ? handler(init) : { status: 404, body: { detail: "Không có" } };
    const payload = body instanceof Blob ? body : JSON.stringify(body);
    return new Response(payload, { status, headers: { "Content-Type": body instanceof Blob ? "text/tab-separated-values" : "application/json", ...headers } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

const ok = (body: unknown): Handler => () => ({ status: 200, body });

async function chooseFiles() {
  await screen.findByText("Nhân viên 1");
  for (const [label, name] of UPLOAD_FILES) {
    fireEvent.change(screen.getByLabelText(label), { target: { files: [new File(["a\tb\tc\n"], name)] } });
  }
}

beforeEach(() => {
  installMemoryStorage();
  window.history.replaceState({}, "", "/user");
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("Cổng nhân viên nối API", () => {
  it("chưa đăng nhập thì chuyển về /login", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    serve({ "/api/gateway/me": () => ({ status: 401, body: { detail: "Chưa đăng nhập." } }) });
    render(<UserPortal />);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/login"));
  });

  it("bản che hết: xem người bị nhận ra, Fix rồi xuất", async () => {
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/audit": ok(FULL_AUDIT),
      "/api/gateway/runs/run-full/fix": ok(FULL_FIX),
      "/api/gateway/runs/run-full/export": () => ({ status: 200, body: new Blob(["x\ty\tz\n"]) }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    // Đổi loại dữ liệu không xóa file đã chọn.
    const start = screen.getByRole("button", { name: "Kiểm định dữ liệu" });
    expect(start).toHaveProperty("disabled", false);
    fireEvent.click(start);
    expect(await screen.findByText("Chưa đạt")).toBeTruthy();

    const form = calls.find((call) => call.path === "/api/gateway/audit")!.init!.body as FormData;
    expect(form.get("kind")).toBe("che_het");
    expect([...form.keys()].sort()).toEqual(["anh_xa", "ban_nhap", "description", "kg_goc", "kind"]);
    expect(form.has("threshold")).toBe(false);

    expect(screen.getByText("196 trên 600 người")).toBeTruthy();
    const people = within(screen.getByRole("table", { name: "Nhân viên bị nhận ra" }));
    expect(people.getByText("Nguyễn Minh An")).toBeTruthy();
    expect(people.getByText(/Trùng thông tin về Kỹ năng, Nơi sinh/)).toBeTruthy();
    expect(screen.getByText("36,5%")).toBeTruthy();
    expect(screen.getByText("9,0%")).toBeTruthy();
    expect(screen.getByText(/Gateway tính thêm phần dự phòng/)).toBeTruthy();
    expect(within(screen.getByRole("list", { name: "Lý do chưa đạt" })).getByText(/vượt mức cho phép/)).toBeTruthy();
    fireEvent.click(screen.getByText("Xem cách Gateway đoán"));
    expect(screen.getByText(/Gateway thử nhiều cách đoán/)).toBeTruthy();
    expect(screen.queryByText(/khoảng tin cậy/i)).toBeNull();
    expect(screen.queryByText("ANO_00450")).toBeNull();
    expect(screen.getByRole("button", { name: "Tải bản đã sửa" })).toHaveProperty("disabled", true);

    fireEvent.click(screen.getByRole("button", { name: "Thử sửa (Fix)" }));
    expect(await screen.findByText("Đạt")).toBeTruthy();
    expect(screen.getByText("6,1%")).toBeTruthy();
    expect(screen.getByText("Trước khi sửa, Gateway đoán đúng 196 trên 600 người.")).toBeTruthy();
    expect(screen.getByText("25 trên 600 người")).toBeTruthy();
    const fixedPeople = within(screen.getByRole("table", { name: "Nhân viên bị nhận ra" }));
    expect(fixedPeople.getByText("Lê Minh Chi")).toBeTruthy();
    expect(fixedPeople.getByText("Trùng thông tin về Kỹ năng.")).toBeTruthy();
    expect(fixedPeople.queryByText("Nguyễn Minh An")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Thông tin còn giữ được" })).toBeNull();
    const fixSummary = screen.getByText("Cách sửa");
    fireEvent.click(fixSummary);
    const method = within(fixSummary.closest("details")!);
    expect(method.getByText("Giảm độ chi tiết")).toBeTruthy();
    expect(method.getByText("4.451 chỗ đã sửa.")).toBeTruthy();
    expect(method.queryByRole("list")).toBeNull();
    const exportButton = screen.getByRole("button", { name: "Tải bản đã sửa" });
    expect(exportButton).toHaveProperty("disabled", false);
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("ban_nhap_da_sua.tsv");
    });
    fireEvent.click(exportButton);
    expect(await screen.findByText(/Đã xuất ban_nhap_da_sua.tsv/)).toBeTruthy();
    expect(download).toHaveBeenCalledTimes(1);
    expect(calls.map((call) => call.path)).toContain("/api/gateway/runs/run-full/export");

    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/ANO_\d+|NV\d{4}|PUB_|SRC_/);
    expect(screen.queryByRole("textbox", { name: /Ngưỡng/ })).toBeNull();
  });

  it.each([
    { scenario: "đạt yêu cầu về thông tin giữ lại", retained: 0.879, error: 0.071, informationReasons: [] },
    { scenario: "chưa đạt yêu cầu về thông tin giữ lại", retained: 0.82, error: 0.25, informationReasons: [/82,0%.*85%/, /25,0%.*20%/] },
  ])("bản chỉ che nhạy cảm: giải thích lý do chưa đạt khi $scenario", async ({ retained, error, informationReasons }) => {
    const two = {
      run_id: "run-two", kind: "nhay_cam", stage: "audit", passed: false, result: "Chưa đạt",
      reasons: ["Còn 448 vi phạm luật một node trung gian (phải là 0)."],
      metrics: { violations: 448, schema_flags: 1959, strongest: "ppr_pagerank", hits: 61, subjects: 600, rate: 61 / 600,
        wilson_95: [0.08, 0.128], retained_ordinary_fraction: retained, median_relative_error: error },
      exposed: EXPOSED, exposed_count: 61, seconds: 1,
      exposed_people: [
        { name: "Trần Minh Bình", shared_fields: ["belongs_to_department", "has_skill"] },
        { name: "Lê Minh Chi", shared_fields: [] },
      ],
    };
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/audit": ok(two),
      "/api/gateway/runs/run-two/fix": ok({
        ...two, stage: "fix", passed: true, result: "Đạt", reasons: [],
        metrics: { ...two.metrics, hits: 0, rate: 0, violations: 0, schema_flags: 0 },
        exposed: [], exposed_count: 0, exposed_people: [],
      }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    expect(await screen.findByText("61 trên 600 người")).toBeTruthy();
    const people = within(screen.getByRole("table", { name: "Nhân viên bị nhận ra" }));
    expect(people.getByText("Trần Minh Bình")).toBeTruthy();
    expect(people.getByText("Gán nhầm sang phần nhạy cảm ở các mục Phòng ban, Kỹ năng.")).toBeTruthy();
    expect(people.getByText(/qua các mối liên hệ trong dữ liệu/)).toBeTruthy();
    const reasons = within(screen.getByRole("list", { name: "Lý do chưa đạt" }));
    expect(reasons.getByText(/448 mã ẩn danh có ít nhất một chi tiết chung/)).toBeTruthy();
    expect(reasons.getByText(/1\.959 chỗ gắn thông tin thường với mã ẩn danh/)).toBeTruthy();
    for (const reason of informationReasons) expect(reasons.getByText(reason)).toBeTruthy();
    expect(reasons.getAllByRole("listitem")).toHaveLength(2 + informationReasons.length);
    expect(screen.queryByRole("heading", { name: "Thông tin còn giữ được" })).toBeNull();
    expect(screen.queryByRole("list", { name: "Mã ẩn danh bị nhận ra" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Thử sửa (Fix)" }));
    expect(await screen.findByText("Gateway không nhận ra ai trong lần thử này.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "Nhân viên bị nhận ra" })).toBeNull();
  });

  it("còn thông tin nhạy cảm trên tên thật: không gửi được ngoại lệ, yêu cầu xuất lại bản nháp", async () => {
    const metrics = { violations: 0, schema_flags: 0, named_sensitive_facts: 3, strongest: "ppr_pagerank", hits: 0, subjects: 600, rate: 0,
      wilson_95: [0, 0.006], retained_ordinary_fraction: 1, median_relative_error: 0 };
    const result = { run_id: "run-name", kind: "nhay_cam", stage: "audit", passed: false, result: "Chưa đạt", reasons: [], metrics,
      exposed: [], exposed_count: 0, exposed_people: [], seconds: 1 };
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/policy": ok({ version: 1, threshold: 0.09, threshold_max: 0.09, updated_at: null, updated_by: null, relations: { nhay_cam: [], che_het: [] } }),
      "/api/gateway/audit": ok(result),
      "/api/gateway/runs/run-name/fix": ok({ ...result, stage: "fix", steps: [] }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    expect(await screen.findByText(/Có 3 thông tin nhạy cảm nằm ngay trên tên thật/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Thử sửa (Fix)" }));
    expect(await screen.findByText(/Hãy xuất lại bản nháp rồi kiểm định lại/)).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Yêu cầu ngoại lệ" })).toBeNull();
    expect(screen.getByRole("button", { name: "Tải bản đã sửa" })).toHaveProperty("disabled", true);
  });

  it("sau Fix vẫn Chưa đạt: khóa Xuất, gửi ngoại lệ, được duyệt thì xuất theo ngoại lệ", async () => {
    const pending = { status: "pending", reason: "Đối tác cần gấp cho kiểm toán quý", requested_at: "2026-12-12T10:00:00+00:00",
      account: ACCOUNT.email, decided_at: null, decided_by: null, note: null };
    const approved = { ...pending, status: "approved", decided_at: "2026-12-12T10:05:00+00:00", decided_by: "admin",
      note: "Chỉ gửi cho đối tác A" };
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/policy": ok({ version: 2, threshold: 0.05, threshold_max: 0.09, updated_at: null, updated_by: null, relations: { nhay_cam: [], che_het: [] } }),
      "/api/gateway/audit": ok(FULL_AUDIT),
      "/api/gateway/runs/run-full/fix": ok(FULL_FIX_STRICT),
      "/api/gateway/runs/run-full/exception": (init) => ({ status: 200, body: init?.method === "POST" ? pending : approved }),
      "/api/gateway/runs/run-full/export": () => ({ status: 200, body: new Blob(["# XUẤT THEO NGOẠI LỆ\n"]),
        headers: { "Content-Disposition": 'attachment; filename="ban_nhap_da_sua_ngoai_le.tsv"' } }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    // Trước Fix không có nút ngoại lệ: phải Fix trước.
    expect(await screen.findByRole("button", { name: "Thử sửa (Fix)" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Gửi yêu cầu ngoại lệ" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Thử sửa (Fix)" }));
    expect(await screen.findByText("5,0%")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tải bản đã sửa" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/sửa file rồi kiểm định lại/)).toBeTruthy();
    const fixSummary = screen.getByText("Xem từng bước Gateway đã sửa");
    fireEvent.click(fixSummary);
    expect(within(fixSummary.closest("details")!).getAllByRole("listitem")).toHaveLength(2);

    const send = screen.getByRole("button", { name: "Gửi yêu cầu ngoại lệ" });
    expect(send).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText(/Vì sao cần gửi bản này/), { target: { value: "Đối tác cần gấp cho kiểm toán quý" } });
    fireEvent.click(send);
    expect(await screen.findByText("Đang chờ Bảo vệ dữ liệu duyệt")).toBeTruthy();
    const post = calls.find((call) => call.path === "/api/gateway/runs/run-full/exception" && call.init?.method === "POST")!;
    expect(JSON.parse(String(post.init!.body))).toEqual({ reason: "Đối tác cần gấp cho kiểm toán quý" });
    expect(screen.getByRole("button", { name: "Tải bản đã sửa" })).toHaveProperty("disabled", true);

    fireEvent.click(screen.getByRole("button", { name: "Kiểm tra trạng thái" }));
    expect(await screen.findByText("Đã được duyệt")).toBeTruthy();
    expect(screen.getByText(/Chỉ gửi cho đối tác A/)).toBeTruthy();
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("ban_nhap_da_sua_ngoai_le.tsv");
    });
    fireEvent.click(screen.getByRole("button", { name: "Tải theo ngoại lệ" }));
    expect(await screen.findByText(/Đã xuất ban_nhap_da_sua_ngoai_le.tsv \(theo ngoại lệ\)/)).toBeTruthy();
    expect(download).toHaveBeenCalledTimes(1);
  });

  it("đăng nhập lại: thấy ngoại lệ đã duyệt, mở lần cũ và tải theo ngoại lệ", async () => {
    const approved = { status: "approved", reason: "Đối tác cần gấp cho kiểm toán quý", requested_at: "2026-12-12T10:00:00+00:00",
      account: ACCOUNT.email, decided_at: "2026-12-12T10:05:00+00:00", decided_by: "admin", note: "Chỉ gửi cho đối tác A" };
    const brief = (result: RunResult) => ({ passed: result.passed, result: result.result, exposed_count: result.exposed_count,
      seconds: result.seconds, steps: null, metrics: result.metrics });
    const strip = ({ exposed_people: _, ...rest }: RunResult) => rest;
    const row = { run_id: "run-full", created_at: "2026-12-12T09:58:00+00:00", kind: "che_het", audit: brief(FULL_AUDIT),
      fix: brief(FULL_FIX_STRICT), exception: approved, exports: 0, last_export: null, policy_version: 3,
      policy_current_version: 3, can_fix: false, can_export: true, export_by_exception: true };
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": ok({ runs: [row], total: 1 }),
      "/api/gateway/runs/run-full": ok({ ...row, audit_result: strip(FULL_AUDIT), fix_result: strip(FULL_FIX_STRICT) }),
      "/api/gateway/runs/run-full/export": () => ({ status: 200, body: new Blob(["# XUẤT THEO NGOẠI LỆ\n"]),
        headers: { "Content-Disposition": 'attachment; filename="ban_nhap_da_sua_ngoai_le.tsv"' } }),
    });
    const portal = render(<UserPortal />);
    const bell = await screen.findByRole("button", { name: "Thông báo (1 mới)" });
    expect(await screen.findByText("Thông báo mới")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Thông báo" })).toBeNull();
    fireEvent.click(bell);
    const notices = screen.getByRole("region", { name: "Thông báo" });
    expect(within(notices).getByText("Đã duyệt")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thông báo" })).toBeTruthy();
    const history = screen.getByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(within(history).getByText("Đã duyệt")).toBeTruthy();
    expect(within(history).getByText("Che hết")).toBeTruthy();

    const href = within(notices).getByRole("link", { name: /Yêu cầu ngoại lệ · Che hết/ }).getAttribute("href");
    expect(href).toBe("/user?run=run-full");
    portal.unmount();
    window.history.pushState({}, "", href);
    render(<UserPortal />);
    expect(await screen.findByText(/Đang xem lần kiểm định lúc/)).toBeTruthy();
    expect(screen.getByText(/không được lưu lại/)).toBeTruthy();
    expect(screen.queryByText("Nhân viên bị nhận ra")).toBeNull();
    expect(screen.getByRole("heading", { name: "Chi tiết lần kiểm định" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Tải file" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Lịch sử kiểm định của bạn" })).toBeNull();
    expect(screen.getByRole("region", { name: "Yêu cầu ngoại lệ" }).textContent).toContain("Chỉ gửi cho đối tác A");
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("ban_nhap_da_sua_ngoai_le.tsv");
    });
    fireEvent.click(screen.getByRole("button", { name: "Tải theo ngoại lệ" }));
    expect(await screen.findByText(/Đã xuất ban_nhap_da_sua_ngoai_le.tsv \(theo ngoại lệ\)/)).toBeTruthy();
    expect(download).toHaveBeenCalledTimes(1);
  });

  it("lịch sử: chính sách đã đổi thì khóa Thử sửa; tải lại ngay từ bảng", async () => {
    const brief = (result: RunResult) => ({ passed: result.passed, result: result.result, exposed_count: result.exposed_count,
      seconds: result.seconds, steps: null, metrics: result.metrics });
    const base = { kind: "che_het", exception: null, last_export: null, policy_current_version: 2, export_by_exception: false };
    const old = { ...base, run_id: "run-old", created_at: "2026-12-11T08:00:00+00:00", audit: brief(FULL_AUDIT), fix: null,
      exports: 0, policy_version: 1, can_fix: false, can_export: false };
    const done = { ...base, run_id: "run-done", created_at: "2026-12-12T08:00:00+00:00", audit: brief(FULL_AUDIT),
      fix: brief(FULL_FIX), exports: 1, policy_version: 2, can_fix: false, can_export: true };
    const { exposed_people: _, ...audit } = FULL_AUDIT;
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": ok({ runs: [done, old], total: 2 }),
      "/api/gateway/runs/run-old": ok({ ...old, audit_result: { ...audit, run_id: "run-old" }, fix_result: null }),
      "/api/gateway/runs/run-done/export": () => ({ status: 200, body: new Blob(["x\ty\tz\n"]),
        headers: { "Content-Disposition": 'attachment; filename="ban_nhap_da_sua.tsv"' } }),
    });
    const portal = render(<UserPortal />);
    const history = await screen.findByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(await within(history).findByText("Chưa sửa")).toBeTruthy();
    expect(within(history).queryByRole("columnheader", { name: "Đã tải" })).toBeNull();
    expect(within(history).queryByText("1 lần")).toBeNull();

    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    fireEvent.click(within(history).getByRole("button", { name: /^Tải bản đã sửa lúc/ }));
    await waitFor(() => expect(calls.some((call) => call.path === "/api/gateway/runs/run-done/export")).toBe(true));
    await waitFor(() => expect(calls.filter((call) => call.path === "/api/gateway/runs")).toHaveLength(2));

    const openOld = within(history).getAllByRole("link", { name: /^Mở lần kiểm định lúc/ })[1];
    expect(openOld.getAttribute("href")).toBe("/user?run=run-old");
    portal.unmount();
    window.history.pushState({}, "", "/user?run=run-old");
    render(<UserPortal />);
    expect(await screen.findByText(/Chính sách đã đổi sang v2/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thử sửa (Fix)" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("link", { name: "Quay lại lịch sử" }).getAttribute("href")).toBe("/user#gw-history");
  });

  it("lần bị từ chối mở ở màn riêng và có thể gửi lại yêu cầu cho đúng lần đó", async () => {
    const rejected = { status: "rejected", reason: "Cần gửi bản đã sửa", note: "Chưa giải thích đủ mục đích gửi.",
      requested_at: "2026-12-12T10:00:00Z", decided_at: "2026-12-12T10:05:00Z" };
    const row = { run_id: "run-full", kind: "che_het", created_at: "2026-12-12T09:58:00Z", policy_version: 1,
      audit: FULL_AUDIT, fix: FULL_FIX_STRICT, exception: rejected, exports: 0 };
    const pending = { ...rejected, status: "pending", decided_at: null, note: null };
    const intervals = vi.spyOn(window, "setInterval");
    let decided = false;
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": () => ({ status: 200, body: { runs: [decided ? row : { ...row, exception: pending }], total: 1 } }),
      "/api/gateway/runs/run-full": ok({ ...row, audit_result: FULL_AUDIT, fix_result: FULL_FIX_STRICT }),
      "/api/gateway/runs/run-full/exception": ok({ ...rejected, status: "pending" }),
    });
    const portal = render(<UserPortal />);
    const history = await screen.findByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(await within(history).findByText("Chờ duyệt")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Thông báo (1 mới)" }));
    fireEvent.click(screen.getByRole("button", { name: "Thông báo" }));
    decided = true;
    const poll = intervals.mock.calls.find(([, delay]) => delay === 15_000)?.[0];
    expect(typeof poll).toBe("function");
    await act(async () => { if (typeof poll === "function") poll(); });
    expect(await within(history).findByText("Bị từ chối")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Thông báo (1 mới)" }));
    const notices = screen.getByRole("region", { name: "Thông báo" });
    expect(within(notices).getByText(rejected.note)).toBeTruthy();
    const open = within(notices).getByRole("link", { name: /Yêu cầu ngoại lệ · Che hết/ });
    expect(open.getAttribute("href")).toBe("/user?run=run-full");
    portal.unmount();
    window.history.pushState({}, "", "/user?run=run-full");
    render(<UserPortal />);
    const exception = await screen.findByRole("region", { name: "Yêu cầu ngoại lệ" });
    expect(exception.textContent).toContain(rejected.note);
    expect(screen.queryByRole("region", { name: "Tải file" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Lịch sử kiểm định của bạn" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Gửi lại với lý do mới"), { target: { value: "Cần gửi cho đợt kiểm toán nội bộ." } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi yêu cầu ngoại lệ" }));
    expect(await screen.findByText("Đang chờ Bảo vệ dữ liệu duyệt")).toBeTruthy();
    expect(calls.some((call) => call.path === "/api/gateway/runs/run-full/exception" && call.init?.method === "POST")).toBe(true);
  });

  const known = (nhay_cam: string[][], che_het: string[][] = []) => ok({ version: 1, threshold: 0.09, threshold_max: 0.09, updated_at: null,
    updated_by: null, relations: { nhay_cam: [], che_het: [] }, known_relations: { nhay_cam, che_het } });
  const drafting = { run_id: "req-1", kind: "nhay_cam", created_at: "2026-12-13T09:00:00Z", status: "dang_soan_nhap", reason: null,
    decided_at: null, mien: null, policy_version: null };

  it("chưa có chính sách: gửi yêu cầu kèm mô tả, thấy trạng thái; bị từ chối thì gửi lại được", async () => {
    const intervals = vi.spyOn(window, "setInterval");
    let current: object[] = [];
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/policy": known([["khac"]]),
      "/api/gateway/runs": () => ({ status: 200, body: { runs: [], total: 0, policy_requests: current } }),
      "/api/gateway/audit": () => { current = [drafting]; return { status: 202, body: { status: "dang_soan_nhap", request: drafting } }; },
    });
    render(<UserPortal />);
    await chooseFiles();
    expect(screen.getByText(/Không ghi họ tên hay giá trị cụ thể của dữ liệu/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Mô tả dữ liệu"), { target: { value: " Hồ sơ khám bệnh. " } });
    fireEvent.click(await screen.findByRole("button", { name: "Gửi yêu cầu kiểm định" }));

    const card = await screen.findByRole("status", { name: "Yêu cầu kiểm định" });
    expect(within(card).getByText("Đang soạn nháp")).toBeTruthy();
    const form = calls.find((call) => call.path === "/api/gateway/audit")!.init!.body as FormData;
    expect(form.get("description")).toBe("Hồ sơ khám bệnh.");
    const history = screen.getByRole("region", { name: "Lịch sử kiểm định của bạn" });
    const open = await within(history).findByRole("link", { name: /^Mở yêu cầu kiểm định lúc/ });
    expect(open.getAttribute("href")).toBe("/user?run=req-1");
    expect(within(history).getByText("Đang soạn nháp")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu kiểm định" })).toHaveProperty("disabled", true);
    expect(screen.queryByRole("button", { name: "Thông báo (1 mới)" })).toBeNull();

    current = [{ ...drafting, status: "bi_tu_choi", reason: "Thiếu mô tả.", decided_at: "2026-12-13T09:10:00Z" }];
    const poll = intervals.mock.calls.find(([, delay]) => delay === 15_000)?.[0];
    await act(async () => { if (typeof poll === "function") poll(); });
    expect(await within(card).findByText("Thiếu mô tả.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thông báo (1 mới)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu kiểm định" })).toHaveProperty("disabled", false);
  });

  it("đã có chính sách thì kiểm định ngay; bản che hết thiếu chính sách thì khóa nút", async () => {
    serve({ "/api/gateway/me": ok(ACCOUNT), "/api/gateway/policy": known([["khac"], ["b", "c"]], [["khac"]]) });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    expect(await screen.findByText(/chưa có Knowledge Graph công khai/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu kiểm định" })).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByRole("button", { name: /chỉ che nhạy cảm/ }));
    expect(screen.getByRole("button", { name: "Kiểm định dữ liệu" })).toHaveProperty("disabled", false);
  });

  it("mở lại yêu cầu chưa kiểm định từ lịch sử", async () => {
    window.history.replaceState({}, "", "/user?run=req-1");
    serve({ "/api/gateway/me": ok(ACCOUNT), "/api/gateway/runs/req-1": ok({ policy_request: { ...drafting, status: "cho_duyet" } }) });
    render(<UserPortal />);
    const card = await screen.findByRole("status", { name: "Yêu cầu kiểm định" });
    expect(within(card).getByText("Chờ duyệt chính sách")).toBeTruthy();
    expect(screen.queryByText("Đang tải kết quả kiểm định…")).toBeNull();
  });

  it("hướng dẫn tải từng file và mở chính sách bằng nút riêng", async () => {
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/policy": ok({ version: 3, threshold: 0.09, threshold_max: 0.09, updated_at: null, updated_by: null, relations: { nhay_cam: [], che_het: [] } }),
      "/api/gateway/audit": () => ({ status: 422, body: {
        detail: "kg_goc.tsv có quan hệ không có trong chính sách quan hệ hiện hành của loại dữ liệu này (kiểm tra đã chọn đúng loại dữ liệu chưa): leads_project.",
        error: "format",
      } }),
    });
    const { container } = render(<UserPortal />);
    await chooseFiles();
    const upload = screen.getByRole("region", { name: "Tải file" });
    expect(within(upload).getByRole("status").textContent).toContain("3/3 file đã chọn");
    expect([...upload.querySelectorAll('input[type="file"]')].map((input) => input.getAttribute("aria-label")))
      .toEqual(UPLOAD_FILES.map(([label]) => label));
    for (const [label, name] of UPLOAD_FILES) {
      expect(within(upload).getByRole("button", { name: `Đổi file ${label}`, description: (hint) => hint.startsWith(name) })).toBeTruthy();
    }
    expect(screen.queryByLabelText(/quan_he/)).toBeNull();
    // jsdom chưa có showModal/close của HTMLDialogElement.
    const dialog = container.querySelector("dialog")!;
    Object.assign(dialog, {
      showModal: () => { dialog.open = true; },
      close: () => { dialog.open = false; fireEvent(dialog, new Event("close")); },
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    const selection = screen.getByRole("region", { name: "Loại dữ liệu" });
    fireEvent.click(within(selection).getByRole("button", { name: "Xem chính sách" }));
    const policyDialog = await screen.findByRole("dialog", { name: "Chính sách hiện hành" });
    expect(await within(policyDialog).findByText("Phiên bản 3")).toBeTruthy();
    expect(upload.contains(policyDialog)).toBe(false);
    fireEvent.click(within(policyDialog).getByRole("button", { name: "Đóng" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("chưa đúng định dạng");
    expect(alert.textContent).toContain("chính sách quan hệ hiện hành");
    expect(screen.queryByRole("region", { name: "Kết quả kiểm định" })).toBeNull();
  });

  it("hiện lỗi định dạng file và trạng thái đang chạy", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) === "/api/gateway/me") return new Response(JSON.stringify(ACCOUNT), { status: 200 });
      await gate;
      return new Response(JSON.stringify({ detail: "ban_nhap.tsv dòng 3: cần đúng 3 cột.", error: "format" }), { status: 422 });
    }));
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    expect(screen.getByRole("button", { name: "Đang kiểm định…" })).toHaveProperty("disabled", true);
    release();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("chưa đúng định dạng");
    expect(alert.textContent).toContain("cần đúng 3 cột");
  });
});
