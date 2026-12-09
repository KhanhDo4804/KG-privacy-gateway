import supplements from "./evolution-layouts.json";
export type Dimension = "2" | "3";
export type Point = { x: number; y: number; z: number };
export type Positions = Record<Dimension, Record<string, Point>>;
export type Node = { id: string; kind: string; label?: string; hub?: boolean };
export type Edge = {
  id: string;
  source: string;
  target: string;
  relation: string;
  sensitive?: boolean;
};
export type Graph = {
  nodes: Node[];
  edges: Edge[];
  layout: { positions: Positions };
};
export type Case = {
  sha256: string;
  id: string;
  corpus: string;
  target: string;
};
export type Contribution = { candidate: string; delta: number };
export type MethodStep = {
  anchor?: string | null;
  phase?: string;
  weight?: number;
  relation?: string;
  direction?: string;
  idf?: number;
  population?: number;
  contributions?: Contribution[];
  hidden?: { count: number; total: number };
};
export type PprFrame = {
  iteration: number;
  mass: Record<string, number>;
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
  alpha?: number;
  iterations?: number;
};
export type Trace = Case & {
  subgraph: Graph;
  evolution: Record<string, Edge[]>;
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
export const rates = ["00", "05", "10", "15", "15_nested"];
export const palette = {
  masked_person: "#ba84ff",
  person: "#56dbe8",
  entity: "#849fae",
  sensitive: "#ffbd6c",
  added: "#ff706f",
  anchor: "#f6d16c",
};
export function prepare(graph: Graph, trace: Trace | null, hash: string) {
  const positions: Positions = {
    "2": { ...graph.layout.positions["2"] },
    "3": { ...graph.layout.positions["3"] },
  };
  const nodes = graph.nodes.slice();
  if (trace) {
    const seen = new Set(nodes.map((n) => n.id));
    const extra = [
      ...new Set(
        Object.values(trace.evolution)
          .flat()
          .flatMap((e) => [e.source, e.target]),
      ),
    ]
      .filter((id) => !seen.has(id))
      .sort();
    const saved = (supplements as Record<string, Record<Dimension, Point[]>>)[
      hash
    ];
    if (
      extra.length &&
      (!saved ||
        saved["2"].length !== extra.length ||
        saved["3"].length !== extra.length)
    )
      return null;
    extra.forEach((id, i) => {
      nodes.push({
        id,
        kind: id.startsWith("MASK_")
          ? "masked_person"
          : /^(IND|PERS)_/.test(id)
            ? "person"
            : "entity",
      });
      for (const dim of ["2", "3"] as const) positions[dim][id] = saved[dim][i];
    });
  }
  return {
    nodes,
    edges: graph.edges,
    positions,
    evolutionSizes: Object.values(trace?.evolution ?? {}).map(
      (edges) => edges.length,
    ),
  };
}
export function frame(trace: Trace, step: number, rate: string): Frame {
  const corpus = step === 2 ? "00" : step === 4 ? trace.corpus : rate;
  const incident = trace.evolution[corpus];
  const key = (e: Edge) => JSON.stringify([e.source, e.relation, e.target]);
  const baseline = new Set(trace.evolution["00"].map(key));
  const anchors = new Set(
    incident
      .flatMap((e) => [e.source, e.target])
      .filter((id) => id !== trace.target),
  );
  const ids = new Set([
    trace.target,
    ...anchors,
    ...(step === 4
      ? [...trace.display.candidates, ...trace.display.ppr_candidates]
      : []),
  ]);
  const edges =
    step === 4
      ? trace.subgraph.edges.filter(
          (e) => ids.has(e.source) && ids.has(e.target),
        )
      : incident;
  const colors = edges.map((e) =>
    step === 4
      ? e.sensitive
        ? palette.sensitive
        : "#527a8b"
      : baseline.has(key(e))
        ? palette.sensitive
        : palette.added,
  );
  return { ids, edges, colors, anchors, step, target: trace.target };
}
