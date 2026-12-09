import { describe, expect, it } from "vitest";
import type { Trace } from "./model";
import {
  algorithmFrame,
  hiddenAt,
  ranking,
  scoresAt,
  stepCount,
} from "./player";

const trace: Trace = {
  id: "demo",
  corpus: "15",
  target: "MASK_T",
  sha256: "",
  display: { candidates: ["IND_A", "IND_B", "IND_C"], ppr_candidates: ["IND_A", "IND_B"] },
  evolution: {
    "15": [
      { id: "e1", source: "MASK_T", target: "X", relation: "r" },
      { id: "e2", source: "MASK_T", target: "Y", relation: "r" },
    ],
  },
  subgraph: {
    nodes: ["MASK_T", "X", "Y", "IND_A", "IND_B", "IND_C"].map((id) => ({
      id,
      kind: id.startsWith("MASK_") ? "masked_person" : id.startsWith("IND_") ? "person" : "entity",
    })),
    edges: [
      { id: "e1", source: "MASK_T", target: "X", relation: "r" },
      { id: "e2", source: "MASK_T", target: "Y", relation: "r" },
      { id: "e3", source: "IND_A", target: "X", relation: "r" },
      { id: "e4", source: "IND_B", target: "X", relation: "r" },
      { id: "e5", source: "IND_B", target: "Y", relation: "r" },
    ],
    layout: { positions: { "2": {}, "3": {} } },
  },
  methods: {
    resource_allocation: {
      steps: [
        {
          anchor: "X",
          weight: 0.5,
          contributions: [
            { candidate: "IND_A", delta: 0.5 },
            { candidate: "IND_B", delta: 0.5 },
          ],
          hidden: { count: 2, total: 0.25 },
        },
        {
          anchor: "Y",
          weight: 1,
          contributions: [{ candidate: "IND_B", delta: 1 }],
          hidden: { count: 0, total: 0 },
        },
      ],
      final: {
        prediction: "IND_B",
        ranking: [
          { candidate: "IND_B", score: 1.5 },
          { candidate: "IND_A", score: 0.5 },
        ],
        score_margin: 1,
        relative_margin: 2 / 3,
        top_ties: 1,
      },
    },
    ppr_pagerank: {
      frames: [
        { iteration: 1, mass: { MASK_T: 0.15, X: 0.4, IND_A: 0, IND_B: 0 } },
        { iteration: 2, mass: { MASK_T: 0.2, X: 0.3, IND_A: 0.05, IND_B: 0.1 } },
      ],
      final: {
        prediction: "IND_B",
        ranking: [{ candidate: "IND_B", score: 0.1 }],
        score_margin: 0.05,
        relative_margin: 0.5,
      },
    },
  },
};

describe("bộ phát trace", () => {
  it("điểm ở mỗi bước là tổng tiền tố của các delta", () => {
    expect(stepCount(trace, "resource_allocation")).toBe(2);
    expect(scoresAt(trace, "resource_allocation", 0).size).toBe(0);
    const one = scoresAt(trace, "resource_allocation", 1);
    expect(one.get("IND_A")).toBe(0.5);
    expect(one.get("IND_B")).toBe(0.5);
    const two = scoresAt(trace, "resource_allocation", 2);
    expect(two.get("IND_B")).toBe(1.5);
    expect(hiddenAt(trace, "resource_allocation", 2)).toEqual({ count: 2, total: 0.25 });
  });
  it("bước cuối khớp kết quả chính thức", () => {
    const { rows, ties } = ranking(scoresAt(trace, "resource_allocation", 2));
    expect(ties).toBe(1);
    expect(rows.map((r) => [r.candidate, r.score])).toEqual(
      trace.methods!.resource_allocation.final.ranking.map((r) => [r.candidate, r.score]),
    );
  });
  it("hòa điểm xếp theo mã tăng dần và không có người dẫn đầu", () => {
    const { rows, ties } = ranking(scoresAt(trace, "resource_allocation", 1));
    expect(ties).toBe(2);
    expect(rows.map((r) => r.candidate)).toEqual(["IND_A", "IND_B"]);
  });
  it("PPR lấy khối lượng của đúng vòng đang xem", () => {
    expect(stepCount(trace, "ppr_pagerank")).toBe(2);
    expect(scoresAt(trace, "ppr_pagerank", 1).get("IND_B")).toBe(0);
    expect(scoresAt(trace, "ppr_pagerank", 2).get("IND_B")).toBe(0.1);
  });
  it("khung hình có một màu cho mỗi cạnh và giữ nguyên tập node giữa các bước", () => {
    const first = algorithmFrame(trace, { method: "resource_allocation", position: 1 });
    const last = algorithmFrame(trace, { method: "resource_allocation", position: 2 });
    expect(first.colors).toHaveLength(first.edges.length);
    expect([...first.ids].sort()).toEqual([...last.ids].sort());
    expect(last.tints?.get("IND_B")).toBe("#7cf5c4");
    const truth = algorithmFrame(trace, {
      method: "resource_allocation",
      position: 2,
      final: true,
      truth: "IND_A",
    });
    expect(truth.tints?.get("IND_A")).toBe("#ffffff");
    expect(truth.step).toBe(6);
  });
});
