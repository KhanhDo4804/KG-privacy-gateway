import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunResult } from "./api";
import { PEOPLE } from "./data";
import { installMemoryStorage } from "./testStorage";
import UserPortal from "./UserPortal";

// Máy chủ giả: trả đúng dạng phản hồi của audit_demo/gateway.py, số lấy từ bộ demo seed 4242 (phase_UI8).
const ACCOUNT = { email: "lan.tran@minhhoa.test", name: "Lan Trần", dept: "Phòng CNTT", role: "user" };
const EXPOSED = ["ANO_00012", "ANO_00450"];

const fullMetrics = (hits: number, strongest: string, wilson: [number, number], queries = { exact: 9, coarse: 0, lost: 0 }) => ({
  strongest, hits, subjects: 600, rate: hits / 600, wilson_95: wilson, threshold: 0.09, exposure: "mid", queries,
  retained_ordinary_fraction: hits === 196 ? 1 : 0.49, violations: 0, schema_flags: 0, median_relative_error: null,
});

const FULL_AUDIT = {
  run_id: "run-full", kind: "che_het", stage: "audit", passed: false, result: "Chưa đạt",
  reasons: ["Cận trên khoảng tin cậy 95% là 36,5%, vượt ngưỡng 9,0%."],
  metrics: fullMetrics(196, "jaccard", [0.29, 0.365]), exposed: EXPOSED, exposed_count: 196, seconds: 3.9,
} as unknown as RunResult;
const FULL_FIX = {
  ...FULL_AUDIT, stage: "fix", passed: true, result: "Đạt", reasons: [], exposed: ["ANO_00012"], exposed_count: 25,
  metrics: fullMetrics(25, "ppr", [0.028, 0.061], { exact: 6, coarse: 3, lost: 0 }),
  steps: [{ step: "generalize", label: "Bước 1 · Tổng quát hóa", changed: 4451, passed: true,
    metrics: fullMetrics(25, "ppr", [0.028, 0.061], { exact: 6, coarse: 3, lost: 0 }) }],
} as unknown as RunResult;
const FULL_FIX_STRICT = {
  ...FULL_FIX, passed: false, result: "Chưa đạt", reasons: ["Cận trên khoảng tin cậy 95% là 5,5%, vượt ngưỡng 5,0%."],
} as unknown as RunResult;

type Handler = (init?: RequestInit) => { status: number; body: unknown };

function serve(routes: Record<string, Handler>) {
  const calls: { path: string; init?: RequestInit }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    calls.push({ path, init });
    const handler = routes[path];
    const { status, body } = handler ? handler(init) : { status: 404, body: { detail: "Không có" } };
    const payload = body instanceof Blob ? body : JSON.stringify(body);
    return new Response(payload, { status, headers: { "Content-Type": body instanceof Blob ? "text/tab-separated-values" : "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

const ok = (body: unknown): Handler => () => ({ status: 200, body });

async function chooseFiles() {
  await screen.findByText("Lan Trần");
  for (const [label, name] of [
    ["Bản đã che, sắp gửi đi", "ban_nhap.tsv"], ["KG gốc, trước khi che", "kg_goc.tsv"],
    ["Bảng ánh xạ ANO_ → mã nhân viên", "anh_xa.tsv"], ["Chính sách quan hệ (quan_he.csv)", "quan_he.csv"],
  ]) {
    fireEvent.change(screen.getByLabelText(label), { target: { files: [new File(["a\tb\tc\n"], name)] } });
  }
}

beforeEach(() => {
  installMemoryStorage();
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

  it("bản che hết: kiểm định, Fix rồi xuất, không gửi ngưỡng và không hiện tên thật", async () => {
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
    expect([...form.keys()].sort()).toEqual(["anh_xa", "ban_nhap", "kg_goc", "kind", "quan_he"]);
    expect(form.has("threshold")).toBe(false);

    expect(screen.getByText("Khoảng tin cậy 95%: 29,0–36,5%")).toBeTruthy();
    expect(screen.getByText("Mốc phát hành: cận trên ≤ 9,0%")).toBeTruthy();
    expect(screen.getByText(/vượt ngưỡng 9,0%/)).toBeTruthy();
    expect(screen.getByText("ANO_00450")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Xuất bản đã sửa" })).toHaveProperty("disabled", true);

    fireEvent.click(screen.getByRole("button", { name: "Fix" }));
    expect(await screen.findByText("Đạt")).toBeTruthy();
    expect(screen.getByText("Khoảng tin cậy 95%: 2,8–6,1%")).toBeTruthy();
    expect(screen.getByText("Không cần chạy")).toBeTruthy();
    const exportButton = screen.getByRole("button", { name: "Xuất bản đã sửa" });
    expect(exportButton).toHaveProperty("disabled", false);
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("ban_nhap_da_sua.tsv");
    });
    fireEvent.click(exportButton);
    expect(await screen.findByText(/Đã xuất ban_nhap_da_sua.tsv/)).toBeTruthy();
    expect(download).toHaveBeenCalledTimes(1);
    expect(calls.map((call) => call.path)).toContain("/api/gateway/runs/run-full/export");

    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/NV\d{4}|PUB_|SRC_/);
    for (const person of PEOPLE) expect(text).not.toContain(person.name);
    expect(screen.queryByRole("textbox", { name: /Ngưỡng/ })).toBeNull();
  });

  it("sau Fix vẫn Chưa đạt thì khóa nút Xuất và gợi ý ngoại lệ", async () => {
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/audit": ok(FULL_AUDIT),
      "/api/gateway/runs/run-full/fix": ok(FULL_FIX_STRICT),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    fireEvent.click(await screen.findByRole("button", { name: "Fix" }));
    expect(await screen.findByText(/vượt ngưỡng 5,0%/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Xuất bản đã sửa" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/Có thể bớt trường gửi đi/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gửi yêu cầu ngoại lệ" })).toBeTruthy();
  });

  it("hiện lỗi chính sách kèm bảng quan hệ khác với bản đã duyệt", async () => {
    serve({
      "/api/gateway/me": ok(ACCOUNT),
      "/api/gateway/audit": () => ({ status: 422, body: {
        detail: "quan_he.csv khác chính sách đã duyệt ở quan hệ salary_band.", error: "policy",
        differences: [{ quan_he: "salary_band", cot: "loai", da_duyet: "nhay_cam", tai_len: "thuong" }],
      } }),
    });
    render(<UserPortal />);
    await chooseFiles();
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("không khớp chính sách đã duyệt");
    expect(alert.textContent).toContain("salary_band");
    expect(screen.getByRole("cell", { name: "nhay_cam" })).toBeTruthy();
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
