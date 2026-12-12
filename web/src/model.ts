export type Dimension = "2" | "3";
export type Point = { x: number; y: number; z: number };
export type Positions = Record<Dimension, Record<string, Point>>;
export type Node = {
  id: string;
  kind: string;
  label?: string;
  hub?: boolean;
  degree?: number;
};
export type Edge = {
  id: string;
  source: string;
  target: string;
  relation: string;
  sensitive?: boolean;
  /** Drawn without a relation label to keep dense neighbourhoods readable. */
  quiet?: boolean;
};
export type Graph = {
  nodes: Node[];
  edges: Edge[];
  layout?: { positions: Positions };
};
export type Case = {
  sha256: string;
  id: string;
  corpus: string;
  target: string;
};
export type Contribution = { candidate: string; delta: number; score?: number };
type RelationCheck = { matches: number; reason?: "no_neighbor" | "relation" | "direction" };
export type StepCalculation =
  | { kind: "count" }
  | { kind: "allocation"; anchor_degree: number }
  | { kind: "adamic"; anchor_degree: number }
  | { kind: "weighted"; anchor_degree: number; relation_count: number; triple_count: number }
  | { kind: "jaccard"; target_degree: number; candidate_degrees: Record<string, number> }
  | { kind: "relation"; relation_count: number; triple_count: number; checks: Record<string, RelationCheck> };
export type MethodStep = {
  anchor?: string | null;
  phase?: string;
  weight?: number;
  relation?: string;
  direction?: string;
  idf?: number;
  calculation?: StepCalculation;
  population?: number;
  contributions?: Contribution[];
  hidden?: { count: number; total: number };
};
export type PprFrame = {
  iteration: number;
  mass: Record<string, number>;
  incoming?: Record<string, number>;
  total_mass?: number;
  candidate_mass?: number;
};
export type Final = {
  prediction: string | null;
  ranking: { candidate: string; score: number }[];
  score_margin: number | null;
  relative_margin: number | null;
  top_ties?: number;
  scored_candidates?: number;
  population?: number;
  sampling_probability?: number;
};
export type MethodTrace = {
  steps?: MethodStep[];
  frames?: PprFrame[];
  final: Final;
  population?: number;
  seed?: number;
  alpha?: number;
  iterations?: number;
};
export type Trace = Pick<Case, "corpus" | "target"> & Partial<Case> & {
  subgraph: Graph;
  evolution: Record<string, Edge[]>;
  attributes?: Edge[];
  display: { candidates: string[]; ppr_candidates: string[] };
  methods?: Record<string, MethodTrace>;
};
/** What the scene draws: visible nodes, overlay edges and per-node overrides. */
export type Frame = {
  ids: Set<string>;
  edges: Edge[];
  colors: string[];
  anchors: Set<string>;
  step: number;
  target: string;
  sizes?: Map<string, number>;
  tints?: Map<string, string>;
};
export const palette = {
  masked_person: "#ba84ff",
  person: "#56dbe8",
  entity: "#849fae",
  sensitive: "#ffbd6c",
  added: "#ff706f",
  attribute: "#6d9daf",
  anchor: "#f6d16c",
};
export const endpoints = (e: Edge) => [e.source, e.target];
export const tripleKey = (e: Edge) => JSON.stringify([e.source, e.relation, e.target]);

export function prepare(trace: Trace) {
  const candidates = trace.display.candidates;
  const anchors = [...new Set([
    ...trace.evolution[trace.corpus], ...(trace.evolution["00"] ?? []),
  ].flatMap(endpoints))]
    .filter((id) => id !== trace.target && !candidates.includes(id));
  const profileNodes = [...new Set((trace.attributes ?? []).flatMap(endpoints))]
    .filter((id) => id !== trace.target && !candidates.includes(id) && !anchors.includes(id));
  const hasProfile = profileNodes.length > 0;
  const positions: Positions = { "2": {}, "3": {} };
  const place = (id: string, x: number, y: number, z: number) => {
    positions["2"][id] = { x, y, z: 0 };
    positions["3"][id] = { x, y, z };
  };
  place(trace.target, hasProfile ? -416 : -338, 0, 0);
  const dense = (trace.attributes?.length ?? 0) > 16;
  const spacing = hasProfile || dense ? 58 : 40;
  const anchorHeight = Math.max(60, (anchors.length - 1) * spacing / 2);
  const anchorX = hasProfile ? -144 : dense ? -72 : 0;
  anchors.forEach((id, i) => place(id, anchorX, anchorHeight - i * spacing, (i % 3 - 1) * 20));
  const connectedY = (id: string, group: string[]) => {
    const neighbors = trace.subgraph.edges.filter((e) => endpoints(e).includes(id))
      .map((e) => e.source === id ? e.target : e.source)
      .filter((other) => group.includes(other));
    return neighbors.reduce((sum, other) => sum + positions["2"][other].y, 0)
      / Math.max(1, neighbors.length);
  };
  const candidateX = hasProfile ? 132 : 338;
  [...candidates].sort((a, b) => connectedY(b, anchors) - connectedY(a, anchors))
    .forEach((id, i) => place(id, candidateX, ((candidates.length - 1) / 2 - i) * 107, 22));
  const profileHeight = Math.max(0, (profileNodes.length - 1) * 26);
  profileNodes.sort((a, b) => connectedY(b, candidates) - connectedY(a, candidates))
    .forEach((id, i) => place(id, 369, profileHeight - i * 52, 0));
  const pairs = new Map<string, Set<string>>();
  for (const edge of [...trace.subgraph.edges, ...Object.values(trace.evolution).flat()]) {
    const pair = JSON.stringify(endpoints(edge).sort());
    const group = pairs.get(pair) ?? new Set<string>();
    group.add(tripleKey(edge));
    pairs.set(pair, group);
  }
  const bends = new Map<string, number>();
  for (const group of pairs.values()) {
    [...group].sort().forEach((key, index) => {
      bends.set(key, (index - (group.size - 1) / 2) * 24);
    });
  }
  const edgeCapacity = Math.max(trace.subgraph.edges.length,
    ...Object.values(trace.evolution).map((edges) => edges.length + (trace.attributes?.length ?? 0)));
  return {
    nodes: trace.subgraph.nodes, positions, edgeCapacity, bends, corpus: trace.corpus,
    halfWidth: hasProfile ? 514 : 464,
    halfHeight: Math.max(anchorHeight, profileHeight),
  };
}
export function frame(trace: Trace, step: number): Frame {
  const incident = trace.evolution[step === 1 ? "00" : trace.corpus];
  const attributes = trace.attributes ?? [];
  const edges = [...incident, ...attributes];
  const baseline = new Set(trace.evolution["00"].map(tripleKey));
  const anchors = new Set(incident.flatMap(endpoints).filter((id) => id !== trace.target));
  const ids = new Set([trace.target, ...anchors, ...trace.display.candidates, ...attributes.flatMap(endpoints)]);
  const colors = [
    ...incident.map((e) => baseline.has(tripleKey(e)) ? palette.sensitive : palette.added),
    ...attributes.map(() => palette.attribute),
  ];
  return { ids, edges, colors, anchors, step, target: trace.target };
}

const relationLabels: Record<string, string> = {
  basic_title: "Chức danh",
  politician: "Chính khách của đảng",
  legislative_sessions: "Kỳ họp lập pháp",
  ethnicity: "Sắc tộc",
  religion: "Tôn giáo",
  profession: "Nghề nghiệp",
  cause_of_death: "Nguyên nhân tử vong",
  organizations_founded: "Sáng lập tổ chức",
  award_winner: "Đoạt giải",
  award_nominee: "Được đề cử",
  nominated_for: "Đề cử cho",
  film: "Đóng phim",
  produced_by: "Nhà sản xuất",
  currency: "Đơn vị tiền",
  celebrity: "Quan hệ tình cảm",
  notable_people_with_this_condition: "Sức khỏe",
  student: "Học viên",
  place_of_birth: "Nơi sinh",
  nationality: "Quốc tịch",
  influenced_by: "Ảnh hưởng",
  story_by: "Tác giả truyện",
  origin: "Xuất xứ",
  contains: "Chứa địa điểm",
  country: "Quốc gia",
};

const entityLabels: Record<string, string> = {
  dyslexia: "Chứng khó đọc",
  "White Americans": "Người Mỹ da trắng",
  author: "Tác giả",
  guitarist: "Nghệ sĩ guitar",
  politician: "Chính khách",
};

export function relationName(path: string) {
  const parts = path.split("/");
  const leaf = parts.at(-1) ?? path;
  if (leaf === "participant" && parts.at(-2) === "dated") return "Hẹn hò";
  if (leaf === "participant" && parts.at(-2) === "canoodled") return "Thân mật";
  if (leaf === "award_winner" && parts[2] === "award_ceremony") return "Trao giải";
  if (leaf === "award_winner" && parts[2] === "award_winning_work") return "Giải phim";
  if (path.startsWith("/people/person/places_lived.")) return "Từng sống ở";
  if (path.startsWith("/people/person/employment_history.")) return "Nơi làm việc";
  return relationLabels[leaf === "people" ? parts.at(-2) ?? leaf : leaf]
    ?? leaf.replaceAll("_", " ");
}

export function nodeName(node: Node) {
  const label = node.label ?? node.id;
  if (/^(MASK|IND|ENT)_[A-F0-9]{16}$/.test(label)) return label.slice(0, 12);
  return entityLabels[label] ?? label;
}
