import { relationLabel, structuralMethods, type GraphView, type MethodMetrics } from "./companyModel";

export type QueryStatus = "exact" | "coarse" | "lost";
export type DealQuery = { query: string; status: QueryStatus; median_relative_error: number | null };
export type DealCell = {
  subjects: number;
  candidates: number;
  violations: number;
  methods: Record<string, MethodMetrics>;
  strongest: string;
  control: string;
  control_expected: number;
  excess: number;
  utility: {
    ordinary_facts: number;
    exact_ordinary_facts: number;
    retained_ordinary_fraction: number;
    median_relative_error: number | null;
    queries: DealQuery[];
  };
  checks: { exploitation: boolean; queries: boolean };
  technical_gate: boolean;
};
export type DealOption = {
  id: string;
  strategy: "suppress" | "generalize" | "rekey";
  relation: string | null;
  changes: number;
  after: DealCell;
  raises_risk: boolean;
  reduction: number;
  retained_loss: number;
};
export type DealSources = {
  subjects: number;
  linked: number;
  fields: { key: string; subjects: number }[];
  anchors: { key: string; label: string; type: string; degree: number; subjects: number }[];
  channels: { key: string; subjects: number }[];
};
export type Exposure = "none" | "low" | "mid" | "high";
export type AttackExposure = Exclude<Exposure, "none">;
export type DealSummary = {
  version: number;
  seed: number;
  level: string;
  rule: string;
  main_exposure: AttackExposure;
  scope: { regular: string[]; sensitive: string[] };
  queries: string[];
  thresholds: { max_median_relative_error: number };
  public_profiles: Record<Exposure, number>;
  release_counts: { subjects: number; triples: number };
  cells: Record<Exposure, DealCell>;
  sources: Record<AttackExposure, DealSources>;
  levels: Record<string, Record<AttackExposure, DealCell>>;
  options: DealOption[];
  ranking: string[];
  greedy: { selected: string[]; stop: string; after: Record<AttackExposure, DealCell> };
  files: { release: string; release_after: string; public_web: Record<Exposure, string> };
};
export type DealGraph = GraphView & {
  seed: number;
  stage: "before" | "after";
  released_anchors: number;
  shared_anchors: number;
  profiles_sharing: number;
  common_neighbors: { id: string; label: string; shared: number }[];
};

export const attackExposures: AttackExposure[] = ["low", "mid", "high"];
export const dealExposureLabels: Record<Exposure, string> = {
  none: "Không có KG công khai",
  low: "Thấp · ít hồ sơ công khai",
  mid: "Vừa · mức chính của thẩm định",
  high: "Cao · nhân viên công khai nhiều",
};

/** What each group-by dimension of a due-diligence query reads from the census. */
const dimensionRelation: Record<string, string> = {
  department: "belongs_to_department", branch: "works_at_branch", level: "has_level", skill: "has_skill",
  project: "works_on_project", age_band: "age_band", salary_band: "salary_band",
  medical_condition: "has_medical_condition", joined_year: "joined_year",
};
export const queryDimensions: Record<string, string[]> = {
  headcount_by_department: ["department"],
  headcount_by_branch_level: ["branch", "level"],
  headcount_by_department_skill: ["department", "skill"],
  headcount_by_project: ["project"],
  headcount_by_branch_skill: ["branch", "skill"],
  headcount_by_department_age: ["department", "age_band"],
  headcount_by_branch_salary_band: ["branch", "salary_band"],
  condition_count_by_department_age: ["department", "age_band", "medical_condition"],
  headcount_by_branch_joined_year: ["branch", "joined_year"],
};
export function queriesUsing(relation: string, queries: string[]) {
  return queries.filter((query) => (queryDimensions[query] ?? []).some((dimension) => dimensionRelation[dimension] === relation));
}

export const fieldReasons: Record<string, string> = {
  belongs_to_department: "Cơ cấu và quy mô từng phòng",
  works_at_branch: "Phân bố nhân sự theo chi nhánh",
  has_level: "Cơ cấu cấp bậc",
  age_band: "Cơ cấu tuổi, kế hoạch kế nhiệm",
  has_skill: "Năng lực kỹ thuật, lý do chính của thương vụ",
  works_on_project: "Nhân sự gắn với dự án và khách hàng",
  joined_year: "Thâm niên, rủi ro nghỉ việc",
  has_job_title: "Đánh giá đội ngũ chủ chốt",
  member_of_team: "Cấu trúc nhóm sau sáp nhập",
  reports_to: "Tầm quản lý của từng cấp",
  salary_band: "Chi phí lương sau sáp nhập",
  has_medical_condition: "Nghĩa vụ bảo hiểm sức khỏe",
  receives_treatment: "Nghĩa vụ bảo hiểm sức khỏe",
  has_disability_status: "Nghĩa vụ phúc lợi theo luật lao động",
};

/** Regular fields each release level adds, from plan_v3_1 (levels are nested). */
export const levelAdds: Record<string, string[]> = {
  L1: ["belongs_to_department", "works_at_branch", "has_level", "age_band"],
  L2: ["member_of_team", "has_job_title", "works_on_project", "has_skill", "joined_year", "reports_to"],
  L3: ["hometown", "born_in", "graduated_from"],
};
export const typeLabels: Record<string, string> = {
  skill: "Kỹ năng", skill_group: "Nhóm kỹ năng", job_title: "Chức danh", year: "Năm", department: "Phòng ban",
  project: "Dự án", client: "Khách hàng", branch: "Chi nhánh", province: "Tỉnh", commune: "Xã, phường",
  organization: "Tổ chức", university: "Trường", team: "Nhóm", level: "Cấp bậc", age_band: "Nhóm tuổi",
};
export const previousLevel: Record<string, string> = { L2: "L1", L3: "L2" };

export const statusLabels: Record<QueryStatus, string> = {
  exact: "Trả lời đúng",
  coarse: "Trả lời ở mức gộp",
  lost: "Không trả lời được",
};

export function optionLabel(id: string) {
  if (id === "generalize-has_skill") return "Kỹ năng → nhóm kỹ năng";
  if (id === "generalize-joined_year") return "Năm vào làm → khoảng 3 năm";
  if (id === "generalize-member_of_team") return "Nhóm → phòng ban";
  if (id === "rare-anchors") return "Bỏ cạnh tới giá trị hiếm (≤ 2 hồ sơ kề)";
  if (id === "shared-projects") return "Đổi mã dự án và khách hàng dùng chung";
  if (id.startsWith("remove-")) return "Bỏ trường " + relationLabel(id.slice(7)).toLocaleLowerCase("vi");
  return id;
}

export const stopLabels: Record<string, string> = {
  technical_gate_met: "dừng khi đạt cổng kỹ thuật",
  no_option_keeps_utility: "dừng vì không còn lựa chọn nào vừa giảm rủi ro vừa giữ truy vấn",
};

export const channelAdvice: Record<string, string> = {
  professional: "Hồ sơ nghề nghiệp lặp lại chức danh và kỹ năng: hợp đồng NDA cấm bên mua đối chiếu bản thẩm định với hồ sơ công khai.",
  company_team: "Trang đội ngũ công bố phòng ban và dự án: rút gọn trang đội ngũ trong thời gian thẩm định.",
  technical: "Hồ sơ kỹ thuật lộ kỹ năng hiếm: chỉ cho nhóm sạch (clean team) của bên mua xem bản thẩm định.",
  press: "Báo chí nêu dự án và khách hàng: không gửi mã dự án trùng với tên dự án đã công bố.",
  social: "Mạng xã hội lộ quê quán và năm vào làm: nhắc nhân viên về quyền riêng tư trong giai đoạn thương vụ.",
};

/** Hits of the strongest structural method; this is what the gate compares with the random two-hop control. */
export const strongestHits = (cell: DealCell) => cell.methods[cell.strongest]?.hits ?? 0;
export const disclosed = (cell: DealCell) => Math.max(0, ...structuralMethods.map((method) => cell.methods[method]?.sensitive_facts_disclosed ?? 0));
export function queryTally(cell: DealCell) {
  const tally: Record<QueryStatus, number> = { exact: 0, coarse: 0, lost: 0 };
  for (const row of cell.utility.queries) tally[row.status] += 1;
  return tally;
}
/** Human label for a release value code the public graph does not name, such as a generalized year range. */
export function valueLabel(id: string, label: string) {
  const range = /^YEAR_RANGE_(\d{4})_(\d{4})$/.exec(id);
  if (range) return `${range[1]}–${range[2]}`;
  const age = /^AGE_(\d+)_(\d+)$/.exec(id);
  if (age && label === id) return `Tuổi ${age[1]}–${age[2]}`;
  return label;
}
