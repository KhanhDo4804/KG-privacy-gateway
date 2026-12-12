// Cổng phát hành của Gateway và số thật của thang Fix cho bản che hết.
//
// "Chỉ che nhạy cảm": policy.release_gate trong company_rag/plan_v3_2.json, chốt trước khi chấm.
// "Che hết": cổng theo %, chốt ngày 12/12/2026 SAU KHI đã thấy kết quả Phase FM (reports/v3/phase_FM.md,
// mục "Cổng theo %"). Đạt khi cận trên Wilson 95% của tỉ lệ đoán đúng top-1 (phương pháp cấu trúc mạnh nhất)
// ≤ ngưỡng, và không truy vấn nào bị mất. Mốc 9% lấy theo ngưỡng 0,09 của EMA Policy 0070 / Health Canada PRCI,
// chỉ là mốc tham chiếu. Cổng cũ (so với kỳ vọng đoán ngẫu nhiên hai bước) giữ làm số tham khảo.

import { LOG, type DataType, type FixStep } from "./data";

export const FULL_THRESHOLD_DEFAULT = 0.09;
const THRESHOLD_KEY = "gateway.fullThreshold";
const LOG_KEY = "gateway.log";

export const THRESHOLD_SOURCE =
  "Mốc 9% theo ngưỡng rủi ro 0,09 của EMA Policy 0070 và Health Canada PRCI khi công bố công khai dữ liệu lâm sàng, " +
  "tương đương mỗi người lẫn trong nhóm khoảng 11 người. EMA đo theo kích thước nhóm trùng thông tin; Gateway đo tỉ lệ " +
  "đoán đúng top-1 trên đồ thị. Hai cách đo khác nhau nên 9% chỉ là mốc tham chiếu, không phải chuẩn bắt buộc.";

// ---------- Số thật: thang Fix, seed 4242, KG công khai mức vừa (reports/v3/full_mask_gate_percent.json) ----------

export type LadderStep = "original" | "generalize" | "rare_values";

export interface StepStats {
  step: LadderStep;
  label: string;
  strongest: string;
  hits: number;
  total: number;
  lower: number;
  upper: number;
  /** Kỳ vọng đoán ngẫu nhiên hai bước: chỉ là số tham khảo của cổng cũ. */
  control: number;
  oldGate: boolean;
  queries: { exact: number; coarse: number; lost: number };
  /** Phần fact thường giữ nguyên giá trị chi tiết. */
  detail: number;
}

export const FULL_MASK_MID_4242: StepStats[] = [
  { step: "original", label: "Gốc", strongest: "Jaccard", hits: 196, total: 600, lower: 0.29034600761521895,
    upper: 0.365192715402864, control: 0.50917, oldGate: false, queries: { exact: 9, coarse: 0, lost: 0 }, detail: 1 },
  { step: "generalize", label: "Sau bước 1 · tổng quát hóa", strongest: "Personalized PageRank", hits: 25, total: 600,
    lower: 0.02837972965493859, upper: 0.060785162940953735, control: 8.429672, oldGate: false,
    queries: { exact: 6, coarse: 3, lost: 0 }, detail: 0.4916047972587093 },
  { step: "rare_values", label: "Sau bước 2 · lược bỏ giá trị hiếm", strongest: "Personalized PageRank", hits: 22, total: 600,
    lower: 0.024336895975690734, upper: 0.05489161363033859, control: 8.159146, oldGate: false,
    queries: { exact: 6, coarse: 3, lost: 0 }, detail: 0.47481439177612794 },
];

// ---------- Định dạng ----------

export const pct = (value: number, digits = 1) => `${(value * 100).toFixed(digits).replace(".", ",")}%`;
export const interval = (s: StepStats) => `${pct(s.lower).slice(0, -1)}–${pct(s.upper)}`;
export const queriesText = (q: StepStats["queries"]) => `${q.exact} đúng · ${q.coarse} gộp · ${q.lost} mất`;

// ---------- Ngưỡng đang áp dụng (bản mẫu: lưu trong trình duyệt, chưa có API chính sách) ----------

export function validThreshold(value: number): boolean {
  return Number.isFinite(value) && value > 0 && value <= FULL_THRESHOLD_DEFAULT;
}

export function readFullThreshold(): number {
  try {
    const value = Number(window.localStorage.getItem(THRESHOLD_KEY));
    if (window.localStorage.getItem(THRESHOLD_KEY) !== null && validThreshold(value)) return value;
  } catch { /* trình duyệt chặn lưu tạm */ }
  return FULL_THRESHOLD_DEFAULT;
}

export interface LogEntry { time: string; text: string }

export function readLog(): LogEntry[] {
  let stored: LogEntry[] = [];
  try { stored = JSON.parse(window.localStorage.getItem(LOG_KEY) ?? "[]") as LogEntry[]; } catch { stored = []; }
  return [...stored, ...LOG];
}

/** Đổi ngưỡng bản che hết. Chỉ được đặt chặt hơn mốc 9%. Mỗi lần đổi ghi một dòng vào nhật ký. */
export function saveFullThreshold(value: number, actor: string, now = new Date()): void {
  if (!validThreshold(value)) throw new Error("Ngưỡng phải lớn hơn 0 và không vượt 9%.");
  const before = readFullThreshold();
  if (Math.abs(before - value) < 1e-12) return;
  const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  const entry = { time, text: `${actor} đổi ngưỡng bản che hết ${pct(before)} → ${pct(value)}` };
  try {
    window.localStorage.setItem(THRESHOLD_KEY, String(value));
    const stored = JSON.parse(window.localStorage.getItem(LOG_KEY) ?? "[]") as LogEntry[];
    window.localStorage.setItem(LOG_KEY, JSON.stringify([entry, ...stored]));
  } catch { /* trình duyệt chặn lưu tạm */ }
}

// ---------- Cổng ----------

export interface ReleaseGate { label: string; conditions: string[]; short: string; note: string }

export function releaseGates(threshold = readFullThreshold()): Record<DataType, ReleaseGate> {
  return {
    two: {
      label: "Chỉ che nhạy cảm",
      conditions: [
        "0 vi phạm luật một node trung gian",
        "0 cờ kiểm tra schema G",
        "Giữ ít nhất 85% fact thường",
        "Sai số trung vị của truy vấn nghiệp vụ ≤ 20%",
      ],
      short: "0 vi phạm · 0 cờ schema · giữ ≥ 85% fact thường · sai số trung vị ≤ 20%",
      note: "% người có thể bị nhận ra chỉ để tham khảo, không quyết định Đạt. Chưa đạt thì Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu duyệt.",
    },
    full: {
      label: "Che hết",
      conditions: [
        `Cận trên khoảng tin cậy 95% của tỉ lệ đoán đúng (phương pháp cấu trúc mạnh nhất) ≤ ${pct(threshold)}`,
        "Không truy vấn nghiệp vụ nào bị mất (trả lời đúng hoặc ở mức gộp đều được)",
      ],
      short: `cận trên ≤ ${pct(threshold)} · không truy vấn nào mất`,
      note: "Cổng xét cận trên của khoảng tin cậy, không xét con số % ở giữa. Chưa đạt thì Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu duyệt.",
    },
  };
}

export function fullGatePasses(stats: StepStats, threshold: number): boolean {
  return stats.upper <= threshold && stats.queries.lost === 0;
}

// ---------- Kết quả hiển thị cho cổng nhân viên ----------

export interface Figure { pct: string; count: string; interval?: string; mark?: string }

export interface Outcome {
  beforePass: boolean;
  afterPass: boolean;
  before: Figure;
  after: Figure;
  fixSteps: FixStep[];
}

const TWO_OUTCOME: Outcome = {
  beforePass: false,
  afterPass: true,
  before: { pct: "10,2%", count: "61 trên 600 nhân viên" },
  after: { pct: "0%", count: "0 trên 600 nhân viên" },
  fixSteps: [
    { label: "Đã chuyển về node có tên", value: "1.959 fact thường", note: "Phát hiện bằng kiểm tra schema theo chính sách" },
    { label: "Người có thể bị nhận ra", value: "10,2% → 0%", note: "61 → 0 trên 600 nhân viên" },
    { label: "Fact thường giữ lại", value: "100%", note: "Không mất thông tin nghiệp vụ" },
  ],
};

function figure(stats: StepStats, threshold: number): Figure {
  return {
    pct: pct(stats.hits / stats.total),
    count: `${stats.hits} trên ${stats.total} nhân viên`,
    interval: `Khoảng tin cậy 95%: ${interval(stats)}`,
    mark: `Mốc phát hành: cận trên ≤ ${pct(threshold)}`,
  };
}

/** Thang Fix dừng ở bước đầu tiên Đạt; không bước nào Đạt thì lấy bản sau bước cuối. */
export function fullMaskLadder(threshold: number, steps = FULL_MASK_MID_4242) {
  const [original, ...fixes] = steps;
  const stop = fixes.find((stats) => fullGatePasses(stats, threshold)) ?? null;
  return { original, fixes, stop, final: stop ?? fixes[fixes.length - 1] };
}

export function outcomeFor(type: DataType, threshold = readFullThreshold()): Outcome {
  if (type === "two") return TWO_OUTCOME;
  const { original, fixes, stop, final } = fullMaskLadder(threshold);
  const ran = stop ? fixes.slice(0, fixes.indexOf(stop) + 1) : fixes;
  const stepSummary = (stats: StepStats, index: number): FixStep => {
    if (!ran.includes(stats)) {
      return { label: `Bước ${index + 1} · ${index ? "Lược bỏ giá trị hiếm" : "Tổng quát hóa"}`, value: "Không cần chạy",
        note: `Đã Đạt ở bước ${ran.length}` };
    }
    const passed = fullGatePasses(stats, threshold);
    return {
      label: `Bước ${index + 1} · ${index ? "Lược bỏ giá trị hiếm" : "Tổng quát hóa"}`,
      value: pct(stats.hits / stats.total),
      note: `${stats.hits} người · cận trên ${pct(stats.upper)} · ${passed ? "Đạt" : "Chưa đạt"}`,
    };
  };
  return {
    beforePass: fullGatePasses(original, threshold),
    afterPass: stop !== null,
    before: figure(original, threshold),
    after: figure(final, threshold),
    fixSteps: [
      ...fixes.map(stepSummary),
      { label: "Truy vấn nghiệp vụ", value: queriesText(final.queries), note: "Truy vấn theo kỹ năng và năm vào làm trả lời ở mức gộp" },
      { label: "Giữ nguyên giá trị chi tiết", value: pct(final.detail, 0), note: "Phần còn lại đã được gộp lên mức chung hơn hoặc lược bỏ" },
    ],
  };
}
