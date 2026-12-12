import { useEffect, useRef } from "react";
import Graph from "graphology";
import forceAtlas2 from "graphology-layout-forceatlas2";
import Sigma from "sigma";
import { previewPublicGraph } from "./data";

export interface KgNodeInfo { id: string; label: string; kind: "hub" | "profile"; degree: number }

export default function PublicKgGraph({ nodes, onSelect }: { nodes: number; onSelect: (info: KgNodeInfo | null) => void }) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!container.current) return;
    const data = previewPublicGraph(nodes);
    const graph = new Graph();
    data.hubs.forEach((hub) => graph.addNode(hub.id, { x: hub.x, y: hub.y, size: 8, color: "#FCD34D", label: hub.label, kind: "hub" }));
    data.profiles.forEach((profile) => {
      graph.addNode(profile.id, { x: profile.x, y: profile.y, size: 3, color: "#5EEAD4", label: profile.id, kind: "profile" });
      profile.links.forEach((hub) => graph.mergeEdge(profile.id, hub, { size: 0.6, color: "#24506A" }));
    });
    forceAtlas2.assign(graph, { iterations: 80, settings: { ...forceAtlas2.inferSettings(graph), gravity: 1 } });

    const renderer = new Sigma(graph, container.current, {
      labelColor: { color: "#E2E8F0" },
      labelFont: "Be Vietnam Pro, system-ui, sans-serif",
      labelSize: 12,
      labelRenderedSizeThreshold: 7,
      defaultEdgeColor: "#24506A",
    });
    renderer.on("clickNode", ({ node }) => {
      const attrs = graph.getNodeAttributes(node);
      onSelect({ id: node, label: String(attrs.label), kind: attrs.kind === "hub" ? "hub" : "profile", degree: graph.degree(node) });
    });
    renderer.on("clickStage", () => onSelect(null));
    return () => renderer.kill();
  }, [nodes, onSelect]);

  return <div ref={container} className="gw-kg" role="img" aria-label="Toàn cảnh KG công khai: hồ sơ công khai bám quanh các giá trị chung như phòng ban, kỹ năng, thành phố" />;
}
