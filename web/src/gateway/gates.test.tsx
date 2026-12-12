import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import AdminPolicy from "./AdminPolicy";
import { PEOPLE } from "./data";
import {
  FULL_MASK_MID_4242, FULL_THRESHOLD_DEFAULT, fullGatePasses, fullMaskLadder, outcomeFor, readFullThreshold, readLog,
  saveFullThreshold, type StepStats,
} from "./gates";
import UserPortal from "./UserPortal";

// Node mới có sẵn biến toàn cục localStorage (không dùng được nếu thiếu cờ), che mất bản của jsdom.
// Test dùng một Storage trong bộ nhớ; trình duyệt thật không bị ảnh hưởng.
class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length() { return this.data.size; }
  clear() { this.data.clear(); }
  getItem(key: string) { return this.data.has(key) ? this.data.get(key)! : null; }
  key(index: number) { return [...this.data.keys()][index] ?? null; }
  removeItem(key: string) { this.data.delete(key); }
  setItem(key: string, value: string) { this.data.set(key, String(value)); }
}

beforeEach(() => {
  for (const name of ["localStorage", "sessionStorage"] as const) {
    Object.defineProperty(window, name, { value: new MemoryStorage(), configurable: true, writable: true });
  }
});
afterEach(cleanup);

const [original, generalize, rareValues] = FULL_MASK_MID_4242;

describe("Cổng bản che hết theo %", () => {
  it("dùng đúng số mức vừa seed 4242 của Phase FM", () => {
    expect(FULL_MASK_MID_4242.map((s) => s.hits)).toEqual([196, 25, 22]);
    expect(FULL_MASK_MID_4242.map((s) => s.oldGate)).toEqual([false, false, false]);
    expect(FULL_THRESHOLD_DEFAULT).toBe(0.09);
  });

  it("Đạt khi cận trên đúng bằng ngưỡng, Chưa đạt khi vượt", () => {
    expect(fullGatePasses(generalize, generalize.upper)).toBe(true);
    expect(fullGatePasses(generalize, generalize.upper - 1e-9)).toBe(false);
    const atNine: StepStats = { ...generalize, upper: 0.09 };
    expect(fullGatePasses(atNine, 0.09)).toBe(true);
  });

  it("có truy vấn bị mất thì Chưa đạt dù rủi ro thấp", () => {
    const lost: StepStats = { ...rareValues, upper: 0.01, queries: { exact: 6, coarse: 2, lost: 1 } };
    expect(fullGatePasses(lost, 0.09)).toBe(false);
  });

  it("thang dừng ở bước đầu tiên Đạt", () => {
    expect(fullMaskLadder(0.09).stop?.step).toBe("generalize");
    expect(fullMaskLadder(0.06).stop?.step).toBe("rare_values");
    expect(fullMaskLadder(0.05).stop).toBeNull();
    expect(fullGatePasses(original, 0.09)).toBe(false);
  });

  it("kết quả hiển thị đi theo ngưỡng", () => {
    const pass = outcomeFor("full", 0.09);
    expect([pass.beforePass, pass.afterPass]).toEqual([false, true]);
    expect(pass.after.pct).toBe("4,2%");
    expect(pass.after.interval).toBe("Khoảng tin cậy 95%: 2,8–6,1%");
    expect(pass.fixSteps[1].value).toBe("Không cần chạy");
    const strict = outcomeFor("full", 0.05);
    expect(strict.afterPass).toBe(false);
    expect(strict.after.pct).toBe("3,7%");
  });

  it("chỉ cho đặt ngưỡng chặt hơn 9% và ghi nhật ký khi đổi", () => {
    expect(() => saveFullThreshold(0.1, "Hoa Nguyễn")).toThrow();
    expect(() => saveFullThreshold(0, "Hoa Nguyễn")).toThrow();
    saveFullThreshold(0.07, "Hoa Nguyễn", new Date(2026, 11, 12, 9, 5));
    expect(readFullThreshold()).toBe(0.07);
    expect(readLog()[0]).toEqual({ time: "09:05", text: "Hoa Nguyễn đổi ngưỡng bản che hết 9,0% → 7,0%" });
    saveFullThreshold(0.07, "Hoa Nguyễn");
    expect(readLog().filter((entry) => entry.text.includes("đổi ngưỡng"))).toHaveLength(1);
  });

  it("bỏ qua ngưỡng lưu sai và dùng 9%", () => {
    window.localStorage.setItem("gateway.fullThreshold", "0.5");
    expect(readFullThreshold()).toBe(0.09);
  });
});

describe("Cổng nhân viên · bản che hết", () => {
  it("hiện tỉ lệ kèm khoảng tin cậy và mốc, Đạt sau Fix, không có tên thật", () => {
    render(<UserPortal />);
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    expect(screen.getByText("Chưa đạt")).toBeTruthy();
    expect(screen.getByText("Khoảng tin cậy 95%: 29,0–36,5%")).toBeTruthy();
    expect(screen.getByText("Mốc phát hành: cận trên ≤ 9,0%")).toBeTruthy();
    expect(screen.queryByRole("textbox", { name: /Ngưỡng/ })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Fix" }));
    expect(screen.getByText("Đạt")).toBeTruthy();
    // Ô tỉ lệ sau Fix và ô bước 1 (thang dừng ở bước 1).
    expect(screen.getAllByText("4,2%")).toHaveLength(2);
    expect(screen.getByText("Khoảng tin cậy 95%: 2,8–6,1%")).toBeTruthy();
    expect(screen.getByText("Không cần chạy")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Xuất bản đã sửa" })).toHaveProperty("disabled", false);
    for (const person of PEOPLE) expect(document.body.textContent).not.toContain(person.name);
  });

  it("ngưỡng chặt hơn làm bản sau Fix Chưa đạt và khóa nút Xuất", () => {
    saveFullThreshold(0.05, "Hoa Nguyễn");
    render(<UserPortal />);
    fireEvent.click(screen.getByRole("button", { name: /Dữ liệu che hết/ }));
    fireEvent.click(screen.getByRole("button", { name: "Kiểm định dữ liệu" }));
    fireEvent.click(screen.getByRole("button", { name: "Fix" }));
    expect(screen.getByText("Chưa đạt")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Xuất bản đã sửa" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/Có thể bớt trường gửi đi/)).toBeTruthy();
  });
});

describe("Chính sách · ngưỡng bản che hết", () => {
  it("không cho lưu ngưỡng lỏng hơn 9%, lưu ngưỡng chặt hơn và ghi nhật ký", () => {
    render(<AdminPolicy />);
    const input = screen.getByLabelText(/Ngưỡng cận trên/);
    expect((input as HTMLInputElement).value).toBe("9");
    expect(screen.getByText(/EMA Policy 0070 và Health Canada PRCI/)).toBeTruthy();

    fireEvent.change(input, { target: { value: "12" } });
    expect(screen.getByRole("alert").textContent).toContain("không vượt 9%");
    expect(screen.getByRole("button", { name: "Lưu thành v4" })).toHaveProperty("disabled", true);

    fireEvent.change(input, { target: { value: "7,5" } });
    fireEvent.click(screen.getByRole("button", { name: "Lưu thành v4" }));
    expect(readFullThreshold()).toBe(0.075);
    expect(readLog()[0].text).toBe("Hoa Nguyễn đổi ngưỡng bản che hết 9,0% → 7,5%");
  });
});
