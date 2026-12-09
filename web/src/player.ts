import { palette, type Edge, type Frame, type Trace } from "./model";

export const methodOrder = [
  "common_neighbors",
  "jaccard",
  "adamic_adar",
  "resource_allocation",
  "weighted_anchor",
  "relation_path",
  "ppr_pagerank",
  "random_global",
  "random_2hop",
] as const;
export type Method = (typeof methodOrder)[number];

export const methodLabels: Record<Method, string> = {
  common_neighbors: "Common Neighbors",
  jaccard: "Jaccard",
  adamic_adar: "Adamic–Adar",
  resource_allocation: "Resource Allocation",
  weighted_anchor: "Weighted Anchor",
  relation_path: "Relation Path",
  ppr_pagerank: "Personalized PageRank",
  random_global: "Ngẫu nhiên toàn cục",
  random_2hop: "Ngẫu nhiên hai bước",
};

export const methodShortLabels: Record<Method, string> = {
  common_neighbors: "CN",
  jaccard: "Jaccard",
  adamic_adar: "AA",
  resource_allocation: "RA",
  weighted_anchor: "WA",
  relation_path: "Rel. Path",
  ppr_pagerank: "PPR",
  random_global: "NN-TC",
  random_2hop: "NN-2B",
};

export const methodFormulas: Record<Method, string> = {
  common_neighbors:
    "Điểm của ứng viên = số anchor chung với mã đã che. Mỗi anchor cộng 1.",
  jaccard:
    "Đếm anchor chung như Common Neighbors, rồi chia cho số láng giềng của mã + bậc ứng viên − số anchor chung.",
  adamic_adar:
    "Mỗi anchor chung cộng 1 / log(bậc anchor). Anchor càng phổ biến càng ít giá trị.",
  resource_allocation:
    "Mỗi anchor chung cộng 1 / bậc anchor. Phạt anchor phổ biến mạnh hơn Adamic–Adar.",
  weighted_anchor:
    "Mỗi cạnh của mã cộng idf(quan hệ) × trọng số Adamic–Adar của anchor cho các ứng viên nối tới anchor đó.",
  relation_path:
    "Ứng viên được cộng idf(quan hệ) khi có đúng quan hệ đó, cùng chiều, tới cùng anchor.",
  ppr_pagerank:
    "Bước đi ngẫu nhiên xuất phát từ mã đã che, mỗi vòng quay về điểm xuất phát với xác suất 0,15. Chạy 15 vòng.",
  random_global:
    "Đối chứng: chọn ngẫu nhiên một người trong toàn bộ ứng viên.",
  random_2hop:
    "Đối chứng: chọn ngẫu nhiên trong các ứng viên có ít nhất một anchor chung.",
};

export type Kind = "structural" | "ppr" | "random";
export function kindOf(method: Method): Kind {
  if (method === "ppr_pagerank") return "ppr";
  if (method === "random_global" || method === "random_2hop") return "random";
  return "structural";
}

/** Number of playable steps; position 0 means "nothing applied yet". */
export function stepCount(trace: Trace, method: Method): number {
  const m = trace.methods?.[method];
  if (!m) return 0;
  if (kindOf(method) === "ppr") return m.frames?.length ?? 0;
  if (kindOf(method) === "random") return 1;
  return m.steps?.length ?? 0;
}

export function candidatesFor(trace: Trace, method: Method): string[] {
  return kindOf(method) === "ppr"
    ? trace.display.ppr_candidates
    : trace.display.candidates;
}

/** Cumulative score of every displayed candidate after `position` steps. */
export function scoresAt(
  trace: Trace,
  method: Method,
  position: number,
): Map<string, number> {
  const scores = new Map<string, number>();
  const m = trace.methods?.[method];
  if (!m || position <= 0) return scores;
  const kind = kindOf(method);
  if (kind === "ppr") {
    const frame = m.frames?.[Math.min(position, m.frames.length) - 1];
    for (const id of trace.display.ppr_candidates)
      scores.set(id, frame?.mass[id] ?? 0);
    return scores;
  }
  if (kind === "random") {
    if (m.final.prediction) scores.set(m.final.prediction, 1);
    return scores;
  }
  const steps = m.steps ?? [];
  for (const step of steps.slice(0, position))
    for (const c of step.contributions ?? [])
      scores.set(c.candidate, (scores.get(c.candidate) ?? 0) + c.delta);
  return scores;
}

export function hiddenAt(trace: Trace, method: Method, position: number) {
  const steps = trace.methods?.[method]?.steps ?? [];
  let count = 0,
    total = 0;
  if (kindOf(method) !== "structural") return { count, total };
  for (const step of steps.slice(0, Math.max(0, position))) {
    count += step.hidden?.count ?? 0;
    total += step.hidden?.total ?? 0;
  }
  return { count, total };
}

/** Same order as the Python evaluator: score descending, then ID ascending. */
export function ranking(scores: Map<string, number>, eps = 1e-12) {
  const rows = [...scores.entries()]
    .filter(([, score]) => score > eps)
    .map(([candidate, score]) => ({ candidate, score }))
    .sort((a, b) =>
      b.score - a.score !== 0
        ? b.score - a.score
        : a.candidate < b.candidate
          ? -1
          : a.candidate > b.candidate
            ? 1
            : 0,
    );
  const top = rows[0]?.score;
  const ties =
    top === undefined
      ? 0
      : rows.filter((r) => Math.abs(r.score - top) <= eps * Math.max(1, top))
          .length;
  return { rows, ties };
}

/** Weight carried by each anchor in this method (used to size anchors). */
export function anchorWeights(trace: Trace, method: Method) {
  const weights = new Map<string, number>();
  for (const step of trace.methods?.[method]?.steps ?? []) {
    if (!step.anchor) continue;
    const w =
      step.weight ?? (step.idf !== undefined ? step.idf : undefined) ?? 1;
    weights.set(step.anchor, Math.max(weights.get(step.anchor) ?? 0, w));
  }
  return weights;
}

export function anchorsOf(trace: Trace): Set<string> {
  const anchors = new Set<string>();
  for (const e of trace.evolution[trace.corpus] ?? []) {
    if (e.source === trace.target) anchors.add(e.target);
    if (e.target === trace.target) anchors.add(e.source);
  }
  return anchors;
}

const dim = {
  edge: "#28404d",
  edgeLit: "#4d7584",
  candidate: "#3a5966",
  futureAnchor: "#6f6440",
  pastAnchor: "#c9a94f",
};
const lit = {
  anchor: "#ffe08a",
  contribution: "#56dbe8",
  leader: "#7cf5c4",
  focus: "#ffffff",
  truth: "#ffffff",
  ppr: "#ba84ff",
};

export type PlayState = {
  method: Method;
  position: number;
  focus?: string;
  truth?: string;
  final?: boolean;
};

/** Visual state for steps 5–6. Pure: depends only on trace and play state. */
export function algorithmFrame(trace: Trace, state: PlayState): Frame {
  const { method, focus, truth } = state;
  const kind = kindOf(method);
  const n = stepCount(trace, method);
  const position = state.final ? n : Math.max(0, Math.min(state.position, n));
  const anchors = anchorsOf(trace);
  const m = trace.methods?.[method];
  const ids = new Set<string>([trace.target, ...anchors]);
  if (kind === "ppr") trace.subgraph.nodes.forEach((node) => ids.add(node.id));
  else trace.display.candidates.forEach((id) => ids.add(id));
  const inGraph = new Set(trace.subgraph.nodes.map((node) => node.id));
  if (kind === "random" && m?.final.prediction && inGraph.has(m.final.prediction))
    ids.add(m.final.prediction);
  if (truth && inGraph.has(truth)) ids.add(truth);
  for (const id of [...ids]) if (!inGraph.has(id)) ids.delete(id);

  const scores = scoresAt(trace, method, position);
  const { rows, ties } = ranking(scores);
  const leader = ties === 1 ? rows[0]?.candidate : undefined;
  const maxScore = rows[0]?.score ?? 0;
  const sizes = new Map<string, number>();
  const tints = new Map<string, string>();

  // Current structural step and the candidates it touched.
  const current = kind === "structural" && position > 0 ? m?.steps?.[position - 1] : undefined;
  const touched = new Set((current?.contributions ?? []).map((c) => c.candidate));
  const processed = new Set(
    (m?.steps ?? []).slice(0, kind === "structural" ? position : 0).map((s) => s.anchor),
  );

  if (kind === "ppr") {
    const frameMass = position > 0 ? m?.frames?.[position - 1]?.mass ?? {} : {};
    const peak = Math.max(1e-12, ...[...ids].filter((id) => id !== trace.target).map((id) => frameMass[id] ?? 0));
    for (const id of ids) {
      if (id === trace.target) continue;
      const share = Math.sqrt((frameMass[id] ?? 0) / peak);
      sizes.set(id, 2.6 + 6.4 * share);
      if ((frameMass[id] ?? 0) <= 0) tints.set(id, dim.candidate);
    }
  } else {
    const weights = anchorWeights(trace, method);
    const maxWeight = Math.max(1e-12, ...weights.values());
    for (const anchor of anchors) {
      const w = weights.get(anchor) ?? 0;
      sizes.set(anchor, 3.2 + 3.6 * Math.sqrt(w / maxWeight));
      tints.set(
        anchor,
        current?.anchor === anchor
          ? lit.anchor
          : processed.has(anchor)
            ? dim.pastAnchor
            : dim.futureAnchor,
      );
    }
    for (const id of ids) {
      if (id === trace.target || anchors.has(id)) continue;
      const s = scores.get(id) ?? 0;
      sizes.set(id, s > 0 && maxScore > 0 ? 3 + 6 * Math.sqrt(s / maxScore) : 2.6);
      if (s <= 0) tints.set(id, dim.candidate);
      else if (touched.has(id)) tints.set(id, lit.contribution);
    }
    if (current?.anchor) sizes.set(current.anchor, 8);
  }
  if (kind === "random" && position > 0 && m?.final.prediction && ids.has(m.final.prediction)) {
    sizes.set(m.final.prediction, 9);
    tints.set(m.final.prediction, lit.leader);
  }
  if (leader && kind !== "random") tints.set(leader, lit.leader);
  sizes.set(trace.target, 7);
  tints.set(trace.target, palette.masked_person);
  if (truth && ids.has(truth)) {
    sizes.set(truth, Math.max(sizes.get(truth) ?? 0, 8.5));
    tints.set(truth, lit.truth);
  }
  if (focus && ids.has(focus)) {
    sizes.set(focus, Math.max(sizes.get(focus) ?? 0, 8));
    tints.set(focus, lit.focus);
  }

  const edges: Edge[] = trace.subgraph.edges.filter(
    (e) => ids.has(e.source) && ids.has(e.target),
  );
  const colors = edges.map((e) => {
    const ends = [e.source, e.target];
    if (kind === "ppr") {
      const mass = position > 0 ? m?.frames?.[position - 1]?.mass ?? {} : {};
      return ends.every((id) => (mass[id] ?? 0) > 0) ? lit.ppr : dim.edge;
    }
    const a = current?.anchor;
    if (a && ends.includes(a)) {
      const other = e.source === a ? e.target : e.source;
      if (other === trace.target) return lit.anchor;
      if (touched.has(other)) return lit.contribution;
    }
    if (ends.includes(trace.target) && ends.some((id) => processed.has(id)))
      return dim.edgeLit;
    return e.sensitive ? "#7a5d36" : dim.edge;
  });
  return {
    ids,
    edges,
    colors,
    anchors,
    step: state.final ? 6 : 5,
    target: trace.target,
    sizes,
    tints,
  };
}

/** Short, readable form of an opaque person code. */
export function shortId(id: string) {
  return id.length > 18 ? id.slice(0, 13) + "…" : id;
}

/** Last two segments of a Freebase relation path. */
export function shortRelation(relation?: string) {
  if (!relation) return "";
  return relation.split("/").filter(Boolean).slice(-2).join(" / ");
}
