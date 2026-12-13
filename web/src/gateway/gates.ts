// Cổng phát hành của Gateway: điều kiện Đạt, ngưỡng đang áp dụng và cách định dạng số.
// Kết quả của cổng nhân viên do API trả về (api.ts); file này chỉ mô tả cổng.
//
// "Chỉ che nhạy cảm": policy.release_gate trong company_rag/plan_v3_2.json, chốt trước khi chấm.
// Điều kiện "0 fact nhạy cảm nằm trên tên thật" thêm ngày 13/12/2026 (AGENTS.md, reports/ui/phase_LP.md).
export const TWO_KEY_MIN_RETAINED_PERCENT = 85;
export const TWO_KEY_MAX_MEDIAN_ERROR_PERCENT = 20;

export const pct = (value: number, digits = 1) => `${(value * 100).toFixed(digits).replace(".", ",")}%`;
export const intervalOf = (lower: number, upper: number) => `${pct(lower).slice(0, -1)}–${pct(upper)}`;

export const twoKeyGate = {
  label: "Chỉ che nhạy cảm",
  conditions: [
    "0 vi phạm luật một node trung gian",
    "0 cờ kiểm tra schema G",
    "0 fact nhạy cảm nằm trên tên thật",
    `Giữ ít nhất ${TWO_KEY_MIN_RETAINED_PERCENT}% fact thường`,
    `Sai số trung vị của truy vấn nghiệp vụ ≤ ${TWO_KEY_MAX_MEDIAN_ERROR_PERCENT}%`,
  ],
  short: `0 vi phạm · 0 cờ schema · 0 nhạy cảm trên tên thật · giữ ≥ ${TWO_KEY_MIN_RETAINED_PERCENT}% fact thường · sai số trung vị ≤ ${TWO_KEY_MAX_MEDIAN_ERROR_PERCENT}%`,
  note: "% người có thể bị nhận ra chỉ để tham khảo, không quyết định Đạt. Chưa đạt thì Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu duyệt.",
};

/** Tên hiển thị của 9 phương pháp của bài báo (6 cấu trúc, 3 đối chứng). */
export const METHOD_LABELS: Record<string, string> = {
  common_neighbors: "Common Neighbors", jaccard: "Jaccard", adamic_adar: "Adamic–Adar",
  resource_allocation: "Resource Allocation", weighted_anchor: "Weighted Anchor", ppr_pagerank: "Personalized PageRank",
  random_global: "Ngẫu nhiên toàn cục", random_2hop: "Ngẫu nhiên hai bước", relation_path: "Đường quan hệ",
};
