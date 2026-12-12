import { useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import type { PersonDetail } from "./api";

// Bố cục cố định ba cột: mã ẩn danh · giá trị chung · ứng viên (top-5 của phương pháp mạnh nhất).
const X = { ano: 110, value: 420, cand: 740 };
export const NODE_TYPES: Record<string, string> = {
  department: "Phòng ban", project: "Dự án", skill: "Kỹ năng", skill_group: "Nhóm kỹ năng", job_title: "Chức danh",
  province: "Tỉnh", commune: "Xã", team: "Nhóm", year: "Năm", year_range: "Khoảng năm", age_band: "Nhóm tuổi",
  branch: "Chi nhánh", school: "Trường", degree: "Bằng cấp", employee: "Nhân viên", person: "Người",
};

function spread(count: number, height: number): number[] {
  return Array.from({ length: count }, (_, index) => ((index + 0.5) * height) / Math.max(1, count));
}

export function elements(detail: PersonDetail, reveal: boolean): cytoscape.ElementDefinition[] {
  const { graph, kind } = detail;
  const height = Math.max(380, graph.values.length * 54, graph.candidates.length * 74);
  const valueY = spread(graph.values.length, height);
  const candY = spread(graph.candidates.length, height);
  const anoY = height / 2 - (graph.sensitive.length ? 40 : 0);
  const out: cytoscape.ElementDefinition[] = [
    { data: { id: "ano", label: graph.target, w: 140 }, position: { x: X.ano, y: anoY }, classes: "ano" },
  ];
  graph.sensitive.forEach((fact, index) => {
    out.push({ data: { id: `s${index}`, label: `${fact.relation}\n${fact.value}`, w: 150 },
      position: { x: X.ano + (index % 2 ? 70 : -40), y: anoY + 90 + index * 56 }, classes: "sens" });
    out.push({ data: { id: `es${index}`, source: "ano", target: `s${index}` }, classes: "sens" });
  });
  graph.values.forEach((value, index) => {
    out.push({ data: { id: `v${index}`, label: `${NODE_TYPES[value.type] ?? value.type}\n${value.id}`, w: 190 },
      position: { x: X.value, y: valueY[index] }, classes: "value" });
    out.push({ data: { id: `ev${index}`, source: "ano", target: `v${index}` }, classes: kind === "nhay_cam" ? "moved" : "released" });
  });
  graph.candidates.forEach((cand, index) => {
    const hit = reveal && cand.truth;
    const rank = cand.in_top ? `#${cand.rank}` : `hạng ${cand.rank ?? "—"}`;
    out.push({ data: { id: `c${index}`, label: `${hit ? "✓ " : ""}${cand.label}\n${rank}`, w: kind === "che_het" ? 230 : 170 },
      position: { x: X.cand, y: candY[index] }, classes: hit ? "cand truth" : cand.in_top ? "cand" : "cand outside" });
    cand.links.forEach((link) => out.push({ data: { id: `ec${index}-${link}`, source: `v${link}`, target: `c${index}` }, classes: hit ? "truth" : "" }));
  });
  return out;
}

// Kiểu stylesheet của Cytoscape thay đổi giữa các phiên bản, nên để any.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const STYLE: any[] = [
  { selector: "node", style: {
    shape: "round-rectangle", width: "data(w)", height: 46, label: "data(label)",
    "text-valign": "center", "text-halign": "center", "text-wrap": "wrap", "text-max-width": "200px",
    "font-family": "Be Vietnam Pro, system-ui, sans-serif", "font-size": 12, "font-weight": 500,
    "border-width": 1.5, "background-color": "#FFFFFF", "border-color": "#CBD5E1", color: "#0F172A",
  } },
  { selector: "node.ano", style: { "background-color": "#EDE9FE", "border-color": "#7C3AED", color: "#4C1D95", "font-weight": 700, "font-size": 13 } },
  { selector: "node.sens", style: { "background-color": "#FEE2E2", "border-color": "#DC2626", color: "#7F1D1D" } },
  { selector: "node.value", style: { "background-color": "#F1F5F9", "border-color": "#94A3B8" } },
  { selector: "node.outside", style: { "border-style": "dashed" } },
  { selector: "node.truth", style: { "background-color": "#CCFBF1", "border-color": "#0F766E", color: "#134E4A", "font-weight": 700 } },
  { selector: "edge", style: { width: 1.6, "line-color": "#CBD5E1", "curve-style": "bezier" } },
  { selector: "edge.released", style: { width: 2, "line-color": "#7C3AED" } },
  { selector: "edge.moved", style: { width: 2.6, "line-color": "#EA580C", "line-style": "dashed", "line-dash-pattern": [7, 5] } },
  { selector: "edge.sens", style: { "line-color": "#DC2626" } },
  { selector: "edge.truth", style: { width: 2.6, "line-color": "#0F766E" } },
];

export default function EvidenceGraph({ detail, reveal, onExportReady }: {
  detail: PersonDetail;
  reveal: boolean;
  onExportReady?: (exportPng: () => void) => void;
}) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!container.current) return;
    const cy = cytoscape({
      container: container.current,
      elements: elements(detail, reveal),
      style: STYLE,
      layout: { name: "preset" },
      boxSelectionEnabled: false,
      autoungrabify: true,
      minZoom: 0.3,
      maxZoom: 2.5,
    });
    cy.fit(undefined, 24);
    onExportReady?.(() => {
      const link = document.createElement("a");
      link.href = cy.png({ full: true, scale: 2, bg: "#FFFFFF" });
      link.download = `do_thi_${detail.target}.png`;
      link.click();
    });
    return () => cy.destroy();
  }, [detail, reveal, onExportReady]);

  return <div ref={container} className="gw-graph" role="img" aria-label={`Đồ thị bằng chứng của ${detail.target}`} />;
}
