export type DataType = "two" | "full";

// ---------- Chính sách: tên hiển thị của quan hệ và quy tắc Fix ----------

export const RELATION_LABELS: Record<string, string> = {
  age_band: "Nhóm tuổi",
  belongs_to_department: "Phòng ban",
  born_in: "Nơi sinh",
  branch_in_organization: "Chi nhánh thuộc tổ chức",
  commune_in_province: "Xã thuộc tỉnh",
  department_has_member: "Phòng ban có thành viên",
  department_headed_by: "Phòng ban do ai đứng đầu",
  department_in_branch: "Phòng ban thuộc chi nhánh",
  graduated_from: "Trường",
  graduated_year: "Năm tốt nghiệp",
  has_disability_status: "Khuyết tật",
  has_job_title: "Chức danh",
  has_blood_type: "Nhóm máu",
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

/** Quy tắc Fix bản che hết: quy tắc cố định trong risk_engine/full_mask_auditoring.py (generalize). */
export const GENERALIZE_TO: Record<string, string> = {
  has_skill: "Nhóm kỹ năng",
  member_of_team: "Phòng ban",
  hometown: "Tỉnh",
  born_in: "Tỉnh",
  joined_year: "Khoảng 3 năm",
  graduated_year: "Khoảng 3 năm",
};
