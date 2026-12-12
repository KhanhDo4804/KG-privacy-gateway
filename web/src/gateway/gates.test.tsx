import { describe, expect, it } from "vitest";
import { FULL_THRESHOLD_DEFAULT, fullGatePasses, fullMaskLadder, releaseGates, validThreshold, type StepStats } from "./gates";

// Số thật: thang Fix bản che hết, seed 4242, KG công khai mức vừa (reports/v3/full_mask_gate_percent.json).
const FULL_MASK_MID_4242: StepStats[] = [
  { step: "original", label: "Gốc", strongest: "Jaccard", hits: 196, total: 600, lower: 0.29034600761521895,
    upper: 0.365192715402864, control: 0.50917, oldGate: false, queries: { exact: 9, coarse: 0, lost: 0 }, detail: 1 },
  { step: "generalize", label: "Sau bước 1 · tổng quát hóa", strongest: "Personalized PageRank", hits: 25, total: 600,
    lower: 0.02837972965493859, upper: 0.060785162940953735, control: 8.429672, oldGate: false,
    queries: { exact: 6, coarse: 3, lost: 0 }, detail: 0.4916047972587093 },
  { step: "rare_values", label: "Sau bước 2 · lược bỏ giá trị hiếm", strongest: "Personalized PageRank", hits: 22, total: 600,
    lower: 0.024336895975690734, upper: 0.05489161363033859, control: 8.159146, oldGate: false,
    queries: { exact: 6, coarse: 3, lost: 0 }, detail: 0.47481439177612794 },
];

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

  it("ngưỡng hợp lệ chỉ khi lớn hơn 0 và không vượt 9%; mô tả cổng ghi đúng ngưỡng", () => {
    expect(validThreshold(0.09)).toBe(true);
    expect(validThreshold(0.06)).toBe(true);
    expect(validThreshold(0.0901)).toBe(false);
    expect(validThreshold(0)).toBe(false);
    expect(validThreshold(Number.NaN)).toBe(false);
    expect(releaseGates(0.06).full.short).toBe("cận trên ≤ 6,0% · không truy vấn nào mất");
  });
});
