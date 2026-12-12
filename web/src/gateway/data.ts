// Dữ liệu trình diễn cho giao diện Gateway khi chưa nối API.
// Số liệu nghiên cứu lấy từ báo cáo Phase N, UI7, FM và README (seed 4242).
// Tên người, các lần kiểm định và điểm từng người là dữ liệu minh họa.

export type DataType = "two" | "full";

export interface ExposedRow { code: string; attrs: string; cause: string }
export interface Factor { name: string; share: number; count: string }
export interface FixStep { label: string; value: string; note: string }

/** Trạng thái cổng sau Fix. "pending": chưa có số thật thì không được hiện Đạt hay Chưa đạt. */
export type GateStatus = "pass" | "fail" | "pending";

export interface CheckResult {
  /** Xét theo RELEASE_GATES của loại dữ liệu; "pending" khi chưa có số thật. Bản che hết: reports/v3/phase_FM.md. */
  gateAfterFix: GateStatus;
  pendingNote?: string;
  /** Gợi ý hiện sau Fix khi bản vẫn Chưa đạt. */
  failHint?: string;
  pctBefore: string;
  pctAfter: string;
  countBefore: string;
  countAfter: string;
  rows: ExposedRow[];
  more: string;
  factorTitle: string;
  factors: Factor[];
  fixSteps: FixStep[];
  fixHint: string;
  explainBefore: string;
  explainAfter: string;
}

// Cổng phát hành, chốt ngày 12/12/2026 (docs/GATEWAY_APP.md mục 6). Chỉ có Đạt / Chưa đạt.
// "Chỉ che nhạy cảm" theo đúng policy.release_gate trong company_rag/plan_v3_2.json.
// "Che hết" theo cổng kỹ thuật của luồng thẩm định che hết (báo cáo UI7).
export interface ReleaseGate { label: string; conditions: string[]; short: string }

export const RELEASE_GATES: Record<DataType, ReleaseGate> = {
  two: {
    label: "Chỉ che nhạy cảm",
    conditions: [
      "0 vi phạm luật một node trung gian",
      "0 cờ kiểm tra schema G",
      "Giữ ít nhất 85% fact thường",
      "Sai số trung vị của truy vấn nghiệp vụ ≤ 20%",
    ],
    short: "0 vi phạm · 0 cờ schema · giữ ≥ 85% fact thường · sai số trung vị ≤ 20%",
  },
  full: {
    label: "Che hết",
    conditions: [
      "Phương pháp cấu trúc mạnh nhất không đoán đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước",
      "Mọi truy vấn nghiệp vụ còn trả lời được: sai số trung vị ≤ 20% hoặc trả lời ở mức gộp",
    ],
    short: "không đúng hơn đoán ngẫu nhiên hai bước · mọi truy vấn còn trả lời được",
  },
};

export const RELEASE_GATE_NOTE =
  "% người có thể bị nhận ra chỉ để tham khảo, không quyết định Đạt. Chưa đạt thì Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu duyệt.";

export const DEMO_FILES: Record<DataType, string> = {
  two: "ban_nhap_hai_khoa.tsv",
  full: "ban_nhap_che_het.tsv",
};

export const CHECKS: Record<DataType, CheckResult> = {
  two: {
    gateAfterFix: "pass",
    pctBefore: "10,2%",
    pctAfter: "0%",
    countBefore: "61 trên 600 nhân viên",
    countAfter: "0 trên 600 nhân viên",
    rows: [
      { code: "ANO_00393", attrs: "Phòng ban, dự án, nhóm", cause: "Cạnh thường bị gắn nhầm vào mã ẩn danh" },
      { code: "ANO_00117", attrs: "Dự án, chức danh", cause: "Cạnh thường bị gắn nhầm vào mã ẩn danh" },
      { code: "ANO_00452", attrs: "Phòng ban, nhóm", cause: "Chiều ngược của quan hệ tổ chức chưa được che" },
      { code: "ANO_00208", attrs: "Nhóm, kỹ năng", cause: "Cạnh thường bị gắn nhầm vào mã ẩn danh" },
      { code: "ANO_00031", attrs: "Dự án", cause: "Chiều ngược của quan hệ tổ chức chưa được che" },
    ],
    more: "Hiện 5 mã mẫu · còn 56 mã khác",
    factorTitle: "Quan hệ bị gắn nhầm",
    factors: [
      { name: "Phòng ban", share: 0, count: "thuộc phòng ban · phòng ban có thành viên" },
      { name: "Dự án", share: 0, count: "làm dự án · dự án có thành viên" },
      { name: "Nhóm", share: 0, count: "thuộc nhóm · nhóm có thành viên" },
    ],
    fixSteps: [
      { label: "Đã chuyển về node có tên", value: "1.959 fact thường", note: "Phát hiện bằng kiểm tra schema theo chính sách" },
      { label: "Người có thể bị nhận ra", value: "10,2% → 0%", note: "61 → 0 trên 600 nhân viên" },
      { label: "Fact thường giữ lại", value: "100%", note: "Không mất thông tin nghiệp vụ" },
    ],
    fixHint: "Fix chuyển các fact thường đang nằm trên mã ẩn danh về node có tên.",
    explainBefore:
      "Bản này che đúng thông tin sức khỏe và lương, nhưng pipeline đã gắn nhầm một số thông tin thường như phòng ban, dự án vào mã ẩn danh. Vì chung phòng ban, chung dự án với node có tên, mã ẩn danh bị nối lại về đúng người: khoảng 61 trên 600 nhân viên có thể bị lộ sức khỏe hoặc dải lương. Bấm Fix để đưa thông tin thường về đúng chỗ.",
    explainAfter:
      "Sau Fix, mọi thông tin thường đã về đúng node có tên. Không còn mã ẩn danh nào bị nối với người thật bằng 9 phương pháp. Bản đã sửa đạt ngưỡng, bạn có thể xuất.",
  },
  // Số sau Fix: reports/v3/phase_FM.md, seed 4242, KG công khai mức vừa. Thang Fix không đạt cổng che hết.
  full: {
    gateAfterFix: "fail",
    failHint: "Có thể bớt trường gửi đi, chuyển sang dữ liệu chỉ che nhạy cảm, hoặc gửi yêu cầu ngoại lệ.",
    pctBefore: "32,7%",
    pctAfter: "3,7%",
    countBefore: "196 trên 600 nhân viên",
    countAfter: "22 trên 600 nhân viên · đoán ngẫu nhiên ≈ 8",
    rows: [
      { code: "ANO_00145", attrs: "Kỹ năng hiếm, năm vào làm, chức danh", cause: "Tổ hợp giá trị trùng với một hồ sơ trong KG công khai" },
      { code: "ANO_00512", attrs: "Chức danh, dự án", cause: "Tổ hợp giá trị trùng với một hồ sơ trong KG công khai" },
      { code: "ANO_00076", attrs: "Kỹ năng, phòng ban, năm vào làm", cause: "Tổ hợp giá trị trùng với một hồ sơ trong KG công khai" },
      { code: "ANO_00389", attrs: "Kỹ năng hiếm", cause: "Giá trị chỉ một hồ sơ công khai có" },
      { code: "ANO_00264", attrs: "Chức danh, năm vào làm", cause: "Tổ hợp giá trị trùng với một hồ sơ trong KG công khai" },
    ],
    more: "Hiện 5 mã mẫu · còn 191 mã khác",
    factorTitle: "Trường nối được nhiều người nhất",
    factors: [
      { name: "Kỹ năng", share: 100, count: "297 người" },
      { name: "Chức danh", share: 82, count: "245 người" },
      { name: "Năm vào làm", share: 52, count: "154 người" },
      { name: "Phòng ban", share: 21, count: "62 người" },
      { name: "Dự án", share: 19, count: "57 người" },
    ],
    fixSteps: [
      { label: "Bước 1 · Tổng quát hóa", value: "4,2%", note: "25 người · kỹ năng → nhóm kỹ năng, nhóm → phòng ban, năm → khoảng 3 năm" },
      { label: "Bước 2 · Lược bỏ giá trị hiếm", value: "3,7%", note: "22 người · bỏ giá trị chỉ 1–2 hồ sơ công khai có" },
      { label: "Truy vấn nghiệp vụ", value: "6 đúng · 3 gộp · 0 mất", note: "Ba truy vấn theo kỹ năng và năm vào làm trả lời ở mức gộp" },
      { label: "Giữ nguyên giá trị chi tiết", value: "47%", note: "Phần còn lại đã được gộp lên mức chung hơn hoặc lược bỏ" },
    ],
    fixHint: "Fix tổng quát hóa trước, chưa đủ thì lược bỏ giá trị hiếm.",
    explainBefore:
      "Bản này không còn tên ai, nhưng tổ hợp kỹ năng, chức danh và năm vào làm vẫn khớp với hồ sơ trong KG công khai. Khoảng 196 trên 600 nhân viên có thể bị nhận ra cùng thông tin nhạy cảm của họ. Fix sẽ tổng quát hóa các trường này trước, chưa đủ thì bỏ các giá trị hiếm.",
    explainAfter:
      "Fix đã chạy hai bước: tổng quát hóa rồi lược bỏ giá trị hiếm. Số người còn bị nhận ra sau mỗi bước sẽ hiện ở đây khi có kết quả chạy thật.",
  },
};

export const ASSISTANT_CHIPS: Record<DataType, { q: string; a: string }[]> = {
  two: [
    { q: "Vậy có nghĩa là gì?", a: "Một người đọc bản này có thể đoán ra ai đang có vấn đề sức khỏe hoặc thuộc dải lương nào, chỉ bằng cách so phòng ban và dự án." },
    { q: "Fix sẽ thay đổi gì?", a: "Fix không xóa thông tin. Nó chỉ chuyển các fact thường đang nằm sai trên mã ẩn danh về lại node có tên, theo chính sách công ty." },
  ],
  full: [
    { q: "Vậy có nghĩa là gì?", a: "Không cần tên, người nhận vẫn có thể đối chiếu kỹ năng, chức danh và năm vào làm với thông tin trên mạng để biết mã nào là ai." },
    { q: "Fix sẽ thay đổi gì?", a: "Fix gom giá trị chi tiết lên mức chung hơn, ví dụ kỹ năng lên nhóm kỹ năng. Nếu vẫn chưa đủ, nó bỏ các giá trị quá hiếm." },
  ],
};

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
