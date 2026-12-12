import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import AdminPolicy from "./AdminPolicy";
import { FULL_MASK_MID_4242 } from "./data";
import {
  FULL_THRESHOLD_DEFAULT, fullGatePasses, fullMaskLadder, readFullThreshold, readLog, saveFullThreshold, type StepStats,
} from "./gates";
import { installMemoryStorage } from "./testStorage";

beforeEach(installMemoryStorage);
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
    expect(fullMaskLadder(0.09, FULL_MASK_MID_4242).stop?.step).toBe("generalize");
    expect(fullMaskLadder(0.06, FULL_MASK_MID_4242).stop?.step).toBe("rare_values");
    expect(fullMaskLadder(0.05, FULL_MASK_MID_4242).stop).toBeNull();
    expect(fullGatePasses(original, 0.09)).toBe(false);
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
