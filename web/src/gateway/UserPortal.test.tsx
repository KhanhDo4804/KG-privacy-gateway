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

const auditMetrics = { strongest: "ppr_pagerank", hits: 61, subjects: 600, rate: 61 / 600,
  wilson_95: [0.08, 0.128] as [number, number], retained_ordinary_fraction: 0.88,
  violations: 448, schema_flags: 1959, median_relative_error: 0.071 };
const AUDIT: RunResult = {
  run_id: "run-two", kind: "nhay_cam", stage: "audit", passed: false, result: "Chưa đạt",
  reasons: [], metrics: auditMetrics, exposed: EXPOSED, exposed_count: 61, seconds: 1,
  exposed_people: [{ name: "Nguyễn Minh An", shared_fields: ["has_skill", "born_in"] }],
};
const FIX: RunResult = {
  ...AUDIT, stage: "fix", passed: true, result: "Đạt", exposed: [], exposed_count: 0, exposed_people: [],
  metrics: { ...auditMetrics, violations: 0, schema_flags: 0, hits: 0, rate: 0 },
};
const FAILED_FIX: RunResult = {
  ...FIX, passed: false, result: "Chưa đạt", metrics: { ...FIX.metrics, retained_ordinary_fraction: 0.6 },
  steps: [{ step: "relabel", label: "Chuyển fact thường về node có tên", changed: 120, passed: false, metrics: FIX.metrics }],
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
    const payload = body instanceof Blob || typeof body === "string" ? body : JSON.stringify(body);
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
  // jsdom chưa có showModal/close của HTMLDialogElement.
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.open = true; },
    close(this: HTMLDialogElement) { this.open = false; this.dispatchEvent(new Event("close")); },
  });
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

  it("tạo và tải bản chia sẻ từ bản nháp, có thể thêm hoặc bỏ KG công khai", async () => {
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/fix-full-mask": (init) => {
        const headers: Record<string, string> = { "X-Fix-Changed": "1" };
        if ((init?.body as FormData).has("kg_cong_khai")) headers["X-Fix-Removed"] = "2";
        return { status: 200, body: new Blob(["ANO_00001\tjoined_year\tYEAR_RANGE_2022_2024"]), headers };
      },
    });
    render(<UserPortal />);
    fireEvent.click(await screen.findByRole("button", { name: /Dữ liệu che hết/ }));
    const start = screen.getByRole("button", { name: "Tạo bản chia sẻ" });
    expect(start).toHaveProperty("disabled", true);
    expect(screen.queryByLabelText("Knowledge Graph gốc")).toBeNull();
    expect(screen.queryByText("Kiểm định dữ liệu")).toBeNull();
    expect(screen.queryByLabelText("Bảng ánh xạ")).toBeNull();
    fireEvent.change(screen.getByLabelText("Bản nháp đã che hết"), { target: { files: [new File(["file"], "file.tsv")] } });
    fireEvent.click(start);
    expect(await screen.findByText("Đã tổng quát hóa 1 dòng dữ liệu.")).toBeTruthy();
    const form = calls.find(call => call.path.endsWith("/fix-full-mask"))!.init!.body as FormData;
    expect([...form.keys()].sort()).toEqual(["ban_nhap", "kind"]);
    expect(calls.some(call => call.path.endsWith("/audit"))).toBe(false);
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const result = await screen.findByRole("region", { name: "Bản chia sẻ đã sẵn sàng" });
    fireEvent.click(within(result).getByRole("button", { name: "Tải xuống" }));
    expect(download).toHaveBeenCalledTimes(1);
    expect(download.mock.instances[0]).toHaveProperty("download", "ban_chia_se.tsv");
    expect(screen.queryByText("Thử đoán danh tính")).toBeNull();
    const kg = new File(["PUB_1\tx\tSKILL_A"], "kg.tsv");
    fireEvent.change(screen.getByLabelText("KG công khai (tùy chọn)"), { target: { files: [kg] } });
    expect(screen.queryByRole("region", { name: "Bản chia sẻ đã sẵn sàng" })).toBeNull();
    fireEvent.click(start);
    expect(await screen.findByText(/Đã bỏ 2 dòng thông tin thường/)).toBeTruthy();
    const posted = calls.filter(call => call.path.endsWith("/fix-full-mask")).at(-1)!.init!.body as FormData;
    expect([...posted.keys()].sort()).toEqual(["ban_nhap", "kg_cong_khai", "kind"]);
    fireEvent.click(screen.getByRole("button", { name: "Bỏ file KG công khai" }));
    expect(screen.queryByText(/Đã bỏ 2 dòng thông tin thường/)).toBeNull();
    expect(start).toHaveProperty("disabled", false);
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
    expect(screen.getByRole("meter", { name: "Tỷ lệ đoán đúng" }).getAttribute("aria-valuetext")).toBe("10,17%");
    expect(screen.getByText("539 người")).toBeTruthy();
    const checks = within(screen.getByRole("table", { name: "Điều kiện kiểm định" }));
    expect(checks.getByText("1.959")).toBeTruthy();
    expect(checks.getByText("Chưa đo")).toBeTruthy();
    expect(checks.getAllByRole("img", { name: "Chưa đạt" })).toHaveLength(2);
    expect(checks.queryByText("Thông tin thường giữ lại")).toBeNull();
    expect(screen.queryByText("Personalized PageRank")).toBeNull();
    const people = within(screen.getByRole("table", { name: "Nhân viên bị nhận ra" }));
    expect(people.getByText("Trần Minh Bình")).toBeTruthy();
    expect(people.getByText("Gán nhầm sang phần nhạy cảm ở các mục Phòng ban, Kỹ năng.")).toBeTruthy();
    expect(people.getByText(/qua các mối liên hệ trong dữ liệu/)).toBeTruthy();
    fireEvent.click(screen.getByText("Vì sao chưa đạt?"));
    const reasons = within(screen.getByRole("list", { name: "Lý do chưa đạt" }));
    expect(reasons.getByText(/448 mã ẩn danh có ít nhất một chi tiết chung/)).toBeTruthy();
    expect(reasons.getByText(/1\.959 chỗ gắn thông tin thường với mã ẩn danh/)).toBeTruthy();
    for (const reason of informationReasons) expect(reasons.getByText(reason)).toBeTruthy();
    expect(reasons.getAllByRole("listitem")).toHaveLength(2 + informationReasons.length);
    expect(screen.queryByRole("heading", { name: "Thông tin còn giữ được" })).toBeNull();
    expect(screen.queryByRole("list", { name: "Mã ẩn danh bị nhận ra" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sửa" }));
    expect(await screen.findByText("Gateway không nhận ra ai trong lần thử này.")).toBeTruthy();
    expect(checks.getByRole("columnheader", { name: "Trước sửa" })).toBeTruthy();
    expect(checks.getByRole("columnheader", { name: "Sau sửa" })).toBeTruthy();
    expect(screen.queryByText("Thông tin làm lộ danh tính")).toBeNull();
    expect(screen.queryByRole("table", { name: "Nhân viên bị nhận ra" })).toBeNull();
  });

  it("đếm từng người theo loại thông tin trùng khớp và lọc danh sách tại chỗ", async () => {
    const result = {
      ...AUDIT, exposed_count: 3,
      metrics: { ...auditMetrics, hits: 3, rate: 3 / 600, named_sensitive_facts: 0, median_relative_error: null,
        checks: { strict: false, schema: false, retained: true, relative_error: "khong_ap_dung", named_sensitive: true } },
      exposed_people: [
        { name: "An", shared_fields: ["has_skill", "works_on_project"] },
        { name: "Bình", shared_fields: ["has_skill"] },
        { name: "Chi", shared_fields: [] },
      ],
    };
    const calls = serve({ "/api/gateway/me": ok(ACCOUNT), "/api/gateway/audit": ok(result) });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    const chart = within(await screen.findByRole("region", { name: "Thông tin làm lộ danh tính" }));
    expect(screen.queryByText("Sai số trung vị của truy vấn")).toBeNull();
    const skill = chart.getByRole("button", { name: "Kỹ năng 2 người" });
    const project = chart.getByRole("button", { name: "Dự án 1 người" });
    const list = within(screen.getByRole("region", { name: "Nhân viên bị nhận ra" }));
    fireEvent.click(skill);
    expect(skill.getAttribute("aria-pressed")).toBe("true");
    expect(list.queryByText("Chi")).toBeNull();
    fireEvent.click(project);
    expect(list.getByText("An")).toBeTruthy();
    expect(list.queryByText("Bình")).toBeNull();
    fireEvent.click(list.getByRole("button", { name: "Bỏ lọc" }));
    expect(list.getAllByRole("rowheader")).toHaveLength(3);
    expect(calls.filter(call => call.path.endsWith("/audit"))).toHaveLength(1);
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
    fireEvent.click(screen.getByRole("button", { name: "Sửa" }));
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
      "/api/gateway/audit": ok(AUDIT),
      "/api/gateway/runs/run-two/fix": ok(FAILED_FIX),
      "/api/gateway/runs/run-two/exception": (init) => ({ status: 200, body: init?.method === "POST" ? pending : approved }),
      "/api/gateway/runs/run-two/export": () => ({ status: 200, body: new Blob(["# XUẤT THEO NGOẠI LỆ\n"]),
        headers: { "Content-Disposition": 'attachment; filename="ban_nhap_da_sua_ngoai_le.tsv"' } }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    // Trước Fix không có nút ngoại lệ: phải Fix trước.
    expect(await screen.findByRole("button", { name: "Sửa" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Gửi yêu cầu ngoại lệ" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sửa" }));
    expect(await screen.findByText("Kết quả sau khi sửa")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tải bản đã sửa" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/sửa file rồi kiểm định lại/)).toBeTruthy();
    const send = screen.getByRole("button", { name: "Gửi yêu cầu ngoại lệ" });
    expect(send).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText(/Vì sao cần gửi bản này/), { target: { value: "Đối tác cần gấp cho kiểm toán quý" } });
    fireEvent.click(send);
    expect(await screen.findByText("Đang chờ Admin duyệt")).toBeTruthy();
    const post = calls.find((call) => call.path === "/api/gateway/runs/run-two/exception" && call.init?.method === "POST")!;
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

  it("xem nội dung và thống kê file vừa chọn ngay trong trình duyệt, không gọi máy chủ", async () => {
    const calls = serve({ "/api/gateway/me": ok(ACCOUNT) });
    render(<UserPortal />);
    await screen.findByText("Nhân viên 1");
    expect(screen.queryByRole("button", { name: "Xem File cần kiểm định" })).toBeNull();
    const lines = ["ANO_00001\tsalary_band\tSALARY_BAND_03", "Lê An\thas_skill\tSKILL_A", "Lê An\thas_skill\tSKILL_A", "thiếu cột",
      ...Array.from({ length: 60 }, (_, index) => `Người ${index}\thas_skill\tSKILL_B`)];
    fireEvent.change(screen.getByLabelText("File cần kiểm định"), { target: { files: [new File([lines.join("\r\n")], "nhap.tsv")] } });
    const before = calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Xem File cần kiểm định" }));
    const viewer = within(screen.getByRole("dialog", { name: "File cần kiểm định" }));
    const rows = within(await viewer.findByRole("table", { name: "Nội dung file" }));
    expect(viewer.getByText("Dòng dữ liệu").nextElementSibling!.textContent).toBe("64");
    expect(viewer.getByText("Dòng gắn mã ANO_").nextElementSibling!.textContent).toBe("1");
    expect(viewer.getByText("1 dòng sai số cột, 1 dòng lặp lại.")).toBeTruthy();
    expect(rows.getAllByRole("rowheader")).toHaveLength(50);
    fireEvent.click(viewer.getByRole("button", { name: "Trang sau" }));
    expect(viewer.getByText("Người 59")).toBeTruthy();
    fireEvent.click(viewer.getByRole("button", { name: "Dải lương 1" }));
    expect(viewer.getByText("SALARY_BAND_03")).toBeTruthy();
    expect(viewer.queryByText("SKILL_B")).toBeNull();
    expect(calls).toHaveLength(before);
  });

  it("chọn từng cách tấn công để xem tỷ lệ và danh sách riêng", async () => {
    const row = (hits: number) => ({ hits, rate: hits / 600, wilson_95: null });
    const result: RunResult = {
      ...AUDIT, metrics: { ...auditMetrics, hits: 2, rate: 2 / 600 }, exposed_count: 2,
      methods: { ppr_pagerank: row(2), jaccard: row(1), adamic_adar: row(0), random_global: row(1) },
      exposed_people: [{ name: "An", shared_fields: ["has_skill"] }, { name: "Bình", shared_fields: [] }],
      method_people: {
        ppr_pagerank: [{ name: "An", shared_fields: ["has_skill"] }, { name: "Bình", shared_fields: [] }],
        jaccard: [{ name: "Chi", shared_fields: ["works_on_project"] }], adamic_adar: [],
        random_global: [{ name: "Dũng", shared_fields: ["has_skill"] }],
      },
    };
    serve({ "/api/gateway/me": ok(ACCOUNT), "/api/gateway/audit": ok(result) });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    const attacks = within(await screen.findByRole("region", { name: "Kết quả từng cách tấn công" }));
    const list = () => within(screen.getByRole("region", { name: "Nhân viên bị nhận ra" }));
    expect(attacks.getByRole("button", { name: /PageRank.*Mạnh nhất.*2 người/ }).getAttribute("aria-pressed")).toBe("true");
    expect(list().getAllByRole("rowheader")).toHaveLength(2);
    const jaccard = attacks.getByRole("button", { name: /Jaccard.*1 người · 0,17%/ });
    fireEvent.click(jaccard);
    expect(jaccard.getAttribute("aria-pressed")).toBe("true");
    expect(list().getByText("Chi")).toBeTruthy();
    expect(list().queryByText("An")).toBeNull();
    fireEvent.click(attacks.getByRole("button", { name: /Ngẫu nhiên toàn cục/ }));
    expect(list().getByText("Đoán trúng do may rủi.")).toBeTruthy();
    expect(screen.queryByText("Thông tin làm lộ danh tính")).toBeNull();
    fireEvent.click(attacks.getByRole("button", { name: /Adamic/ }));
    expect(list().getByText("Cách tấn công này không nhận ra ai.")).toBeTruthy();
  });

  it("đăng nhập lại: thấy ngoại lệ đã duyệt, mở lần cũ và tải theo ngoại lệ", async () => {
    const approved = { status: "approved", reason: "Đối tác cần gấp cho kiểm toán quý", requested_at: "2026-12-12T10:00:00+00:00",
      account: ACCOUNT.email, decided_at: "2026-12-12T10:05:00+00:00", decided_by: "admin", note: "Chỉ gửi cho đối tác A" };
    const brief = (result: RunResult) => ({ passed: result.passed, result: result.result, exposed_count: result.exposed_count,
      seconds: result.seconds, steps: null, metrics: result.metrics });
    const strip = ({ exposed_people: _, ...rest }: RunResult) => rest;
    const row = { run_id: "run-two", created_at: "2026-12-12T09:58:00+00:00", kind: "nhay_cam", audit: brief(AUDIT),
      fix: brief(FAILED_FIX), exception: approved, exports: 0, last_export: null, policy_version: 3,
      policy_current_version: 3, can_fix: false, can_export: true, export_by_exception: true };
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": ok({ runs: [row], total: 1 }),
      "/api/gateway/runs/run-two": ok({
        ...row, audit_result: strip(AUDIT), fix_result: strip(FAILED_FIX),
        uploaded_files: {
          ban_nhap: { name: "bản nháp tháng 12.tsv", bytes: 480 },
          anh_xa: { name: "anh_xa.tsv", bytes: 85 },
          kg_goc: { name: "kg_goc.tsv", bytes: 720 },
        },
      }),
      "/api/gateway/runs/run-two/files/anh_xa": () => ({ status: 200,
        body: "ANO_00001\tNguyễn Diệu Hạnh\nANO_00002\tNgô Phương Chi\n" }),
      "/api/gateway/runs/run-two/export": () => ({ status: 200, body: new Blob(["# XUẤT THEO NGOẠI LỆ\n"]),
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
    expect(within(history).queryByRole("table")).toBeNull();
    fireEvent.click(within(history).getByRole("button", { name: "Lịch sử kiểm định của bạn" }));
    expect(within(history).getByText("Đã duyệt")).toBeTruthy();
    expect(within(history).queryByRole("columnheader", { name: "Loại dữ liệu" })).toBeNull();
    expect(within(history).queryByText("Chỉ che nhạy cảm")).toBeNull();

    const href = within(notices).getByRole("link", { name: /Yêu cầu ngoại lệ · Chỉ che nhạy cảm/ }).getAttribute("href");
    expect(href).toBe("/user?run=run-two");
    portal.unmount();
    window.history.pushState({}, "", href);
    render(<UserPortal />);
    expect(await screen.findByText(/Đang xem lần kiểm định lúc/)).toBeTruthy();
    expect(screen.getByText(/không được lưu lại/)).toBeTruthy();
    expect(screen.getByRole("meter").getAttribute("aria-valuetext")).toBe("0,00%");
    fireEvent.click(screen.getByRole("button", { name: "Trước khi sửa" }));
    expect(screen.getByRole("meter").getAttribute("aria-valuetext")).toBe("10,17%");
    expect(screen.getByRole("heading", { name: "Kết quả kiểm định" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sau khi sửa" }));
    expect(screen.getByRole("heading", { name: "Kết quả sau khi sửa" })).toBeTruthy();
    expect(screen.queryByText("Nhân viên bị nhận ra")).toBeNull();
    expect(screen.getByRole("heading", { name: "Chi tiết lần kiểm định" })).toBeTruthy();
    const uploads = screen.getByRole("region", { name: "File đã tải lên" });
    fireEvent.click(within(uploads).getByRole("button", { name: /Bảng ánh xạ/ }));
    const viewer = screen.getByRole("dialog", { name: "Bảng ánh xạ" });
    const content = within(await within(viewer).findByRole("table", { name: "Nội dung file" }));
    expect(content.getByText("Nguyễn Diệu Hạnh")).toBeTruthy();
    expect(within(viewer).queryByText("Đã che")).toBeNull();
    fireEvent.change(within(viewer).getByRole("searchbox"), { target: { value: "ngo phuong" } });
    expect(content.queryByText("Nguyễn Diệu Hạnh")).toBeNull();
    expect(content.getByText("ANO_00002")).toBeTruthy();
    fireEvent.click(within(viewer).getByRole("button", { name: "Đóng" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    for (const [label, name, bytes] of [
      ["File cần kiểm định", "bản nháp tháng 12.tsv", 480],
      ["Bảng ánh xạ", "anh_xa.tsv", 85],
      ["Knowledge Graph gốc", "kg_goc.tsv", 720],
    ]) {
      const slot = within(uploads).getByText(label).parentElement!;
      expect(within(slot).getByText(name)).toBeTruthy();
      expect(within(slot).getByText(`${bytes} byte`)).toBeTruthy();
    }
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

  it("lịch sử: chính sách đã đổi thì khóa nút Sửa; tải lại ngay từ bảng", async () => {
    const brief = (result: RunResult) => ({ passed: result.passed, result: result.result, exposed_count: result.exposed_count,
      seconds: result.seconds, steps: null, metrics: result.metrics });
    const base = { kind: "nhay_cam", exception: null, last_export: null, policy_current_version: 2, export_by_exception: false };
    const old = { ...base, run_id: "run-old", created_at: "2026-12-11T08:00:00+00:00", audit: brief(AUDIT), fix: null,
      exports: 0, policy_version: 1, can_fix: false, can_export: false };
    const done = { ...base, run_id: "run-done", created_at: "2026-12-12T08:00:00+00:00", audit: brief(AUDIT),
      fix: brief(FIX), exports: 1, policy_version: 2, can_fix: false, can_export: true };
    const { exposed_people: _, ...audit } = AUDIT;
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": ok({ runs: [done, old], total: 2 }),
      "/api/gateway/runs/run-old": ok({ ...old, audit_result: { ...audit, run_id: "run-old" }, fix_result: null }),
      "/api/gateway/runs/run-done/export": () => ({ status: 200, body: new Blob(["x\ty\tz\n"]),
        headers: { "Content-Disposition": 'attachment; filename="ban_nhap_da_sua.tsv"' } }),
    });
    const portal = render(<UserPortal />);
    const history = await screen.findByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(within(history).queryByRole("table")).toBeNull();
    fireEvent.click(within(history).getByRole("button", { name: "Lịch sử kiểm định của bạn" }));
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
    expect(screen.getByRole("button", { name: "Sửa" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("link", { name: "Quay lại lịch sử" }).getAttribute("href")).toBe("/user#gw-history");
  });

  it("lần bị từ chối mở ở màn riêng và có thể gửi lại yêu cầu cho đúng lần đó", async () => {
    const rejected = { status: "rejected", reason: "Cần gửi bản đã sửa", note: "Chưa giải thích đủ mục đích gửi.",
      requested_at: "2026-12-12T10:00:00Z", decided_at: "2026-12-12T10:05:00Z" };
    const row = { run_id: "run-two", kind: "nhay_cam", created_at: "2026-12-12T09:58:00Z", policy_version: 1,
      audit: AUDIT, fix: FAILED_FIX, exception: rejected, exports: 0 };
    const pending = { ...rejected, status: "pending", decided_at: null, note: null };
    const intervals = vi.spyOn(window, "setInterval");
    let decided = false;
    const calls = serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/runs": () => ({ status: 200, body: { runs: [decided ? row : { ...row, exception: pending }], total: 1 } }),
      "/api/gateway/runs/run-two": ok({ ...row, audit_result: AUDIT, fix_result: FAILED_FIX }),
      "/api/gateway/runs/run-two/exception": ok({ ...rejected, status: "pending" }),
    });
    const portal = render(<UserPortal />);
    const history = await screen.findByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(within(history).queryByRole("table")).toBeNull();
    fireEvent.click(within(history).getByRole("button", { name: "Lịch sử kiểm định của bạn" }));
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
    const open = within(notices).getByRole("link", { name: /Yêu cầu ngoại lệ · Chỉ che nhạy cảm/ });
    expect(open.getAttribute("href")).toBe("/user?run=run-two");
    portal.unmount();
    window.history.pushState({}, "", "/user?run=run-two");
    render(<UserPortal />);
    const exception = await screen.findByRole("region", { name: "Yêu cầu ngoại lệ" });
    expect(exception.textContent).toContain(rejected.note);
    expect(screen.queryByRole("region", { name: "Tải file" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Lịch sử kiểm định của bạn" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Gửi lại với lý do mới"), { target: { value: "Cần gửi cho đợt kiểm toán nội bộ." } });
    fireEvent.click(screen.getByRole("button", { name: "Gửi yêu cầu ngoại lệ" }));
    expect(await screen.findByText("Đang chờ Admin duyệt")).toBeTruthy();
    expect(calls.some((call) => call.path === "/api/gateway/runs/run-two/exception" && call.init?.method === "POST")).toBe(true);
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
    const description = screen.getByRole("textbox", { name: "Mô tả dữ liệu" });
    expect(description.hasAttribute("placeholder")).toBe(false);
    expect(screen.queryByText(/Không ghi họ tên hay giá trị cụ thể của dữ liệu/)).toBeNull();
    fireEvent.change(description, { target: { value: " Hồ sơ khám bệnh. " } });
    fireEvent.click(await screen.findByRole("button", { name: "Gửi yêu cầu kiểm định" }));

    const card = await screen.findByRole("status", { name: "Yêu cầu kiểm định" });
    expect(within(card).getByText("Đang soạn nháp")).toBeTruthy();
    const form = calls.find((call) => call.path === "/api/gateway/audit")!.init!.body as FormData;
    expect(form.get("description")).toBe("Hồ sơ khám bệnh.");
    const history = screen.getByRole("region", { name: "Lịch sử kiểm định của bạn" });
    expect(within(history).queryByRole("table")).toBeNull();
    fireEvent.click(within(history).getByRole("button", { name: "Lịch sử kiểm định của bạn" }));
    const open = await within(history).findByRole("link", { name: /^Mở yêu cầu kiểm định lúc/ });
    expect(open.getAttribute("href")).toBe("/user?run=req-1");
    expect(within(history).getByText("Đang soạn nháp")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu kiểm định" })).toHaveProperty("disabled", true);
    expect(screen.queryByRole("button", { name: "Thông báo (1 mới)" })).toBeNull();

    current = [{ ...drafting, status: "cho_chon_mien" }];
    const refresh = intervals.mock.calls.find(([, delay]) => delay === 15_000)?.[0];
    await act(async () => { if (typeof refresh === "function") refresh(); });
    expect(await within(history).findByText("Chờ admin chọn miền")).toBeTruthy();
    expect(within(card).getByText(/cần xác định chính sách áp dụng/)).toBeTruthy();

    current = [{ ...drafting, status: "bi_tu_choi", reason: "Thiếu mô tả.", decided_at: "2026-12-13T09:10:00Z" }];
    const poll = intervals.mock.calls.find(([, delay]) => delay === 15_000)?.[0];
    await act(async () => { if (typeof poll === "function") poll(); });
    expect(await within(card).findByText("Thiếu mô tả.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thông báo (1 mới)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu kiểm định" })).toHaveProperty("disabled", false);
  });

  it("đã có chính sách thì kiểm định ngay; bản che hết có nút tạo bản chia sẻ riêng", async () => {
    serve({ "/api/gateway/me": ok(ACCOUNT), "/api/gateway/policy": known([["khac"], ["b", "c"]], [["khac"]]) });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    expect(screen.getByRole("button", { name: "Tạo bản chia sẻ" })).toHaveProperty("disabled", false);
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
    render(<UserPortal />);
    await chooseFiles();
    const upload = screen.getByRole("region", { name: "Tải file" });
    expect(within(upload).getByRole("status").textContent).toContain("3/3 file đã chọn");
    expect([...upload.querySelectorAll('input[type="file"]')].map((input) => input.getAttribute("aria-label")))
      .toEqual(UPLOAD_FILES.map(([label]) => label));
    for (const [label, name] of UPLOAD_FILES) {
      expect(within(upload).getByRole("button", { name: `Đổi file ${label}`, description: (hint) => hint.startsWith(name) })).toBeTruthy();
    }
    expect(screen.queryByLabelText(/quan_he/)).toBeNull();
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
