import { palette, tripleKey, type Edge, type Frame, type Node, type Positions } from "./model";

export type Role = "steward" | "auditor";
export type GateChecks = Record<"strict" | "schema" | "retained" | "relative_error" | "approval", boolean>;
export type Gate = {
  passed: boolean;
  checks: GateChecks;
  strict_violations: number;
  schema_flags: number;
  median_relative_error: number | null;
  unanswerable_query_count: number;
  query_count: number;
};
export type MethodMetrics = {
  hits: number;
  answered?: number;
  rho: number | null;
  wilson_95?: [number, number] | null;
  coverage?: number | null;
  precision?: number | null;
  mrr?: number | null;
  sensitive_facts_disclosed: number;
};
export type QueryUtility = {
  query: string;
  status: "answerable" | "unanswerable";
  median_relative_error: number | null;
};
export type Utility = {
  ordinary_facts?: number;
  exact_ordinary_facts?: number;
  retained_ordinary_fraction: number;
  median_relative_error: number | null;
  unanswerable_query_count: number;
  query_count: number;
  queries?: QueryUtility[];
};
export type Move = {
  moved_edges: number;
  moved_edges_by_relation?: Record<string, number>;
};
export type Cell = {
  subjects: number;
  candidates?: number;
  violations: number;
  violation_rate: number;
  utility?: Utility;
  gate?: Gate;
  move?: Move;
  methods: Record<string, MethodMetrics>;
  matched_profiles?: number;
  new_violations?: number;
  new_violations_by_channel?: Record<string, number>;
};
export type CorpusEntry = { sha256: string; nodes: number; edges: number };
export type Dataset = {
  seed: number;
  variant: string;
  employees: number;
  manifest_sha256: string;
  corpora: Record<string, CorpusEntry>;
};
export type ProjectState = {
  revision: number;
  configuration: null | {
    dataset: string; seed: number; variant: string; manifest_sha256: string; purpose: string; recipient: string;
  };
  policy: null | { approved: boolean; plan_sha256: string };
  graph: null | (CorpusEntry & { corpus: string; exposure: string; status: string });
  audit: null | { status: string; metrics: Cell };
  proposal: null | { solution: string; proposal_id: string; label: string };
  approval: null | { proposal_id: string; role: string; revision: number };
  reaudit: null | {
    status: "queued" | "ready" | "retry";
    version?: string;
    solution?: string;
    metrics?: Cell;
    release_sha256?: string;
    pdf_status?: "not_requested" | "queued" | "ready" | "retry";
  };
  publication: null | { version: string; release_sha256: string };
};
export type Project = {
  project: string;
  state: ProjectState;
  datasets: Record<string, Dataset>;
  methods: string[];
  relations: Record<string, { classification: "regular" | "sensitive"; label: string }>;
  paper: Record<string, { subjects: number; methods: Record<string, number> }>;
  gate_thresholds: {
    max_strict_violations: number;
    max_schema_flags: number;
    minimum_retained_ordinary_fraction: number;
    max_median_relative_error: number;
  };
};
export type Proposal = {
  proposal_id: string;
  label: string;
  detail: Record<string, unknown>;
  after: Record<string, Cell>;
};
export type Assessment = {
  corpus: string;
  exposure: string;
  metrics: Cell;
  trend: { corpus: string; subjects: number; violations: number; violation_rate: number; methods: Record<string, MethodMetrics> }[];
  proposals: Record<string, Proposal>;
  ranking: {
    ranking?: { solution: string; violation_rate_reduction: number; retained_fraction_delta: number; max_method_rho_delta: number }[];
    greedy?: { selected: { solution: string; before_violations: number; after_violations: number }[]; stop: string };
  };
  context: string;
};
export type GraphNode = { id: string; label: string; type: string; role: "masked" | "candidate" | "public" | "context" };
export type GraphEdge = {
  id: string; source: string; target: string; relation: string; label: string;
  misfiled: boolean; sensitive: boolean; side: "release" | "public" | "shared";
};
export type GraphView = {
  focus: string;
  targets: string[];
  schema_flags: number;
  focus_flags: number;
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  graph_counts: { shown_nodes: number; shown_edges: number; truncated: boolean };
  corpus?: string;
  exposure?: string;
};
export type AuditEvent = { revision: number; actor: string; action: string; occurred_at: string };
export type Reveal = { target: string; identified: string };

export const relationLabels: Record<string, string> = {
  age_band: "Nhóm tuổi",
  belongs_to_department: "Thuộc phòng ban",
  born_in: "Nơi sinh",
  collaborates_with: "Cộng tác",
  graduated_from: "Tốt nghiệp trường",
  graduated_year: "Năm tốt nghiệp",
  has_disability_status: "Tình trạng khuyết tật",
  has_job_title: "Chức danh",
  has_level: "Cấp bậc",
  has_medical_condition: "Nhóm bệnh",
  has_skill: "Kỹ năng",
  heads_department: "Trưởng phòng",
  hometown: "Quê quán",
  joined_year: "Năm vào làm",
  leads_project: "Trưởng dự án",
  leads_team: "Trưởng nhóm",
  member_of_team: "Thành viên nhóm",
  receives_treatment: "Điều trị",
  reports_to: "Báo cáo cho",
  salary_band: "Dải lương",
  works_at_branch: "Làm tại chi nhánh",
  works_in_city: "Thành phố làm việc",
  works_on_project: "Tham gia dự án",
};
export const relationLabel = (relation: string, fallback?: string) => relationLabels[relation] ?? fallback ?? relation;

export const corpusLabels: Record<string, string> = {
  "00": "00 · Gán nhãn đúng",
  "05": "05 · Lỗi 5% fact thường",
  "10": "10 · Lỗi 10% fact thường",
  "15": "15 · Lỗi 15% fact thường",
  "15_nested": "15 nối tiếp · Giữ lỗi của 10, thêm đến 15%",
  fix1: "fix1 · Mỗi người 1 cạnh bị chuyển",
  fix2: "fix2 · Mỗi người 2 cạnh bị chuyển",
  fix3: "fix3 · Mỗi người 3 cạnh bị chuyển",
};
/** Label of a corpus in the sensitivity analysis: the labelling error rate it was built with. */
export const sensitivityLabel = (corpus: string) => corpus === "00" ? "Gán nhãn đúng" : `Gán nhầm ${Number(corpus)}%`;

export const exposureLabels: Record<string, string> = {
  none: "Chỉ bản phát hành (theo bài báo)",
  low: "Cận trên · KG công khai mức thấp",
  mid: "Cận trên · KG công khai mức vừa",
  high: "Cận trên · KG công khai mức cao",
};
export const queryLabels: Record<string, string> = {
  headcount_by_department: "Nhân sự theo phòng ban",
  headcount_by_branch_level: "Nhân sự theo chi nhánh × cấp bậc",
  headcount_by_department_skill: "Nhân sự theo phòng × kỹ năng",
  headcount_by_project: "Nhân sự theo dự án",
  headcount_by_branch_skill: "Nhân sự theo chi nhánh × kỹ năng",
  headcount_by_branch_hometown: "Nhân sự theo chi nhánh × quê quán",
  headcount_by_department_age: "Nhân sự theo phòng × nhóm tuổi",
  headcount_by_branch_salary_band: "Nhân sự theo chi nhánh × dải lương",
  condition_count_by_department_age: "Ca bệnh theo phòng × nhóm tuổi",
  headcount_by_branch_joined_year: "Nhân sự theo chi nhánh × năm vào làm",
};
export const solutionLabels: Record<string, string> = {
  A: "Sửa nhãn", B: "Lược bỏ", C: "Tách khóa phía ANO_", D: "Tổng quát hóa", E: "Lược bỏ anchor hiếm",
  G: "Kiểm tra schema", H: "Kiểm tra mẫu nhãn", I: "Cổng kiểm toán", J: "Khuyến nghị quản trị", K: "Bảng số liệu tổng hợp",
};
export const solutionNotes: Record<string, string> = {
  A: "Trả fact thường từ ANO_ về node tên theo dữ liệu nguồn.",
  B: "Xóa mọi fact thường đang nằm trên ANO_.",
  C: "Thực thể thường kề ANO_ dùng mã riêng, tách khỏi phần mang tên.",
  D: "Đưa giá trị trên ANO_ lên cấp cha: xã → tỉnh, nhóm → phòng, năm → khoảng 3 năm.",
  E: "Bỏ cạnh trên ANO_ tới anchor chỉ có tối đa 2 node tên kề.",
};
export const channelLabels: Record<string, string> = {
  professional: "Hồ sơ nghề nghiệp", social: "Mạng xã hội", technical: "Hồ sơ kỹ thuật",
  company_team: "Trang đội ngũ", press: "Báo chí",
};
export const actionLabels: Record<string, string> = {
  configured: "Cấu hình dữ liệu và mục đích",
  policy_approved: "Duyệt bảng quan hệ",
  graph_built: "Dựng bản phát hành cần kiểm toán",
  audit_recorded: "Ghi kết quả kiểm toán",
  mitigation_proposed: "Đề xuất giải pháp",
  mitigation_approved: "Duyệt giải pháp",
  reaudit_requested: "Yêu cầu kiểm toán lại",
  reaudit_completed: "Evaluator kiểm toán lại xong",
  reaudit_retry: "Kiểm toán lại lỗi, chờ thử lại",
  pdf_requested: "Yêu cầu in PDF",
  pdf_completed: "In PDF xong",
  pdf_retry: "In PDF lỗi, chờ thử lại",
  release_published: "Phát hành bản đã duyệt",
};
export const roleLabels: Record<string, string> = {
  steward: "Steward", auditor: "Auditor", evaluator: "Evaluator", partner: "Bên nhận",
};

/** Wilson 95% interval for a proportion. */
export function wilson(hits: number, total: number): [number, number] | undefined {
  if (!total) return undefined;
  const z = 1.959963984540054;
  const rate = hits / total;
  const spread = z * Math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total));
  const centre = rate + z * z / (2 * total);
  const scale = 1 + z * z / total;
  return [Math.max(0, (centre - spread) / scale), Math.min(1, (centre + spread) / scale)];
}

export const percent = (value: number | null | undefined, digits = 2) => value === null || value === undefined
  ? "—"
  : (value * 100).toLocaleString("vi-VN", { maximumFractionDigits: digits }) + "%";
export const count = (value: number | null | undefined) => value === null || value === undefined
  ? "—" : value.toLocaleString("vi-VN");

export const structuralMethods = [
  "common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank",
];

/** The structural method with the highest strict top-1 rate; ties keep the paper's listing order. */
export function strongestMethod(cell: Cell) {
  let best: string | undefined;
  for (const method of structuralMethods) {
    const rho = cell.methods[method]?.rho ?? -1;
    if (best === undefined || rho > (cell.methods[best]?.rho ?? -1)) best = method;
  }
  return best ?? structuralMethods[0];
}

/** The structural method that exposed the most sensitive facts through correct links (random controls excluded). */
export function mostDisclosed(cell: Cell) {
  let best = structuralMethods[0];
  for (const method of structuralMethods) {
    if ((cell.methods[method]?.sensitive_facts_disclosed ?? 0) > (cell.methods[best]?.sensitive_facts_disclosed ?? 0)) {
      best = method;
    }
  }
  return best;
}

export function maxRho(cell: Cell, methods = structuralMethods) {
  return Math.max(0, ...methods.map((method) => cell.methods[method]?.rho ?? 0));
}

export const kindByRole: Record<GraphNode["role"], keyof typeof palette> = {
  masked: "masked_person", candidate: "person", public: "attribute", context: "entity",
};
export const companyColors = {
  bridge: "#7fb7c4",
  context: "#4d7a86",
  publicEdge: palette.attribute,
  revealed: "#ffffff",
};

export type Bridge = {
  id: string;
  label: string;
  relations: string[];
  viaMisfiled: boolean;
  named: number;
  person: boolean;
};
export type CompanyScene = {
  model: {
    nodes: Node[];
    positions: Positions;
    edgeCapacity: number;
    bends: Map<string, number>;
    corpus: string;
    halfWidth: number;
    halfHeight: number;
  };
  frame: Frame;
  bridges: Bridge[];
  candidates: string[];
  misfiled: GraphEdge[];
  sensitive: GraphEdge[];
};

const byId = (left: string, right: string) => left < right ? -1 : left > right ? 1 : 0;

/**
 * Lay out a two-key neighbourhood: the masked key on the left, its neighbours in the middle and the
 * named employees or public profiles that share a shown neighbour on the right. The result only
 * arranges what the API returned. It is a picture of the graph, not a score.
 */
export function companyScene(view: GraphView, corpus: string, options: {
  perAnchor?: number; maxNamed?: number; revealed?: string; compact?: boolean; publicAttributes?: boolean;
  /** "misfiled": mark neighbours reached through a fact moved to ANO_ (two-key). "shared": mark neighbours that public profiles also touch (full mask). */
  highlight?: "misfiled" | "shared";
} = {}): CompanyScene {
  const perAnchor = options.perAnchor ?? 4;
  const shared = options.highlight === "shared";
  const maxNamed = options.maxNamed ?? 24;
  const nodes = new Map(view.graph.nodes.map((node) => [node.id, node]));
  const target = view.focus;
  const other = (edge: GraphEdge, id: string) => edge.source === id ? edge.target : edge.source;
  const own = view.graph.edges.filter((edge) => edge.source === target || edge.target === target);
  const misfiled = own.filter((edge) => edge.misfiled);
  const sensitive = own.filter((edge) => edge.sensitive && !edge.misfiled);
  const anchorOrder: string[] = [];
  for (const edge of [...misfiled, ...own.filter((item) => !item.misfiled)]) {
    const id = other(edge, target);
    if (id !== target && nodes.has(id) && !anchorOrder.includes(id)) anchorOrder.push(id);
  }
  const anchors = new Set(anchorOrder);
  const reach = new Map<string, GraphEdge[]>();
  const reached = new Set<string>();
  for (const edge of view.graph.edges) {
    for (const [anchor, named] of [[edge.source, edge.target], [edge.target, edge.source]]) {
      const role = nodes.get(named)?.role;
      if (!anchors.has(anchor) || named === target || anchors.has(named)) continue;
      if (role !== "candidate" && role !== "public") continue;
      const list = reach.get(named) ?? [];
      list.push(edge);
      reach.set(named, list);
      reached.add(anchor);
    }
  }
  const viaMisfiled = shared ? reached : new Set(misfiled.map((edge) => other(edge, target)));
  const touched = (id: string) => new Set((reach.get(id) ?? []).map((edge) => anchors.has(edge.source) ? edge.source : edge.target)).size;
  const order = (left: string, right: string) => touched(right) - touched(left) || byId(left, right);
  const chosen = new Set<string>();
  for (const anchor of anchorOrder) {
    const named = [...reach.keys()].filter((id) => reach.get(id)!.some((edge) => edge.source === anchor || edge.target === anchor));
    named.sort(order).slice(0, perAnchor).forEach((id) => chosen.add(id));
  }
  if (options.revealed && reach.has(options.revealed)) chosen.add(options.revealed);
  const candidates = [...chosen].sort(order).slice(0, maxNamed);
  if (options.revealed && chosen.has(options.revealed) && !candidates.includes(options.revealed)) {
    candidates[candidates.length - 1] = options.revealed;
  }
  const shownNamed = new Set(candidates);
  const reachEdges = view.graph.edges.filter((edge) => {
    const [left, right] = [edge.source, edge.target];
    return (anchors.has(left) && shownNamed.has(right)) || (anchors.has(right) && shownNamed.has(left));
  });
  const sharedFacts = new Set(shared ? reachEdges.map((edge) =>
    `${edge.relation}\u0000${anchors.has(edge.source) ? edge.source : edge.target}`) : []);
  const attributes = new Set<string>();
  const attributeEdges = options.publicAttributes ? view.graph.edges.filter((edge) => {
    if (edge.side !== "public") return false;
    const profile = nodes.get(edge.source)?.role === "public" ? edge.source : edge.target;
    const attribute = other(edge, profile);
    if (!shownNamed.has(profile) || nodes.get(profile)?.role !== "public" ||
        anchors.has(attribute) || nodes.get(attribute)?.role !== "context") return false;
    attributes.add(attribute);
    return true;
  }) : [];
  const compact = options.compact && candidates.length === 0;

  const positions: Positions = { "2": {}, "3": {} };
  const place = (id: string, x: number, y: number, z: number) => {
    positions["2"][id] = { x, y, z: 0 };
    positions["3"][id] = { x, y, z };
  };
  place(target, compact ? -155 : attributes.size ? -470 : -420, 0, 0);
  const anchorSpacing = anchorOrder.length > 14 ? 44 : 58;
  const anchorHeight = Math.max(40, (anchorOrder.length - 1) * anchorSpacing / 2);
  const anchorX = compact ? 135 : attributes.size ? -155 : -70;
  anchorOrder.forEach((id, index) => place(id, anchorX, anchorHeight - index * anchorSpacing, (index % 3 - 1) * 26));
  const meanY = (id: string) => {
    const ys = (reach.get(id) ?? []).map((edge) => anchors.has(edge.source) ? edge.source : edge.target)
      .map((anchor) => positions["2"][anchor].y);
    return ys.reduce((sum, y) => sum + y, 0) / Math.max(1, ys.length);
  };
  const columns = candidates.length > 14 ? 2 : 1;
  const rows = Math.ceil(candidates.length / columns);
  const candidateSpacing = rows > 10 ? 42 : 56;
  const candidateHeight = Math.max(0, (rows - 1) * candidateSpacing / 2);
  [...candidates].sort((left, right) => meanY(right) - meanY(left) || byId(left, right)).forEach((id, index) => {
    const column = columns === 2 ? index % 2 : 0;
    const row = columns === 2 ? Math.floor(index / 2) : index;
    place(id, (attributes.size ? 145 : 300) + column * 190, candidateHeight - row * candidateSpacing, 24 - column * 48);
  });
  const attributeHeight = Math.max(0, (attributes.size - 1) * 35);
  [...attributes].forEach((id, index) => place(id, columns === 2 ? 620 : 470, attributeHeight - index * 70, 0));

  const shownEdges = [...own, ...reachEdges, ...attributeEdges];
  const pairs = new Map<string, string[]>();
  const asEdge = (edge: GraphEdge, quiet: boolean): Edge & { quiet?: boolean } => ({
    id: edge.id, source: edge.source, target: edge.target, relation: relationLabel(edge.relation, edge.label), quiet,
  });
  const quietReach = reachEdges.length > 24;
  // A symmetric relation is stored in both directions. Label it once.
  const labelled = new Set<string>();
  const once = (edge: GraphEdge) => {
    const key = [edge.relation, ...[edge.source, edge.target].sort(byId)].join("\u0000");
    const seen = labelled.has(key);
    labelled.add(key);
    return seen;
  };
  const edges = [
    ...own.map((edge) => asEdge(edge, once(edge))),
    ...reachEdges.map((edge) => {
      const anchor = anchors.has(edge.source) ? edge.source : edge.target;
      return asEdge(edge, once(edge) || quietReach || !viaMisfiled.has(anchor));
    }),
    ...attributeEdges.map((edge) => asEdge(edge, once(edge))),
  ];
  for (const edge of edges) {
    const pair = [edge.source, edge.target].sort(byId).join("\u0000");
    pairs.set(pair, [...(pairs.get(pair) ?? []), tripleKey(edge)]);
  }
  const bends = new Map<string, number>();
  for (const group of pairs.values()) {
    [...group].sort(byId).forEach((key, index) => bends.set(key, (index - (group.length - 1) / 2) * 26));
  }
  const colors = shownEdges.map((edge) => {
    if (edge.source === target || edge.target === target) {
      if (shared) {
        if (edge.sensitive) return palette.sensitive;
        return sharedFacts.has(`${edge.relation}\u0000${other(edge, target)}`) ? companyColors.bridge : palette.entity;
      }
      return edge.misfiled ? palette.added : edge.sensitive ? palette.sensitive : palette.entity;
    }
    if (edge.side === "public") return companyColors.publicEdge;
    const anchor = anchors.has(edge.source) ? edge.source : edge.target;
    return viaMisfiled.has(anchor) ? companyColors.bridge : companyColors.context;
  });
  const tints = new Map<string, string>();
  const sizes = new Map<string, number>([[target, 9]]);
  viaMisfiled.forEach((id) => tints.set(id, palette.anchor));
  if (options.revealed && positions["2"][options.revealed]) {
    tints.set(options.revealed, companyColors.revealed);
    sizes.set(options.revealed, 8);
  }
  const ids = new Set([target, ...anchorOrder, ...candidates, ...attributes]);
  const sceneNodes: Node[] = [...ids].map((id) => {
    const node = nodes.get(id)!;
    return { id, label: node.label, kind: kindByRole[node.role] ?? "entity" };
  });
  const bridges = anchorOrder.map((id) => {
    const relations = [...new Set(own.filter((edge) => other(edge, target) === id).map((edge) => relationLabel(edge.relation, edge.label)))];
    const named = [...reach.keys()].filter((name) => reach.get(name)!.some((edge) => edge.source === id || edge.target === id)).length;
    const role = nodes.get(id)?.role;
    return { id, label: nodes.get(id)?.label ?? id, relations, viaMisfiled: viaMisfiled.has(id), named,
             person: role === "candidate" || role === "public" };
  });
  return {
    model: {
      nodes: sceneNodes, positions, edgeCapacity: Math.max(1, edges.length), bends, corpus,
      halfWidth: compact ? 295 : columns === 2 ? (attributes.size ? 720 : 640) : 560,
      halfHeight: Math.max(anchorHeight, candidateHeight, attributeHeight, 60),
    },
    frame: { ids, edges, colors, anchors, step: 2, target, sizes, tints },
    bridges,
    candidates,
    misfiled,
    sensitive,
  };
}

/** Parse an offline identity file prepared by `risk_engine twokey reveal-file`, checked against the case on screen. */
export function readRevealFile(text: string, expected: { seed: number; variant: string; corpus: string; sha256: string; target: string }): Reveal {
  let data: Record<string, unknown>;
  try {
    data = JSON.parse(text) as Record<string, unknown>;
  } catch {
    throw new Error("Tệp không phải JSON hợp lệ.");
  }
  if (data.dataset !== "company_minh_hoa") throw new Error("Tệp không thuộc dữ liệu công ty giả lập.");
  if (data.seed !== expected.seed || (data.variant ?? "standard") !== expected.variant) {
    throw new Error("Tệp thuộc seed hoặc biến thể khác bản đang xem.");
  }
  if (data.corpus !== expected.corpus || data.graph_sha256 !== expected.sha256) {
    throw new Error("Tệp được tạo cho corpus hoặc bản phát hành khác.");
  }
  if (data.target !== expected.target) throw new Error(`Tệp dành cho ${String(data.target)}, không phải ${expected.target}.`);
  if (typeof data.identified_key !== "string" || !data.identified_key) throw new Error("Tệp thiếu khóa định danh.");
  return { target: expected.target, identified: data.identified_key };
}

/** Count ordinary facts still attached to a masked key in a published graph. */
export function ordinaryOnMasked(graph: { nodes: { id: string; key_role: string }[]; triples: string[][] },
  labels: Record<string, { classification: string }>) {
  const masked = new Set(graph.nodes.filter((node) => node.key_role === "masked").map((node) => node.id));
  return graph.triples.filter(([head, relation, tail]) =>
    labels[relation]?.classification === "regular" && (masked.has(head) || masked.has(tail))).length;
}
