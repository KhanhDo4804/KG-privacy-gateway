import type { SourceField, SourceProfile } from "./sourceProfile";

const exampleEmployee = "SRC_90001";
const exampleProject = "PROJ_91";

const nameFields: SourceField[] = [
  { key: "family_name", label: "Họ", type: "text", description: "Phần họ trong họ tên.", example: "Trần" },
  { key: "middle_name", label: "Tên đệm", type: "text", description: "Phần tên đệm.", example: "Minh" },
  { key: "given_name", label: "Tên", type: "text", description: "Phần tên gọi.", example: "An" },
  { key: "full_name", label: "Họ và tên", type: "text", description: "Họ, tên đệm và tên gọi ghép lại.", example: "Trần Minh An" },
  { key: "gender", label: "Giới tính", type: "text", description: "Giá trị sinh trong mô phỏng gồm female và male.", example: "female" },
];

const geographyFields: SourceField[] = [
  { key: "work_city", label: "Nơi làm việc", type: "reference", description: "Tỉnh hoặc thành phố của chi nhánh làm việc.", example: "PROV_01" },
  { key: "hometown", label: "Quê quán", type: "reference", description: "Tỉnh hoặc thành phố được ghi là quê quán.", example: "PROV_01" },
  { key: "birth_province", label: "Tỉnh hoặc thành phố nơi sinh", type: "reference", description: "Địa phương cấp tỉnh của nơi sinh.", example: "PROV_01" },
  { key: "born_in", label: "Xã hoặc phường nơi sinh", type: "reference", description: "Đơn vị cấp xã thuộc địa phương nơi sinh.", example: "COMMUNE_01_99" },
];

const educationFields: SourceField[] = [
  { key: "school", label: "Trường tốt nghiệp", type: "reference", description: "Mã trường trong danh mục.", example: "SCHOOL_99" },
  { key: "birth_year", label: "Năm sinh", type: "integer", description: "Năm sinh, ghi bằng bốn chữ số.", example: 1998 },
  { key: "age_band", label: "Nhóm tuổi", type: "reference", description: "Nhóm tuổi tính theo năm tham chiếu của mô phỏng.", example: "AGE_25_29" },
  { key: "graduation_year", label: "Năm tốt nghiệp", type: "integer", description: "Năm hoàn thành chương trình học.", example: 2020 },
];

const workFields: SourceField[] = [
  { key: "organization", label: "Tổ chức", type: "reference", description: "Mã tổ chức nơi cá nhân làm việc.", example: "ORG_MINH_HOA" },
  { key: "joined_year", label: "Năm vào làm", type: "integer", description: "Năm bắt đầu làm việc tại tổ chức.", example: 2021 },
  { key: "job_title", label: "Chức danh", type: "reference", description: "Mã chức danh theo phòng ban và cấp bậc.", example: "TITLE_DEP_01_SENIOR" },
  { key: "is_technical", label: "Thuộc khối kỹ thuật", type: "boolean", description: "Cờ xác định nhóm công việc kỹ thuật.", example: true },
  { key: "is_business", label: "Thuộc khối kinh doanh", type: "boolean", description: "Cờ xác định nhóm công việc kinh doanh.", example: false },
];

const skillField: SourceField = {
  key: "skills", label: "Kỹ năng", type: "references", description: "Danh sách mã kỹ năng.", example: ["SKILL_91", "SKILL_92", "SKILL_93"],
};

// Display metadata for the canonical input schema in company_rag/v3_source.py.
// Counts describe the standard seed 4242. Examples are authored fixtures, never source rows.
export const minhHoaSource: SourceProfile = {
  name: "Hồ sơ nhân sự",
  description: "Dữ liệu mô phỏng gồm hồ sơ nhân viên, dự án, bảng lương và các danh mục mô tả cơ cấu công ty.",
  metrics: [
    { label: "Nhân viên", value: 600 }, { label: "Dự án", value: 60 },
    { label: "Chi nhánh", value: 3 }, { label: "Phòng ban", value: 12 },
  ],
  collections: [
    {
      key: "employees", label: "Nhân viên", records: 600,
      description: "Mỗi bản ghi mô tả một nhân viên, gồm thông tin định danh, công việc, học vấn và các thuộc tính nhân sự có thể nhạy cảm.",
      groups: [
        { label: "Định danh và liên hệ", fields: [
          { key: "id", label: "Mã nhân viên nội bộ", type: "text", description: "Khóa chính có dạng SRC_ theo sau bằng năm chữ số.", example: exampleEmployee },
          ...nameFields,
          { key: "email", label: "Email công việc", type: "text", description: "Địa chỉ mô phỏng thuộc miền example.test.", example: "nhanvien-90001@example.test" },
        ] },
        { label: "Tổ chức và công việc", fields: [
          ...workFields,
          { key: "branch", label: "Chi nhánh", type: "reference", description: "Mã chi nhánh trong danh mục thực thể.", example: "BRANCH_01" },
          { key: "department", label: "Phòng ban", type: "reference", description: "Mã phòng ban trực thuộc chi nhánh.", example: "DEP_01" },
          { key: "team", label: "Nhóm", type: "reference", description: "Mã nhóm trực thuộc phòng ban.", example: "TEAM_DEP_01_01" },
          { key: "level", label: "Cấp bậc", type: "reference", description: "Cấp bậc chuyên môn hoặc quản lý.", example: "LEVEL_SENIOR" },
          { key: "manager", label: "Quản lý trực tiếp", type: "reference", description: "Mã nhân viên của cấp quản lý trực tiếp.", example: "SRC_90002", nullable: true },
          { key: "is_department_head", label: "Là trưởng phòng", type: "boolean", description: "Cờ cho biết người này đứng đầu phòng ban.", example: false },
          skillField,
          { key: "projects", label: "Dự án tham gia", type: "references", description: "Danh sách mã dự án đã hoặc đang tham gia.", example: [exampleProject] },
        ] },
        { label: "Địa lý và học vấn", fields: [...geographyFields, ...educationFields] },
        { label: "Lương và sức khỏe", fields: [
          { key: "salary_band", label: "Dải lương", type: "reference", description: "Mã dải lương tính từ tiền lương trung bình các kỳ.", example: "SALARY_BAND_02" },
          { key: "medical_condition", label: "Nhóm bệnh", type: "reference", description: "Mã nhóm bệnh trong hồ sơ nhân sự.", example: "MEDICAL_01", nullable: true },
          { key: "treatment", label: "Nhóm điều trị", type: "reference", description: "Mã nhóm điều trị nếu có ghi nhận.", example: null, nullable: true },
          { key: "disability_status", label: "Tình trạng khuyết tật", type: "reference", description: "Mã ghi nhận tình trạng khuyết tật nếu có.", example: null, nullable: true },
        ] },
      ],
    },
    {
      key: "projects", label: "Dự án", records: 60,
      description: "Mỗi bản ghi là một dự án có thành viên, người phụ trách và thông tin khách hàng nếu có.",
      groups: [{ label: "Thông tin dự án", fields: [
        { key: "id", label: "Mã dự án", type: "text", description: "Khóa định danh dự án.", example: exampleProject },
        { key: "label", label: "Tên nội bộ", type: "text", description: "Tên dự án dùng trong công ty.", example: "Dự án minh họa 91" },
        { key: "status", label: "Trạng thái", type: "text", description: "active là đang thực hiện, completed là đã hoàn thành.", example: "active" },
        { key: "members", label: "Thành viên", type: "references", description: "Danh sách mã nhân viên tham gia.", example: [exampleEmployee, "SRC_90002"] },
        { key: "leader", label: "Người phụ trách", type: "reference", description: "Mã nhân viên đứng đầu dự án.", example: "SRC_90002" },
        { key: "client", label: "Khách hàng", type: "reference", description: "Mã tổ chức khách hàng nếu dự án có khách hàng.", example: "CLIENT_99", nullable: true },
        { key: "public_name", label: "Tên công khai", type: "text", description: "Tên dùng bên ngoài nếu được đặt.", example: "Dự án khách hàng 91", nullable: true },
      ] }],
    },
    {
      key: "payroll", label: "Bảng lương", records: 1800,
      description: "Mỗi bản ghi là tiền lương của một nhân viên trong một tháng. Bộ mô phỏng có ba tháng lương.",
      groups: [{ label: "Chi tiết kỳ lương", fields: [
        { key: "employee_id", label: "Mã nhân viên", type: "reference", description: "Tham chiếu về hồ sơ nhân viên.", example: exampleEmployee },
        { key: "month", label: "Tháng tính lương", type: "text", description: "Tháng và năm theo dạng YYYY-MM.", example: "2026-08" },
        { key: "amount_vnd", label: "Tiền lương", type: "integer", description: "Số tiền tính bằng đồng Việt Nam.", example: 24000000 },
      ] }],
    },
    {
      key: "entities", label: "Danh mục thực thể", records: 654,
      description: "Danh mục mã chuẩn và nhãn của tổ chức, chi nhánh, phòng ban, địa danh, trường, kỹ năng và các giá trị tham chiếu khác.",
      groups: [{ label: "Thuộc tính thực thể", fields: [
        { key: "id", label: "Mã thực thể", type: "text", description: "Khóa định danh để các bản ghi khác tham chiếu.", example: "DEP_01" },
        { key: "type", label: "Loại thực thể", type: "text", description: "Ví dụ department là phòng ban, skill là kỹ năng, university là trường.", example: "department" },
        { key: "label", label: "Tên hiển thị", type: "text", description: "Nhãn dễ đọc của thực thể.", example: "Kỹ thuật nền tảng" },
      ] }],
    },
    {
      key: "hierarchy_triples", label: "Quan hệ phân cấp", records: 423, shape: "tuple",
      description: "Mỗi mục là một bộ ba có thứ tự, ví dụ phòng ban thuộc chi nhánh hoặc kỹ năng thuộc nhóm kỹ năng.",
      groups: [{ label: "Ba vị trí trong một quan hệ", fields: [
        { key: "0", label: "Head", type: "reference", description: "Mã thực thể ở vị trí đầu của triple.", example: "DEP_01" },
        { key: "1", label: "Relationship", type: "text", description: "Tên quan hệ nối head với tail.", example: "department_in_branch" },
        { key: "2", label: "Tail", type: "reference", description: "Mã thực thể ở vị trí cuối của triple.", example: "BRANCH_01" },
      ] }],
    },
    {
      key: "outsiders", label: "Hồ sơ ngoài công ty", records: 1200,
      description: "Các hồ sơ mô phỏng người ngoài công ty, lưu riêng trong gói nguồn để làm dữ liệu tham chiếu.",
      groups: [
        { label: "Định danh", fields: [
          { key: "id", label: "Mã hồ sơ ngoài công ty", type: "text", description: "Khóa riêng, có dạng EXT_ theo sau bằng năm chữ số.", example: "EXT_90001" },
          ...nameFields,
        ] },
        { label: "Địa lý và học vấn", fields: [...geographyFields, ...educationFields] },
        { label: "Công việc", fields: [
          ...workFields.map((field) => field.key === "organization" ? { ...field, example: "ORG_OUTSIDE_99" } : field),
          skillField,
          { key: "former_employee", label: "Từng làm tại công ty", type: "boolean", description: "Cờ ghi nhận người từng làm tại công ty trong mô phỏng.", example: false },
        ] },
      ],
    },
  ],
};
