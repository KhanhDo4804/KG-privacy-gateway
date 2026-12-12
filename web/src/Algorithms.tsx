import { Pause, Play, StepBack, StepForward } from "lucide-react";
import { nodeName, relationName, type MethodStep, type MethodTrace, type Trace } from "./model";
import { kindOf, methodFormulas, methodLabels, shortId, type DemoMethod } from "./player";

export function fmt(value: number) {
  return value.toLocaleString("vi-VN", { maximumSignificantDigits: 4 });
}

const fmtCount = (value: number) => value.toLocaleString("vi-VN");
const relationReasons = {
  no_neighbor: "Không nối với láng giềng này",
  relation: "Nối cùng láng giềng nhưng khác quan hệ",
  direction: "Cùng quan hệ nhưng ngược chiều",
};

function StepFormula({ step, method, anchor }: { step: MethodStep; method: DemoMethod; anchor: string }) {
  const calculation = step.calculation;
  if (calculation?.kind === "jaccard") return (
    <p>
      Điểm = số láng giềng chung / (bậc mã đích + bậc ứng viên − số láng giềng chung).
      Mã đích có <b>{fmtCount(calculation.target_degree)}</b> láng giềng.
    </p>
  );
  if (calculation?.kind === "allocation" || calculation?.kind === "adamic") return (
    <>
      <p>Láng giềng này nối với <b>{fmtCount(calculation.anchor_degree)}</b> node phân biệt trong toàn corpus.</p>
      <code className="step-equation">
        1 / {calculation.kind === "adamic"
          ? `ln(${fmtCount(Math.max(2, calculation.anchor_degree))})`
          : fmtCount(calculation.anchor_degree)} ≈ {fmt(step.weight ?? 0)}
      </code>
    </>
  );
  if ((calculation?.kind === "relation" || calculation?.kind === "weighted") && step.relation) return (
    <>
      <p><b>{relationName(step.relation)}</b> · {step.direction === "in" ? `${anchor} → Mã đích` : `Mã đích → ${anchor}`}</p>
      <p>Quan hệ này có trong <b>{fmtCount(calculation.relation_count)}</b> trên {fmtCount(calculation.triple_count)} bộ ba.</p>
      <code className="step-equation">
        IDF = ln(({fmtCount(calculation.triple_count)} + 1) / ({fmtCount(calculation.relation_count)} + 1)) ≈ {fmt(step.idf ?? 0)}
      </code>
      {calculation.kind === "weighted" && <>
        <p>Bậc của láng giềng là {fmtCount(calculation.anchor_degree)}.</p>
        <code className="step-equation">
          {fmt(step.idf ?? 0)} / ln({fmtCount(Math.max(2, calculation.anchor_degree))}) ≈ {fmt(step.weight ?? 0)}
        </code>
      </>}
    </>
  );
  return (
    <p>{method === "jaccard"
      ? "Tăng số láng giềng chung thêm 1 cho ứng viên nối với node này. Điểm Jaccard được tính ở lượt cuối."
      : "Mỗi ứng viên nối với láng giềng đang xét được cộng 1 điểm."}</p>
  );
}

function candidateEquation(step: MethodStep, id: string, before: number, after: number) {
  const calculation = step.calculation;
  const delta = step.contributions?.find((item) => item.candidate === id)?.delta ?? 0;
  if (calculation?.kind === "jaccard") {
    const targetDegree = fmtCount(calculation.target_degree);
    const candidateDegree = fmtCount(calculation.candidate_degrees[id]);
    const shared = fmtCount(before);
    return { expression: `${shared} / (${targetDegree} + ${candidateDegree} − ${shared}) ≈ ${fmt(after)}`, active: before > 0 };
  }
  if (calculation?.kind === "relation") {
    const check = calculation.checks[id];
    if (check?.matches) {
      const idf = fmt(step.idf ?? 0);
      const term = check.matches === 1 ? idf : `${check.matches} × ${idf}`;
      return { expression: `${fmt(before)} + ${term} ≈ ${fmt(after)}`,
        detail: "Trùng quan hệ và cùng chiều", active: true };
    }
    return { expression: `${fmt(before)} + 0 = ${fmt(after)}`,
      detail: check?.reason && relationReasons[check.reason], active: false };
  }
  if (calculation?.kind === "allocation" && delta > 0) {
    return { expression: `${fmt(before)} + 1/${fmtCount(calculation.anchor_degree)} ≈ ${fmt(after)}`,
      detail: "Có liên kết tới láng giềng chung", active: true };
  }
  if ((calculation?.kind === "adamic" || calculation?.kind === "weighted") && delta > 0) {
    const numerator = calculation.kind === "adamic" ? 1 : fmt(step.idf ?? 0);
    return { expression: `${fmt(before)} + ${numerator}/ln(${fmtCount(Math.max(2, calculation.anchor_degree))}) ≈ ${fmt(after)}`,
      detail: "Có liên kết tới láng giềng chung", active: true };
  }
  return {
    expression: `${fmt(before)} + ${fmt(delta)} = ${fmt(after)}`,
    detail: delta > 0 ? "Có liên kết tới láng giềng chung" : "Không nối với láng giềng này",
    active: delta > 0,
  };
}

export function GlobalSampling({ result, drawn }: { result?: MethodTrace; drawn: boolean }) {
  const population = result?.final.population;
  return (
    <div className="sampling-demo">
      <h3>Ngẫu nhiên toàn cục</h3>
      <ol className="sampling-flow">
        <li>
          <b>Tập ứng viên toàn corpus</b>
          {population !== undefined && <strong>{fmtCount(population)} ứng viên</strong>}
        </li>
        <li>
          <b>Bốc đều một mã</b>
          {population ? <>
            <strong>1/{fmtCount(population)}</strong>
            <small>Xác suất cho mỗi ứng viên</small>
          </> : null}
          {result?.seed !== undefined && <small>Mẫu đã ghi với seed {result.seed}</small>}
        </li>
        <li aria-live="polite">
          <b>Ứng viên được bốc</b>
          {drawn ? <strong className="sample-id">{result?.final.prediction ?? "Tập chọn rỗng"}</strong> : <small>Chờ phát mẫu</small>}
        </li>
      </ol>
    </div>
  );
}

export function AlgorithmPanel({
  caseData, method, methods, choose, isBaseline, visibleIds, result, position, scores, previousScores, playing, calculating,
  onPlay, error, speed, setSpeed, seek, explainHealthRisk, onCompare,
}: {
  caseData: Trace;
  method: DemoMethod;
  methods: readonly DemoMethod[];
  choose: (method: DemoMethod) => void;
  isBaseline: boolean;
  visibleIds?: ReadonlySet<string>;
  result?: MethodTrace;
  position: number;
  scores: Map<string, number>;
  previousScores: Map<string, number>;
  playing: boolean;
  calculating: boolean;
  onPlay: () => void;
  error: string;
  speed: number;
  setSpeed: (speed: number) => void;
  seek: (position: number) => void;
  explainHealthRisk?: boolean;
  onCompare: () => void;
}) {
  const kind = kindOf(method);
  const count = kind === "ppr" ? result?.frames?.length ?? 0 : result?.steps?.length ?? 0;
  const current = kind === "structural" ? result?.steps?.[position - 1] : undefined;
  const pprFrame = result?.frames?.[position - 1];
  const alpha = result?.alpha ?? 0.85;
  const done = count > 0 && position === count;
  const final = done ? result?.final : undefined;
  const labels = new Map(caseData.subgraph.nodes.map((node) => [node.id, nodeName(node)]));
  const anchor = labels.get(current?.anchor ?? "") ?? current?.anchor ?? "";
  const candidateLabel = (id: string) => labels.get(id) ?? shortId(id);
  const controlLabel = isBaseline ? "Phương pháp đối chứng" : "Thuật toán";
  return (
    <div className="aside-body algorithm">
      <h2>{controlLabel}</h2>
      <div className="method-controls">
        <select aria-label={controlLabel} value={method} onChange={(e) => choose(e.target.value as DemoMethod)}>
          {methods.map((item) => <option key={item} value={item}>{methodLabels[item]}</option>)}
        </select>
        <button className="primary" onClick={onPlay} disabled={calculating}>
          {playing ? <Pause size={15} /> : <Play size={15} />}
          {calculating ? "Đang tính…" : playing ? "Tạm dừng" : done ? "Chạy lại" : "Phát"}
        </button>
      </div>
      <button className="graph-tool compare-button" aria-haspopup="dialog" onClick={onCompare} disabled={calculating}>
        So sánh 9 phương pháp
      </button>
      <p>{methodFormulas[method]}</p>
      {method === "random_2hop" && <p>Hình chỉ hiện các đường hai bước tới những ứng viên minh họa đủ điều kiện. Tập bốc được xác định trên toàn corpus.</p>}
      {error && <p className="run-error" role="alert">{error}</p>}
      {result && <div className="player">
        <button aria-label="Lùi một bước" onClick={() => seek(position - 1)} disabled={position === 0}><StepBack size={15} /></button>
        <input aria-label="Bước đang xem" type="range" min={0} max={count} value={position}
          onChange={(e) => seek(Number(e.target.value))} />
        <button aria-label="Tiến một bước" onClick={() => seek(position + 1)} disabled={done}><StepForward size={15} /></button>
        <select aria-label="Tốc độ" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
          {[0.5, 1, 2, 4].map((item) => <option key={item} value={item}>{fmt(item)}×</option>)}
        </select>
      </div>}
      {current && <div className="step-card">
        <small>Bước {position} / {count}</small>
        <strong>{current.phase === "normalization" ? "Chuẩn hóa Jaccard" : anchor}</strong>
        <StepFormula step={current} method={method} anchor={anchor} />
        {current.phase !== "normalization" && !!current.hidden?.count &&
          <p className="outside-count">Ngoài hình còn {fmtCount(current.hidden.count)} lượt cộng điểm.</p>}
      </div>}
      {current && <table className="board calculation-board">
        <caption>{method === "jaccard" && current.phase !== "normalization"
          ? "Đếm láng giềng chung" : "Cách tính điểm của từng ứng viên"}</caption>
        <thead><tr><th>Ứng viên</th><th>Phép tính ở lượt này</th></tr></thead>
        <tbody>
          {caseData.display.candidates.map((id) => {
            const equation = candidateEquation(current, id, previousScores.get(id) ?? 0, scores.get(id) ?? 0);
            const rowClass = final?.prediction === id ? "leader" : equation.active ? "contributed" : undefined;
            return <tr key={id} className={rowClass}>
              <th scope="row" title={id}>{labels.get(id)}</th>
              <td><code>{equation.expression}</code>{equation.detail && <small>{equation.detail}</small>}</td>
            </tr>;
          })}
        </tbody>
      </table>}
      {pprFrame && <>
        <div className="step-card">
          <small>Vòng {pprFrame.iteration} / {count}</small>
          <strong>Lan truyền khối lượng</strong>
          <p>Mỗi node nhận {fmt(100 * alpha)}% lượng đến từ các láng giềng.
            Mã MASK nhận thêm {fmt(100 * (1 - alpha))}% từ khởi động lại.</p>
          {pprFrame.incoming && <code className="step-equation">
            MASK: {fmt(alpha)} × {fmt(pprFrame.incoming[caseData.target] ?? 0)} + {fmt(1 - alpha)}
            {" ≈ "}{fmt(pprFrame.mass[caseData.target] ?? 0)}
          </code>}
        </div>
        <table className="board calculation-board">
          <caption>Khối lượng PageRank của từng ứng viên</caption>
          <thead><tr><th>Ứng viên</th><th>Phép tính ở vòng này</th></tr></thead>
          <tbody>
            {caseData.display.candidates.map((id) => (
              <tr key={id} className={final?.prediction === id ? "leader" : undefined}>
                <th scope="row" title={id}>{candidateLabel(id)}</th>
                <td><code>{fmt(alpha)} × {fmt(pprFrame.incoming?.[id] ?? 0)}
                  {" ≈ "}{fmt(pprFrame.mass[id] ?? 0)}</code>
                  <small>Vòng trước {fmt(previousScores.get(id) ?? 0)}</small>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </>}
      <div className="run-result" role="status">
        {calculating && <p>{kind === "random" ? "Đang nạp mẫu bốc đã công bố…" : `Đang chạy bộ chấm Python trên corpus ${caseData.corpus}.`}</p>}
        {!result && !calculating && !error && <p>{kind === "random"
          ? "Bấm Phát để hiện mẫu bốc đã ghi trong thí nghiệm."
          : `Bấm Phát để tính điểm trên toàn corpus ${caseData.corpus}. Các đường nối góp điểm sẽ sáng lên theo từng lượt xét.`}</p>}
        {final && method === "random_2hop" && <>
          <strong>{final.prediction ? `Mẫu bốc: ${candidateLabel(final.prediction)}` : "Tập chọn rỗng"}</strong>
          <p>Seed {result?.seed} · Tập chọn {fmtCount(final.population ?? 0)} ứng viên.
            {!!final.population && <> Xác suất chọn một ứng viên cụ thể trong tập là 1/{fmtCount(final.population)}.</>}
            {final.prediction && !visibleIds?.has(final.prediction) && <> Mẫu bốc nằm ngoài hình.</>}
          </p>
        </>}
        {final && kind !== "random" && <>
          <strong>{final.prediction ? `Dự đoán: ${candidateLabel(final.prediction)}` : "Không đưa ra dự đoán"}</strong>
          <p>{final.scored_candidates} ứng viên có điểm dương trên toàn corpus
            {final.top_ties && final.top_ties > 1 ? ` · ${final.top_ties} đồng hạng đầu` : ""}
            {final.score_margin !== null ? ` · Chênh lệch hai điểm đầu ${fmt(final.score_margin)}` : ""}.</p>
          {final.prediction && !labels.has(final.prediction) && <p>Ứng viên đứng đầu nằm ngoài hình.</p>}
          {explainHealthRisk && final.prediction && (
            <p>Nếu phép ghép đúng, người nhận có thể gắn thông tin sức khỏe trên mã MASK với hồ sơ công khai của ứng viên.</p>
          )}
        </>}
      </div>
    </div>
  );
}
