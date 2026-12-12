import { useEffect, useRef } from "react";
import Graph from "graphology";
import forceAtlas2 from "graphology-layout-forceatlas2";
import Sigma from "sigma";
import type { PublicKgView, PublicNode } from "./api";

export const PERSON_TYPE = "public_person";
export const NODE_COLORS: Record<string, string> = {
  public_person: "#5EEAD4", skill: "#FCD34D", skill_group: "#FDE68A", province: "#FDBA74", commune: "#FED7AA",
  job_title: "#C4B5FD", year: "#93C5FD", university: "#F9A8D4", project: "#86EFAC", department: "#FCA5A5",
  organization: "#E2E8F0", branch: "#CBD5E1", client: "#A5B4FC",
};
const colorOf = (type: string) => NODE_COLORS[type] ?? "#E2E8F0";

/** Đồ thị con của KG công khai quanh một node, vẽ bằng Sigma, bố cục ForceAtlas2 (xác định: vị trí ban đầu theo thứ tự). */
export default function PublicKgGraph({ subgraph, onSelect }: {
  subgraph: PublicKgView["subgraph"]; onSelect: (node: PublicNode | null) => void;
}) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!container.current) return;
    const graph = new Graph();
    const count = subgraph.nodes.length;
    subgraph.nodes.forEach((node, index) => {
      const angle = (index / Math.max(1, count)) * Math.PI * 2 * 7;
      const radius = node.id === subgraph.focus ? 0 : 20 + (index % 17) * 6;
      const person = node.type === PERSON_TYPE;
      graph.addNode(node.id, {
        x: Math.cos(angle) * radius, y: Math.sin(angle) * radius,
        size: node.id === subgraph.focus ? 12 : person ? 3 : Math.min(10, 4 + Math.log2(1 + node.degree)),
        color: node.id === subgraph.focus ? "#F87171" : colorOf(node.type),
        label: node.label, kind: node.type,
      });
    });
    subgraph.edges.forEach((edge) => {
      if (graph.hasNode(edge.source) && graph.hasNode(edge.target)) {
        graph.mergeEdge(edge.source, edge.target, { size: 0.6, color: "#24506A", label: edge.relation });
      }
    });
    forceAtlas2.assign(graph, { iterations: 120, settings: { ...forceAtlas2.inferSettings(graph), gravity: 1 } });

    const renderer = new Sigma(graph, container.current, {
      labelColor: { color: "#E2E8F0" },
      labelFont: "Be Vietnam Pro, system-ui, sans-serif",
      labelSize: 12,
      labelRenderedSizeThreshold: 7,
      defaultEdgeColor: "#24506A",
    });
    const byId = new Map(subgraph.nodes.map((node) => [node.id, node]));
    renderer.on("clickNode", ({ node }) => onSelect(byId.get(node) ?? null));
    renderer.on("clickStage", () => onSelect(null));
    return () => renderer.kill();
  }, [subgraph, onSelect]);

  return <div ref={container} className="gw-kg" role="img" aria-label={`Đồ thị con của KG công khai quanh ${subgraph.focus}: ${subgraph.nodes.length} node, ${subgraph.edges.length} cạnh`} />;
}
