// Cổng phát hành của Gateway: điều kiện Đạt, ngưỡng đang áp dụng và cách định dạng số.
// Kết quả của cổng nhân viên do API trả về (api.ts); file này chỉ mô tả cổng.
//
// "Chỉ che nhạy cảm": policy.release_gate trong company_rag/plan_v3_2.json, chốt trước khi chấm.
// "Che hết": cổng theo %, chốt ngày 12/12/2026 SAU KHI đã thấy kết quả Phase FM (reports/v3/phase_FM.md,
// mục "Cổng theo %"). Đạt khi cận trên Wilson 95% của tỉ lệ đoán đúng top-1 (phương pháp cấu trúc mạnh nhất)
// ≤ ngưỡng, và không truy vấn nào bị mất. Mốc 9% lấy theo ngưỡng 0,09 của EMA Policy 0070 / Health Canada PRCI,
// chỉ là mốc tham chiếu. Cổng cũ (so với kỳ vọng đoán ngẫu nhiên hai bước) giữ làm số tham khảo.

import type { LadderReference } from "./api";
import type { DataType } from "./data";

export const FULL_THRESHOLD_DEFAULT = 0.09;

export const THRESHOLD_SOURCE =
  "Mốc 9% theo ngưỡng rủi ro 0,09 của EMA Policy 0070 và Health Canada PRCI khi công bố công khai dữ liệu lâm sàng, " +
  "tương đương mỗi người lẫn trong nhóm khoảng 11 người. EMA đo theo kích thước nhóm trùng thông tin; Gateway đo tỉ lệ " +
  "đoán đúng top-1 trên đồ thị. Hai cách đo khác nhau nên 9% chỉ là mốc tham chiếu, không phải chuẩn bắt buộc.";

// ---------- Kiểu số liệu một bước của thang Fix bản che hết (số tham khảo lấy từ API admin) ----------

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

// ---------- Định dạng ----------

export const pct = (value: number, digits = 1) => `${(value * 100).toFixed(digits).replace(".", ",")}%`;
export const intervalOf = (lower: number, upper: number) => `${pct(lower).slice(0, -1)}–${pct(upper)}`;
export const interval = (s: StepStats) => intervalOf(s.lower, s.upper);
export const queriesText = (q: StepStats["queries"]) => `${q.exact} đúng · ${q.coarse} gộp · ${q.lost} mất`;

// ---------- Ngưỡng ----------
// Ngưỡng đang áp dụng nằm ở máy chủ (data/private/gateway_policy/policy.json), đọc qua GET /api/gateway/policy.
// Chỉ Bảo vệ dữ liệu đổi được (PUT /api/gateway/admin/policy); máy chủ kiểm tra lại 0 < ngưỡng ≤ 9%.

export function validThreshold(value: number): boolean {
  return Number.isFinite(value) && value > 0 && value <= FULL_THRESHOLD_DEFAULT;
}

// ---------- Cổng ----------

export interface ReleaseGate { label: string; conditions: string[]; short: string; note: string }

export function releaseGates(threshold: number): Record<DataType, ReleaseGate> {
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

/** Thang Fix dừng ở bước đầu tiên Đạt; không bước nào Đạt thì lấy bản sau bước cuối. */
export function fullMaskLadder(threshold: number, steps: StepStats[]) {
  const [original, ...fixes] = steps;
  const stop = fixes.find((stats) => fullGatePasses(stats, threshold)) ?? null;
  return { original, fixes, stop, final: stop ?? fixes[fixes.length - 1] };
}

/** Tên hiển thị của 9 phương pháp của bài báo (6 cấu trúc, 3 đối chứng). */
export const METHOD_LABELS: Record<string, string> = {
  common_neighbors: "Common Neighbors", jaccard: "Jaccard", adamic_adar: "Adamic–Adar",
  resource_allocation: "Resource Allocation", weighted_anchor: "Weighted Anchor", ppr_pagerank: "Personalized PageRank",
  random_global: "Ngẫu nhiên toàn cục", random_2hop: "Ngẫu nhiên hai bước", relation_path: "Đường quan hệ",
};

export const LADDER_STEPS: { step: LadderStep; label: string }[] = [
  { step: "original", label: "Gốc" },
  { step: "generalize", label: "Sau bước 1 · tổng quát hóa" },
  { step: "rare_values", label: "Sau bước 2 · lược bỏ giá trị hiếm" },
];
export const EXPOSURE_LABELS: Record<string, string> = { low: "Mức thấp", mid: "Mức vừa", high: "Mức cao" };

/** Một cột của bảng thang Fix (một seed, một mức KG công khai) từ số tham khảo reports/v3/full_mask_gate_percent.json. */
export function ladderSteps(reference: LadderReference["reference"], seed: string, exposure: string): StepStats[] {
  const cells = reference.seeds[seed]?.cells;
  if (!cells) return [];
  return LADDER_STEPS.filter(({ step }) => cells[step]?.[exposure]).map(({ step, label }) => {
    const cell = cells[step][exposure];
    return {
      step, label, strongest: METHOD_LABELS[cell.strongest] ?? cell.strongest, hits: cell.hits, total: cell.subjects,
      lower: cell.wilson_95[0], upper: cell.wilson_95[1], control: cell.reference_random_2hop.control_expected,
      oldGate: cell.reference_random_2hop.passed, queries: cell.queries, detail: cell.retained_ordinary_fraction,
    };
  });
}
