import { useMemo, useState } from "react";
import { Play } from "lucide-react";
import { call, GraphPanel } from "./Company";
import { channelLabels, companyColors, count, relationLabel } from "./companyModel";
import { typeLabels } from "./dealModel";
import { matchLayout, publicLayout, releaseLayout, type FullMaskCase, type FullMaskPreview } from "./fullMaskModel";
import { palette } from "./model";
import "./overMasking.css";

type Stage = "release" | "public" | "match";

const stages: { id: Stage; label: string }[] = [
  { id: "release", label: "1. Đồ thị ẩn danh" },
  { id: "public", label: "2. Đồ thị công khai" },
  { id: "match", label: "3. Khớp cạnh" },
];
const exposureName: Record<string, string> = { low: "mức thấp", mid: "mức vừa", high: "mức cao" };
const typeName = (key: string) => typeLabels[key] ?? key;
const channels = Object.values(channelLabels).map((label) => label.toLocaleLowerCase("vi")).join(", ");

function MergeRecipe() {
  return (
    <>
      <h2>Cách gộp</h2>
      <ol className="source-build-recipe full-mask-recipe">
        <li><strong>Chuẩn hóa KG công khai</strong>
          <p>Kẻ tấn công thu hồ sơ từ {channels}, gán mỗi hồ sơ một mã <code>PUB_</code> và đưa giá trị về cùng danh mục với bản phát hành, ví dụ <code>SKILL_13</code> hay <code>PROV_79</code>.</p></li>
        <li><strong>Gộp node theo mã</strong>
          <p>Node giá trị có cùng mã ở hai đồ thị trở thành một node. Mã <code>ANO_</code> và <code>PUB_</code> không trùng nhau nên vẫn là các node riêng.</p></li>
        <li><strong>Hợp các triple</strong>
          <p>Đồ thị gộp giữ mọi triple của hai bên. Triple có ở cả hai bên, như kỹ năng thuộc nhóm kỹ năng, chỉ giữ một lần. Mỗi cạnh ghi nguồn là bản che hết hoặc KG công khai.</p></li>
        <li><strong>Khớp cạnh</strong>
          <p>Cạnh <code>(ANO_, r, v)</code> khớp với <code>(PUB_, r, v)</code> khi cùng relationship <code>r</code> và cùng node <code>v</code>. Mỗi cặp khớp là một đường <code>ANO_ — v — PUB_</code> qua đúng một node trung gian.</p></li>
      </ol>
    </>
  );
}

function MergeOverview({ merge, exposure }: { merge: FullMaskPreview["merge"]; exposure: string }) {
  const sides = [merge.release, merge.public, merge.merged];
  const rows: [string, (side: (typeof sides)[number]) => number][] = [
    ["Node người (ANO_ hoặc PUB_)", (side) => side.people],
    ["Node giá trị", (side) => side.values],
    ["Tổng node", (side) => side.nodes],
    ["Triple", (side) => side.triples],
  ];
  return (
    <>
      <h2>Kết quả gộp</h2>
      <dl className="source-build-totals full-mask-totals">
        <div><dt>Node của đồ thị gộp</dt><dd>{count(merge.merged.nodes)}</dd></div>
        <div><dt>Triple của đồ thị gộp</dt><dd>{count(merge.merged.triples)}</dd></div>
        <div><dt>Node giá trị dùng chung</dt><dd>{count(merge.shared_values)}</dd></div>
        <div><dt>Triple trùng đã gộp</dt><dd>{count(merge.duplicate_triples)}</dd></div>
      </dl>
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <thead><tr><th scope="col">Thành phần</th><th scope="col">Bản che hết</th>
            <th scope="col">KG công khai · {exposureName[exposure] ?? exposure}</th><th scope="col">Đồ thị gộp</th></tr></thead>
          <tbody>{rows.map(([label, value]) => <tr key={label}>
            <th scope="row">{label}</th>{sides.map((side, index) => <td key={index}>{count(value(side))}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
      <p className="full-mask-note">
        {count(merge.matched_keys)} / {count(merge.release.people)} mã <code>ANO_</code> có ít nhất một cạnh khớp với KG công khai,
        tạo {count(merge.matched_pairs)} cặp <code>(ANO_, PUB_)</code> qua {count(merge.matched_edges)} cặp cạnh khớp.
        Các giá trị phổ biến như kỹ năng hay tỉnh làm số cặp rất lớn, nên cần xét số cạnh khớp của từng cặp.
      </p>
      <details className="source-build-more">
        <summary>Xem node giá trị dùng chung theo loại</summary>
        <div className="source-build-table-wrap">
          <table className="source-build-table">
            <thead><tr><th scope="col">Loại giá trị</th><th scope="col">Node dùng chung</th></tr></thead>
            <tbody>{Object.entries(merge.shared_by_type).map(([type, total]) => (
              <tr key={type}><th scope="row">{typeName(type)} <code>{type}</code></th><td>{count(total)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </>
  );
}

function relationSummary(relations: Record<string, number>) {
  return Object.entries(relations).sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0]))
    .map(([relation, total]) => `${relationLabel(relation)} ×${total}`).join(", ");
}

function StageNote({ sample, stage }: { sample: FullMaskCase; stage: Stage }) {
  const releaseEdges = sample.release.graph.edges.length;
  const sensitiveEdges = sample.release.graph.edges.filter(({ sensitive }) => sensitive).length;
  const shown = shownProfiles(sample);
  if (stage === "release") return (
    <p>Bên nhận chỉ thấy mã <code>{sample.focus}</code> với {count(releaseEdges)} cạnh, trong đó {count(sensitiveEdges)} cạnh nhạy cảm.
      Mọi quan hệ thường và nhạy cảm của nhân viên cùng gắn với mã này. Giá trị như dự án, kỹ năng, trường và năm vẫn giữ nguyên mã danh mục.</p>
  );
  if (stage === "public") return (
    <p>{shown.length === 1 ? "Hồ sơ" : `${shown.length} hồ sơ`} <code>{shown.join(", ")}</code> trong KG công khai, là những hồ sơ có nhiều cạnh khớp nhất với <code>{sample.focus}</code>.
      Đồ thị hiện mọi cạnh của từng hồ sơ. Node tô vàng là giá trị mà nhiều hồ sơ cùng nối tới.</p>
  );
  return (
    <p>Đồ thị gộp hiện đủ {count(releaseEdges)} cạnh của <code>{sample.focus}</code> và các cạnh khớp từ {count(shown.length)} hồ sơ <code>PUB_</code> trong bảng.
      Node tô vàng nối các cạnh khớp cả relationship lẫn giá trị.</p>
  );
}

/** Profiles drawn in the public and match graphs, in ranking order. */
function shownProfiles(sample: FullMaskCase) {
  const drawn = new Set(sample.public.graph.nodes.filter(({ role }) => role === "public").map(({ id }) => id));
  return sample.ranking.map(({ id }) => id).filter((id) => drawn.has(id));
}

function CaseGraph({ sample, stage }: { sample: FullMaskCase; stage: Stage }) {
  const profiles = shownProfiles(sample);
  const layout = useMemo(() => stage === "release" ? releaseLayout(sample.release, "full-release")
    : stage === "public" ? publicLayout(sample.public, profiles, "full-public")
    : matchLayout(sample.match, "full-match", profiles.length), [sample, stage]);
  const legend: [string, string][] = stage === "release" ? [
    [palette.masked_person, "Mã ANO_"], [palette.entity, "Quan hệ thường"], [palette.sensitive, "Quan hệ nhạy cảm"],
  ] : stage === "public" ? [
    [palette.attribute, "Hồ sơ công khai PUB_"], [companyColors.publicEdge, "Cạnh KG công khai"],
    [palette.anchor, "Giá trị nhiều hồ sơ cùng nối"],
  ] : [
    [palette.masked_person, "Mã ANO_"], [palette.attribute, "Hồ sơ công khai PUB_"],
    [palette.anchor, "Node trung gian khớp"], [companyColors.bridge, "Cạnh bản che hết đã khớp"],
    [companyColors.publicEdge, "Cạnh KG công khai đã khớp"],
    [palette.entity, "Cạnh thường chưa khớp"], [palette.sensitive, "Quan hệ nhạy cảm"],
  ];
  const title = stage === "release" ? "Đồ thị ẩn danh" : stage === "public" ? "Đồ thị công khai" : "Đồ thị gộp khi khớp cạnh";
  const badge = stage === "release" ? sample.focus
    : stage === "public" ? `${profiles.length} hồ sơ PUB_` : `${sample.focus} · ${profiles.length} hồ sơ PUB_`;
  return (
    <div className={`source-build-graph over-masking-graph${stage === "release" ? "" : " full-mask-graph"}`}>
      <GraphPanel layout={layout} corpus={`full-${stage}`} loading={false} title={title} badge={badge} legend={legend} />
    </div>
  );
}

function MatchRanking({ sample }: { sample: FullMaskCase }) {
  const [first] = sample.ranking;
  return (
    <>
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <caption>Hồ sơ PUB_ có nhiều cạnh khớp nhất với {sample.focus} · {count(sample.candidates)} hồ sơ có ít nhất một cạnh khớp</caption>
          <thead><tr><th scope="col">Hồ sơ</th><th scope="col">Cạnh khớp</th><th scope="col">Theo relationship</th></tr></thead>
          <tbody>{sample.ranking.map((row) => <tr key={row.id}>
            <th scope="row"><code>{row.id}</code></th><td>{count(row.matched)}</td><td>{relationSummary(row.relations)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {first && sample.sensitive.length > 0 && <p className="full-mask-note">
        Nếu kẻ tấn công nối <code>{sample.focus}</code> với <code>{first.id}</code>, các fact nhạy cảm gắn với mã này sẽ đi theo hồ sơ công khai:{" "}
        <strong>{sample.sensitive.join(", ")}</strong>.
      </p>}
      <p className="full-mask-note">Số cạnh khớp là độ tương đồng, không phải xác suất. Một đường đi trong đồ thị không chứng minh hai node là một người.</p>
    </>
  );
}

export default function FullMaskMatch() {
  const [result, setResult] = useState<FullMaskPreview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [focus, setFocus] = useState("");
  const [stage, setStage] = useState<Stage>("release");
  const sample = result?.cases.find((item) => item.focus === focus) ?? result?.cases[0];

  async function run() {
    setBusy(true);
    setError("");
    try {
      setResult(await call<FullMaskPreview>("over-masking-full", "auditor"));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Không gộp được hai đồ thị.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="source-build over-masking">
      <h2>Kịch bản</h2>
      <p>Bên nhận có bản <strong>Masking hết</strong>: mỗi nhân viên là một mã <code>ANO_</code>, và mọi quan hệ thường lẫn nhạy cảm đều gắn với mã đó.
        Theo cách hiểu over-masking của bài báo, đây là trường hợp 100% quan hệ thường nằm trên mã đã che, vì không còn quan hệ thường nào ở lại node tên.
        Kẻ tấn công tự thu một KG công khai, gộp với bản phát hành rồi khớp cạnh để tìm hồ sơ công khai giống từng mã.</p>
      <MergeRecipe />
      <div className="source-build-action">
        <button type="button" disabled={busy} onClick={() => void run()}><Play size={16} aria-hidden="true" />{result ? "Gộp lại" : "Gộp và khớp cạnh"}</button>
        <p role="status">{busy ? "Đang gộp bản che hết với KG công khai…" : result && !error ? "Gộp xong" : ""}</p>
      </div>
      {error && <p role="alert" className="source-build-error">{error}</p>}
      {result && <section className="source-build-results" aria-label="Kết quả gộp và khớp cạnh">
        <MergeOverview merge={result.merge} exposure={result.public_exposure} />
        <h2>Ca minh họa</h2>
        {sample ? <div className="over-masking-case">
          <div className="over-masking-case-controls">
            <label>Mã ANO_ đang xem
              <select value={sample.focus} onChange={(event) => setFocus(event.target.value)}>
                {result.cases.map((item) => <option key={item.focus} value={item.focus}>
                  {item.focus} · {item.ranking[0]?.matched ?? 0} cạnh khớp với {item.ranking[0]?.id ?? "—"}
                </option>)}
              </select>
            </label>
            <div className="over-masking-buttons" role="group" aria-label="Bước của ca minh họa">
              {stages.map(({ id, label }) => <button type="button" key={id} aria-pressed={stage === id}
                onClick={() => setStage(id)}>{label}</button>)}
            </div>
          </div>
          <StageNote sample={sample} stage={stage} />
          <CaseGraph sample={sample} stage={stage} />
          {stage === "match" && <MatchRanking sample={sample} />}
        </div> : <p>Chưa có mã <code>ANO_</code> nào có cạnh khớp với KG công khai.</p>}
      </section>}
    </div>
  );
}
