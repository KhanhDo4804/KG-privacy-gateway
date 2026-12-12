import { useMemo, useState } from "react";
import { clearAuditBaseline } from "./AuditComparison";
import { call, GraphPanel, useRemote } from "./Company";
import FullMaskMatch from "./FullMaskMatch";
import { companyColors, companyScene, count, relationLabel, type GraphView } from "./companyModel";
import { palette } from "./model";
import "./overMasking.css";

const rates = [{ id: "05", label: "5%" }, { id: "10", label: "10%" }, { id: "15", label: "15%" }];
const beforeLabel = "Trước khi over-masking";
const selectionKey = "gateway.overMaskingSelection";
const defaultSelection = { corpus: "15", focus: "" };

type Case = { focus: string; before: GraphView; after: GraphView };
type Stage = "before" | "after";
type Selection = typeof defaultSelection;
type Preview = {
  corpus: string;
  can_apply?: boolean;
  baseline_sha256: string;
  public_exposure: "mid" | null;
  featured_focus: string | null;
  overview: {
    nodes: number;
    triples: number;
    relationship_types: number;
    ordinary_triples: number;
    sensitive_triples: number;
    moved_triples: number;
    affected_keys: number;
    moved_by_relation: Record<string, number>;
  };
  cases: Case[];
};
type AppliedMove = { corpus: string; moved_triples: number };

export function readSelection(): Selection {
  try {
    const saved = JSON.parse(sessionStorage.getItem(selectionKey) ?? "null");
    return rates.some(({ id }) => id === saved?.corpus) && typeof saved.focus === "string"
      ? { corpus: saved.corpus, focus: saved.focus }
      : defaultSelection;
  } catch {
    return defaultSelection;
  }
}

export function useScenario({ corpus, focus }: Selection) {
  const result = useRemote<Preview>(`over-masking?corpus=${corpus}`, "auditor", 0);
  const sample = result.data?.cases.find((item) => item.focus === focus) ?? result.data?.cases[0];
  return { ...result, sample };
}

function ScenarioGraph({ sample, corpus, stage, publicExposure }: {
  sample: Case;
  corpus: string;
  stage: Stage;
  publicExposure: Preview["public_exposure"];
}) {
  const layouts = useMemo(() => {
    const after = companyScene(sample.after, corpus, { compact: true, publicAttributes: true });
    const baselineIds = new Set(sample.before.graph.nodes.map(({ id }) => id));
    const baselineEdges = new Set(sample.before.graph.edges.map(({ id }) => id));
    return {
      after,
      before: {
        model: after.model,
        frame: {
          ...after.frame,
          ids: baselineIds,
          edges: after.frame.edges.filter(({ id }) => baselineEdges.has(id)),
          colors: after.frame.colors.filter((_, index) => baselineEdges.has(after.frame.edges[index].id)),
          anchors: new Set([...after.frame.anchors].filter((key) => baselineIds.has(key))),
          tints: undefined,
        },
      },
    };
  }, [sample, corpus]);
  const hasNamed = sample.after.graph.nodes.some(({ role }) => role === "candidate");
  const hasPublic = sample.after.graph.nodes.some(({ role }) => role === "public");

  return (
    <div className={hasNamed || hasPublic ? "source-build-graph over-masking-graph over-masking-graph-context" : "source-build-graph over-masking-graph"}>
      <GraphPanel layout={layouts[stage]} corpus={corpus} loading={false}
        title="Đồ thị cùng ca" badge={`${sample.focus} · corpus ${stage === "before" ? "00" : corpus}`}
        legend={[
          [palette.masked_person, "Mã ANO_"],
          [palette.sensitive, "Quan hệ nhạy cảm"],
          ...(hasNamed ? [[palette.person, "Khóa ứng viên c_v"] as [string, string]] : []),
          ...(hasPublic ? [
            [palette.attribute, "Hồ sơ công khai PUB_"] as [string, string],
            [companyColors.publicEdge, publicExposure === "mid" ? "Cạnh KG công khai · mức vừa" : "Cạnh KG công khai"] as [string, string],
          ] : []),
          ...(stage === "after" ? [
            [palette.added, "Quan hệ thường đã MOVE"] as [string, string],
            [palette.anchor, "Node kề qua cạnh đã MOVE"] as [string, string],
          ] : []),
        ]} />
    </div>
  );
}

export function MaskingBaselineGraph({ graphSha256 }: { graphSha256: string }) {
  const [selection] = useState(readSelection);
  const { data, sample, loading, error } = useScenario(selection);
  if (loading) return <p role="status">Đang tải đồ thị trước khi over-masking…</p>;
  if (error) return <p role="alert" className="source-build-error">{error}</p>;
  if (!data || !sample) return null;
  if (data.baseline_sha256 !== graphSha256) {
    return <p role="alert" className="source-build-error">Bản masking vừa dựng chưa khớp với corpus 00 của ca minh họa.</p>;
  }
  return <ScenarioGraph sample={sample} corpus={data.corpus} stage="before" publicExposure={data.public_exposure} />;
}

function ScenarioOverview({ overview }: Pick<Preview, "overview">) {
  return (
    <>
      <h2>Tổng quan sau over-masking</h2>
      <dl className="source-build-totals over-masking-totals">
        <div><dt>Connected nodes</dt><dd>{count(overview.nodes)}</dd></div>
        <div><dt>Triples</dt><dd>{count(overview.triples)}</dd></div>
        <div><dt>Relationship types</dt><dd>{count(overview.relationship_types)}</dd></div>
        <div><dt>Triple đã MOVE</dt><dd>{count(overview.moved_triples)}</dd></div>
        <div><dt>Mã ANO_ có cạnh thường</dt><dd>{count(overview.affected_keys)}</dd></div>
      </dl>
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <thead><tr><th scope="col">Nhóm triple</th><th scope="col">{beforeLabel}</th><th scope="col">Sau over-masking</th></tr></thead>
          <tbody>
            <tr><th scope="row">Quan hệ thường trên node tên</th>
              <td>{count(overview.ordinary_triples)}</td><td>{count(overview.ordinary_triples - overview.moved_triples)}</td></tr>
            <tr><th scope="row">Quan hệ thường trên mã ANO_</th><td>0</td><td>{count(overview.moved_triples)}</td></tr>
            <tr><th scope="row">Quan hệ nhạy cảm trên mã ANO_</th>
              <td>{count(overview.sensitive_triples)}</td><td>{count(overview.sensitive_triples)}</td></tr>
          </tbody>
        </table>
      </div>
      <details className="source-build-more">
        <summary>Xem số cạnh đã MOVE theo relationship</summary>
        <div className="source-build-table-wrap">
          <table className="source-build-table">
            <thead><tr><th scope="col">Relationship</th><th scope="col">Triple đã MOVE</th></tr></thead>
            <tbody>{Object.entries(overview.moved_by_relation).map(([name, total]) => (
              <tr key={name}><th scope="row">{relationLabel(name)} <code>{name}</code></th><td>{count(total)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </>
  );
}

function TwoKeyPreview() {
  const [selection, setSelection] = useState(readSelection);
  const { corpus } = selection;
  const [stage, setStage] = useState<Stage>("after");
  const { data, sample, loading, error } = useScenario(selection);
  const [running, setRunning] = useState(false);
  const [applied, setApplied] = useState<AppliedMove>();
  const [applyError, setApplyError] = useState("");

  function select(next: Selection) {
    setSelection(next);
    try {
      sessionStorage.setItem(selectionKey, JSON.stringify(next));
    } catch {
      // The in-page selection still works if the browser blocks storage.
    }
  }

  async function applyOverMasking() {
    setRunning(true);
    setApplied(undefined);
    setApplyError("");
    try {
      const result = await call<AppliedMove>(`over-masking/apply?corpus=${corpus}`, "auditor", { method: "POST" });
      setApplied(result);
      clearAuditBaseline();
      setStage("after");
    } catch (failure) {
      setApplyError(failure instanceof Error ? failure.message : "Không tạo lại được kịch bản Over-masking.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="source-build over-masking">
      <h2>Kịch bản MOVE</h2>
      <p>Khi một relationship thường bị gán nhầm là nhạy cảm, MOVE chuyển đầu mút nhân viên của triple từ node tên <code>c_v</code> sang mã <code>m_v</code>. Tổng số triple được giữ nguyên.</p>
      <div className="over-masking-choice" role="group" aria-label="Theo tỷ lệ quan hệ thường">
        <strong>Theo tỷ lệ quan hệ thường</strong>
        <div className="over-masking-buttons">
          {rates.map(({ id, label }) => <button type="button" key={id} aria-pressed={corpus === id}
            disabled={running} onClick={() => select({ ...selection, corpus: id })}>{label}</button>)}
        </div>
      </div>
      {data?.can_apply && <div className="source-build-action">
        <button type="button" className="over-masking-apply" disabled={running} aria-busy={running}
          onClick={() => void applyOverMasking()}>Over-masking</button>
        {running && <p role="status">Đang chuyển các cạnh theo kịch bản…</p>}
        {applied?.corpus === corpus && <p role="status">Đã MOVE {count(applied.moved_triples)} cạnh trong corpus {corpus}. <a href="/company?view=auditoring">Mở Auditoring</a></p>}
      </div>}
      {applyError && <p role="alert" className="source-build-error">{applyError}</p>}
      {loading && <p role="status">Đang tải kịch bản…</p>}
      {error && <p role="alert" className="source-build-error">{error}</p>}
      {data && <div className="source-build-results">
        <ScenarioOverview overview={data.overview} />
        {sample && <div className="over-masking-case">
          <div className="over-masking-case-controls">
            <label>Mã ANO_ đang xem
              <select value={sample.focus} onChange={(event) => select({ ...selection, focus: event.target.value })}>
                {data.cases.map(({ focus }) => <option key={focus} value={focus}>
                  {focus}{focus === data.featured_focus ? " · Ca minh họa" : ""}
                </option>)}
              </select>
            </label>
            <div className="over-masking-buttons" role="group" aria-label="Giai đoạn của đồ thị">
              <button type="button" aria-pressed={stage === "before"} onClick={() => setStage("before")}>{beforeLabel}</button>
              <button type="button" aria-pressed={stage === "after"} onClick={() => setStage("after")}>Sau over-masking</button>
            </div>
          </div>
          <ScenarioGraph sample={sample} corpus={corpus} stage={stage} publicExposure={data.public_exposure} />
        </div>}
      </div>}
    </div>
  );
}

export default function OverMasking({ full = false }: { full?: boolean }) {
  return full ? <FullMaskMatch /> : <TwoKeyPreview />;
}
