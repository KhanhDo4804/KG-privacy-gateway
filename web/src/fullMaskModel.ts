import { companyColors, companyScene, kindByRole, relationLabel, type CompanyScene, type GraphEdge, type GraphView } from "./companyModel";
import { palette, tripleKey, type Edge, type Node, type Positions } from "./model";

export type GraphSide = { nodes: number; triples: number; people: number; values: number };
export type RankedProfile = { id: string; matched: number; relations: Record<string, number> };
export type FullMaskCase = {
  focus: string;
  candidates: number;
  sensitive: string[];
  ranking: RankedProfile[];
  release: GraphView;
  public: GraphView;
  match: GraphView;
};
export type FullMaskPreview = {
  seed: number;
  public_exposure: string;
  release_sha256: string;
  public_sha256: string;
  merge: {
    release: GraphSide;
    public: GraphSide;
    merged: GraphSide;
    shared_values: number;
    duplicate_triples: number;
    shared_by_type: Record<string, number>;
    matched_keys: number;
    matched_pairs: number;
    matched_edges: number;
  };
  cases: FullMaskCase[];
};
export type Layout = Pick<CompanyScene, "model" | "frame">;

const byId = (left: string, right: string) => left < right ? -1 : left > right ? 1 : 0;

/** Keep the first label of each relation leaving a node; later ones are drawn without text. */
function quietRepeats(edges: (Edge & { quiet?: boolean })[], limit = 14) {
  if (edges.length <= limit) return edges;
  const seen = new Set<string>();
  return edges.map((edge) => {
    const key = `${edge.source}\u0000${edge.relation}`;
    const repeated = seen.has(key);
    seen.add(key);
    return repeated ? { ...edge, quiet: true } : edge;
  });
}

function bendsFor(edges: Edge[]) {
  const pairs = new Map<string, string[]>();
  for (const edge of edges) {
    const pair = [edge.source, edge.target].sort(byId).join("\u0000");
    pairs.set(pair, [...(pairs.get(pair) ?? []), tripleKey(edge)]);
  }
  const bends = new Map<string, number>();
  for (const group of pairs.values()) {
    [...group].sort(byId).forEach((key, index) => bends.set(key, (index - (group.length - 1) / 2) * 26));
  }
  return bends;
}

/** The masked key on the left and every released value on the right. */
export function releaseLayout(view: GraphView, corpus: string): Layout {
  const scene = companyScene(view, corpus, { compact: true });
  return { model: scene.model, frame: { ...scene.frame, edges: quietRepeats(scene.frame.edges) } };
}

/** A few public profiles on the left, their values on the right. Shared values sit once between them. */
export function publicLayout(view: GraphView, order: string[], corpus: string): Layout {
  const roles = new Map(view.graph.nodes.map((node) => [node.id, node]));
  const profiles = order.filter((id) => roles.get(id)?.role === "public");
  const rank = new Map(profiles.map((id, index) => [id, index]));
  const profileOf = (edge: GraphEdge) => rank.has(edge.source) ? edge.source : edge.target;
  const valueOf = (edge: GraphEdge) => rank.has(edge.source) ? edge.target : edge.source;
  const edges = view.graph.edges.filter((edge) => rank.has(profileOf(edge)) && !rank.has(valueOf(edge)))
    .sort((left, right) => rank.get(profileOf(left))! - rank.get(profileOf(right))!
      || byId(left.relation, right.relation) || byId(valueOf(left), valueOf(right)));
  const owners = new Map<string, number[]>();
  for (const edge of edges) owners.set(valueOf(edge), [...(owners.get(valueOf(edge)) ?? []), rank.get(profileOf(edge))!]);
  const values = [...owners.keys()];
  const spacing = values.length > 20 ? 34 : 44;
  const valueHeight = Math.max(0, (values.length - 1) * spacing / 2);
  const positions: Positions = { "2": {}, "3": {} };
  const place = (id: string, x: number, y: number, z: number) => {
    positions["2"][id] = { x, y, z: 0 };
    positions["3"][id] = { x, y, z };
  };
  values.forEach((id, index) => place(id, 190, valueHeight - index * spacing, (owners.get(id)!.length > 1 ? 0 : (index % 3 - 1) * 24)));
  const profileHeight = profiles.length > 1 ? Math.max((profiles.length - 1) * 36, valueHeight * 0.6) : 0;
  profiles.forEach((id, index) => {
    const fraction = index / Math.max(1, profiles.length - 1);
    place(id, -250, profileHeight * (1 - 2 * fraction), 0);
  });

  const shown: Edge[] = quietRepeats(edges.map((edge) => ({
    id: edge.id, source: edge.source, target: edge.target, relation: relationLabel(edge.relation, edge.label),
  })));
  const ids = new Set([...profiles, ...values]);
  const nodes: Node[] = [...ids].map((id) => {
    const node = roles.get(id)!;
    return { id, label: node.label, kind: kindByRole[node.role] ?? "entity" };
  });
  const shared = values.filter((id) => owners.get(id)!.length > 1);
  return {
    model: {
      nodes, positions, corpus, edgeCapacity: Math.max(1, shown.length), bends: bendsFor(shown),
      halfWidth: 330, halfHeight: Math.max(150, valueHeight, profileHeight),
    },
    frame: {
      ids, edges: shown, colors: shown.map(() => companyColors.publicEdge),
      anchors: new Set(values), step: 2, target: profiles[0] ?? "",
      sizes: new Map(profiles.map((id) => [id, 8])),
      tints: new Map(shared.map((id) => [id, palette.anchor])),
    },
  };
}

/** The masked key, its values and the public profiles that share an edge with it. Matched values come first. */
export function matchLayout(view: GraphView, corpus: string, profiles: number): Layout {
  const publicIds = new Set(view.graph.nodes.filter(({ role }) => role === "public").map(({ id }) => id));
  const matched = new Set(view.graph.edges.filter((edge) => edge.side === "public")
    .map((edge) => publicIds.has(edge.source) ? edge.target : edge.source));
  const own = (edge: GraphEdge) => edge.source === view.focus || edge.target === view.focus;
  const valueOf = (edge: GraphEdge) => edge.source === view.focus ? edge.target : edge.source;
  const rank = (edge: GraphEdge) => !own(edge) ? 2 : matched.has(valueOf(edge)) ? 0 : 1;
  const ordered = { ...view, graph: { ...view.graph, edges: [...view.graph.edges].sort((left, right) => rank(left) - rank(right)) } };
  const scene = companyScene(ordered, corpus, { highlight: "shared", perAnchor: profiles, maxNamed: profiles });
  // A public edge repeats the relation of the release edge it matches, so only the release side is labelled.
  const edges = quietRepeats(scene.frame.edges).map((edge) =>
    edge.source === view.focus || edge.target === view.focus ? edge : { ...edge, quiet: true });
  return { model: scene.model, frame: { ...scene.frame, edges } };
}

