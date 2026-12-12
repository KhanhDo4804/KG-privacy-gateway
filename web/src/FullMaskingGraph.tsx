import { GraphPanel } from "./Company";
import { relationLabel } from "./companyModel";
import { palette, type Edge, type Node, type Positions } from "./model";

// Standalone profile for illustrating the policy. Its identifiers are unrelated to the audit dataset.
const facts = [
  { id: "project", label: "Dự án mẫu", relation: "works_on_project", sensitive: false },
  { id: "skill", label: "Python", relation: "has_skill", sensitive: false },
  { id: "department", label: "Kỹ thuật nền tảng", relation: "belongs_to_department", sensitive: false },
  { id: "salary", label: "15 đến dưới 25 triệu VND", relation: "salary_band", sensitive: true },
  { id: "condition", label: "Nhóm bệnh hô hấp", relation: "has_medical_condition", sensitive: true },
  { id: "treatment", label: "Điều trị ngoại trú", relation: "receives_treatment", sensitive: true },
];
const maskedNode: Node = { id: "masked", label: "ANO_MẪU", kind: "masked_person" };

export default function FullMaskingGraph() {
  const corpus = "masking-hết";
  const nodes = [maskedNode, ...facts.map(({ id, label }) => ({ id, label, kind: "entity" }))];
  const flatPositions: Positions["2"] = {
    masked: { x: -150, y: 0, z: 0 },
    ...Object.fromEntries(facts.map(({ id }, index) => [
      id, { x: 145, y: ((facts.length - 1) / 2 - index) * 50, z: 0 },
    ])),
  };
  const positions: Positions = {
    "2": flatPositions,
    "3": {
      ...flatPositions,
      ...Object.fromEntries(facts.map(({ id }, index) => [id, { ...flatPositions[id], z: (index % 2 ? 1 : -1) * 22 }])),
    },
  };
  const edges: Edge[] = facts.map(({ id, relation, sensitive }) => ({
    id: `masked-${id}`, source: "masked", target: id, relation: relationLabel(relation), sensitive,
  }));
  const legend: [string, string][] = [
    [palette.masked_person, "Mã ANO_"],
    [palette.entity, "Quan hệ thường"],
    [palette.sensitive, "Quan hệ nhạy cảm"],
  ];

  const layout = {
    model: { nodes, positions, corpus, edgeCapacity: edges.length, bends: new Map<string, number>(), halfWidth: 325, halfHeight: 150 },
    frame: {
      ids: new Set(nodes.map(({ id }) => id)),
      edges,
      colors: edges.map((edge) => edge.sensitive ? palette.sensitive : palette.entity),
      target: "masked",
      anchors: new Set(facts.map(({ id }) => id)),
      sizes: new Map([["masked", 8]]),
      step: 2,
    },
  };
  return (
    <div className="source-build-graph">
      <GraphPanel layout={layout} corpus={corpus} loading={false}
        title="Đồ thị sau masking" badge="Hồ sơ mô phỏng riêng" legend={legend} />
    </div>
  );
}
