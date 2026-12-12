import { describe, expect, it } from "vitest";
import { prepare, tripleKey, type Trace } from "./model";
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
  it("hiện sẵn ứng viên và mở dần các cạnh đã nối theo bước đang xem", () => {
    const start = algorithmFrame(trace, { method: "resource_allocation", position: 0 });
    const first = algorithmFrame(trace, { method: "resource_allocation", position: 1 });
    const last = algorithmFrame(trace, { method: "resource_allocation", position: 2 });
    expect([...start.ids]).toEqual(["MASK_T", "X", "Y", "IND_A", "IND_B", "IND_C"]);
    expect(start.edges.map((edge) => edge.id)).toEqual(["e1", "e2"]);
    expect(first.ids).toEqual(start.ids);
    expect(last.ids).toEqual(start.ids);
    expect(first.edges.map((edge) => edge.id)).toEqual(["e1", "e2", "e3", "e4"]);
    expect(last.edges.map((edge) => edge.id)).toEqual(["e1", "e2", "e3", "e4", "e5"]);
    expect(first.colors).toHaveLength(first.edges.length);
    expect(first.colors[2]).toBe("#56dbe8");
    expect(last.colors[2]).toBe("#508c99");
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

  it("không thêm ứng viên vào khung nếu ứng viên đúng nằm ngoài danh sách hiển thị", () => {
    const subset = { ...trace, display: { ...trace.display, candidates: ["IND_A", "IND_B"] } };
    const view = algorithmFrame(subset, { method: "resource_allocation", position: 2, truth: "IND_C" });
    expect(view.ids.has("IND_C")).toBe(false);
    expect(view.tints?.has("IND_C")).toBe(false);
  });

  it("đồ thị ngẫu nhiên hai bước chỉ hiện đường qua láng giềng chung", () => {
    const sampled: Trace = {
      ...trace,
      subgraph: { ...trace.subgraph, edges: [
        ...trace.subgraph.edges,
        { id: "unrelated", source: "IND_B", target: "IND_C", relation: "r" },
      ] },
      methods: { random_2hop: { final: { ...trace.methods!.resource_allocation.final, population: 41 } } },
    };
    const before = algorithmFrame(sampled, { method: "random_2hop", position: 0 });
    const after = algorithmFrame(sampled, { method: "random_2hop", position: 1 });
    expect([...before.ids]).toEqual(["MASK_T", "X", "Y", "IND_A", "IND_B"]);
    expect(before.edges.map((edge) => edge.id)).toEqual(["e1", "e2", "e3", "e4", "e5"]);
    expect(after.ids).toEqual(before.ids);
    expect(after.tints?.get("IND_B")).toBe("#7cf5c4");
    expect(before.tints?.get("IND_B")).not.toBe(after.tints?.get("IND_B"));
  });

  it("Relation Path chỉ vẽ cạnh cùng quan hệ và cùng chiều với cạnh đang xét", () => {
    const scored = trace.methods!.resource_allocation;
    const directedTrace: Trace = {
      ...trace,
      subgraph: { ...trace.subgraph, edges: [
        ...trace.subgraph.edges,
        { id: "ngược", source: "X", target: "IND_A", relation: "r" },
        { id: "khác", source: "IND_A", target: "X", relation: "s" },
      ] },
      methods: { relation_path: {
        ...scored,
        steps: [{ ...scored.steps![0], relation: "r", direction: "out" }],
      } },
    };
    const view = algorithmFrame(directedTrace, { method: "relation_path", position: 1 });
    expect(view.edges.map((edge) => edge.id)).toEqual(["e1", "e2", "e3", "e4"]);
  });

  it("giữ nền thuộc tính và chỉ làm sáng các cạnh đã góp điểm", () => {
    const attributes = trace.subgraph.edges.slice(2);
    const data = { ...trace, attributes };
    const start = algorithmFrame(data, { method: "resource_allocation", position: 0 });
    const first = algorithmFrame(data, { method: "resource_allocation", position: 1 });
    const last = algorithmFrame(data, { method: "resource_allocation", position: 2 });
    expect(start.edges.map((edge) => edge.id)).toEqual(["e1", "e2", "e3", "e4", "e5"]);
    expect(first.edges).toEqual(start.edges);
    expect(start.colors.slice(2)).toEqual(["#456274", "#456274", "#456274"]);
    expect(first.colors.slice(2)).toEqual(["#56dbe8", "#56dbe8", "#456274"]);
    expect(last.colors.slice(2)).toEqual(["#508c99", "#508c99", "#56dbe8"]);
  });

  it("tách hai quan hệ chung đầu mút và giữ vị trí cạnh cũ khi đổi corpus", () => {
    const initial = trace.evolution["15"][0];
    const reverse = { id: "reverse", source: initial.target, target: initial.source, relation: "s" };
    const data: Trace = {
      ...trace,
      evolution: { "00": [{ ...initial, id: "baseline" }], "15": [...trace.evolution["15"], reverse] },
    };
    const bends = prepare(data).bends;
    expect(bends.get(tripleKey(initial))).toBe(-bends.get(tripleKey(reverse))!);
    expect(bends.get(tripleKey(initial))).not.toBe(0);
    expect(bends.get(tripleKey(data.evolution["00"][0]))).toBe(bends.get(tripleKey(initial)));
    expect(bends.get(tripleKey(trace.evolution["15"][1]))).toBe(0);
  });
});
