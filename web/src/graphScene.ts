import { type ExplorerData, type GraphEdge, type GraphNode } from './api';

/** Public graph data shared by the 2D and 3D views. */
export interface GraphSceneData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  pathEdgeIds: ReadonlySet<string>;
  selectedCandidate: string | null;
  subjectId: string;
}

export interface GraphSceneOptions {
  labels: boolean;
  onNodeClick: (node: GraphNode) => void;
  onError?: () => void;
}

export interface GraphScene {
  zoom(factor: number): void;
  fit(): void;
  download(): void;
  dispose(): void;
}

/** Select the same published facts in either renderer, without mutating the API response. */
export function selectGraph(data: ExplorerData, evidenceOnly: boolean): GraphSceneData {
  const pathEdgeIds = new Set(data.evidence.paths.flatMap(path => path.edges));
  const anchors = new Set(data.evidence.anchors.map(anchor => anchor.id));
  const endpoints = new Set([data.subject.id, data.selected_candidate]);
  const edges = data.graph.edges.filter(edge => !evidenceOnly
    || pathEdgeIds.has(edge.id)
    || edge.sensitive
    || (anchors.has(edge.source) || anchors.has(edge.target))
      && (endpoints.has(edge.source) || endpoints.has(edge.target)));
  const connected = new Set(edges.flatMap(edge => [edge.source, edge.target]));
  connected.add(data.subject.id);
  if (data.selected_candidate) connected.add(data.selected_candidate);

  return {
    nodes: data.graph.nodes.filter(node => !evidenceOnly || connected.has(node.id)).map(node => ({ ...node })),
    edges: edges.map(edge => ({ ...edge })),
    pathEdgeIds,
    selectedCandidate: data.selected_candidate,
    subjectId: data.subject.id,
  };
}
