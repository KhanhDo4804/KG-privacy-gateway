// Dữ liệu trình diễn cho cổng admin (chưa nối API).
// Cổng nhân viên (/user) đã nối API thật (api.ts, audit_demo/gateway.py), không dùng số trong file này.
// Số liệu nghiên cứu lấy từ báo cáo Phase N, UI7, FM và README (seed 4242).
// Tên người, các lần kiểm định và điểm từng người là dữ liệu minh họa.

import type { StepStats } from "./gates";

export type DataType = "two" | "full";

// ---------- Số thật: thang Fix bản che hết, seed 4242, KG công khai mức vừa (reports/v3/full_mask_gate_percent.json) ----------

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

// ---------- Admin: các lần kiểm định ----------

export type RunStatus = "exported" | "waiting" | "exception";
export interface Run {
  time: string; sender: string; dept: string; type: DataType;
  before: string; after: string; status: RunStatus;
}

export const RUNS: Run[] = [
  { time: "11/12 21:40", sender: "Lan Trần", dept: "CNTT", type: "two", before: "10,2%", after: "0%", status: "exported" },
  { time: "11/12 20:15", sender: "Minh Phạm", dept: "Nhân sự", type: "full", before: "32,7%", after: "—", status: "waiting" },
  { time: "11/12 16:02", sender: "Quân Lê", dept: "Tài chính", type: "two", before: "11,3%", after: "0%", status: "exported" },
  { time: "10/12 18:30", sender: "Thảo Vũ", dept: "Pháp chế", type: "full", before: "32,5%", after: "—", status: "exception" },
  { time: "10/12 10:12", sender: "Lan Trần", dept: "CNTT", type: "two", before: "1,3%", after: "0%", status: "exported" },
  { time: "09/12 15:47", sender: "Đức Hoàng", dept: "Kinh doanh", type: "two", before: "1,5%", after: "0%", status: "exported" },
  { time: "09/12 09:05", sender: "Minh Phạm", dept: "Nhân sự", type: "full", before: "7,2%", after: "—", status: "waiting" },
  { time: "08/12 14:20", sender: "Quân Lê", dept: "Tài chính", type: "two", before: "10,2%", after: "0%", status: "exported" },
];

export const LOG = [
  { time: "21:46", text: "Lan Trần xuất ban_nhap_da_sua.tsv" },
  { time: "21:44", text: "Lan Trần chạy Fix · 10,2% → 0%" },
  { time: "21:40", text: "Lan Trần kiểm định bản chỉ che nhạy cảm" },
  { time: "20:15", text: "Minh Phạm kiểm định bản che hết" },
  { time: "10/12", text: "Hoa Nguyễn cập nhật chính sách lên v3" },
];

// ---------- Admin: chi tiết một người ----------

export interface Candidate { name: string; deg: number; links: number[]; truth?: boolean }
export interface Person {
  name: string; code: string; cause: string;
  values: { label: string; deg: number }[];
  sens: string[];
  cands: Candidate[];
}

export const PEOPLE: Person[] = [
  { name: "Trần Minh An", code: "ANO_00393", cause: "3 cạnh thường bị gắn nhầm: phòng ban, dự án, nhóm",
    values: [{ label: "Phòng Kỹ thuật", deg: 54 }, { label: "Dự án PROJ_07", deg: 9 }, { label: "Nhóm Nền tảng", deg: 11 }],
    sens: ["Nhóm bệnh A", "Dải lương 3"],
    cands: [{ name: "Trần Minh An", deg: 7, links: [0, 1, 2], truth: true }, { name: "Lê Văn Khoa", deg: 9, links: [0, 2] },
      { name: "Ngô Lan Anh", deg: 6, links: [0, 1] }, { name: "Đặng Hữu Phúc", deg: 8, links: [0] }] },
  { name: "Lê Thu Hà", code: "ANO_00117", cause: "2 cạnh thường bị gắn nhầm: dự án, chức danh",
    values: [{ label: "Dự án PROJ_21", deg: 6 }, { label: "Chuyên viên KD", deg: 23 }],
    sens: ["Dải lương 2"],
    cands: [{ name: "Lê Thu Hà", deg: 5, links: [0, 1], truth: true }, { name: "Hồ Minh Châu", deg: 7, links: [1] },
      { name: "Phan Gia Huy", deg: 6, links: [0] }, { name: "Bùi Thanh Tâm", deg: 9, links: [1] }] },
  { name: "Phạm Quốc Bảo", code: "ANO_00452", cause: "Chiều ngược phòng ban và nhóm chưa được che",
    values: [{ label: "Phòng Tài chính", deg: 31 }, { label: "Nhóm Kế toán", deg: 7 }],
    sens: ["Nhóm điều trị B"],
    cands: [{ name: "Phạm Quốc Bảo", deg: 6, links: [0, 1], truth: true }, { name: "Trịnh Mỹ Linh", deg: 8, links: [0, 1] },
      { name: "Đỗ Anh Tuấn", deg: 5, links: [0] }, { name: "Vương Khánh Vy", deg: 7, links: [1] }] },
  { name: "Vũ Ngọc Mai", code: "ANO_00208", cause: "2 cạnh thường bị gắn nhầm: nhóm, kỹ năng",
    values: [{ label: "Nhóm Dữ liệu", deg: 10 }, { label: "Kỹ năng Spark", deg: 4 }],
    sens: ["Nhóm bệnh C", "Khuyết tật: có"],
    cands: [{ name: "Vũ Ngọc Mai", deg: 8, links: [0, 1], truth: true }, { name: "Lý Hoàng Nam", deg: 6, links: [0] },
      { name: "Mai Phương Thảo", deg: 9, links: [1] }, { name: "Cao Đức Minh", deg: 7, links: [0] }] },
];

export interface MethodRow {
  name: string; kind: "Cấu trúc" | "Đối chứng";
  pick: Candidate | null; score: string; margin: string;
}

const fmt = (x: number, digits: number) => x.toFixed(digits).replace(".", ",");

export function evaluatePerson(p: Person, index: number): MethodRow[] {
  const nA = p.values.length;
  const sum = (c: Candidate, f: (deg: number) => number) => c.links.reduce((a, v) => a + f(p.values[v].deg), 0);
  const defs: { name: string; digits: number; f: (c: Candidate) => number }[] = [
    { name: "Common Neighbors", digits: 0, f: (c) => c.links.length },
    { name: "Jaccard", digits: 3, f: (c) => c.links.length / (nA + c.deg - c.links.length) },
    { name: "Adamic–Adar", digits: 3, f: (c) => sum(c, (g) => 1 / Math.log(g)) },
    { name: "Resource Allocation", digits: 3, f: (c) => sum(c, (g) => 1 / g) },
    { name: "Weighted Anchor", digits: 3, f: (c) => sum(c, (g) => 1 / Math.sqrt(g)) },
    { name: "Personalized PageRank", digits: 4, f: (c) => sum(c, (g) => 0.85 / (nA * g)) },
  ];
  const rows: MethodRow[] = defs.map((m) => {
    const scores = p.cands.map(m.f);
    const order = scores.map((_, i) => i).sort((a, b) => scores[b] - scores[a]);
    const tie = Math.abs(scores[order[0]] - scores[order[1]]) < 1e-9;
    return {
      name: m.name, kind: "Cấu trúc", pick: tie ? null : p.cands[order[0]],
      score: fmt(scores[order[0]], m.digits), margin: fmt(scores[order[0]] - scores[order[1]], m.digits),
    };
  });
  const pool = p.cands.filter((c) => c.links.length > 0);
  rows.push({ name: "Ngẫu nhiên toàn cục", kind: "Đối chứng", pick: p.cands[(index * 3 + 1) % p.cands.length], score: "—", margin: "—" });
  rows.push({ name: "Ngẫu nhiên hai bước", kind: "Đối chứng", pick: pool[(index + 2) % pool.length], score: "—", margin: "—" });
  rows.push({ name: "Relation Path", kind: "Đối chứng", pick: nA >= 3 ? p.cands.find((c) => c.truth) ?? null : null, score: "—", margin: "—" });
  return rows;
}

export const hitCount = (rows: MethodRow[]) => rows.filter((r) => r.pick?.truth).length;

// ---------- Admin: KG công khai ----------

export const LEVELS = [
  { label: "Thấp", profiles: "1.648", mult: "× 0,5", nodes: 165 },
  { label: "Vừa", profiles: "2.091", mult: "× 1", nodes: 210 },
  { label: "Cao", profiles: "2.504", mult: "× 1,5", nodes: 250 },
];

export const HUB_LABELS = [
  "Phòng Kỹ thuật", "Python", "Hà Nội", "ĐH Bách khoa", "Phòng Kinh doanh", "Kubernetes", "TP. Hồ Chí Minh", "ĐH Kinh tế",
  "Phòng Tài chính", "Spark", "Đà Nẵng", "Năm vào làm 2021", "Phòng Nhân sự", "Java", "Kỹ sư cao cấp", "Năm vào làm 2019", "Chuyên viên",
];

export interface PublicGraphData {
  hubs: { id: string; label: string; x: number; y: number }[];
  profiles: { id: string; x: number; y: number; links: string[] }[];
}

/** Bản xem trước thu nhỏ của KG công khai, sinh xác định theo seed 4242. */
export function previewPublicGraph(nodes: number): PublicGraphData {
  let seed = 4242;
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  const hubs = HUB_LABELS.map((label, i) => {
    const a = (i / HUB_LABELS.length) * Math.PI * 2;
    const r = i === HUB_LABELS.length - 1 ? 0 : i % 2 ? 300 : 200;
    return { id: `H${i}`, label, x: Math.cos(a) * r, y: Math.sin(a) * r * 0.6 };
  });
  const profiles: PublicGraphData["profiles"] = [];
  for (let i = 0; i < 250; i++) {
    const home = hubs[Math.floor(rnd() * hubs.length)];
    const angle = rnd() * Math.PI * 2;
    const dist = 14 + rnd() * 52;
    const extra = 1 + Math.floor(rnd() * 3);
    const links = [home.id];
    for (let j = 1; j < extra; j++) links.push(hubs[Math.floor(rnd() * hubs.length)].id);
    if (i < nodes) {
      profiles.push({ id: `PUB_${String(i + 1).padStart(5, "0")}`, x: home.x + Math.cos(angle) * dist * 1.4, y: home.y + Math.sin(angle) * dist, links: [...new Set(links)] });
    }
  }
  return { hubs, profiles };
}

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

// ---------- Admin: chính sách ----------

export const ORDINARY_RELATIONS = [
  { id: "belongs_to_department", label: "Phòng ban", known: true, up: "Chi nhánh" },
  { id: "member_of_team", label: "Nhóm", known: false, up: "Phòng ban" },
  { id: "has_job_title", label: "Chức danh", known: true, up: "Cấp bậc" },
  { id: "has_skill", label: "Kỹ năng", known: true, up: "Nhóm kỹ năng" },
  { id: "works_on_project", label: "Dự án", known: true, up: "Bỏ nếu hiếm" },
  { id: "joined_year", label: "Năm vào làm", known: true, up: "Khoảng 3 năm" },
  { id: "graduated_from", label: "Trường", known: true, up: "Bỏ nếu hiếm" },
  { id: "works_in_city", label: "Thành phố làm việc", known: true, up: "Vùng" },
  { id: "born_in", label: "Nơi sinh (xã)", known: true, up: "Tỉnh" },
  { id: "hometown", label: "Quê quán", known: true, up: "Vùng" },
];

export const SENSITIVE_RELATIONS = [
  { id: "has_medical_condition", label: "Nhóm bệnh" },
  { id: "receives_treatment", label: "Nhóm điều trị" },
  { id: "has_disability_status", label: "Khuyết tật" },
  { id: "has_salary_band", label: "Dải lương" },
];

export const CATALOG_RELATIONS = [
  { id: "skill_in_group", meaning: "Kỹ năng thuộc nhóm kỹ năng" },
  { id: "team_in_department", meaning: "Nhóm thuộc phòng ban" },
  { id: "department_in_branch", meaning: "Phòng ban thuộc chi nhánh" },
  { id: "commune_in_province", meaning: "Xã, phường thuộc tỉnh, thành phố" },
];
