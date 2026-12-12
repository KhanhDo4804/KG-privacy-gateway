// Phần mô tả tĩnh của cổng admin: tên hiển thị của quan hệ, quy tắc Fix, mô hình kênh và nhiễu của KG công khai.
// Mọi con số (lần kiểm định, chính sách, KG công khai) lấy từ API (api.ts, audit_demo/gateway.py).

export type DataType = "two" | "full";

// ---------- Admin: KG công khai (mô tả mô hình sinh, theo company_rag/plan_v3_2.json mục public_web) ----------

export const EXPOSURE_TEXT = {
  low: { label: "Thấp", mult: "× 0,5" },
  mid: { label: "Vừa", mult: "× 1" },
  high: { label: "Cao", mult: "× 1,5" },
} as const;

export const CHANNELS = [
  { name: "Hồ sơ nghề nghiệp", profile: "55% khối kỹ thuật, kinh doanh · 25% khối khác",
    fields: "Nơi làm 95% · chức danh 90% · thành phố 85% · trường 70% · năm tốt nghiệp 65% · kỹ năng 60% · năm vào làm 55%" },
  { name: "Trang đội ngũ công ty", profile: "100%", fields: "Chức danh 100% · phòng ban 100%" },
  { name: "Báo chí", profile: "60% số dự án được đưa tin", fields: "1–3 thành viên mỗi dự án" },
  { name: "Kênh kỹ thuật", profile: "20%", fields: "Kỹ năng 85% · dự án 55%" },
  { name: "Mạng xã hội", profile: "25%", fields: "Quê quán 75% · nơi sinh 65% · thành phố 65% · trường 45%" },
];

export const NOISE = [
  { pct: "30%", text: "tên viết không dấu" },
  { pct: "30%", text: "quê quán theo địa danh cũ" },
  { pct: "20%", text: "chức danh hoặc dự án đã cũ" },
  { pct: "20%", text: "bỏ tên đệm" },
  { pct: "10%", text: "năm vào làm lệch một năm" },
  { pct: "5%", text: "dùng tên tiếng Anh" },
];

// ---------- Chính sách: tên hiển thị của quan hệ và quy tắc Fix ----------

export const RELATION_LABELS: Record<string, string> = {
  age_band: "Nhóm tuổi",
  belongs_to_department: "Phòng ban",
  born_in: "Nơi sinh (xã)",
  branch_in_organization: "Chi nhánh thuộc tổ chức",
  commune_in_province: "Xã thuộc tỉnh",
  department_has_member: "Phòng ban có thành viên",
  department_headed_by: "Phòng ban do ai đứng đầu",
  department_in_branch: "Phòng ban thuộc chi nhánh",
  graduated_from: "Trường",
  graduated_year: "Năm tốt nghiệp",
  has_disability_status: "Khuyết tật",
  has_job_title: "Chức danh",
  has_level: "Cấp bậc",
  has_medical_condition: "Nhóm bệnh",
  has_skill: "Kỹ năng",
  heads_department: "Trưởng phòng",
  hometown: "Quê quán",
  joined_year: "Năm vào làm",
  leads_project: "Trưởng dự án",
  leads_team: "Trưởng nhóm",
  member_of_team: "Nhóm",
  project_for_client: "Dự án cho khách hàng",
  project_has_member: "Dự án có thành viên",
  project_led_by: "Dự án do ai dẫn dắt",
  receives_treatment: "Nhóm điều trị",
  reports_to: "Báo cáo cho",
  salary_band: "Dải lương",
  skill_in_group: "Kỹ năng thuộc nhóm",
  team_has_member: "Nhóm có thành viên",
  team_in_department: "Nhóm thuộc phòng ban",
  team_led_by: "Nhóm do ai dẫn dắt",
  works_at_branch: "Chi nhánh làm việc",
  works_in_city: "Thành phố làm việc",
  works_on_project: "Dự án",
};
export const relationLabel = (name: string) => RELATION_LABELS[name] ?? name;

/** Bước 1 của thang Fix bản che hết: quy tắc cố định trong risk_engine/full_mask_auditoring.py (generalize). */
export const GENERALIZE_TO: Record<string, string> = {
  has_skill: "Nhóm kỹ năng",
  member_of_team: "Phòng ban",
  hometown: "Tỉnh",
  born_in: "Tỉnh",
  joined_year: "Khoảng 3 năm",
  graduated_year: "Khoảng 3 năm",
};
