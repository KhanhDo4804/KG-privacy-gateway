import { useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import type { Person } from "./data";

// Bố cục cố định ba cột: mã ẩn danh · giá trị chung · node có tên.
const X = { ano: 110, value: 400, cand: 690 };
const VALUE_Y: Record<number, number[]> = { 1: [190], 2: [130, 250], 3: [80, 190, 300] };
const CAND_Y = [50, 150, 250, 350];
const SENS = [{ x: 70, y: 300 }, { x: 170, y: 360 }];

function elements(person: Person, reveal: boolean): cytoscape.ElementDefinition[] {
  const values = VALUE_Y[person.values.length] ?? VALUE_Y[3];
  const out: cytoscape.ElementDefinition[] = [
    { data: { id: "ano", label: person.code, w: 140 }, position: { x: X.ano, y: 170 }, classes: "ano" },
  ];
  person.sens.forEach((label, i) => {
    out.push({ data: { id: `s${i}`, label, w: 120 }, position: SENS[i] ?? SENS[1], classes: "sens" });
    out.push({ data: { id: `es${i}`, source: "ano", target: `s${i}` }, classes: "sens" });
  });
  person.values.forEach((value, i) => {
    out.push({ data: { id: `v${i}`, label: value.label, w: 170 }, position: { x: X.value, y: values[i] }, classes: "value" });
    out.push({ data: { id: `em${i}`, source: "ano", target: `v${i}` }, classes: "moved" });
  });
  person.cands.forEach((cand, i) => {
    const hit = reveal && cand.truth;
    out.push({ data: { id: `c${i}`, label: (hit ? "✓ " : "") + cand.name, w: 170 }, position: { x: X.cand, y: CAND_Y[i] }, classes: hit ? "cand truth" : "cand" });
    cand.links.forEach((v) => out.push({ data: { id: `ec${i}-${v}`, source: `v${v}`, target: `c${i}` }, classes: hit ? "truth" : "" }));
  });
  return out;
}

// Kiểu stylesheet của Cytoscape thay đổi giữa các phiên bản, nên để any.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const STYLE: any[] = [
  { selector: "node", style: {
    shape: "round-rectangle", width: "data(w)", height: 40, label: "data(label)",
    "text-valign": "center", "text-halign": "center", "text-wrap": "ellipsis", "text-max-width": "150px",
    "font-family": "Be Vietnam Pro, system-ui, sans-serif", "font-size": 13, "font-weight": 500,
    "border-width": 1.5, "background-color": "#FFFFFF", "border-color": "#CBD5E1", color: "#0F172A",
  } },
  { selector: "node.ano", style: { "background-color": "#EDE9FE", "border-color": "#7C3AED", color: "#4C1D95", "font-weight": 700 } },
  { selector: "node.sens", style: { "background-color": "#FEE2E2", "border-color": "#DC2626", color: "#7F1D1D" } },
  { selector: "node.value", style: { "background-color": "#F1F5F9", "border-color": "#94A3B8" } },
  { selector: "node.truth", style: { "background-color": "#CCFBF1", "border-color": "#0F766E", color: "#134E4A", "font-weight": 700 } },
  { selector: "edge", style: { width: 1.6, "line-color": "#CBD5E1", "curve-style": "bezier" } },
  { selector: "edge.moved", style: { width: 2.6, "line-color": "#EA580C", "line-style": "dashed", "line-dash-pattern": [7, 5] } },
  { selector: "edge.sens", style: { "line-color": "#DC2626" } },
  { selector: "edge.truth", style: { width: 2.6, "line-color": "#0F766E" } },
];

export default function EvidenceGraph({ person, reveal, onExportReady }: {
  person: Person;
  reveal: boolean;
  onExportReady?: (exportPng: () => void) => void;
}) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!container.current) return;
    const cy = cytoscape({
      container: container.current,
      elements: elements(person, reveal),
      style: STYLE,
      layout: { name: "preset" },
      boxSelectionEnabled: false,
      autoungrabify: true,
      minZoom: 0.4,
      maxZoom: 2.5,
    });
    cy.fit(undefined, 24);
    onExportReady?.(() => {
      const link = document.createElement("a");
      link.href = cy.png({ full: true, scale: 2, bg: "#FFFFFF" });
      link.download = `do_thi_${person.code}.png`;
      link.click();
    });
    return () => cy.destroy();
  }, [person, reveal, onExportReady]);

  return <div ref={container} className="gw-graph" role="img" aria-label={`Đồ thị bằng chứng của ${person.code}`} />;
}
