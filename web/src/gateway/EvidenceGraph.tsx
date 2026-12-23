import { useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import type { EvidenceCandidate, PersonDetail } from "./api";

// Bố cục cố định ba cột: mã ẩn danh (mã đang xem và vài mã khác) · giá trị chung · ứng viên có tên.
// Fact nhạy cảm của mã đang xem nằm ở mép trái, cạnh mã đó.
const X = { sens: 60, ano: 245, value: 520, cand: 830 };
const W = { sens: 132, ano: 140, key: 112, value: 206, cand: 244, other: 226 };
const LANE = { ano: 176, value: 238, cand: 272 };
const HEAD = 64;   // chỗ cho tên cột ở đầu mỗi cột
const FOOT = 24;
const ROW = { value: 76, top: 52, other: 44, key: 50 };
const GROUP_GAP = 34;

export const NODE_TYPES: Record<string, string> = {
  department: "Phòng ban", project: "Dự án", skill: "Kỹ năng", skill_group: "Nhóm kỹ năng", job_title: "Chức danh",
  province: "Tỉnh", commune: "Xã", team: "Nhóm", year: "Năm", year_range: "Khoảng năm", age_band: "Nhóm tuổi",
  branch: "Chi nhánh", school: "Trường", degree: "Bằng cấp", employee: "Nhân viên", person: "Người",
  level: "Cấp bậc", university: "Trường đại học", client: "Khách hàng", organization: "Tổ chức",
};

const scoreText = (value: number) => value.toPrecision(3).replace(".", ",");
const byRank = (a: { rank: number | null }, b: { rank: number | null }) =>
  (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER);

/** Vị trí cách đều `step`, căn giữa quanh `center`. */
function column(count: number, step: number, center: number): number[] {
  const start = center - ((count - 1) * step) / 2;
  return Array.from({ length: count }, (_, index) => start + index * step);
}

type Rest = { id: string; cand: Pick<EvidenceCandidate, "label" | "rank" | "links">; truth: boolean };

export function elements(detail: PersonDetail, reveal: boolean): cytoscape.ElementDefinition[] {
  const { graph, kind } = detail;
  const keys = graph.other_keys ?? [];
  const top = graph.candidates.filter((cand) => cand.in_top);
  // Ứng viên đúng nằm ngoài top-5 xếp chung với các ứng viên khác theo hạng, trông như họ cho tới khi hiện đáp án.
  const rest: Rest[] = [
    ...graph.candidates.flatMap((cand, index) => (cand.in_top ? [] : [{ id: `c${index}`, cand, truth: cand.truth }])),
    ...(graph.other_candidates ?? []).map((cand, index) => ({ id: `o${index}`, cand, truth: false })),
  ].sort((a, b) => byRank(a.cand, b.cand));

  const candSpan = top.length * ROW.top + (rest.length ? GROUP_GAP + rest.length * ROW.other : 0);
  const span = Math.max(graph.values.length * ROW.value, candSpan, (keys.length + 1) * ROW.key, 300);
  const height = HEAD + span + FOOT;
  const middle = HEAD + span / 2;
  // Ít giá trị thì giãn chúng theo chiều cao cột ứng viên, để cạnh không dồn vào một chỗ.
  const valueStep = Math.min(150, Math.max(ROW.value, candSpan / Math.max(1, graph.values.length)));
  const valueY = column(graph.values.length, valueStep, middle);
  const linkY = (links: number[]) => (links.length ? links.reduce((sum, link) => sum + valueY[link], 0) / links.length : middle);
  const out: cytoscape.ElementDefinition[] = [];

  const lane = (id: string, x: number, width: number, label: string) => out.push({
    data: { id, label, w: width, h: height - 8 }, position: { x, y: height / 2 }, classes: "lane",
  });
  lane("lane-ano", X.ano, LANE.ano, "Mã ẩn danh");
  lane("lane-value", X.value, LANE.value, "Giá trị chung");
  lane("lane-cand", X.cand, LANE.cand, top.length ? `Ứng viên có tên · top-${top.length}` : "Ứng viên có tên");
  if (!graph.values.length) {
    out.push({ data: { id: "no-values", label: "Không còn giá trị chung\nvới ứng viên nào", w: W.value, h: 36 },
      position: { x: X.value, y: middle }, classes: "caption" });
  }

  // Cột trái: mã đang xem ở giữa; các mã ẩn danh khác xếp theo vị trí trung bình của giá trị chúng nối tới.
  const sorted = keys.map((key, index) => ({ index, y: linkY(key.links) })).sort((a, b) => a.y - b.y);
  const half = Math.floor(sorted.length / 2);
  const order = [...sorted.slice(0, half).map((row) => row.index), -1, ...sorted.slice(half).map((row) => row.index)];
  const leftY = column(order.length, ROW.key, middle);
  const anoY = leftY[half];
  out.push({ data: { id: "ano", label: graph.target, w: W.ano, h: 50 }, position: { x: X.ano, y: anoY }, classes: "ano" });
  order.forEach((index, row) => {
    if (index < 0) return;
    out.push({ data: { id: `k${index}`, label: keys[index].id, w: W.key, h: 32 }, position: { x: X.ano, y: leftY[row] }, classes: "key" });
    keys[index].links.forEach((link) => out.push({ data: { id: `ek${index}-${link}`, source: `k${index}`, target: `v${link}` }, classes: "context" }));
  });

  graph.sensitive.forEach((fact, index) => {
    const y = anoY + (index - (graph.sensitive.length - 1) / 2) * 52;
    out.push({ data: { id: `s${index}`, label: `${fact.relation}\n${fact.value}`, w: W.sens, h: 42 }, position: { x: X.sens, y }, classes: "sens" });
    out.push({ data: { id: `es${index}`, source: "ano", target: `s${index}` }, classes: "sens" });
  });

  graph.values.forEach((value, index) => {
    const type = NODE_TYPES[value.type] ?? value.type;
    const counts = value.named === undefined ? `gắn với ${value.degree} node`
      : `${value.named} node tên · ${value.masked ?? 0} mã ẩn danh`;
    out.push({ data: { id: `v${index}`, label: `${type} · ${value.id}\n${counts}`, w: W.value, h: 50 },
      position: { x: X.value, y: valueY[index] }, classes: "value" });
    out.push({ data: { id: `ev${index}`, source: "ano", target: `v${index}` }, classes: kind === "nhay_cam" ? "moved" : "released" });
  });

  const startY = middle - candSpan / 2;
  top.forEach((cand, row) => {
    const index = graph.candidates.indexOf(cand);
    const hit = reveal && cand.truth;
    out.push({ data: { id: `c${index}`, label: `${hit ? "✓ " : ""}#${cand.rank}  ${cand.label}\nđiểm ${scoreText(cand.score)}`, w: W.cand, h: 42 },
      position: { x: X.cand, y: startY + (row + 0.5) * ROW.top }, classes: hit ? "cand truth" : "cand" });
    cand.links.forEach((link) => out.push({ data: { id: `ec${index}-${link}`, source: `v${link}`, target: `c${index}` }, classes: hit ? "truth" : "top" }));
  });
  if (rest.length) {
    const restY = startY + top.length * ROW.top + GROUP_GAP;
    const title = graph.other_candidates?.length ? "Ứng viên khác có cùng giá trị" : "Ứng viên khác";
    out.push({ data: { id: "rest-title", label: title, w: W.other, h: 16 },
      position: { x: X.cand, y: restY - 12 }, classes: "caption" });
    rest.forEach(({ id, cand, truth }, row) => {
      const hit = reveal && truth;
      const rank = cand.rank === null ? "không có điểm" : `hạng ${cand.rank}`;
      out.push({ data: { id, label: `${hit ? "✓ " : ""}${cand.label}\n${rank}`, w: W.other, h: 36 },
        position: { x: X.cand, y: restY + (row + 0.5) * ROW.other }, classes: hit ? "cand other truth" : "cand other" });
      cand.links.forEach((link) => out.push({ data: { id: `e${id}-${link}`, source: `v${link}`, target: id }, classes: hit ? "truth" : "context" }));
    });
  }
  return out;
}

// Nền cột nằm dưới cạnh, cạnh nằm dưới node: so z-index giữa node và cạnh (`manual`).
// Kiểu stylesheet của Cytoscape thay đổi giữa các phiên bản, nên để any.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const STYLE: any[] = [
  { selector: "node", style: {
    shape: "round-rectangle", "corner-radius": 9, width: "data(w)", height: "data(h)", label: "data(label)",
    "text-valign": "center", "text-halign": "center", "text-wrap": "wrap", "text-max-width": "236px", "line-height": 1.3,
    "font-family": "Be Vietnam Pro, system-ui, sans-serif", "font-size": 12, "font-weight": 500,
    "border-width": 1.5, "background-color": "#FFFFFF", "border-color": "#CBD5E1", color: "#0F172A",
    "z-index-compare": "manual", "z-index": 10, "transition-property": "opacity", "transition-duration": 120,
  } },
  { selector: "node.lane", style: {
    "background-color": "#F8FAFC", "border-width": 1, "border-color": "#EDF1F5", "corner-radius": 16, "z-index": 0,
    "text-valign": "top", "text-margin-y": 30, color: "#334155", "font-size": 13, "font-weight": 700, events: "no",
  } },
  { selector: "node.caption", style: {
    "background-opacity": 0, "border-width": 0, color: "#64748B", "font-size": 11, "font-weight": 600, events: "no",
  } },
  { selector: "node.ano", style: {
    "background-color": "#6D28D9", "border-color": "#4C1D95", "border-width": 2, color: "#FFFFFF", "font-size": 14, "font-weight": 700,
    "font-family": "Cascadia Mono, Consolas, monospace", "underlay-color": "#A78BFA", "underlay-opacity": 0.28,
    "underlay-padding": 6, "underlay-shape": "round-rectangle", "z-index": 12,
  } },
  { selector: "node.key", style: {
    "background-color": "#FAF5FF", "border-color": "#DDD6FE", color: "#7C3AED", "font-size": 11,
    "font-family": "Cascadia Mono, Consolas, monospace",
  } },
  { selector: "node.sens", style: { "background-color": "#FEF2F2", "border-color": "#F87171", color: "#991B1B", "font-size": 11 } },
  { selector: "node.value", style: { "border-color": "#94A3B8" } },
  { selector: "node.cand", style: { "border-color": "#64748B" } },
  { selector: "node.other", style: { "border-color": "#E2E8F0", color: "#64748B", "font-size": 11, "font-weight": 400 } },
  { selector: "node.truth", style: {
    "background-color": "#CCFBF1", "border-color": "#0F766E", "border-width": 2.5, color: "#134E4A", "font-weight": 700,
    "underlay-color": "#5EEAD4", "underlay-opacity": 0.35, "underlay-padding": 5, "underlay-shape": "round-rectangle",
  } },
  { selector: "edge", style: {
    width: 1.3, "line-color": "#CBD5E1", "curve-style": "straight", "z-index-compare": "manual", "z-index": 5,
    // Cạnh đi từ mép phải của node bên trái sang mép trái của node bên phải, không cắt qua node.
    "source-endpoint": "50% 0%", "target-endpoint": "-50% 0%",
    "transition-property": "opacity, line-color, width", "transition-duration": 120,
  } },
  { selector: "edge.context", style: { width: 1, "line-color": "#E2E8F0" } },
  { selector: "edge.top", style: { width: 1.7, "line-color": "#94A3B8" } },
  { selector: "edge.released", style: { width: 2.4, "line-color": "#7C3AED" } },
  { selector: "edge.moved", style: { width: 2.6, "line-color": "#EA580C", "line-style": "dashed", "line-dash-pattern": [7, 5] } },
  { selector: "edge.sens", style: { width: 2, "line-color": "#F87171", "source-endpoint": "-50% 0%", "target-endpoint": "50% 0%" } },
  { selector: "edge.truth", style: { width: 3, "line-color": "#0F766E", "z-index": 7 } },
  { selector: ".faded", style: { opacity: 0.12 } },
  { selector: "edge.focus", style: { width: 2.4, "line-color": "#334155", "z-index": 8 } },
  { selector: "edge.moved.focus", style: { "line-color": "#EA580C" } },
  { selector: "edge.truth.focus", style: { "line-color": "#0F766E", width: 3 } },
];

const FOCUSABLE = "node.ano, node.key, node.value, node.cand";

export default function EvidenceGraph({ detail, reveal, onExportReady }: {
  detail: PersonDetail;
  reveal: boolean;
  onExportReady?: (exportPng: () => void) => void;
}) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const box = container.current;
    if (!box) return;
    const cy = cytoscape({
      container: box,
      elements: elements(detail, reveal),
      style: STYLE,
      layout: { name: "preset" },
      boxSelectionEnabled: false,
      autoungrabify: true,
      autounselectify: true,
      minZoom: 0.3,
      maxZoom: 2.5,
    });
    // Chiều cao khung theo tỉ lệ của đồ thị, để chữ giữ cỡ đọc được khi có nhiều node.
    const bounds = cy.elements().boundingBox();
    const scale = Math.min(1.15, (box.clientWidth - 24) / Math.max(1, bounds.w));
    if (scale > 0) {
      box.style.height = `${Math.round(Math.min(900, Math.max(380, bounds.h * scale + 24)))}px`;
      cy.resize();
    }
    cy.fit(undefined, 12);

    // Rê chuột hoặc chạm vào một node: làm nổi node đó, các node kề và cạnh của nó; mã đang xem luôn rõ.
    const clear = () => cy.elements().removeClass("faded focus");
    const focus = (node: cytoscape.NodeSingular) => {
      clear();
      const near = node.closedNeighborhood().nodes().union(cy.getElementById("ano"));
      const edges = node.connectedEdges().union(
        near.filter(".value").connectedEdges().filter((edge) => edge.source().id() === "ano"));
      cy.elements().not(near.union(edges)).not(".lane, .caption").addClass("faded");
      edges.addClass("focus");
    };
    cy.on("mouseover tap", FOCUSABLE, (event) => focus(event.target));
    cy.on("mouseout", FOCUSABLE, clear);
    cy.on("tap", (event) => { if (event.target === cy) clear(); });

    onExportReady?.(() => {
      clear();
      const link = document.createElement("a");
      link.href = cy.png({ full: true, scale: 2, bg: "#FFFFFF" });
      link.download = `do_thi_${detail.target}.png`;
      link.click();
    });
    return () => cy.destroy();
  }, [detail, reveal, onExportReady]);

  return <div ref={container} className="gw-graph" role="img" aria-label={`Đồ thị bằng chứng của ${detail.target}`} />;
}
